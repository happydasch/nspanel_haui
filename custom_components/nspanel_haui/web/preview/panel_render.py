"""A panel render's isolated view of the virtual app.

A panel card and the dashboard card's home stream run one panel's page
through its real lifecycle on the shared virtual app, without touching what a
viewer sees. The page gets a view whose ESPHome controller records display
output, whose navigation ignores every action and which only performs service
calls that return data. ``_PanelRender`` is that page; ``_RenderApp`` and
``_StreamApp`` are the views it runs against.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from ...haui.abstract.haui_panel import HAUIPanel
from ...haui.mapping.const import ESPCommand
from ...haui.picture.image_program import Rect
from ...haui.utils.page import get_page_class_for_panel, get_page_id_for_panel
from .preview_kwargs import navigation_kwargs
from .sample_data import PREVIEW_ENTITIES
from .sandbox import Sandbox, SimState
from .virtual_app import SandboxItemProxy, VirtualNSPanelHAUI

_LOGGER = logging.getLogger(__name__)


class _RecordingESPHome:
    """The ESPHome controller as a card render sees it: display output is recorded.

    Page switches, sounds and value requests belong to the live display and are
    dropped.
    """

    def __init__(self) -> None:
        self.commands: list[str] = []
        # Set by a stream once its page drew: later output goes there instead,
        # so a page that runs for days keeps no growing list.
        self.on_commands: Callable[[list[str]], None] | None = None

    def send_cmd(self, cmd: str, value: Any = "", force: bool = False) -> None:
        name = cmd if cmd.startswith("esphome.") else f"esphome.{cmd}"
        if name == ESPCommand.SEND_COMMAND:
            commands = [value]
        elif name == ESPCommand.SEND_COMMANDS:
            commands = list(value)
        else:
            return
        if self.on_commands is not None:
            self.on_commands(commands)
        else:
            self.commands.extend(commands)

    def draw_stream_frame(
        self, runs: list[str], *, on_done: Callable[[bool], None] | None = None
    ) -> bool:
        self.draw_runs(runs)
        if on_done:
            on_done(True)
        return True

    def reset_prev_cmd(self) -> None:
        pass

    def draw_runs(self, runs: list[str]) -> None:
        """Record a drawn picture as the ``fill`` commands it is.

        A camera page paints its last frame as part of its render, so the card
        shows the picture the panel shows; the runs are plain ``fill``
        instructions and the browser's simulator paints them like any other.
        """
        if self.on_commands is not None:
            self.on_commands(list(runs))
        else:
            self.commands.extend(runs)

    def publish_detached(self, cmd: str, value: Any = "") -> None:
        """Fire-and-forget actions (the heartbeat) have no live device here."""


class _RenderNavigation:
    """Navigation as a card render sees it: no action moves the live display."""

    page = None
    panel = None
    idle_panel_active = False

    def open_panel(self, *args: Any, **kwargs: Any) -> None:
        pass

    close_panel = open_home_panel = reload_panel = refresh_panel = go_back = open_panel
    open_prev_panel = open_next_panel = open_idle_panel = exit_idle_to_prev_or_home = open_panel


class _RenderBlinker:
    """The shared notification blinker; a refresh redraws the render's own page."""

    def __init__(self, notification: _RenderNotification) -> None:
        self._notification = notification

    @property
    def new_notifications(self) -> bool:
        return bool(self._notification.real.blinker.new_notifications)

    def refresh(self) -> None:
        if self._notification.refresh_fn is not None:
            self._notification.refresh_fn()


class _RenderNotification:
    """Notification state of the shared app; the indicator draws on the render page.

    Registering the blinker callback here keeps the live page's callback.
    """

    def __init__(self, real: Any) -> None:
        self.real = real
        self.refresh_fn: Callable[[], None] | None = None
        self.blinker = _RenderBlinker(self)

    def has_notifications(self) -> bool:
        return bool(self.real.has_notifications())

    def set_blinker_callback(self, refresh_fn: Callable[[], None]) -> None:
        self.refresh_fn = refresh_fn

    def clear_blinker_callback(self) -> None:
        self.refresh_fn = None

    def open_notifications(self) -> None:
        pass


