---
title: Background Panels
description: Weather, Clock and ClockTwo — full-screen panels without header buttons
---

# Background Panels

Full-screen panels without header buttons that work well as the home panel or the idle panel. All
three draw a picture as their background; the Weather and Clock panels read out the time and both
temperatures without any setup, and every further reading is yours to add.

## Weather

<img src="../../assets/screens/landscape/weather.png" alt="weather panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/weather.png" alt="weather panel, portrait" width="142" height="213">

Current weather, the time and date, the inside and outside temperature, optionally a forecast, and
two lines of readings you fill in.

| Option | Default | Description |
|--------|---------|-------------|
| **Item** | — | The weather entity. Its icon is the big one, and its temperature is the outside temperature. Optional; without one the panel shows the time, the date and your entries. |
| **Top line** | — | Up to 2 entries on the line beside the weather icon, each an icon and a value. |
| **Date line** | — | Up to 2 entries before the date, each an icon and a value. |
| **Background** | Dark Color | See [background](#background). |
| **Forecast type** | Off | **Off**, **Daily** or **Hourly**. A daily row is labelled with its weekday, an hourly row with the time. |
| **Show weather** | On | Show the large weather icon. |
| **Weather icon color** | Color | **Color** colours the icons by condition, **Monochrome** uses the text colour. |
| **Show notifications** | On | Use the weather icon as the notification bell. |
| **Outside temperature sensor** | The weather entity | The sensor the outside temperature reads. |
| **Inside temperature sensor** | The panel's own sensor | The sensor the inside temperature reads. |

With **Show notifications** on, the weather icon turns into a bell while notifications are waiting: it
blinks while they are new, stays visible without blinking once you have seen them but not dismissed
them, and opens them when tapped. The forecast shows up to 5 entries; fewer leave the remaining places
empty, and a failed update keeps the last forecast. A daily row shows the day's high with its low
below it, and each row's icon follows that entry's condition, including `clear-night`.

Each entry of a line is drawn as its icon and its value, so the line reads `21°C  48%`; a reading is
rounded the way Home Assistant shows the entity (see [Items](../editor/items.md#fields) for **Decimals**),
and what does not fit is cut and ends in `..`. A line is hidden while it has nothing to show. Add any
entity as an entry to read its state there, and give an entry a **Value** template to show something an
entity does not state directly, such as `{{ state_attr('weather.home', 'pressure') }} hPa`. In portrait
the top line is right-aligned beside the icon, so it grows towards the icon as it fills.

The date line is drawn in capitals only, date and entries alike: `21°C  MONDAY, 01.01.`. Its box sits on
the large text's own box — above the time in landscape, below it in portrait — and a lowercase letter
reaches below its line, so a descender such as the tail of a `y` would be drawn into the time. The time
keeps the case it is read in and is drawn at most in font 6 while it holds a lowercase letter, which
keeps its own tail inside the widget.

## Clock

<img src="../../assets/screens/landscape/clock.png" alt="clock panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/clock.png" alt="clock panel, portrait" width="142" height="213">

The time and date in large letters, the inside and outside temperature, optionally the weather and up
to 6 buttons.

| Option | Default | Description |
|--------|---------|-------------|
| **Item** | — | A weather entity. Optional; needed for the weather icon and the outside temperature. |
| **Background** | Dark Color | See [background](#background). |
| **Show weather** | On | Show the weather icon. |
| **Weather icon color** | Color | **Color** colours the icon by condition, **Monochrome** uses the text colour. |
| **Items** | — | Up to 6 entities shown as buttons at the bottom, each with its current value in the label under the icon. Tapping anywhere on a shortcut — icon or label — switches the entity or opens its panel. |
| **Icon background** | On | A plate behind the shortcut row, so its icons stand out from the picture. It appears as soon as one shortcut is shown and goes with the last one. |
| **Top line** | — | Up to 2 entries on the line above the date, each an icon and a value. |
| **Small line** | — | Up to 2 entries on the smaller line under the Top line, each an icon and a value. |
| **Date line** | — | Up to 2 entries before the date, each an icon and a value. |
| **Show notifications** | On | Show the notification bell. |
| **Outside temperature sensor** | The weather entity | The sensor the outside temperature reads. |
| **Inside temperature sensor** | The panel's own sensor | The sensor the inside temperature reads. |

The three lines work as they do on the [Weather](#weather) panel: each entry is an icon and a value, and
a line with nothing to show is hidden. The **Top line** and the **Small line** are the same width, at the
page's left edge; the small one draws in the smaller font and keeps its own entries, so the clock can
show four readings above the time.

## Cycle cards

The time area of the Weather and Clock panels switches between cards: the time, the date, the outside
temperature, the inside temperature and the values of your entities. Each card is shown for a few
seconds and the first card stays a little longer before the round starts again. On the Clock you can
**tap the time area** to skip to the next card; on the Weather panel you cannot. A new panel shows the
time and both temperatures; a panel with a single card never cycles.

| Option | Default | Description |
|--------|---------|-------------|
| **Show time** | On | The time with the date below it |
| **Show date** | Off | A separate date card: the weekday and the day (for example "Thu 16") with the clock date format below |
| **Show outside temperature** | On | The outside temperature, from the sensor below or the weather entity |
| **Show inside temperature** | On | The inside temperature, from the sensor below |
| **Outside temperature sensor** | The weather entity | The sensor the outside card reads; empty uses the weather entity's temperature |
| **Inside temperature sensor** | The panel's own sensor | The sensor the inside card reads; empty uses the NSPanel's own sensor |
| **Card entities** | — | Up to 4 entities as extra cards: the value in large letters, the entity's name below. Change them with the item's **Name** and **Value** fields. |
| **Seconds per card** | 5 | How long each card is shown |
| **First card pause** | 15 | How long the first card stays after a full round, in seconds |

- A temperature card prints the unit its sensor reports, so a sensor in °F reads in °F.
- The time card always shows the date below the time; **Show date** adds a *separate* date card.
- With no card turned on, the time card is shown.
- The card's big text keeps the case of its value: the date card draws `Mon 16`, an entity card's value
  `heating` stays lower case. The line paired with it is drawn in capitals only, the date line under or
  above the time included (`MONDAY, 01.01.`): its box overlaps the big text's, so a lowercase descender
  would be drawn into the other line's text. A big text holding a lowercase letter is drawn at most in
  font 6, which leaves that descender inside its own widget. The entries on the **Top line** keep their
  own case.
- **Cards always fit.** A value that is too wide is shortened step by step: a 12-hour time loses
  AM/PM, `21°C` becomes `21°`, `21.456 °C` becomes `21.5°C` and then `21°C`. If that is not enough a
  smaller font is used, and only a value too wide for the smallest font is cut and ends in `..`.
- The card on screen is drawn again as soon as its value changes.

## ClockTwo

<img src="../../assets/screens/landscape/clocktwo.png" alt="clocktwo panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/clocktwo.png" alt="clocktwo panel, portrait" width="142" height="213">

A word clock: a grid of letters lights up the words that spell the time, for example "IT IS HALF PAST
TWELVE". The time is rounded to 5 minutes; four dots show the extra minutes. German counts to the
coming half hour — *ES IST FÜNF VOR HALB ZWEI* at 1:25 and *ES IST FÜNF NACH HALB ZWEI* at 1:35 — says
*VIERTEL VOR* on the three-quarter mark and *EIN UHR* on the full hour.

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

Every choice but **Seasonal** is a picture of the display firmware: **Dark Color** (the default) and
**Light Color** are the plain fills, **Modern**, **Cool Glow**, **Warm Glow** and **Dusk** are
gradients, and **Dog 1**, **Dog 2** and **Cat** are drawings. Text and icons always use the colours
that are readable on the picture the panel is drawn on; see
[background pages](../editor/themes.md#background-pages) for a preview of every picture.

**Seasonal** draws each season twice, by day and by night, and puts a **Season** and a **Day or
night** selector under **Background**. Both start on **Auto** — the season of the month, which flips
with the half of the world Home Assistant is set up in, and the half of the day the sun is up for.
Pinning one keeps that season or that half of the day while the other still follows its own source,
and with both on **Auto** the panel draws itself again when the picture changes, so a clock left on
the wall turns to its night scene in the evening without a touch. For a background that follows
anything else, for example your own alarm, choose **Template…**; see
[background pages](../editor/themes.md#background-pages) for the selectors, the pictures and an
example.

## Leaving these panels

They have no header buttons, so either swipe left or right from a screen edge, or turn on **Long press
to go back** in the *Advanced* section: holding a finger anywhere for about a second goes back to the
previous panel, or to the home panel. See [standard fields](../editor/panels.md#the-panel-editor).
