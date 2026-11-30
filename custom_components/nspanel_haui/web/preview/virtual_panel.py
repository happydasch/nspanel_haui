"""Virtual panel: the editor's sandbox preview, driven by the real hub code.

A virtual panel is a second ``NSPanelHAUI`` app for one device, built from
the same stored config. Instead of the ESPHome native API it talks to a
browser:

- ``VirtualESPHomeProxy`` plays the firmware's side. Display commands
  (``send_command(s)``, ``goto_page``, brightness, sounds) go to a sink that
  forwards them to the editor; touches, swipes and hardware buttons come back
  from the editor as the same ``esphome.*`` events the firmware publishes.
- ``VirtualNSPanelHAUI`` reads entity states through a ``Sandbox``: input
  changes only simulated states, never a real entity.
- The app never fires HA bus events, never persists to the panel store and
  never checks for or installs firmware/TFT updates.

``VirtualPanelHost`` owns the one virtual app of a device (see
``web/websocket.py``). Every open sandbox preview of the device is a viewer of
that app, and the editor's panel cards are rendered on it too: each card runs
its panel's page in isolation (``_PanelRender``), so a card never moves what a
viewer sees. Dashboard cards in Home panel mode watch the host's home stream
(``home_stream.py``), which keeps such a render of the home panel running. The
live preview, which shows and drives the real panel, is ``live_panel.py``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections.abc import Callable
from datetime import datetime
from typing import Any

from ...haui.abstract.haui_panel import HAUIPanel
from ...haui.controller.update import HAUIUpdateController
from ...haui.device import HAUIDevice
from ...haui.mapping.const import (
    ESP_NS_EVENT,
    ESPAction,
    ESPCommand,
    ESPEvent,
    ESPResponse,
    ServerRequest,
)
from ...haui.mapping.descriptor import _
from ...haui.mapping.panel import PANEL_MAPPING, POPUP_PANEL_MAPPING
from ...haui.page.camera import CameraPage, picture_rect, quality_profile
from ...haui.utils.draw_wire import DRAW_FORMAT_PACKED, decode_program
from ...haui.utils.image_stream import ImageStreamError
from ...haui.utils.page import get_page_class_for_panel, get_page_id_for_panel
from ...haui.utils.text import get_translation
from ...haui.version import get_integration_version
from ...hub.adapter import ItemProxy
from ...hub.app import NSPanelHAUI
from ...hub.camera_stream import plan_still_frame
from .button_entities import (
    RELAY_ENTITY_NAMES,
    ButtonEntities,
    ButtonSlot,
    button_entity_ids,
    button_state,
    buttons_message,
)
from .home_stream import HomeStream
from .sample_data import PREVIEW_ENTITIES, SAMPLE_CAMERAS, sample_forecast, sample_snapshot
from .sandbox import Sandbox, SimState

_LOGGER = logging.getLogger(__name__)

# Sink for messages to the browser; must be safe to call from any thread.
Sink = Callable[[dict[str, Any]], None]

# Device events the browser may inject: what a person can do to a real panel.
BROWSER_EVENTS: frozenset[str] = frozenset(
    {
        ESPEvent.COMPONENT,
        ESPEvent.TOUCH_START,
        ESPEvent.TOUCH_END,
        ESPEvent.GESTURE,
        ESPEvent.BUTTON_LEFT,
        ESPEvent.BUTTON_RIGHT,
        # The browser holds the widget values the hub reads (sliders).
        ESPResponse.READ_RESPONSE,
    }
)

# Same value as the firmware's ``$heartbeat_interval`` substitution.
HEARTBEAT_INTERVAL = 5

# Seconds a card render waits for a camera snapshot. A render is interactive and a
# card keeps the page's placeholder meanwhile, so it gives up sooner than a stream,
# which has a panel to keep up to date and retries for as long as a page is shown.
CARD_SNAPSHOT_TIMEOUT = 5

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

    def install_tft_url(self, url: str) -> dict[str, Any]:
        return {"state": "error", "version": None, "last_error": "virtual panel"}


class VirtualESPHomeProxy:
    """The firmware a Simulated preview runs against, in the browser.

    It answers a draw slice with the same fence the panel sends
    (``esphome.res_draw``), after the time those fills would take on the display,
    so the preview shows the same busy display and the same refused slice the
    panel does (``HAUIESPHomeController._send_draw_slice``).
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
            # The hub sends one slice, packed for this firmware's ``draw_format``
            # (``haui/utils/draw_wire.py``); the browser paints display commands,
            # exactly as the panel decodes them.
            program = value if isinstance(value, list) else str(value)
            runs = program if isinstance(program, list) else [program]
            commands: list[str] = []
            for run in runs:
                commands.extend(decode_program(str(run)))
            self._sink({"type": "commands", "commands": commands})
            self._schedule_fence(len(commands))
        elif name == "goto_page":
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

    # firmware side

    def connect(self) -> None:
        """Start the connection handshake, as a booting device does."""
        self.emit(ServerRequest.REQ_CONNECTION, json.dumps(self._device_info))

    def emit(self, name: str, value: str = "") -> None:
        """Publish a device event to the hub; safe to call from any thread."""
        data = {"name": str(name), "value": value}
        for cb in list(self._listeners):
            self._app.hass.loop.call_soon_threadsafe(self._app.dispatch, cb, ESP_NS_EVENT, data, {})

    def _schedule_fence(self, runs: int) -> None:
        """Report the slice back when the modelled display has painted it.

        The real firmware measures from the first run it queued to the readback
        that can only answer after the last one was sent, and the hub sends the
        next slice on that report (``HAUIESPHomeController.on_draw_report``). The
        preview does the same, so a frame arriving mid-draw is skipped here too.
        """
        refused = self.refuse_next_slice
        self.refuse_next_slice = False
        delay = max(self.MIN_FENCE_S, min(self.MAX_FENCE_S, runs / self.FILLS_PER_SECOND))
        payload = json.dumps({"ok": not refused, "runs": runs, "elapsed_ms": round(delay * 1000)})
        self._app.run_in(lambda _kwargs: self.emit(ESPEvent.RES_DRAW, payload), delay)

    def _start_heartbeat(self) -> None:
        if self._heartbeat_handle is None:
            self._heartbeat_handle = self._app.run_every(
                lambda _kwargs: self.emit(ServerRequest.HEARTBEAT),
                f"now+{HEARTBEAT_INTERVAL}",
                HEARTBEAT_INTERVAL,
            )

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
            # The sandbox firmware is this tree's, so it decodes the packed runs
            # the hub sends and the preview replays them either way.
            "draw_format": DRAW_FORMAT_PACKED,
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
        self.sandbox = Sandbox(self._read_real_state)
        self._sink = sink
        self._sandbox_listeners: dict[str, tuple[str, str | None, Callable[..., None]]] = {}
        # Hardware buttons (see button_entities.py), from simulated states.
        self._button_entity_ids: dict[ButtonSlot, str] = {}
        self._button_handles: dict[ButtonSlot, str] = {}
        self._button_states: dict[ButtonSlot, str] = {}
        self.virtual_esphome = VirtualESPHomeProxy(self, sink, device_info)

    def _read_real_state(self, entity_id: str) -> tuple[str, dict[str, Any]] | None:
        state = self.hass.states.get(entity_id)
        return (state.state, dict(state.attributes)) if state else None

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


