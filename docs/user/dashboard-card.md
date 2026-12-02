---
title: Dashboard Card
description: Show every panel of a hub, or one panel's screen, on a Home Assistant dashboard
---

# Dashboard Card

The **NSPanel HAUI** card puts panels on a Home Assistant dashboard: every device of the hub (a fleet),
or one device. Either card takes one of three display modes — **big preview** (a large screen with the
device status below it), **small preview** (a compact screen beside its status) or **status only**.

The card draws what the hub sends to the display, so a screen looks like the panel. With **Live
screen** on it shows what the real panel shows; otherwise it shows the hub's render of the device's
home panel, which follows entity changes and the clock even while the panel is idle. The card is for
watching: taps on the screen and the button lights do nothing. To change panels or try them out, use
the [editor](editor/README.md) and its live preview.

## Add the card

1. Open a dashboard, select **Edit dashboard**, then **Add card**.
2. Search for **NSPanel HAUI** and pick it.
3. Choose **All panels of the hub** or **One panel**, select a device, then a display mode.

The card is installed with the integration; there is no extra resource to add, and every signed-in
user can see it.

## What it shows

=== "Light"

    <img src="../assets/readme/card-fleet-light.png" alt="Fleet card in the light theme: a card per device with the hub's render of its home panel and its status" width="300" height="390">

=== "Dark"

    <img src="../assets/readme/card-fleet-dark.png" alt="Fleet card in the dark theme: a card per device with the hub's render of its home panel and its status" width="300" height="390">

The screens show real entity states only, never the simulated states of the editor's preview. The
status area is read-only and shows the panel's real relays and button entities; a value the panel has
not reported yet reads **Unknown**.

A **Camera** panel's card carries its picture too: the hub plans the whole rectangle for that render,
from the frames the panel received or from a fresh snapshot when no panel is showing that page — so a
card shows the camera without the browser ever fetching a frame ([Camera panel](panels/entities.md#camera)).

A device switched off with **Device Enabled** keeps its card — the hub still renders its panels, so the
screen is there — and its state reads **Disabled**. Only **Live screen** needs the panel itself, so a
disabled device has no live screen and its card says so.

## Options

| Option | Default | Meaning |
|--------|---------|---------|
| `mode` | `fleet` | `fleet` (every device of the hub) or `device` (one selected device). |
| `device_id` | | The panel's Home Assistant device, for `mode: device`. Renaming the device in the editor keeps the card working. |
| `device` | | The device's name in NSPanel HAUI, used when no `device_id` is set. |
| `display_mode` | `big` | `big`, `small` (a compact screen beside the status) or `status` (status only). |
| `live` | `false` | Show what the real panel shows instead of the hub's home panel. |
| `title` | | An optional heading above the card. |
| `scale` | `100` | The big preview's size, in percent of the available width (20–100). |

```yaml
# Every panel of the hub
type: custom:nspanel-haui-card
mode: fleet
title: Panels
```

```yaml
# One panel, small preview, showing the real screen at half its width
type: custom:nspanel-haui-card
mode: device
device_id: 4f2a…
display_mode: small
live: true
scale: 50
```

`device_id` is preferred when writing YAML by hand: it is the panel's Home Assistant device, which a
rename does not change.

=== "Light"

    <img src="../assets/readme/card-device-light.png" alt="Device card in the light theme: the hub's render of a grid panel with its status row and its version and display facts" width="300" height="280">

=== "Dark"

    <img src="../assets/readme/card-device-dark.png" alt="Device card in the dark theme: the hub's render of a grid panel with its status row and its version and display facts" width="300" height="280">

## Cards of the first release

A card saved before the modes were named `fleet` and `device` keeps what it showed: `overview` is the
fleet, `home` and `live` are one panel as `preview` (with `live` on for the latter), and `tile` is one
panel as `info`. Its `devices` and `focus_mode` options are no longer used: the fleet is every panel of
the hub.

## When it shows a message

| Message | Why |
|---------|-----|
| Choose a device in the card settings | A `mode: device` card without a `device_id` or `device`. |
| The hub has no panel | The hub has no device. |
| Device not found: *name* | No NSPanel HAUI device has that name or id: it was removed, or Home Assistant is still starting. The card tries again every 30 seconds. |
| This device has no home panel | The hub has no panel to run for the device's screen. |
| The device is disabled in NSPanel HAUI | **Status only** on a device that does not run: it reports no state, and there is no screen to draw instead. |
| The device has no live screen | **Live screen** is on and the device does not run, so there is no panel to mirror. |
| The preview could not be started / shown | The hub could not run the panel this time; it tries again every 30 seconds. |

After a Home Assistant restart or integration reload, the card reconnects its sessions and keeps the
cards it drew until the new ones arrive.
