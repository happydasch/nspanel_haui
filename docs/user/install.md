---
title: Installation
description: Flash the panel, install the integration, set up the hub and its panels
---

# Installation

Four steps: flash the panel, add it to ESPHome, install the integration, create panels. No firmware
build, YAML or ESPHome add-on is needed.

## Requirements

- Home Assistant 2026.11 or later (it includes the Marketplace)
- A Sonoff NSPanel
- A USB-UART adapter for the first flash

## Flash the panel

Every release ships one firmware file, `nspanel_haui.bin`, that works for EU and US panels.

1. Download `nspanel_haui.bin` from the [latest release](https://github.com/happydasch/nspanel_haui/releases/latest).
2. Open the panel and connect the USB-UART adapter with GND to IO0; the
   [teardown guide](https://blakadder.com/nspanel-teardown/) shows how.
3. Flash the file with the [ESP Web Flasher](https://web.esphome.io/).
4. Join the panel's access point, for example `nspanel-haui-a1b2c3`, and enter your Wi-Fi details.
   The panel restarts on your network and keeps them across firmware updates.
5. Add the panel in Home Assistant's **ESPHome** integration. If it asks for an encryption key,
   enter:

    ```
    TlNwYW5lbC1IQVVJLXVuaXZlcnNhbC1rZXktMDAwMDE=
    ```

Repeat steps 2–5 for every panel; its hostname and access point get the last six MAC characters.

!!! warning "The universal image uses a public key"
    Everyone can read that key, and it allows wireless firmware installs. For private credentials or
    the web server, [build your own firmware](../develop/esphome.md#installation).

### Back up the stock firmware first (optional)

The first flash erases the panel's original Sonoff firmware and the eWeLink credentials that are
unique to it. They cannot be recreated, and a copy found online carries another panel's credentials.
Back up the ESP32 if you may want to return the panel to stock, test a hardware fault with Sonoff's
software, claim the warranty or sell it. A backup is only possible **before** the first flash.

The Nextion display's TFT cannot be read back, so a complete restore also needs the original Sonoff
TFT; without it, a restored ESP32 still shows the NSPanel HAUI screen.

```bash
pip install esptool
esptool --port <PORT> --baud 115200 read-flash 0 0x400000 nspanel_stock.bin
esptool --port <PORT> --baud 115200 verify-flash 0 nspanel_stock.bin
```

`<PORT>` is the adapter's serial port, for example `COM3` or `/dev/ttyUSB0`. Continue only when
verification succeeds. To restore, write the file back with `write-flash 0 nspanel_stock.bin`.
Older `esptool` versions use `esptool.py` and `read_flash` / `verify_flash`.

!!! danger "Keep the backup private"
    It contains the panel's eWeLink credentials and may contain your Wi-Fi name and password. Never
    attach it to an issue, a discussion or a chat.

## Install the integration

NSPanel HAUI is not in the [Marketplace](https://www.home-assistant.io/integrations/marketplace/)
catalog, so add it as a custom repository:

[Open the repository in Home Assistant](https://my.home-assistant.io/redirect/marketplace_repository/?owner=happydasch&repository=nspanel_haui&category=integration), or:

1. Go to **Settings → Marketplace** and accept the community-content warning if it appears.
2. Select **Add from link**, enter `happydasch/nspanel_haui`, then **Add**. Connect GitHub if prompted.
3. Open **NSPanel HAUI**, select **Install**, then restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration** and add **NSPanel HAUI**.

??? note "Manual install"
    Copy `custom_components/nspanel_haui/` into your Home Assistant `custom_components/` folder and
    restart. Manual copies get no update notifications.

??? note "Coming from HACS"
    Home Assistant 2026.11 migrates HACS automatically; updates continue. For development releases,
    enable **Pre-release** under **Settings → Devices & services → Marketplace**.

## Hub settings

Two kinds of settings exist: the hub's, changed on the integration's card, and a panel's, changed in
the [editor](editor/README.md). The hub form sets the name and the formats every panel inherits.

1. Go to **Settings → Devices & services**, find **NSPanel HAUI**, select **Configure**.
2. Change what you need and select **Submit**. Saving reloads the integration, so every panel
   restarts and is redrawn after a few seconds; no setting is lost and the editor needs no reload.

**Hub name** is the name Home Assistant shows for this integration. It renames nothing else: panels
keep their own names and their device and entity ids, and the notify and update entities keep working.

| Setting | Example | Notes |
|---------|---------|-------|
| **Default time format** | `%H:%M` | One pattern for every clock and every timestamp's time; `%H:%M` is 14:30, `%I:%M %p` is 2:30 PM. Empty is `%H:%M` in every language |
| **Default date format** | `%d.%m.%Y` | One pattern for every date the panels draw, the date line under the clock included. Empty is the numeric date the language writes: `%m/%d/%Y` (`11/12/2026`) for English, `%d.%m.%Y` (`12.11.2026`) for every other language |

These two are what a panel uses while its own format is **Default**, and each field left empty falls
back to the built-in pattern instead of blanking the panels. Every field takes any
[strftime](https://strftime.org/) pattern; the weekday and month names in it (`%A`, `%a`, `%B`, `%b`)
follow the panel's language, while numbers and spaces are strftime's own, so `%H:%M` is 14:30 in every
language and `%p` prints its AM/PM in English.

The date format is the only date pattern the panels draw. The two places with no room for it draw a
form of their own: the date card shows the weekday and the day (`Thu 16`), and a daily forecast row
shows the weekday, while an hourly row shows the hour. The editor offers presets for the same two
settings, plus a free-text **Custom strftime…** entry.

Per-panel settings, the theme library and the device order are not in this form; they need the
editor's live preview and are changed there. Connection timings are not exposed: a wrong heartbeat
setting disconnects every panel, and a panel reports its own through the handshake.

## Configure panels

Everything else is configured in the editor; `configuration.yaml` stays untouched.

1. Open **NSPanel HAUI** in the Home Assistant sidebar (administrators only).
2. Under **Discovered Devices**, select **Add** for your panel, then open it.
3. On **Panels**, select **Set up this device** for a ready-made configuration, or **Add panel** to
   build a page yourself.
4. Change whatever the page needs and select **Save**. The display updates right away.

If your panel is not listed, add it to Home Assistant's ESPHome integration first, then select
**Scan for devices** or reload the editor.

## The display file

The display needs its TFT too, and you do not install it: about a minute after the panel connects,
the hub installs the matching one if it is missing or outdated. The transfer takes several minutes
and the **Updates** sidebar shows its progress. Update the firmware with the panel's **HAUI
Firmware** update entity; the matching TFT follows after the panel reconnects. Firmware 0.4.3 or
older must be updated once by hand first — see [Updating](update.md#other-ways-to-update).
