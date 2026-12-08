---
title: Popups and System Panels
description: The popups that open over a panel and the panels that are always there
---

# Popups and System Panels

## Popups

Popups open on top of the current panel and close again. They are built in; you do not add them, and
any of them can be changed for a device with **Add panel → Extend a popup**.

The entity popups — `popup_light`, `popup_media_player`, `popup_vacuum`, `popup_cover`, `popup_fan`,
`popup_climate`, `popup_alarm`, `popup_camera` — show one entity's controls in the panel of its type;
see [entity panels](entities.md). Tapping such an entity on a grid, row or other panel opens its popup,
and a timer item opens `popup_timer`.

| Popup | Key | Opens when |
|-------|-----|------------|
| [Notify](#notify) | `popup_notify` | A notification is shown |
| [Select](#select) | `popup_select` | You choose from a list, for example a fan speed or a preset |
| [Unlock](#unlock) | `popup_unlock` | You open a panel that has a PIN |

### Notify

<img src="../../assets/screens/landscape/popup_notify.png" alt="notify popup, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/popup_notify.png" alt="notify popup, portrait" width="142" height="213">

A title, a message, an optional icon and a **Dismiss** button. It opens right away for a notification
sent with `force_show` or `persistent`, or when you tap the notification indicator. See
[notifications](../actions.md#notifications) for how they behave and
[`send_notification`](../actions.md#nspanel_hauisend_notification) for how to send one.

| Part | Description |
|------|-------------|
| **Title** | A title that is too long is cut and ends in `..` |
| **Icon** | Shown only when the notification has one, beside the text (above it in portrait), in its `icon_color` or the theme's text colour |
| **Message** | Without an icon it uses the whole area, so more text fits; `\n` starts a new line |
| **Picture** | A notification sent with an `image` or a `camera` shows it in place of the message, beside the icon or over the whole area without one. A camera streams while the popup is open, or shows one snapshot when the notification asks for a still. See [pictures in a notification](../actions.md#pictures-in-a-notification). |
| **Dismiss** | Removes the notification; closing the popup in another way keeps it waiting |

The popup picks the largest of three font sizes at which the whole message fits on one page; set
`text_size` (1–3) to choose the size yourself. A message that does not fit even in the small font is
split into pages: the title then shows a counter such as `(1/3)` and a header button opens the next
page. Pages never change on their own. A notification with a picture has no pages: the picture takes
the body area and the counter goes with the message.

### Select

<img src="../../assets/screens/landscape/popup_select.png" alt="select popup, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/popup_select.png" alt="select popup, portrait" width="142" height="213">

A list to choose from. Tap an entry to select it: the popup closes and the choice is applied. The entry
in force is filled with the accent colour, so a reopened list shows what is chosen. In lists that allow
more than one choice a tap turns an entry on or off — the filled entry marks the pick and the title
counts the picks — and the check button in the header applies them and closes the list, while the up
button leaves it without choosing anything. A button in the header opens the next page of a long list.

### Unlock

<img src="../../assets/screens/landscape/popup_unlock.png" alt="unlock popup, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/popup_unlock.png" alt="unlock popup, portrait" width="142" height="213">

Asks for a PIN before a protected panel opens. Enter a number in a panel's **Panel pin** field and the
panel asks for it from then on. The popup shows the title of the locked panel (or **Unlock**), a keypad
and an **Unlock** button that becomes active with the right PIN.

It carries the header buttons of the panel it protects — previous, home and next in front of a
navigation panel; up, home and close in front of a stacked one — so you can move on without unlocking.
Closing it never opens the locked panel; in front of a locked navigation panel, closing goes to the
home panel. See [stacked panels](../editor/panels.md#stacked-panels-and-popups).

## System panels

Always there, no configuration, cannot be changed or listed.

| Panel | Key | Shows |
|-------|-----|-------|
| [Blank](#blank) | `sys_blank` | Nothing |
| [System](#system) | `sys_system` | A message while the panel connects or has lost its connection |
| [Settings](#settings) | `sys_settings` | Brightness sliders |
| [About](#about) | `sys_about` | Versions and the IP address |

### Blank

<img src="../../assets/screens/landscape/sys_blank.png" alt="blank panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/sys_blank.png" alt="blank panel, portrait" width="142" height="213">

Shows nothing. Add it to the [idle panels](../editor/device.md#home-idle) for an empty screen instead
of a screensaver; the display itself keeps running as usual.

### System

<img src="../../assets/screens/landscape/sys_system.png" alt="system panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/sys_system.png" alt="system panel, portrait" width="142" height="213">

What you see while the panel is not ready: on the first start a QR code that leads to this
documentation, and without a connection to Home Assistant a message in the device's language.

### Settings

<img src="../../assets/screens/landscape/sys_settings.png" alt="settings panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/sys_settings.png" alt="settings panel, portrait" width="142" height="213">

Two brightness sliders — the brightness when the display is on and when it is dimmed — that apply when
you release them. Swipe down from the top edge to open it. Everything else is in
[device settings](../editor/device.md).

### About

<img src="../../assets/screens/landscape/sys_about.png" alt="about panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/sys_about.png" alt="about panel, portrait" width="142" height="213">

The device name, its IP address and three versions: **Display (TFT)**, the file installed on the
screen; **Firmware (YAML)**, the ESPHome build; **Integration**, the Home Assistant integration. Swipe
up from the bottom edge to open it.
