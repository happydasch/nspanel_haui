from __future__ import annotations

from collections import deque
from collections.abc import Callable
from itertools import islice
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from ...hub.adapter import ESPHomeProxy
    from ...hub.app import NSPanelHAUI

from ..abstract.haui_base import HAUIBase
from ..abstract.haui_event import HAUIEvent
from ..mapping.const import ALL_CMD, ALL_RECV, ESP_NS_EVENT, ESPAction
from ..picture.draw_wire import (
    DRAW_FORMAT_PACKED,
    LEGACY_SLICE_RUNS,
    RUN_MS_CEILING,
    display_run,
    draw_format,
    draw_pipeline,
    draw_slice_chars,
    pack_program,
    program_slices,
    run_packer,
)
from ..picture.image_program import Rect
from ..picture.image_stream import MAX_PAINT_RUNS

#: Seconds a slice gets on top of its own drawing time before the hub sends the
#: next one without a report: a fence lost to a busy event loop must not wedge
#: the rest of the image.
DRAW_SLICE_GRACE: float = 2.0

#: Programs a pipelining panel may have in flight: the one it streams and the one
#: it holds (``image.yaml``). A third would only wait in the hub instead of in the
#: panel, and the fence of each program still has to come back (``draw_pipeline``).
DRAW_PIPELINE_DEPTH: Final = 2

#: Highest program number the hub hands out before it starts over. The panel keeps
#: it in a C++ ``int``, and 0 is "a program without a number" (a legacy
#: ``draw_runs``), so the counter restarts at 1 - at the panel's rate a wrap takes
#: a decade, but an overflow into negative numbers would match no report at all.
MAX_DRAW_SEQ: Final = 2_000_000_000

#: Fills the page replay holds before its oldest ones are dropped. It has to hold one
#: whole program the hub may send - a camera's whole paint is bounded by
#: ``image_stream.MAX_PAINT_RUNS`` - plus the page's own widget commands. A bound below
#: one program trims the picture while it is being recorded: the replay then has holes,
#: ``picture_commands`` refuses to describe the area, and a Live viewer or a card is
#: seeded with nothing at all (``_trim_replay`` clears ``_replay_whole``).
REPLAY_PAGE_FILLS: Final = 4000
REPLAY_FILLS: Final = MAX_PAINT_RUNS + REPLAY_PAGE_FILLS


