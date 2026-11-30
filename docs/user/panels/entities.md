---
title: Entity Panels
description: Light, Media, Vacuum, Cover, Climate and Camera — one entity in full
---

# Entity Panels

Panels that control a single entity in full. Each of them is also the popup for its entity type:
tapping a light, media player, vacuum, cover, fan, climate, alarm or camera on another panel — a grid tile,
a row button — opens the same controls on top of it, under the key `popup_light`,
`popup_media_player`, `popup_vacuum`, `popup_cover`, `popup_fan`, `popup_climate` or `popup_camera`. The
popup's title is the name you set on the item that opened it.

Every one of these panels shows only the controls its entity supports, shows **Unavailable** and hides
the controls when the entity is, and takes the entity's name as its title.

## Light

<img src="../../assets/screens/landscape/light.png" alt="light panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/light.png" alt="light panel, portrait" width="142" height="213">

| Option | Default | Description |
|--------|---------|-------------|
| **Item** | — | The light to control. Required. |
| **Show Kelvin** | On | Show the colour temperature in Kelvin (`3500K`). Off shows mireds (`286Mired`); this only changes what is shown. |

| Control | Shown when |
|---------|------------|
| **Power** — turns the light on and off | Always, in the centre while no slider is open |
| **Brightness slider** (0–100 %) | The light supports brightness |
| **Color temperature slider** — warm to cold white | The light supports colour temperature |
| **Color wheel** — tap or drag to pick a colour | The light supports colours |
| **Function buttons** — switch between brightness, colour and colour temperature; the effect button opens the light's effects | The light is on |

With the light off, only the power button is shown. With a slider or the colour wheel open, the power
button moves to the header; tap the active function button again to get the centre power button back.

## Media

<img src="../../assets/screens/landscape/media.png" alt="media panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/media.png" alt="media panel, portrait" width="142" height="213">

One player's album sleeve beside the track rail and the transport buttons, in landscape; in portrait
the track information comes first, then the sleeve, then the buttons above the volume pair.

| Option | Description |
|--------|-------------|
| **Item** | The media player to control. Required. |
| **Media favorites** | What the favorites button offers: media content ids (a streaming URL, a `spotify:track:…` id) or the entity ids of media players. A content id is played as music under its last path segment; an entity id plays whatever that player reports it was last playing. |
| **Sonos favorites** | A sensor that holds your Sonos favorites (from the Sonos integration). With **Sonos favorites in source list** they join the list the cover opens, otherwise they join the favorites button. |
| **Sonos favorites in source list** | Add the Sonos favorites to the source list. |

| Control | When to use it |
|---------|----------------|
| **Play / pause**, **previous**, **next** | Control playback. Only buttons the player supports are shown. |
| **Volume slider**, **− / +** | Set or step the player's volume when the player supports setting it. |
| **Progress bar** | Shows your position in a track of known length; it is not a seek control. |
| **Favorites** (star in the title bar) | Opens the panel's favorites — the media favorites and, unless they are in the source list, the Sonos favorites. Shown while the player is available and there is one to play. |
| **Cover art** (or the player icon) | Tap to choose a source when the player offers sources or Sonos favorites are in the source list. |

- **No power button:** the page plays and pauses; switch the player on or off with its own panel or a
  grid tile that carries a power button. Shuffle, repeat and grouping are the player's job in Home
  Assistant.
- **Cover art** — the album cover or station logo the player publishes, fitted into the sleeve and
  drawn in passes that halve (16-pixel blocks, then 8, then 4, then the sharp picture), so the artwork
  reads as a picture from the first moment instead of as bands. Track information and controls do not
  wait for it, and nothing is written over the sleeve while a picture is being painted into it, so a
  title, a volume change or a refresh never rubs a half-drawn cover out. Without a picture, the player
  icon takes its place; a pass the display did not take whole leaves the icon instead of half an image.
- **Favorites:** a Sonos favorite is one of the player's sources, so it is picked as a source; a media
  favorite is started with the player's `play_media`, which many players only accept while they are on
  the right input.
- **Nothing playing:** the rail says **Nothing playing** and, under it, the source the player is set
  to — otherwise its channel, otherwise the player's name. A player that still publishes its last
  track keeps showing it. A title or artist that does not fit its line scrolls through it.

## Vacuum

<img src="../../assets/screens/landscape/vacuum.png" alt="vacuum panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/vacuum.png" alt="vacuum panel, portrait" width="142" height="213">

