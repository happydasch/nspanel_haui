"""Draw a media player's cover art into the panel's icon rectangle.

A Nextion has no image buffer, so a cover is the same kind of picture
``show_image`` sends: one ``fill`` per block of the picture
(``haui/picture/image_program.py``). A cover is drawn once per picture instead of
every frame, so it spends the wire on detail rather than on speed
(``COVER_RUN_BUDGET``) - and in coarse layers first, so the sleeve shows the
picture at once and then sharpens (``image_plan(..., progressive=True)``).

Two rules shape this module:

* **Nothing here blocks the worker.** The worker runs the display pipeline in
  order, so a download on it would stall every command queued behind it - and the
  page the cover belongs to is rendering at that moment. The download and the
  rasterising run off the worker (``submit_off_worker``) and the program comes
  back on it through ``on_done``, in order with the page's own work.
* **The URL is the player's.** Home Assistant hands a media player's
  ``entity_picture`` as a path on its own API (``/api/media_player_proxy/...``,
  with the player's token in the query), which needs Home Assistant's internal
  address; an internet station publishes a full URL, which is used as it is.

A cover the panel drew whole is kept for its card (``CoverPrograms``): a card
render replays what the hub sent, because it has neither the network nor the
app's worker, so the confirmed program is the only way a card of a media page
can show the picture the panel shows.
"""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import urlsplit

import requests

from ..haui.picture.image_program import ImageProgramError, Rect, image_plan

if TYPE_CHECKING:
    from collections.abc import Callable

    from .app import NSPanelHAUI

#: The ceilings ``show_image`` puts on a picture: a cover is a cover, and a
#: download that carries more than this is not one.
COVER_MAX_BYTES: Final = 4 * 1024 * 1024
#: Runs a cover may cost. A cover is a **full paint**, not a stream's update: it
#: goes up once per track, so it spends the wire on detail the way a camera's
#: first frame does (``image_stream.FIRST_FRAME_RUNS``). Measured over the 12
#: sample backgrounds (``nextion/src_images/bkg``) at ``COVER_TOLERANCE``, on both
#: sleeves (a 170 px square on both models) and on both info picture
#: areas: at 4 000 runs flat art, gradients and station logos already land on one
#: fill per display pixel (300-1 500 runs, where they stop - the budget is a cap,
#: not a cost), but every photographic one stays on 2 px blocks (2 129-2 702 runs
#: on a sleeve), which reads as a mosaic. The last step to cell 1 costs 6 200-
#: 8 000 runs on a sleeve and 5 965-6 153 on the larger info area, so 8 000 is
#: what buys it; the worst case is then about 12 s at a panel's measured 657
#: fills/s, while the layers in front of it put the picture on the sleeve in a
#: tenth of a second (16-pixel blocks, then 8 at half a second, then 4) and a new
#: track replaces a pass in flight instead of queueing behind this one.
COVER_RUN_BUDGET: Final = 8000
#: Per-channel delta that still merges into one run, coarser than the module
#: default (``image_program.COLOUR_TOLERANCE``) because a cover is small art seen
#: from across a room. It is what the sleeve's last step is made of: at
#: ``COVER_RUN_BUDGET`` a photograph reaches one fill per display pixel with this
#: tolerance (6 200-7 990 runs on either sleeve) and stops at 2 px blocks with the
#: module default (3 681-3 886) or with 12 (6 741-6 960) - and on the larger info
#: area it is also the cheapest of the three, 5 965-6 153 runs against 7 112-7 608.
#: The banding it can introduce is invisible at this size.
COVER_TOLERANCE: Final = 16
#: Seconds a cover may take to arrive. Long enough for a slow station logo, short
#: enough that the off-worker pool is not held by a server that will not answer.
COVER_FETCH_TIMEOUT: Final = 10
#: Cover programs one panel keeps (``CoverPrograms``). A program is thousands of
#: fills, so this is the handful a person goes back and forth between - two
#: players' cards, the track that was on before this one - and not a history.
COVER_CACHE_LIMIT: Final = 4
_COVER_CHUNK_BYTES: Final = 64 * 1024
#: The only schemes a cover is fetched over. The URL is an integration's
#: ``entity_picture``, not something this hub chose, so it may address nothing else.
_PICTURE_SCHEMES: Final = ("http", "https")


class MediaCoverError(RuntimeError):
    """A cover could not be fetched or turned into a draw program."""


class CoverPrograms:
    """The cover programs this panel drew, so a card can replay one without fetching.

    A card and the docs gallery render a page with neither the network nor the
    app's worker (``panel_render._RenderApp.request_picture``), so the only picture they can
    show is one the hub already sent. A page asks for a picture by URL, so the
    program is kept with that URL and with the rectangle it was planned for: a
    card of a track the panel never drew keeps the player's icon instead of
    showing the previous track's cover, and a program planned for another
    rectangle is never squeezed into this one.

    Only a pass that arrived whole is recorded (``MediaPage._cover_drawn``): a
    half-drawn picture is not the picture the panel shows.
    """

    def __init__(self, limit: int = COVER_CACHE_LIMIT) -> None:
        self._limit = limit
        # Oldest first, so the one to drop is the one that was read farthest back.
        self._programs: dict[tuple[str, Rect], list[str]] = {}

    def remember(self, url: str, rect: Rect, runs: list[str]) -> None:
        """Keep the program that painted ``url`` into ``rect``."""
        if not url or not runs:
            return
        key = (url, rect)
        self._programs.pop(key, None)
        self._programs[key] = list(runs)
        while len(self._programs) > self._limit:
            del self._programs[next(iter(self._programs))]

    def program(self, url: str, rect: Rect) -> list[str]:
        """The program this panel drew for ``url`` in ``rect``; empty when it drew none."""
        return list(self._programs.get((url, rect), ()))


