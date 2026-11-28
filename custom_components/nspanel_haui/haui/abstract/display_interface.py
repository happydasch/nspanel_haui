from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from ..mapping.const import ESPCommand

if TYPE_CHECKING:
    from ...hub.app import NSPanelHAUI

_LOGGER = logging.getLogger(__name__)


@runtime_checkable
class DisplayTransport(Protocol):
    def send(self, command: str, value: str | list[str]) -> None:
        """Send a raw Nextion command string via the underlying transport."""

    def draw_runs(self, runs: list[str], on_done: Callable[[bool], None] | None) -> bool:
        """Stream a program, reporting when the display has taken its last slice."""


class ESPHomeTransport:
    """Transport implementation that forwards commands to the ESPHome controller."""

    def __init__(self, app: NSPanelHAUI):
        self.app = app

    def send(self, command: str, value: str | list[str]) -> None:
        if "esphome" not in self.app.controller:
            _LOGGER.warning(
                "ESPHome controller not available — dropping command %s (value: %s)",
                command,
                str(value)[:100],
            )
            return
        _LOGGER.debug("ESPHomeTransport.send: %s", command)
        self.app.controller["esphome"].send_cmd(command, value)

    def draw_runs(self, runs: list[str], on_done: Callable[[bool], None] | None) -> bool:
        return self.app.controller["esphome"].draw_stream_frame(runs, on_done=on_done)


@dataclass
class DisplayInterface:
    """High-level interface for Nextion display commands.

    Offers ``send_cmd``/``send_cmds`` and delegates to a transport object that
    implements :class:`DisplayTransport`.
    """

    transport: DisplayTransport

    # ---------------------------------------------------------------------
    # Command helpers
    # ---------------------------------------------------------------------
    def send_cmd(self, cmd: str) -> None:
        self.transport.send(ESPCommand.SEND_COMMAND, cmd)

    def send_cmds(self, cmds: list[str], max_len: int = 2048) -> None:
        total_len = 0
        batch: list[str] = []
        chunks: list[tuple[int, list[str]]] = []
        for cmd in cmds:
            if batch and total_len + len(cmd) > max_len:
                chunks.append((len(chunks), batch))
                batch = []
                total_len = 0
            batch.append(cmd)
            total_len += len(cmd)
        if batch:
            chunks.append((len(chunks), batch))

        if len(chunks) > 1:
            _LOGGER.debug(
                "send_cmds: %d commands split into %d chunks (max_len=%d)",
                len(cmds),
                len(chunks),
                max_len,
            )

        for idx, chunk in chunks:
            try:
                self.transport.send(ESPCommand.SEND_COMMANDS, chunk)
            except Exception:
                _LOGGER.error(
                    "Failed to send chunk %d/%d (%d commands) to display transport",
                    idx + 1,
                    len(chunks),
                    len(chunk),
                    exc_info=True,
                )
                raise

    def draw_runs(self, runs: list[str], on_done: Callable[[bool], None] | None = None) -> bool:
        """Paint an image: a program of ``fill`` instructions in one call.

        The runs go to the firmware's ``draw_runs`` action, which paces them out
        one command per component phase; a batch of ``send_cmds`` would be
        dropped by the transport's chunk size long before a full image fits.
        """
        return self.transport.draw_runs(runs, on_done)