class HAUIESPHomeController(HAUIBase):
    """ESPHome controller for device communication via ESPHome native API.

    Provides access to ESPHome native API functionality for device communication.
    """

    def __init__(
        self,
        app: NSPanelHAUI,
        config: dict[str, Any],
        esp_api: ESPHomeProxy,
        event_callback: Any,
    ) -> None:
        """Initialize ESPHome controller.

        Args:
            app (NSPanelHAUI): App
            config (dict): Config for controller
            esp_api (ESPHomeProxy): ESPHome native API bridge
            event_callback (method): Callback for events
        """
        super().__init__(app, config)
        self.esphome = esp_api
        self.prev_cmd: tuple[str, str] | None = None
        # What the shown page was sent since it loaded: target -> last command.
        self._page_commands: dict[str, str] = {}
        # The fills among them, with the rectangle each paints and the number it
        # was written with, in the order they were last written: what bounds the
        # replay (``_trim_replay``), and what a pass prunes by (``_forget_covered``).
        self._fills: dict[str, tuple[tuple[int, int, int, int], int]] = {}
        # The number the last recorded fill was given.
        self._fill_seq = 0
        self._fill_seq = 0
        #: The last ``_fill_seq`` the replay dropped for room. A pass that painted while
        #: this moved lost fills of its own, so it cannot claim its area is whole.
        self._trimmed_through = 0
        # The rectangle a completed whole pass has repainted since the fills were
        # last trimmed: what the replay still describes completely, if anything.
        self._replay_whole: tuple[int, int, int, int] | None = None
        self._event_callback = event_callback
        self._device_names: list[str] = []
        # Slices of a draw pass still to send, and the timer that sends the next
        # one if its fence never reports (see ``_start_draw``).
        self._draw_slices: list[list[str]] = []
        self._draw_timer: str | None = None
        #: The programs a pipelining panel has and has not reported: ``(seq, runs)``,
        #: oldest first. The display streams the first and holds the one after it,
        #: and each report names which of them it is (``draw_pipeline``).
        self._draw_programs: deque[tuple[int, list[str]]] = deque()
        #: The last number handed to a program; 0 means none was ever sent.
        self._draw_seq = 0
        #: Whether the pass in flight is being sent one program ahead, so a plain
        #: ``draw_runs`` slice is never matched against a numbered report.
        self._draw_pipeline_on = False
        #: The pass being drawn, so a slice the panel failed can be re-sent once.
        self._draw_runs: list[str] = []
        self._draw_in_flight: list[str] = []
        #: The rectangle the pass being drawn repaints - its first fill, or the
        #: rectangle a caller declared (``covers``) - so a completed pass can say
        #: which area the replay describes completely again (``picture_commands``).
        self._draw_whole: tuple[int, int, int, int] | None = None
        #: The ``_fill_seq`` a pass that declares its own coverage found when it
        #: started: what the replay held then is what it may drop when it
        #: completes. A fill written while the pass ran is never one of them - that
        #: paint came after this one.
        self._draw_replay_before: int | None = None
        self._draw_external = False
        self._draw_done: Callable[[bool], None] | None = None
        self._draw_retried = False
        self._draw_old_firmware_warned = False
        #: Passes that may not be on the display: a slice the panel never took, a
        #: slice it refused twice, a pass another pass cut short. What arrived stays
        #: on the screen, so a camera stream that owns the rectangle has to paint it
        #: whole again instead of sending deltas against a picture the panel no
        #: longer shows (``draw_failures``).
        self._draw_failures = 0
        #: The packing the panel's firmware decodes, fixed per program: format 1
        #: takes the display instructions, 2 the base-36 runs (``draw_wire``).
        self._draw_pack: Callable[[str], str] = display_run

        # Build list of configured device names
        devices = self.config.get("devices", [])
        device_name = self.config.get("device_name", "")

        if not device_name and not devices:
            self.log(
                "Neither device_name nor devices configured in ESPHome config",
                level="ERROR",
            )
            raise ValueError("device_name is required when no devices list is configured")

        if devices:
            for device in devices:
                name = device.get("name", "")
                if name:
                    self._device_names.append(name)
        if not self._device_names and device_name:
            self._device_names = [device_name]

    # part

    def start_part(self) -> None:
        """Starts the part."""
        # Listen for the single static event type used by all device events
        self.esphome.listen_event(self.callback_event, ESP_NS_EVENT)
        self.log(f"Listening for ESPHome events (devices: {self._device_names})")

    def stop_part(self) -> None:
        """Stops the part.

        Cancels all ESPHome event bus listeners registered during start_part.
        """
        self.cancel_draw()
        self.esphome.cancel_listen_events()

    # public

    def send_cmd(self, cmd: str, value: str | dict | list = "", force: bool = False) -> None:
        """Sends a command to the device(s) via ESPHome native API.

        Commands are broadcast to all discovered ESPHome devices.

        Args:
            cmd (str): Command name (with or without esphome. prefix).
            value: Value for command. Passed as-is (str/dict/list).
            force (bool, optional): Force sending the same command.
                Defaults to False.
        """
        # Strip esphome. prefix for the JSON payload - ESPHomeProxy expects
        # unprefixed names (e.g., "send_command", not "esphome.send_command")
        bare_cmd = cmd.removeprefix("esphome.")

        if f"esphome.{bare_cmd}" not in ALL_CMD:
            self.log(f"Unknown command {cmd} received. content: {value}", level="WARNING")

        if value is None:
            value = ""

        if bare_cmd == ESPAction.DRAW_RUNS:
            self._start_draw(value)
            return

        # Dedup only single commands; batches are deduped in haui_base and
        # transport dedup would drop chunks.
        dedup_key = (bare_cmd, value if isinstance(value, str) else str(value))
        if (
            bare_cmd not in (ESPAction.SEND_COMMANDS, ESPAction.DRAW_RUNS)
            and not force
            and self.prev_cmd == dedup_key
        ):
            self.log(
                f"Dropping identical consecutive message: {bare_cmd}/{value}",
                level="WARNING",
            )
            return

        self.log(f"Publishing command: {bare_cmd}", level="DEBUG")
        published = self.esphome.publish(bare_cmd, value)
        if bare_cmd == ESPAction.GOTO_PAGE:
            # A page switch ends a draw in flight - the firmware stops its own
            # stream at the same point - and the display loads the page's
            # compiled widgets again.
            if published:
                self.cancel_draw()
                self._page_commands.clear()
                self._fills.clear()
                # The display loads the page's compiled widgets: nothing the
                # replay describes is on it any more.
                self._replay_whole = None
        elif published and bare_cmd == ESPAction.SEND_COMMAND:
            self._record_page_command(str(value))
        elif published and bare_cmd == ESPAction.SEND_COMMANDS:
            for command in value if isinstance(value, list) else [value]:
                self._record_page_command(str(command))
        if published and bare_cmd in (
            ESPAction.SEND_COMMAND,
            ESPAction.SEND_COMMANDS,
            ESPAction.GOTO_PAGE,
        ):
            self.app.publish_preview_output(bare_cmd, value)
        # Only a command the device got may hold back the same one next time.
        if published:
            self.prev_cmd = dedup_key

    def publish_detached(self, cmd: str, value: str | dict | list = "") -> None:
        """Send a command without waiting for it and without touching the worker.

        Same command names as ``send_cmd`` (the ``esphome.`` prefix is
        stripped), but the command is executed fire-and-forget straight on the
        event loop: it neither waits for the device nor queues behind work on
        the app's worker thread. Only for high-frequency liveness traffic —
        the hub→device heartbeat — which must not be delayed by renders or
        update checks.

        Args:
            cmd (str): Command name (with or without esphome. prefix).
            value: Value for command.
        """
        if value is None:
            value = ""
        self.esphome.publish_detached(cmd.removeprefix("esphome."), value)

    def page_commands(self, *, exclude: Rect | None = None) -> list[str]:
        """The display commands the shown page was sent since it loaded.

        Only the last write to each target is kept (an attribute, a widget's
        ``vis`` or ``tsw``; any other command is its own target), in the order
        of those last writes. Replayed on the freshly loaded page, after the
        page's ``load_commands``, they end on the screen the panel shows: what
        the Live preview gives a viewer that attaches to a shown page.

        Args:
            exclude: Leave out the fills inside this rectangle - a page that
                paints its area from a picture the stream owns replays them
                through ``picture_commands`` instead.
        """
        if exclude is None:
            return list(self._page_commands.values())
        area = (exclude.x, exclude.y, exclude.w, exclude.h)
        return [
            command
            for command in self._page_commands.values()
            if (rect := _fill_rect(command)) is None or not _covers(area, rect)
        ]

    def picture_commands(self, x: int, y: int, w: int, h: int) -> list[str]:
        """Replay the confirmed fills contained in a panel's picture area.

        Empty when the replay can no longer describe that area whole: the oldest
        fills were dropped for room since a pass painted it, so what is left has
        holes in it. A viewer asks the stream that owns the area for a whole paint
        instead - a delta's worth of leftovers is not a picture.
        """
        area = (x, y, w, h)
        if self._replay_whole is None or not _covers(self._replay_whole, area):
            return []
        return [
            command
            for command in self._page_commands.values()
            if (rect := _fill_rect(command)) is not None and _covers(area, rect)
        ]

    def _record_page_command(self, command: str, *, own_draw: bool = False) -> None:
        """Record one display command for the page replay.

        Args:
            command: The display command the panel took.
            own_draw: This fill is part of a draw program this controller sent, so
                whoever owns its rectangle is not told about it. Every other fill
                is a program from elsewhere - a page's own script, a service image
                - and the stream that owns that area must paint it whole again
                instead of sending deltas against a picture the panel no longer
                shows (``app.paint_rect``).
        """
        rect = _fill_rect(command)
        # A different colour at exactly the same position overwrites the same
        # pixels. The latest write keeps its position relative to widget paints.
        target = f"fill {rect}" if rect is not None else command_target(command)
        self._page_commands.pop(target, None)
        self._page_commands[target] = command
        if rect is not None:
            self._fills.pop(target, None)
            self._fill_seq += 1
            self._fills[target] = (rect, self._fill_seq)
            self._trim_replay()
            if not own_draw:
                self.app.paint_rect(Rect(*rect))

    def _forget_page_command(self, target: str) -> None:
        """Drop a recorded command, and the fill that claims its pixels with it."""
        self._page_commands.pop(target, None)
        self._fills.pop(target, None)

    def _forget_covered(
        self, cover: tuple[int, int, int, int], *, written_by: int | None = None
    ) -> None:
        """Drop the recorded fills that a later paint covered whole.

        Args:
            cover: The rectangle painted after them, in display pixels.
            written_by: Restrict this to fills written at or before that
                ``_fill_seq`` - what the replay held when a pass that declares its
                own coverage started - so a fill written while the pass ran is never
                dropped for a paint that preceded it.
        """
        for target, (rect, written) in list(self._fills.items()):
            if written_by is not None and written > written_by:
                continue
            if _covers(cover, rect):
                self._forget_page_command(target)

    def _trim_replay(self) -> None:
        """Keep the replay the size of a picture, not of a whole stream.

        A camera's normal frames are deltas; a full paint is a pass of slices,
        covering the rectangle, so every distinct fill rectangle a moving scene
        produces would stay in the replay for the length of the stream - and a
        late viewer is sent all of it in one message. The oldest fills go first,
        which is what a picture needs least.
        """
        overflow = len(self._fills) - REPLAY_FILLS
        if overflow <= 0:
            return
        dropped = list(islice(self._fills, overflow))
        for target in dropped:
            written = self._fills.get(target)
            if written is not None:
                self._trimmed_through = max(self._trimmed_through, written[1])
            self._forget_page_command(target)
        # The fills that just went may have been part of what a pass painted
        # whole: what a viewer replays may now have holes, so it asks for a paint.
        self._replay_whole = None

    def _confirm_draw_slice(self, confirmed: list[str] | None = None) -> None:
        """Record and mirror exactly the decoded slice the panel confirmed.

        Args:
            confirmed: The runs of the program that reported, when a pipelined pass
                has two outstanding and ``_draw_in_flight`` holds only the newer
                one. Defaults to the slice just sent.
        """
        if confirmed is None:
            runs, self._draw_in_flight = self._draw_in_flight, []
        else:
            runs, self._draw_in_flight = list(confirmed), []
        if not runs:
            return
        if cover := _fill_rect(runs[0]):
            # Only the actual opaque first fill proves coverage. A bounding box
            # around sparse fills (or a partly sent image) can contain holes. A
            # pass repaints what its first fill covers whether or not it is a
            # whole one, so this applies to every pass, not only a full paint -
            # and it compares the stored rectangles, never the commands.
            self._forget_covered(cover)
        for run in runs:
            self._record_page_command(run, own_draw=True)
        self.app.publish_preview_output(ESPAction.DRAW_RUNS, runs, external=self._draw_external)

    def cancel_draw(self) -> None:
        """Stop the draw pass in flight: a page switch owns the display now.

        The slice already on the panel finishes painting (the firmware stops
        after the band it queued), and any report it still sends is ignored
        because no pass is remembered. Used when the hub sends a page switch, as
        the backstop for one the display reports (``_handle_page_event`` cancels
        before the page render starts), and when a camera stream's rectangle stops
        being the picture the page shows (``cancel_stream_draw``).
        """
        self._finish_draw(False)

    def cancel_stream_draw(self) -> bool:
        """Drop the rest of a pass a camera stream sent, leaving other images alone.

        A stream's pass draws one rectangle, and a pass is seconds of bands. When
        the page changes that rectangle - an enlarged picture that gives the page
        its buttons back, another camera, another density - the slices still to
        send describe a picture nobody is going to look at, and they would paint
        bands of it over the layout that replaced it for as long as the whole pass
        took. The slice already on the panel finishes (the firmware stops after
        the band it queued), and the stream that owns the new rectangle paints it
        whole, into a display that is free because this did not leave it drawing.

        Only a stream's own pass: a service image or a page's own draw is a
        picture somebody asked for, and only the next pass cuts it short
        (``_start_draw``).

        Returns:
            Whether a pass was cut short.
        """
        # Only ``draw_stream_frame`` passes an ``on_done``: nobody is waiting for a
        # service image or a page's own draw, and neither is this stream's.
        if not self.drawing or self._draw_done is None:
            return False
        self.cancel_draw()
        return True

    def _finish_draw(self, ok: bool) -> None:
        self._cancel_timer("_draw_timer")
        self._draw_slices.clear()
        self._draw_runs = []
        self._draw_in_flight = []
        # A pipelining panel holds one program behind the one it streams. Every
        # way a pass ends other than through its last report leaves that program
        # in the panel's memory, and it would start on the next fence and paint a
        # picture nobody owns any more - so it is dropped here, before the caller
        # that ended this pass can send anything else.
        outstanding = bool(self._draw_programs)
        self._draw_programs.clear()
        pipelined, self._draw_pipeline_on = self._draw_pipeline_on, False
        whole, self._draw_whole = self._draw_whole, None
        before, self._draw_replay_before = self._draw_replay_before, None
        if ok and whole is not None:
            # The pass arrived whole: every pixel of its area has a colour in the
            # replay now, whatever it painted over went with it. A pass that
            # declared its own coverage says that area itself, and drops what the
            # replay held there before it started - every span of the picture is a
            # fill of its own, so no first fill speaks for the pass.
            #
            # Unless the pass outgrew the replay: a program bigger than the bound drops
            # its own oldest fills while it is recorded, and claiming the area whole
            # would hand a Live viewer a picture with holes in it. Nothing claims then,
            # so ``picture_commands`` says so and the viewer asks for a smaller pass.
            if self._trimmed_through > self._draw_trim_before:
                self._replay_whole = None
            else:
                if before is not None:
                    self._forget_covered(whole, written_by=before)
                self._replay_whole = whole
        if outstanding and pipelined:
            self._drop_pipeline_queue()
        done, self._draw_done = self._draw_done, None
        if done is not None:
            done(ok)

    def _fail_draw(self) -> None:
        self._draw_failures += 1
        self._finish_draw(False)

    def _draw_packer(self) -> Callable[[str], str]:
        """The packing this panel's firmware decodes (``draw_wire.draw_format``).

        Read from the handshake, not from the version: firmware 1 streams the
        display instructions, 2 the base-36 runs, 3 one base-62 number per run, and
        a panel that reports nothing predates the field and takes the instructions.
        Sending the wrong one paints nothing at all - the firmware refuses every
        run it cannot decode - so this is the one thing a draw must not guess.
        """
        return run_packer(self._draw_format())

    def _draw_format(self) -> int:
        """The ``draw_format`` the panel's firmware reported (1 when it says nothing)."""
        info = self.app.device.device_info or {}
        return draw_format(info.get("draw_format"))

    def _start_draw(
        self,
        value: str | dict | list,
        *,
        full: bool = True,
        covers: Rect | None = None,
        external: bool = False,
        on_done: Callable[[bool], None] | None = None,
    ) -> bool:
        """Paint a pass of ``fill`` instructions, one slice at a time.

        A pass is far longer than one API message and far bigger than the
        panel's heap, so it is cut into slices (``draw_wire.program_slices``)
        that the firmware stages one after another: the panel reports a slice
        when its last run is on the wire and the next one follows
        (``on_draw_report``). The picture therefore appears in bands while RAM
        stays the size of a single slice.

        The whole pass is kept for retries, but only confirmed slices enter
        the page replay or reach Live. The same path handles still images and
        camera deltas, including viewers that attach during a pass.

        A pass repaints the rectangle its first fill covers, which is how a still
        picture is planned (one clear, then the blocks). A camera stream's whole
        paint paints the picture without a clear in front of it, so its first fill
        is a block of the picture: the stream declares the area instead
        (``covers``), and the replay drops what the completed pass painted over.

        Returns:
            Whether the pass was accepted for drawing. A pass the display cannot
            take - a TFT install owns it, which no caller may write into - is
            refused here rather than sliced and sent into the transfer.
        """
        if self._display_busy():
            self.log(
                f"Dropped {len(value) if isinstance(value, list) else 1} draw run(s) "
                "during a TFT install",
                level="DEBUG",
            )
            self._fail_draw()
            return False
        runs = [str(run) for run in (value if isinstance(value, list) else [value])]
        if not runs:
            return False
        if self.drawing:
            # A new pass replaces the one in flight: the firmware stops its own
            # stream, so the picture keeps whatever of the old pass arrived and
            # nothing of the rest. Whoever owned that rectangle must repaint it.
            self._fail_draw()
        self._draw_runs = runs
        self._draw_done = on_done
        self._draw_retried = False
        # What the replay had dropped before this pass started: a pass that outgrows the
        # replay drops fills of its own, and then it must not claim its area is whole
        # (``_finish_draw``) - a viewer would replay a picture with holes in it.
        self._draw_trim_before = self._trimmed_through
        if covers is not None:
            self._draw_whole = (covers.x, covers.y, covers.w, covers.h)
            self._draw_replay_before = self._fill_seq
        else:
            self._draw_whole = _fill_rect(runs[0]) if full else None
            self._draw_replay_before = None
        self._draw_external = external
        if self._draw_format() < DRAW_FORMAT_PACKED:
            self._warn_about_an_old_firmware()
        self._plan_draw_slices()
        return True

    @property
    def drawing(self) -> bool:
        """Whether a program is still on its way to the display.

        True from the first slice to the report that ends the last one, which is
        what a stream checks before sending a frame: the firmware restarts its
        own program on a new call, so a frame sent into a busy draw would cut the
        previous one short instead of following it. A pipelining panel's programs
        count too - they are with the display, owed a fence.
        """
        return bool(self._draw_slices or self._draw_runs or self._draw_programs)

    @property
    def draw_failures(self) -> int:
        """How many passes may have left the panel's picture incomplete.

        Counts every pass the display did not get whole: a slice the panel never
        took, a slice it refused twice, a pass another pass cut short. The runs
        that did arrive stay on the screen, so the panel now shows part of a
        picture nobody meant to paint there - a camera stream compares this
        counter and paints its rectangle whole again instead of sending deltas
        against a picture the panel no longer shows.
        """
        return self._draw_failures

    def draw_overlay(self, runs: list[str], *, rect: Rect | None = None) -> None:
        """Paint a service image, which also belongs on a matching sandbox panel.

        Args:
            runs: ``fill`` instructions, in the order they paint.
            rect: The rectangle the program paints, when it is one the caller
                knows. Whoever owns that area on the display - a camera stream -
                is told, so a picture it holds there is painted whole again
                instead of being left with a hole in it (``app.paint_rect``).
        """
        if self._display_busy():
            return
        if self._start_draw(runs, external=True) and rect is not None:
            self.app.paint_rect(rect)

    def draw_stream_frame(
        self,
        runs: list[str],
        *,
        full: bool = True,
        covers: Rect | None = None,
        external: bool = False,
        on_done: Callable[[bool], None] | None = None,
    ) -> bool:
        """Draw a frame; commit the planner only after all of its slices drain.

        Args:
            runs: ``fill`` instructions, in the order they paint.
            full: Whether the pass repaints its whole area, rather than a delta.
            covers: That area, when the caller knows it and the pass paints it
                without a covering first fill - a camera stream's whole paint
                (see ``_start_draw``).
            external: Whether the picture also belongs on a matching sandbox panel.
            on_done: Receives whether the complete pass was painted.

        Returns:
            Whether the pass was accepted (see ``_start_draw``).
        """
        return self._start_draw(runs, full=full, covers=covers, external=external, on_done=on_done)

    def _warn_about_an_old_firmware(self) -> None:
        """Say once why a detailed image may lose runs on this panel.

        A firmware that reports ``draw_format`` 1 streams a pass at the pacer's
        fixed pace instead of waiting for the display to acknowledge each run,
        and a hairline ``fill`` (one per display pixel, which is what a detailed
        image is made of) takes the display longer than that pace. Its receive
        buffer then overflows and the instructions in flight are lost or
        truncated - the picture gets thin gaps and stray coloured strips, and the
        panel reports success anyway, because every run was handed to the queue.
        """
        if self._draw_old_firmware_warned:
            return
        self._draw_old_firmware_warned = True
        self.log(
            "draw_runs: this panel runs a firmware without the acknowledged draw "
            "(draw_format 1), which streams a pass faster than the display takes "
            "it; a detailed image can lose runs. Update the panel's firmware.",
            level="WARNING",
        )

    def _plan_draw_slices(self) -> None:
        """Cut the remembered pass into slices for this panel and start sending.

        Two things bound a slice, both the firmware's: the format it decodes sets
        the characters per run and the cap that fits its heap (``draw_slice_chars``),
        and a panel without the acknowledged draw needs slices cut short by run
        count - it streams a slice at the pacer's fixed pace, and the display has
        to have caught up before the next one lands, or its receive buffer overruns
        and runs are lost (``draw_wire.LEGACY_SLICE_RUNS``).

        A re-sent pass halves its cap: the panel refused the pass it was given, and
        a slice that did not fit a fragmented heap fits a smaller one.
        """
        runs = self._draw_runs
        max_chars = draw_slice_chars(self._draw_format())
        if self._draw_retried:
            max_chars //= 2
        self._cancel_timer("_draw_timer")
        self._draw_pack = self._draw_packer()
        # A re-sent pass owes no report to the programs of the one it replaces, so
        # none of their numbers may match one of theirs.
        self._draw_programs.clear()
        legacy = self._draw_format() < DRAW_FORMAT_PACKED
        slices = program_slices(
            runs,
            max_chars=max_chars,
            pack=self._draw_pack,
            max_runs=LEGACY_SLICE_RUNS if legacy else None,
        )
        self.log(
            f"draw_runs: {len(runs)} run(s), {len(slices)} slice(s) of at most "
            f"{max_chars} characters, {self._draw_pack(runs[0])!r} to start",
            level="DEBUG",
        )
        self._draw_slices = slices
        self._draw_pipeline_on = self._pipelining()
        self._send_draw_slice()

    def _pipelining(self) -> bool:
        """Whether this pass may be sent one program ahead (``draw_pipeline``).

        Only a pass whose owner waits for its fence: a camera frame hands over an
        ``on_done`` and drops a frame that arrives mid-pass, so its rate waits on
        the fence of every program, and a page's picture hands one over too - it is
        how the page knows the pass it is painting has ended, which is what lets it
        cut that pass when its content goes (``InfoPage._drop_picture``). A pass
        nobody waits for - a service image - keeps the one-at-a-time path: its
        slices are seconds apart and nothing polls them. A firmware that reports
        neither the packed format nor the queue is never sent one ahead.
        """
        if self._draw_done is None or self._draw_format() < DRAW_FORMAT_PACKED:
            return False
        info = self.app.device.device_info or {}
        return draw_pipeline(info.get("draw_pipeline"))

    def _send_draw_slice(self) -> None:
        """Send the next slice, and arm the timer that covers a lost report.

        Both transports answer a slice with a fence (``esphome.res_draw``): the
        panel reports when its last run is on the wire, and the virtual firmware
        does the same after the time the fills would take. There is no shortcut
        for the simulator, or the preview would never see a busy display or a
        refused slice - the two states the panel lives in.

        A pipelining panel gets its programs a lookahead at a time
        (``_send_pipelined_slices``); the panel then never idles between two
        programs of one pass.
        """
        self._cancel_timer("_draw_timer")
        if self._draw_pipeline_on:
            self._send_pipelined_slices()
            return
        if not self._draw_slices:
            return
        runs = self._draw_slices.pop(0)
        if not self._publish_slice(runs):
            return
        # The slice as display instructions, which is what this is: the program was
        # packed from ``runs``, so inside, the two forms are the same slice. It is
        # what a confirmed slice enters the replay as (``_confirm_draw_slice``).
        self._draw_in_flight = list(runs)
        self._arm_draw_timer(runs)

    def _send_pipelined_slices(self) -> None:
        """Keep ``DRAW_PIPELINE_DEPTH`` programs with the panel, and arm the fence.

        The panel streams one program and holds the next, so the hub hands over
        the following program as soon as this one was accepted instead of after
        its fence: the display goes from one program straight into the next, and
        the fence of each comes back while the next one paints.
        """
        while self._draw_slices and len(self._draw_programs) < DRAW_PIPELINE_DEPTH:
            runs = self._draw_slices.pop(0)
            # The number wraps, so a panel that streams for weeks never sends one
            # the firmware's own int would overflow.
            self._draw_seq = self._draw_seq % MAX_DRAW_SEQ + 1
            seq = self._draw_seq
            if not self._publish_slice(runs, seq=seq):
                return
            self._draw_programs.append((seq, list(runs)))
        if self._draw_programs:
            # The oldest program is what the panel is painting now.
            self._arm_draw_timer(self._draw_programs[0][1])

    def _publish_slice(self, runs: list[str], seq: int | None = None) -> bool:
        """Pack one slice and hand it to the panel, numbering it when it is pipelined.

        The two actions differ only in their payload - ``draw_runs`` takes the
        program, ``draw_queue`` the program and its number - so the packing, the
        line naming the slice and a refusal that fails the pass are here once.

        Args:
            runs: The slice, as display instructions.
            seq: The program's number, on a panel that takes one ahead.

        Returns:
            Whether the panel took it.
        """
        program = pack_program(runs, pack=self._draw_pack)
        label = "" if seq is None else f"program {seq}, "
        self.log(
            f"draw_runs: {label}{len(runs)} run(s), {len(program)} characters, "
            f"{len(self._draw_slices)} slice(s) to go",
            level="DEBUG",
        )
        data: Any = program if seq is None else {"program": program, "seq": seq}
        action = ESPAction.DRAW_RUNS if seq is None else ESPAction.DRAW_QUEUE
        if not self.esphome.publish(action, data):
            self.log(
                "draw_runs: the panel did not take a slice; the rest is dropped",
                level="WARNING",
            )
            self._fail_draw()
            return False
        return True

    def _arm_draw_timer(self, runs: list[str]) -> None:
        """Wait for one program's fence, and give up on it eventually."""
        expected = len(runs) * RUN_MS_CEILING / 1000
        self._draw_timer = self.app.run_in(self._draw_slice_timeout, expected + DRAW_SLICE_GRACE)

    def _drop_pipeline_queue(self) -> None:
        """Tell a pipelining panel to forget the program it holds."""
        if not self.esphome.publish(ESPAction.DRAW_CANCEL):
            self.log("draw_runs: the panel did not take the queue cancel", level="DEBUG")

    def _draw_slice_timeout(self, _kwargs: dict[str, Any] | None = None) -> None:
        """Release a timed-out draw, or let a still image finish its other slices."""
        self._draw_timer = None
        if not self._draw_runs:
            return
        if self._draw_done is not None or not self._draw_slices:
            # A camera's next delta needs a confirmed baseline, not a guessed one.
            self.log("draw_runs: no report for a slice; the draw is dropped", level="WARNING")
            self._fail_draw()
            return
        self.log(
            "draw_runs: no report for a slice within its drawing time; sending the next one",
            level="WARNING",
        )
        self._send_draw_slice()

    def on_draw_report(self, ok: bool, *, runs: int | None = None, seq: int | None = None) -> None:
        """esphome.res_draw - a program is through: send the next one.

        Args:
            ok: Whether the panel took every run of the program. A refused one
                means the runs are missing from the picture it paints - a lost
                acknowledgment or an overrun display drops them - so the whole
                pass is re-sent once from its first run instead of leaving a
                picture with gaps in it. Only a second failure drops the rest.
            runs: How many runs the firmware sent, when the report provides it.
            seq: Which program the report belongs to, on a panel that takes one
                ahead (``draw_pipeline``); ``None`` from a firmware without it.
        """
        if not self._draw_runs and not self._draw_slices and not self._draw_programs:
            # A report from a pass that was cancelled (a page switch) or already
            # finished on its last slice: there is nothing to advance.
            self.log(
                "draw_runs: a report arrived with no draw in flight; ignoring it",
                level="DEBUG",
            )
            return
        if self._draw_pipeline_on:
            self._handle_program_report(ok, runs=runs, seq=seq)
            return
        if ok and runs is not None and runs != len(self._draw_in_flight):
            self.log("draw_runs: report does not match the in-flight slice", level="WARNING")
            return
        self._cancel_timer("_draw_timer")
        last_slice = not self._draw_slices
        if not ok:
            if self._draw_runs and not self._draw_retried:
                self._draw_retried = True
                self.log(
                    "draw_runs: the panel did not take every run; re-sending the image once",
                    level="WARNING",
                )
                self._plan_draw_slices()
                return
            self.log(
                "draw_runs: the panel refused a slice again; the rest of the image is dropped",
                level="WARNING",
            )
            self._fail_draw()
            return
        self._confirm_draw_slice()
        if last_slice:
            self._finish_draw(True)
        else:
            self._send_draw_slice()

    def _handle_program_report(self, ok: bool, *, runs: int | None, seq: int | None) -> None:
        """Advance a pass a pipelining panel is drawing one program ahead.

        Every report names the program it belongs to, because two may be
        outstanding: the one the display streams and the one it holds. A report the
        hub cannot account for - a number that is not the oldest one owed, a run
        count that is not that program's - leaves the picture unaccounted for, and
        the answer to that is a whole paint (``draw_failures``), not a delta
        against a model that may be wrong.
        """
        self._cancel_timer("_draw_timer")
        if not self._draw_programs:
            self.log(
                "draw_runs: a report carries no program of this pass; dropping it",
                level="WARNING",
            )
            self._fail_draw()
            return
        expected_seq, expected_runs = self._draw_programs[0]
        if seq is not None and seq != expected_seq:
            self.log(
                f"draw_runs: report for program {seq} where {expected_seq} was owed; "
                "the pass is dropped",
                level="WARNING",
            )
            self._fail_draw()
            return
        if ok and runs is not None and runs != len(expected_runs):
            self.log(
                f"draw_runs: report does not match program {expected_seq} "
                f"({runs} of {len(expected_runs)} runs); the pass is dropped",
                level="WARNING",
            )
            self._fail_draw()
            return
        if not ok:
            self._draw_programs.clear()
            if self._draw_runs and not self._draw_retried:
                self._draw_retried = True
                self.log(
                    "draw_runs: the panel did not take every run; re-sending the image once",
                    level="WARNING",
                )
                self._plan_draw_slices()
                return
            self.log(
                "draw_runs: the panel refused a program again; the rest of the image is dropped",
                level="WARNING",
            )
            self._fail_draw()
            return
        self._draw_programs.popleft()
        self._confirm_draw_slice(expected_runs)
        if self._draw_slices:
            self._send_draw_slice()
        elif self._draw_programs:
            # The program the panel holds is streaming now; its report ends the pass.
            self._arm_draw_timer(self._draw_programs[0][1])
        else:
            self._finish_draw(True)

    def reset_prev_cmd(self) -> None:
        """Clear the previous-command cache so the next render is never suppressed.

        Call this when switching pages so the first render batch after a page
        transition always reaches the display, even if it happens to be
        identical to the last batch sent from the previous page.
        """
        self.prev_cmd = None

    def callback_event(self, event_name: str, data: dict[str, Any], kwargs: dict[str, Any]) -> None:
        """Callback for ESPHome events.

        The ESPHomeProxy passes pre-parsed data with 'name' and 'value' keys.

        Args:
            event_name (str): HA event type (e.g., "esphome.connected").
            data (dict): Event data with 'name' and 'value' keys.
            kwargs (dict): Additional arguments.
        """
        name = data.get("name", event_name)
        value = data.get("value", "")

        self.log(
            f"ESPHome event received - name: {name}, value: {str(value)[:100]}",
            level="DEBUG",
        )

        if name not in ALL_RECV:
            self.log(f"Unknown message {name} received. content: {value}")

        event = HAUIEvent(name, value)
        self._event_callback(event)


