"""Virtual panel host: the editor's sandbox preview, driven by the real hub code.

A virtual panel is a second ``NSPanelHAUI`` app for one device, built from
the same stored config (``virtual_app.py``). ``VirtualPanelHost`` owns that one
app per device: every open sandbox preview of the device is a viewer of its
display output, and the editor's panel cards are rendered on it too. Each card
runs its panel's page in isolation (``panel_render.py``), so a card never moves
what a viewer sees. Dashboard cards in Home panel mode watch the host's home
stream (``home_stream.py``), which keeps such a render of the home panel
running, and ``PanelFollow`` mirrors the physical panel's state onto it. The
live preview, which shows and drives the real panel, is ``live_panel.py``.
"""

from __future__ import annotations

import asyncio
import threading
from typing import Any

from ...haui.mapping.const import ESPEvent, ESPResponse
from ...haui.version import get_integration_version
from ...hub.camera_stream import stream_snapshot
from . import panel_cards
from .home_stream import HomeStream
from .panel_follow import PanelFollow
from .panel_render import _PanelRender
from .preview_kwargs import navigation_kwargs, preview_kwargs
from .virtual_app import Sink, VirtualNSPanelHAUI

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

# The metadata a device reports about what it runs. Empty means it has not said
# yet (its handshake is still to come), never that it cannot do something.
_VERSION_KEYS = ("yaml_version", "tft_version")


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
        # The future of the metadata follow in flight (async_follow_device).
        self._device_follow: asyncio.Future[None] | None = None
        self._viewers_lock = threading.Lock()
        self._connected = False
        info = {
            "name": device_name,
            "friendly_name": device_name,
            "ip": "",
            "ssid": "",
            "rssi": 0,
            "uptime": 0,
            # The sandbox firmware is this tree's: until the device reports its
            # own, the app under a preview draws pictures - a version of "" reads
            # as "too old to draw" and would keep every cover and info picture
            # off the preview (``firmware_supports_draw_runs``).
            "yaml_version": get_integration_version(),
            "tft_version": "",
            "firmware_variant": "",
        }
        info.update(
            {
                key: value
                for key, value in (device_info or {}).items()
                # An empty version is a device whose handshake has not landed yet,
                # not one that cannot draw: the sandbox's own version stands.
                if key in info and not (key in _VERSION_KEYS and not value)
            }
        )

        self._device_info = dict(info)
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
        self._panel_follow = PanelFollow(self.app, self.home)

    async def async_start(self) -> None:
        """Initialize the app. Its display boots when the first viewer attaches."""
        await self.app.async_run_on_worker(self.app.initialize)
        await self.async_set_device_info(self._device_info)

    async def async_set_device_info(self, device_info: dict[str, Any]) -> None:
        """Apply physical-device metadata to the simulated app on its worker.

        Only the metadata keys are taken (versions, network, name): the rest of
        the physical device's info (``display_state``, ``page``, ...) describes
        its display, and a dark panel would pause the preview's cycle cards.

        A version the device has not reported yet is left out: it says nothing
        about what the sandbox can draw, and an empty one reads as firmware too
        old for pictures (``firmware_supports_draw_runs``).
        """
        self._device_info.update(
            {
                key: value
                for key, value in device_info.items()
                if key in self._device_info and not (key in _VERSION_KEYS and not value)
            }
        )
        info = dict(self._device_info)

        def _set_device_info() -> None:
            self.app.device.set_device_info(dict(info))
            self.app.virtual_esphome.set_device_info(info)

        await self.app.async_run_on_worker(_set_device_info)

    async def async_follow_device(self, running: Any) -> None:
        """Take the physical device's metadata (versions, network) for previews and cards."""
        if self._device_follow is None or self._device_follow.done():
            self._device_follow = asyncio.ensure_future(self._async_follow_device(running))
        await asyncio.shield(self._device_follow)

    async def _async_follow_device(self, running: Any) -> None:
        device_info = await running.async_run_on_worker(lambda: dict(running.device.device_info))
        await self.async_set_device_info(device_info)

    async def async_follow_panel(self, running: Any) -> None:
        """Mirror the physical panel for the cards: its queue, state and buttons."""
        await self._panel_follow.async_follow_panel(running)

    async def async_follow_buttons(self, running: Any) -> None:
        """Track the entities of the device's hardware buttons for the cards' frame."""
        await self._panel_follow.async_follow_buttons(running)

    async def async_stop(self) -> None:
        self._panel_follow.stop()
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
        source = self._panel_follow.source
        if source is not None:
            await self._panel_follow.async_follow_buttons(source)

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
        stream = stream_snapshot(self.app)
        if stream is not None:
            # A viewer that attaches while a camera streams starts with the
            # numbers the card would otherwise wait a beat for.
            sink({"type": "camera_stream", "stream": stream})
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
        return await panel_cards.async_render(
            self.app,
            self._panel_follow.source,
            panel_config,
            kwargs,
            settle=settle,
            timeout=timeout,
        )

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
            navigation.open_panel(key, **navigation_kwargs(self.app, kwargs))

        await self.app.async_run_on_worker(_open)

    def reset_sandbox(self) -> None:
        """Clear the device's simulated states."""
        self.app.dispatch(self.app.reset_sandbox)
