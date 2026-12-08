---
title: Actions
description: The actions, entities and events Home Assistant automations use
---

# Actions

NSPanel HAUI adds actions to Home Assistant, so automations and scripts can control the panel. Try
them under **Developer Tools → Actions** (older Home Assistant versions call them services).

| Action | What it does |
|--------|--------------|
| [`nspanel_haui.send_notification`](#nspanel_hauisend_notification) | Show a notification |
| [`nspanel_haui.open_panel`](#nspanel_hauiopen_panel) | Open a panel |
| [`nspanel_haui.close_panel`](#nspanel_hauiclose_panel) | Close the current panel |
| [`nspanel_haui.wakeup`](#nspanel_hauiwakeup) | Wake the display |
| [`nspanel_haui.idle`](#nspanel_hauiidle) | Open the idle page |
| [`nspanel_haui.reset_last_interaction`](#nspanel_hauireset_last_interaction) | Keep the display awake |
| [`nspanel_haui.show_image`](#nspanel_hauishow_image) | Draw an image on the panel |
| [`nspanel_haui.clear_image`](#nspanel_hauiclear_image) | Paint an image's rectangle away |
| [`nspanel_haui.start_camera_stream`](#nspanel_hauistart_camera_stream) | Keep a camera on the panel |
| [`nspanel_haui.stop_camera_stream`](#nspanel_hauistop_camera_stream) | End that stream |
| [`nspanel_haui.update_tft`](#nspanel_hauiupdate_tft) | Install a display file (TFT) |
| [`nspanel_haui.update_firmware`](#nspanel_hauiupdate_firmware) | Install firmware |

The integration also provides [notify entities](#notify-platform-standard-notifysend_message), [update
entities](#haui-firmware-update-entity) and [events](#ha-events-automation-triggers).

**The `device` field:** for navigation and notifications it is optional, and without it the action
applies to all panels. For `update_tft` and `update_firmware` it is required, so an install never
starts on every panel by accident. Choose the panel in the action's **Device** selector; in YAML it is
the device ID of the panel's NSPanel HAUI device or of its ESPHome device. A device that is not a
running panel fails with an error.

## Navigation & Display Control

The five actions below take only the optional `device`.

### `nspanel_haui.open_panel`

Opens a panel by its **key**, the name shown in the panel editor. A locked panel still asks for its PIN.

| Field | Required | Default | Description |
|-------|----------|---------|-------------|
| `panel` | yes | — | Key of the panel to open, for example `alarm` or `grid_2` |
| `wakeup` | no | `false` | Wake the display before opening the panel |

```yaml
action: nspanel_haui.open_panel
data:
  device: "abc123..."
  panel: alarm
  wakeup: true
```

### `nspanel_haui.close_panel`

Closes the current panel and goes back to the previous one, or to the home panel when there is none.

### `nspanel_haui.wakeup`

Wakes the display. If the idle page is shown, it is left and the previous panel (or the home panel, see
[return panel after wakeup](editor/device.md#home-idle)) is shown again.

### `nspanel_haui.idle`

Opens the idle page right away, as if the page timeout had passed. Without an idle panel the call does
nothing. It does not turn the display off; that still follows the display-off timeout.

### `nspanel_haui.reset_last_interaction`

Restarts the panel's inactivity timer, as if someone had just touched it — use it to keep the display
awake.

| Field | Required | Default | Description |
|-------|----------|---------|-------------|
| `offset` | no | `0` | Extra seconds to stay awake |

## Images on the panel

The panel can show an image that is not part of a panel: a logo, a QR code, a weather radar, a small
photo. It is drawn **over the page that is currently shown** — not a panel of its own, and not stored
on the panel.

### `nspanel_haui.show_image`

| Field | Required | Default | Description |
|-------|----------|---------|-------------|
| `url` | one of the two | — | The http(s) address of the image: PNG, JPEG, GIF, BMP or WebP, up to 4 MiB |
| `path` | one of the two | — | The image as a file in the `www` folder of your configuration, for example `logo.png` for `www/logo.png` |
| `x`, `y` | yes | — | Left and top edge of the rectangle, in display pixels |
| `w`, `h` | yes | — | Width and height of the rectangle, in display pixels |
| `progressive` | no | `true` | Draw it in passes — 16-pixel blocks, then 8, then 4, then the picture — so it appears at once and sharpens; the passes use only what `quality` leaves over |
| `quality` | no | `300` | How many rectangles the whole draw may use, 60–12000; more is sharper and slower |

```yaml
action: nspanel_haui.show_image
data:
  device: "abc123..."
  url: "https://example.com/logo.png"
  x: 20
  y: 60
  w: 120
  h: 120
```

Give exactly one of `url` and `path`. `path` needs no web server: put the file in the `www` folder of
your configuration folder and name it relative to that folder — the same file Home Assistant publishes
at `/local/logo.png`. A `www/` prefix is accepted, and anything pointing outside the folder is refused.

### `nspanel_haui.clear_image`

Paints an image's rectangle back to the page's background colour, with the same `x`, `y`, `w` and `h`.

### What the image looks like

- **The rectangle is painted entirely.** One rectangle covers the whole area in the picture's own most
  common colour and only the blocks that differ follow, so an older image, a widget or a picture
  background cannot show through — and the area the picture does not fill is painted in that colour
  too, which is why a fitted image looks like one card.
- **It is rebuilt from rectangles, not pixels**, in the display's own 65 536 colours: a logo, an icon,
  a QR code or a chart comes out crisp, a photo as a coarse mosaic. One rectangle is one instruction,
  so `quality` trades time for detail: the hub plans 2 ms per rectangle (`60` about 0.12 s, `300` about
  0.6 s, `12000` about 24 s) and the panel streams faster than that plan, so a draw usually finishes
  sooner and the log prints what it took. The grid never gets finer than one display pixel, so a
  rectangle of a few hundred pixels is drawn at the screen's own resolution while the same budget over
  the whole page gives a coarse mosaic — a whole 480x320 page is 153 600 rectangles — which is what a
  page background picture is for.
- **`progressive` shows something at once and costs the picture nothing**: each step is half the size
  of the one before, and the layers may only use the rectangles the picture's own plan left over.
  `progressive: false` draws the finest picture the budget buys and nothing else. A media player's
  cover art and an [info panel's picture](panels/tools.md#info) arrive in the same passes.
- **A long image arrives in bands**: the hub sends the rectangles in slices the panel can hold and
  sends the next as each finishes. A page change in the middle stops it after the band on its way.
- **It disappears on the next page change** — opening a panel, going to the idle page, a notification.
  A re-render of the same page only repaints the widgets it touches, so the image stays everywhere
  else; call the action again if it should stay.
- **`clear_image` only paints a flat colour.** On a page whose background is a picture (Clock,
  ClockTwo, Weather) the rectangle stays a visible block; change the page instead.
- **It needs firmware 0.5.9 or later** — the panel's firmware draws the program the hub prepares with its
  `draw_runs` action — and is refused during a display update. On older firmware the action fails with
  the version it needs instead of silently drawing nothing, and a detailed image on old firmware may
  lose single rectangles: the hub re-sends it once and warns in the log.

## A camera on the panel

`nspanel_haui.start_camera_stream` keeps a camera's picture on the panel: it takes a snapshot a few
times a second, works out which parts changed and draws only those. A still scene costs nothing and one
person walking across a room costs a handful of rectangles per frame. It is a picture, not video —
the display has no framebuffer and no refresh control.

### `nspanel_haui.start_camera_stream`

Keeps a camera's picture on the page that is showing: a snapshot every interval, and only the blocks
that changed. The [Camera panel](panels/entities.md#camera) does the same from the editor, so use this
when the camera belongs to an automation rather than to a page.

| Field | Required | Default | Description |
|-------|----------|---------|-------------|
| `camera` | yes | — | The camera entity to draw |
| `x`, `y` | no | `0` | Top-left corner of the rectangle, in display pixels |
| `w`, `h` | yes | — | Size of the rectangle, in display pixels |
| `quality` | no | `mid` | `high`, `mid` or `low`: how sharp the picture is and how often it tries for a new one |

| Quality | Drawn in | Tries for | Best for |
|---------|----------|-----------|----------|
| `high` | 1-pixel blocks, or a block or two coarser when the frame is busy | 1 frame a second | a still camera, the most detail the display draws |
| `mid` | 3-pixel blocks | 3 frames a second | the default: a recognisable picture that keeps up |
| `low` | 6-pixel blocks | 6 frames a second | a large picture, or a camera that pans |

```yaml
action: nspanel_haui.start_camera_stream
data:
  device: "abc123..."
  camera: camera.front_door
  x: 0
  y: 40
  w: 240
  h: 160
  quality: mid
```

Quality sets what the picture is drawn at and how often a frame arrives. `high` draws one display pixel
per block, `mid` 3-pixel blocks and `low` 6, and the picture keeps one block size from edge to edge: a
frame too busy for the time a picture may take is drawn whole a block or two coarser. The panel paints
about 650 blocks a second, and every pass after the picture is bounded by the frame's own slot — a
second at `high`, a third of one at `mid` — so a frame that does not fit is finished over the passes
after it, and a moving picture is never more than a pass behind. The coarse-to-fine startup layers add
up to about a second. The 3x snapshot request gives each display pixel source pixels to average, and the
fills use the panel's RGB565 colour rather than every RGB888 source shade.

### `nspanel_haui.stop_camera_stream`

Stops the stream; the last frame stays on the screen until something paints over it or the page
changes. It takes only `device`, and without one it stops the stream on every panel.

### What to expect

- **A still scene is free, and a moving one costs its edges.** Only blocks that changed by more than a
  small tolerance are sent, the picture is never redrawn on a timer, and a slow drift is corrected
  block by block.
- **A grainy camera looks calm.** A block carries the average of the pixels under it, and the frame the
  camera is asked for is three times the area, so sensor grain is averaged away before it reaches the
  panel instead of being drawn as stripes.
- **A redraw does not flash.** When the picture is painted whole — the first frame, a repair after
  something drew over the area, or the extra pass `high` adds to a still picture — the panel gets the
  picture's own blocks, with no background fill in front of them, so the area is never wiped to one
  colour for a moment.
- **`high` ends a still picture at 2-pixel blocks.** A photograph at `high` is painted in 3-pixel
  blocks first, because 2-pixel blocks of it would take 21 seconds before anything showed; once the
  scene is calm it gets those 2-pixel blocks in one more pass, 13 700 fills and about 21 s of drawing. A
  scene that keeps moving never pays for it, and a smooth one is painted at 1-pixel blocks from the
  start.
- **A big change is one bounded pass, then the rest.** A light switching on or a night-mode change is
  drawn in the blocks a viewer notices first, and the rest of that frame follows in the next passes —
  the panel is never held by one long program, and the picture never changes its block size while it
  moves.
- **A frame is dropped, not queued.** The next frame is prepared while the panel paints this one, and a
  display that is still busy is looked at again a tenth of a second later instead of a whole frame
  later.
- **The numbers are in the editor.** While it runs, the device's **Diagnostics** card shows the frames
  a second it really manages against the `quality` you chose, what a frame costs, and whether the
  picture is drawn coarser than that quality asks.
- **It needs firmware 0.5.9 or later**, and one stream per panel: starting a second replaces the first.
- **It survives a bad camera and a dark panel.** A snapshot that does not arrive is one frame the panel
  did not get; after five misses in a row the stream reports once and keeps trying every 30 seconds. A
  display that switches itself off idles instead, and paints the area whole again when it comes back.
- **It ends on its own** after a page change, a TFT install, or when its panel is removed — start it
  again from the new page, or from an automation triggered by `nspanel_haui.page_changed`.

```yaml
# Draw the doorbell while it rings, and stop a minute later.
automation:
  - alias: Show the doorbell on the panel
    triggers:
      - trigger: state
        entity_id: binary_sensor.doorbell
        to: "on"
    actions:
      - action: nspanel_haui.start_camera_stream
        data:
          device: "abc123..."
          camera: camera.front_door
          x: 0
          y: 40
          w: 240
          h: 160
          quality: mid
      - delay: "00:01:00"
      - action: nspanel_haui.stop_camera_stream
        data:
          device: "abc123..."
```

## Notifications

| Way | Options |
|-----|---------|
| `nspanel_haui.send_notification` action | All options |
| `notify.<device>` entities | Title and message only |
| ESPHome `send_notification` action | No `force_show` and no timeout; a notification that is not persistent only shows when the indicator is tapped |

### `nspanel_haui.send_notification`

| Field | Required | Default | Description |
|-------|----------|---------|-------------|
| `title` | yes | — | The headline |
| `message` | no | `""` | The text. `\n` starts a new line. |
| `icon` | no | `""` | An icon, for example `mdi:bell`. Without one, no icon is shown and the text uses the full width. |
| `icon_color` | no | `""` | `#rrggbb`, an RGB565 number, `[r, g, b]` or an integer string. Empty uses the theme's text colour. |
| `sound` | no | `none` | `startup`, `tone`, `tone_up`, `tone_down`, `seq_up`, `seq_down`, `notification`, `alert`, `alert_fast`, `elise`, or `none` for silence. A notification that names no sound is silent. |
| `persistent` | no | `false` | Opens immediately, repeats its sound and opens again about every 60 seconds until dismissed; without a `sound` it stays silent and only re-opens |
| `force_show` | no | `false` | Opens the notification immediately; if another one is open, it waits until that one is dismissed |
| `text_size` | no | `auto` | `auto` uses the largest font that fits the message on one page. `1`–`3` sets a font size; text that does not fit is split into pages. |
| `timeout` | no | none | Removes the notification after this many seconds (1–3600), counted from the moment it is sent, even if nobody has seen it. Without a timeout, or with `0`, it stays until dismissed. |
| `image` | no | `""` | A picture instead of the message: an `http(s)` URL, a file in Home Assistant's `www` folder (`/local/…`) or an uploaded picture. See [Pictures in a notification](#pictures-in-a-notification). |
| `camera` | no | `""` | A camera shown in the popup while it is open, for example `camera.front_door`. See [Pictures in a notification](#pictures-in-a-notification). |
| `camera_mode` | no | `live` | `live` streams the camera while the popup is open; `still` takes one snapshot when the popup opens, so the camera is not held by a popup being read. |
| `camera_quality` | no | `""` | `high`, `mid` or `low` for this notification's camera: how fine the picture is, and for a live camera how often a frame arrives. Empty uses the popup's **Picture quality** option. |

```yaml
action: nspanel_haui.send_notification
data:
  device: "abc123..."
  title: Doorbell
  message: Someone is at the front door
  icon: mdi:bell
  icon_color: "#f69d31"
  sound: alert
```

#### Pictures in a notification

A notification can carry **one** picture: a still `image` or a `camera`. Give one or the other, not
both; an empty field means none, so a script can pass either one unconditionally.

The doorbell is the usual case: the bell opens the camera over whatever the panel is showing, and the
notification's `timeout` closes it again.

```yaml
# Show who is at the door while the bell rings.
automation:
  - alias: Show the doorbell on the panel
    triggers:
      - trigger: state
        entity_id: binary_sensor.doorbell
        to: "on"
    actions:
      - action: nspanel_haui.send_notification
        data:
          device: "abc123..."
          title: Doorbell
          message: Someone is at the front door
          icon: mdi:doorbell
          camera: camera.front_door
          camera_mode: still
          camera_quality: high
          sound: alert
          force_show: true
          timeout: 30
```

- The picture takes the popup's body area: beside the icon when the notification sets one, over the
  wider area when it does not. Title, buttons and **Dismiss** are untouched, and a picture has no
  pages — a long message is not paged while the picture is shown.
- The message is drawn until the picture is on the display, then replaced by it. A notification
  without a message shows an empty body: the picture's name and the camera's are not written there.
- **`camera_mode: live`** (the default) streams while its popup is open and stops when the popup
  closes, expires or you navigate away; a persistent notification re-opens every 60 seconds, so its
  picture starts fresh each time. **`camera_mode: still`** takes one snapshot when the popup opens
  and keeps it: nothing is fetched while it is read, and a persistent notification snapshots again
  each time it re-opens.
- **`camera_quality`** picks that picture's quality: `high`, `mid` or `low`, the same three presets
  the Camera panel offers. Empty uses the notification popup's **Picture quality** option in the
  editor ([notifications](editor/device.md)), which defaults to **Medium** — so one doorbell can be
  drawn fine while the popup's own setting stays coarse for the rest. A `still` is painted once, so
  `high` draws the finest picture that one paint can hold and then sharpens it the way a live camera
  settles: always finer than `mid`.
- The picture is painted by the panel's own draw program, so the firmware must be new enough to draw
  one. On an older firmware the message stays and the panel's log says why.
- A card render of the popup draws a still: a still `image` shows its picture's name (a card has
  nothing to fetch), and a `camera` popup a snapshot the hub plans for it. Live mode replays what the
  panel itself painted, camera frames included.

To paint a camera into a rectangle of the current page without a popup, use
[`start_camera_stream`](#a-camera-on-the-panel) instead.

#### On the panel

- A new notification goes into a queue of up to 50, and the notification indicator starts to blink: the
  bell on the Clock, ClockTwo and Weather panels, or the notifications button in other headers. When
  the queue is full, the oldest one is dropped.
- A notification sent with `force_show` or `persistent` opens right away and wakes the display, except
  during a [schedule](editor/device.md#schedule) entry with sound off.
- A notification with the same title and message as a queued one replaces it: its sound plays again
  and it moves to the end of the queue.
- **Tap the indicator** to open the notification, or a list when several are waiting; opening them
  stops the blinking. **Dismiss** removes it from the queue, closing the popup without dismissing keeps
  it, and the next waiting one opens in its place.
- While a notification is open the idle page waits, but the display still dims and turns off on its
  timers; the next touch wakes it with the notification still showing. Opened over the idle page,
  closing them returns to the idle page.
- **Sounds are off by default**, twice over: a notification from `nspanel_haui.send_notification` plays
  nothing unless it names a `sound`, and even that plays only with the device's **Sound on
  notification** setting on ([sounds](editor/device.md#sounds)). A persistent notification repeats its
  sound every **Persistent sound interval** seconds and also opens over the idle page; a `timeout` ends
  it too. The two notify entities are the exception: a `notify.send_message` call cannot name a sound,
  so they play `notification` — see [Notify Platform](#notify-platform-standard-notifysend_message).

#### Preset notification script

This script gives you ready-made notification types, so an automation can say `type: warning`. Create
it as a script in Home Assistant, for example with the alias **NSPanel Notify**, and call
`script.nspanel_notify`.

| `type` | `icon_color` | `sound` | `persistent` | `force_show` |
|--------|--------------|---------|--------------|--------------|
| `info` | theme text colour | `notification` | no | no |
| `warning` | `#f69d31` | `notification` | no | no |
| `alert` | `#4aa5ee` | `alert` | no | yes |
| `critical` | `#4aa5ee` | `alert` | yes | yes |
| `silent` | theme text colour | `none` | no | no |

The script, ready to paste as a script in Home Assistant:
[`nspanel_notify.yaml`](../assets/nspanel_notify.yaml). It takes the same fields as the action, including
`image`, `camera`, `camera_mode` and `camera_quality`.

The two colours are the accent colors of the built-in dark theme. With a custom theme, call
`nspanel_haui.send_notification` directly and pass your own `icon_color`.

Expose the script to a conversation agent and a voice assistant can show messages on a panel. If you
prefer friendly names over a device picker, wrap it in a second script that maps them:

```yaml
variables:
  nspanel_devices:
    salon: "0123abcd..."   # device-registry ID of the panel (HAUI or ESPHome device)
    bedroom: "4567efgh..."
sequence:
  - action: script.nspanel_notify
    data:
      device: "{{ nspanel_devices.get(device | default('salon', true) | lower, nspanel_devices.salon) }}"
      title: "{{ title }}"
      message: "{{ message | default('') }}"
      type: "{{ type | default('info') }}"
```

### Notify Platform (standard `notify.send_message`)

Every panel also has two notify entities, usable with Home Assistant's standard `notify.send_message`
action.

| Entity | Behaviour |
|--------|-----------|
| `notify.<device_name>` | A normal notification. It waits until the notification indicator is tapped, and plays the `notification` sound (a notify call carries no sound of its own). |
| `notify.<device_name>_persistent_notification` | A persistent notification. It opens immediately and repeats its `notification` sound until dismissed. |

```yaml
action: notify.send_message
data:
  title: Motion detected
  message: Front porch
target:
  entity_id: notify.nspanel_kitchen
```

These entities take only a title and a message; without a title, "Home Assistant" is used. They play
the `notification` sound, because the notify action has no sound field. For an icon, a colour, another
sound, `force_show`, a timeout or a picture, use `nspanel_haui.send_notification`.

## Display Updates

Updates normally run on their own, see [Updating](update.md). These actions and entities are for
automations and for installing a specific version.

### `nspanel_haui.update_tft`

Installs a display file on one panel: the one the firmware needs, or the file at `url`.

| Field | Required | Description |
|-------|----------|-------------|
| `device` | yes | The panel whose display is updated |
| `version` | no | The TFT version the firmware needs. Cannot be combined with `url`. |
| `url` | no | The http(s) address of a `.tft` file to install instead, for example your own build. Cannot be combined with `version`. |

```yaml
action: nspanel_haui.update_tft
data:
  device: "abc123..."
  url: "http://homeassistant.local:8123/local/nspanel/nspanel_haui.tft"
```

- **It answers.** The action returns the update state — `started` until the panel answers, then
  `installing`, `error`, … — so an automation can branch on it with `response_variable: result`.
- **A refusal fails the call.** Nothing matches the device, updates are off, an install is already
  running or the panel cannot be reached: the action raises with the hub's reason.
- **The URL is checked first**: a non-http(s) address, a `404`/`5xx` answer, a file larger than the
  display can hold or a server that ignores range requests is refused before the panel is asked to
  download. If Home Assistant itself cannot reach the address, the install still starts.
- **Progress** goes from *checking* to *installing* to *done*, or to *error* with the reason, in the
  **Updates** sidebar, **Diagnostics** and on the **HAUI Display** entity. A firmware that reports
  its own upload events shows a failed upload within seconds, instead of after the 20-minute timeout.
- **A file from a URL stays** until the firmware version changes or Home Assistant restarts. It has no
  version the hub can check: the install counts as done when the panel restarts after the upload, and
  an upload without a restart is reported as failed
  ([troubleshooting](troubleshooting.md#tft-install-fails-with-the-panel-did-not-reboot-after-the-upload)).
- A TFT that does not match the firmware may lack pages the firmware uses.

### `nspanel_haui.update_firmware`

Installs firmware on one panel: the offered update, another release, or the file at `url`.

| Field | Required | Description |
|-------|----------|-------------|
| `device` | yes | The panel whose firmware is installed |
| `version` | no | A release to install instead of the offered update, for example `0.4.2`. Older releases work too. Cannot be combined with `url`. |
| `url` | no | The http(s) address of a firmware OTA file (`firmware.ota.bin` or `nspanel_haui_ota.bin`). Cannot be combined with `version`. |

- Without `version` and `url` the offered update is installed, like **Install** on the **HAUI
  Firmware** entity. Releases can be installed from v0.4.2 on; older ones need the ESPHome dashboard or
  a cable.
- A file from a URL is checked first: a factory image or a file that is too large is refused, and the
  panel must be able to reach the address too. The panel needs firmware 0.4.3 or later to install
  firmware this way.
- **Automatic firmware updates pause** after you install a release or a file from a URL, so the hub
  does not put the latest release back. The pause ends when Home Assistant restarts or you install the
  offered update.
- **Custom firmware stays custom**: a panel built from your own YAML is never offered the universal
  release firmware. Install your own builds with `url`. See [other ways to
  update](update.md#other-ways-to-update).
- **Going back a release?** The display file is not downgraded on its own; install the matching TFT
  with `nspanel_haui.update_tft` and `version`.

### HAUI Firmware update entity

Every panel has an `update.<device>_haui_firmware` entity: the installed version is the firmware on the
panel, the latest is that of the latest release or of the manifest you configured, and **Install** does
the same as `nspanel_haui.update_firmware` — the panel downloads it, installs it and restarts, and the
entity shows *installing* until it is back. An install that does not finish within ten minutes, or that
ends on the old version, is shown as an error in the **Updates** sidebar and on the entity.

The ESPHome integration may add its own **Firmware** update entity to the device (disabled by default).
It belongs to the ESPHome dashboard and has nothing to do with the updates described here.

### HAUI Display update entity

Every panel has an `update.<device>_haui_display` entity on the same device page: the installed version
is the TFT the display reports (unknown until it has reported one), the latest is the TFT the firmware
needs, and **Install** does the same as `nspanel_haui.update_tft`. The entity shows *installing* until
the display reports the new version.

```yaml
action: update.install
target:
  entity_id: update.nspanel_kitchen_haui_display
```

### TFT Display Upload

Always install a TFT through the integration: with the **HAUI Display** entity, with
`nspanel_haui.update_tft`, or in the editor with **Install** beside **Display (TFT)**. All three follow
the install and report failures.

The firmware's own `esphome.<device>_upload_tft_url` action still uploads a file, but only the ESPHome
log shows how it ended — prefer `update_tft` with `url`, which checks the address, tracks the install
and reports the panel's failure. **From local file** in the **Updates** sidebar takes the same path.

## Current Page Sensor

The firmware has two sensors for the page that is shown, both disabled by default:
`sensor.<device_name>_current_page` and `sensor.<device_name>_current_page_number`. See
[ESPHome → Page](../develop/esphome.md#page). To react to the *panel* that is shown — its key, type and
title — use the `nspanel_haui.page_changed` event instead.

## HA Events (automation triggers)

The integration fires events on the Home Assistant event bus, so automations can react to what happens
on the panel. Every event has the panel's name in `device`.

| Event | When | Data |
|-------|------|------|
| `nspanel_haui.page_changed` | A panel is opened or closed | `device`, `action` (`opened` / `closed`), `panel` (key), `type`, `title`, `page` |
| `nspanel_haui.notification` | A notification is added or removed | `device`, `id`, `state` (`added` / `removed`), `title`, `message`, `icon`, `icon_color`, `sound`, `persistent`, `force_show`, `timeout` |
| `nspanel_haui.connection_changed` | The panel connects or disconnects; a reboot fires `connected: false` and then `true` | `device`, `connected` |
| `nspanel_haui.display_update_changed` | The display version or the state of a display update changes | `device`, `connected`, `enabled`, `installed_version`, `latest_version`, `state` (`idle` / `checking` / `installing` / `done` / `error`), `update_reason`, `last_error` |
| `nspanel_haui.firmware_update_changed` | The firmware version or the state of a firmware update changes | `device`, `connected`, `enabled`, `installed_version`, `latest_version`, `installing`, `reason`, `last_error` |

- `nspanel_haui.notification`: a notification is *removed* when it is dismissed, expires, is replaced,
  is cleared or drops out of a full queue. A notification that replaces a waiting one gets a new `id`.
  `icon_color` is `null` for the theme's text colour, `sound` is `""` when silent, `timeout` is in
  seconds or `null`. `force_show` is `true` for every persistent notification.
- `latest_version` of a firmware update is `null` when no firmware can be offered; `reason` and
  `update_reason` say why nothing is offered.

```yaml
trigger:
  - platform: event
    event_type: nspanel_haui.notification
    event_data:
      state: added
    variables:
      notif_title: "{{ trigger.event.data.title }}"
      notif_device: "{{ trigger.event.data.device }}"
```
