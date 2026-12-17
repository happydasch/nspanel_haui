---
title: Hub & runtime
description: The hub app's objects, worker thread, controllers, display commands, panel lifecycle, mappings and HTTP API
---

# Hub & runtime

`NSPanelHAUI` (`hub/app.py`) is the runtime: one instance per enabled device, it reads entity states, renders display commands and sends them to the panel through the ESPHome native API, and holds no business logic. `initialize()` builds `HAUIConfig`, applies the device's theme, creates the device and the six controllers, then calls `start()`; `start()` starts every controller, then the device; `stop()` cancels the app's timers and stops the device and the controllers. Wire protocol: [Communication](communication.md). Rendering: [Nextion component](nextion.md). A throwaway instance: [Development setup](development.md#running-a-development-instance).

<img src="../assets/diagrams/architecture.svg" alt="Architecture diagram: Home Assistant, the integration and the panel's firmware and display" width="80%">

## Objects

Home Assistant is reached only through `self.app` in runtime objects, display commands only through the page API, never the ESPHome controller.

| Object | Module | Role |
|--------|--------|------|
| `HAUIBase` | `haui/abstract/haui_base.py` | Base of every runtime object: config access, logging, command batching (`rec_cmd`), ESPHome send helpers and the `start`/`stop` lifecycle |
| `HAUIConfigAccess` | `haui/abstract/haui_config_access.py` | The lighter sibling for data and config wrappers that need no display transport or lifecycle |
| `HAUIPage` | `haui/abstract/haui_page.py` | A page on the display; touch input, function buttons, component callbacks and paging come from the mixins in `haui/abstract/mixins/` |
| `DisplayInterface` | `haui/abstract/display_interface.py` | The display commands pages send (`send_cmd`, `set_component_text`, `set_component_value`), through the `DisplayTransport` protocol to the ESPHome controller |
| `HAAdapter` | `hub/adapter.py` | Bridges Home Assistant's async API to the synchronous `haui/` core, which imports nothing from `homeassistant`: `ItemProxy` wraps one entity's state, attributes and services, `ESPHomeProxy` sends actions to the device and listens for its events |
| `HAUIConfig` | `haui/abstract/haui_config.py` | The device's settings and panels over the `DEVICE_CONFIG` defaults, with access to panels and entities |
| `HAUIDevice` | `haui/device.py` | The whole device: reported state and versions, physical buttons, gestures, sounds, firmware auto switches; started and stopped with the app |
| `HAUIPanel` | `haui/abstract/haui_panel.py` | A configured page: its configuration and the entities it uses, taken from the config |
| `HAUIItem` | `haui/abstract/haui_item.py` | A configured entry in a panel: `HAUIEntity` for a real Home Assistant entity, an internal item (`skip`, `text`, `navigate`, `action`); name, value, icon, colour and state overrides resolve through it |
| `EntityBarMixin` | `haui/abstract/mixins/entity_bar_mixin.py` | The display's row of item buttons (`bEntity1`…`bEntity6`): a page lists the slots it offers in `ENTITY_BAR`, `setup_entity_bar()` registers them, `update_entity_bar()` draws each item's icon and colour, and a press executes the item. A page that compiles a label under each button (the info and clock pages' `tEntity1`…`tEntity6`) lists those in `ENTITY_LABELS`: `draw_entity_label()` fits the item's own reading to the 50 px label and hides it for an empty slot |
| `PresetButtonsMixin` | `haui/abstract/mixins/preset_buttons_mixin.py` | A page's value buttons beside a slider (`bAdd1`…`bAdd5`): a page names its slots in `PRESET_BUTTONS`, declares how many show (`preset_count_option()`, a `select` of 1/3/5/none) and offers the editor one `list_ints` option per value set through `preset_option()` — a `PresetValues` spec says its unit, its even spread and the count option it fills; `setup_preset_buttons()` in `start_panel()` registers them and `read_presets()` / `read_preset_count()` read the panel, `preset_slots()` fills the slots the panel left empty, `slots_in_use()` says which of the five widgets a shorter row draws (three of them the first, middle and last, one the middle, so the row stays spread over the column), `update_presets()` in `render_panel()` draws the `(value, label)` pairs `preset_values()` returns (hiding the row when it returns `None`) and a press calls `apply_preset()` |

### Panel

A page lives as long as the panel it shows: navigation creates a page instance when a panel opens and stops it when the panel closes. Hooks, in order:

1. `page_load_commands(panel)` — what the display reads while it loads the page (theme colours, a picture background); `prepare_page_load()` sends it right before the page switch.
2. `prepare()` (optional) — per-panel attribute defaults, set during `__init__()` and before every `start_panel`, so nothing one panel set carries over to the next panel on the same page.
3. `start_panel(panel)` — once the page is loaded: registers callbacks, creates items, reads panel options with `self.option(panel, key)`, whose default comes from the page's descriptor.
4. `config_panel(panel)` — gives the header buttons `start_panel` registered without a function their default one (navigation, home or idle, unlock or notifications). The notification indicator takes a free right slot, or else shares the idle button's slot: it shows there only while a notification is waiting and the idle button returns when the queue is empty.
5. `before_render_panel(panel)` — `False` skips rendering.
6. `render_panel(panel)` — sends the display commands.
7. `after_render_panel(panel, rendered)`.
8. `stop_panel(panel)` — clears listeners and callbacks, then calls the page's `_stop_panel(panel)`.

`start_panel`, `config_panel` and `render_panel` are one command batch ([Display commands](#display-commands)); `refresh_panel()` re-renders the current panel with `render_panel` in one batch — pages call it from state listeners and timers, navigation after buffer-overflow recovery and a restored idle snapshot, the notification controller when the open list changes.

**A render writes what a page caches whole.** A page that remembers what it last wrote — the word clock's letter colours — knows only what it *sent*; a command the display lost in a buffer overflow leaves a letter dark or lit, and the deltas its timer sends compare against that remembered state and never correct it. So `render_panel` writes the whole of it (the word clock writes all 114 letter widgets on every render), and the re-render that overflow recovery triggers repairs what the display dropped.

`page_commands()` on the ESPHome controller holds what the shown page was sent since it loaded: the last write to each target (an attribute, or a widget's `vis`/`tsw`) in write order, started over on a page switch. Replayed on a freshly loaded page after the page's `load_commands`, it ends on the screen the panel shows, whichever hook drew each widget; a new Live viewer receives the page this way ([Live preview and cards](preview.md)). A saved config shows the current panel again on the loaded page — `start_panel` and `render_panel` on the same page instance — while `is_loaded_for(panel)` holds, since the page would read the same `page_load_commands`; otherwise navigation loads the page again.

**A camera frame is asked of the app, not the camera component.** A stream calls `NSPanelHAUI.async_camera_snapshot(entity_id, width=, height=)` — the picture's encoded bytes, at the size a real camera would answer with — and the base implementation asks Home Assistant for them. That seam is what lets a panel with no camera behind it draw a stream of its own: the editor's virtual app answers the sample world's cameras with a moving picture, so a Simulated preview streams without a camera on the instance ([Live preview and cards](preview.md)). A one-off picture asks the same seam from off the worker: `request_camera_picture` fetches through `app.run_on_loop(...)` and plans in the executor, then hands the runs back on the worker, the way a still image's request does.

## Worker thread

Every call into an app — device events, state changes, timers, reloads, actions, notify — runs on that app's single worker thread, in order.

| Work | Use |
|------|-----|
| A callback from the event loop | `app.dispatch()` (fire-and-forget) or `await app.async_run_on_worker()` |
| Blocking work (HTTP, disk), result awaited | `app.run_off_worker(fn, *args, timeout=...)`; the callable must not touch app state |
| Blocking work, result applied later | `app.submit_off_worker(fn, on_done=...)`; `on_done` runs back on the worker |
| A coroutine that only exists on the event loop, awaited from off-worker code | `app.run_on_loop(coro, timeout=...)` (blocks the caller; `async_camera_snapshot` is its one caller) |
| Liveness traffic only | `run_every(..., on_loop=True)` runs on the event loop, `publish_detached()` sends without waiting; the hub→device heartbeat uses both, so a busy worker never delays it |

After a stop (entry unload, Home Assistant stopping) `dispatch()` drops the callback and `async_run_on_worker()` raises `AppStoppedError` (`hub/adapter.py`) instead of the executor's "cannot schedule new futures after shutdown". Never wait for an app's worker from code the worker may be blocked on (a service handler app code can call with `blocking=True`): queue it with `dispatch()`, or the worker deadlocks.

## Controllers

| Key | Controller | Owns |
|-----|-----------|------|
| `esphome` | `HAUIESPHomeController` (`haui/controller/esphome.py`) | The command queue to the device and everything the display is sent ([Nextion component](nextion.md#panel-rendering-and-refresh)) |
| `connection` | `HAUIConnectionController` (`haui/controller/connection.py`) | The handshake, heartbeats, connection state and its health history ([Communication](communication.md#timeout-and-reconnection)) |
| `navigation` | `HAUINavigationController` (`haui/controller/navigation.py`) | Open panels, the back stack, the unlock popup, the idle page |
| `notification` | `HAUINotificationController` (`haui/controller/notification.py`) | The notification queue and its delivery ([Notifications](notifications.md)) |
| `update` | `HAUIUpdateController` (`haui/controller/update.py`) | Firmware and TFT checks and installs ([Update process](update-process.md)) |
| `gesture` | `HAUIGestureController` (`haui/controller/gesture.py`) | Swipe sequences turned into actions |

Device events arrive as `HAUIEvent` (`haui/abstract/haui_event.py`); its `as_*` accessors give the name and value.

**Connection.** `DISCONNECTED → HANDSHAKING → CONNECTED` with a three-step handshake, bidirectional heartbeats, a 15 s handshake timeout and livesign detection (a non-handshake event while disconnected restarts the handshake) — [Communication](communication.md). Entering CONNECTED and leaving it (to DISCONNECTED, or to HANDSHAKING when the device reboots) calls `callback_connection(bool)`, handled by `HAUIDevice.on_connection_changed()`: it opens the System panel on the first connect and restores the panel on a reconnect.

**Navigation.** A panel is navigable (`show_in_navigation`) or not; a non-navigable one is kept on a stack when opened, so `close_panel()` / `go_back()` return to the last navigable panel. It opens panels (`open_panel`, `open_home_panel`), waits for the display's page ack before rendering ([Nextion component](nextion.md#panel-rendering-and-refresh)), and locks panels with an unlock code behind the unlock popup. A panel that carries `close_timeout` closes itself that many seconds after the last interaction — `reset_activity()` re-arms it, so it is the same quiet-time clock the idle page follows, not a countdown from opening.

**Idle page.** `open_idle_panel()` / `exit_idle_to_prev_or_home()` plus the once-per-second inactivity check that opens it. The idle page is only a page switch: dimming and display-off belong to the firmware. The configured idle panels are a carousel: the check opens the next one on each turn, both when the idle page opens and, while it stays shown, every `timeout_page` seconds after the last switch, so a device nobody touches cycles them; the session's snapshot is taken once, on entry. A page can hold the display lit — `suspends_auto_dimming()` (the QR page's big code, the camera page's enlarged picture) — and that tick then rewinds the firmware's interaction clock with `reset_interaction_timer()`, the hub's only lever on dimming and display-off; a display that is already dark is never woken by that hold. A page that holds automatic switching (`suspends_auto_page()`) also stays put instead of being rotated away.

**Gestures.** `swipe_left`, `swipe_right`, `swipe_up` and `swipe_down` all go to `HAUIGestureController`, which runs the action of the gesture a swipe completes: a `GestureAction` (next or previous panel) or the key of a panel to open. Gestures are the `gestures` device setting (the editor's Gestures sidebar, [Device settings](../user/editor/device.md#gestures)), read on every swipe so a saved config applies without a restart. The controller keeps the latest swipes, as many as the longest gesture has; a swipe runs at most one action (the completed gesture with the most swipes, then the first in the list), and a multi-swipe gesture that ran clears them. A slider drag reports a swipe too, so swipes are ignored while the page suppresses gestures.

**Updates.** `HAUIUpdateController` checks for and installs firmware and TFT updates and backs the **HAUI Firmware** and **HAUI Display** update entities; `haui/controller/release_source.py` fetches manifests and release lists off the worker and caches GitHub releases hub-wide ([Update process](update-process.md)).

## Display commands

`rec_cmd` batches `send_cmd` / `send_cmds` and the `set_component_*` helpers into one `send_commands` action; inside the block only the last write per target is sent, and the batch goes out on exit (`start_rec_cmd()` / `stop_rec_cmd()` are the lower-level form). As the three panel hooks batch already, `with self.rec_cmd:` is for callbacks from state listeners, timers and touches.

```python
with self.rec_cmd:
    self.set_component_text(self.COMPONENTS.title, "Hello")
    self.set_component_value(self.COMPONENTS.t_info, 42)
```

## Pages and panels

Page classes live in `haui/page/`, one module per page type. A panel is a configured instance of a page: one page can serve several panels (the alarm page serves alarm panels and the unlock popup), and every panel has its own key for navigation.

The registries in `haui/mapping/panel.py` are derived from the page descriptors, never edited by hand: `PANEL_MAPPING` (type key to its page name and page class), `SYS_PANEL_MAPPING` (system panel key to type key), `POPUP_PANEL_MAPPING` (popup key to type key), `PAGE_MAPPING` (Nextion page id to page name). A system panel is identified by its key, never its type: System, Blank, Settings and About are fixed, only popups can be overridden, and a user panel saved under a popup key replaces that popup without becoming a navigation target. Panel types: [Panels overview](../user/panels/README.md).

### Popup parameters

`popup_notify` — `navigation.open_panel(PopupPanelKey.…, **kwargs)`. Message and title come in `notification` and `title` (`\n` in the message renders as a line break). Optional, shown only when set: `icon`, `icon_color` (any `parse_color_value` format: `#rrggbb`, RGB565 int, `[r, g, b]`, integer string; empty or unset means the theme's text colour), `btn_left`, `btn_right`, `btn_left_color`, `btn_left_back_color`, the `btn_right_*` equivalents, `button_callback_fnc`, `close_callback_fnc`. `text_size` is `auto` (default: the largest font that fits the message on one page) or a font size 1-3, paged at that size when the message does not fit, and the action's own `text_size` overrides it; `close_on_button` defaults to true. `close_timeout` closes the popup after that many seconds — for a popup opened directly with `open_panel` only, since a queued notification's popup never takes one (the notification controller owns its lifetime, [Notification process](notifications.md)).

`popup_select` — same call: `items` (the `{value, name}` dicts or plain strings, at least one), `selected` (the current value, a list with `multiple`), `select_mode` (`default` for a 3×4 button grid, `full` for a full-width list of 4 buttons per page), `multiple` (default false) with `multiple_delay` (seconds before the selection is applied, default 1.5), `confirm` (default false: a check button in the left secondary slot applies the pick and closes the popup, so a tap only marks its row and a pause never applies anything, while the close button stays where it is — on a device with a single navigation panel that button is a popup's only way out), `close_on_select` (default true), `close_timeout` (0 = no auto-close), `selection_callback_fnc`, `close_callback_fnc`. In single-selection mode, tapping the already selected entry keeps it selected and applies it again. A picked entry is filled with the accent colour, its text taking the page background, and the title carries the number of picks, `Rooms (2)`; a single-selection list marks its entry in force the same way, so `selected` shows as a filled row when the list opens.

## Device linking

Each configured NSPanel HAUI device is linked to its ESPHome device in the Home Assistant device registry: instead of a separate `nspanel_haui` device entry, `_link_esphome_device()` in `__init__.py` adds an `nspanel_haui` identifier to the existing ESPHome entry and attaches the hub's config entry to it. It runs during initial setup and again when a device appears later: the device registry listener covers the race where the ESPHome device entry arrives after the hub's setup.

| Surface | Behaves as |
|---------|------------|
| Integration page | Lists every claimed ESPHome device; clicking one opens its ESPHome device page, which stays the primary config entry |
| Action device picker (`integration: nspanel_haui`) | Only ESPHome devices with HAUI firmware; plain ESPHome devices are excluded |
| Entry unload | The config entry is removed from the device again |
| Delete device | Removes the device from the hub like **Remove** in the editor (`async_remove_config_entry_device` in `__init__.py`); its settings and panels are deleted |

### Registry lookups

An ESPHome YAML `id:` is a firmware-side component reference, not a Home Assistant entity id; a component marked `internal: true` reaches ESPHome automations without being exposed as an entity.

- Both the firmware and HAUI need a sensor value: keep its ESPHome `id:` and expose the sensor, without `internal: true`.
- HAUI needs a value that must not become an entity: send it through the existing ESPHome ↔ hub event/device-state protocol.
- HAUI configuration names a sensor: use the configured entity id.

A built-in ESPHome entity is resolved through `HAAdapter.find_entity_id()` with its Home Assistant domain and ESPHome-authored original name, then read through the adapter, which marshals its entity-registry read onto Home Assistant's event loop:

```python
entity_id = self.app.find_entity_id("sensor", "Temperature")
if entity_id is not None:
    state = self.app.get_item(entity_id).get_state()
```

Resolve against the linked Home Assistant device and skip the operation when no unique enabled entity matches; the same lookup serves the built-in temperature sensor, firmware-backed settings and the editor's IP/SSID/RSSI diagnostics. Never derive an entity id from the ESPHome `id:` or the HAUI device slug, and never guess one from another device: with no unique enabled match the entity counts as unavailable, so HAUI's built-in inside-temperature display shows its unavailable value.

### Reading values

`HAUIItem.get_value()` returns an entity's reading already rounded the way Home Assistant draws it, so every page that shows a value rounds it the same way and none invents its own rule. `get_reading_precision()` decides the precision: the item's own **Decimals** option when set (it rounds a **Value** override too), else `HAAdapter.get_display_precision()` for an entity item, else none. That adapter call reads the sensor's display precision from the entity registry — the value set in the entity's Home Assistant settings, else the one its integration suggests — which is the number Home Assistant's own frontend rounds with; `haui/utils/value.py:round_reading()` then draws `25.25554847` as `25.3`. Text that is not a number (`on`, a date) and a reading with no precision are left alone. A page that draws an attribute instead of a state rounds it with the same two helpers.

## Config entry and hub settings

One config entry is one hub: `data` carries the device identity (`name`, `devices`, `removed_devices`), `options` the hub-scoped settings, whose only writer is the options flow in `config_flow.py`. The hub name is `entry.title` — the name Home Assistant shows for the integration and the name the apps start under; `data["name"]` keeps the value the entry was created with and is a fallback only, and no entity id, unique id or device-registry entry is built from either, so a rename changes no identity. `time_format` and `date_format` live in `entry.options` as the display defaults a panel inherits while its own value is empty (empty means the built-in pattern, [Date and time formats](#date-and-time-formats)); an absent or blank option means "keep the `DEFAULT_CONFIG` root value", so a stored options dict can never leave a root key empty. `haui/device_config.py` holds the vocabulary: `HUB_OPTION_KEYS` names the keys, `hub_options()` keeps the known ones that hold a value, `apply_hub_options()` overlays them onto the root of a config dict.

`_build_config_dict()` (`__init__.py`) calls it right after copying `DEFAULT_CONFIG`, and every live caller passes the entry it already has — `async_setup_entry` through `_create_app`, the editor's save path in `api/panel_edits.py`, the preview host in `web/websocket.py` — so a panel, a preview and a card render dates and times identically. Saving the flow writes the entry once (`async_update_entry` with title and options), then returns `async_create_entry(data=options)`: the second write finds identical options and fires no listener, so one save reloads the hub once (`async_reload_entry`), restarting every app ([Hub settings](../user/install.md#hub-settings)).

Out of the flow: every key in `DEVICE_CONFIG`, the `update` block and the panel layouts are per device and belong to the editor; the theme library and device order are hub-scoped but need the editor's CRUD. Connection timings stay out because a wrong `heartbeat_interval` disconnects every panel, and a panel already reports its own through the handshake. The hub-wide `update_policy` is gone for the same reason: every update setting belongs to its device ([Update process](update-process.md#settings)).

### Date and time formats

Two settings cover every date and every time the display draws: `time_format` and `date_format`, both strftime patterns, both empty by default. Resolution is device → hub → built-in, in `haui/device.py`:

```python
def get_date_format(self) -> str:
    value = self.get("date_format")                     # the panel's own setting
    if value:
        return value
    value = self.app.device_config.get("date_format")   # the hub's default
    return value or date_default(self.get_locale())     # the language's own
```

`get_time_format()` mirrors it and ends at `DEFAULT_TIME_FORMAT` instead. Read them through the accessors — `get_*_format()` for a pattern, `format_date()`, `format_time()`, `format_datetime()`, `format_state(state)` for text — and never call `strftime` in a page: one renderer keeps every widget, the editor's preview and a card render identical.

The built-ins live in `haui/utils/locale_data.py`: `DEFAULT_TIME_FORMAT = "%H:%M"` and `DATE_DEFAULTS`, a date per language (`%m/%d/%Y` for `en_US`, `%Y. %B %-d.` for `hu_HU`, `%d.%m.%Y` for the other five). A panel's own format and the hub default win over that table; it is what **Default (locale-based)** in the editor means.

`haui/utils/datetime.py` is the renderer. A pattern is plain strftime except four directives — `%A %a %B %b` — which come from `DAY_NAMES` and `MONTH_NAMES` in `locale_data`; that is how a language reaches the display without a process locale, since Python `strftime` would answer in the C locale. Every other directive is copied through untouched, `%%` and padding flags included, so `%-d`, `%%` and `%p` behave exactly as strftime documents. The Polish and Slovak month tables hold the genitive forms a date needs (`12 listopada 2026`), not the nominative a calendar shows.

Every locale lookup is strict: `date_default()`, `get_day_name()` and `get_month_name()` raise a `KeyError` naming an unknown locale instead of drawing another language's date. Adding a language means an entry in `LOCALE_OPTIONS` (`haui/device_config.py`), in `DAY_NAMES`, `MONTH_NAMES` and `DATE_DEFAULTS`, a value for every editor string in `haui/locale/<lang>.json` and — where the presets offer one — a matching whole pattern in `FORMAT_PRESETS` on both sides, which `tests/fixtures/format_presets.json` keeps identical to `frontend/constants.js`. `_known_locale` in `haui/config_models.py` refuses a locale the tables do not hold.

`validate_format()` accepts an empty value (meaning "default") or a pattern with at least one `%` and at most `MAX_FORMAT_LENGTH` characters, and `haui/config_models.py` validates both keys, so a broken pattern never reaches a panel. Two places keep a compact form of their own instead of a setting, because their widgets have no room for a date: the date card draws `%a` and the day (`Thu 16`) into the big time widget, and a daily forecast row draws `%a` into a label 82 px wide in landscape and 58 px in portrait.

`migrate_legacy_formats()` folds a stored `date_format_locale` into `date_format`; `hub/storage.py` runs it while loading a device and `hub_options()` runs it on a hub's options: a weekday layout (`weekday_short`/`weekday_full`, and `E`/`EEEE`) becomes `%a`/`%A`, a length (`full`/`long`/`medium`/`short`) the language's own date — left empty for a hub, whose panels each resolve their own — and a stored pattern is never overwritten. An unknown name is dropped with a warning.

`PanelStorage.load()` migrates the panel store on every load, one-time and idempotent: `migrate_device_config_keys()` renames a legacy device setting (`DEVICE_CONFIG_KEY_RENAMES`, `REMOVED_DEVICE_CONFIG_KEYS`) and folds the old gesture settings, `migrate_schedule_brightness_dim()` gives a schedule that dims a dimmed brightness the value to restore when its entries end, `drop_fixed_sys_overrides()` deletes a stored edit of a system panel, since only the popups may be overridden, and `drop_preset_clock_off_color()`/`drop_preset_grid_tile_colors()` clear the theme tones the quick start presets stored.

`fold_seasonal_backgrounds()` turns a `background` naming one of `LEGACY_SEASONAL_PICTURES` into `seasonal` with that picture's `background_season` and `background_day_night` pinned, and `normalize_device_order()` keeps `device_order` unique and in step with the device map. Every panel a migration drops or rewrites is logged at warning level, and the store is written once after the whole pass.

## HTTP API

`api/__init__.py` registers these views (`VIEWS`), all under `/api/nspanel_haui/`; the editor calls them through `frontend/api/client.js`. Every view needs an authenticated Home Assistant user and all but the editor lookups need an admin, with two exceptions that exist because a *device* fetches them and has no token: `GET update_artifact/{token}` (a staged local file) and `GET image/{name}` (an uploaded picture).

| Module | Routes |
|--------|--------|
| `api/editor.py` | `GET translations/{language}`, `panel_types`, `color_defaults`, `icons` |
| `api/config.py` | `GET panels/{entry_id}` (the whole store, read-only); `GET`/`POST`/`DELETE devices/{entry_id}` (list, add, remove); `GET`/`PUT devices/{entry_id}/{device}` (settings); `PUT panels/{entry_id}/{device}`; `POST panels/{entry_id}/{device}/move`; `PUT device_order/{entry_id}`; `GET`/`POST yaml/{entry_id}` (export, import one device); `POST copy/{entry_id}` (write the panels, settings and update settings picked from one device onto the devices named) |
| `api/themes.py` | `GET`/`POST themes/{entry_id}` |
| `api/status.py` | `GET status/{entry_id}`; `GET`/`DELETE notifications/{entry_id}`; `POST refresh_display/{entry_id}` |
| `api/updates.py` | `POST update_tft/{entry_id}`, `update_firmware/{entry_id}`, `check_update/{entry_id}`, `update_control/{entry_id}` (start, defer or skip a scheduled install); `GET tft_releases/{entry_id}`, `firmware_releases/{entry_id}`; `POST update_upload/{entry_id}/{kind}` (a local file, served to the device once through `GET update_artifact/{token}`, which needs no login); `GET`/`POST`/`DELETE rollout/{entry_id}` and `DELETE rollout/{entry_id}/{device}` (Fleet's *Install updates*) |
| `api/images.py` | `POST images` (one uploaded picture; kept in `nspanel_haui/images` in the configuration directory); `GET image/{name}`, which serves a stored file *without* a login because the hub fetches what a panel names and has no token to send |

The editor polls the authenticated `/api/nspanel_haui/status/{entry_id}` every five seconds — the selected device while the editor is open, every device while the Fleet screen shows them. That is separate from `HAUIConnectionController`, and the status view uses no Home Assistant `DataUpdateCoordinator`. For an enabled device the API gathers the mutable runtime details (connection, current page, listeners, timers) on that app's worker, reads the Wi-Fi readings from the linked ESPHome entities on Home Assistant's event loop and combines them into the response; a disabled device has no running app, so it returns a minimal status from the entity readings it has.

The whole-store panels route is read-only: settings, panels, panel moves, device order and themes each have their own write route, so a write never replaces another device's data. A write that removes a panel from a device (a panel save without it, or a move away from it) also drops that panel's key from the device's `home_panel`, `idle_panel` and `idle_panel_extra` settings, and answers with the settings it stored, so the editor shows the same roles the device has. Panel-store edits hold Home Assistant's entry setup lock from loading the snapshot through applying it, so a save never interleaves with setup, device removal or preview startup ([Live preview and cards](preview.md)).

### Status fields

The fields the editor's **Connection** and **Diagnostics** cards show:

- Versions: `integration_version`; `integration_version_mismatch` (`true` when it differs from the device's ESPHome firmware `yaml_version`, `null` until both are reported); `yaml_version`; `tft_version` / `tft_required_version` (installed vs required by firmware); `display_baud` (speed of the display link in bps, the UART rate the firmware runs at, which the boot scan lowers for an older or stock TFT — `0` while no display answers, `null` until a firmware that reports it, 0.5.7 and later, connected).
- Connection: `connection_uptime` (seconds since the ESPHome connection was last (re)established); `last_disconnect_reason` (e.g. `heartbeat timeout`, if known); `disconnected_since`; `connection_health` — disconnects and late device heartbeats of the last 24 hours, in memory since the hub started: `drops_24h`, `recent_drops` (newest first, with `time` and `reason`), `late_heartbeats_24h` (a heartbeat more than 1.5 intervals after the previous one), `longest_heartbeat_gap`, `heartbeat_interval`.
- Display: `display_state` (`on`, `dim` or `off`, as the firmware reports brightness); `idle_page` — `state` is `active` (shown), `suspended` (an overlay was opened from it), `offline` (the device is disconnected, so the idle page waits for it), `held` (the current page holds it off), `pending` (it opens after `idle_in` more seconds without an interaction) or `off`; `update` — TFT update state while an install runs: `checking`, `installing`, `done` or `error` (with `version`, `started_at`, `last_error`).
- Camera: `camera_stream` — `null` while the panel streams nothing, otherwise `entity`, `rect`, `fps` (the rate the page asked for — the slowest a frame is paced at, since the loop paces each frame on the pass it just sent) against `rate` (confirmed draws a second over the last `rate_window` seconds, 30 s or the stream's `age` while that is shorter — not a mean since it started, which the arrival and every dark or stalled second would drag down), `cell` against `requested_cell` (the density the display is at against the one the page gave it, with `band`), the per-frame means `fills`, `snapshot_ms`, `plan_ms` and `ack_ms`, and the counters `frames` (accepted), `completed` (confirmed draws), `unchanged` (still frames), `busy`, `idle`, `stale`, `failed` — `hub/camera_stream.py`'s `stream_snapshot`, the same numbers the stream's own 30 s line reports ([A stream measures itself](nextion.md#a-stream-measures-itself)).
- Schedule: `schedule` — the device's schedule resolved onto today's clock by `HAUIDevice.schedule_status()` (`haui/schedule.py:snapshot`), which the editor's **Today** card draws: `now`, and `windows` with one entry per stored schedule entry in its order, each `start` and `end` in minutes of the local day (`start` above `end` runs past midnight, both `null` where a sun event does not happen today) and whether it `holds` `now`; `applying`, the index of the window the device uses (the first that holds `now`, as overlapping entries resolve in order); and `next`, the coming boundary's `at` in minutes (above 1440 when it is tomorrow), the `window` it belongs to and whether it `starts` it. It is resolved on the app worker because a sun boundary needs `get_sun_time`, which waits on Home Assistant's event loop; a disabled device has no app, so its status carries no `schedule` and the card says so instead of guessing ([Schedule](../user/editor/device.md#schedule)).

The idle page is a hub-side page switch made by `HAUINavigationController.idle_status()`, hence states of its own. A drop is an established connection that ended, by heartbeat timeout or because the device asked for a new connection (it rebooted or gave up on the hub's heartbeats); a failed handshake is not a drop, the history starts empty when the hub starts, and three or more drops in 24 hours show as an issue on the card. The Diagnostics card also lists the entities the current page listens to, with their live state from Home Assistant, flagging unavailable and missing ones; the raw listener and timer lists go into **Copy report**.

HAUI and firmware versions are expected to match: a known mismatch is an issue on the **Diagnostics** card, missing version data is not a mismatch. A display whose TFT is older than `tft_required_version` is flagged **update pending**; with no reported `tft_required_version` none is inferred from `yaml_version` and the display is not flagged. Firmware update availability compares a release with `yaml_version`, the display check `tft_version` with `tft_required_version`. Status is only as fresh as the last poll, so while a device is offline the editor keeps showing the last snapshot it received; a TFT install gives no byte-level progress, so `update` only moves through `checking → installing → done` (or `error`).

