from __future__ import annotations

import re
from collections.abc import Callable, Generator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from .component import Component

if TYPE_CHECKING:
    from ...hub.app import NSPanelHAUI

from ..picture.image_program import Rect
from ..utils.debounce import Debouncer
from .display_interface import DisplayInterface, ESPHomeTransport
from .haui_config_access import HAUIConfigAccess


class HAUIBase(HAUIConfigAccess):
    """Runtime base class for HAUI components that need display transport,
    command batching, debouncing, and lifecycle management.

    Extends :class:"HAUIConfigAccess" which provides config access and logging.
    """

    def __init__(self, app: NSPanelHAUI, config: dict[str, Any] | None = None) -> None:
        """Initializes a new instance of the HAUIBase class.

        Args:
            app: The app instance that this HAUI class is associated with.
            config: Optional configuration settings for the HAUI class.
        """
        super().__init__(app, config)
        self.display = DisplayInterface(ESPHomeTransport(self.app))
        self.debouncer = Debouncer(self.app)
        self._recording: bool = False
        self._rec_cmd_depth: int = 0
        self._rec_cmd: list[str] = []
        # widgets a picture owns: nothing may write them while it is there
        self._held_widgets: set[str] = set()
        # writes that tried to reach a held widget since the owner last looked: a
        # picture cannot tell whether one of them got through, so it is painted again
        self._held_write_attempts: int = 0

    def find_esphome_entity_id(self, domain: str, original_name: str) -> str | None:
        """Resolve a linked ESPHome entity through the HA adapter registry."""
        resolver = getattr(self.app, "find_entity_id", None)
        if not callable(resolver):
            return None
        return resolver(domain, original_name)

    # lifecycle

    def start(self) -> None:
        """Starts the object."""
        if self.started:
            return
        self.started = True
        self.start_part()

    def stop(self) -> None:
        """Stops the object."""
        self.debouncer.clear_all()  # cancel any pending state-flap timers
        if not self.started:
            return
        self.stop_part()
        self.started = False

    def start_part(self) -> None:
        """Called on start. Override in subclasses."""

    def stop_part(self) -> None:
        """Called on stop. Override in subclasses."""

    # timers

    def _cancel_timer(self, attr: str) -> None:
        """Cancel the timer whose handle is stored in ``attr``, if any, and clear it."""
        handle = getattr(self, attr)
        if handle is not None:
            self.app.cancel_timer(handle)
            setattr(self, attr, None)

    # command recording

    @property
    def rec_cmd(self) -> AbstractContextManager[None]:
        """Context manager for recording and sending commands as a batch.

        Usage:
            with self.rec_cmd:
                self.send_cmd("...")
                self.set_component_text(...)
        """
        return self._rec_cmd_cm()

    @contextmanager
    def _rec_cmd_cm(self) -> Generator[None]:
        self.start_rec_cmd()
        exc_occurred = False
        try:
            yield
        except Exception:
            exc_occurred = True
            raise
        finally:
            if exc_occurred:
                if self._rec_cmd_depth <= 1:
                    self.log(
                        f"Render aborted with exception; discarding "
                        f"{len(self._rec_cmd)} partial commands",
                        level="ERROR",
                    )
                self.stop_rec_cmd(send_commands=False)
            else:
                self.stop_rec_cmd(send_commands=True)

    def start_rec_cmd(self) -> None:
        """Starts recording commands.

        Re-entrant: nested calls increment a depth counter without resetting
        the buffer.  Only the outermost ``stop_rec_cmd`` sends the batch.
        """
        self._rec_cmd_depth += 1
        self._recording = True

    def stop_rec_cmd(self, send_commands: bool = True) -> list[str]:
        """Stops the recording of commands.

        Re-entrant: decrements the depth counter.  Only when the outermost
        context exits (depth reaches 0) are the recorded commands deduplicated
        and sent.  Inner exits are no-ops.

        Args:
            send_commands (bool, optional): Should commands be sent after
                stopping recording. Defaults to True.

        Returns:
            list: Recorded commands (after per-batch dedup), empty for inner exits.
        """
        if self._rec_cmd_depth > 0:
            self._rec_cmd_depth -= 1
        if self._rec_cmd_depth > 0:
            return []
        self._recording = False
        commands = self._dedup_commands(self._rec_cmd)
        self._rec_cmd = []
        commands = self._drop_held_commands(commands)
        if send_commands and len(commands) > 0:
            ctx = self._cmd_context()
            prefix = f"[{ctx}] " if ctx else ""
            self.log(
                f"{prefix}Sending {len(commands)} command(s)",
                level="DEBUG",
            )
            commands_str = "\n".join(commands)
            self.log(
                f"{prefix}Commands ({len(commands)}):\n{commands_str}",
                level="DEBUG",
            )
            self.send_cmds(commands)
        return commands

    @staticmethod
    def _dedup_commands(commands: list[str]) -> list[str]:
        # Collapse repeated writes to the same target, keeping the last one;
        # other commands stay in place; ``vis`` dedups by component name.
        last_seen: dict[str, int] = {}
        for i, cmd in enumerate(commands):
            eq = cmd.find("=")
            if eq <= 0:
                if cmd.startswith("vis "):
                    comma = cmd.rfind(",")
                    if comma > 0:
                        last_seen[cmd[:comma]] = i
                continue
            last_seen[cmd[:eq]] = i
        result: list[str] = []
        for i, cmd in enumerate(commands):
            eq = cmd.find("=")
            if eq <= 0:
                if cmd.startswith("vis "):
                    comma = cmd.rfind(",")
                    if comma > 0 and last_seen.get(cmd[:comma]) == i:
                        result.append(cmd)
                else:
                    result.append(cmd)
                continue
            if last_seen.get(cmd[:eq]) == i:
                result.append(cmd)
        return result

    def _drop_held_commands(self, commands: list[str]) -> list[str]:
        """Take the writes to a held widget out of a batch, and note that they came.

        ``send_cmd`` already refuses them as they are recorded, so this only catches
        the ones recorded *before* the widget was taken - the theme's foregrounds of
        a page that is rendered again, whose ``tIcon.pco`` is buffered above the
        picture. They go out with the batch otherwise, which is the whole rectangle
        repainted after the pass has started.

        Args:
            commands: The batch, deduplicated.

        Returns:
            The commands that may still be sent.
        """
        if not self._held_widgets:
            return commands
        kept: list[str] = []
        for cmd in commands:
            if self._writes_held_widget(cmd):
                self._held_write_attempts += 1
                self.log(f"Held back a write to a painted widget: {cmd}", level="DEBUG")
                continue
            kept.append(cmd)
        return kept

    def send_esphome(self, name: str, value: Any = "", force: bool = False) -> None:
        """Publishes a command via the ESPHome controller.

        Args:
            name: The name of the command (prefixes with esphome. as needed).
            value: The value of the command.
            force: If True, force sending of command.
        """
        if "esphome" not in self.app.controller:
            return
        self.app.controller["esphome"].send_cmd(name, value, force)

    def _display_busy(self) -> bool:
        """Whether a running TFT install owns the display, so it takes no command.

        The panel answers nothing once it accepted an upload: its page ack stops
        and text writes are refused. A command sent then is written into the
        transfer, so the hub holds every display command until the install ends
        — the panel reboots afterwards and the page is drawn again on reconnect.
        """
        update = self.app.controller.get("update")
        return update is not None and update.tft_install_active

    def _cmd_context(self) -> str:
        """Build a context string for command logs using navigation state.

        Returns:
            str: Context string like "page=grid panel=abc123"
                 or empty string if no context is available.
        """
        nav = self.app.controller.get("navigation")
        if nav is None:
            return ""
        parts = []
        if nav.page is not None:
            from ..mapping.panel import PAGE_MAPPING

            parts.append(f"page={PAGE_MAPPING.get(nav.page.page_id, nav.page.page_id)}")
        if nav.panel is not None:
            panel_key = nav.panel.get("key", "")
            panel_type = nav.panel.get_type()
            parts.append(f"panel={panel_type}/{panel_key}")

        return " ".join(parts)

    # widgets a picture owns

    def hold_widget(self, *components: Component) -> None:
        """Keep every write to these widgets away until ``release_widget``.

        A Nextion repaints a widget's whole rectangle whenever it is written, so a
        widget that a draw program paints into may not be written while that picture
        is there: the write leaves the rectangle blank, and the program's remaining
        fills only repaint the blocks it planned as changed - the rest of the
        picture never comes back. A page that draws a picture into one of its
        widgets holds it for as long as the picture, or the pass still carrying it,
        is on the display (``MediaPage``).

        A widget's *touch* state is not a write: ``tsw`` paints nothing, so a
        picture keeps the touch target of the widget under it.

        Args:
            components: The widgets to hold.
        """
        self._held_widgets.update(component.name for component in components if component)

    def release_widget(self, *components: Component) -> None:
        """Give widgets taken by ``hold_widget`` back to the page."""
        self._held_widgets.difference_update(
            component.name for component in components if component
        )

    def holds_widget(self, component: Component) -> bool:
        """Whether a picture owns ``component`` right now (``hold_widget``).

        Args:
            component: The widget to ask about.
        """
        return bool(component) and component.name in self._held_widgets

    def take_held_write_attempts(self) -> int:
        """How many writes tried to reach a held widget since the last call, and clear it.

        A write to a widget a picture owns is dropped, but the picture cannot see
        whether one of them still got through - a command buffered before the hold
        was taken, a transport that reorders. So the owner of the widget reads this
        once its picture is on the display, and paints it again when it is not zero.

        Returns:
            The number of writes that were kept away from a held widget.
        """
        attempts, self._held_write_attempts = self._held_write_attempts, 0
        return attempts

    def _writes_held_widget(self, cmd: str) -> bool:
        """Whether ``cmd`` writes a widget a picture owns right now."""
        if not self._held_widgets or cmd.startswith("tsw "):
            return False
        # only what names the target: an assignment's left side, or the whole of an
        # instruction form (``vis tIcon,1``). A text that merely spells a widget's
        # name is not a write to it.
        target, _sep, _value = cmd.partition("=")
        for name in self._held_widgets:
            if re.search(rf"(?<![\w.]){re.escape(name)}(?=[.,\s]|$)", target):
                return True
        return False

    def cancel_draw(self) -> None:
        """Cut this page's draw pass short: the page that asked for it is gone.

        The slice already on the panel finishes (the firmware stops after the band
        it queued); the rest of the pass never lands, so it cannot paint the picture
        over the panel that comes next. Whoever holds widgets for that pass gets
        them back through its own terminal callback.
        """
        controller = self.app.controller.get("esphome")
        if controller is not None:
            controller.cancel_draw()

    def send_cmd(self, cmd: str) -> None:
        """Sends a command to the display via the ESPHome transport.

        Args:
            cmd: The Nextion command to send.
        """
        if not isinstance(cmd, str):
            self.log(f"send_cmd: expected str, got {type(cmd).__name__}", level="ERROR")
            return
        if self._writes_held_widget(cmd):
            # The widget holds a picture (``hold_widget``): a write repaints its
            # whole rectangle and would erase part of it. The picture that owns it
            # paints itself again once it is on the display, because this one cannot
            # know whether the write still got through (``take_held_write_attempts``).
            self._held_write_attempts += 1
            self.log(f"Held back a write to a painted widget: {cmd}", level="DEBUG")
            return
        if self._recording:
            self._rec_cmd.append(cmd)
            return
        if self._display_busy():
            self.log(f"Dropped a display command during a TFT install: {cmd}", level="DEBUG")
            return
        ctx = self._cmd_context()
        prefix = f"[{ctx}] " if ctx else ""
        self.log(f"{prefix}Command: {cmd}", level="DEBUG")
        self.app._last_panel_update = datetime.now(UTC).isoformat()
        self.display.send_cmd(cmd)

    def send_cmds(self, cmds: list[str]) -> None:
        """Sends a list of commands to the display via the ESPHome transport.

        This method will split the commands into chunks and send them in one go.

        Args:
            cmds: The commands to send.
        """
        if not cmds:
            return
        if self._display_busy():
            self.log(f"Dropped {len(cmds)} display command(s) during a TFT install", level="DEBUG")
            return
        self.log(f"send_cmds: {len(cmds)} command(s)", level="DEBUG")
        self.app._last_panel_update = datetime.now(UTC).isoformat()
        self.display.send_cmds(cmds)

    def draw_runs(
        self,
        runs: list[str],
        *,
        rect: Rect | None = None,
        on_done: Callable[[bool], None] | None = None,
    ) -> None:
        """Paint an image: one program of ``fill`` instructions.

        A program is not a command batch: the firmware's ``draw_runs`` action
        streams it to the display through the pacer, which a ``send_cmds`` chunk
        would blow past. Refused during a TFT install for the same reason every
        other display command is.

        Args:
            runs: ``fill`` instructions, in the order they are painted.
            rect: The rectangle the program paints, when the caller knows it. Its
                owner on the display - a camera stream - is told, so the picture it
                holds there is painted whole again instead of keeping the hole.
            on_done: Receives whether the complete pass was painted, including a refusal.
        """
        if not runs:
            if on_done:
                on_done(False)
            return
        if self._display_busy():
            self.log(f"Dropped {len(runs)} draw run(s) during a TFT install", level="DEBUG")
            if on_done:
                on_done(False)
            return
        self.log(f"draw_runs: {len(runs)} instruction(s)", level="DEBUG")
        self.app._last_panel_update = datetime.now(UTC).isoformat()
        if not self.display.draw_runs(runs, on_done):
            if on_done:
                on_done(False)
            return
        if rect is not None:
            self.app.paint_rect(rect)

    def set_component_text(self, component: Component, text: str) -> None:
        """Sends a command to set the text of a component.

        Args:
            component: The component to set the text for.
            text: The text to set for the component.
        """
        if not component:
            return
        # Nextion strings escape \r, \" and \\; raw newlines would break the
        # quoted serial command.
        command_text = str(text).replace("\r\n", "\n").replace("\r", "\n")
        command_text = re.sub(r"\\(?!r)", r"\\\\", command_text).replace('"', '\\"')
        command_text = command_text.replace("\n", "\\r")
        self.send_cmd(f'{component.name}.txt="{command_text}"')

    def set_component_value(self, component: Component, value: int) -> None:
        """Sends a command to set the value of a component.

        Args:
            component_id: The component to set the value for.
            value: The value to set for the component.
        """
        if not component:
            return
        self.send_cmd(f"{component.name}.val={int(value)}")