def _read_panel(app: Any, controller: Any) -> tuple[dict[str, Any], list[Any]]:
    """The panel's own state and its queued notifications; runs on its app's worker."""
    return app.get_preview_state(), controller.get_notifications()


def _target_entity_ids(target: dict[str, Any] | None) -> list[str]:
    if not target:
        return []
    ids = target.get("entity_id", [])
    return [ids] if isinstance(ids, str) else list(ids)


def _translated(value: Any, locale: str) -> Any:
    """A preview kwarg in the device's language: display text and lists of it."""
    if isinstance(value, str):
        return get_translation(value, locale)
    if isinstance(value, list):
        return [get_translation(v, locale) if isinstance(v, str) else v for v in value]
    return value


def _panel_entity(panel_config: dict[str, Any]) -> str:
    """The entity a panel config names; the editor saves an empty one as ``{"item": None}``."""
    item = panel_config.get("item") or panel_config.get("item_id")
    if isinstance(item, dict):
        item = item.get("item")
    return str(item or "")


def _has_item(panel_config: dict[str, Any]) -> bool:
    """Whether a panel names its entity."""
    return bool(_panel_entity(panel_config))


def _sample_rank(state: Any) -> int:
    """How well an entity shows what its page can do: on, then off, then no state."""
    if state is None or state.state in ("unavailable", "unknown"):
        return 2
    return 1 if state.state == "off" else 0


def _sample_entity_ids(hass: Any, domains: tuple[str, ...], limit: int) -> list[str]:
    """Pick representative available entities for an entity-popup preview."""
    entity_ids = {
        entity_id for domain in domains for entity_id in hass.states.async_entity_ids(domain)
    }
    return sorted(entity_ids, key=lambda e: (_sample_rank(hass.states.get(e)), e))[:limit]


