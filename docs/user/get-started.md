---
title: Quick Start
description: A working panel in three steps
---

# Quick Start

Flash the panel, install the integration, create your first panel. Every detail is in
[Installation](install.md).

**You need:** Home Assistant 2026.11 or later, a Sonoff NSPanel, a USB-UART adapter (first flash
only) and `nspanel_haui.bin` from the [latest release](https://github.com/happydasch/nspanel_haui/releases/latest).

## 1. Flash the panel

1. Open the panel and connect the USB-UART adapter with GND to IO0.
2. Flash `nspanel_haui.bin` with the [ESP Web Flasher](https://web.esphome.io/).
3. Join the panel's access point, for example `nspanel-haui-a1b2c3`, and enter your Wi-Fi details.
4. Add the panel in Home Assistant's **ESPHome** integration. If it asks for an encryption key, use
   the one in [Installation](install.md#flash-the-panel).

## 2. Install the integration

1. Go to **Settings → Marketplace → Add from link** and enter `happydasch/nspanel_haui`.
2. Install **NSPanel HAUI** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and add **NSPanel HAUI**.

**Configure** on the integration's card renames the hub and sets the time and date formats every
panel inherits; see [Hub settings](install.md#hub-settings).

## 3. Add your first panel

1. Open **NSPanel HAUI** in the Home Assistant sidebar (administrators only).
2. Under **Discovered Devices**, add your panel and open it.
3. On **Panels**, select **Set up this device**, or **Add panel** to build a page yourself.
4. Pick a configuration, adjust it and select **Create**.

The setup fills its pages from your Home Assistant: optional pages without entities are left out,
and a banner names a required entity that is missing. **Theme** sets the device colours.

=== "Light"

    <img src="../assets/readme/editor-quick-start-light.png" alt="Quick start dialog in the light theme, one card per configuration with the hub's render of the home page it creates" width="800" height="500">

=== "Dark"

    <img src="../assets/readme/editor-quick-start-dark.png" alt="Quick start dialog in the dark theme, one card per configuration with the hub's render of the home page it creates" width="800" height="500">

| Configuration | What it sets up |
| --- | --- |
| **Room panel** | A grid of one area's controls, with optional pages for its lights, blind, fan, thermostat and media, and a clock when idle. |
| **Home overview** | A whole-home grid, row pages for lights and switches, and optional vacuum, camera and info pages. |
| **Status board** | Read-only rows for temperature, humidity, power and battery, with an optional weather screen. |
| **Entry & alarm** | An alarm keypad and a row page for covers and locks, with an optional camera page. Needs an alarm entity. |
| **Kitchen timer** | A countdown with a finish notification and an optional clock. No entities needed. |
| **Guest Wi-Fi** | A full-size QR code for your guest network; enter its name and password here. |

## Next steps

- [Panel types](panels/README.md) — what each type shows
- [Editor](editor/README.md) — where everything is changed
- **Device Settings → Home & idle** — set a home panel and a screensaver
- [Troubleshooting](troubleshooting.md) — when something does not work
