"""Test the HAUIConnectionController state machine."""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import MagicMock

from custom_components.nspanel_haui.haui.abstract.haui_event import HAUIEvent
from custom_components.nspanel_haui.haui.controller.connection import (
    ConnectionState,
    HAUIConnectionController,
)
from custom_components.nspanel_haui.haui.mapping.const import (
    DEFAULT_CONFIG,
    ESPAction,
    ESPResponse,
    ServerRequest,
    ServerResponse,
)

# ── test helpers ──────────────────────────────────────────────────────────────


class DummyESPHomeController:
    def __init__(self, parent_app=None):
        self.sent_cmds: list = []
        self.detached: list = []
        self._parent = parent_app

    def send_cmd(self, name: str, value: str = "", force: bool = False) -> None:
        self.sent_cmds.append((name, value, force))
        if self._parent is not None:
            self._parent.sent_esphome.append((name, value, force))

    def publish_detached(self, cmd: str, value: Any = "") -> None:
        """Mirror HAUIESPHomeController: strips the ``esphome.`` prefix."""
        self.detached.append((cmd.removeprefix("esphome."), value))


class DummyDevice:
    def __init__(self):
        self.device_info = {}
        self.connected = False
        self._initial_connect_done = False
        self._config: dict = {}

    def set_device_info(self, info: dict, append: bool = True) -> None:
        if append:
            self.device_info = {**self.device_info, **info}
        else:
            self.device_info = info

    def set_connected(self, connected: bool) -> None:
        self.connected = connected

    def get(self, key: str, default=0):
        """Minimal get() stub - HAUIBase.debug_log calls self.app.device.get()."""
        return default


class DummyApp:
    def __init__(self):
        self.timers: dict[str, callable] = {}
        self.meta: dict[str, dict] = {}
        self.controller = {"esphome": DummyESPHomeController(parent_app=self)}
        self.device = DummyDevice()
        self.logged: list = []
        self.sent_esphome: list = []
        #: Rectangles another program painted into, in order (``app.paint_rect``).
        self.painted: list = []

    def log(self, msg: str, **kwargs) -> None:
        self.logged.append((msg, kwargs))

    def debug_log(self, msg: str, **kwargs) -> None:
        pass  # suppress in tests

    def get(self, key: str, default=None):
        return default

    def run_every(self, cb: callable, start: str, interval: float, **kwargs: Any) -> str:
        handle = f"t{len(self.timers)}"
        self.timers[handle] = (cb, kwargs)
        return handle

    def run_in(self, cb: callable, delay: float) -> str:
        handle = f"t{len(self.timers)}"
        self.timers[handle] = (cb, {})
        return handle

    def cancel_timer(self, handle: str) -> None:
        self.timers.pop(handle, None)

    def send_esphome(self, name: str, value: str = "", retain: bool = False) -> None:
        self.sent_esphome.append((name, value, retain))

    def paint_rect(self, rect) -> None:
        """Someone painted into ``rect``: whoever owns it must paint it whole again."""
        self.painted.append(rect)


# ── fixtures ─────────────────────────────────────────────────────────────────


def make_controller(app=None):
    if app is None:
        app = DummyApp()
    cb = MagicMock()
    ctrl = HAUIConnectionController(app, dict(DEFAULT_CONFIG["connection"]), cb)
    ctrl.start_part()
    return app, cb, ctrl


# ── tests ────────────────────────────────────────────────────────────────────


