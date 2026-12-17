"""A fake app for page tests.

A page runs its full ``set_panel`` lifecycle against ``PageApp``, which records
the display commands, state listeners and service calls, so a test asserts on
what reaches the display and Home Assistant.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from custom_components.nspanel_haui.haui.mapping.color import Theme


class Entity:
    """An entity with a state and attributes; ``calls`` lists its service calls."""

    def __init__(self, state: str, attributes: dict[str, Any]) -> None:
        self.state = state
        self.attributes = attributes
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def get_state(self) -> str:
        return self.state

    def listen_state(self, callback: Any) -> str:
        """Register a state callback, as ``ItemProxy`` does; the page keeps the handle."""
        return f"listen:{self.state}"

    def call_service(self, service: str, **kwargs: Any) -> None:
        self.calls.append((service, kwargs))


class Blinker:
    """The notification indicator: ``refresh()`` runs the page callback it was given."""

    def __init__(self) -> None:
        self.callback: Any = None
        #: whether a notification nobody read yet is waiting
        self.new_notifications = False

    def refresh(self) -> None:
        if self.callback is not None:
            self.callback()


class Navigation:
    """Records the panels a page opens, with the arguments it passed."""

    def __init__(self) -> None:
        #: The page on the display and the panel it shows; a command batch logs both.
        self.page: Any = None
        self.panel: Any = None
        self.opened: list[tuple[Any, dict[str, Any]]] = []

    def open_panel(self, panel_id: Any, **kwargs: Any) -> None:
        self.opened.append((panel_id, kwargs))

    def close_panel(self) -> None:
        self.opened.append(("close", {}))

    def go_back(self) -> None:
        self.opened.append(("back", {}))


class Controller:
    """Stands in for the ESPHome and notification controllers; ``cmds`` lists the commands."""

    def __init__(self) -> None:
        self.cmds: list[str] = []
        self.blinker = Blinker()
        # the callback of a pass a test held open, as the real controller keeps it
        self.draw_done: Any = None
        # how often a page cut a pass short (a page switch cancels the rest of it)
        self.draw_cancels = 0

    def send_cmd(self, command: str, value: str | list[str], force: bool = False) -> None:
        self.cmds.extend(value if isinstance(value, list) else [value])

    def draw_stream_frame(self, runs, *, on_done=None):
        self.cmds.extend(runs)
        if on_done:
            on_done(True)
        return True

    def hold_draw(self, runs, *, on_done=None):
        """Take a pass without painting it: ``draw_done`` is the test's to settle."""
        self.cmds.extend(runs)
        self.draw_done = on_done
        return True

    def finish_draw(self, ok: bool = True) -> None:
        """Settle the pass ``hold_draw`` started, the way its last slice does."""
        done, self.draw_done = self.draw_done, None
        if done is not None:
            done(ok)

    def cancel_draw(self) -> None:
        """Cut the pass in flight short: a page switch owns the display now."""
        self.draw_cancels += 1
        self.finish_draw(False)

    def has_notifications(self) -> bool:
        return False

    def set_blinker_callback(self, refresh_fn: Any) -> None:
        self.blinker.callback = refresh_fn

    def clear_blinker_callback(self) -> None:
        self.blinker.callback = None


class Device:
    """A landscape device; ``settings`` holds the device config it reports."""

    is_portrait = False

    def __init__(self, settings: dict[str, Any] | None = None) -> None:
        self._settings = settings or {}
        self.device_info: dict[str, Any] = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self._settings.get(key, default)

    def get_locale(self) -> str:
        return "en_US"

    def get_slug(self) -> str:
        """The device name as entity ids carry it."""
        return "panel"

    def format_time(self, value: datetime | None = None, *, without_ampm: bool = False) -> str:
        """The time as the device draws it; a page test does not read the minute."""
        return "12:00"

    def time_shows_ampm(self) -> bool:
        """Whether the time pattern draws an AM/PM marker."""
        return False

    def format_date(self, value: date | None = None) -> str:
        """The date as the device draws it; a page test does not read the day."""
        return "Tue 02 Dec"