class _RenderSandbox:
    """Read-only sample entities layered over the virtual app for one card render."""

    def __init__(self, real: Sandbox, examples: dict[str, tuple[str, dict[str, Any]]]) -> None:
        self._real = real
        self._examples = examples

    def get(self, entity_id: str) -> SimState | None:
        """Return a fixed example state, falling through to the device sandbox."""
        example = self._examples.get(entity_id)
        if example is not None:
            state, attributes = example
            return SimState(entity_id, state, dict(attributes))
        return self._real.get(entity_id)


class _RenderApp:
    """The shared virtual app as one card render sees it.

    Reads (config, entity states, translations, timers) go to the app. Display
    output is recorded, navigation does nothing and response services are
    prefetched before the page runs: a card changes nothing and never waits for
    an external service on the app's worker.
    """

    def __init__(
        self,
        app: VirtualNSPanelHAUI,
        esphome: _RecordingESPHome,
        service_responses: dict[str, Any],
        example_entities: dict[str, tuple[str, dict[str, Any]]],
        camera_frame: list[str] | None = None,
        pictures: dict[tuple[str, Rect], list[str]] | None = None,
    ) -> None:
        self._app = app
        self._service_responses = service_responses
        self._recorder = esphome
        self._camera_frame = list(camera_frame or [])
        # Pictures planned before the render started, keyed by address and
        # rectangle: a render records what it was given and fetches nothing.
        self._pictures = dict(pictures or {})
        self.sandbox = _RenderSandbox(app.sandbox, example_entities)
        self.controller = {
            **app.controller,
            "esphome": esphome,
            "navigation": _RenderNavigation(),
            "notification": _RenderNotification(app.controller["notification"]),
        }

    def __getattr__(self, name: str) -> Any:
        return getattr(self._app, name)

    def item_exists(self, entity_id: str) -> bool:
        return self.sandbox.get(entity_id) is not None

    def get_item(self, entity_id: str) -> SandboxItemProxy:
        # Item service calls come back through this view, so they are filtered too.
        return SandboxItemProxy(self, entity_id)  # type: ignore[arg-type]

    def call_service(
        self,
        service: str,
        return_response: bool = False,
        raise_on_error: bool = False,
        **kwargs: Any,
    ) -> Any:
        if not return_response:
            _LOGGER.debug("Card render skipped service call %s", service)
            return None
        return self._service_responses.get(service)

    # A card render draws the page, not a stream: the camera page paints the
    # device's last frame as part of that render (``camera_frame``), and nothing is
    # fetched from Home Assistant here. A page that has no frame yet writes
    # nothing into its picture area, which is also what the panel shows before its
    # first frame.
    def camera_page_frame(self) -> list[str]:
        """The device's last camera frame, as the render was given it."""
        return list(self._camera_frame)

    def repaint_camera_page_frame(self) -> None:
        """Record the picture the device holds, so the card replays it.

        A card has no stream to ask: a render is one pass, so the frame the
        device's stream last painted whole is what its page shows.
        """
        if self._camera_frame:
            self._recorder.draw_runs(self._camera_frame)

    def request_camera_page_picture(self) -> None:
        """A render never asks the panel to paint: it only replays what it received."""

    def start_camera_page_stream(self, **kwargs: Any) -> None:
        """A render never starts a stream: it would fetch and paint on a real panel."""

    def paint_rect(self, rect: Any) -> None:
        """A render paints nothing onto a display, so nothing else owns that area."""

    def stop_camera_page_stream(self) -> None:
        """Nothing was started, so nothing is stopped."""

    def request_picture(self, url: str, rect: Any, on_done: Any) -> None:
        """Replay the program planned for this picture; never fetch one.

        A card repaints from the page's own commands, and nothing here may reach
        the network or the app's worker: an info page's picture is planned
        before the render starts (``panel_cards._async_info_picture``) and a
        cover's is the one the panel painted whole (``CoverPrograms``), so a
        card of a media page shows the sleeve the panel shows. A picture neither
        source has is no picture here either - the page is told so and stands
        its own content in for it, so the answer is always given (an unanswered
        request would leave the sleeve the picture's for ever).
        """
        runs = self._pictures.get((url, rect))
        if runs is None:
            runs = self._app.cover_program(url, rect)
        # The page draws its own output first: on the device the fills arrive a
        # moment after the page's commands, so the hide the page leaves to
        # ``rec_cmd`` lands before them. That order matters - hiding a widget
        # repaints its rectangle and would cut the picture straight back out
        # (``vis`` in the simulator clips the fills under the widget the same way).
        self._app.dispatch(on_done, list(runs or []), None)

    def request_camera_picture(self, entity_id: str, rect: Any, quality: Any, on_done: Any) -> None:
        """Replay the frame planned for this camera; never fetch one.

        A notification that shows its camera as a still asks here. The frame the
        render was given is exactly that snapshot - every camera picture of a
        notification popup is planned before the render starts
        (``panel_cards._async_camera_frame``) - so the card shows the picture the
        panel would paint, and a camera that did not answer leaves the area empty.
        """
        self._app.dispatch(on_done, list(self._camera_frame), None)

    def remember_cover(self, url: str, rect: Any, runs: list[str]) -> None:
        """A render confirms nothing: the device's own cache is not its to write."""