class TestConnectionStateMachine:
    def test_initial_state_is_disconnected(self):
        _, _, ctrl = make_controller()
        assert ctrl._state == ConnectionState.DISCONNECTED
        assert ctrl.is_connected is False
        assert ctrl.connection_state == ConnectionState.DISCONNECTED

    def test_req_connection_transitions_to_handshaking(self):
        app, cb, ctrl = make_controller()
        event = HAUIEvent(ServerRequest.REQ_CONNECTION, '{"name":"test"}')

        ctrl.process_event(event)

        assert ctrl._state == ConnectionState.HANDSHAKING
        assert ctrl.is_connected is False
        # Should have sent hub_connection_response
        expected = ServerResponse.HUB_CONNECTION_RESPONSE
        assert any(name == expected for name, _, _ in app.sent_esphome), (
            f"Expected {expected} in sent commands: {[n for n, _, _ in app.sent_esphome]}"
        )
        # Callback should NOT have been called (not yet connected)
        cb.assert_not_called()

    def test_req_connection_warns_about_an_incompatible_firmware_hub_api(self):
        app, _, ctrl = make_controller()

        ctrl.process_event(
            HAUIEvent(
                ServerRequest.REQ_CONNECTION,
                '{"name":"test","hub_api_version":"2.0"}',
            )
        )

        assert any(
            "not compatible with hub API" in message and kwargs.get("level") == "WARNING"
            for message, kwargs in app.logged
        )

    def test_req_connection_accepts_a_matching_firmware_hub_api(self):
        app, _, ctrl = make_controller()

        ctrl.process_event(
            HAUIEvent(
                ServerRequest.REQ_CONNECTION,
                '{"name":"test","hub_api_version":"1.0"}',
            )
        )

        assert not any("not compatible with hub API" in message for message, _ in app.logged)

    def test_res_connection_during_handshaking_sends_req_device_state(self):
        app, cb, ctrl = make_controller()
        event = HAUIEvent(ServerRequest.REQ_CONNECTION, '{"name":"test"}')
        ctrl.process_event(event)
        app.sent_esphome.clear()

        event2 = HAUIEvent(
            ServerRequest.RES_CONNECTION,
            '{"heartbeat_interval":5.0}',
        )
        ctrl.process_event(event2)

        assert ctrl._state == ConnectionState.HANDSHAKING
        expected = "esphome.req_device_state"
        assert any(name == expected for name, _, _ in app.sent_esphome), (
            f"Expected {expected}: {[n for n, _, _ in app.sent_esphome]}"
        )
        cb.assert_not_called()

    def test_res_device_state_during_handshaking_transitions_to_connected(self):
        app, cb, ctrl = make_controller()

        # Drive through handshake steps 1 and 2
        ctrl.process_event(HAUIEvent(ServerRequest.REQ_CONNECTION, '{"name":"test"}'))
        ctrl.process_event(HAUIEvent(ServerRequest.RES_CONNECTION, '{"heartbeat_interval":5.0}'))

        # Step 3: res_device_state
        event3 = HAUIEvent(ESPResponse.RES_DEVICE_STATE, '{"page":"5","brightness":"80"}')
        ctrl.process_event(event3)

        assert ctrl._state == ConnectionState.CONNECTED
        assert ctrl.is_connected is True
        cb.assert_called_once_with(True)
        # Should have sent hub_connection_initialized
        expected = ServerResponse.HUB_CONNECTION_INITIALIZED
        assert any(name == expected for name, _, _ in app.sent_esphome)
        assert not any(name == ESPAction.RESET_LAST_INTERACTION for name, _, _ in app.sent_esphome)

    def test_timeout_when_connected_transitions_to_disconnected(self):
        _, cb, ctrl = make_controller()

        # Force CONNECTED state
        ctrl._set_state(ConnectionState.CONNECTED)
        cb.reset_mock()

        # Manually set last_time far in the past
        ctrl._last_time = time.monotonic() - 20
        ctrl._heartbeat_interval = 5.0
        ctrl._overdue_factor = 2.0

        ctrl._check_timeout()

        assert ctrl._state == ConnectionState.DISCONNECTED
        assert ctrl.is_connected is False
        cb.assert_called_once_with(False)

    def test_heartbeat_event_updates_last_time(self):
        _, _, ctrl = make_controller()

        old_time = ctrl._last_time
        # Heartbeat while CONNECTED
        ctrl._set_state(ConnectionState.CONNECTED)

        event = HAUIEvent(ServerRequest.HEARTBEAT, "alive")
        ctrl.process_event(event)

        # last_time should have advanced
        assert ctrl._last_time > old_time
        assert ctrl._state == ConnectionState.CONNECTED  # unchanged

    def test_heartbeat_event_while_disconnected_triggers_livesign(self):
        """Heartbeat while DISCONNECTED triggers livesign handshake.
        Heartbeats from a device that lost sync are legitimate livesigns."""
        app, _, ctrl = make_controller()
        assert ctrl._state == ConnectionState.DISCONNECTED

        event = HAUIEvent(ServerRequest.HEARTBEAT, "alive")
        ctrl.process_event(event)

        # Should transition to HANDSHAKING (heartbeat is a livesign)
        assert ctrl._state == ConnectionState.HANDSHAKING
        expected = ServerResponse.HUB_CONNECTION_RESPONSE
        assert any(name == expected for name, _, _ in app.sent_esphome)

    def test_livesign_event_while_disconnected_triggers_handshake(self):
        app, _, ctrl = make_controller()
        assert ctrl._state == ConnectionState.DISCONNECTED

        # A non-handshake event should trigger livesign handshake
        event = HAUIEvent("esphome.page", "5")
        ctrl.process_event(event)

        assert ctrl._state == ConnectionState.HANDSHAKING
        expected = ServerResponse.HUB_CONNECTION_RESPONSE
        assert any(name == expected for name, _, _ in app.sent_esphome)

    def test_livesign_does_not_fall_through(self):
        """Livesign must return early - the same event must not be processed
        as a regular event."""
        app, _, ctrl = make_controller()
        assert ctrl._state == ConnectionState.DISCONNECTED

        # A page event while disconnected triggers livesign
        event = HAUIEvent("esphome.page", "5")
        ctrl.process_event(event)

        # After livesign, state is HANDSHAKING. The page event should NOT
        # have been processed further (no extra side effects).
        # Count how many hub_connection_response were sent - should be exactly 1
        expected = ServerResponse.HUB_CONNECTION_RESPONSE
        count = sum(1 for name, _, _ in app.sent_esphome if name == expected)
        assert count == 1, f"Expected exactly 1 {expected}, got {count}"

    def test_unexpected_event_in_wrong_state_is_logged(self):
        app, _, ctrl = make_controller()

        # res_connection while DISCONNECTED is unexpected
        event = HAUIEvent(ServerRequest.RES_CONNECTION, '{"heartbeat_interval":5.0}')
        ctrl.process_event(event)

        # Should log a warning and remain DISCONNECTED
        assert ctrl._state == ConnectionState.DISCONNECTED

    def test_full_handshake_cycle(self):
        """Complete DISCONNECTED → CONNECTED handshake through all steps."""
        app, cb, ctrl = make_controller()
        assert ctrl._state == ConnectionState.DISCONNECTED

        # Step 1: req_connection
        ctrl.process_event(HAUIEvent(ServerRequest.REQ_CONNECTION, '{"name":"test"}'))
        assert ctrl._state == ConnectionState.HANDSHAKING

        # Step 2: res_connection
        ctrl.process_event(HAUIEvent(ServerRequest.RES_CONNECTION, '{"heartbeat_interval":5.0}'))
        assert ctrl._state == ConnectionState.HANDSHAKING

        # Step 3: res_device_state
        ctrl.process_event(HAUIEvent(ESPResponse.RES_DEVICE_STATE, '{"page":"1"}'))
        assert ctrl._state == ConnectionState.CONNECTED
        cb.assert_called_once_with(True)

    def test_reconnect_cycle(self):
        """CONNECTED → timeout → reconnection."""
        _, cb, ctrl = make_controller()

        # First: CONNECTED
        ctrl._set_state(ConnectionState.CONNECTED)
        cb.reset_mock()

        # Timeout → DISCONNECTED
        ctrl._last_time = time.monotonic() - 20
        ctrl._check_timeout()
        assert ctrl._state == ConnectionState.DISCONNECTED
        cb.assert_called_once_with(False)

        # Reconnect via full handshake
        cb.reset_mock()
        ctrl.process_event(HAUIEvent(ServerRequest.REQ_CONNECTION, '{"name":"test"}'))
        assert ctrl._state == ConnectionState.HANDSHAKING
        ctrl.process_event(HAUIEvent(ServerRequest.RES_CONNECTION, '{"heartbeat_interval":5.0}'))
        assert ctrl._state == ConnectionState.HANDSHAKING
        ctrl.process_event(HAUIEvent(ESPResponse.RES_DEVICE_STATE, '{"page":"1"}'))
        assert ctrl._state == ConnectionState.CONNECTED
        cb.assert_called_once_with(True)

    def test_res_device_state_while_connected_is_replay(self):
        """res_device_state while already CONNECTED should be logged as replay,
        not trigger another callback."""
        _, cb, ctrl = make_controller()

        # Drive to CONNECTED
        ctrl._set_state(ConnectionState.CONNECTED)
        cb.reset_mock()

        event = HAUIEvent(ESPResponse.RES_DEVICE_STATE, '{"page":"5"}')
        ctrl.process_event(event)

        # State unchanged, callback not called again
        assert ctrl._state == ConnectionState.CONNECTED
        cb.assert_not_called()

    def test_connected_property_returns_expected_values(self):
        _, _, ctrl = make_controller()

        assert ctrl.is_connected is False

        ctrl._set_state(ConnectionState.CONNECTED)
        assert ctrl.is_connected is True

        ctrl._set_state(ConnectionState.DISCONNECTED)
        assert ctrl.is_connected is False