def absolute_url(url: str, base: str) -> str:
    """``url`` as a full address, resolving a path against ``base``.

    Args:
        url: The player's ``entity_picture``: a full URL, or a path on Home
            Assistant's own API.
        base: Home Assistant's internal address, empty when it reports none.

    Returns:
        The address to fetch.

    Raises:
        MediaCoverError: When ``url`` is a path and there is no address to
            resolve it against.
    """
    parts = urlsplit(url)
    if parts.scheme in ("http", "https") and parts.netloc:
        return url
    if not base:
        raise MediaCoverError(
            f"{url!r} is a path on Home Assistant and no internal URL is configured "
            "to fetch it from"
        )
    return f"{base.rstrip('/')}/{url.lstrip('/')}"


def base_url(hass: Any) -> str:
    """Home Assistant's internal address, where it serves a player's picture path."""
    from homeassistant.helpers.network import NoURLAvailableError, get_url

    try:
        return get_url(hass, allow_external=False, allow_cloud=False)
    except NoURLAvailableError:
        return ""


def cover_runs(
    url: str,
    rect: Rect,
    *,
    budget: int = COVER_RUN_BUDGET,
    tolerance: int = COVER_TOLERANCE,
) -> list[str]:
    """The run program that paints the cover at ``url`` into ``rect`` (blocking).

    The picture is planned **progressively**: coarse layers first - big blocks,
    then finer ones - with the full program over them, so a picture that takes a
    moment to cross the link shows something at once instead of leaving its area
    empty. The layers come out of the runs the picture's own plan leaves over, so
    they cost it no detail, and a picture already at its finest grid is sent once
    (``image_plan``). Only the first pass clears the sleeve: the passes after it
    repaint the blocks the one before got wrong, so the picture is never wiped back
    to the canvas colour (a flat sleeve) while the finer pass crosses the link.

    Args:
        url: The full address of the picture.
        rect: The widget rectangle the picture goes in, in display pixels.
        budget: Runs the program may cost; the default is what a full paint of a
            page's picture is worth (``COVER_RUN_BUDGET``).
        tolerance: Per-channel delta that still merges into one run
            (``COVER_TOLERANCE``).

    Returns:
        The ``fill`` instructions, in the order they are painted: the coarse
        layers' runs, then the picture's.

    Raises:
        MediaCoverError: When the picture cannot be downloaded, is too large, or
            is not an image the display can be sent.
    """
    data = _download(url)
    try:
        programs, _cell = image_plan(
            data, rect, budget=budget, progressive=True, tolerance=tolerance
        )
    except ImageProgramError as exc:
        raise MediaCoverError(f"{url} is not a picture the panel can draw: {exc}") from exc
    return [run for program in programs for run in program]


def request_cover(
    app: NSPanelHAUI,
    url: str,
    rect: Rect,
    on_done: Callable[[list[str], BaseException | None], None],
) -> None:
    """Fetch a cover and plan it, delivering ``on_done(runs, error)`` on the worker.

    The address is resolved here, so a path Home Assistant serves without an
    address to resolve it against fails as one log line and an answered page
    instead of a callback the page has to unwrap - every request is answered, so
    no page is left holding a sleeve for a picture that will never come.
    """
    if app.stopped:
        return
    try:
        target = absolute_url(url, base_url(app.hass))
    except MediaCoverError as exc:
        app.log(f"media cover: {exc}", level="WARNING")
        on_done([], exc)
        return
    app.submit_off_worker(partial(cover_runs, target, rect), on_done=on_done)


def _download(url: str) -> bytes:
    """Download a picture, bounded in size and in time (blocking).

    Only ``http`` and ``https`` are fetched, and a redirect is followed only while
    it stays on those schemes: the URL comes from an integration's
    ``entity_picture``, which is a third party's string, and it must not be able to
    make the hub read anything but a picture off the network. Home Assistant's own
    proxy path (``/api/media_player_proxy/...``) is the common case and never
    redirects.

    Raises:
        MediaCoverError: When the request fails, redirects somewhere that is not
            http(s), or answers with too much.
    """
    scheme = urlsplit(url).scheme.lower()
    if scheme not in _PICTURE_SCHEMES:
        raise MediaCoverError(
            f"{url} is a {scheme or 'relative'} address; a cover is fetched over http(s)"
        )
    try:
        with requests.get(url, timeout=COVER_FETCH_TIMEOUT, stream=True) as response:
            response.raise_for_status()
            if urlsplit(response.url).scheme.lower() not in _PICTURE_SCHEMES:
                raise MediaCoverError(f"{url} redirected to {response.url}, which is not http(s)")
            data = bytearray()
            for chunk in response.iter_content(_COVER_CHUNK_BYTES):
                data.extend(chunk)
                if len(data) > COVER_MAX_BYTES:
                    raise MediaCoverError(
                        f"{url} is larger than the {COVER_MAX_BYTES // (1024 * 1024)} MiB "
                        "a cover may be"
                    )
            return bytes(data)
    except requests.RequestException as exc:
        raise MediaCoverError(f"{url} could not be fetched: {exc}") from exc
