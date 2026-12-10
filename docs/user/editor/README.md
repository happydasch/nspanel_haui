---
title: The Editor
description: Where every setting lives, and what the live preview can do
---

# The Editor

NSPanel HAUI is configured in an editor inside Home Assistant; there is no YAML. Administrators
find it in the Home Assistant sidebar. It manages three things:

1. **[Device settings](device.md)** — language, display model, brightness, buttons, sounds, schedule.
2. **[Panels](panels.md)** — the screens the panel shows, their navigation and their roles.
3. **[Items](items.md)** — the entities and controls on a panel, and how they look.

## Open the editor

1. Open **NSPanel HAUI** in the Home Assistant sidebar. Only administrators see it.
2. Select a device on the dashboard.
3. A device opens on its **Device** view; a device without panels opens on **Panels**.

The highlighted action card holds the next actions: **Add panel** and the **Settings** cog beside its
title. Above the **Connection** and **Diagnostics** cards, one row of tools — **Themes**, **Logs**,
**Updates** and **Backups** — opens their sidebars; on a narrow window the row shows the icons alone,
and hovering one names what it opens. If the editor stays on its loading screen, see
[Troubleshooting](../troubleshooting.md#editor-loading-problems).

## Dashboard

The dashboard lists every device as a card and as a row of the **Device inventory**. A selected
device scopes **Latest events** and **Logs**; with none selected, both list every device.

Under those two cards, **Today** draws the fleet's schedule: one 24-hour rail per device with a
window wherever a schedule entry applies, tinted by what it does — **Screen off**, **Dimmed**,
**Brightness** or, for an entry that only changes the sound, **Silent** — and a marker on the day's
moment. Sun boundaries carry a sun mark, so a rail that moves with the season is recognisable, and a
device without entries reads **Device settings** all day. The header ends with the next boundary
across the fleet and what it does, and the footer carries the legend; a device whose schedule could
not be read (it is disabled or not running) shows **Unknown** instead of a guessed rail. Each row
ends with the pencil that opens that device's settings on their **Screen** group, where its entries
are ([Schedule](device.md#schedule)): the sidebar opens over the dashboard, so editing a schedule
never takes you off it.

### Adding a device

The editor searches Home Assistant's ESPHome integration and lists new panels under **Discovered
Devices** (**Add** or **Add All**). It only reads ESPHome devices; it does not scan the network.
Reload the editor or use **Scan for devices** to search again.

### Device cards and inventory

A row shows the firmware version, the display (TFT) version, the IP address and an **Update** badge
when one is available. Values the panel has not reported show **Unknown**.

- **Select** a row outside its name and buttons to scope the log lists to it; the card's screen still
  opens the device. **Reorder** by dragging the grip.
- **More** holds **View**, **Panels**, **Logs**, **Disable** / **Enable** and **Remove**. A disabled
  device keeps its settings and last render but is not served; updates need an enabled, connected
  device. **Remove** deletes the device with its settings and panels.
- **Install updates** starts a rollout for every device with an offered update; see
  [Updating](../update.md).

## Device view

The device view holds the panel's screen beside the **Connection**, **Diagnostics** and **Backups**
cards.

### Connection

Four tiles: uptime (or offline), Wi-Fi signal, current page and IP address. Hover over or tap a tile
for the network, the last disconnect or the last panel update.

### Diagnostics

The header icon is a green check or an alert with the number of issues: the panel
  is offline, the firmware does not match the integration, a display update is pending or failed, the
  Wi-Fi signal is weak, the connection dropped three or more times in 24 hours, or the log holds
  warnings or errors from the last 24 hours. Expand it for the **Versions** and **Integration log**
  tiles (integration, YAML, TFT and display link speed — 921600 bps with a current TFT and lower with
  an older one), **Integration details** (display state, idle
  page, disconnects, late heartbeats, the entities of the current page) and **Copy report**, a text
  report for a bug report without network name, IP address or entity ids — it repeats the display
  link as a `Display link: … bps` line.

While a camera stream runs, the card carries a **Camera stream** group as well: the frames a second
the panel confirmed over the last 30 seconds, the **Picture quality** that asks for its own rate (the
slowest the stream is paced at, so it is usually beaten), the block size the display is
at against the one the page gave it, what a frame costs (**Fills a frame**, **Snapshot**, **Plan**,
**Draw time**), and the **Still frames** and **Frames dropped** counters. They are the numbers
**Copy report** puts in a bug report ([Camera panel](../panels/entities.md#camera)). In **Simulated**
mode they are the preview's own stream — the app the preview draws with, whose picture the panel's
status knows nothing about — so a camera panel can be judged from the editor while the panel shows
something else; **Copy report** carries those numbers then, and the panel's own in **Live** mode.

### Backups

**Backup file** exports this device's settings and panels to `<device key>.yaml` and imports such a
file again; import replaces the current setup, so export first. **Copy to other devices** writes any of
**Device settings**, **Panels** and **Update settings** onto the devices you pick, replacing what they
have.

### Logs

The 50 most recent messages for a device, newest first and grouped by day, filterable by **All**,
**Warnings** or **Errors** and searchable. On the dashboard, **Latest events** lists warnings and
errors of the last 24 hours, and **Reset** restarts that window from now. These are NSPanel HAUI
messages only, not the full Home Assistant or ESPHome log, and they are not saved.

### Notifications inbox

The editor header lists the notifications waiting on all your panels. Dismissing one there removes it
from the panel too.

## Saving and storage

Settings and panels are kept in Home Assistant's storage. Saving applies immediately, no restart is
needed, and a cleared field falls back to its default. Enabling or disabling a device reloads its app.
New devices start enabled; **Delete** on *Settings → Devices & services* removes a device with its
settings and panels, like **Remove**. A setting stored under an earlier key is renamed when the store
loads; saved panels are not migrated, so a panel saved before a rename keeps what it stored, and the
editor flags an option that does not fit the panel's type.

## The live preview

The preview is interactive: tap, drag sliders and swipe from the screen edges.

=== "Light"

    <img src="../../assets/readme/editor-edit-panel-light.png" alt="Grid panel editor in the light theme beside the simulated preview, with the panel's title and tile list" width="800" height="500">

=== "Dark"

    <img src="../../assets/readme/editor-edit-panel-dark.png" alt="Grid panel editor in the dark theme beside the simulated preview, with the panel's title and tile list" width="800" height="500">

### Simulated

- **Nothing real changes.** Taps change a simulated state only, and those states end with the
  preview, so the next one starts from the real states again.
- It opens on the home panel with the real entity states and follows every save immediately.
- Notifications waiting on the real panel appear here; dismissing one here does not dismiss it there.
  It never checks for or installs updates.
- A camera panel keeps moving, and a picture an action drew — [`show_image`](../actions.md#images-on-the-panel) —
  appears where it went, because the preview copies the fills the panel confirmed; both need the
  preview and the panel to show the same page.
- A camera panel pointing at one of the preview's own sample cameras streams by itself: there is no
  camera behind it, so the preview draws its own moving picture instead of waiting for a real one. That
  is how a panel's **Picture quality** can be judged before it goes on a wall.

### Live

The **Live** button above the screen switches to the real panel and back; Live is highlighted and the
workspace has a teal tint. The preview shows what the panel shows, and **everything you do is real**,
including taps and hardware button presses; input is accepted only while the panel is connected. Live
ends by itself as soon as you leave the preview it belongs to (another device, **Panels**, Fleet), so
a change never runs against a panel you cannot see. Opening a sidebar over it does not end it.

### Controls

| Control | Where | What it does |
|---------|-------|--------------|
| **Live** | Above the screen | Switches between Simulated and Live |
| **Idle** (moon) | Above the screen | Opens the idle page; press again to leave it |
| **Left button**, **Right button** | Below the screen | The two hardware buttons; the light is blue for a relay, yellow for an entity |
| **Show entities in the preview** | Diagnostics card | Hover over a tile or button to see its entity |
| **Current page** | Connection card | Opens the page the real panel is on in the preview |
| **Reset sandbox** / **Reset interaction** | Diagnostics card | Drops simulated states (or restarts the panel's inactivity timer) |
| **Redraw display** | Diagnostics card, Live | Redraws the current page |

### Panel pictures

Pictures are drawn like the display, with current entities, translations and templates,
including unsaved changes; the browser keeps the last picture of every panel and refreshes it as soon
as the hub draws it. The live preview and the Nextion simulator were created by
[@jameshiscott](https://github.com/jameshiscott).
