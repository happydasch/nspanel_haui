"""HA adapter layer.

Bridges Home Assistant's async API to the synchronous interface used by haui/ core components.
"""

from __future__ import annotations

import asyncio
import datetime
import logging
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Any

from ..haui.mapping.const import ESPAction

_LOGGER = logging.getLogger(__name__)


def _run_on_loop(loop: asyncio.AbstractEventLoop, coro: Any, timeout: float = 10) -> Any:
    """Run *coro* on the HA loop from a worker thread and block for its result."""
    return asyncio.run_coroutine_threadsafe(coro, loop).result(timeout=timeout)


# HA target keys required for entity service calls.
_TARGET_KEYS = frozenset({"entity_id", "device_id", "area_id", "floor_id", "label_id"})


class ItemProxy:
    """Wraps a HA state entry to provide a simple synchronous entity interface."""

    def __init__(
        self,
        hass: Any,
        loop: asyncio.AbstractEventLoop,
        entity_id: str,
        proxy: Any,
    ) -> None:
        self._hass = hass
        self._loop = loop
        self.entity_id = entity_id
        self._proxy = proxy

    @property
    def state(self) -> Any:
        s = self._hass.states.get(self.entity_id)
        return s.state if s else None

    @property
    def last_updated(self) -> Any:
        """Wall-clock timestamp of when the HA state last changed, if known.

        Used by the stale-data indicator: an entity whose value has not been
        updated for longer than the configured threshold can be shown as
        stale on the display instead of silently pretending it is fresh.
        """
        s = self._hass.states.get(self.entity_id)
        return getattr(s, "last_updated", None)

    @property
    def attributes(self) -> dict[str, Any]:
        s = self._hass.states.get(self.entity_id)
        return dict(s.attributes) if s else {}

    def get_state(self) -> Any:
        return self.state

    def call_service(self, service: str, **kwargs: Any) -> None:
        domain = self.entity_id.split(".")[0]

        async def _call() -> None:
            try:
                await self._hass.services.async_call(
                    domain,
                    service,
                    service_data=kwargs or {},
                    target={"entity_id": self.entity_id},
                    blocking=True,
                )
            except Exception as exc:  # noqa: BLE001
                _LOGGER.warning(
                    "ItemProxy.call_service %s.%s for %s failed: %s",
                    domain,
                    service,
                    self.entity_id,
                    exc,
                )

        asyncio.run_coroutine_threadsafe(_call(), self._loop)

    def turn_on(self, **kwargs: Any) -> None:
        self.call_service("turn_on", **kwargs)

    def turn_off(self, **kwargs: Any) -> None:
        self.call_service("turn_off", **kwargs)

    # Domains whose value is changed via a ``set_value`` service.
    _SET_VALUE_DOMAINS = frozenset({"number", "input_number"})

    def set_state(self, state: Any = None, **kwargs: Any) -> None:
        """Set the entity's value through its domain's ``set_value`` service.

        Writing to the state machine instead would only change what HA shows
        (and drop the entity's attributes) without changing the real value.

        Raises:
            ValueError: If the entity's domain has no ``set_value`` service.
        """
        if state is None:
            return
        domain = self.entity_id.split(".")[0]
        if domain not in self._SET_VALUE_DOMAINS:
            raise ValueError(f"set_state is not supported for {self.entity_id}")
        self.call_service("set_value", value=state)

    def listen_state(
        self, cb: Callable[..., None], attribute: str | None = None, **kwargs: Any
    ) -> str:
        return self._proxy.listen_state(cb, self.entity_id, attribute=attribute, **kwargs)