| Option | Description |
|--------|-------------|
| **Item** | The vacuum to control. Required. |
| **Battery Sensor** | A sensor with the battery level. Needed for the battery icon, because vacuum entities no longer report the battery themselves. |
| **Secondary Items** | Up to 6 entities shown as buttons below the controls, for example sensors or switches. |

| Control | Shown when |
|---------|------------|
| **Action button** — starts or continues cleaning; while cleaning it pauses (or stops, if the vacuum cannot pause) and its icon follows the state | Always |
| **Home button** — sends the vacuum back to its dock; inactive while it is docked | The vacuum supports it |
| **Fan button** — opens a list of fan speeds | The vacuum supports fan speeds |
| **Locate button** — makes the vacuum play a sound | The vacuum supports it |
| **Status** — for example "Cleaning", "Docked" or "Returning" | Always |
| **Battery icon** — the level in the header | A battery sensor is set |

An unavailable vacuum shows **Unavailable**, while the battery icon and the secondary items keep
working. The battery icon uses the sensor's own icon if it has one, otherwise an icon per 10 % step:
an empty outline at the bottom of the scale, the full battery at 100 %.

## Cover

<img src="../../assets/screens/landscape/cover.png" alt="cover panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/cover.png" alt="cover panel, portrait" width="142" height="213">

| Option | Description |
|--------|-------------|
| **Item** | The cover to control. Required. |

| Control | Shown when |
|---------|------------|
| **Up** — opens the cover; inactive when it is fully open | The cover can open |
| **Stop** — stops the cover; active only while it moves | The cover can stop |
| **Down** — closes the cover; inactive when it is fully closed | The cover can close |
| **Position slider** — sets the position from 0 to 100 %, with the current position above it | The cover can be set to a position |

The position is shown as a percentage, for example `42%`; a cover that reports no position shows its
state instead, for example `Open`.

## Fan

<img src="../../assets/screens/landscape/fan.png" alt="fan panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/fan.png" alt="fan panel, portrait" width="142" height="213">

| Option | Description |
|--------|-------------|
| **Item** | The fan to control. Required. |

| Control | Shown when |
|---------|------------|
| **Power** — switches the fan on and off | Always |
| **Up / down** — one speed up or down, through the fan's own speed steps | The fan has a speed or preset modes |
| **Speed slider** — sets the speed from 0 to 100 % | The fan has more than three speeds |
| **Status line** — the current percentage, for example `66%` | Always |
| **Settings** (list icon in the title bar) — the fan's preset modes, oscillation and direction | The fan offers one of them |

A fan with preset modes instead of a percentage is stepped through its presets with the up and down
buttons, and the last preset is shown instead of a percentage. A fan with three speeds or fewer steps
with those buttons too — Home Assistant's own dialog shows its speed buttons there instead of a slider,
and the up and down buttons move through the fan's speeds the way those do. The settings button opens a
list with the preset modes, then the two switches — each row acts at once: `Oscillate: On` turns
oscillation off and `Direction: Forward` turns the fan around. Whichever preset is active is highlighted
in that list.

## Climate

<img src="../../assets/screens/landscape/climate.png" alt="climate panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/climate.png" alt="climate panel, portrait" width="142" height="213">

| Option | Description |
|--------|-------------|
| **Item** | The climate entity to control. Required. |
| **HVAC modes** | Which modes are shown, and in which order: Off, Heat, Cool, Heat/Cool, Auto, Dry, Fan Only. Modes the entity does not support are left out. Not set: all modes the entity supports. |

| Control | Description |
|---------|-------------|
| **Temperature** | The current temperature in large digits, in Home Assistant's unit (°C or °F). |
| **Up / down** | Change the target temperature by one step. The step comes from the entity; without one it is 0.5 (1 for °F). |
| **Low / high** | Two target temperatures with their own up and down buttons, when the entity uses a temperature range, for example in Heat/Cool mode. |
| **Mode row** | Up to 6 mode icons at the bottom; tap one to change the mode. |
| **Power off** | A button in the header that turns the entity off, shown while it is on. |
| **Fan**, **Swing**, **Preset** | Each opens a list to choose from; greyed out when the entity does not support it. |

The panel shows what the current mode uses and switches when the mode changes, like Home Assistant's
own thermostat card. The target stays within the entity's minimum and maximum, and the low value never
goes above the high value. The mode icons use fixed colours for a dark or a light background, chosen by
the theme's own page background; they cannot be changed one by one.

