---
title: Panel Camera
description: Camera panel — one camera's picture, refreshed on the display
---

# Panel Camera

<img src="../../assets/screens/landscape/camera.png" alt="camera panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/camera.png" alt="camera panel, portrait" width="142" height="213">

## About

The camera panel shows one camera's picture and keeps it current: the hub fetches a snapshot a few times a second and paints only what changed on the display, so a still scene costs nothing and a person walking through the frame costs a handful of small rectangles per update.

It is a picture, not a video. The display has no image buffer and no video path, so the panel can afford a couple of snapshots a second on a camera that is mostly still. A camera that pans or a scene that moves everywhere will look like a slow slideshow — for those, a page background picture or [`nspanel_haui.show_image`](../actions.md#images-on-the-panel) is the better fit.

The panel uses the display's own **camera page** and paints its picture area (`tView`), cropped to fill it: landscape keeps the picture between two columns of buttons, portrait above a 3 × 2 block of them. A camera's 16:9 frame is zoomed to the centre rather than shown with bands above and below, so the whole reserved area goes to the picture.

## How to configure

| Option | Default | Description |
|--------|---------|-------------|
| **Camera** | | The camera entity whose picture the panel shows. Required. |
| **Picture quality** | Medium | How fine the picture is drawn and how often a frame arrives — see below. |
| **Start enlarged** | Off | Open with the picture over the whole content below the header, its shortcut buttons hidden. The magnifier in the header switches it either way. |
| **Shortcuts** | | Up to six entities shown as buttons beside the picture (landscape) or under it (portrait). Tap one to switch it, or to open its panel. |

The quality is the whole of the panel's tuning, because on this display the detail
of the picture and the number of frames it can show are the same budget:

| Quality | Picture is drawn in | Full-detail limit | Target frames a second |
|---------|---------------------|-------------------|------------------------|
| **High** | 2-pixel cells | up to 12 000 rectangles | 1 |
| **Medium** | 3-pixel cells | up to 6 000 rectangles | 2 |
| **Low** | 6-pixel cells | up to 3 000 rectangles | 4 |

*High* is the finest the panel gets: a face is a face, and a large plate or a
sign is readable. It costs the most to paint, so it aims at one frame a second —
and a scene that keeps moving settles nearer half that, because the same picture
is two and a quarter times as many rectangles as *Medium* makes of it. *Low* is a
coarse mosaic that keeps moving scenes honest at four frames a second. Whatever
you pick, an update only ever pays for the cells that actually changed, and
neighbouring cells of almost the same shade share one rectangle, so a photograph
does not cost the picture a step of detail — and a picture is painted in blocks of
several rows, never as one line per row.

## How it behaves

- **The magnifier in the header shows the picture over the whole content.** Landscape
  gives it the full visible width below the header, portrait the whole area under it;
  the panel's shortcut buttons are hidden while it is on, because the display sends a
  touch to the widget under the finger and never to the pixels a picture painted over
  it. Press it again and the page is its old self, buttons and all. The picture is
  painted whole into whichever area is showing, and the area the other layout left goes
  back to the panel's own background colour.
- **An enlarged picture does not time out.** For as long as it is on, the page stays
  where it is instead of returning to the idle page — the same hold the QR panel's big
  code has, since nobody wants a full-screen view to disappear while they watch it.
  The display also stays at full brightness instead of dimming out, so the picture is
  never shown dimmed; normal dimming and display-off return with the small layout or
  when the page is left.
- **The picture starts after the page is up.** Until the first snapshot arrives the panel shows *Waiting for the camera*; a panel without a camera entity shows *No camera selected* and never fetches one.
- **The first snapshot sharpens in stages.** One fill sets the background, large blocks show the scene quickly, then smaller blocks paint over it until the selected quality is reached. How long that takes depends on the camera, the scene and the display.
- **Only what changed is painted.** The hub compares each snapshot with what the display is showing; a scene that has not changed sends no display commands at all.
- **Each update takes as long as it takes.** A frame that arrives while the display is still painting the previous one is dropped rather than queued, so the panel always shows the newest picture it could paint instead of falling behind.
- **One big change is a single picture.** When the whole scene changes at once — the camera's night mode switches, a light comes on — the picture is repainted in one pass at the quality you chose, in about the time the first snapshot takes. A scene that keeps every frame that busy is what gets drawn with larger cells, so the frames keep coming; it never gets finer than the quality you picked.
- **A dark, grainy camera is smoothed, not striped.** A camera's sensor noise would otherwise reach the display as rows of slightly different shade, which reads as horizontal lines across the picture. Where that noise would cost the picture a step of detail, the hub averages it out before it plans the rectangles, and it keeps edges and small details such as a lit window or a bird, so the picture stays calm and recognisable instead of costing a whole rectangle per row. A frame that fits its quality is drawn from its own pixels, so a bright, detailed scene keeps its texture.
- **A sleeping display pauses the picture, it does not end it.** The stream stops asking for snapshots while the panel is dark and paints the whole area again as soon as it wakes, so the picture is never a stale one from hours ago and nothing keeps running into a dark display.
- **A camera that stops answering keeps its last picture.** The stream retries, slows down to an attempt every thirty seconds once it has missed a handful in a row, and carries on by itself when the camera comes back — you do not have to leave the page and return.
- **Leaving the page ends the stream.** So does a TFT install — before the display refuses the next frame. Nothing keeps running in the background.
- **The page returns to the idle page** like any other panel, which ends the stream.
- **A render repaints widgets, not the page.** A plain refresh (from the editor, a
  notification, a reconnect) leaves the picture alone, and the stream keeps running
  across it. The stream is asked for when the panel starts, not when it renders, so a
  refresh starts nothing either. Its detail is decided once, too: no periodic full
  repaint, because a cell that moves further than the dead band from what the panel
  shows is repainted on its own.
- **A page that is drawn again gets its picture back.** When the page itself is
  redrawn — a reload, a theme change, a second panel on the same page, a saved
  panel — the stream keeps running and paints the picture whole again, and so does a
  frame the panel did not take whole or a `show_image` over the picture area. Only
  what changed is painted between two of those, never on top of a picture the
  display no longer has.
- **A card or thumbnail of this page shows the picture.** It replays the fills the panel received; once the stream has run long enough for its oldest fills to be dropped, it asks the stream for a fresh whole picture, so the card catches up within a render or two instead of sitting on *Waiting for the camera*. A card of a camera panel that no device is showing — the panel list, the panel editor, the catalog — is the same picture drawn from the camera's own snapshot, at the quality the panel is set to: the hub plans one whole frame for it, so the card looks like the panel and not like a screenshot of a different screen — in the area the panel shows it in, so a panel set to **Start enlarged** has a card with the picture over the whole content too. A camera that does not answer leaves the card on *Waiting for the camera*.
- **Card previews of a camera are not remembered.** A picture is out of date by the next visit, so the thumbnail asks the hub for a fresh one instead of showing the last one it saw.
- **Adding the panel previews a camera you have.** The Add panel catalog's camera card shows a snapshot of one of your own cameras, at the quality the new panel will use, so the preview is the picture you are about to put on the wall. Only an instance without any camera falls back to a drawn picture.
- **A Live preview follows the picture.** Live mirrors the panel's own display
  output, so a camera page keeps moving there too: a viewer that attaches while the
  stream runs is given the picture the panel is holding and then every change. After
  a long stream the panel may no longer be able to describe that picture from what
  it recorded, and the stream then paints it whole for the viewer instead.

The picture is drawn over the page, so the stream ends the moment any other panel opens on top of it — a notification popup included — and it starts again when the camera page is shown again. Closing a popup therefore brings the picture back with a full frame. The magnifier's other area is a different rectangle, so it is a different stream: the old one ends, the picture it was still painting into the area it gives up is dropped at once instead of finishing, and the new one paints its whole area, which is also why the area the old layout left goes back to the page's background colour first.

## Popup

Tapping a camera on another panel — a tile on a grid, a button in a row — opens the same
picture as a popup (`popup_camera`) on top of it, and closing the popup returns to the
panel you came from. The camera comes from the item that opened the popup, so one popup
follows whichever camera you tapped; everything else — the quality, **Start enlarged** and
the shortcuts — belongs to the popup, and is set once in **Add panel → Extend a popup**.
The popup starts its stream when it opens and ends it when it closes, exactly as the full
page does.

<img src="../../assets/screens/landscape/popup_camera.png" alt="camera popup, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/popup_camera.png" alt="camera popup, portrait" width="142" height="213">

