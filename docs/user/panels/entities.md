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
the controls when the entity is, and is titled with its **Title** — or, while that is empty, the
entity's name. The alarm panel is the exception: its header is the alarm state, for example
**Disarmed** or **Armed Home**, and the dots while you type a code, because that is what the page is
for; its **Title** is not shown.

## Light

<img src="../../assets/screens/landscape/light.png" alt="light panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/light.png" alt="light panel, portrait" width="142" height="213">

| Option | Default | Description |
|--------|---------|-------------|
| **Item** | — | The light to control. Required. |
| **Show Kelvin** | On | Show the colour temperature in Kelvin (`3500K`). Off shows mireds (`286Mired`); this only changes what is shown. |
| **Value buttons** | 5 | How many buttons sit beside the slider — 1, 3, 5 or none. |
| **Brightness presets** | — | A brightness in percent per button, top to bottom: the first button is full brightness, as the slider's 100 % is at the top. A button left empty spreads over 25–100 %, full at the top. |
| **Color temperature presets** | — | A colour temperature per button, top to bottom: kelvin, or mireds while **Show Kelvin** is off. A button left empty spreads over the light's own range, the warmest at the top where the slider's 100 % is. |

| Control | Shown when |
|---------|------------|
| **Power** — turns the light on and off | Always, in the centre while no slider is open |
| **Brightness slider** (0–100 %) | The light supports brightness |
| **Color temperature slider** — warm to cold white | The light supports colour temperature |
| **Color wheel** — tap or drag to pick a colour | The light supports colours |
| **Function buttons** — switch between brightness, colour and colour temperature; the effect button opens the light's effects | The light is on |
| **Value buttons** — one tap for a preset brightness or colour temperature, beside the slider | The open function takes a value |

With the light off, only the power button is shown. With a slider or the colour wheel open, the power
button moves to the header; tap the active function button again to get the centre power button back.
While the light is on, that power button takes the light's own colour; a light that reports none uses
the theme's on colour.

The value buttons follow the function the page is showing: percentages while the brightness slider is
open, colour temperatures while the colour temperature slider is — in kelvin or mireds, whichever
**Show Kelvin** asks for, and the presets are typed in that same unit, so the numbers you set are the
numbers the buttons show. The colour wheel and the effect list take no single value, so the buttons
step aside there. **Value buttons** says how many of them there are; one with no value of its own takes
the even step the page spreads over its range, so a row of three reaches full, a half and a quarter
brightness. A shorter row keeps its place on the column beside the slider rather than collecting at its
top: three buttons are the top, middle and bottom of it, and a single button sits in the middle.

Both rows run the way their slider runs, top to bottom: the brightness buttons descend from full at the
top to a quarter at the bottom, and the colour temperature buttons put the light's warmest end at the
top, because the warm end is where that slider's 100 % is — so the kelvin climb, and the mireds fall,
on the way down.

## Media

<img src="../../assets/screens/landscape/media.png" alt="media panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/media.png" alt="media panel, portrait" width="142" height="213">

One player's album sleeve beside the track rail and the transport buttons, in landscape; in portrait
the progress bar and the track information come first, then the sleeve, then the buttons above the
volume pair. The progress bar is the full-width strip right under the title bar.

| Option | Description |
|--------|-------------|
| **Item** | The media player to control. Required. |
| **Show cover art** | Paint the player's cover art in the sleeve; on unless you turn it off. With it off the sleeve keeps the player icon and no artwork is fetched. |
| **Volume step** | How far the − / + pair moves the volume, in percent (1 to 50, 10 if you leave it alone). The slider stays the fine control and reaches any level in between. |
| **Media favorites** | What the favorites button offers: media content ids (a streaming URL, a `spotify:track:…` id) or the entity ids of media players. A content id is played as music under its last path segment; an entity id plays whatever that player reports it was last playing. |
| **Sonos favorites** | A sensor that holds your Sonos favorites (from the Sonos integration). With **Sonos favorites in source list** they join the list the cover opens, otherwise they join the favorites button. A Sonos player plays its favorites by their names; another player, like a Music Assistant one, has the name looked up in its library and plays the item it names. |
| **Sonos favorites in source list** | Add the Sonos favorites to the source list. |

