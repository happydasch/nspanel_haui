---
title: Updating
description: Update the integration, the firmware and the display; what each part needs
---

# Updating

Three parts update together, in this order:

| Part | What it is | How it is updated |
|------|------------|-------------------|
| Integration | The hub in Home Assistant, including the editor | Marketplace, then a Home Assistant restart |
| Firmware | The software on the panel's ESP32 | By the hub: the panel's **HAUI Firmware** update |
| Display | The TFT file on the panel's screen | By the hub, automatically after the firmware |

Integration and firmware should match; otherwise **Diagnostics** shows **Firmware version does not
match the integration**. The display's version can differ: the hub updates it when the firmware needs
a newer one.

## Update in four steps

1. **Read the release notes** and the [breaking changes](#breaking-changes) of the release.
2. **Update the integration** in the Home Assistant **Marketplace**, then restart Home Assistant.
3. **Update the firmware.** Press **Install** on the panel's **HAUI Firmware** update
   (`update.<device>_haui_firmware`). The panel downloads it and restarts.
4. **Wait for the display.** About a minute after the panel reconnects, the hub installs the required
   TFT and the panel restarts once more when it is done. The **Updates** sidebar shows the install's
   steps and how long it has run. A full ~12 MB file at 921600 bps is about a minute; the sidebar
   shows only the elapsed time, because the panel reports no transfer position. A panel whose boot
   scan fell back to 115200 bps takes several minutes longer, and the small repair file is well under
   a minute, which has far fewer chunks to write. If a fast transfer fails, the panel power-cycles the
   display and sends the same file again at 115200 automatically.

The firmware update can appear before you have updated the integration, because both ship with the
same release. Update the integration first anyway.

### The first boot after a firmware update

Both shipped TFTs talk to the panel at 921600 bps, so a panel whose TFT still answers at 115200 is
brought over by its first boot after the firmware update: it scans the display rates — 8 s for the
handshake, 4 s to power-cycle the display and 1.6 s per rate probed, about 15 s when the scan finds
the display and about 35 s when it finds nothing. The display update then switches the panel to
921600 and the boot after it scans again. Leave the panel powered; both boots end on their own and
later boots are immediate.

The hub ships no layouts for older displays, so install the display update with the firmware; no
panel needs to be reconfigured. What a display build adds is in its
[release notes](https://github.com/happydasch/nspanel_haui/releases).

## Supported versions

| Part | Requirement |
|------|-------------|
| Home Assistant | 2026.11 or later (the integration is installed and updated through its Marketplace) |
| Integration | The latest stable release |
| Firmware | The latest stable release for the panel's update channel; installed by the hub |
| Display TFT | Installed by the hub; its version can differ from the firmware's |
| ESPHome, custom builds | 2026.11.0 or later, enforced when the firmware is compiled |

The prebuilt `nspanel_haui.bin` needs no local ESPHome installation; you only need ESPHome to
[build your own firmware](../develop/esphome.md#installation), and an older ESPHome refuses the build
with a clear `min_version` error.

Firmware and display update independently: a firmware-only release keeps its display version, and
the editor's device row shows both versions and marks a mismatch. The hub also checks the firmware
build variant — a universal image is not installed on a custom build, and the other way around.

The firmware and the hub exchange a contract version, `hub_api_version` (currently `1.0`), reported
in `req_connection` and `res_device_state` and compared by its major part only. Another major, or a
value that is not a dotted version, logs a warning and reports
`device_info.hub_api_compatible: false` in the device status; no value at all counts as compatible,
so a panel that was not updated yet never holds the integration back.

**Upgrade order:** integration, then firmware (let the hub do it), then the TFT the hub installs
after the panel reconnects. The hub updates a panel whose firmware is older than the integration and
reports the mismatch in the editor rather than blocking the panel; only an incompatible firmware
build variant is refused.

## Development releases

Development releases use a PEP 440 version such as `0.5.7.dev42`, are published as GitHub
prereleases and are not supported for everyday use. Set the device's **Update channel** to
**Development** in the **Updates** sidebar to try one, and back to **Stable** to leave it. Keep the
panel on the same channel as the integration: development firmware and display assets are built
together. The editor footer shows the installed integration version with a **Dev** badge; the About
page lists the integration and firmware versions separately.

## Update settings

Settings belong to each device. In the editor, open the device's **Updates** sidebar: the
**Update settings** card sits directly under the card with the installed versions and their
**Install** buttons. Changes save automatically; text fields save after you pause typing.

| Setting | Default | What it does |
|---------|---------|--------------|
| **Enable updates** | on | Master switch. When off, no checks, installs or manual installs. |
| **Update channel** | **Stable** | Stable releases, or published **Development** builds, for firmware and display. |
| **Check for a new version** | **Every hour** | How often the hub checks; **Never** turns regular checks off. |
| **Install firmware updates automatically** | off | Installs new firmware at release. |

Under **Advanced**:

| Setting | Default | What it does |
|---------|---------|--------------|
| **Custom manifest URL** | empty | A firmware manifest to follow instead of the channel. |
| **Check for updates on connect** | on | Also checks after the panel connects. |
| **Wait before an automatic firmware install** | 10 minutes | Until it starts, the sidebar offers **Install now**, **In 1 hour**, **In 1 day** and **Skip this version**. |
| **Install display updates automatically** | on | Installs the TFT right after a firmware update. When off, the panel asks first. |
| **Failed attempts before it stops** | 3 | After this many failed automatic attempts at one version, the device waits for you or a newer version. |
| **Wait between attempts** | 1 hour | Delay before retrying a failed automatic install. |

**Install updates** on the dashboard installs what every device is offered, one device after
another: a panel cannot be used while it updates, the first failure stops the devices after it, and
devices that have not started can be cancelled. The panel shows a release notice (once per release)
and an **Update** notification during a firmware install, both waiting while you read another
notification.

### Installing a local TFT or firmware image

Open the **Updates** sidebar, press **Install** beside **Firmware** or **Display**, then choose
**From local file**: a compiled Nextion `.tft` (up to 16 MiB) or an ESPHome OTA `.bin` (not a factory
image). The chosen file stays visible with its name and length, so a wrong pick is plain before the
upload starts, and **Remove** drops it again. The hub validates the file before installing it — the
Nextion signature and the length the file declares about itself, so an upload that ended early is
refused instead of blanking the display — and the panel downloads it from Home
Assistant, so it must reach Home Assistant's own local address — the **Internal URL** under
**Settings → System → Network**, otherwise the address Home Assistant detects for itself. If no such
address is known, the install says so instead of starting.

## If something goes wrong

- **Try again.** Press **Install** beside **Firmware** or **Display (TFT)**: the picker opens directly
  under that row, so choose an offered update, a release, or **From local file** (the firmware also
  takes **From URL**) where it applies.
- **Display update fails.** The sidebar, the **HAUI Display** entity and `nspanel_haui.update_tft`
  say why: the panel's own reason or the reason the hub would not start. See
  [TFT upload failures](troubleshooting.md#tft-upload-failures).
- **An install that will not start.** A second install while one runs is refused with its start
  time; wait for it, or power-cycle the panel if the transfer never finishes.
- **A local file is refused as staged.** Home Assistant holds an uploaded file until the panel has
  read it, and releases it five minutes after the panel last asked for a piece (twenty minutes when
  the panel never read it). A retry for the same panel replaces the earlier file. The message names
  how long until room returns, and restarting Home Assistant clears the staged files at once.
- **Go back to an older version.** The Marketplace does not downgrade. Restore a backup; see
  [Rollback](../develop/upgrading.md#rollback).

## Other ways to update

Two cases differ from the four steps, which use the universal firmware:

- **Custom firmware** from your own YAML: the hub never installs release firmware on it and **HAUI
  Firmware** shows *unknown*. Update it in the ESPHome dashboard (**Install → Wirelessly**); the hub
  still updates the display.
- **Firmware 0.4.3 or older**: install the new firmware once by hand. The hub updates later releases.
  See [Older firmware](../develop/upgrading.md#older-firmware).

## Breaking changes

Newest first; the full history, the 0.3.x migration and the old-firmware steps are in
[Upgrading](../develop/upgrading.md#upgrading). Read the section for the version you come from
before installing.

| Version | Change |
|---------|--------|
| 0.6.4 | A **Background** that named one of the eight season pictures is stored as **Seasonal** with that season and that half of the day pinned, which draws the same picture: **Background** offers the mode now and the **Season** and **Day or night** selectors name the scene ([Background pages](editor/themes.md#background-pages)). A **Template…** that renders one of the eight names keeps working. |
| 0.6.4 | The display ships as TFT **1.2.10**, and the eight seasonal scenes take the background pictures' own places in its picture table. Install it with this release — the hub does it after the panel reconnects. A hub on 0.6.4 driving an older display asks for the wrong background picture ([Updating](#update-in-four-steps)). |
| 0.6.2 | The **Weather** and **Clock** panels read the inside and the outside temperature on **cycle cards**, both on by default, and each card has its own **Outside temperature sensor** / **Inside temperature sensor** — empty reads the weather entity's temperature, respectively the NSPanel's own sensor. The reading lines draw an icon and a value only: a stored **Name** on a **Top line** or **Date line** entry is no longer drawn. A panel that showed a temperature on a line adds it there again if it still wants it; a stored **Show temperature** or **Show home temperature** option is ignored, and the air pressure is drawn only where an entry's **Value** asks for it. |
| 0.6.2 | A **Vacuum** panel has no **Secondary Items**: the two buttons under its four actions are **Rooms** (the areas Home Assistant maps to the vacuum's segments) and **Spot**. The controls move down the page, and a panel that still stores the option draws nothing for it. |
| 0.6.2 | `date_format_locale` is retired. A stored value folds into `date_format` when the store loads — a weekday layout to `%a`/`%A`, a length to the language's own date — and a stored `date_format` is kept as it is, so a panel's dates look the same after the update. |
| 0.6.1 | `nspanel_haui.start_camera_stream` takes `quality` (`high`, `mid`, `low`) instead of `fps`, `cell`, `band` and `max_runs`; Home Assistant refuses the old fields as unknown. The closest of the old knobs: `cell: 2` with `max_runs: 2400` is `high`, `cell: 3` with `max_runs: 1200` is `mid`, `cell: 6` with `max_runs: 600` is `low` — and a quality now also sets the dead band (24, 28, 32 a channel) and the frame it aims for (1, 3, 6 a second). |
| 0.6.0 | An Info panel's `content` option is `pages`, a list of text and picture pages. A stored text is read as one page, and a line starting with `image:` becomes a picture page. |
| 0.6.0 | The Media page has no favorites widget, shuffle, repeat or body power button: the favorites star is in the title bar, and the volume keeps − / + beside its slider. |
| 0.6.0 | Pictures need this release's firmware (`draw_runs`); an uploaded picture is kept in `nspanel_haui/images` and served without credentials, so treat that folder as public read-only content. |
| 0.5.4 | The firmware's **Display Model** is a `select` (Landscape/Portrait) instead of a number, so `number.<device>_display_model` becomes `select.<device>_display_model`. The hub writes it on every connect; point automations at the select. |
| 0.5.4 | `nspanel_haui.update_tft` raises with the hub's reason when an install does not start, and answers with the update state when it does. |
| 0.5.3 | Clock, ClockTwo and Weather: `background` names a picture compiled into the display instead of a color scheme. **Background** offers **Dark Color** (the default), **Light Color** and the decorative pictures; an unknown saved value falls back to the theme fill. |
| 0.5.3 | Dashboard card: `mode` is `fleet` or `device` and `display_mode` is `big`, `small` or `status`. A saved `overview`, `home`, `live` or `tile` card keeps the view it named. |
| 0.5.2 | A schedule entry with its own `brightness_dim` needs the device's **Brightness dimmed**; the hub sets it to 20 % on affected devices and logs a warning. |
| 0.5.2 | `theme_variant` is gone: a theme picks its icon palette from its own background, so **Light**, **White**, **Sky** and light custom themes use the light-background icons. |
| 0.5.0 | **Day/Night Profiles** and **quiet hours** are replaced by one **Schedule**. Saved settings are not converted: set **Brightness full** under **Screen**, then add an entry per former time window. While a schedule has entries the integration owns **Use Auto Display-Off**. |
| 0.5.0 | **Device Colors** is the **Theme** sidebar. Color schemes and per-device `color_overrides` / `theme_overrides` are not migrated: add the palette to the theme library and select it with `theme_id`; a YAML export carries the selected custom theme as `theme_definition`. |
| 0.5.0 | An automatic firmware install waits 10 minutes, and a failed automatic install is retried after **Wait between attempts** up to 3 times. |
| 0.4.5 | The `type` field (`info`, `warning`, `critical`) of `nspanel_haui.send_notification` is gone; use `icon_color` (`#rrggbb`, an RGB565 number, `[r, g, b]`, an integer string, or empty for the theme's text colour) and `sound` (a `play_sound` name, or `none`). The `nspanel_haui.notification` event carries `icon_color` and `sound` instead of `notif_type`, and the
ESPHome `send_notification` action requires both (older firmware: a missing colour uses the theme text
colour and a missing sound plays `notification`, so `icon_color: ""` with `sound: "notification"` is the
old `info` and `sound: "alert"` the old `critical`). The
[preset notification script](actions.md#preset-notification-script) restores the old types. |
| 0.4.5 | Automatic page switching moved from the firmware to the hub. Delete the ESPHome entities **Use Auto-Page** and **Timeout Page** and automations listening for `esphome.timeout`; `hub_idle_timeout` is gone, `use_auto_page` and `timeout_page` replace it. |
