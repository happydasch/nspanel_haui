# NSPanel HAUI (HomeAssistant UI)

[![GitHub release](https://img.shields.io/github/v/release/happydasch/nspanel_haui?style=for-the-badge)](https://github.com/happydasch/nspanel_haui/releases)
[![HA Community](https://img.shields.io/badge/HA%20Community-Thread-03a87c?style=for-the-badge)](https://community.home-assistant.io/t/sonoff-nspanel-haui-homeassistant-ui/578570)
[![License](https://img.shields.io/github/license/happydasch/nspanel_haui?style=for-the-badge)](https://github.com/happydasch/nspanel_haui/blob/master/LICENSE)

<img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/hero.png" alt="NSPanel HAUI on the Sonoff NSPanel, US and EU models" width="100%">

A flexible touchscreen UI for the Sonoff NSPanel, built on ESPHome. Everything is configured in a
visual editor inside Home Assistant, with no YAML to write.

Requires Home Assistant 2026.11 or later.

**[Documentation](https://happydasch.github.io/nspanel_haui/)** ·
[Installation](https://happydasch.github.io/nspanel_haui/user/install.html) ·
[Panels](https://happydasch.github.io/nspanel_haui/user/panels/index.html) ·
[Screens](https://happydasch.github.io/nspanel_haui/user/screens.html) ·
[FAQ](https://happydasch.github.io/nspanel_haui/user/troubleshooting.html) ·
[Changelog](https://github.com/happydasch/nspanel_haui/blob/master/CHANGELOG.md)

[![Open NSPanel HAUI in the Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=happydasch&repository=nspanel_haui&category=integration)

## Features

- **An editor inside Home Assistant**: build and arrange panels in the sidebar editor, with a
  searchable panel catalog, panel and item editors, and a preview that follows every change — the
  hub's simulated display, or the live panel.
  ([Editor guide](https://happydasch.github.io/nspanel_haui/user/editor/index.html))
- **Cameras and images**: a **Camera** panel keeps a camera's picture current;
  `start_camera_stream` paints a camera into a rectangle of any page, and `show_image` draws a
  logo, icon or QR code there.
  ([Camera panel](https://happydasch.github.io/nspanel_haui/user/panels/entities.html#camera) ·
  [Actions](https://happydasch.github.io/nspanel_haui/user/actions.html#a-camera-on-the-panel))
- **Media cover art**: the **Media** panel draws the player's album cover or station logo beside its
  controls. ([Media panel](https://happydasch.github.io/nspanel_haui/user/panels/entities.html#media))
- **Updates from Home Assistant**: firmware and display are update entities, and **Install updates**
  rolls a release out to the fleet; the hub installs the display file the firmware needs by itself.
  ([Updating](https://happydasch.github.io/nspanel_haui/user/update.html))
- **Fleet management**: every panel's home screen, connection, firmware, updates, diagnostics and
  latest events in one dashboard, with logs, YAML backups and copying settings or panels between
  devices. ([Editor guide](https://happydasch.github.io/nspanel_haui/user/editor/index.html))
- **On your dashboard**: the **NSPanel HAUI** card shows every panel of the hub, or one panel's
  screen, live or as the hub's render, view-only for any signed-in user.
  ([Dashboard card](https://happydasch.github.io/nspanel_haui/user/dashboard-card.html))
- **Notifications**: a queue with icons, colours and optional sounds, persistent alerts and silent
  times, `send_notification` with a preset script, `notify` entities and Assist — a notification can
  also carry a picture or a live camera, so the panel shows who is at the door when the bell rings.
  ([Notifications](https://happydasch.github.io/nspanel_haui/user/actions.html#notifications))
- **Themes, gestures and schedules**: built-in and custom themes with per-panel overrides, a home
  and an idle page, configurable swipe gestures, and a schedule for brightness, dimming, display-off
  and notification sounds.
  ([Device settings](https://happydasch.github.io/nspanel_haui/user/editor/device.html))
- **16 panel types in both layouts**: from clock, weather and grid to light, media, climate, cover,
  fan, vacuum, camera, info, timer, alarm and QR code, landscape or portrait, any panel PIN-protected;
  a light, cover or fan page also carries up to five one-tap preset buttons beside its slider.
  ([Panel types](https://happydasch.github.io/nspanel_haui/user/panels/index.html))

Everything runs over the ESPHome native API on your own network; no cloud service is involved.

## Quick start

<img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/quick-start.png" alt="Flash the firmware, connect it to ESPHome, install NSPanel HAUI, configure panels" width="100%">

1. **Flash the panel**: download `nspanel_haui.bin` from the
   [latest release](https://github.com/happydasch/nspanel_haui/releases), flash it and connect to Wi-Fi.
   ([Install guide](https://happydasch.github.io/nspanel_haui/user/install.html#flash-the-panel))
2. **Add it to ESPHome**: use Home Assistant's ESPHome integration. Enter the API key if asked.
3. **Install NSPanel HAUI**: in **Settings → Marketplace**, choose **Add from link** and enter
   `happydasch/nspanel_haui`, then restart Home Assistant. Existing HACS installs migrate automatically.
4. **Set it up**: add **NSPanel HAUI** from **Settings → Devices & Services → Add Integration**, then
   open the sidebar editor to add panels.
   ([Editor guide](https://happydasch.github.io/nspanel_haui/user/editor/index.html))

## Editor

<img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor.png" alt="Editor workflow: open the Home Assistant editor, select a device, edit panels and use the live preview" width="100%">

Open **NSPanel HAUI** in the Home Assistant sidebar (administrators only) to build and manage your
interface—no YAML required. Panel design, preview and device management are all in one editor.

The editor follows your Home Assistant theme. Each screen below is shown in the light and the dark theme.

<img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-device-preview-light.png" alt="NSPanel HAUI editor showing a landscape grid panel preview beside its connection, diagnostics, theme, updates and backup cards" width="100%">

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-fleet-light.png" alt="Fleet dashboard in the light theme with device cards showing their home screens and a footer bar with the device's name and status, the device inventory and latest events" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-fleet-dark.png" alt="Fleet dashboard in the dark theme with device cards showing their home screens and a footer bar with the device's name and status, the device inventory and latest events" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Fleet overview</b><br>
      <sub>See every panel's home screen, connection status, firmware, updates and latest events at a glance.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-device-preview-light.png" alt="Living Room device in the light theme: a landscape grid panel preview beside the connection, diagnostics and backup cards and the action dock's Theme, Logs, Updates and Backups buttons" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-device-preview-dark.png" alt="Bedroom device in the dark theme: a portrait clock panel preview beside the connection, diagnostics and backup cards and the action dock's Theme, Logs, Updates and Backups buttons" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Device overview and preview</b><br>
      <sub>Preview a device's panels, landscape or portrait, beside its connection, updates, diagnostics and backup.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-panels-light.png" alt="Panel list in the light theme with navigation, hidden and popup groups and a preview of each panel" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-panels-dark.png" alt="Panel list in the dark theme with navigation, hidden and popup groups and a preview of each panel" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Organise panels per device</b><br>
      <sub>Reorder panels and manage navigation, hidden panels and popups, with each panel's preview in the list.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-edit-panel-light.png" alt="Grid panel editor in the light theme for a landscape device, with the panel preview, title and tile list" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-edit-panel-dark.png" alt="Grid panel editor in the dark theme for a portrait device, with the panel preview, title and tile list" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Edit a panel and its items</b><br>
      <sub>Set a panel's title and items while its preview follows every change.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-add-panel-light.png" alt="Add panel catalog in the light theme with a search field, the grouping section open with a preview of a grid and a row panel, and the backgrounds, entities and tools sections below" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-add-panel-dark.png" alt="Add panel catalog in the dark theme with a search field, the grouping section open with a preview of a grid and a row panel, and the backgrounds, entities and tools sections below" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Pick a starting point</b><br>
      <sub>Panel catalog with search, grouped categories and a preview per panel type.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-edit-popup-light.png" alt="Panel editor in the light theme for an entity popup, with the hub's render of the light popup, the panel title and the light and advanced sections" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-edit-popup-dark.png" alt="Panel editor in the dark theme for an entity popup, with the hub's render of the light popup, the panel title and the light and advanced sections" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Extend a popup</b><br>
      <sub>Panel editor for an entity popup, opened from the panel's key.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-quick-start-light.png" alt="Quick start dialog in the light theme over a device without panels, listing one card per configuration with the hub's render of the home page it creates" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-quick-start-dark.png" alt="Quick start dialog in the dark theme over a device without panels, listing one card per configuration with the hub's render of the home page it creates" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Set up a device from a preset</b><br>
      <sub>Quick start dialog offering a configuration per use case, each a card with the hub's render of the page it creates.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-quick-start-pages-light.png" alt="Second step of the quick start in the light theme: the chosen configuration, its switches and the five pages it creates with each page's render and role" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-quick-start-pages-dark.png" alt="Second step of the quick start in the dark theme: the chosen configuration, its switches and the five pages it creates with each page's render and role" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>See what a preset creates</b><br>
      <sub>The chosen preset's second step: its choices, then every page it writes with the hub's render and its role.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-settings-light.png" alt="Device settings in the light theme, opened on a tile per group: general, home and idle, hardware buttons, screen buttons, screen, sounds, gestures and advanced" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-settings-dark.png" alt="Device settings in the dark theme, opened on a tile per group: general, home and idle, hardware buttons, screen buttons, screen, sounds, gestures and advanced" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Configure device behaviour</b><br>
      <sub>Language, screen, sounds, home and idle panels, buttons, gestures and the schedule, each group a page of its own.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-settings-screen-light.png" alt="Screen group of the device settings in the light theme with the brightness, dimming and display-off fields and a schedule of two entries" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-settings-screen-dark.png" alt="Screen group of the device settings in the dark theme with the brightness, dimming and display-off fields and a schedule of two entries" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Set the screen by time of day</b><br>
      <sub>The Screen group of the device settings with the schedule editor.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-theme-light.png" alt="Theme editor in the light theme with the palette preview of a living room screen, the predefined theme tiles and the colour sections" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-theme-dark.png" alt="Theme editor in the dark theme with the palette preview of a living room screen, the predefined theme tiles and the colour sections" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Themes and colours</b><br>
      <sub>Theme editor with the palette preview, theme tiles and colours.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-backups-light.png" alt="Backups sidebar in the light theme with the YAML backup file's export and import and the copy-to-device choices" width="100%">
    </td>
    <td align="center" valign="top" width="50%">
      <img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/editor-backups-dark.png" alt="Backups sidebar in the dark theme with the YAML backup file's export and import and the copy-to-device choices" width="100%">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <b>Backup and copy</b><br>
      <sub>Backups sidebar with the YAML backup file and copying settings and panels to another device.</sub>
    </td>
  </tr>
</table>

<p align="center"><a href="https://happydasch.github.io/nspanel_haui/user/editor/index.html"><b>Explore the editor guide →</b></a><br>
<sub>See the full editor walkthrough, including preview and device management.</sub></p>

## Panels

<img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/readme/panels.png" alt="Choose a panel type, add entities, swipe sideways between panels, tap for full controls" width="100%">

A panel is one screen on the display. Add as many as you like and swipe between them. There are
16 panel types and a set of built-in popups. Select one to see what it shows and how to set it up.

<table>
  <tr>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/backgrounds.html#clock"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/clock.png" alt="Clock on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/backgrounds.html#clock"><b>Clock</b></a><br>
      <sub>Time, date and weather, with quick buttons</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/backgrounds.html#clocktwo"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/clocktwo.png" alt="ClockTwo on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/backgrounds.html#clocktwo"><b>ClockTwo</b></a><br>
      <sub>The time in words</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/backgrounds.html#weather"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/weather.png" alt="Weather on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/backgrounds.html#weather"><b>Weather</b></a><br>
      <sub>Current weather and forecast</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/grouping.html#grid"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/grid.png" alt="Grid on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/grouping.html#grid"><b>Grid</b></a><br>
      <sub>Six entities as tiles</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/grouping.html#row"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/row.png" alt="Row on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/grouping.html#row"><b>Row</b></a><br>
      <sub>Five entities as rows with toggles and sliders</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#light"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/light.png" alt="Light on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#light"><b>Light</b></a><br>
      <sub>Brightness, color temperature, color, effects</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#media"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/media.png" alt="Media on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#media"><b>Media</b></a><br>
      <sub>Playback, volume, sources, album cover</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#climate"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/climate.png" alt="Climate on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#climate"><b>Climate</b></a><br>
      <sub>Target temperature, modes, fan, presets</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#cover"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/cover.png" alt="Cover on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#cover"><b>Cover</b></a><br>
      <sub>Open, stop, close and position</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#fan"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/fan.png" alt="Fan on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#fan"><b>Fan</b></a><br>
      <sub>Power, speed, presets, oscillation</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#vacuum"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/vacuum.png" alt="Vacuum on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#vacuum"><b>Vacuum</b></a><br>
      <sub>Start, dock, fan speed, locate</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#camera"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/camera.png" alt="Camera on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/entities.html#camera"><b>Camera</b></a><br>
      <sub>A camera's picture, kept current</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/tools.html#info"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/info.png" alt="Info on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/tools.html#info"><b>Info</b></a><br>
      <sub>Your own text, or a picture you draw, with shortcuts</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/tools.html#timer"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/timer.png" alt="Timer on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/tools.html#timer"><b>Timer</b></a><br>
      <sub>Countdown timer and stopwatch</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/tools.html#alarm"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/alarm.png" alt="Alarm on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/tools.html#alarm"><b>Alarm</b></a><br>
      <sub>Keypad to arm and disarm</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/tools.html#qr-code"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/qr.png" alt="QR Code on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/tools.html#qr-code"><b>QR Code</b></a><br>
      <sub>Guest Wi-Fi as a QR code</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/popups.html#notify"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/popup_notify.png" alt="Notification on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/popups.html#notify"><b>Notification</b></a><br>
      <sub>Popup for messages from Home Assistant</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/popups.html#select"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/popup_select.png" alt="Select on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/popups.html#select"><b>Select</b></a><br>
      <sub>Popup to choose from a list</sub>
    </td>
    <td align="center" valign="top" width="25%">
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/popups.html#unlock"><img src="https://raw.githubusercontent.com/happydasch/nspanel_haui/master/docs/assets/screens/landscape/popup_unlock.png" alt="Unlock on the display" width="180"></a><br>
      <a href="https://happydasch.github.io/nspanel_haui/user/panels/popups.html#unlock"><b>Unlock</b></a><br>
      <sub>PIN popup for protected panels</sub>
    </td>
  </tr>
</table>

- **Tap to control**: tap a light, media player, climate, cover, vacuum or alarm entity on a grid or
  row, and its full controls open as a popup.
- **Both layouts**: every panel exists for the landscape and the portrait display.
- **Pictures**: a camera panel keeps one camera's picture current on the display, a media panel draws
  the player's cover art, and
  [`show_image`](https://happydasch.github.io/nspanel_haui/user/actions.html#images-on-the-panel)
  draws an image on any page.
- **Protect a panel**: give any panel a PIN.

Browse [all panel types](https://happydasch.github.io/nspanel_haui/user/panels/index.html) or see
[every screen in both layouts](https://happydasch.github.io/nspanel_haui/user/screens.html).

## Documentation

The full documentation is at **[happydasch.github.io/nspanel_haui](https://happydasch.github.io/nspanel_haui/)**.

- **Start**: [Installation](https://happydasch.github.io/nspanel_haui/user/install.html) · [Quick start](https://happydasch.github.io/nspanel_haui/user/get-started.html) · [Updating](https://happydasch.github.io/nspanel_haui/user/update.html) · [Troubleshooting](https://happydasch.github.io/nspanel_haui/user/troubleshooting.html)
- **Editor**: [Overview](https://happydasch.github.io/nspanel_haui/user/editor/index.html) · [Device settings](https://happydasch.github.io/nspanel_haui/user/editor/device.html) · [Panels](https://happydasch.github.io/nspanel_haui/user/editor/panels.html) · [Items](https://happydasch.github.io/nspanel_haui/user/editor/items.html) · [Themes](https://happydasch.github.io/nspanel_haui/user/editor/themes.html)
- **Use**: [Gestures and display states](https://happydasch.github.io/nspanel_haui/user/editor/device.html#gestures) · [Actions](https://happydasch.github.io/nspanel_haui/user/actions.html) · [Dashboard card](https://happydasch.github.io/nspanel_haui/user/dashboard-card.html) · [Icons](https://happydasch.github.io/nspanel_haui/user/icons.html) · [Screens](https://happydasch.github.io/nspanel_haui/user/screens.html)
- **Develop**: [Development](https://happydasch.github.io/nspanel_haui/develop/development.html) · [Design](https://happydasch.github.io/nspanel_haui/develop/design.html) · [Communication](https://happydasch.github.io/nspanel_haui/develop/communication.html) · [ESPHome](https://happydasch.github.io/nspanel_haui/develop/esphome.html) · [Hub](https://happydasch.github.io/nspanel_haui/develop/hub.html) · [Nextion](https://happydasch.github.io/nspanel_haui/develop/nextion.html)

For custom firmware builds, see the
[ESPHome development instructions](https://happydasch.github.io/nspanel_haui/develop/esphome.html#installation).

> **Upgrading from 0.3.x or earlier?** Read the [upgrade guide](https://happydasch.github.io/nspanel_haui/user/update.html)
> first. Saved panels do not migrate, and settings stored in config entries by 0.3.2 or earlier are not
> carried over. See [editor storage](https://happydasch.github.io/nspanel_haui/user/editor/index.html#saving-and-storage).

## Credits

Inspired by [NSPanel Lovelace UI](https://github.com/joBr99/nspanel-lovelace-ui) by @joBr99 and
[NSPanel HA Blueprint](https://github.com/Blackymas/NSPanel_HA_Blueprint) by @Blackymas.

See the [GitHub contributors](https://github.com/happydasch/nspanel_haui/graphs/contributors)
for everyone who contributed. Special thanks to @jameshiscott, who contributed the
[live preview and the Nextion simulator](docs/user/editor/README.md#the-live-preview).

Third-party licenses and notices are in [licenses/](licenses/README.md).