| Control | When to use it |
|---------|----------------|
| **Play / pause**, **previous**, **next** | Control playback. Only buttons the player supports are shown. |
| **Volume slider**, **− / +** | Set the player's volume when the player supports setting it. The pair moves it by the panel's **Volume step**; a player that publishes no level steps itself. |
| **Progress bar** | Shows your position in a track of known length; it is not a seek control. |
| **Favorites** (star in the title bar) | Opens the panel's favorites — the media favorites and, unless they are in the source list, the Sonos favorites. Shown while the player is available and there is one to play. |
| **Cover art** (or the player icon) | Tap to choose a source when the player offers sources or Sonos favorites are in the source list. |

- **No power button:** the page plays and pauses; switch the player on or off with its own panel or a
  grid tile that carries a power button. Shuffle, repeat and grouping are the player's job in Home
  Assistant.
- **Cover art** — the album cover or station logo the player publishes, fitted into the sleeve and
  drawn in passes that halve (16-pixel blocks, then 8, then 4, then the sharp picture), so the artwork
  reads as a picture from the first moment instead of as bands. The sleeve shows whatever cover the
  player publishes, playing or paused, and the player icon only when it publishes none — so a paused
  song keeps its cover, and a player that is paused when the page opens gets its cover too. What
  decides *when* a cover may change is the playback, not the artwork: a player publishes the next
  track's art a moment before it says the track changed, so pressing next on a song that is still
  playing keeps that song's cover until the player stops, and the new cover takes the sleeve there —
  whether the player publishes it while it is stopped or in the update that starts the next song. A
  player that moves from one track to the next without ever stopping — an album running on — is the
  one that only changes its metadata: its new cover takes the sleeve a few seconds after the song
  starts, once the player has stayed on it. Listening to a song again, or a pause and a resume, never
  repaints the cover that is already there.
  Track information and controls never wait for the art, and nothing is written over the sleeve while
  a picture is being painted into it, so a title, a volume change or a refresh never rubs a half-drawn
  cover out. A pause leaves the sleeve exactly as it is — the song is still there, so its cover
  is too, even when the player stops publishing its picture for a moment or republishes the same
  artwork under another address; only moving a paused player to the next track swaps it, because
  that is another track, and a player that drops the picture in the middle of a song leaves the
  cover that is up as well. A picture that cannot be fetched falls back to the icon and is not
  fetched again for as long as the player keeps publishing it. The icon goes in when the player stops
  publishing a picture, and the pass still painting the old cover is cut first, so a stop between two
  tracks cannot be painted over by the track that stopped. If a picture arrives missish — the
  display dropped part of it, or something wrote the sleeve while it was being painted — it is
  painted again whole, so the sleeve ends on the cover rather than on the icon over a half image;
  only a picture that keeps failing leaves the player icon there. Turning **Show cover art** off
  skips all of it: the sleeve keeps the player icon and nothing is fetched or painted.
- **Favorites:** a Sonos player takes a favorite as one of its sources. A player that keeps a library
  instead — Music Assistant — has the favorite's name searched in that library, and the item carrying
  the name is played; a favorite the library does not hold is skipped and logged rather than handed
  to the player, whose own search would play whatever it found closest. A media favorite is started
  with the player's `play_media`, which many players only accept while they are on the right input.
- **Nothing playing:** the rail says **Nothing playing** and, under it, the source the player is set
  to — otherwise its channel, otherwise the player's name. A player that still publishes its last
  track keeps showing it. A title or artist that does not fit its line scrolls through it.

## Vacuum

<img src="../../assets/screens/landscape/vacuum.png" alt="vacuum panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/vacuum.png" alt="vacuum panel, portrait" width="142" height="213">

| Option | Description |
|--------|-------------|
| **Item** | The vacuum to control. Required. |
| **Battery Sensor** | A sensor with the battery level. Needed for the battery icon, because a vacuum entity carries no battery level of its own. |

| Control | Shown when |
|---------|------------|
| **Action button** — starts or continues cleaning; while cleaning it pauses (or stops, if the vacuum cannot pause) and its icon follows the state | Always |
| **Home button** — sends the vacuum back to its dock; inactive while it is docked | The vacuum supports it |
| **Fan button** — opens a list of fan speeds | The vacuum supports fan speeds |
| **Locate button** — makes the vacuum play a sound | The vacuum supports it |
| **Rooms** — opens the areas mapped to the vacuum and cleans the ones you pick | The vacuum supports cleaning by area and at least one area is mapped to it |
| **Spot** — sends the vacuum to clean a spot | The vacuum supports it |
| **Status** — for example "Cleaning", "Docked" or "Returning" | Always |
| **Battery icon** — the level in the header | A battery sensor is set |

