"""The app a Simulated preview runs: the real hub code on a virtual device.

A virtual panel is a second ``NSPanelHAUI`` app for one device, built from
the same stored config. Instead of the ESPHome native API it talks to a
browser:

- ``VirtualESPHomeProxy`` plays the firmware's side. Display commands
  (``send_command(s)``, ``goto_page``, brightness, sounds) go to a sink that
  forwards them to the editor; touches, swipes and hardware buttons come back
  from the editor as the same ``esphome.*`` events the firmware publishes.
- ``VirtualNSPanelHAUI`` reads entity states through a ``Sandbox``: input
  changes only simulated states, never a real entity.

The app never fires HA bus events, never persists to the panel store and
never checks for or installs firmware/TFT updates. ``VirtualPanelHost`` in
``virtual_panel.py`` owns it and fans its output out to the editor.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from time import monotonic
from typing import Any

from ...haui.controller.update import HAUIUpdateController
from ...haui.device import HAUIDevice
from ...haui.mapping.const import ESP_NS_EVENT, ESPEvent, ESPResponse, ServerRequest
from ...haui.picture.draw_wire import DRAW_FORMAT_COMPACT, DRAW_PIPELINE, decode_program
from ...hub.adapter import ItemProxy
from ...hub.app import NSPanelHAUI
from .button_entities import (
    RELAY_ENTITY_NAMES,
    ButtonSlot,
    button_entity_ids,
    button_state,
    buttons_message,
)
from .sample_data import sample_motion_snapshot
from .sandbox import Sandbox

_LOGGER = logging.getLogger(__name__)

# Sink for messages to the browser; must be safe to call from any thread.
Sink = Callable[[dict[str, Any]], None]

# Same value as the firmware's ``$heartbeat_interval`` substitution.
HEARTBEAT_INTERVAL = 5

# A camera stream's numbers move with every frame it paints, and the editor draws
# the Diagnostics card again for each report of them: one a second is what a
# reader can follow, and it matches the status poll the panel's own numbers come
# with.
STREAM_REPORT_INTERVAL = 1.0

# Firmware actions forwarded to the browser as ``{"type": "action", ...}``.
_FORWARDED_ACTIONS = frozenset(
    {"set_brightness", "play_sound", "play_rtttl", "display_off", "display_on"}
)
# Firmware actions a virtual device refuses: they would flash real hardware.
_REFUSED_ACTIONS = frozenset({"upload_tft_url", "install_firmware_url"})


class VirtualDevice(HAUIDevice):
    """Device of a virtual panel: leaves the firmware's auto switches alone.

    The switches belong to the real device, whose hub app keeps them in line
    with settings and the page on its screen. A hardware button switches its
    relay in the sandbox, as the firmware does on the real panel.
    """

    def process_event(self, event: Any) -> None:
        """Mirror ESPHome's press-edge relay action before the hub handles the event."""
        if event.value == "1" and event.name in (ESPEvent.BUTTON_LEFT, ESPEvent.BUTTON_RIGHT):
            side = "left" if event.name == ESPEvent.BUTTON_LEFT else "right"
            self._toggle_firmware_relay(side)
        super().process_event(event)

    def _toggle_firmware_relay(self, side: str) -> None:
        if not self.get(f"use_relay_{side}", True):
            return
        relay_name = RELAY_ENTITY_NAMES[side]
        entity_id = self.find_esphome_entity_id("switch", relay_name)
        if entity_id is None:
            self.log(f"Virtual panel: no {relay_name} switch on the device")
            return
        self.app.call_service("switch.toggle", target={"entity_id": entity_id})