class ESPHomeProxy:
    """Bridge to ESPHome native API for direct device communication.

    Sends commands to the ESPHome device via the native API client
    (``entry_data.client.execute_service()``) instead of routing through
    ``hass.services.async_call("esphome", ...)``, eliminating the HA service
    bus indirection.

    Device events are still received via the HA event bus (the ESPHome
    firmware publishes them through ``homeassistant.event``).
    """

    def __init__(
        self,
        hass: Any,
        loop: asyncio.AbstractEventLoop,
        device_name: str = "",
        device_id: str | None = None,
        *,
        dispatch: Callable[..., None],
    ) -> None:
        self._hass = hass
        self._loop = loop
        self._dispatch = dispatch  # queues a callback on the owning app's worker
        self._device_name = device_name
        self._device_id: str | None = device_id
        self._event_listeners: list[Callable[..., None]] = []

    def listen_event(
        self,
        cb: Callable[..., None],
        event_type: str,
        topic: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Listen for ESPHome device events on the HA event bus.

        All device events use the static event type ``esphome.nspanel_event``.
        The dynamic event name (e.g. ``esphome.touch_end``) is carried in
        ``data.name``.  The ``topic`` parameter is repurposed as a device name
        filter.
        """

        def _event_cb(event: Any) -> None:
            data = event.data or {}

            # Filter by HA device_id so each app only receives events for its
            # device. Unresolved means no ESPHome device matches the name, so
            # commands can't reach it either; taking every device's events
            # would only route other panels' touches to this app.
            if self._device_id is None or data.get("device_id") != self._device_id:
                return

            wrapped_data = {
                "name": data.get("name", ""),
                "value": data.get("value", ""),
            }
            self._dispatch(cb, event.event_type, wrapped_data, {})

        async def _subscribe() -> None:
            from homeassistant.core import callback as ha_callback  # noqa: PLC0415

            remove = self._hass.bus.async_listen(event_type, ha_callback(_event_cb))
            self._event_listeners.append(remove)

        _run_on_loop(self._loop, _subscribe())

    def cancel_listen_events(self) -> None:
        """Cancel all event bus listeners registered via listen_event."""
        for remove in self._event_listeners:
            self._loop.call_soon_threadsafe(remove)
        self._event_listeners.clear()

    # Actions that take no parameters
    _PARAMETERLESS_ACTIONS: set[str] = {
        "hub_heartbeat",
        "hub_connection_initialized",
        "hub_connection_closed",
        "req_device_state",
        ESPAction.DRAW_CANCEL,
    }

    def _get_runtime_entry_data(self) -> Any | None:
        """Find the ESPHome config entry for this device and return its RuntimeEntryData.

        Returns ``None`` when the ESPHome config entry has not been found or
        ``entry.runtime_data`` has not been populated yet.
        """
        from .esphome_helpers import find_esphome_entry

        if not self._device_name:
            return None
        entry = find_esphome_entry(self._hass, self._device_name)
        if entry is None:
            return None
        try:
            return entry.runtime_data
        except AttributeError:
            return None

    @staticmethod
    def _find_service(services: dict[int, Any], name: str) -> Any | None:
        """Find a UserService by name in the ESPHome services dict (keyed by int key).

        Returns the service object, or ``None`` if not found (device has not
        yet shared its service definitions).
        """
        for service in services.values():
            if hasattr(service, "name") and service.name == name:
                return service
        return None

    def _build_service_data(self, name: str, value: Any) -> dict[str, Any]:
        """Build ESPHome service data from action name and value.

        The output format matches the variable names declared in the
        ``api.yaml`` action definition.
        """
        if isinstance(value, dict):
            # Dict values are passed directly as top-level service data.
            # This allows callers like hub_connection_response({"version": "..."})
            # to work without adding every ServerResponse to the explicit branches.
            return dict(value)

        if name in self._PARAMETERLESS_ACTIONS:
            return {}

        service_data: dict[str, Any] = {}

        if name == ESPAction.SEND_COMMAND:
            service_data["cmd"] = value
        elif name == ESPAction.SEND_COMMANDS:
            service_data["commands"] = value if isinstance(value, list) else [value]
        elif name == ESPAction.GOTO_PAGE:
            service_data["page"] = value
        elif name == ESPAction.SET_BRIGHTNESS:
            service_data["intensity"] = int(value) if value else 0
        elif name in ("req_val", "req_txt"):
            service_data["name"] = value
        elif name == ESPAction.UPLOAD_TFT_URL:
            service_data["url"] = value
        elif name == ESPAction.PLAY_RTTTL:
            service_data["song_str"] = value
        elif name == ESPAction.PLAY_SOUND:
            service_data["name"] = value
        elif name == ESPAction.RESET_LAST_INTERACTION:
            service_data["offset"] = int(value) if value else 0
        elif name == ESPAction.DRAW_RUNS:
            # One slice of a draw pass: an already-packed program string
            # (haui/picture/draw_wire.py). The list form is joined for an older
            # caller that still hands over display commands.
            service_data["program"] = ";".join(value) if isinstance(value, list) else str(value)
        else:
            service_data["value"] = value

        return service_data

    def publish(self, name: str, value: str | dict[str, Any] | list[Any] = "") -> bool:
        """Execute a service on the ESPHome device via its native API client.

        Looks up the device's ``RuntimeEntryData`` (populated by the ESPHome
        integration), finds the matching ``UserService`` by name, and calls
        ``APIClient.execute_service()`` directly — bypassing the HA service
        bus entirely.

        Args:
            name: Service/action name (e.g. ``"send_command"``, ``"set_brightness"``).
            value: Parameter value matching the action's declared variable
                type.  ``str`` for single-value actions, ``list`` for
                ``send_commands``, ``dict`` for ``hub_connection_response``.

        Returns:
            bool: True when the call was accepted by the device, False when no
                ESPHome entry/service was found, the device was unavailable,
                or the call timed out/raised.  Callers that must know whether
                a command actually went out (e.g. the TFT upload trigger)
                check this instead of assuming success.
        """

        # Block until the service call completes so that multiple chunks
        # from a single send_cmds batch are delivered to the ESP32
        # sequentially, not concurrently.  Fire-and-forget scheduling caused
        # all chunks to pile up in the Nextion's command queue at once,
        # overflowing max_queue_size and losing commands.
        try:
            return _run_on_loop(self._loop, self._call_service(name, value))
        except TimeoutError:
            _LOGGER.warning("ESPHome publish('%s') timed out after 10s", name)
            return False
        except Exception as exc:  # noqa: BLE001
            # Exception already logged inside _call_service; swallow the
            # propagated copy so the executor thread is not disrupted.
            _LOGGER.debug("publish('%s') future raised: %s", name, exc)
            return False

    async def _call_service(self, name: str, value: Any) -> bool:
        """Execute one ESPHome action on the device (runs on the event loop)."""
        try:
            service_data = self._build_service_data(name, value)

            entry_data = self._get_runtime_entry_data()
            if entry_data is None:
                _LOGGER.warning(
                    "ESPHome publish('%s'): no ESPHome entry found for device '%s'"
                    " — command will be lost",
                    name,
                    self._device_name,
                )
                return False

            if not entry_data.available or entry_data.client is None:
                _LOGGER.warning(
                    "ESPHome publish('%s'): device '%s' not available — command deferred",
                    name,
                    self._device_name,
                )
                return False

            service = self._find_service(entry_data.services, name)
            if service is None:
                _LOGGER.warning(
                    "ESPHome publish('%s'): service not found on device '%s'"
                    " — device may not have shared its definitions yet",
                    name,
                    self._device_name,
                )
                return False

            # Debug, not info: this fires once per display command chunk, and a
            # render is one batch per chunk while a ticking page writes ~1/s.
            _LOGGER.debug(
                "→ ESPHome native: %s %s",
                name,
                service_data if service_data else "(no args)",
            )

            await entry_data.client.execute_service(service, service_data)
            return True

        except Exception as exc:  # noqa: BLE001
            _LOGGER.error(
                "ESPHome publish('%s') failed: %s",
                name,
                exc,
            )
            return False

    def publish_detached(self, name: str, value: Any = "") -> None:
        """Execute an ESPHome action without waiting for it (fire-and-forget).

        Unlike :meth:`publish` this never blocks the caller and is safe to
        call from any thread, the event loop included.  It exists for the
        hub→device heartbeat: the device force-disconnects the hub after two
        missed heartbeats — and wakes the display when it does — so the
        heartbeat must neither wait behind work queued on the app's worker
        thread nor block that worker while it is sent.
        """
        future = asyncio.run_coroutine_threadsafe(self._call_service(name, value), self._loop)
        future.add_done_callback(self._log_detached_publish)

    @staticmethod
    def _log_detached_publish(future: Any) -> None:
        if future.cancelled():
            return
        exc = future.exception()
        if exc is not None:
            _LOGGER.error("Detached ESPHome publish failed: %s", exc)


class AppStoppedError(RuntimeError):
    """An app was asked to do something after it stopped.

    A stopped app has shut its worker down (config entry unload, Home Assistant
    stopping), so nothing more runs on it: a caller awaiting a result fails with
    this instead of the executor's "cannot schedule new futures after shutdown".
    """

    def __init__(self, name: str) -> None:
        super().__init__(f"{name}: the app has stopped")


class HAAdapter:
    """Adapter that bridges HA's async API to the synchronous interface expected by haui/ core.

    NSPanelHAUI inherits from this to provide the full API surface to all haui sub-components
    via self.app. All HA calls are bridged from synchronous executor threads back to the
    asyncio event loop via asyncio.run_coroutine_threadsafe.
    """

    def __init__(self, hass: Any, name: str) -> None:
        self.hass = hass
        self.name = name
        self._loop: asyncio.AbstractEventLoop = hass.loop
        self._state_handles: dict[str, Callable[[], None]] = {}
        self._timer_handles: dict[str, Callable[[], None]] = {}
        self._timer_meta: dict[
            str, dict[str, Any]
        ] = {}  # handle_id -> {callback_name, type, interval}
        # Guards _timer_handles/_timer_meta: the loop starts intervals and the
        # worker fires and cancels timers.
        self._timer_lock = threading.Lock()
        self._status_logs: list[str] = []  # last 100 lines for status view
        # Entities warned about as missing; one leaves when it exists again.
        self._missing_entities: set[str] = set()
        self._plugin_proxies: dict[str, Any] = {}  # plugin_name -> proxy instance
        # Every call from Home Assistant into this app (device events, state
        # changes, timers, reloads, services) runs on this one thread, in order
        # and never two at once. On HA's shared executor they ran concurrently:
        # a late render could overwrite the next page and touches raced.
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"nspanel_haui_{name}")
        self._worker_stopped = False
        # Blocking I/O (HTTP, disk) never runs on the worker: it runs display
        # output in order, and a stalled worker once starved the hub→device
        # heartbeat long enough for the device to disconnect and wake the
        # screen. Callers hand such work over with run_off_worker() /
        # submit_off_worker(); the pool is deliberately small, because these
        # are occasional requests, not a job queue.
        self._io = ThreadPoolExecutor(max_workers=2, thread_name_prefix=f"nspanel_haui_{name}_io")

    # logging

    def log(self, msg: str, **kwargs: Any) -> None:
        level_name = kwargs.get("level", "INFO").upper()
        level = getattr(logging, level_name, logging.INFO)
        # Per-device threshold: only emit messages at or above the device's
        # configured log_level.  Before the device config exists (startup,
        # teardown) the INFO threshold applies so lifecycle messages are safe.
        threshold = logging.INFO
        device = getattr(self, "device", None)
        if device is not None:
            threshold_name = str(device.get("log_level")).upper()
            threshold = getattr(logging, threshold_name, logging.INFO)
        if level < threshold:
            return
        exc_info = kwargs.get("exc_info")
        _LOGGER.log(level, msg, exc_info=exc_info)
        # Capture last 100 log lines for the status view. The editor sorts the
        # lines of every device and shows their age, so each one carries a
        # complete timestamp and the level's full name.
        ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        self._status_logs.append(f"[{ts}] {level_name} {msg}")
        if len(self._status_logs) > 100:
            self._status_logs = self._status_logs[-100:]

    # events

    def fire_event(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        """Fire an event on the HA event bus (fire-and-forget, from the worker).

        Runs ``hass.bus.async_fire`` on the asyncio loop without waiting, so
        haui/ core code can publish structured events (page changes, touched
        items, notifications) for automations while staying synchronous.

        Args:
            event_type: Event type, e.g. "nspanel_haui.page_changed".
            data: Event payload dict.
        """

        async def _fire() -> None:
            self.hass.bus.async_fire(event_type, data or {})

        # Fire-and-forget: never block the worker on the event loop.
        asyncio.run_coroutine_threadsafe(_fire(), self._loop)

    def get_status_logs(self) -> list[str]:
        """Return a copy of the captured status log lines."""
        return list(self._status_logs)

    # worker

    def dispatch(self, fn: Callable[..., Any], *args: Any) -> None:
        """Queue ``fn(*args)`` on this app's worker. Call from the event loop.

        Fire-and-forget: an exception is logged at error level. Once the app
        has stopped, callbacks are dropped.
        """
        if self._worker_stopped:
            return
        try:
            future = self._loop.run_in_executor(self._worker, fn, *args)
        except RuntimeError:
            # The worker shut down between the check above and here (app stopping).
            return
        future.add_done_callback(partial(self._log_worker_error, fn))

    @property
    def stopped(self) -> bool:
        """Whether the app has stopped for good: its worker runs nothing more."""
        return self._worker_stopped

    async def async_run_on_worker(self, fn: Callable[..., Any], *args: Any) -> Any:
        """Run ``fn(*args)`` on this app's worker and return its result.

        Raises:
            AppStoppedError: When the app has stopped. A caller awaiting a
                result cannot have it dropped as ``dispatch`` drops a queued
                callback, so it gets an error of its own instead of the
                executor's "cannot schedule new futures after shutdown".
        """
        if self._worker_stopped:
            raise AppStoppedError(self.name)
        try:
            future = self._loop.run_in_executor(self._worker, fn, *args)
        except RuntimeError as exc:
            # The worker shut down between the check above and here (app stopping).
            raise AppStoppedError(self.name) from exc
        return await future

    def run_on_loop(self, coro: Any, *, timeout: float = 10) -> Any:
        """Await ``coro`` on the Home Assistant event loop and return its result.

        The reverse of ``async_run_on_worker``: off-worker work that needs
        something Home Assistant only offers as a coroutine - a camera's
        snapshot (``async_camera_snapshot``) - hands it to the loop and waits for
        the answer. Call it from a thread that is not the event loop: it blocks.

        Args:
            coro: The coroutine to run.
            timeout: Seconds to wait before giving up.

        Raises:
            TimeoutError: When ``coro`` did not finish within ``timeout``.
        """
        return _run_on_loop(self._loop, coro, timeout=timeout)

    def run_off_worker(self, fn: Callable[..., Any], *args: Any, timeout: float = 60.0) -> Any:
        """Run blocking work (HTTP, disk) off the worker and return its result.

        The worker runs the display pipeline in order, so one slow request
        there stalls every command queued behind it — and, before the
        heartbeat was moved to the event loop, it disconnected the device.
        Any call that may block on the network or the filesystem belongs
        here.

        The caller (normally the worker) waits for the result, which keeps
        app state single-threaded: the callable runs on the I/O pool and
        must not call back into the app while it waits, or the two threads
        wait on each other.

        Args:
            fn: Blocking callable (no app access).
            args: Arguments for ``fn``.
            timeout: Seconds to wait before giving up.  The thread is not
                killed (Python cannot), so keep it above the callable's own
                socket/IO timeout.

        Raises:
            TimeoutError: When ``fn`` did not finish within ``timeout``.
        """
        future = self._io.submit(fn, *args)
        try:
            return future.result(timeout=timeout)
        except TimeoutError:
            self.log(
                f"Off-worker task {getattr(fn, '__name__', fn)} timed out after {timeout}s",
                level="WARNING",
            )
            raise

    def submit_off_worker(
        self,
        fn: Callable[..., Any],
        *args: Any,
        on_done: Callable[[Any, BaseException | None], None] | None = None,
    ) -> None:
        """Run blocking work off the worker without waiting for it.

        ``on_done(result, error)`` is dispatched onto the app's worker, so
        the result is applied in order with everything else the app does —
        this is how a caller keeps blocking I/O off the worker *and* keeps
        state single-threaded.
        """
        future = self._io.submit(fn, *args)
        if on_done is None:
            future.add_done_callback(partial(self._log_off_worker_error, fn))
            return

        def _deliver(f: Any) -> None:
            if f.cancelled():
                return
            error = f.exception()
            self.dispatch(on_done, None if error is not None else f.result(), error)

        future.add_done_callback(_deliver)

    @staticmethod
    def _log_off_worker_error(fn: Callable[..., Any], future: asyncio.Future[Any]) -> None:
        if future.cancelled():
            return
        exc = future.exception()
        if exc is not None:
            _LOGGER.error(
                "Error in off-worker task %s", getattr(fn, "__qualname__", fn), exc_info=exc
            )

    @staticmethod
    def _log_worker_error(fn: Callable[..., Any], future: asyncio.Future[Any]) -> None:
        if future.cancelled():
            return
        exc = future.exception()
        if exc is not None:
            _LOGGER.error("Error in %s", getattr(fn, "__qualname__", fn), exc_info=exc)

    def stop(self) -> None:
        """Centralized cleanup: cancel all remaining listeners and timers.

        Called during config entry reload/unload as a belt-and-suspenders
        measure after individual controllers have had their stop_part()
        called.  Logs a warning for any handles still present, which
        indicates a controller is missing cleanup in its stop_part.
        """
        # Cancel any remaining state listeners
        if self._state_handles:
            self.log(
                f"Cleaning up {len(self._state_handles)} orphaned state listener(s)",
                level="DEBUG",
            )
            for remove in list(self._state_handles.values()):
                self._loop.call_soon_threadsafe(remove)
            self._state_handles.clear()

        # Cancel any remaining timers
        with self._timer_lock:
            removes = list(self._timer_handles.values())
            self._timer_handles.clear()
            self._timer_meta.clear()
        if removes:
            self.log(f"Cleaning up {len(removes)} orphaned timer(s)", level="DEBUG")
            for remove in removes:
                self._loop.call_soon_threadsafe(remove)

        # Cancel ESPHome event bus listeners on any cached proxies
        for _plugin_name, proxy in list(self._plugin_proxies.items()):
            if hasattr(proxy, "cancel_listen_events"):
                proxy.cancel_listen_events()
        self._plugin_proxies.clear()

        # Drop callbacks still queued; the one running now (normally this stop) finishes.
        self._worker_stopped = True
        self._worker.shutdown(wait=False, cancel_futures=True)
        # Off-worker I/O: queued requests are dropped. A request already in
        # flight finishes on its own thread; nobody applies its result (the
        # worker is gone), which is what stopping means.
        self._io.shutdown(wait=False, cancel_futures=True)

    # entities

    def item_exists(self, entity_id: str) -> bool:
        exists = self.hass.states.get(entity_id) is not None
        if exists:
            # Back again: a later disappearance is news and gets its warning.
            self._missing_entities.discard(entity_id)
        return exists

    def warn_missing_entity(self, entity_id: str, purpose: str) -> None:
        """Warn that a configured entity does not exist, once until it exists again.

        Pages read their entities on every render, so a missing one wrote the
        same warning each time and filled the status log (and Home Assistant's)
        with it, pushing every other message out.

        Args:
            entity_id: The entity that does not exist.
            purpose: What the caller wanted from it, e.g. ``"state"``.
        """
        if entity_id in self._missing_entities:
            return
        self._missing_entities.add(entity_id)
        self.log(f"Entity '{entity_id}' not available for {purpose}", level="WARNING")

    def get_item(self, entity_id: str) -> ItemProxy:
        return ItemProxy(self.hass, self._loop, entity_id, proxy=self)

    def get_display_precision(self, entity_id: str) -> int | None:
        """The decimals Home Assistant draws this entity's value with.

        Home Assistant keeps a sensor's display precision in the entity
        registry - the value the user set in the entity's settings, else the one
        its integration suggests - and rounds its own frontend with it, so a
        reading the display would otherwise print as ``25.25554847`` reads
        ``25.3`` there. A registry lookup is a dict read, safe from the app's
        worker thread.

        Args:
            entity_id: The entity the reading comes from.

        Returns:
            The number of decimals, None when the entity has no precision of its own.
        """
        from homeassistant.helpers import entity_registry as er  # noqa: PLC0415

        registry = er.async_get(self.hass)
        if registry is None:
            return None
        entry = registry.async_get(entity_id)
        if entry is None:
            return None
        # Only a sensor's precision lives in the registry, under its own domain.
        options: dict[str, Any] = entry.options.get("sensor") or {}
        precision = options.get("display_precision")
        if precision is None:
            precision = options.get("suggested_display_precision")
        return None if precision is None else int(precision)

    def find_entity_id(self, domain: str, original_name: str) -> str | None:
        """Resolve an enabled ESPHome entity on this app's linked device.

        Home Assistant assigns entity IDs from its current device/area naming,
        so resolve by the original name authored in the ESPHome YAML rather
        than constructing an ID from the hub's device slug. Registry access and
        iteration stay on HA's event loop; haui/ calls this synchronously from
        the app worker thread.

        Args:
            domain: Entity domain (e.g. ``"number"``).
            original_name: The name the ESPHome YAML authored (e.g. ``"Display Model"``).

        Returns:
            Entity id, or None when no unique candidate resolves.
        """

        async def _resolve() -> str | None:
            from homeassistant.helpers import entity_registry as er

            registry = er.async_get(self.hass)
            if registry is None:
                return None
            wanted = (original_name or "").casefold()
            candidates = [
                (entity_id, entry)
                for entity_id, entry in registry.entities.items()
                if entry.domain == domain
                and entry.platform == "esphome"
                and (entry.original_name or "").casefold() == wanted
                and getattr(entry, "disabled_by", None) is None
            ]
            linked_device_id = getattr(self, "_ha_device_id", None)
            if linked_device_id is not None:
                candidates = [
                    (entity_id, entry)
                    for entity_id, entry in candidates
                    if entry.device_id == linked_device_id
                ]
            if len(candidates) != 1:
                return None
            return candidates[0][0]

        return _run_on_loop(self._loop, _resolve())

    def get_clean_areas(self, entity_id: str) -> list[tuple[str, str]]:
        """The rooms a vacuum accepts for an area clean, by name.

        Home Assistant maps areas to a vacuum's own segments in the entity's
        options under the vacuum domain and reads that mapping back when
        ``vacuum.clean_area`` runs, so these are exactly the areas that service
        takes for this entity. Registry access stays on HA's event loop;
        haui/ calls this synchronously from the app worker thread.

        Args:
            entity_id: The vacuum entity.

        Returns:
            ``(area_id, name)`` pairs sorted by name; empty when the entity is
            unknown or no area is mapped to it.
        """

        async def _resolve() -> list[tuple[str, str]]:
            from homeassistant.helpers import area_registry as ar  # noqa: PLC0415
            from homeassistant.helpers import entity_registry as er  # noqa: PLC0415

            registry = er.async_get(self.hass)
            if registry is None:
                return []
            entry = registry.async_get(entity_id)
            if entry is None:
                return []
            # Home Assistant stores the area mapping under the vacuum domain.
            vacuum_options: Any = entry.options.get("vacuum") or {}
            mapping: Any = vacuum_options.get("area_mapping") or {}
            areas = ar.async_get(self.hass)
            if areas is None:
                return []
            rooms: list[tuple[str, str]] = []
            for area_id in mapping:
                area = areas.async_get_area(area_id)
                if area is not None:
                    rooms.append((area_id, area.name))
            return sorted(rooms, key=lambda room: room[1].casefold())

        return _run_on_loop(self._loop, _resolve())

    def get_temperature_unit(self) -> str:
        """Return HA's temperature unit ("°C" or "°F").

        Climate entity temperatures are converted to this unit; entities
        don't carry it as an attribute.
        """
        return str(self.hass.config.units.temperature_unit)

    def config_entry_ids(self, domain: str) -> list[str]:
        """Return the ids of the config entries ``domain`` is set up with.

        Some integrations name their instance in the settings of their services
        (Music Assistant's library search does), and an entity id does not say
        which entry it came from.

        Args:
            domain: The integration's domain, e.g. ``"music_assistant"``.

        Returns:
            The entry ids in Home Assistant's order; empty when it is not set up.
        """
        return [entry.entry_id for entry in self.hass.config_entries.async_entries(domain)]

    def get_timezone(self) -> str:
        """Return HA's IANA timezone identifier (e.g. "Europe/Berlin")."""
        return str(self.hass.config.time_zone)

    def get_latitude(self) -> float:
        """Return HA's configured latitude, which decides the half of the world it is in."""
        return float(self.hass.config.latitude)

    # services

    @staticmethod
    def _split_service_call(
        service: str, kwargs: dict[str, Any]
    ) -> tuple[str, str, Any, dict[str, Any] | None]:
        """Parse a ``call_service`` request into ``(domain, service, data, target)``.

        Raises:
            ValueError: If ``service`` is not ``domain.service`` (or ``domain/service``).
        """
        if not isinstance(service, str) or "." not in service.replace("/", "."):
            raise ValueError(f"Invalid service: {service!r}")
        domain, svc = service.replace("/", ".").split(".", 1)
        target = kwargs.pop("target", None)
        if "service_data" in kwargs:
            service_data = kwargs.pop("service_data")
        else:
            service_data = kwargs

        # If target wasn't provided but service_data contains HA targeting keys,
        # promote them so HA's async_call validation passes.
        if target is None and isinstance(service_data, dict):
            target_keys = _TARGET_KEYS & set(service_data)
            if target_keys:
                target = {k: service_data.pop(k) for k in target_keys}

        # If service_data contains a nested "target" dict (e.g.
        # {"target": {"entity_id": "..."}}), promote it to the top-level
        # target parameter.
        if target is None and isinstance(service_data, dict):
            nested_target = service_data.get("target")
            if isinstance(nested_target, dict) and _TARGET_KEYS & set(nested_target):
                target = nested_target
                del service_data["target"]

        # A call without a target goes through as well: services like
        # script.<name> or notify.<name> take none, and HA reports the error for
        # an entity service that needs one.
        return domain, svc, service_data, target

    def call_service(
        self,
        service: str,
        return_response: bool = False,
        raise_on_error: bool = False,
        **kwargs: Any,
    ) -> Any:
        domain, svc, service_data, target = self._split_service_call(service, kwargs)

        async def _call() -> Any:
            try:
                response = await self.hass.services.async_call(
                    domain,
                    svc,
                    service_data=service_data or {},
                    target=target,
                    blocking=True,
                    return_response=return_response,
                )
                if return_response and response:
                    return {"result": {"response": response}}
                return True if raise_on_error else None
            except Exception as exc:  # noqa: BLE001
                if raise_on_error:
                    raise
                _LOGGER.warning("call_service %s/%s error: %s", domain, svc, exc)
                return None

        try:
            return _run_on_loop(self._loop, _call(), timeout=30)
        except Exception as exc:  # noqa: BLE001
            if raise_on_error:
                raise
            _LOGGER.warning("call_service %s/%s timed out or failed: %s", domain, svc, exc)
            return None

    # templates

    def render_template(self, template_str: str) -> str:
        from homeassistant.helpers.template import Template  # noqa: PLC0415

        tmpl = Template(template_str, self.hass)

        async def _render() -> str:
            try:
                return str(tmpl.async_render())
            except Exception as exc:  # noqa: BLE001
                _LOGGER.warning("render_template failed for %r: %s", template_str, exc)
                return template_str

        try:
            return _run_on_loop(self._loop, _render())
        except Exception:  # noqa: BLE001
            # The panel draws the template's source text instead of its value.
            _LOGGER.warning("render_template could not run for %r", template_str, exc_info=True)
            return template_str

    # state listeners

    def now(self) -> Any:
        """Return Home Assistant's configured local time from the worker thread."""
        from homeassistant.util import dt as dt_util

        return dt_util.now()

    def get_sun_time(self, event: str, day: Any) -> Any:
        """Return the local time of ``sunrise`` or ``sunset`` on ``day``.

        Returns:
            datetime | None: None where the sun does not rise or set that day.
        """

        async def _calculate() -> Any:
            from homeassistant.helpers.sun import get_astral_event_date
            from homeassistant.util import dt as dt_util

            point = get_astral_event_date(self.hass, event, day)
            return dt_util.as_local(point) if point is not None else None

        return _run_on_loop(self._loop, _calculate())

    def listen_state(
        self,
        cb: Callable[..., None],
        entity_id: str,
        attribute: str | None = None,
        **kwargs: Any,
    ) -> str:
        from homeassistant.core import callback as ha_callback  # noqa: PLC0415

        handle_id = str(uuid.uuid4())

        @ha_callback
        def _ha_cb(event: Any) -> None:
            old_state = event.data.get("old_state")
            new_state = event.data.get("new_state")
            # "all" listens for any change; report the primary state as the
            # old/new pair because no single attribute is being tracked.
            if attribute and attribute not in ("state", "all", None):
                old = old_state.attributes.get(attribute) if old_state else None
                new = new_state.attributes.get(attribute) if new_state else None
            else:
                old = old_state.state if old_state else None
                new = new_state.state if new_state else None
            self.dispatch(
                self._fire_state, handle_id, cb, entity_id, attribute or "state", old, new
            )

        async def _register() -> None:
            from homeassistant.helpers.event import async_track_state_change_event  # noqa: PLC0415

            remove = async_track_state_change_event(self.hass, entity_id, _ha_cb)
            self._state_handles[handle_id] = remove

        _run_on_loop(self._loop, _register())
        return handle_id

    def _fire_state(
        self,
        handle_id: str,
        cb: Callable[..., None],
        entity_id: str,
        attribute: str,
        old: Any,
        new: Any,
    ) -> None:
        # A change queued before the listener was cancelled (e.g. its page
        # closed meanwhile) must not reach the old page.
        if handle_id not in self._state_handles:
            return
        cb(entity_id, attribute, old, new, {})

    def cancel_listen_state(self, handle: str) -> None:
        remove = self._state_handles.pop(handle, None)
        if remove:
            self._loop.call_soon_threadsafe(remove)

    # timers

    def run_every(
        self,
        cb: Callable[..., None],
        start: Any,
        interval: int | float,
        on_loop: bool = False,
        **kwargs: Any,
    ) -> str:
        """Register a recurring timer callback.

        Args:
            cb: Callback, invoked with an empty kwargs dict.
            start: "now+N" fires the first callback after N seconds; every
                other value starts the interval right away.
            interval: Seconds between fires.
            on_loop: Run ``cb`` directly on the event loop instead of
                dispatching it to the app's worker thread. Only for fast,
                non-blocking callbacks (they must never stall Home
                Assistant's loop); use it for work that must not queue
                behind the worker, like the hub→device heartbeat.
        """
        import re
        from datetime import timedelta  # noqa: PLC0415

        from homeassistant.core import callback as ha_callback  # noqa: PLC0415

        handle_id = str(uuid.uuid4())

        with self._timer_lock:
            self._timer_meta[handle_id] = {
                "callback_name": getattr(cb, "__name__", str(cb)),
                "type": "interval",
                "interval": interval,
            }

        @ha_callback
        def _ha_cb(now: Any) -> None:
            self.dispatch(self._fire_timer, handle_id, cb, False)

        @ha_callback
        def _ha_cb_on_loop(now: Any) -> None:
            # A fire queued before the timer was cancelled must not run.
            with self._timer_lock:
                if handle_id not in self._timer_handles:
                    return
            try:
                cb({})
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Error in loop-side timer %s", getattr(cb, "__name__", cb))

        fire = _ha_cb_on_loop if on_loop else _ha_cb

        # Parse "now+N" pattern - if matched, fire the first callback after
        # N seconds via async_call_later, then switch to recurring
        # async_track_time_interval.  Every other start value (0, None) uses
        # the recurring path from the start.
        _now_plus: int | None = None
        if isinstance(start, str):
            m = re.match(r"^now\+(\d+)$", start)
            if m:
                _now_plus = int(m.group(1))

        async def _register() -> None:
            from homeassistant.helpers.event import (  # noqa: PLC0415
                async_call_later,
                async_track_time_interval,
            )

            if _now_plus is not None:

                @ha_callback
                def _first_cb(now: Any) -> None:
                    with self._timer_lock:
                        # Cancelled before the first fire: don't start the interval.
                        if handle_id not in self._timer_handles:
                            return
                        self._timer_handles[handle_id] = async_track_time_interval(
                            self.hass, fire, timedelta(seconds=interval)
                        )
                    fire(now)

                remove = async_call_later(self.hass, _now_plus, _first_cb)
            else:
                remove = async_track_time_interval(self.hass, fire, timedelta(seconds=interval))

            with self._timer_lock:
                self._timer_handles[handle_id] = remove

        _run_on_loop(self._loop, _register())
        return handle_id

    def run_in(self, cb: Callable[..., None], delay: int | float, **kwargs: Any) -> str:
        from homeassistant.core import callback as ha_callback  # noqa: PLC0415

        handle_id = str(uuid.uuid4())

        with self._timer_lock:
            self._timer_meta[handle_id] = {
                "callback_name": getattr(cb, "__name__", str(cb)),
                "type": "one_shot",
                "interval": delay,
            }

        @ha_callback
        def _ha_cb(now: Any) -> None:
            self.dispatch(self._fire_timer, handle_id, cb, True)

        async def _register() -> None:
            from homeassistant.helpers.event import async_call_later  # noqa: PLC0415

            remove = async_call_later(self.hass, delay, _ha_cb)
            with self._timer_lock:
                self._timer_handles[handle_id] = remove

        _run_on_loop(self._loop, _register())
        return handle_id

    def _fire_timer(self, handle_id: str, cb: Callable[..., None], one_shot: bool) -> None:
        with self._timer_lock:
            # A fire queued before the timer was cancelled must not run.
            if handle_id not in self._timer_handles:
                return
            if one_shot:
                del self._timer_handles[handle_id]
                self._timer_meta.pop(handle_id, None)
        cb({})

    def cancel_timer(self, handle: str) -> None:
        with self._timer_lock:
            remove = self._timer_handles.pop(handle, None)
            self._timer_meta.pop(handle, None)
        if remove:
            self._loop.call_soon_threadsafe(remove)

    def run_minutely(self, cb: Callable[..., None], start: Any = None, **kwargs: Any) -> str:
        return self.run_every(cb, start, 60, **kwargs)

    def run_hourly(self, cb: Callable[..., None], start: Any = None, **kwargs: Any) -> str:
        return self.run_every(cb, start, 3600, **kwargs)

    # ESPHome

    def get_plugin_api(
        self, plugin_name: str, device_name: str = "", device_id: str | None = None
    ) -> Any:
        if plugin_name == "ESPHome":
            proxy = ESPHomeProxy(
                self.hass,
                self._loop,
                device_name=device_name,
                device_id=device_id,
                dispatch=self.dispatch,
            )
            self._plugin_proxies[plugin_name] = proxy
            return proxy
        raise ValueError(f"Unsupported plugin: {plugin_name}")