An unavailable vacuum shows **Unavailable**, while the battery icon keeps working. The battery icon
uses the sensor's own icon if it has one, otherwise an icon per 10 % step: an empty outline at the
bottom of the scale, the full battery at 100 %.

**Rooms** lists the areas Home Assistant maps to the vacuum's own segments — the mapping in the
vacuum's more-info dialog under **Configure area mapping**, which `vacuum.clean_area` reads. Tap every
room to clean, in any order: a picked room is filled with the accent colour and the number of picks
shows next to the title, so the list stays open while you choose. The check button in the header
cleans all of them in one area clean; the up button leaves without cleaning. The list shows what is
mapped today, so a vacuum that cleans by area but has nothing mapped shows no **Rooms** button and
logs it. Both buttons sit under the four actions.

## Cover

<img src="../../assets/screens/landscape/cover.png" alt="cover panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/cover.png" alt="cover panel, portrait" width="142" height="213">

| Option | Description |
|--------|-------------|
| **Item** | The cover to control. Required. |
| **Value buttons** | How many buttons sit beside the slider — 1, 3, 5 or none. |
| **Position presets** | A position in percent per button, top to bottom: the first button is the widest opening, as the slider's 100 % is at the top. A button left empty spreads over the whole range, open at the top. |

| Control | Shown when |
|---------|------------|
| **Up** — opens the cover; inactive when it is fully open | The cover can open |
| **Stop** — stops the cover; active only while it moves | The cover can stop |
| **Down** — closes the cover; inactive when it is fully closed | The cover can close |
| **Position slider** — sets the position from 0 to 100 %, with the current position above it | The cover can be set to a position |
| **Tilt** — the header's secondary right button: the slider sets the tilt from 0 to 100 % instead, and the button stays lit while it does | The cover can be set to a tilt |
| **Value buttons** — one tap for a preset position, beside the slider | The slider sets a position or a tilt |

