---
title: NSPanel HAUI Documentation
description: HomeAssistant UI (HAUI) for the Sonoff NSPanel — documentation index
---

# NSPanel HAUI

**NSPanel HAUI** turns a Sonoff NSPanel into a touchscreen for Home Assistant. You set it up in a
visual editor inside Home Assistant, without writing YAML: the panel shows Home Assistant's own values,
units, translations and themes.

<img src="assets/readme/hero.png" alt="NSPanel HAUI on the Sonoff NSPanel, US and EU models" width="800" height="304">

## Start here

1. [Quick Start](user/get-started.md) — flash the panel, install the integration, create the first
   screen.
2. [Installation](user/install.md) — every step, the hub settings and the stock-firmware backup.
3. [Updating](user/update.md) — the three parts, the update settings and the breaking changes.

## How it works

```mermaid
flowchart LR
    ha["Home Assistant<br/>NSPanel HAUI"] <-->|"Wi-Fi"| esp["Firmware<br/>on the panel"]
    esp <-->|"serial"| display["Touchscreen"]
```

The integration in Home Assistant decides what the panel shows; the firmware passes it to the
touchscreen and reports every touch back. The hub also installs the matching display file (TFT).

## On the panel

- **Swipe from an edge** to move between panels, open About or open Settings; change the gestures in
  [device settings](user/editor/device.md#gestures).
- **The display dims and turns off** after its timeouts — a touch wakes it — and an **idle page** can
  open after inactivity, like a screensaver. See [screen](user/editor/device.md#screen) and
  [home & idle](user/editor/device.md#home-idle).
- **Notifications queue** and blink the notification indicator until they are read. See
  [notifications](user/actions.md#notifications).
- **A picture is not a widget**: a [camera panel](user/panels/entities.md#camera) keeps one camera
  current on the glass, and [`show_image`](user/actions.md#images-on-the-panel) draws an image into a
  rectangle of whatever page is showing.

## Where to read next

| I want to… | Read |
|------------|------|
| Change what the panel shows | [Panels](user/editor/panels.md) and [Panel types](user/panels/README.md) |
| Change how it looks | [Device settings](user/editor/device.md), [Themes](user/editor/themes.md) |
| Control it from an automation | [Actions](user/actions.md) |
| Put a panel on a dashboard | [Dashboard Card](user/dashboard-card.md) |
| Fix a problem | [Troubleshooting](user/troubleshooting.md) |
| Work on the code or the firmware | [Developer guide](develop/development.md) |

The [developer guide](develop/development.md) follows the repository: the integration runtime, the
firmware and display, the editor, and the release pipeline.
