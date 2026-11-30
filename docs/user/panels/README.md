---
title: Panel Types
description: Every panel type, popup and system panel at a glance
---

# Panel Types

A panel is one screen on the display. There are 16 panel types you can add, plus built-in popups and
system panels. The **Add panel** catalog groups the types under **Backgrounds**, **Entities**,
**Grouping** and **Tools**, and also offers **Extend a popup** and **Copy an existing panel**.

| Group | Types | Good for |
|-------|-------|----------|
| [Backgrounds](backgrounds.md) | [Weather](backgrounds.md#weather), [Clock](backgrounds.md#clock), [ClockTwo](backgrounds.md#clocktwo) | A home panel or a screensaver |
| [Grouping](grouping.md) | [Grid](grouping.md#grid), [Row](grouping.md#row) | Several entities at once |
| [Entities](entities.md) | [Light](entities.md#light), [Media](entities.md#media), [Vacuum](entities.md#vacuum), [Cover](entities.md#cover), [Fan](entities.md#fan), [Climate](entities.md#climate), [Camera](entities.md#camera) | One entity in full |
| [Tools](tools.md) | [Timer](tools.md#timer), [QR Code](tools.md#qr-code), [Alarm](tools.md#alarm), [Info](tools.md#info) | A special task |

[Popups and system panels](popups.md) open on top of a panel or are always there. The
[screens overview](../screens.md) shows every panel in both layouts, and
[adding a panel](../editor/panels.md) explains where a panel goes.

## Keys

Every panel and popup has a key, used by an item's `popup_key`, a gesture's **Action** and the
[`nspanel_haui.open_panel`](../actions.md#nspanel_hauiopen_panel) action. A panel you add gets its own
key, which the editor shows; the built-in ones are fixed:

| Popup | Key | System panel | Key |
|-------|-----|--------------|-----|
| Light | `popup_light` | Blank | `sys_blank` |
| Media player | `popup_media_player` | System | `sys_system` |
| Vacuum | `popup_vacuum` | Settings | `sys_settings` |
| Cover | `popup_cover` | About | `sys_about` |
| Fan | `popup_fan` | | |
| Climate | `popup_climate` | | |
| Alarm | `popup_alarm` | | |
| Camera | `popup_camera` | | |
| Timer | `popup_timer` | | |
| Notify | `popup_notify` | | |
| Select | `popup_select` | | |
| Unlock | `popup_unlock` | | |