class DeviceConfig:
    """Two navigation panels, so a page gets its previous/next header buttons.

    A test that sets ``panels`` gives the page fewer of them: with a single
    navigation panel the header collapses prev/next into the secondary slots.
    """

    def __init__(self, panels: list[str] | None = None) -> None:
        self.panels = panels or ["home", "panel"]

    def get_panels(self, nav_only: bool) -> list[str]:
        return list(self.panels)

    def get_panel(self, panel_id: Any) -> None:
        """The fake holds no panels, so a navigate item falls back to its own name."""
        return None


class PageApp:
    """The app a page talks to: entities by id, a theme and recording controllers."""

    def __init__(
        self,
        entities: dict[str, Entity],
        *,
        controller: Controller | None = None,
        temperature_unit: str = "°C",
        device_settings: dict[str, Any] | None = None,
        portrait: bool = False,
    ) -> None:
        self.entities = entities
        self.theme = Theme()
        self.temperature_unit = temperature_unit
        #: Home Assistant's time zone; a page that draws the time reads it.
        self.timezone = "UTC"
        self.listeners: list[tuple[str, str | None]] = []
        self.ticks: dict[str, list[Any]] = {}
        controller = controller or Controller()
        self.navigation = Navigation()
        self.controller: dict[str, Any] = {
            "esphome": controller,
            "notification": controller,
            "navigation": self.navigation,
        }
        self.device = Device(device_settings)
        self.device.is_portrait = portrait
        self.device_config = DeviceConfig()
        # what the hub's camera stream was asked to do, in order
        self.camera_streams: list[dict[str, Any]] = []
        self.camera_stream_stops = 0
        # the frame a render repaints, and the frames the page painted itself
        self.camera_frame: list[str] = []
        self.camera_paints: list[list[str]] = []
        # covers the page asked the hub to fetch, in order
        self.cover_requests: list[dict[str, Any]] = []
        # the cover programs the page confirmed, as a card would replay them
        self.covers: list[dict[str, Any]] = []
        # the areas another program painted, which their owner has to repaint
        self.painted_rects: list[Any] = []
        # the answer the app gives to a service call that asks for a response
        self.responses: dict[str, Any] = {}
        # services the page called through the app itself, in order
        self.services: list[tuple[str, dict[str, Any]]] = []
        # the config entry ids each integration is set up with
        self.config_entries: dict[str, list[str]] = {}
        # the rooms mapped to a vacuum, by entity id
        self.clean_areas: dict[str, list[tuple[str, str]]] = {}
        # every message a page logged, in order
        self.logs: list[str] = []
        # the decimals Home Assistant draws an entity with, by entity id
        self.display_precisions: dict[str, int] = {}
        # the one-shot timers a page scheduled, by handle, and the ones it cancelled
        self.timers: dict[str, Any] = {}
        self.timer_cancels: list[str] = []
        self._timer_seq = 0
        #: The hub's local time a page reads; a test sets it, else the real clock is used.
        self.now_at: Any = None
        #: The sunrise and sunset the hub would calculate, by event name.
        self.sun_times: dict[str, Any] = {}
        #: Home Assistant's latitude, which decides the half of the world it is in.
        self.latitude = 50.0

    def call_service(self, service: str, return_response: bool = False, **kwargs: Any) -> Any:
        """Record a service call made through the app, answering it when asked."""
        self.services.append((service, kwargs))
        if not return_response:
            return None
        return {"result": {"response": self.responses.get(service)}}

    def config_entry_ids(self, domain: str) -> list[str]:
        return self.config_entries.get(domain, [])

    def find_entity_id(self, domain: str, original_name: str) -> str | None:
        """The hub resolves an ESPHome entity by its authored name; the fake has none."""
        return None

    def get_clean_areas(self, entity_id: str) -> list[tuple[str, str]]:
        """The rooms Home Assistant maps to a vacuum for ``vacuum.clean_area``."""
        return list(self.clean_areas.get(entity_id, []))

    @property
    def cmds(self) -> list[str]:
        return self.controller["esphome"].cmds

    def log(self, msg: str, **kwargs: Any) -> None:
        self.logs.append(str(msg))

    def warn_missing_entity(self, entity_id: str, purpose: str) -> None:
        """A page read an entity the fake does not hold, as the hub warns once."""
        self.log(f"Entity '{entity_id}' not available for {purpose}", level="WARNING")

    def render_template(self, template: str) -> str:
        """The hub renders a template; the fake returns the value it was given."""
        return template

    def item_exists(self, entity_id: str) -> bool:
        return entity_id in self.entities

    def get_item(self, entity_id: str) -> Entity:
        return self.entities[entity_id]

    def get_display_precision(self, entity_id: str) -> int | None:
        """Home Assistant's display precision for an entity, as ``display_precisions`` says."""
        return self.display_precisions.get(entity_id)

    def listen_state(self, cb: Any, entity_id: str, attribute: str | None = None, **kwargs: Any):
        self.listeners.append((entity_id, attribute))
        return f"{entity_id}:{attribute}"

    def cancel_listen_state(self, handle: str) -> None:
        pass

    def get_temperature_unit(self) -> str:
        return self.temperature_unit

    def get_timezone(self) -> str:
        """Home Assistant's time zone; a test that cares about the time sets it."""
        return self.timezone

    def get_latitude(self) -> float:
        """Home Assistant's latitude, which decides the half of the world it is in."""
        return self.latitude

    def now(self) -> Any:
        """The hub's local time; ``now_at`` is the clock a test gives the page."""
        return self.now_at if self.now_at is not None else datetime.now().astimezone()

    def get_sun_time(self, event: str, day: date) -> Any:
        """The moment the hub calculates for a sun event, as ``sun_times`` says."""
        return self.sun_times.get(event)

    def subscribe_tick(self, period: str, cb: Any) -> None:
        self.ticks.setdefault(period, []).append(cb)

    def unsubscribe_tick(self, period: str, cb: Any) -> None:
        if cb in self.ticks.get(period, []):
            self.ticks[period].remove(cb)

    def run_in(self, cb: Any, delay: float, **kwargs: Any) -> str:
        """Record a one-shot timer; ``fire_timers()`` runs the ones still pending."""
        self._timer_seq += 1
        handle = f"timer{self._timer_seq}"
        self.timers[handle] = cb
        return handle

    def run_every(self, cb: Any, start: Any, interval: float, **kwargs: Any) -> str:
        return "interval"

    def cancel_timer(self, handle: str) -> None:
        self.timer_cancels.append(handle)
        self.timers.pop(handle, None)

    def fire_timers(self) -> None:
        """Run every pending one-shot timer, as each of their deadlines would."""
        pending, self.timers = list(self.timers.values()), {}
        for cb in pending:
            cb({})

    def start_camera_page_stream(self, **kwargs: Any) -> None:
        """Record what the camera page hands to the hub's stream."""
        self.camera_streams.append(kwargs)

    def stop_camera_page_stream(self) -> None:
        """Record that the page gave its picture area back."""
        self.camera_stream_stops += 1

    def camera_page_frame(self) -> list[str]:
        """The last frame the stream drew; a test sets it to pretend one arrived."""
        return list(self.camera_frame)

    def repaint_camera_page_frame(self) -> None:
        """Record the picture the page asked the stream to paint again."""
        if self.camera_frame:
            self.camera_paints.append(list(self.camera_frame))

    def paint_rect(self, rect: Any) -> None:
        """Record an area another program painted: its owner has to repaint it."""
        self.painted_rects.append(rect)

    def request_picture(self, url: str, rect: Any, on_done: Any) -> None:
        """Record a picture the page asked for; a test answers it with ``cover()``."""
        self.cover_requests.append({"url": url, "rect": rect, "on_done": on_done})

    def cover(self, runs: list[str] | None, error: BaseException | None = None) -> None:
        """Answer the last picture request, the way the hub answers it on the worker."""
        self.cover_requests[-1]["on_done"](runs, error)

    def remember_cover(self, url: str, rect: Any, runs: list[str]) -> None:
        """Record a cover program the page painted whole, as ``CoverPrograms`` would."""
        self.covers.append({"url": url, "rect": rect, "runs": list(runs)})