class InertUpdateController(HAUIUpdateController):
    """Update controller of a virtual panel: never checks, never installs.

    Every entry point that would fetch from GitHub or flash the device
    answers at once instead; a saved config (``reload_options``) only takes
    the new settings.
    """

    def start_part(self) -> None:
        pass

    def stop_part(self) -> None:
        pass

    def reload_options(self, config: dict[str, Any]) -> None:
        self.config = config

    def on_connection_changed(self, connected: bool) -> None:
        pass

    def start_async_check(
        self,
        force_refresh: bool = False,
        *,
        on_complete: Callable[[dict[str, Any]], None] | None = None,
        **_kwargs: Any,
    ) -> None:
        if on_complete is not None:
            on_complete(self._check_result("virtual panel"))

    def start_async_tft_install(
        self,
        version: str | None,
        url: str | None,
        on_complete: Callable[[dict[str, Any]], None],
        *,
        size: int | None = None,
    ) -> None:
        on_complete(self.install_tft(version))

    def start_async_firmware_install(
        self,
        version: str | None,
        url: str | None,
        on_complete: Callable[[dict[str, Any]], None],
    ) -> None:
        on_complete({"firmware_installing": False, "firmware_install_error": "virtual panel"})

    def start_async_list_tft_releases(self, on_complete: Callable[[dict[str, Any]], None]) -> None:
        on_complete({"releases": [], "required": None, "error": "virtual panel"})

    def start_async_list_firmware_releases(
        self, on_complete: Callable[[dict[str, Any]], None]
    ) -> None:
        on_complete({"releases": [], "error": "virtual panel"})

    def install_tft(self, version: str | None = None) -> dict[str, Any]:
        return {"state": "error", "version": version, "last_error": "virtual panel"}

    def install_tft_url(self, url: str, size: int | None = None) -> dict[str, Any]:
        return {"state": "error", "version": None, "last_error": "virtual panel"}