class _StreamApp(_RenderApp):
    """The shared virtual app as a dashboard card's home stream sees it.

    Unlike a card render it shows what the device would: Home Assistant's
    real states, never the editor's simulated ones. Queries that return data
    (weather forecasts) reach Home Assistant, so a page that runs for days
    stays current; the pages submit those off the worker. Every other service
    call is still dropped.
    """

    def __init__(self, app: VirtualNSPanelHAUI, esphome: _RecordingESPHome) -> None:
        super().__init__(app, esphome, {}, {})
        self.sandbox = _RenderSandbox(Sandbox(app.read_real_state), {})

    def call_service(
        self,
        service: str,
        return_response: bool = False,
        raise_on_error: bool = False,
        **kwargs: Any,
    ) -> Any:
        if not return_response:
            return super().call_service(service, return_response, raise_on_error, **kwargs)
        return self._app.call_service(service, return_response, raise_on_error, **kwargs)


class _PanelRender:
    """One panel rendered on a page of its own; create, start and stop on the app's worker.

    The page runs its full lifecycle as navigation would drive it. Commands sent
    while the page load is prepared come ``before`` the page switch, as on the
    device (the theme colours and a picture background must be set before the
    page loads); the rest follow it.
    """

    def __init__(
        self,
        app: VirtualNSPanelHAUI,
        panel_config: dict[str, Any],
        kwargs: dict[str, Any],
        service_responses: dict[str, Any],
        *,
        stream: bool = False,
        camera_frame: list[str] | None = None,
        pictures: dict[tuple[str, Rect], list[str]] | None = None,
    ) -> None:
        panel_type = panel_config.get("type", "")
        page_id = get_page_id_for_panel(panel_type)
        page_class = get_page_class_for_panel(panel_type)
        if page_id is None or page_class is None:
            raise ValueError(f"Unknown panel type: {panel_type!r}")
        self.page_id = page_id
        self._esphome = _RecordingESPHome()
        view = (
            _StreamApp(app, self._esphome)
            if stream
            else _RenderApp(
                app,
                self._esphome,
                service_responses,
                PREVIEW_ENTITIES if not panel_config.get("key") else {},
                camera_frame,
                pictures,
            )
        )
        kwargs = navigation_kwargs(view, kwargs)
        self._panel = HAUIPanel(view, panel_config)  # type: ignore[arg-type]
        self._panel.apply_kwargs(kwargs)
        # Timer samples live in panel state rather than config options.
        if panel_type == "timer" and not panel_config.get("key"):
            self._panel.set_state(
                "timer",
                {
                    "timer_time": datetime.now(),
                    "timer_minutes": 12,
                    "timer_seconds": 34,
                    "timer_handle": None,
                    "timer_countdown": False,
                    "timer_paused": False,
                    "timer_active": False,
                    "timer_switch": True,
                },
            )
        self._page = page_class(view, {"page_id": page_id})  # type: ignore[arg-type]
        self.before: list[str] = []

    @property
    def commands(self) -> list[str]:
        return self._esphome.commands

    def start(self) -> None:
        self._page.prepare_page_load(self._panel)
        self.before = list(self._esphome.commands)
        self._esphome.commands.clear()
        self._page.start()
        self._page.set_panel(self._panel)

    def stream_to(self, on_commands: Callable[[list[str]], None] | None) -> None:
        """Hand the page's later output to ``on_commands`` instead of keeping it."""
        self._esphome.on_commands = on_commands

    def stop(self) -> None:
        # set_panel(None) stops the panel: its listeners, timers and debounces.
        self._page.set_panel(None)
        self._page.stop()
