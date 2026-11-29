---
title: Panel Info
description: Info panel — your own text or picture, with the panel's shortcuts under it
---

# Panel Info

<img src="../../assets/screens/landscape/info.png" alt="info panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/info.png" alt="info panel, portrait" width="142" height="213">

## About

The info panel shows something you write yourself: a text or a picture, filling the
page above a row of shortcut buttons.

It is the panel for the things that do not belong to an entity: the house rules, the
Wi-Fi password, a floor plan, the notice for the person watering the plants. Nothing
on it changes by itself, so it works as a navigation panel like any other and as the
idle panel of a device.

## How to configure

| Option | Default | Description |
|--------|---------|-------------|
| **Content** | | A text, or a picture — see below. |
| **Shortcuts** | | Up to six entities shown as buttons under the text area. Tap one to switch it, or to open its panel. |

**Content** is one thing per panel: a text, written over as many lines as you like —

```text
Quiet hours after 22:00.
Bins go out on Tuesday evening.
```

— or, when its line starts with `image:`, the rest of that line is a picture's
address:

```text
image: /local/hallway.jpg
```

- `/local/hallway.jpg` is a file in the `www` folder of your Home Assistant
  configuration, which Home Assistant already publishes at `/local`.
- `https://…` is a picture anywhere on the network.
- `text:` marks a text explicitly, for a text that would otherwise start with
  `image:`.
- A picture is drawn at the panel's picture area, cropped to fill it. The display
  draws it once, when the panel is shown, so a panel you leave and return to is drawn
  again.
- A text and a picture cannot share the page: it shows one thing, so a **Content**
  that holds both shows its first line and says so in the log. Give the picture its
  own info panel.

## How it behaves

- **The text is fitted, once.** The panel picks the largest font that holds the whole
  text. A text longer than the area at the smallest font is cut after the first screen
  and says so in the log — a second info panel holds the rest.
- **A picture arrives in two passes.** A coarse version of it is drawn first —
  the picture as big blocks, in the first slice of the draw — and the sharp one
  is painted over it, so the area shows something within a fraction of a second
  instead of staying empty for the two to five seconds the finished picture
  takes over the display link. Nothing of the coarse version survives; it is
  covered block for block. A media player's cover art is drawn the same way,
  and a camera's first snapshot in three such layers.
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

The panel uses the display's own **info page**: its big text area holds the text or the
picture, and the six buttons of the row below it are the panel's **Shortcuts**. Without
shortcuts the row stays hidden.

## See also

- [Layouts and pages](../editor/panels.md) — where a panel goes, and what it can be
  combined with.
- [Background pages](../editor/themes.md#background-pages) — a picture behind the
  whole panel instead of one page of it.

