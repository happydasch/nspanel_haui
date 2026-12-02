---
title: Tool Panels
description: Timer, QR Code, Alarm and Info — panels for a special task
---

# Tool Panels

## Timer

<img src="../../assets/screens/landscape/timer.png" alt="timer panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/timer.png" alt="timer panel, portrait" width="142" height="213">

A countdown timer and a stopwatch. It needs no Home Assistant entity and keeps running while you look
at other panels: **Countdown** counts down from a set time to `00:00`, **Stopwatch** counts up from
`00:00`.

| Option | Default | Description |
|--------|---------|-------------|
| **Show notification on finish** | Off | Show a notification popup when the countdown ends. |

When the countdown ends, the alert sound plays if the device setting `sound_on_notification` is on.

| Control | Description |
|---------|-------------|
| **Time** | Minutes and seconds (`MM:SS`) in large digits |
| **Up / down arrows** | Set each of the four digits before you start |
| **Start** | Starts the timer; while it runs the button pauses, while paused it continues |
| **Stop** | Stops the running timer; pressed again while stopped, it sets the time back to `00:00`. Inactive at `00:00`. |
| **Stop in the header** | Stops the timer; shown only while it runs |

The timer runs in Home Assistant, not on the display: it survives a display restart but is lost when
Home Assistant or the integration restarts. Because it has no entity, open it as a popup
(`popup_timer`) from an item — set the item's `popup_key`, or add a `navigate` item with
`popup_timer`. See [items](../editor/items.md#override-a-default-popup).

## QR Code

<img src="../../assets/screens/landscape/qr.png" alt="qr panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/qr.png" alt="qr panel, portrait" width="142" height="213">

A QR code that guests scan to join your Wi-Fi: a large code on its own, or a smaller code with the
network name and password beside it.

| Option | Default | Description |
|--------|---------|-------------|
| **WiFi SSID** | | The name of the Wi-Fi network. Required. |
| **WiFi password** | | The password of the network. |
| **Show big code** | Off | Open the panel with the large code. |
| **Show network info** | On | Show the network name and password as text beside the small code. |
| **Text items** | — | Up to 2 entities whose values are shown beside the small code; they replace the network name and password. |

The code is built from the name and the password in the standard Wi-Fi format
`WIFI:S:<SSID>;T:WPA;P:<PASSWORD>;;`.

- **Tap the code** to switch between the large and the small size; the zoom button in the header does
  the same.
- **The idle page waits** while the large code is shown, so guests have time to scan it, and the
  display stays lit instead of dimming underneath the phone. The small code dims like any other panel.
- An item value longer than 19 characters continues on a second line.

## Alarm

<img src="../../assets/screens/landscape/alarm.png" alt="alarm panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/alarm.png" alt="alarm panel, portrait" width="142" height="213">

A keypad for an `alarm_control_panel` entity and up to 4 buttons for its arm modes.

| Option | Description |
|--------|-------------|
| **Item** | The `alarm_control_panel` entity. Required. |
| **Keypad font size** | Font of the keypad, 0–7. Default `2`. |
| **Keypad button background**, **Keypad text color** | Your own keypad colours. Empty uses the selected theme. |
| **Hidden arm modes** | Arm modes that are not offered, even if the entity supports them. |
| **Show action icons** | Show an icon in front of each action when there is room. |
| **Arm and disarm button colors** | Four fields — **Arm button text color**, **Arm button background**, **Disarm button text color** and **Disarm button background** — for the action buttons. Empty uses the selected theme. |

| Part | Description |
|------|-------------|
| **Title** | The alarm state, for example "Disarmed", "Armed Home" or "Triggered". While you type a code it shows dots. |
| **Shield icon** | In the header: red when armed, green when disarmed, amber while arming or pending. |
| **Keypad** | The digits 0–9, **CLR** (clear everything) and **DEL** (delete the last digit). |
| **Action buttons** | **Disarmed** or an unknown state: up to 4 arm modes in this order — Home, Away, Night, Vacation, Bypass — and only those the entity supports; if it reports none, Home, Away and Night are offered. **Any other state:** one **Disarm** button. |

If the entity uses a code, the code is needed to disarm and also to arm unless the entity says
otherwise. Pressing an action without the needed code does nothing and keeps what you typed; after an
action, or when the alarm state changes, the typed code is cleared.

## Info

<img src="../../assets/screens/landscape/info.png" alt="info panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/info.png" alt="info panel, portrait" width="142" height="213">

Pages of text or pictures that you write yourself, above a row of shortcut buttons — for the things
that do not belong to an entity: the house rules, the Wi-Fi password, a floor plan.

| Option | Default | Description |
|--------|---------|-------------|
| **Pages** | Two demo pages | One page per entry: a text, or a picture from an address or a file. A text page has its own **Text size**: `Auto` (the largest of three fonts its text fits in) or `Large`, `Medium`, `Small`. |
| **Shortcuts** | | Up to six entities shown as buttons under the text area; tap one to switch it, or to open its panel. |

A new panel starts on two demo pages — a text, and the page that explains the next-page button — which
you replace with your own. An Info panel takes as many pages as you need: **+ Add text page** and
**+ Add picture page** add one each, the count beside **Pages** follows them, and the **Content**
heading counts them too. The arrows put the pages in order and the bin removes one.

A **text** page holds as many lines as you like, and they stay together. It also draws **icons**: write
a name the way Home Assistant writes it, and the panel shows the icon in its place.

```text
Quiet hours after 22:00.
mdi:lightbulb The hall light is on a timer.
```

Any of the [icons the display carries](../icons.md) works, and an icon is measured like the square it
is, so the text around it still fits. A name the display has no glyph for stays as you wrote it and is
mentioned in the log, so a typo shows up as `mdi:lightbulb-offf` rather than as a strange picture.

A **picture** page holds one of:

- **Choose a file** — uploads it and puts its address in the field. The file is kept in
  `nspanel_haui/images` in your configuration folder and served back at
  `/api/nspanel_haui/image/<name>`, so it survives a restart and stays until you delete it. Home
  Assistant has to know its own address (**Settings → System → Network**) for the panel to reach it,
  the same address a `/local/…` path needs.
- `https://…` — a picture anywhere on the network.
- `/local/hallway.jpg` — a file in the `www` folder of your configuration.

A picture is drawn at the panel's picture area, cropped to fill it, and drawn again each time the page
is shown.

- **One page at a time.** A panel with more than one page shows the next-page button in the header's
  inner right slot, where the notification indicator otherwise sits, and turns through the pages,
  wrapping from the last to the first. The panel stays on the page it was turned to.
- **Every text is fitted on its own**, at the largest font that holds that page's text — unless the
  page's **Text size** pins one of the three fonts (48, 32 or 24 px), which then applies to that page
  only. A text longer than the area at its size is cut after the first screen and says so in the log —
  give the rest its own page.
- **A picture arrives in steps that halve**: 16-pixel blocks first, then 8, then 4, then the sharp
  picture, so the area shows something within a fraction of a second instead of staying empty for the
  two to nine seconds the finished picture takes. The area is cleared once, by the first pass, so the
  picture sharpens instead of blinking back to a flat colour.
- **Nothing is written over a picture.** The page's text area goes while the picture is drawn — no
  name, no address — and stays empty if the picture cannot be loaded, which is logged as a warning. A
  card or thumbnail shows the same picture: the hub plans it before that render starts, so its
  picture page is not empty.
- **A picture needs a current firmware**, whose own draw action paints it. An older panel shows an
  empty page and says so once in the log.