def _real_camera(hass: Any) -> str:
    """The instance's own camera, for a card whose panel names a sample one.

    The sample world's cameras stand in for the camera a *new* panel will be
    pointed at, and its picture is a drawing: an instance that has a camera of its
    own shows that one instead, so the Add panel catalog previews the picture the
    user will actually see. Ranked by availability and then by entity id, so a
    camera that answers wins over a dead one and two renders show the same picture.
    """
    entity_ids = [
        entity_id
        for entity_id in hass.states.async_entity_ids("camera")
        if entity_id not in SAMPLE_CAMERAS
    ]
    if not entity_ids:
        return ""
    return min(
        entity_ids,
        key=lambda entity_id: (_sample_rank(hass.states.get(entity_id)), entity_id),
    )


def _example_entity_ids(domains: tuple[str, ...], limit: int) -> list[str]:
    """Pick deterministic preview-only entities, independent of Home Assistant state."""
    domain_set = set(domains)
    entity_ids = [
        entity_id for entity_id in PREVIEW_ENTITIES if entity_id.partition(".")[0] in domain_set
    ]
    if domains == ("sensor",):
        sensor_order = {
            "sensor.haui_preview_kitchen_temperature": 0,
            "sensor.haui_preview_outside": 1,
            "sensor.haui_preview_robot_battery": 2,
        }
        entity_ids.sort(key=lambda entity_id: sensor_order[entity_id])
    return entity_ids[:limit]


def _sample_item_domains() -> tuple[str, ...]:
    """Entity domains supported by panels, in their registered order."""
    return tuple(
        dict.fromkeys(
            option.domain
            for _, page_class in PANEL_MAPPING.values()
            for option in page_class.DESCRIPTOR.options
            if option.kind == "item" and option.domain
        )
    )


# Sample context a popup that only opens with context shows on its card.
# Preview content, not panel configuration: keys the panel config sets win.
_PREVIEW_KWARGS: dict[str, dict[str, Any]] = {
    "notify": {
        "notification": _("Example notification: your message text appears here."),
        "icon": "mdi:bell",
        "icon_color": "#f69d31",
        "btn_right": _("Confirm"),
    },
    "select": {"items": ["Home", "Away", "Night", "Movie"], "selected": "Home"},
    "popup_unlock": {"unlock_panel": {"key": "locked_panel", "unlock_code": "1234"}},
}


# Example values used only by the Add panel catalog's temporary, keyless previews.
_PREVIEW_CONFIG: dict[str, dict[str, Any]] = {
    "qr": {"essid": "NSPanel", "password": "12345678"},
    "weather": {"forecast_type": "daily"},
}


def preview_kwargs(hass: Any, panel_config: dict[str, Any]) -> dict[str, Any]:
    """The context and example data a popup or new-panel preview opens with.

    Popup cards use the descriptor's sample context, and entity popups open
    for an entity of their ``item`` option's domain. The Add panel catalog
    uses fixed, preview-only entity samples so it renders without configured
    Home Assistant entities or changing the panel configuration.
    """
    panel_type = str(panel_config.get("type", ""))
    mapping = PANEL_MAPPING.get(panel_type)
    if mapping is None:
        return {}
    descriptor = mapping[1].DESCRIPTOR
    kwargs = {
        key: value
        for key, value in _PREVIEW_KWARGS.get(panel_type, {}).items()
        if key not in panel_config
    }
    entity_popup = panel_config.get("key") in POPUP_PANEL_MAPPING
    add_preview = not panel_config.get("key")
    if entity_popup and not _has_item(panel_config):
        item_option = next(
            (o for o in descriptor.options if o.key == "item" and o.kind == "item"), None
        )
        if item_option and item_option.domain:
            entity_ids = _sample_entity_ids(hass, (item_option.domain,), 1)
            if entity_ids:
                kwargs.update(item=entity_ids[0], item_id=entity_ids[0])
    elif add_preview:
        sample_config = _PREVIEW_CONFIG.get(panel_type, {})
        kwargs.update(
            {key: value for key, value in sample_config.items() if key not in panel_config}
        )

        for option in descriptor.options:
            if option.kind == "item" and option.domain:
                if (option.key == "item" and _has_item(panel_config)) or panel_config.get(
                    option.key
                ):
                    continue
                entity_ids = _example_entity_ids((option.domain,), 1)
                if entity_ids:
                    kwargs[option.key] = {"item": entity_ids[0]}
            elif option.kind in ("item_list", "list_entities"):
                if panel_config.get(option.key):
                    continue
                if option.kind == "list_entities" and option.domain:
                    domains: tuple[str, ...] = (option.domain,)
                elif option.key in ("items", "info_items") and panel_type in ("clock", "weather"):
                    domains = ("sensor",)
                else:
                    domains = (
                        tuple(
                            dict.fromkeys(
                                item.domain
                                for item in descriptor.options
                                if item.kind == "item" and item.key != "item" and item.domain
                            )
                        )
                        or _sample_item_domains()
                    )
                limit = option.max_items or 6
                entity_ids = _example_entity_ids(domains, limit)
                if entity_ids:
                    if option.kind == "list_entities":
                        kwargs[option.key] = entity_ids
                    else:
                        kwargs[option.key] = [{"item": entity_id} for entity_id in entity_ids]
    return kwargs


