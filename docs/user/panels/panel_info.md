---
title: Panel Info
description: Info panel — your own pages of text or a picture, turned with the panel's arrows
---

# Panel Info

<img src="../../assets/screens/landscape/info.png" alt="info panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/info.png" alt="info panel, portrait" width="142" height="213">

## About

The info panel shows pages you write yourself. Every page is either a piece of text or a picture, and the panel shows one page at a time — the panel's own two arrows turn them, and the header's title carries a `(page/total)` counter.

It is the panel for the things that do not belong to an entity: the house rules, the Wi-Fi password, a floor plan, the notice for the person watering the plants. Nothing on it changes by itself, so it works as a navigation panel like any other and as the idle panel of a device.

## How to configure

| Option | Default | Description |
|--------|---------|-------------|
| **Pages** | | One page per line — see below. |

A page is one line of **Pages**. A plain line is a text page; a line that starts
with `image:` is a picture page, and the rest of the line is the picture's address:

```text
Quiet hours after 22:00.
Bins go out on Tuesday evening.
image: /local/hallway.jpg
```

- `/local/hallway.jpg` is a file in the `www` folder of your Home Assistant
  configuration, which Home Assistant already publishes at `/local`.
- `https://…` is a picture anywhere on the network.
- `text:` marks a text page explicitly, for a text that would otherwise start with
  `image:`.
- A picture is drawn at the panel's picture area, cropped to fill it. The display
  draws it once, when the page is shown, so a page you leave and return to is drawn
  again.

## How it behaves

- **One page, then the next.** The two arrows sit beside the text area in landscape
  and below it in portrait, and each only appears while there is a page in that
  direction: the left one is hidden on the first page, the right one on the last. The
  counter in the header says where you are.
- **A text that is too long takes more pages.** The pages share the largest font
  whose page holds every text of the panel whole; a text longer than that keeps the
  smallest font and continues on the next page. Nothing is cut off.
- **A picture page names its picture until it is there.** Fetching takes a moment,
  and the display then paints the picture over that name. A picture that cannot be
  loaded or fetched leaves its name up and logs a warning, so the page never lies
  about what it shows.
- **A card and a thumbnail show the name, not a picture.** A panel card is a render
  replayed in the browser and does not fetch anything, so a picture page shows the
  name of the picture there. The panel itself draws it.
- **A picture needs a current firmware.** The picture is drawn with the firmware's
  own draw action. A panel whose firmware predates it shows the picture's name and
  says so once in the log; updating the firmware brings the picture.
- **A turn drops a picture still on its way.** A picture that arrives after you
  turned to another page is thrown away instead of painted over the page you are
  reading.

The panel uses the display's own **info page**: its big text area holds the text or the
picture, and the two middle mode buttons beside it (below it in portrait) are its
pager; the other four stay hidden.

## See also

- [Layouts and pages](../editor/panels.md) — where a panel goes, and what it can be
  combined with.
- [Background pages](../editor/themes.md#background-pages) — a picture behind the
  whole panel instead of one page of it.