## Camera

<img src="../../assets/screens/landscape/camera.png" alt="camera panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/camera.png" alt="camera panel, portrait" width="142" height="213">

One camera's picture, kept current. It is a picture, not video — the display has no image buffer and
no video path — so a camera that pans, or a scene that moves everywhere, looks like a slow slideshow;
a page background picture or [`nspanel_haui.show_image`](../actions.md#images-on-the-panel) fits those
better.

| Option | Default | Description |
|--------|---------|-------------|
| **Camera** | | The camera entity whose picture the panel shows. Required. |
| **Picture quality** | Medium | How fine the picture is drawn and how often a frame arrives. |
| **Start enlarged** | Off | Open with the picture over the whole content below the header and its shortcut buttons hidden. The magnifier in the header switches it either way. |
| **Shortcuts** | | Up to six entities shown as buttons beside the picture (landscape) or under it (portrait). Tap one to switch it, or to open its panel. |

Detail and frame rate are the same budget on this display, so the quality picks both:

| Quality | Drawn in | Tries for | Best for |
|---------|----------|-----------|----------|
| **High** | 1-pixel blocks — the display's own pixels | 1 frame a second | a small picture, a still camera, the most detail the display can show |
| **Medium** | 3-pixel blocks | 3 frames a second | the default: a recognisable picture that keeps up |
| **Low** | 6-pixel blocks | 6 frames a second | a large picture, or a camera that pans |

*High* is the finest the panel gets: every pixel of the picture area is its own block, so a face is a
face and a sign is readable, at about one frame a second on a calm scene. *Low* is a coarse mosaic that
keeps a moving scene honest at six. The panel paints about 650 blocks a second, so a whole picture may
cost a few seconds and no more — six at *High*, four at *Medium*, three at *Low*: a busier picture is
drawn a block coarser instead of arriving late, and it is never smoothed to fit, because the snapshot
the camera sends is finer than the picture area and that is where a photograph's grain goes. A scene
that calms down asks for the blocks the coarse picture left out, a few seconds later.

What to expect:

- **A still scene is free.** Nothing is sent, and the picture is never redrawn on a timer — a slow
  drift is corrected block by block. The area is painted whole only when it has to be: the first
  frame, or a repair after the display woke or something else drew over it.
- **Each pass adds to the one before it.** A stream starts with a coarse layer and sharpens from
  there, and every pass after the first sends only the blocks whose colour the panel does not already
  have — so nothing is painted twice, and the picture is never redrawn to become finer.
- **A busy scene does not lose its detail for good.** A camera that pans or a light switching on makes
  the panel draw coarser blocks to keep up; after a few calm frames the blocks the coarse picture got
  wrong are painted at the block size the quality asks for — the detail is added over the picture, so
  the area is not redrawn and nothing flashes.
- **A frame is dropped, not queued.** The next snapshot is fetched while the panel paints this one,
  and a frame that arrives while the display is still busy is skipped; the one after it follows as
  soon as the display is free.
- **The numbers are in the editor.** While the picture runs, the device's **Diagnostics** card shows
  the frames a second it manages against the ones the quality aims for, what a frame costs, and
  whether a busy scene coarsened it.
- **The magnifier** shows the picture over the whole content below the header and hides the shortcut
  buttons. An enlarged picture does not time out or dim, and the area the small layout leaves goes
  back to the page background.
- **Until the first snapshot** the panel shows *Waiting for the camera*, then sharpens the picture in
  stages. A panel without a camera shows *No camera selected* and never fetches one.
- **A card or thumbnail of this page shows the picture**, replayed from the blocks the panel received;
  one of a camera panel no device is showing is drawn from a fresh snapshot.

While it runs:

- **A sleeping display pauses the stream** and repaints the whole area when it wakes. A camera that
  stops answering keeps its last picture and is retried, slowing to one attempt every 30 seconds.
- **Leaving the page ends the stream**, and so does a TFT install, a popup over it or the idle page. A
  plain refresh repaints widgets, not the page, and the stream keeps running across it.
- **The popup** takes its camera from the item that opened it; its quality, **Start enlarged** and
  shortcuts are set once in **Add panel → Extend a popup**.

The same picture can be started from an automation, on any page
([`start_camera_stream`](../actions.md#nspanel_hauistart_camera_stream)).
