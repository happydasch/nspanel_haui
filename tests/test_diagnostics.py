"""Tests for the diagnostics platform (diagnostics.py)."""

from __future__ import annotations

import asyncio
import sys
import types
from typing import Any
from unittest.mock import MagicMock

# ---------------------------------------------------------------------------
# Stub out the HA modules diagnostics.py imports at module level.
# ---------------------------------------------------------------------------


def _make_ha_stubs() -> None:
    config_entries = types.ModuleType("homeassistant.config_entries")
    config_entries.ConfigEntry = object

    device_registry = types.ModuleType("homeassistant.helpers.device_registry")
    device_registry.DeviceEntry = object

    stubs = {
        "homeassistant.config_entries": config_entries,
        "homeassistant.helpers.device_registry": device_registry,
    }
    for name, stub in stubs.items():
        sys.modules.setdefault(name, stub)


_make_ha_stubs()

from custom_components.nspanel_haui import diagnostics as diag  # noqa: E402
from custom_components.nspanel_haui.const import DOMAIN  # noqa: E402


def _connection_stub() -> MagicMock:
    class _State:
        def __str__(self) -> str:
            return "CONNECTED"

    connection = MagicMock()
    connection.is_connected = True  # property-like flag on the real controller
    connection.connection_state = _State()
    connection.last_connection_time = 1_700_000_000.0
    connection.last_disconnect_reason = None
    connection.disconnected_since = None
    return connection


def _app_stub(name: str = "Kitchen") -> MagicMock:
    app = MagicMock()
    app._runtime_device_name = name
    app.device_slug = "kitchen"
    app._ha_device_id = "esp123"
    app._last_panel_update = "2026-10-24T10:00:00"
    app.device_config.get.return_value = []
    app.controller = {"connection": _connection_stub(), "update": None}
    return app


def test_config_entry_diagnostics_snapshot() -> None:
    entry = MagicMock()
    entry.entry_id = "hub1"
    entry.as_dict.return_value = {"entry_id": "hub1", "data": {"name": "Hub"}}
    hass = MagicMock()
    hass.data = {DOMAIN: {"hub1": {"Kitchen": _app_stub()}}}

    result = asyncio.run(diag.async_get_config_entry_diagnostics(hass, entry))

    assert result["entry"]["entry_id"] == "hub1"
    assert len(result["devices"]) == 1
    device = result["devices"][0]
    assert device["device"] == "Kitchen"
    assert device["ha_device_id"] == "esp123"
    assert device["connection"]["connected"] is True
    assert device["connection"]["state"] == "CONNECTED"
    assert device["panels"] == 0
    assert device["camera_stream"] is None, "no stream, nothing to report"


def test_a_panel_with_a_camera_stream_reports_what_it_draws(monkeypatch) -> None:
    """The stream's own numbers, in the snapshot a bug report carries.

    A frame's cost is the panel's, and the diagnostics are where a user's numbers
    come from: the same data as the stream's summary line, without the log.
    """
    from custom_components.nspanel_haui.haui.picture.image_program import Rect
    from custom_components.nspanel_haui.hub import camera_stream

    stream = MagicMock()
    stream.entity_id = "camera.front_door"
    stream.rect = Rect(65, 68, 320, 240)
    stream.fps = 3.0
    stream.age = 42.0
    stream.rate = 0.9  # confirmed draws a second over the last 30 s
    stream.settings.cell = 3  # what the page asked for
    stream.planner.cell = 4  # what a busy scene left the display with
    stream.planner.band = 28
    stream.averages.return_value = {
        "fills": 312,
        "snapshot_ms": 180,
        "plan_ms": 6,
        "ack_ms": 240,
    }
    stream.counters.return_value = {
        "frames": 40,
        "completed": 38,
        "unchanged": 9,
        "busy": 3,
        "idle": 1,
        "stale": 2,
        "failed": 1,
    }
    monkeypatch.setattr(camera_stream, "stream_for", lambda app: stream)

    state = diag._app_snapshot(_app_stub())["camera_stream"]

    assert state["entity"] == "camera.front_door"
    assert state["rect"] == {"x": 65, "y": 68, "w": 320, "h": 240}
    assert state["cell"] == 4 and state["requested_cell"] == 3
    # What a frame costs, and the rate it is achieving over its rate window.
    assert state["fills"] == 312 and state["ack_ms"] == 240
    assert state["rate"] == 0.9 and state["fps"] == 3.0
    assert state["rate_window"] == 30.0, "the window the rate was taken over"
    # Every counter the stream keeps reaches the diagnostics unchanged.
    assert state["frames"] == 40 and state["unchanged"] == 9
    assert state["busy"] == 3 and state["failed"] == 1


def test_config_entry_diagnostics_unknown_entry_is_empty() -> None:
    entry = MagicMock()
    entry.entry_id = "missing"
    hass = MagicMock()
    hass.data = {DOMAIN: {}}

    result = asyncio.run(diag.async_get_config_entry_diagnostics(hass, entry))
    assert result["devices"] == []


def test_device_diagnostics_matches_by_identifier() -> None:
    entry = MagicMock()
    entry.entry_id = "hub1"
    device = MagicMock()
    device.identifiers = {("nspanel_haui", "Kitchen")}
    hass = MagicMock()
    hass.data = {DOMAIN: {"hub1": {"Kitchen": _app_stub()}}}

    result = asyncio.run(diag.async_get_device_diagnostics(hass, entry, device))
    assert result["device_name"] == "Kitchen"


def test_device_diagnostics_unknown_device() -> None:
    entry = MagicMock()
    entry.entry_id = "hub1"
    device = MagicMock()
    device.identifiers = {("nspanel_haui", "Other")}
    hass = MagicMock()
    hass.data = {DOMAIN: {"hub1": {"Kitchen": _app_stub()}}}

    result: dict[str, Any] = asyncio.run(diag.async_get_device_diagnostics(hass, entry, device))
    assert result["device"]["linked"] is False
