---
title: Notifications
description: The notification queue, delivery paths, timers, presentation and events of one panel
---

# Notifications

A notification enters a per-device queue, opens a popup that survives navigation, and leaves only when the user dismisses it or its `timeout` expires.

**A notification is never dropped, delayed or hidden**: auto-dismissal happens only through the action's `timeout`, the queue plays through in order (`_advance_queue`), a persistent notification re-opens every 60 s, and a queued popup gets no `close_timeout`. A muted schedule, a busy display or an open popup changes when and how a notification appears, never whether it does.

## Pieces

Everything below the entry points runs inside one `HAUINotificationController` per device, on that device app's worker thread.

- `HAUINotificationController` and `Notification` (`haui/controller/notification.py`): the queue, delivery, timers, queue player and HA events; one queued entry is a `NamedTuple`. `NotifyPage` (`haui/page/notify.py`) is the detail popup, `SelectPage` (`haui/page/select.py`) the list popup for several queued notifications, `NotificationBlinker` (`haui/utils/notification_blinker.py`) the shared 1 s blink timer of the indicator.
- Entry points: `NSPanelNotifyEntity` (`notify.py`, the HA `notify` entities: one normal and one persistent per device), `_handle_send_notification` (`services/panels.py`, the `nspanel_haui.send_notification` service) and the ESPHome `send_notification` script/action (`esphome/nspanel_haui/scripts_common.yaml`, `api.yaml`); `NotificationsView` (`api/status.py`) is the REST API behind the editor's notification inbox.

## Data model

`Notification` is an immutable `NamedTuple`; use its named fields.

| Field | Type | Default | Meaning |
|-------|------|---------|---------|
| `title` | `str` | — | Headline shown in the popup header and queue list |
| `message` | `str` | — | Body text; may be empty |
| `icon` | `str` | `""` | MDI icon name; empty means no icon |
| `persistent` | `bool` | `False` | Sound loops and the popup re-opens until dismissed; forces `force_show` |
| `force_show` | `bool` | `False` | Open immediately when nothing notification-related is on screen |
| `icon_color` | `int \| str \| list[int] \| None` | `None` | Icon colour in a `parse_color_value` format; `None`/`""` keeps the theme's `component_text` colour |
| `sound` | `str` | `"notification"` | Name of an ESPHome `play_sound` sound; `""` is silent (`"none"` is normalised to `""`) |
| `text_size` | `str \| int` | `"auto"` | `"auto"` or a font size 1–3 |
| `timeout` | `int \| None` | `None` | Seconds from queueing until auto-dismiss; `None`/`0` never expires |
| `image` | `str` | `""` | A still picture the popup draws in its body: an `http(s)` URL, a `/local/…` file or an uploaded `/api/nspanel_haui/image/…` address |
| `camera` | `str` | `""` | A camera entity its popup draws while it is open |
| `camera_mode` | `str` | `"live"` | How that camera is drawn: `live` streams frames while the popup is open, `still` takes one snapshot when it opens |
| `camera_quality` | `str` | `""` | A `QUALITY` preset name for that camera (`high`, `mid`, `low`); `""` uses the popup's `quality` option |
| `notif_id` | `str` | controller-generated | `uuid4().hex`; identifies the entry in events, the REST API and the list |

A notification has **at most one** picture: `image` or `camera`, never both (`add_notification()` raises `ValueError`, and `camera` must be a `camera.` entity id). `camera_mode` and `camera_quality` are settings of the camera they draw, so naming either without a `camera` is refused too (`live` and `""` are the defaults, so a script that forwards every field unconditionally passes). A picture does not widen the replacement rule — a repeat is still matched on `title` and `message`.

