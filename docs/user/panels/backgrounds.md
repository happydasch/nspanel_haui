---
title: Background Panels
description: Weather, Clock and ClockTwo — full-screen panels without header buttons
---

# Background Panels

Full-screen panels without header buttons that work well as the home panel or the idle panel. All
three draw a picture as their background; nothing changes until you turn on an option, except the
clock itself.

## Weather

<img src="../../assets/screens/landscape/weather.png" alt="weather panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/weather.png" alt="weather panel, portrait" width="142" height="213">

Current weather, the time and date, optionally a forecast, and up to two more values below it.

| Option | Default | Description |
|--------|---------|-------------|
| **Item** | — | The weather entity. Optional; without one the panel shows the time and date, with no weather or forecast. |
| **Info items** | — | Up to 2 entities shown below the weather, for example indoor temperature, humidity or CO2. |
| **Background** | Dark Color | **Dark Color**, **Light Color** or a decorative picture. |
| **Forecast type** | Off | **Off**, **Daily** or **Hourly**. A daily row is labelled with its weekday, an hourly row with the time. |
| **Show weather** | On | Show the large weather icon. |
| **Show temperature** | On | Show the temperature. |
| **Show home temperature** | Off | Show the inside temperature next to the weather. |
| **Inside temperature sensor** | Built-in sensor | Empty uses the NSPanel's built-in temperature sensor. |
| **Weather icon color** | Color | **Color** colours the icons by condition, **Monochrome** uses the text colour. |
| **Show notifications** | On | Use the weather icon as the notification bell. |

With **Show notifications** on, the weather icon turns into a bell while notifications are waiting: it
blinks while they are new, stays visible without blinking once you have seen them but not dismissed
them, and opens them when tapped. The forecast shows up to 5 entries; fewer leave the remaining places
empty, and a failed update keeps the last forecast. A daily row shows the day's high with its low
below it, and each row's icon follows that entry's condition, including `clear-night`.

## Clock

<img src="../../assets/screens/landscape/clock.png" alt="clock panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/clock.png" alt="clock panel, portrait" width="142" height="213">

The time and date in large letters, optionally the weather and up to 6 buttons.

| Option | Default | Description |
|--------|---------|-------------|
| **Item** | — | A weather entity. Optional; needed for the weather options. |
| **Background** | Dark Color | See [background](#background). |
| **Show weather** | On | Show the weather icon. |
| **Show temperature** | On | Show the temperature and air pressure. |
| **Show home temperature** | Off | Show the inside temperature next to the weather. |
| **Inside temperature sensor** | Built-in sensor | Empty uses the NSPanel's built-in temperature sensor. |
| **Weather icon color** | Color | **Color** colours the icon by condition, **Monochrome** uses the text colour. |
| **Items** | — | Up to 6 entities shown as buttons at the bottom. |
| **Info items** | — | Up to 2 entities, each drawn as its icon and value under the weather block; its **Icon** and **Value** fields decide what is shown. |
| **Show notifications** | On | Show the notification bell. |

## Cycle cards

The time area of the Weather and Clock panels can switch between cards: the time, the date,
temperatures and values of your entities. Each card is shown for a few seconds and the first card
stays a little longer before the round starts again. On the Clock you can **tap the time area** to
skip to the next card; on the Weather panel you cannot. Only the time card is on by default.

| Option | Default | Description |
|--------|---------|-------------|
| **Show time** | On | The time with the date below it |
| **Show date** | Off | A separate date card: the weekday and the day (for example "Thu 16") with the clock date format below |
| **Show outside temperature** | Off | The temperature of the weather entity; skipped when the panel has no weather entity |
| **Show inside temperature** | Off | The inside temperature, from the **Inside temperature sensor** |
| **Card entities** | — | Up to 4 entities as extra cards: the value in large letters, the entity's name below. Change them with the item's **Name** and **Value** fields. |
| **Seconds per card** | 5 | How long each card is shown |
| **First card pause** | 15 | How long the first card stays after a full round, in seconds |

- The time card always shows the date below the time; **Show date** adds a *separate* date card.
- With no card turned on, the time card is shown.
- **Cards always fit.** A value that is too wide is shortened step by step: a 12-hour time loses
  AM/PM, `21°C` becomes `21°`, `21.456 °C` becomes `21.5°C` and then `21°C`. If that is not enough a
  smaller font is used, and only a value too wide for the smallest font is cut and ends in `..`.
- The card on screen is drawn again as soon as its value changes.

## ClockTwo

<img src="../../assets/screens/landscape/clocktwo.png" alt="clocktwo panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/clocktwo.png" alt="clocktwo panel, portrait" width="142" height="213">

A word clock: a grid of letters lights up the words that spell the time, for example "IT IS HALF PAST
TWELVE". The time is rounded to 5 minutes; four dots show the extra minutes.

| Option | Default | Description |
|--------|---------|-------------|
| **Background** | Dark Color | See [background](#background). |
| **Clock language** | English | English, German or Polish. |
| **Show AM/PM** | Off | Show AM or PM. English only. |
| **Show intro text** | On | Always show the intro words ("IT IS"). |
| **Show intro text on full hour** | Off | Show the intro words on full hours. |
| **Off-letter color**, **Active letter color**, **Special letter color** | empty | Your own colours for the letters. Empty uses the colours of the background or the selected theme. |
| **Show notifications** | On | Show the notification bell. |

Without your own letter colours, the lit words take the text colour of the picture and the unlit
letters sit a fixed small step off the page as a soft watermark, far from the time — a contrast of
1.4:1 on a light picture and the card tone on a dark one, so every theme gets the same quiet backdrop.

## Background

Choose **Dark Color** (the default), **Light Color** or a decorative picture. Text and icons always use
the colours that are readable on the picture the panel is drawn on. For a background that changes, for
example at night, choose **Template…**; see
[background pages](../editor/themes.md#background-pages) for all pictures and an example.

## Leaving these panels

They have no header buttons, so either swipe left or right from a screen edge, or turn on **Long press
to go back** in the *Advanced* section: holding a finger anywhere for about a second goes back to the
previous panel, or to the home panel. See [standard fields](../editor/panels.md#the-panel-editor).