def test_disconnect_records_reason_and_timestamp():
    """Leaving the connection records why, so the editor can show it (Panel Doctor)."""
    app, cb, ctrl = make_controller()
    ctrl._state = ConnectionState.HANDSHAKING
    ctrl._disconnected_since = None
    ctrl._set_state(ConnectionState.DISCONNECTED, reason="handshake timeout")
    assert ctrl.last_disconnect_reason == "handshake timeout"
    assert ctrl.disconnected_since is not None

    # A reconnect clears the reason and the offline timestamp.
    ctrl._state = ConnectionState.HANDSHAKING
    ctrl._disconnected_since = 123.0
    ctrl._set_state(ConnectionState.CONNECTED)
    assert ctrl.last_disconnect_reason is None
    assert ctrl.disconnected_since is None


def _connected_controller():
    app, cb, ctrl = make_controller()
    ctrl._set_state(ConnectionState.HANDSHAKING)
    ctrl._set_state(ConnectionState.CONNECTED)
    return ctrl


class TestConnectionHealth:
    """The editor's diagnostics count drops and late heartbeats of the last 24 hours."""

    def test_a_timeout_and_a_device_reconnect_count_as_drops(self):
        ctrl = _connected_controller()
        ctrl._set_state(ConnectionState.DISCONNECTED, reason="heartbeat timeout")
        ctrl._set_state(ConnectionState.HANDSHAKING)
        ctrl._set_state(ConnectionState.CONNECTED)
        # The device rebooted or gave up on the hub: it asks for a new connection.
        ctrl.process_event(HAUIEvent(ServerRequest.REQ_CONNECTION, '{"name":"test"}'))

        health = ctrl.health()
        assert health["drops_24h"] == 2
        assert [drop["reason"] for drop in health["recent_drops"]] == [
            "device reconnected",
            "heartbeat timeout",
        ]

    def test_a_failed_handshake_is_no_drop(self):
        _, _, ctrl = make_controller()
        ctrl._set_state(ConnectionState.HANDSHAKING)
        ctrl._set_state(ConnectionState.DISCONNECTED, reason="handshake timeout")
        assert ctrl.health()["drops_24h"] == 0

    def test_drops_older_than_a_day_are_left_out(self):
        _, _, ctrl = make_controller()
        ctrl._drops.append((time.time() - 90_000, "heartbeat timeout"))
        assert ctrl.health()["drops_24h"] == 0
        assert ctrl.health()["recent_drops"] == []

    def test_late_heartbeats_are_measured_from_the_previous_one(self, monkeypatch):
        clock = [1000.0]
        monkeypatch.setattr(time, "monotonic", lambda: clock[0])
        ctrl = _connected_controller()
        heartbeat = HAUIEvent(ServerRequest.HEARTBEAT, "")
        for step in (0.0, 5.0, 9.0, 6.0):
            clock[0] += step
            ctrl.process_event(heartbeat)

        health = ctrl.health()
        assert health["late_heartbeats_24h"] == 1
        assert health["longest_heartbeat_gap"] == 9.0

    def test_the_gap_across_an_outage_is_no_late_heartbeat(self, monkeypatch):
        clock = [1000.0]
        monkeypatch.setattr(time, "monotonic", lambda: clock[0])
        ctrl = _connected_controller()
        heartbeat = HAUIEvent(ServerRequest.HEARTBEAT, "")
        ctrl.process_event(heartbeat)
        ctrl._set_state(ConnectionState.DISCONNECTED, reason="heartbeat timeout")
        ctrl._set_state(ConnectionState.HANDSHAKING)
        ctrl._set_state(ConnectionState.CONNECTED)
        clock[0] += 60.0
        ctrl.process_event(heartbeat)

        assert ctrl.health()["late_heartbeats_24h"] == 0

    def test_a_reboot_without_a_timeout_is_no_late_heartbeat(self, monkeypatch):
        clock = [1000.0]
        monkeypatch.setattr(time, "monotonic", lambda: clock[0])
        ctrl = _connected_controller()
        heartbeat = HAUIEvent(ServerRequest.HEARTBEAT, "")
        ctrl.process_event(heartbeat)
        # The device reboots and asks for a new connection before the hub's
        # heartbeat timeout; it sends no heartbeats until it is connected again.
        clock[0] += 3.0
        ctrl.process_event(HAUIEvent(ServerRequest.REQ_CONNECTION, '{"name":"test"}'))
        ctrl._set_state(ConnectionState.CONNECTED)
        clock[0] += 20.0
        ctrl.process_event(heartbeat)

        health = ctrl.health()
        assert health["drops_24h"] == 1
        assert health["late_heartbeats_24h"] == 0