def _navigation_kwargs(app: Any, kwargs: dict[str, Any]) -> dict[str, Any]:
    """Preview kwargs as navigation passes them: display text in the device's language."""
    locale = app.device.get_locale()
    kwargs = {key: _translated(value, locale) for key, value in kwargs.items()}
    if isinstance(kwargs.get("unlock_panel"), dict):
        # Navigation passes the panel to unlock as a locked panel object.
        unlock_panel = HAUIPanel(app, kwargs["unlock_panel"])
        unlock_panel.set_state("locked", True)
        kwargs["unlock_panel"] = unlock_panel
    return kwargs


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
    ) -> None:
        self._app = app
        self._service_responses = service_responses
        self._recorder = esphome
        self._camera_frame = list(camera_frame or [])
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
    # fetched from Home Assistant here. A page that has no frame yet keeps its
    # placeholder, which is also what the panel shows before its first frame.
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
        """Replay the program the panel drew for this picture; never fetch one.

        A card repaints from the page's own commands, and nothing here may reach
        the network or the app's worker: the cover the device drew whole for this
        very picture is replayed as it was painted (``CoverPrograms``), so a card
        of a media page shows the sleeve the panel shows. A picture the device has
        not drawn is no picture here either - the player's icon and the info
        page's picture name stand in for it, as on a panel still waiting.
        """
        runs = self._app.cover_program(url, rect)
        if runs:
            on_done(runs, None)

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
        self.sandbox = _RenderSandbox(Sandbox(app._read_real_state), {})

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
            )
        )
        kwargs = _navigation_kwargs(view, kwargs)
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