class VirtualESPHomeProxy:
    """The firmware a Simulated preview runs against, in the browser.

    It answers a draw slice with the same fence the panel sends
    (``esphome.res_draw``), after the time those fills would take on the display,
    so the preview shows the same busy display and the same refused slice the
    panel does (``HAUIESPHomeController._send_draw_slice``). It also holds one
    program behind the one it streams, as a current firmware does
    (``draw_pipeline``, ``esphome/nspanel_haui/image.yaml``), so the hub sends a
    stream's slices the way it sends them to a real panel.
    """

    #: Fill instructions a second the modelled display paints, for the fence's
    #: delay: the panel's own rate is what sets a draw's pace, and this is the
    #: order of magnitude a Nextion manages for merged runs.
    FILLS_PER_SECOND = 2500
    #: Bounds of that delay: a fence must never be instant (nothing would ever look
    #: busy) and never hold a preview up for a whole second.
    MIN_FENCE_S = 0.02
    MAX_FENCE_S = 1.0

    def __init__(self, app: VirtualNSPanelHAUI, sink: Sink, device_info: dict[str, Any]) -> None:
        self._app = app
        self._sink = sink
        self._device_info = device_info
        self._listeners: list[Callable[..., None]] = []
        self._heartbeat_handle: str | None = None
        self._page: int = 0
        self._idle = False
        self._entities: dict[str, str] = {}
        #: The program the display paints, as ``(seq, runs)``, and the one held
        #: behind it (``draw_queue``): one slot, replaced by a newer program, as
        #: the firmware's ``haui_draw_pending`` is.
        self._draw_program: tuple[int, list[str]] | None = None
        self._draw_pending: tuple[int, list[str]] | None = None
        #: The timer that reports the streaming program's fence.
        self._draw_timer: str | None = None
        #: The camera stream's numbers as last reported, and when (throttled to
        #: ``STREAM_REPORT_INTERVAL``): they move with every frame.
        self._stream_reported: dict[str, Any] | None = None
        self._stream_report_at = 0.0
        # Debug switch: the next slice is drawn and then refused, so the preview
        # can be put through the failure path a real panel has (#: see publish).
        self.refuse_next_slice = False

    def set_device_info(self, device_info: dict[str, Any]) -> None:
        """Update the metadata reported by the simulated device."""
        self._device_info = dict(device_info)

    @property
    def idle(self) -> bool:
        """Whether the idle page shows, as last reported to the browser."""
        return self._idle

    @property
    def entities(self) -> dict[str, str]:
        """Widget name -> entity id, as last reported to the browser."""
        return dict(self._entities)

    # ESPHomeProxy interface

    def listen_event(
        self, cb: Callable[..., None], event_type: str, topic: str | None = None, **kw: Any
    ) -> None:
        self._listeners.append(cb)

    def cancel_listen_events(self) -> None:
        self._listeners.clear()
        if self._heartbeat_handle is not None:
            self._app.cancel_timer(self._heartbeat_handle)
            self._heartbeat_handle = None

    def publish(self, name: str, value: Any = "") -> bool:
        """Handle a firmware action the hub sends; runs on the app's worker."""
        if name == "send_command":
            self._sink({"type": "commands", "commands": [value]})
        elif name == "send_commands":
            self._sink({"type": "commands", "commands": list(value)})
        elif name == "draw_runs":
            # A slice the hub sends without a queue is numbered 0, the number no
            # report can match (``api.yaml``).
            self._stream_program(self._program_runs(value), seq=0)
        elif name == "draw_queue":
            # The hub sends one slice, packed for this firmware's ``draw_format``
            # (``haui/picture/draw_wire.py``), numbered so its fence can name it;
            # the browser paints display commands, exactly as the panel decodes
            # them.
            queued = value if isinstance(value, dict) else {"program": value}
            self._queue_program(
                self._program_runs(queued.get("program", "")),
                seq=int(queued.get("seq") or 0),
            )
        elif name == "draw_cancel":
            self._cancel_draw()
        elif name == "goto_page":
            # A page change ends a draw in flight: the fills already queued paint
            # before the switch, and nothing of the pass may follow them
            # (``goto_page`` in ``scripts_display.yaml``).
            self._cancel_draw()
            self._page = int(value)
            self._sink({"type": "page", "page": self._page})
            # The display reports every page change back (Preinitialize ``sendme``).
            self.emit(ESPEvent.PAGE, str(self._page))
        elif name == "hub_connection_response":
            self.emit(
                ServerRequest.RES_CONNECTION,
                json.dumps({"heartbeat_interval": str(HEARTBEAT_INTERVAL)}),
            )
        elif name == "req_device_state":
            self.emit(ESPResponse.RES_DEVICE_STATE, json.dumps(self._device_state()))
        elif name == "hub_connection_initialized":
            self._start_heartbeat()
        elif name in ("req_val", "req_txt"):
            # Answered by the browser with an esphome.read_response event.
            self._sink({"type": "request", "kind": name[4:], "name": value})
        elif name in _FORWARDED_ACTIONS:
            self._sink({"type": "action", "name": name, "value": value})
        elif name in _REFUSED_ACTIONS:
            _LOGGER.warning("Virtual panel refused '%s'", name)
            return False
        else:
            # hub_heartbeat, reset_last_interaction, ...: nothing on a virtual
            # device answers or needs them.
            _LOGGER.debug("Virtual panel ignored '%s'", name)
        self._report_idle()
        self._report_entities()
        self._report_camera_stream()
        return True

    def publish_detached(self, name: str, value: Any = "") -> None:
        """Fire-and-forget action (the hub→device heartbeat).

        A virtual device has no liveness to keep, so nothing answers it.
        """

    def _report_entities(self) -> None:
        """Tell the browser which widgets show which entity, when that changes."""
        navigation = self._app.controller.get("navigation")
        page = navigation.page if navigation is not None else None
        entities = page.entity_map() if page is not None and page.panel is not None else {}
        if entities != self._entities:
            self._entities = entities
            self._sink({"type": "entities", "map": entities})

    def _report_idle(self) -> None:
        """Tell the browser when the idle page starts or ends.

        Entering and leaving the idle page always draws a page, so checking
        after every display output catches each change.
        """
        navigation = self._app.controller.get("navigation")
        idle = bool(navigation is not None and navigation.idle_panel_active)
        if idle != self._idle:
            self._idle = idle
            self._sink({"type": "idle", "active": idle})

    def _report_camera_stream(self) -> None:
        """Tell the browser what this app's camera stream is doing, if anything.

        The Diagnostics card reads a camera stream's numbers from the status of
        the app it describes, and the panel's own app answers that poll. A
        Simulated preview runs its stream on this app, on a virtual display, so
        the numbers it draws with are reported here instead - the same
        ``stream_snapshot`` the panel's status carries.

        A stream that paints nothing (a still scene) and one that stopped leave
        no display output behind, so the heartbeat tick reports them too; the
        report is held back to one a second, and to a change, because the editor
        draws the card again for each one it receives.
        """
        now = monotonic()
        if now - self._stream_report_at < STREAM_REPORT_INTERVAL:
            return
        # The stream registry lives with the hub's camera stream, which a preview
        # only touches once a page hands its picture area over.
        from ...hub.camera_stream import stream_snapshot  # noqa: PLC0415

        snapshot = stream_snapshot(self._app)
        if snapshot == self._stream_reported:
            return
        self._stream_reported = snapshot
        self._stream_report_at = now
        self._sink({"type": "camera_stream", "stream": snapshot})

    # firmware side

    def connect(self) -> None:
        """Start the connection handshake, as a booting device does."""
        self.emit(ServerRequest.REQ_CONNECTION, json.dumps(self._device_info))

    def emit(self, name: str, value: str = "") -> None:
        """Publish a device event to the hub; safe to call from any thread."""
        data = {"name": str(name), "value": value}
        for cb in list(self._listeners):
            self._app.hass.loop.call_soon_threadsafe(self._app.dispatch, cb, ESP_NS_EVENT, data, {})

    def _program_runs(self, program: Any) -> list[str]:
        """The display instructions a packed program decodes to."""
        parts = program if isinstance(program, list) else [program]
        runs: list[str] = []
        for part in parts:
            runs.extend(decode_program(str(part)))
        return runs

    def _stream_program(self, runs: list[str], *, seq: int) -> None:
        """Paint a program and arm its fence, as the firmware streams it.

        ``haui_draw_runs`` is ``mode: restart``: a program that arrives while one
        streams replaces it, and the replaced one never reports. So the fence still
        armed for it is dropped here - otherwise the preview would report two
        programs where the panel reports one.
        """
        self._disarm_fence()
        self._sink({"type": "commands", "commands": runs})
        self._draw_program = (seq, list(runs))
        self._arm_fence(seq, len(runs))

    def _queue_program(self, runs: list[str], *, seq: int) -> None:
        """Take a program while one streams (``haui_draw_queue``).

        The firmware holds one program behind the one it streams - a newer one
        replaces it, since it is the picture the hub wants and the replaced one
        was never painted - and starts it the moment that one's fence is queued.
        A program that arrives while nothing streams starts at once.
        """
        if self._draw_program is None:
            self._stream_program(runs, seq=seq)
            return
        if self._draw_pending is not None:
            _LOGGER.debug(
                "Virtual panel replaced held program %s with %s", self._draw_pending[0], seq
            )
        self._draw_pending = (seq, list(runs))

    def _arm_fence(self, seq: int, runs: int) -> None:
        """Report a program back when the modelled display has painted it.

        The real firmware measures from the first run it queued to the readback
        that can only answer after the last one was sent, and the hub sends the
        next slice on that report (``HAUIESPHomeController.on_draw_report``). The
        preview does the same, so a frame arriving mid-draw is skipped here too.
        """
        refused = self.refuse_next_slice
        self.refuse_next_slice = False
        delay = max(self.MIN_FENCE_S, min(self.MAX_FENCE_S, runs / self.FILLS_PER_SECOND))
        # Every fence carries the number of its own program and that program's
        # run count, so a pipelining hub can tell two outstanding ones apart.
        payload = json.dumps(
            {"ok": not refused, "runs": runs, "elapsed_ms": round(delay * 1000), "seq": seq}
        )
        self._draw_timer = self._app.run_in(
            lambda _kwargs: self._draw_fence(payload, refused=refused), delay
        )

    def _disarm_fence(self) -> None:
        """Drop the fence still armed for the program streaming, if any."""
        if self._draw_timer is not None:
            self._app.cancel_timer(self._draw_timer)
            self._draw_timer = None

    def _draw_fence(self, payload: str, *, refused: bool) -> None:
        """``esphome.res_draw`` for the streaming program, then the one held behind it.

        A refused program takes the held one with it: painting it would put part
        of a picture the hub has given up on onto the display, and the hub paints
        the rectangle whole from there (``haui_draw_report``).
        """
        self._draw_timer = None
        self._draw_program = None
        if refused:
            self._draw_pending = None
        self.emit(ESPEvent.RES_DRAW, payload)
        held, self._draw_pending = self._draw_pending, None
        if held is not None:
            seq, runs = held
            self._stream_program(runs, seq=seq)

    def _cancel_draw(self) -> None:
        """Drop the program in flight and the one held (``haui_draw_cancel``)."""
        self._disarm_fence()
        self._draw_program = None
        self._draw_pending = None

    def _start_heartbeat(self) -> None:
        if self._heartbeat_handle is None:
            self._heartbeat_handle = self._app.run_every(
                self._beat,
                f"now+{HEARTBEAT_INTERVAL}",
                HEARTBEAT_INTERVAL,
            )

    def _beat(self, _kwargs: Any = None) -> None:
        """The hub→device beat, and the camera stream's slower readings with it.

        A stream that paints nothing new still has numbers worth watching (its
        rate, what a frame cost, what it dropped), and its own frames are the
        only other thing that would report them.
        """
        self.emit(ServerRequest.HEARTBEAT)
        self._report_camera_stream()

    def _device_state(self) -> dict[str, Any]:
        return {
            "page": self._page,
            "brightness": 100,
            "button_left": 0,
            "button_right": 0,
            "relay_left": 0,
            "relay_right": 0,
            "use_relay_left": 0,
            "use_relay_right": 0,
            "display_state": "on",
            "yaml_version": self._device_info.get("yaml_version", ""),
            # Empty means "unknown" to the hub, never "outdated".
            "tft_version": self._device_info.get("tft_version", ""),
            "firmware_variant": self._device_info.get("firmware_variant", ""),
            # The sandbox firmware is this tree's, so it decodes the newest packed
            # runs the hub sends and the preview replays them either way.
            "draw_format": DRAW_FORMAT_COMPACT,
            # A camera stream takes the hub's lookahead path here, as it does on a
            # current panel: the simulator holds one program behind the one it
            # paints and reports each with its own number.
            "draw_pipeline": DRAW_PIPELINE,
            "ssid": "",
            "rssi": 0,
        }