`notif_id` is assigned when the notification is queued, never by the caller; do not substitute `id(notification)`, since CPython reuses the identity of a freed tuple and the queue replaces entries. The hub has no severity presets — `info`/`warning`/`alert`/`critical`/`silent` live in a Home Assistant script that fills in these fields ([Actions → Preset notification script](../user/actions.md#preset-notification-script)).

## Delivery paths

All three entry points converge on `HAUINotificationController.add_notification()`; only the HA action carries the full option set. The action schema validates `icon_color` as `#rrggbb`, an RGB565 number, `[r, g, b]` or an integer string, `sound` against `SOUND_NAMES` plus `none`, `text_size` as `auto` or `1..3`, and `timeout` as `0..3600`; a call without a matching device raises `ServiceValidationError` instead of doing nothing, and a sound name outside `SOUND_NAMES` raises `ValueError` in the controller.

The action is a `vol.All(schema, _one_picture_source)`: `image` and `camera` default to `""` (no picture), so a script forwards either field unconditionally, and the wrapper refuses a call that names both, a `camera` that is not a camera entity, or a `camera_mode`/`camera_quality` without a camera — the service must not be the one call shape that lets an impossible combination through. `camera_mode` is validated against `CAMERA_MODES` and `camera_quality` against the presets in `image_stream.QUALITY`.

| Path | Options | Notes |
|------|---------|-------|
| `nspanel_haui.send_notification` action | `title`, `message`, `icon`, `persistent`, `force_show`, `icon_color`, `sound`, `text_size`, `timeout`, `image`, `camera`, `camera_mode`, `camera_quality` | Recommended; targets one device or every panel (omit `device`). The controller applies `force_show = force_show or persistent` |
| `notify.<device>` / `notify.<device>_persistent_notification` | `title`, `message` only | The persistent entity sets only `persistent`; the controller's persistent rule supplies `force_show`, the loop and the icon/sound defaults. HA's `NotifyEntity` has no attachment path, so a picture is the action's |
| ESPHome `send_notification` action | `title`, `message`, `icon`, `persistent`, `text_size`, `icon_color`, `sound` (all required by the action) | The HA action and notify entities expose the same fields as optional. Sends an `esphome.send_notification` JSON event; no force-show, no timeout and no picture (ESPHome script parameters take no defaults, so the firmware path stays text-only) |

## Queue lifecycle

Ordering rules in `add_notification()`:

1. **Replacement first.** A queued entry with the same `title` and `message` is removed first; the new entry gets a new `notif_id`, goes to the end of the queue and alerts again.
2. **Queue cap.** `MAX_QUEUE_SIZE` is 50; a full queue drops the oldest entry.
3. **Persistent means immediate.** `force_show = force_show or persistent` is applied for every path, so a persistent notification opens its popup as soon as no notification view and no question hold the display, and its re-alert timer starts, independent of the timeout.
4. **Force-show waits its turn.** `force_show` opens a popup only when no notification view is on screen and no question is waiting for an answer, so a new arrival never closes what the user is reading and never swallows a Confirm (see [`awaits_answer`](#a-question-keeps-the-display)); it opens when that view closes, and the timeout counts from queueing, not from display, so a notification can expire while it is still waiting.
5. **Normalisation first.** `icon_color` `""` becomes `None` (theme text colour) and `sound` `""`/`"none"` becomes `""` (silent); any other sound name must be in `SOUND_NAMES`.

Each accepted entry fires `NotifEvent.NOTIF_ADD`, the HA `added` event and a list refresh, then opens the popup and wakes the display when `force_show` or `persistent` applied and no notification view is on screen. Only the controller mutates the queue: `get_notifications()` returns a copy, `remove_notification()` matches by value but removes the stored instance.

### Queue player

`open_notifications()` is the tap handler for the notification indicator: it marks the queue read and opens either the single entry (`open_notification()`, the `popup_notify` page with icon, colour, title, message, text size and picture) or the list (`open_notification_list()`, `popup_select` in `full` mode).

- List items are `{"value": notif_id, "name": label}` with `label` set to `title: message` (or just the title without a message); selecting one opens its detail popup without closing the list, and the **Dismiss** button calls `remove_notification()`, with `close_on_button=True` closing the popup.
- The popup carries a `notif_id` marker; `_is_notification_view()` matches that marker, and for the list the identity of the controller's selection callback, so other users of the same pages are never treated as notification views.
- Closing a popup without dismissing keeps the notification queued and does not advance the queue: the close callback fires on any close, including navigating away, and arms the advance only when the notification is no longer queued. That advance is deferred with `run_in(..., 0)` so the navigation operation that closed the popup settles first.
- `_advance_queue()` then opens the first queued entry unless another notification view is open, and looks again every `QUEUE_RECHECK_INTERVAL` while a question still holds the display ([below](#a-question-keeps-the-display)). The shared item list is updated in place, so a new notification appears in an already-open list without switching pages, and the list closes when its last item disappears.

#### A question keeps the display

The notification popup also carries the hub's questions: an item's **Confirm action** and the firmware's TFT prompt. Both open it with `awaits_answer=True` and run the user's answer from the button callback, and a popup that replaces one swallows that answer: the Confirm never runs and the question is gone unasked. `_question_open()` reads the marker off the panel the controller displays, and a force-show notification waits while it is set. The marker is a literal `True`; anything else is no question, since holding the queue on a stray truthy value would hide a notification.

The wait is level-triggered: `_wait_for_the_display()` arms `_advance_queue` every `QUEUE_RECHECK_INTERVAL` (1 s) instead of one timer per path an answer can arrive by, so a question answered by its button, closed by its own `close_timeout` or left by a navigation all release the notification that waits behind it.

### Timers

The controller owns three timer kinds; `stop_part()` and `clear_notifications()` cancel all of them.

| Timer | Arm | Cancel | Callback |
|-------|-----|--------|----------|
| Auto-dismiss | `app.run_in(_expire, timeout)` | On removal/clear | Removes the entry; closes its own popup if that popup is showing |
| Persistent re-alert | `app.run_every(..., "now+1", 60)` | On removal/clear; self-stops when the entry is gone | Re-opens the popup unless a notification view or a question is open |
| Queue advance | `app.run_in(_advance_queue, 0)` for a closing popup, `run_in(_advance_queue, 1)` while a question holds the display | On clear | Opens the next entry |

Expiry follows the normal removal path: timers cancelled, list refreshed, `NOTIF_REMOVE` and the HA `removed` event fired. If the expired notification's own popup was open it is closed and its close callback advances the queue; an expiry never closes a different popup or the list. The re-alert loop never steals an open popup or list and may re-open a persistent notification over the idle/screensaver page.

## Presentation

`NotifyPage` renders the detail popup:

- **Icon.** `icon_color` colours it (any `parse_color_value` format); `None` or `""` uses the theme's `component_text` colour. Without an icon the icon widget is hidden and the text uses the full text area (`tTextFull`).
- **Text.** `"auto"` picks the largest font that fits the message on one page (`AUTO_FONTS` in `haui/utils/text.py` is 3, 2, 1 = 48, 32, 24 px, the same three sizes an Info panel offers per page as its **Text size**); otherwise the fonts are tried largest to smallest and the smallest is paged, and a fixed `text_size` pages at that size. Fitting uses the display fonts' real glyph widths (`fit_text`, `font_metrics.json`), so the display never re-wraps and text is never truncated.
- **Text boxes.** `_TEXT_BOXES` in `haui/page/notify.py` holds the `tText` and `tTextFull` geometry per orientation (width, height, border, `txt_maxl`) and must match the HMIs; `tests/test_page_notify.py` checks it against the exported layouts.
- **Picture.** A notification with `image` or `camera` puts the picture where its text would go: `PICTURE_RECT` holds the same two widgets' rectangles per orientation, chosen by `body_widget()` — the one rule the page and a card both read, so they cannot drift. The picture is not part of the render's widget commands (a Nextion has no image buffer): the page hands the rectangle to the hub, which draws a program of `fill` rectangles into it, exactly as the camera page, the media sleeve and the info page do.
  - No picture on the display yet: the message — and, in a notification that sets none, nothing at all — is written first, then the render hands the rectangle over: `app.start_camera_page_stream()` for a live camera, `app.request_camera_picture()` for a camera `still` or `app.request_picture()` for a still image. The order matters: a widget write repaints its rectangle, so the first fill has to land after the text. A popup without a message hides the body widget instead of naming the picture or its camera, because a picture area carries no text of its own.
  - Picture up: nothing writes into the body any more. A re-render calls `app.repaint_camera_page_frame()`, and the stream paints the rectangle whole again; a still — a picture's address or a camera snapshot — is asked for again only when a fresh popup (`start_panel`) replaces it.
  - `app.camera_page_frame()` non-empty means a card render supplied a frame: the page replays it instead of starting a stream (`_RenderApp.start_camera_page_stream` is a no-op, and `repaint_camera_page_frame` draws the frame the render was given). A camera `still` replays the same frame through `_RenderApp.request_camera_picture`.
  - On the first frame (`on_first_frame`) or a still's `on_done`, the body widget is hidden **before** the fills are drawn, and the counter and next-page button go with it: a picture has no pages.
  - Firmware that cannot draw (`firmware_supports_draw_runs`, from the device state's `yaml_version`) logs one warning and keeps the message, the way the info page and the media sleeve do.
  - The stream is the app's one stream, owned by the page instance (`CameraStream._page`), so a popup replaces a running camera page's stream and `_stop_panel()` gives the rectangle back **before** the close callback opens the next popup. A `still` camera owns no stream, so it gives nothing back and closes without cutting another page's stream.
  - The quality is the notification's `camera_quality` when it names one, else the popup's `quality` option (default `mid`); `NotifyPage.quality()` is the one place that resolves it, and a card plans the same snapshot at the same quality (`panel_cards._async_camera_frame`). A still is a whole paint at the finest cell the still budget (`STILL_PASS_RUNS`) holds, plus the preset's own refinement to `detail_cell` in the same program — a popup has no later frame to sharpen it, and without that a busy picture at `high` and at `mid` were the same program.
- **Paging and buttons.** Long messages are split into static pages; the title shows a `(page/total)` counter and the inner-right header button advances manually, disappearing on the last page. `btn_left`/`btn_right` are shown only when set, with optional colours; the outer-right header slot keeps the normal close action, the only dismissal for buttonless popups.
- **Lifetime.** The queue and its timers own a queued popup's lifetime. `NotifyPage.suspends_auto_page()` returns `True`, so the automatic page switch waits while a notification is on screen. The popup page also serves non-queued notices (entity unavailable, update notices, timer finished): they bypass the queue, may use `close_timeout`, and have no `notif_id`, so the controller does not treat them as notification views — a notice marked `awaits_answer` still keeps a notification from taking its popup ([A question keeps the display](#a-question-keeps-the-display)).

### Sounds and waking

`HAUIDevice.process_event()` reacts to the controller's internal events:

- `NOTIF_ADD` plays `notification.sound` when it is non-empty, but only with the device setting `sound_on_notification` on (default `False`); a silent notification plays nothing.
- With `sound_on_notification` on, a persistent notification starts the repeating loop at `persistent_sound_interval` seconds (default 5). Each round plays the sound of the **first queued audible persistent notification** in queue order: a silent persistent entry neither mutes the loop nor blocks a later audible one, and the loop stops when no audible persistent notification remains.
- `NOTIF_REMOVE` and `NOTIF_CLEAR` stop the loop when no persistent notification remains.

`force_show` and the persistent re-alert call `device.wake_for_notification()`, which resets the firmware inactivity timer unless the schedule mutes sounds; the popup opens even when the display stays dark (seen on the next touch), and an open notification popup does not hold the display awake, so it still dims and turns off on its normal timers. Sounds are muted while the active entry of the device's `schedule` setting has `sound` off (`HAUIDevice._sounds_muted()`): that gates `HAUIDevice.play_sound()` (every hub sound: startup, notification, persistent loop, timer alerts) and `wake_for_notification()`, and never drops, delays or hides a notification.

### Notification indicator

Pages do not own a blink timer: they register a renderer with the shared `NotificationBlinker` hosted on the controller.

```python
self.app.controller["notification"].set_blinker_callback(self._refresh_notif)  # start_panel()
self.app.controller["notification"].blinker.refresh()                          # render_panel()
self.app.controller["notification"].clear_blinker_callback()                   # _stop_panel()
```

`_refresh_notif` checks `blinker.new_notifications` and draws the bell or header button accordingly. The blinker ticks once per second while unread, skips ticks while the display is not visible, and stops on `mark_read()` (opening the queue or emptying it) or `NOTIF_CLEAR`; `NOTIF_ADD` sets the unread flag and `NOTIF_REMOVE` refreshes without clearing it.

## Events and surfaces

- **Internal bus.** `NotifEvent.NOTIF_ADD`, `NOTIF_REMOVE` and `NOTIF_CLEAR` go through `app.callback_event()`; controllers, the device and the blinker react to them.
- **HA event.** `nspanel_haui.notification` with `device`, `id`, `state` (`added`/`removed`), `title`, `message`, `icon`, `icon_color`, `sound`, `persistent`, `force_show`, `timeout`, `image`, `camera`, `camera_mode` and `camera_quality`. Fired for queueing, dismissal, expiry, replacement, clearing (one `removed` per entry) and when a full queue drops the oldest.
- **REST API** (`NotificationsView`, admin only): `GET /api/nspanel_haui/notifications/{entry_id}` returns the queue of one device or of the whole entry (with `image`/`camera` and its `camera_mode`/`camera_quality`, so the inbox can name the picture); `DELETE ...?device=<name>&id=<notif_id>` dismisses one entry. Both go through the app's worker.
- **Editor inbox.** `frontend/store/store.js` subscribes to the HA event for live updates, loads the initial queue over REST and dismisses through the same endpoint; the titlebar's notification centre renders that queue.
- **Preview.** `callback_event()` publishes a `notifications` preview state, so the sandbox preview mirrors the queue.

## Sending from your own code

From hub or page code, call the controller directly; do not publish ESPHome actions for hub-side notifications, since that path lacks force-show and timeout.

```python
notification = self.app.controller["notification"].add_notification(
    title="Doorbell", message="Someone is at the front door",
    icon="mdi:doorbell", icon_color="#4aa5ee", sound="alert", persistent=True, timeout=120,
)
notification.notif_id  # stable id for later removal
```

For a one-shot popup that must not enter the queue, use the navigation controller and the public popup parameters instead ([Popup parameters](hub.md#popup-parameters)):

```python
self.app.controller["navigation"].open_panel(
    PopupPanelKey.POPUP_NOTIFY, title="Heads up",
    notification="This popup is not queued.", icon="mdi:information", close_timeout=10,
)
```

Queued popups go through the notification controller, and only the controller sets `notif_id` on a `popup_notify` panel. Controller methods and timer callbacks run on the app's worker thread; HA callers enter through `app.dispatch()` (as the service and notify entities do) or `await app.async_run_on_worker()`.

## Tests

`tests/test_notification.py` (queue, replacement, force-show, queue player, timers, persistent alerts, sound and waking, muted schedule entries, events), `tests/test_notification_blinker.py` (blink lifecycle), `tests/test_notify_entity.py` (notify entities) and `tests/test_page_notify.py` (text fitting, paging, popup rendering and the picture the popup hands to the hub).