class VirtualPanelHost:
    """The editor's virtual panel for one device: one app for every preview.

    Sandbox previews are viewers of the virtual app's display output, and its
    simulated states are shared by all of them. Panel cards render single
    panels in isolation on the same app.
    """

    def __init__(
        self,
        hass: Any,
        device_name: str,
        config_args: dict[str, Any],
        *,
        ha_device_id: str | None = None,
        device_info: dict[str, Any] | None = None,
    ) -> None:
        self._viewers: dict[str, Sink] = {}
        self._ready_viewers: set[str] = set()
        # Physical notification id -> its copy in the virtual queue.
        self._preview_notification_ids: dict[str, str] = {}
        # The device's running app as followed for the cards (async_follow_panel).
        self._panel_source: Any | None = None
        self._unfollow_panel: Callable[[], None] | None = None
        self._unfollow_output: Callable[[], None] | None = None
        # The hardware buttons, as the cards' frame draws them (real states).
        self._buttons: ButtonEntities | None = None
        self._viewers_lock = threading.Lock()
        self._connected = False
        info = {
            "name": device_name,
            "friendly_name": device_name,
            "ip": "",
            "ssid": "",
            "rssi": 0,
            "uptime": 0,
            "yaml_version": get_integration_version() if device_info is None else "",
            "tft_version": "",
            "firmware_variant": "",
        }
        info.update({k: v for k, v in (device_info or {}).items() if k in info})
        self._device_info = dict(info)
        self._follow: asyncio.Future[None] | None = None
        self.app = VirtualNSPanelHAUI(
            hass,
            f"virtual_{device_name}",
            config_args,
            runtime_device_name=device_name,
            ha_device_id=ha_device_id,
            sink=self._broadcast,
            device_info=info,
        )
        # Dashboard cards in Home panel mode (web/card.py).
        self.home = HomeStream(
            self.app,
            lambda panel_config: _PanelRender(self.app, panel_config, {}, {}, stream=True),
        )

    async def async_start(self) -> None:
        """Initialize the app. Its display boots when the first viewer attaches."""
        await self.app.async_run_on_worker(self.app.initialize)
        await self.async_set_device_info(self._device_info)

    async def async_set_device_info(self, device_info: dict[str, Any]) -> None:
        """Apply physical-device metadata to the simulated app on its worker.

        Only the metadata keys are taken (versions, network, name): the rest of
        the physical device's info (``display_state``, ``page``, ...) describes
        its display, and a dark panel would pause the preview's cycle cards.
        """
        self._device_info.update({k: v for k, v in device_info.items() if k in self._device_info})
        info = dict(self._device_info)

        def _set_device_info() -> None:
            self.app.device.set_device_info(dict(info))
            self.app.virtual_esphome.set_device_info(info)

        await self.app.async_run_on_worker(_set_device_info)

    async def async_follow_device(self, running: Any) -> None:
        """Take the physical device's metadata (versions, network) for previews and cards."""
        if self._follow is None or self._follow.done():
            self._follow = asyncio.ensure_future(self._async_follow_device(running))
        await asyncio.shield(self._follow)

    async def _async_follow_device(self, running: Any) -> None:
        device_info = await running.async_run_on_worker(lambda: dict(running.device.device_info))
        await self.async_set_device_info(device_info)

    async def async_follow_panel(self, running: Any) -> None:
        """Mirror the physical panel for the cards: its queue, state and buttons.

        Every change of the panel's notification queue is applied to the
        virtual app's queue (read-only: a notification dismissed in the
        preview stays queued on the panel) and, with the panel's own state and
        how many notifications it has queued, told to the home-panel cards. One
        subscription per device serves every card.

        An image the panel draws (`nspanel_haui.show_image`) is display output,
        not state, so it arrives through the panel's output subscription and is
        painted on the virtual display while both show the same page.

        The hardware buttons come from Home Assistant's real entity states, so
        a preview's simulated states never reach the cards.
        """
        if self._panel_source is running:
            return
        self._stop_following_panel()
        self._panel_source = running
        controller = running.controller["notification"]

        def _changed(state: dict[str, Any]) -> None:
            # On the physical app's worker, so its queue is read there.
            queued = controller.get_notifications()
            loop = self.app.hass.loop
            loop.call_soon_threadsafe(self.app.dispatch, self._sync_notifications, queued)
            loop.call_soon_threadsafe(self.app.dispatch, self.home.set_panel, state, len(queued))

        def _output(command: str, value: Any) -> None:
            # Also on the physical app's worker: its page is read there.
            if command != ESPAction.DRAW_RUNS:
                return
            navigation = running.controller["navigation"]
            panel = navigation.panel
            if panel is None:
                return
            runs = list(value)
            self.app.hass.loop.call_soon_threadsafe(
                self.app.dispatch,
                self._mirror_draw,
                running,
                panel.get("key"),
                runs,
            )

        self._unfollow_panel = running.subscribe_preview_state(_changed)
        self._unfollow_output = running.subscribe_preview_output(_output, overlays_only=True)
        state, snapshot = await running.async_run_on_worker(_read_panel, running, controller)
        await self.app.async_run_on_worker(self._sync_notifications, snapshot)
        await self.app.async_run_on_worker(self.home.set_panel, state, len(snapshot))
        await self.async_follow_buttons(running)

    def _mirror_draw(self, source: Any, panel_key: str, runs: list[str]) -> None:
        """Mirror service overlays only on the same configured panel, not just its HMI page."""
        page = self.app.controller["navigation"].page
        if (
            source is self._panel_source
            and page is not None
            and page.panel is not None
            and page.panel.get("key") == panel_key
        ):
            self.app.controller["esphome"].draw_stream_frame(runs, full=False)

    async def async_follow_buttons(self, running: Any) -> None:
        """Track the entities of the device's hardware buttons for the cards' frame."""
        if self._buttons is None:
            self._buttons = ButtonEntities(self.app.hass, self._buttons_changed)
        entity_ids = await running.async_run_on_worker(button_entity_ids, running.device)
        if self._buttons is not None and self._panel_source is running:
            self._buttons.track(entity_ids)

    def _buttons_changed(self, message: dict[str, Any]) -> None:
        """Send a buttons message to the home cards (the tracker's thread).

        The tracker runs on the event loop; the home stream's viewers belong
        to the app's worker.
        """
        self.app.dispatch(self.home.set_buttons, message)

    def _stop_following_panel(self) -> None:
        if self._unfollow_panel is not None:
            self._unfollow_panel()
            self._unfollow_panel = None
        if self._unfollow_output is not None:
            self._unfollow_output()
            self._unfollow_output = None
        if self._buttons is not None:
            self._buttons.stop()
            self._buttons = None
        self._panel_source = None

    async def async_stop(self) -> None:
        self._stop_following_panel()
        # An app that is already gone (Home Assistant stopping under a render)
        # has nothing left to end.
        if self.app.stopped:
            return
        await self.app.async_run_on_worker(self.home.end)
        await self.app.async_run_on_worker(self.app.stop_button_state_tracking)
        await self.app.async_run_on_worker(self.app.stop)

    async def async_reload(self, config_args: dict[str, Any]) -> None:
        """Apply a saved config, as a save does on the device's own app."""
        await self.app.async_run_on_worker(self.app.reload_config, config_args)
        await self.app.async_run_on_worker(self.home.restart)
        # Relay mode and the button entities are device settings.
        if self.viewer_count:
            await self.app.async_run_on_worker(self.app.start_button_state_tracking)
        # The card's frame shows the panel's real buttons; a save may move them.
        if self._panel_source is not None:
            await self.async_follow_buttons(self._panel_source)

    # viewers (sandbox previews)

    @property
    def viewer_count(self) -> int:
        with self._viewers_lock:
            return len(self._viewers)

    def attach(self, viewer_id: str, sink: Sink) -> None:
        """Attach a viewer; the first one boots the virtual display."""
        with self._viewers_lock:
            self._viewers[viewer_id] = sink
        self.app.dispatch(self._seed_viewer, viewer_id)

    def detach(self, viewer_id: str) -> bool:
        """Remove a viewer; returns whether it was attached.

        The last viewer leaving ends the sandbox: a preview that closes,
        navigates away or loses its connection leaves no simulated state
        behind in the shared app, where a card render would read it.
        """
        with self._viewers_lock:
            removed = self._viewers.pop(viewer_id, None) is not None
            self._ready_viewers.discard(viewer_id)
            last = removed and not self._viewers
        if last:
            self.app.dispatch(self._drop_sandbox)
        return removed

    def _drop_sandbox(self) -> None:
        """Drop the app's simulated states, if it has any (on its worker)."""
        if self.app.sandbox.has_changes:
            self.app.reset_sandbox()

    def _broadcast(self, message: dict[str, Any]) -> None:
        with self._viewers_lock:
            sinks = [self._viewers[key] for key in self._ready_viewers]
        for sink in sinks:
            sink(message)

    def _seed_viewer(self, viewer_id: str) -> None:
        # Seed from the worker before accepting live updates. Reloading the
        # panel would clear its drawings for everyone, not just the new viewer.
        with self._viewers_lock:
            sink = self._viewers.get(viewer_id)
        if sink is None:
            return
        proxy = self.app.virtual_esphome
        if self._connected:
            sink({"type": "idle", "active": proxy.idle})
            sink({"type": "entities", "map": proxy.entities})
        sink({"type": "sandbox", "changed": self.app.sandbox.has_changes})
        page = self.app.controller["navigation"].page
        if page is not None:
            sink({"type": "commands", "commands": page.load_commands})
            sink({"type": "page", "page": page.page_id})
            commands = self.app.controller["esphome"].page_commands()
            if commands:
                sink({"type": "commands", "commands": commands})
        with self._viewers_lock:
            if viewer_id not in self._viewers:
                return
            self._ready_viewers.add(viewer_id)
        self.app.start_button_state_tracking()
        if not self._connected:
            self._connected = True
            proxy.connect()

    # panel cards

    async def async_configured_panel(self, key: str) -> dict[str, Any]:
        """The device's panel with this key as the hub opens it.

        System panels come with their defaults, or the saved override of them.

        Raises:
            ValueError: If the device has no panel with this key.
        """

        def _config() -> dict[str, Any]:
            panel = self.app.device_config.get_panel(key)
            if panel is None:
                raise ValueError(f"Unknown panel key: {key!r}")
            return panel.get_default_config()

        return await self.app.async_run_on_worker(_config)

    async def _async_render_service_responses(self, panel_config: dict[str, Any]) -> dict[str, Any]:
        """Fetch response data used by a card before its page runs on the worker."""
        if panel_config.get("type") != "weather" or not panel_config.get("forecast_type"):
            return {}

        entity_id = panel_config.get("item")
        if isinstance(entity_id, dict):
            entity_id = entity_id.get("item")
        if not entity_id:
            return {}

        if entity_id in PREVIEW_ENTITIES:
            return {
                "weather/get_forecasts": {
                    "result": {"response": {entity_id: {"forecast": sample_forecast()}}}
                }
            }

        try:
            response = await asyncio.wait_for(
                self.app.hass.services.async_call(
                    "weather",
                    "get_forecasts",
                    service_data={"type": panel_config["forecast_type"]},
                    target={"entity_id": entity_id},
                    blocking=True,
                    return_response=True,
                ),
                timeout=30,
            )
        except TimeoutError:
            _LOGGER.warning("Card preview weather forecast timed out for %s", entity_id)
            return {}
        except Exception as exc:  # noqa: BLE001
            _LOGGER.warning("Card preview weather forecast failed for %s: %s", entity_id, exc)
            return {}

        if not response:
            return {}
        return {"weather/get_forecasts": {"result": {"response": response}}}

    async def _async_camera_frame(self, panel_config: dict[str, Any]) -> list[str]:
        """The picture a card of a camera page draws, planned by the hub.

        A camera page paints its picture instead of describing it in widget
        commands, so a render of that page has nothing to draw without a frame.
        There are two sources, in this order:

        * The followed device, while it shows this very panel for this very
          camera: those are the fills the panel received, so the card shows what
          is on the wall. A replay that can no longer describe the area whole -
          the stream's oldest fills were trimmed, which a running stream reaches
          in under a minute - asks the stream for a whole paint, so the *next*
          render carries the picture.
        * Otherwise a snapshot of the camera itself, planned the way the panel
          plans its first frame (``plan_still_frame``): a card of a camera no
          device is showing still previews the picture, at the quality the panel
          is set to. A camera that does not answer keeps the page's placeholder.
        """
        if get_page_class_for_panel(str(panel_config.get("type", ""))) is not CameraPage:
            # Matched by page, not by type: the camera popup's key is a panel type
            # of its own (``popup_camera``), and its card is a camera picture too.
            return []
        entity_id = _panel_entity(panel_config)
        if self._panel_source is not None:
            frame = await self._async_device_camera_frame(panel_config, entity_id)
            if frame:
                return frame
        if not entity_id:
            # Nothing configured: the page says so itself and fetches nothing.
            return []
        return await self._async_snapshot_frame(entity_id, panel_config)

    async def _async_device_camera_frame(
        self, panel_config: dict[str, Any], entity_id: str
    ) -> list[str]:
        """The fills the followed device's camera page holds, when it is this one."""
        # Annotated Any so the closure below reads it as the app, not as None-able.
        source: Any = self._panel_source
        if source is None:
            return []

        def current_frame() -> list[str]:
            page = source.controller["navigation"].page
            if (
                page is None
                or page.panel is None
                or page.panel.get("key") != panel_config.get("key")
            ):
                return []
            if entity_id and getattr(page, "entity_id", "") != entity_id:
                # The device is showing another camera than this card's panel.
                return []
            frame = source.camera_page_frame()
            if not frame:
                source.request_camera_page_picture()
            return frame

        try:
            frame = await source.async_run_on_worker(current_frame)
        except Exception as exc:  # noqa: BLE001 - a card renders without the device
            _LOGGER.debug("Card render: the device gave no camera frame: %s", exc)
            return []
        return list(frame or [])

    async def _async_snapshot_frame(
        self, entity_id: str, panel_config: dict[str, Any]
    ) -> list[str]:
        """Plan one whole picture of a camera for a card, off the event loop.

        The picture is the panel's own camera — except when the panel names one of
        the sample world's cameras: those stand in for the camera a *new* panel will
        be pointed at, so an instance that has a camera of its own previews that one
        (`_real_camera`), and the drawn picture is only what remains when it has
        none. A camera that does not answer is not replaced by the drawing either:
        the page's placeholder is the honest answer, a picture of someone else's
        front door is not.
        """
        rect = picture_rect(
            self.app.device.is_portrait, bool(panel_config.get("start_enlarged", False))
        )
        quality = quality_profile(panel_config.get("quality"))
        picture = sample_snapshot(entity_id)
        target = _real_camera(self.app.hass) if picture is not None else entity_id
        if target:
            try:
                from homeassistant.components.camera import async_get_image

                snapshot = await async_get_image(
                    self.app.hass,
                    target,
                    timeout=CARD_SNAPSHOT_TIMEOUT,
                    width=rect.w,
                    height=rect.h,
                )
                picture = snapshot.content
            except Exception as exc:  # noqa: BLE001 - a card renders without the camera
                _LOGGER.warning("Card preview camera snapshot failed for %s: %s", target, exc)
                return []
        if picture is None:
            return []
        try:
            return await self.app.hass.async_add_executor_job(
                plan_still_frame, picture, rect, quality
            )
        except ImageStreamError as exc:
            _LOGGER.warning("Card preview picture of %s failed: %s", target or entity_id, exc)
            return []

    async def async_render(
        self,
        panel_config: dict[str, Any],
        kwargs: dict[str, Any] | None = None,
        *,
        settle: float = 0.3,
        timeout: float = 3.0,
    ) -> dict[str, Any]:
        """Render one panel as its card shows it, without touching the live display.

        Delayed output (debounced item updates) is collected until the page
        has been quiet for ``settle`` seconds, at most ``timeout`` seconds.

        Returns:
            ``{"page": id, "before": [...], "commands": [...]}``: the commands
            sent before the page switch and those that draw the page. A render
            that the app's stop interrupted returns what the page had drawn.

        Raises:
            AppStoppedError: When the app stopped before the page started, so
                nothing was drawn (the entry unloads, Home Assistant stops).
        """
        kwargs = {**preview_kwargs(self.app.hass, panel_config), **(kwargs or {})}
        render_config = {**panel_config, **kwargs}
        service_responses = await self._async_render_service_responses(render_config)
        camera_frame = await self._async_camera_frame(render_config)
        render = await self.app.async_run_on_worker(
            lambda: _PanelRender(
                self.app, panel_config, kwargs, service_responses, camera_frame=camera_frame
            )
        )
        loop = asyncio.get_running_loop()
        started = False
        try:
            await self.app.async_run_on_worker(render.start)
            started = True
            deadline = loop.time() + timeout
            count, quiet_since = len(render.commands), loop.time()
            while loop.time() < deadline and not self.app.stopped:
                await asyncio.sleep(0.05)
                if len(render.commands) != count:
                    count, quiet_since = len(render.commands), loop.time()
                elif loop.time() - quiet_since >= settle:
                    break
        finally:
            # A stopped app dropped the render with itself: its page, listeners
            # and queued output are gone, so there is nothing left to restore.
            if started and not self.app.stopped:
                await self.app.async_run_on_worker(render.stop)
        return {"page": render.page_id, "before": render.before, "commands": list(render.commands)}

    def _sync_notifications(self, notifications: list[Any]) -> None:
        """Reconcile the physical queue's snapshot on the virtual app's worker."""
        controller = self.app.controller["notification"]
        snapshot = {notification.notif_id: notification for notification in notifications}
        queued = {
            notification.notif_id: notification for notification in controller.get_notifications()
        }

        for source_id, local_id in list(self._preview_notification_ids.items()):
            if source_id in snapshot:
                continue
            notification = queued.get(local_id)
            navigation = self.app.controller.get("navigation")
            current_panel = navigation.get_current_panel() if navigation is not None else None
            # Any panel may be shown; only a notification popup has an id.
            was_open = current_panel is not None and current_panel.get("notif_id", None) == local_id
            if notification is not None:
                controller.remove_notification(notification)
            del self._preview_notification_ids[source_id]
            if was_open:
                navigation.close_panel()

        for source_id, notification in snapshot.items():
            if source_id in self._preview_notification_ids:
                continue
            local = controller.add_notification(
                title=notification.title,
                message=notification.message,
                icon=notification.icon,
                persistent=notification.persistent,
                force_show=notification.force_show,
                icon_color=notification.icon_color,
                sound=notification.sound,
                text_size=notification.text_size,
                timeout=notification.timeout,
            )
            self._preview_notification_ids[source_id] = local.notif_id

    def send_event(self, name: str, value: str) -> None:
        """Inject a device event from the browser.

        Raises:
            ValueError: If ``name`` is not an event a person can cause on a panel.
        """
        if name not in BROWSER_EVENTS:
            raise ValueError(f"Event not allowed from the preview: {name}")
        self.app.virtual_esphome.emit(name, value)

    def show_idle(self) -> None:
        """Toggle the virtual idle page.

        The editor's idle control acts like the panel's own interaction: it
        opens the idle page when it is not shown, or wakes back to the panel
        it covered (or home) when it is.
        """

        def _toggle() -> None:
            navigation = self.app.controller.get("navigation")
            if navigation is None:
                return
            if navigation.idle_panel_active:
                # A wake is an interaction: the idle page must not be due again
                # on the next inactivity tick.
                navigation.reset_activity()
                navigation.exit_idle_to_prev_or_home(self.app.device.config)
            else:
                navigation.open_idle_panel(True)

        self.app.dispatch(_toggle)

    def show_home(self) -> None:
        """Start the sandbox over on its home panel, as an opening preview does.

        A preview opens into whatever the shared virtual app was left on, and
        Live drives the device's own app, so the virtual app got no touches
        meanwhile: its simulated states are dropped, its idle page is left and
        its inactivity clock starts again, or the idle page would be due at once.
        """
        navigation = self.app.controller.get("navigation")
        if navigation is None:
            return

        def _start_over() -> None:
            self.app.reset_sandbox()
            # A home panel outside the navigation would only suspend the idle session.
            navigation.mark_awake()
            navigation.reset_activity()
            navigation.open_home_panel()

        self.app.dispatch(_start_over)

    async def async_show_panel(self, key: str, *, idle: bool = False) -> None:
        """Open one of the device's panels in the sandbox, as the device shows it.

        A popup opens with the sample context of its card. ``idle`` opens the
        panel as the idle page it is on the device, so a touch wakes from it.

        Raises:
            ValueError: If the device has no panel with this key, or ``idle``
                names a panel that is not one of its idle panels.
        """
        kwargs = preview_kwargs(self.app.hass, await self.async_configured_panel(key))

        def _open() -> None:
            navigation = self.app.controller["navigation"]
            if idle:
                navigation.open_idle_panel(True, key=key)
                return
            # As show_home: leave the idle page, which would be due again at once.
            navigation.mark_awake()
            navigation.reset_activity()
            navigation.open_panel(key, **_navigation_kwargs(self.app, kwargs))

        await self.app.async_run_on_worker(_open)

    def reset_sandbox(self) -> None:
        """Clear the device's simulated states."""
        self.app.dispatch(self.app.reset_sandbox)