class TestHubHeartbeat:
    """Regression: a busy app worker delayed the hub→device heartbeat, the
    device force-disconnected the hub and woke the display to full brightness
    on its own. The heartbeat must therefore never touch the worker thread."""

    def _heartbeat_timers(self, app, ctrl):
        return [(cb, kw) for cb, kw in app.timers.values() if cb == ctrl._send_hub_heartbeat]

    def test_heartbeat_timer_is_loop_side_and_detached(self):
        app, _, ctrl = make_controller()

        ctrl._start_heartbeat_timer()

        # Registered as a repeating timer that runs on the event loop.
        timers = self._heartbeat_timers(app, ctrl)
        assert timers
        (timer_cb, kwargs) = timers[0]
        assert kwargs.get("on_loop") is True

        # Firing sends the heartbeat fire-and-forget, never via the worker.
        timer_cb({})
        esp = app.controller["esphome"]
        # The firmware action is bare ``hub_heartbeat``; the prefixed constant
        # must be stripped on the way out, or the device never finds the action.
        assert esp.detached == [("hub_heartbeat", "")]
        # Nothing queued on the worker send path.
        assert app.sent_esphome == []

    def test_heartbeat_timer_restarts_without_duplicating(self):
        app, _, ctrl = make_controller()

        ctrl._start_heartbeat_timer()
        assert len(self._heartbeat_timers(app, ctrl)) == 1
        ctrl._start_heartbeat_timer()
        assert len(self._heartbeat_timers(app, ctrl)) == 1

        ctrl._stop_heartbeat_timer()
        assert len(self._heartbeat_timers(app, ctrl)) == 0

    def test_heartbeat_skips_send_when_esphome_controller_missing(self):
        app, _, ctrl = make_controller()
        app.controller.pop("esphome")

        ctrl._send_hub_heartbeat({})

        assert app.sent_esphome == []