The position is shown as a percentage, for example `42%`; a cover that reports no position shows its
state instead, for example `Open`. With the tilt switched on the line names it — `Tilt 80%` — and the
slider sets the tilt until the button is pressed again; a cover with a tilt and no position starts
there. The switch takes the header's secondary right button, where the notification indicator would
otherwise sit, so a cover with a tilt shows notifications in the left slot when it is the home panel
(borrowing the idle button's slot while a notification waits) and not on that page otherwise; a cover
without a tilt keeps the indicator where it was. The home and idle buttons keep their left slot either
way.

The value buttons follow the slider: they carry positions while it sets the position, and the same
numbers as tilt positions while the tilt is switched on. They run the way the slider runs — the first
button at the top is the open end, `100%`, and the last is `0%` — so the openings descend in steps down
the row. **Value buttons** says how many of them there are, and a button left without a value takes the
even step over the range. A shorter row stays spread over the column: three buttons are the top, middle
and bottom of it, and a single button sits in the middle.

## Fan

<img src="../../assets/screens/landscape/fan.png" alt="fan panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/fan.png" alt="fan panel, portrait" width="142" height="213">

| Option | Description |
|--------|-------------|
| **Item** | The fan to control. Required. |
| **Value buttons** | How many buttons sit beside the slider — 1, 3, 5 or none. |
| **Speed presets** | A speed in percent per button, top to bottom: the first button is full speed, as the slider's 100 % is at the top. A button left empty spreads over 25–100 %, full at the top. |

| Control | Shown when |
|---------|------------|
| **Power** — switches the fan on and off; the tile in the middle of the page and the icon in the title bar do the same | Always |
| **Up / down** — one speed up or down, through the fan's own speed steps | The fan has a speed or preset modes |
| **Speed slider** — sets the speed from 0 to 100 % | The fan has more than three speeds, and is on |
| **Status line** — the current percentage, for example `66%` | Always |
| **Settings** — the button between the up and down buttons: the fan's preset modes, oscillation and direction | The fan offers one of them |
| **Value buttons** — one tap for a preset speed, beside the slider | The speed slider is shown |

The fan has two power controls that both switch it on and off: the big tile in the middle of the page and
the power icon in the title bar, which stays muted while the fan is off. The tile shares its place with
the speed slider, so a running fan with a slider is switched off from the title bar while one stepped
through its speeds keeps the tile.

The value buttons carry their own speeds, spread from full speed at the top down to a quarter when none
are set, and sit beside the slider only while there is a slider to sit beside — a fan stepped through
its own speed steps gets no buttons. The row runs the way the slider runs, the fastest at the top where
its 100 % is. **Value buttons** says how many of them there are, and a button left without a value takes
the even step over that range. A shorter row stays spread over the column: three buttons are the top,
middle and bottom of it, and a single button sits in the middle.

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
| **HVAC modes** | Which modes are shown, and in which order: Heat, Cool, Heat/Cool, Auto, Dry, Fan Only. Modes the entity does not support are left out. Not set: all modes the entity supports. Off is not in this list — the header's power button switches the entity off. |

| Control | Description |
|---------|-------------|
| **Temperature** | The current temperature in large digits, in Home Assistant's unit (°C or °F). |
| **Up / down** | Change the target temperature by one step. The step comes from the entity; without one it is 0.5 (1 for °F). |
| **Low / high** | Two target temperatures with their own up and down buttons, when the entity uses a temperature range, for example in Heat/Cool mode. |
| **Mode row** | Up to 6 mode icons at the bottom, filled from the middle out; tap one to change the mode. |
| **Power** | A button in the header that switches the entity off, and back on in the mode its integration picks, or in the first mode the entity lists if the entity does not support turning on; muted while the entity is off. |
| **Fan**, **Swing**, **Preset** | Each opens a list to choose from; greyed out when the entity does not support it. |

The panel shows what the current mode uses and switches when the mode changes, like Home Assistant's
own thermostat card. The target stays within the entity's minimum and maximum, and the low value never
goes above the high value. The mode icons use fixed colours for a dark or a light background, chosen by
the theme's own page background; they cannot be changed one by one. An `Off` saved in an older **HVAC
modes** list is ignored — remove it when the panel editor asks for it.

## Camera

<img src="../../assets/screens/landscape/camera.png" alt="camera panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/camera.png" alt="camera panel, portrait" width="142" height="213">

One camera's picture, kept current. It is a picture, not video — the display has no image buffer and
no video path — so a scene whose every block changes at once, like a pan, is shown in coarse blocks
while it moves and sharpened when it stops; a page background picture or
[`nspanel_haui.show_image`](../actions.md#images-on-the-panel) fits a picture that never holds still
better.

| Option | Default | Description |
|--------|---------|-------------|
| **Camera** | | The camera entity whose picture the panel shows. Required. |
| **Picture quality** | Medium | How fine the picture is drawn and how often a frame arrives. |
| **Start enlarged** | Off | Open with the picture over the whole content below the header and its shortcut buttons hidden. The magnifier in the header switches it either way. |
| **Shortcuts** | | Up to six entities shown as buttons beside the picture (landscape) or under it (portrait), each with its current value in the label under the button. Tap anywhere on a shortcut — icon or label — to switch it, or to open its panel. |

The quality sets what the picture is drawn at and how often a frame arrives:

| Quality | Drawn in | Moves in | Tries for | Best for |
|---------|----------|----------|-----------|----------|
| **High** | 1-pixel blocks, or a block or two coarser when the frame is busy | 8-pixel blocks | 1 frame a second at least | a still camera, the most detail the display draws |
| **Medium** | 3-pixel blocks | 8-pixel blocks | 3 frames a second at least | the default: a recognisable picture that keeps up |
| **Low** | 6-pixel blocks | the picture's own blocks | 6 frames a second at least | a large picture, or a camera that pans |

The frames a second is the **slowest** a frame is paced at, not a schedule: a frame's pass is followed by the next one
as soon as it is drawn and the display is free again, so a scene whose blocks change little comes back
sooner than the quality's number — up to ten frames a second — and one whose frame needs everything the
panel gives it comes back exactly on it. What the panel spends is the same either way: 650 blocks a
second is all a frame's pass may cost.

A picture is drawn from the frame's own cells, at **one** block size: no block of it carries a colour the
frame does not have there, so nothing is smoothed or merged into flat patches. The block size is the
quality's own unless the frame is too busy for the time the picture may take — a busy photograph then
lands a block or two coarser, evenly, rather than in pieces at two different sizes. The one exception is
what moves: a frame whose moved blocks would cost more than half a frame's time is painted at the
quality's **move blocks** instead, so a subject crossing the room arrives in a fraction of a second
rather than a second per position, and the passes after it paint the picture's own blocks back over it.
A frame's updates are bounded by the panel's time — 650 blocks a second, so a second's worth at
**High**, a third of one at *Medium* — and a frame that does not fit is finished over the passes after
it rather than in one long program. Before that, one coarse wash — 16-pixel blocks, a seventh of a
second on the camera page — puts the picture on the panel.

At any quality a still picture gets back the detail the quality names: a busy frame is painted first at
the density its time allows (a block or two coarser), and once the scene is calm that missing detail is
added at the quality's own size — two-pixel blocks at **High**, three at *Medium*. What it paints is
the detail and not the picture again, so a flat sky or a wall costs nothing: on a still scene it is
done in one to four seconds at **High** and under one at *Medium*, a second's worth at a time, and the
passes in between carry whatever moves, so no pass ever holds the display for more than a second. Every
block it repaints is the finer picture's own colour, and a block it leaves is one the coarser picture
already showed — nothing on the panel gets worse while it sharpens. A picture whose detail would cost
more than the refinement may spend keeps the density it arrived in, and the diagnostics card then shows
the refinement as skipped.

What to expect:

- **A still scene is free.** Nothing is sent, and the picture is never redrawn on a timer — a slow
  drift is corrected block by block. The area is painted whole only when it has to be: the first
  frame (the wash and then the picture), or a repair after the display woke or something else drew
  over it. The refinement that adds a still picture's missing detail is not one of those: it paints
  the blocks the coarser picture got wrong and leaves the rest alone.
- **A picture arrives coarse, then whole.** A stream paints one coarse wash so the area is never
  empty, and then the picture itself in one pass at its block size. From then on a pass sends only the
  blocks that changed by more than a step the display cannot resolve, so nothing is painted twice.
- **A busy scene keeps its updates.** A light switching on fills the pass with what moved, the changes
  a viewer notices first, and the rest of that frame follows in the next pass — the picture keeps its
  block size while it does, and one frame's updates never hold the display longer than a second.
- **What moves is coarse first, then sharp.** A frame whose moved blocks would cost more than half its
  time is painted in the quality's move blocks — eight pixels at **High** and *Medium* — so the subject
  is where it is while it moves instead of a second behind. The rest of the picture keeps its detail,
  and the passes after it paint the picture's own blocks back over what moved: that part of the panel
  is coarser for as long as something keeps moving through it, and sharp again once it stops.
- **A still picture gets its quality's blocks.** A photograph at **High** is painted in three-pixel
  blocks first, because two-pixel blocks of it would take 21 seconds before anything appeared; once the
  scene is calm it gets those two-pixel blocks a second's worth at a time, in one to four seconds of
  fills. *Medium* does the same one block out: a busy picture lands at four pixels and is given its own
  three in under a second. A scene that keeps moving never pays for it, and a smooth one (a sky, a
  wall, a glow) is painted in one-pixel blocks from the start.
- **A block is never a guess.** Every rectangle the panel paints carries a colour the frame has at that
  spot, so a smooth wall or a sky is a fine staircase of the frame's own steps, not a patchwork of
  averages.
- **A frame is dropped, not queued.** The next frame is prepared while the panel paints this one,
  and a frame that arrives while the display is still busy is skipped; the one after it follows as
  soon as the display is free.
- **The numbers are in the editor.** While the picture runs, the device's **Diagnostics** card shows
  the frames a second the panel confirmed over the last 30 seconds beside the quality that asks for
  its own rate, what a frame costs, and the block size the picture was drawn at.
- **The magnifier** shows the picture over the whole content below the header and hides the shortcut
  buttons and the labels under them. An enlarged picture does not time out or dim, and the area the
  small layout leaves goes back to the page background.
- **Until the first snapshot** the picture area stays empty, then a coarse wash fills it before the
  picture. A panel without a camera never fetches one and says so in the log.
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
