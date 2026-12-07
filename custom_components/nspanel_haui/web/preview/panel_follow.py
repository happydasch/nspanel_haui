"""Follow the physical panel: mirror what its running app reports.

The dashboard cards show the device's own panel, never a guess: its
notification queue, its page/connection state and its hardware buttons come
from the running ``NSPanelHAUI`` app. One subscription per device serves every
card. The queue is copied onto the virtual app read-only, the state goes to
the home stream and the buttons come from Home Assistant's real entity states,
so a preview's simulated states never reach a card.

An image the panel draws (``nspanel_haui.show_image``) is display output, not
state, so it arrives through the panel's output subscription and is painted on
the virtual display while both show the same page.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...haui.mapping.const import ESPAction
from .button_entities import ButtonEntities, button_entity_ids
from .home_stream import HomeStream
from .virtual_app import VirtualNSPanelHAUI


class PanelFollow:
    """Mirror one device's running app into the virtual app and its home stream."""

    def __init__(self, app: VirtualNSPanelHAUI, home: HomeStream) -> None:
        self._app = app
        self._home = home
        # The device's running app as followed for the cards (async_follow_panel).
        self._source: Any | None = None
        self._unfollow_state: Callable[[], None] | None = None
        self._unfollow_output: Callable[[], None] | None = None
        # The hardware buttons, as the cards' frame draws them (real states).
        self._buttons: ButtonEntities | None = None
        # Physical notification id -> its copy in the virtual queue.
        self._notification_ids: dict[str, str] = {}

    @property
    def source(self) -> Any | None:
        """The device's app being followed, if any."""
        return self._source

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
        if self._source is running:
            return
        self.stop()
        self._source = running
        controller = running.controller["notification"]

        def _changed(state: dict[str, Any]) -> None:
            # On the physical app's worker, so its queue is read there.
            queued = controller.get_notifications()
            loop = self._app.hass.loop
            loop.call_soon_threadsafe(self._app.dispatch, self._sync_notifications, queued)
            loop.call_soon_threadsafe(self._app.dispatch, self._home.set_panel, state, len(queued))

        def _output(command: str, value: Any) -> None:
            # Also on the physical app's worker: its page is read there.
            if command != ESPAction.DRAW_RUNS:
                return
            navigation = running.controller["navigation"]
            panel = navigation.panel
            if panel is None:
                return
            runs = list(value)
            self._app.hass.loop.call_soon_threadsafe(
                self._app.dispatch,
                self._mirror_draw,
                running,
                panel.get("key"),
                runs,
            )

        self._unfollow_state = running.subscribe_preview_state(_changed)
        self._unfollow_output = running.subscribe_preview_output(_output, overlays_only=True)
        state, snapshot = await running.async_run_on_worker(_read_panel, running, controller)
        await self._app.async_run_on_worker(self._sync_notifications, snapshot)
        await self._app.async_run_on_worker(self._home.set_panel, state, len(snapshot))
        await self.async_follow_buttons(running)

    def _mirror_draw(self, source: Any, panel_key: str, runs: list[str]) -> None:
        """Mirror service overlays only on the same configured panel, not just its HMI page."""
        page = self._app.controller["navigation"].page
        if (
            source is self._source
            and page is not None
            and page.panel is not None
            and page.panel.get("key") == panel_key
        ):
            self._app.controller["esphome"].draw_stream_frame(runs, full=False)

    async def async_follow_buttons(self, running: Any) -> None:
        """Track the entities of the device's hardware buttons for the cards' frame."""
        if self._buttons is None:
            self._buttons = ButtonEntities(self._app.hass, self._buttons_changed)
        entity_ids = await running.async_run_on_worker(button_entity_ids, running.device)
        if self._buttons is not None and self._source is running:
            self._buttons.track(entity_ids)

    def _buttons_changed(self, message: dict[str, Any]) -> None:
        """Send a buttons message to the home cards (the tracker's thread).

        The tracker runs on the event loop; the home stream's viewers belong
        to the app's worker.
        """
        self._app.dispatch(self._home.set_buttons, message)

    def stop(self) -> None:
        """Stop following the physical panel and release its buttons."""
        if self._unfollow_state is not None:
            self._unfollow_state()
            self._unfollow_state = None
        if self._unfollow_output is not None:
            self._unfollow_output()
            self._unfollow_output = None
        if self._buttons is not None:
            self._buttons.stop()
            self._buttons = None
        self._source = None

    def _sync_notifications(self, notifications: list[Any]) -> None:
        """Reconcile the physical queue's snapshot on the virtual app's worker."""
        controller = self._app.controller["notification"]
        snapshot = {notification.notif_id: notification for notification in notifications}
        queued = {
            notification.notif_id: notification for notification in controller.get_notifications()
        }

        for source_id, local_id in list(self._notification_ids.items()):
            if source_id in snapshot:
                continue
            notification = queued.get(local_id)
            navigation = self._app.controller.get("navigation")
            current_panel = navigation.get_current_panel() if navigation is not None else None
            # Any panel may be shown; only a notification popup has an id.
            was_open = current_panel is not None and current_panel.get("notif_id", None) == local_id
            if notification is not None:
                controller.remove_notification(notification)
            del self._notification_ids[source_id]
            if was_open:
                navigation.close_panel()

        for source_id, notification in snapshot.items():
            if source_id in self._notification_ids:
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
                image=notification.image,
                camera=notification.camera,
                camera_mode=notification.camera_mode,
                camera_quality=notification.camera_quality,
            )
            self._notification_ids[source_id] = local.notif_id


def _read_panel(app: Any, controller: Any) -> tuple[dict[str, Any], list[Any]]:
    """The panel's own state and its queued notifications; runs on its app's worker."""
    return app.get_preview_state(), controller.get_notifications()