class _StubProxy:
    """Records what reaches the ESPHome proxy (the real transport boundary)."""

    def __init__(self):
        self.published: list = []
        self.detached: list = []

    def publish(self, name: str, value: Any = "") -> bool:
        self.published.append((name, value))
        return True

    def publish_detached(self, name: str, value: Any = "") -> None:
        self.detached.append((name, value))


def test_controller_publishes_the_bare_heartbeat_action_name():
    """The heartbeat must reach the device as ``hub_heartbeat``, not
    ``esphome.hub_heartbeat``: ESPHome matches its user services by the bare
    action name, so a prefixed name is dropped as "service not found" and the
    panel force-disconnects the hub — the display wake this fix prevents."""
    from custom_components.nspanel_haui.haui.controller.esphome import HAUIESPHomeController

    proxy = _StubProxy()
    ctrl = HAUIESPHomeController(DummyApp(), {"device_name": "kitchen"}, proxy, lambda event: None)

    ctrl.publish_detached(ServerResponse.HUB_HEARTBEAT)

    assert proxy.detached == [("hub_heartbeat", "")]
    # Detached means detached: it must not go through the blocking publish path.
    assert proxy.published == []


class TestConnectionCallback:
    """Every reported connect after the first follows a reported disconnect."""

    def _rebooted(self):
        _, cb, ctrl = make_controller()
        ctrl._set_state(ConnectionState.HANDSHAKING)
        ctrl._set_state(ConnectionState.CONNECTED)
        # The device rebooted without the hub timing out first.
        ctrl.process_event(HAUIEvent(ServerRequest.REQ_CONNECTION, '{"name":"test"}'))
        return cb, ctrl

    def test_a_device_reboot_reports_a_disconnect_before_the_reconnect(self):
        cb, ctrl = self._rebooted()
        ctrl._set_state(ConnectionState.CONNECTED)

        assert [call.args for call in cb.call_args_list] == [(True,), (False,), (True,)]

    def test_a_reboot_whose_handshake_times_out_is_reported_disconnected_once(self):
        cb, ctrl = self._rebooted()
        ctrl._set_state(ConnectionState.DISCONNECTED, reason="handshake timeout")

        assert [call.args for call in cb.call_args_list] == [(True,), (False,)]