def command_target(command: str) -> str:
    """What a display command sets: a later command with the same target replaces it."""
    eq = command.find("=")
    if eq > 0:
        return command[:eq]
    if command.startswith(("vis ", "tsw ")):
        comma = command.rfind(",")
        if comma > 0:
            return command[:comma]
    # Drawing, ref, click: each distinct command is one target.
    return command


def _covers(outer: tuple[int, int, int, int], inner: tuple[int, int, int, int]) -> bool:
    x, y, w, h = outer
    left, top, width, height = inner
    return x <= left and y <= top and left + width <= x + w and top + height <= y + h


def _fill_rect(command: str) -> tuple[int, int, int, int] | None:
    """The ``x,y,w,h`` a ``fill`` command covers, or ``None`` for anything else.

    The replay holds display commands, so a fill is ``fill x,y,w,h,colour`` -
    width and height, not a second corner. Used to decide which recorded fills a
    new image already paints over, and which rectangle a page's own fill damaged.

    A fill off the display (a negative origin, no area) is ``None``: it is not a
    rectangle anything can reason about, and ``Rect`` would refuse it.
    """
    if not command.startswith("fill "):
        return None
    fields = command[len("fill ") :].split(",")
    if len(fields) != 5:
        return None
    try:
        x, y, w, h = (int(field) for field in fields[:4])
    except ValueError:
        return None
    if x < 0 or y < 0 or w < 1 or h < 1:
        return None
    return x, y, w, h