class SandboxItemProxy(ItemProxy):
    """``ItemProxy`` that reads through the sandbox and routes calls via the virtual app."""

    def __init__(self, app: VirtualNSPanelHAUI, entity_id: str) -> None:
        super().__init__(app.hass, app.hass.loop, entity_id, proxy=app)
        self._app = app

    @property
    def state(self) -> Any:
        sim = self._app.sandbox.get(self.entity_id)
        return sim.state if sim else None

    @property
    def last_updated(self) -> Any:
        sim = self._app.sandbox.get(self.entity_id)
        return sim.last_updated if sim else None

    @property
    def attributes(self) -> dict[str, Any]:
        sim = self._app.sandbox.get(self.entity_id)
        return dict(sim.attributes) if sim else {}

    def call_service(self, service: str, **kwargs: Any) -> None:
        domain = self.entity_id.split(".", 1)[0]
        self._app.call_service(
            f"{domain}.{service}", target={"entity_id": self.entity_id}, service_data=kwargs
        )


class VirtualNSPanelHAUI(NSPanelHAUI):
    """``NSPanelHAUI`` for the editor's virtual panel (see module docstring)."""

    def __init__(
        self,
        hass: Any,
        name: str,
        config_args: dict[str, Any],
        *,
        runtime_device_name: str,
        ha_device_id: str | None,
        sink: Sink,
        device_info: dict[str, Any],
    ) -> None:
        super().__init__(
            hass,
            name,
            config_args,
            runtime_device_name=runtime_device_name,
            ha_device_id=ha_device_id,
        )
        self.sandbox = Sandbox(self.read_real_state)
        self._sink = sink
        self._sandbox_listeners: dict[str, tuple[str, str | None, Callable[..., None]]] = {}
        # Hardware buttons (see button_entities.py), from simulated states.
        self._button_entity_ids: dict[ButtonSlot, str] = {}
        self._button_handles: dict[ButtonSlot, str] = {}
        self._button_states: dict[ButtonSlot, str] = {}
        self.virtual_esphome = VirtualESPHomeProxy(self, sink, device_info)

    def read_real_state(self, entity_id: str) -> tuple[str, dict[str, Any]] | None:
        """Read a real state for the sandbox, before simulated states are laid over it."""
        state = self.hass.states.get(entity_id)
        return (state.state, dict(state.attributes)) if state else None

    async def async_camera_snapshot(self, entity_id: str, *, width: int, height: int) -> bytes:
        """Answer the sample world's cameras with the sample world's moving picture.

        A new camera panel's preview names a sample camera, and no Home Assistant
        camera answers to that entity id: its stream would show nothing at all, and
        the one thing a preview is for - judging a quality - needs a picture that
        moves. The sample world draws it; every other camera is asked for real, and so
        is a sample camera's name that an instance happens to use itself - a preview
        must never show a drawing where the user's own camera would be.
        """
        picture = None
        if self.hass.states.get(entity_id) is None:
            picture = sample_motion_snapshot(entity_id, width=width, height=height)
        if picture is not None:
            return picture
        return await super().async_camera_snapshot(entity_id, width=width, height=height)

    def start_button_state_tracking(self) -> None:
        """Publish the hardware buttons and follow their simulated states.

        Call again after a config change: it follows the new entities.
        """
        for key, entity_id in button_entity_ids(self.device).items():
            self._track_button_state(key, entity_id)
        self._publish_button_states()

    def _track_button_state(self, key: ButtonSlot, entity_id: str | None) -> None:
        if self._button_entity_ids.get(key) != entity_id:
            handle = self._button_handles.pop(key, None)
            if handle is not None:
                self.cancel_listen_state(handle)
            self._button_entity_ids.pop(key, None)
            if entity_id:
                self._button_entity_ids[key] = entity_id
                self._button_handles[key] = self.listen_state(
                    lambda _entity, _attribute, _old, _new, _kwargs, button=key: (
                        self._on_button_state_changed(button)
                    ),
                    entity_id,
                )
        if entity_id:
            item = self.get_item(entity_id)
            self._button_states[key] = button_state(item.state, item.attributes, entity_id)
        else:
            self._button_states.pop(key, None)

    def _on_button_state_changed(self, key: ButtonSlot) -> None:
        entity_id = self._button_entity_ids[key]
        item = self.get_item(entity_id)
        self._button_states[key] = button_state(item.state, item.attributes, entity_id)
        self._publish_button_states()

    def _publish_button_states(self) -> None:
        self._sink(buttons_message(self._button_entity_ids, self._button_states))

    def stop_button_state_tracking(self) -> None:
        """Release the state listeners when the virtual app stops."""
        for handle in self._button_handles.values():
            self.cancel_listen_state(handle)
        self._button_handles.clear()
        self._button_entity_ids.clear()

    def _create_device(self, config: dict[str, Any]) -> HAUIDevice:
        return VirtualDevice(self, config)

    def _create_update_controller(self, config: dict[str, Any]) -> HAUIUpdateController:
        return InertUpdateController(self, config)

    # HAAdapter overrides

    def get_plugin_api(
        self, plugin_name: str, device_name: str = "", device_id: str | None = None
    ) -> Any:
        if plugin_name != "ESPHome":
            raise ValueError(f"Unsupported plugin: {plugin_name}")
        return self.virtual_esphome

    def fire_event(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        # Automations listen for the real device's events; a preview must not trigger them.
        _LOGGER.debug("Virtual panel suppressed event %s", event_type)

    def item_exists(self, entity_id: str) -> bool:
        return self.sandbox.get(entity_id) is not None

    def get_item(self, entity_id: str) -> SandboxItemProxy:
        return SandboxItemProxy(self, entity_id)

    def listen_state(
        self,
        cb: Callable[..., None],
        entity_id: str,
        attribute: str | None = None,
        **kwargs: Any,
    ) -> str:
        handle = super().listen_state(cb, entity_id, attribute=attribute, **kwargs)
        self._sandbox_listeners[handle] = (entity_id, attribute, cb)
        return handle

    def cancel_listen_state(self, handle: str) -> None:
        self._sandbox_listeners.pop(handle, None)
        super().cancel_listen_state(handle)

    def call_service(
        self,
        service: str,
        return_response: bool = False,
        raise_on_error: bool = False,
        **kwargs: Any,
    ) -> Any:
        if return_response:
            # Queries such as weather/get_forecasts change nothing.
            return super().call_service(service, return_response, raise_on_error, **kwargs)
        domain, svc, service_data, target = self._split_service_call(service, dict(kwargs))
        self.simulate_service(domain, svc, _target_entity_ids(target), service_data or {})
        return True if raise_on_error else None

    # sandbox

    def simulate_service(
        self, domain: str, service: str, entity_ids: list[str], data: dict[str, Any]
    ) -> None:
        simulated, changes = self.sandbox.apply(domain, service, entity_ids, data)
        if not simulated:
            self.log(f"Sandbox: {domain}.{service} is not simulated", level="DEBUG")
            return
        if changes:
            self._report_sandbox_state()
        for entity_id, old, new in changes:
            self._notify_sandbox_change(entity_id, old, new)

    def reset_sandbox(self) -> None:
        """Drop the simulated states, so every entity shows its real state again."""
        for entity_id in self.sandbox.reset():
            # The listener sees the real state as the new value.
            self._notify_sandbox_change(entity_id, None, self.sandbox.get(entity_id))
        self._report_sandbox_state()

    def _report_sandbox_state(self) -> None:
        self._sink({"type": "sandbox", "changed": self.sandbox.has_changes})

    def _notify_sandbox_change(self, entity_id: str, old: Any, new: Any) -> None:
        for handle, (listen_id, attribute, cb) in list(self._sandbox_listeners.items()):
            if listen_id != entity_id:
                continue
            attr = attribute or "state"
            if attr in ("state", "all"):
                old_val = old.state if old else None
                new_val = new.state if new else None
            else:
                old_val = old.attributes.get(attr) if old else None
                new_val = new.attributes.get(attr) if new else None
                if old_val == new_val:
                    continue
            # Queued like a real state change, so it runs after the current callback.
            self.hass.loop.call_soon_threadsafe(
                self.dispatch, self._fire_state, handle, cb, entity_id, attr, old_val, new_val
            )


def _target_entity_ids(target: dict[str, Any] | None) -> list[str]:
    if not target:
        return []
    ids = target.get("entity_id", [])
    return [ids] if isinstance(ids, str) else list(ids)
