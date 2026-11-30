---
title: Panel Info
description: Info panel — your own pages of text or pictures, with the panel's shortcuts under it
---

# Panel Info

<img src="../../assets/screens/landscape/info.png" alt="info panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/info.png" alt="info panel, portrait" width="142" height="213">

## About

The info panel shows what you write yourself — pages of text or pictures, filling the
page above a row of shortcut buttons.

It is the panel for the things that do not belong to an entity: the house rules, the
Wi-Fi password, a floor plan, the notice for the person watering the plants. Nothing
on it changes by itself, so it works as a navigation panel like any other and as the
idle panel of a device.

## How to configure

| Option | Default | Description |
|--------|---------|-------------|
| **Pages** | Two demo pages | One page per entry: a text, or a picture from an address or a file. |
| **Shortcuts** | | Up to six entities shown as buttons under the text area. Tap one to switch it, or to open its panel. |

Every entry under **Pages** is one page of the panel, and the panel shows one at a
time. A panel you have not written yet starts on two demo pages — a text, and the page
that explains the next-page button — which you replace with your own.

A **text** page holds as many lines as you like, and they stay together:

```text
Quiet hours after 22:00.
Bins go out on Tuesday evening.
```

A text also draws **icons**: write an icon's name the way Home Assistant writes it, and
the panel shows the icon in its place.

```text
mdi:lightbulb The hall light is on a timer.
mdi:weather-sunset Set the bins out before dusk.
```

Any of the [icons the display carries](../icons.md) works — those are the names the
cheatsheet lists — and an icon is measured like the square it is, so the text around it
still fits. A name the display has no glyph for stays as you wrote it and is mentioned
in the log, so a typo shows up as `mdi:lightbulb-offf` rather than as a strange picture.

A **picture** page holds an address, or a file you pick in the editor:

- **Choose a file** uploads it to Home Assistant and puts the address it got in the
  field. The file is kept in `nspanel_haui/images` in your configuration folder and
  served back at `/api/nspanel_haui/image/<name>`, so the panel fetches it from there
  and it survives a restart; a file stays there until you delete it. Home Assistant has
  to know its own address (Settings → System → Network) for the panel to reach it — the
  same address a `/local/…` path needs.
- `https://…` is a picture anywhere on the network.
- `/local/hallway.jpg` is a file in the `www` folder of your Home Assistant
  configuration, which Home Assistant already publishes at `/local`.

The arrows on a page put the pages in order, and the bin removes one. A picture is
drawn at the panel's picture area, cropped to fill it; the display draws it when the
page is shown, so a page you leave and return to is drawn again.

## How it behaves

- **One page at a time.** A panel with more than one page shows the next-page button in
  the header's inner right slot, where the notification indicator otherwise sits, and it
  turns to the next page — wrapping from the last back to the first. The panel is left on
  the page it was turned to, so coming back to it brings that page back.
- **Every text is fitted on its own.** The panel picks the largest font that holds that
  page's text, so a short page stays large beside a long one. A text longer than the
  area at the smallest font is cut after the first screen and says so in the log — give
  the rest its own page.
- **A picture arrives in steps that halve.** 16-pixel blocks first — in the first slice
  of the draw — then 8, then 4, and the sharp picture painted over them, so the area
  shows something within a fraction of a second instead of staying empty for the two to
  nine seconds the finished picture takes over the display link. Each step is blocks and
  never stripes: a rectangle of one shade grows down as far as the picture allows instead
  of stopping at a row. The area is cleared once, by that first pass: each pass after it
  repaints the blocks that are visibly off and leaves the rest, so the picture sharpens
  instead of blinking back to a flat colour in between. The layers cost the picture
  nothing either, because they only use rectangles its own plan leaves over. A media
  player's cover art is drawn the same way, and a camera's first snapshot in the same
  kind of layers.
- **A picture names itself until it is there.** Fetching takes a moment, and the
  display then paints the picture over that name. A picture that cannot be loaded or
  fetched leaves its name up and logs a warning, so the page never lies about what it
  shows.
- **A card and a thumbnail show the name, not a picture.** A panel card is a render
  replayed in the browser and does not fetch anything, so a picture shows the name of
  the picture there. The panel itself draws it.
- **A picture needs a current firmware.** The picture is drawn with the firmware's
  own draw action. A panel whose firmware predates it shows the picture's name and
  says so once in the log; updating the firmware brings the picture.

The panel uses the display's own **info page**: its big text area holds the current page
— a text, or a picture drawn into it — and the six buttons of the row below it are the
panel's **Shortcuts**. Without shortcuts the row stays hidden.

## See also

- [Layouts and pages](../editor/panels.md) — where a panel goes, and what it can be
  combined with.
- [Background pages](../editor/themes.md#background-pages) — a picture behind the
  whole panel instead of one page of it.

