# Changelog

All notable changes to **NSPanel HAUI**, one line per change. The release notes
of each [GitHub release](https://github.com/happydasch/nspanel_haui/releases)
(prepared in `.github/release-notes/<tag>.md`) describe the changes in detail,
and [Update Process](docs/develop/update-process.md) has the steps for every breaking
change.

Releases are tagged `vX.Y.Z` and follow [Semantic Versioning](https://semver.org/);
commit messages follow [Conventional Commits](https://www.conventionalcommits.org/).

## [0.6.4] — 2026-12-17

### Added

- Hardware buttons: independently select which local relay(s) a button controls when its Home Assistant action is unavailable ([#154](https://github.com/happydasch/nspanel_haui/pull/154)).
- Languages: **Magyar** (`hu_HU`) joins the panel languages — the editor, the display, the states
  a panel shows and the integration's dialogs and service descriptions are translated, the
  default date is `2026. november 12.`, and **Date format** gains three year-first presets
  ([Language and formats](docs/user/editor/device.md#language-and-formats),
  [#142](https://github.com/happydasch/nspanel_haui/pull/142); thanks to
  [@majorcs](https://github.com/majorcs))
- ESPHome: add a switchable Bluetooth proxy for Home Assistant, off by default ([#155](https://github.com/happydasch/nspanel_haui/pull/155)).
- Display: the **Clock** panel's entries sit on **two lines** — the **Top line** keeps font 2 and a
  **Small line** under it draws up to 2 entries of its own in font 1, so the clock reads four values
  above the time ([Clock](docs/user/panels/backgrounds.md#clock),
  [#133](https://github.com/happydasch/nspanel_haui/issues/133))
- Display: the **Clock** panel's shortcut row can carry an **Icon background** — a plate behind the
  icons so they stand out from the picture. It appears as soon as one shortcut is shown and goes with
  the last one ([Clock](docs/user/panels/backgrounds.md#clock))
- Display: the background panels gain **Seasonal** — one entry in **Background** in place of the
  eight season pictures, each drawn by day and by night, with a **Season** and a **Day or night**
  selector beside it that start on **Auto** for the calendar and the sun, and a panel saved on one
  of the eight stored as that mode with its own season and half of the day pinned; the panel draws
  itself again when the scene changes
  ([Background pages](docs/user/editor/themes.md#background-pages); the pictures by
  [@RED-anonymouse](https://github.com/RED-anonymouse))
- Display: TFT **1.2.11** is the display build of this release — the **Small line**, the plate behind
  the Clock's shortcut row, the portrait stack and the eight seasonal scenes, as widgets and pictures
  of both models, so a panel on an older display has no place to draw them
  ([Background Panels](docs/user/panels/backgrounds.md#clock))
- Grid: an item's **Confirm action** asks before the tile's own toggle, press or action runs, and its
  power button asks the same way, so a tile that changes something cannot be triggered by a stray tap
  ([Grouping Panels](docs/user/panels/grouping.md#how-it-behaves))

### Changed

- Docs: every background picture is shown in the guide — landscape and portrait side by side, each
  thumbnail rendered from the tile the TFTs carry, so the gallery cannot drift from the display
  ([Background pages](docs/user/editor/themes.md#background-pages))

### Fixed

- Panels: the **Title** is the header text — a light, cover, fan, climate, media or vacuum panel keeps
  the title you set instead of showing the entity's name over it, and an empty title shows the entity's
  name, then the panel type's name
  ([Panels](docs/user/editor/panels.md#the-panel-editor),
  [#145](https://github.com/happydasch/nspanel_haui/issues/145))
- Popups: an entity popup is titled after the item that opened it, its **Name** when one is set and the
  entity's name otherwise ([Items](docs/user/editor/items.md#fields))
- Editor: every panel option's description is translated — a text the formatter had wrapped over
  several lines was never added to the locale files, so a cover, fan, light, notify, QR, vacuum or
  weather option explained itself in English
  ([Language and formats](docs/user/editor/device.md#language-and-formats))
- Grid: an alarm item shows **Disarming**, **Pending** and **Triggered** in the panel language
  ([Grid](docs/user/panels/grouping.md#grid))
- Grid: an item's **Confirm action** question closes itself after 15 seconds without an answer and
  changes nothing, so a stray tap cannot leave the display on it
  ([Grouping Panels](docs/user/panels/grouping.md#how-it-behaves),
  [#144](https://github.com/happydasch/nspanel_haui/discussions/144))
- Notifications: a notification that arrives while an item's **Confirm action** question or the TFT
  update prompt is on screen waits until that question is answered or has closed, instead of
  replacing it and swallowing the **Confirm**
  ([Notifications](docs/develop/notifications.md#a-question-keeps-the-display),
  [#144](https://github.com/happydasch/nspanel_haui/discussions/144))
- Media: the panel's **Title** stays in the header while the player publishes a channel — the channel
  names the source under **Nothing playing** and no longer replaces the name the panel was given
  ([Media](docs/user/panels/entities.md#media))
- Panels: **Close automatically after (seconds)** counts from the last touch instead of from the
  panel opening, so a popup that is being used no longer disappears under the finger
  ([Panels](docs/user/editor/panels.md#the-panel-editor))
- Display: the landscape panel's **Cat**, **Dog 1** and **Dog 2** backgrounds draw the same pictures
  the editor's preview and the portrait panel do, instead of older imports of the same artwork
  ([Background pages](docs/user/editor/themes.md#background-pages))
- Climate: the header's **Power** button turns the entity on through Home Assistant when the entity
  supports it, so it comes back in the mode its integration picks instead of the first mode it lists
  ([Climate](docs/user/panels/entities.md#climate))
- Preview: a **Simulated** preview and a panel card place a text taller than its widget where the
  display does — a block is as tall as its font, so the **Clock** panel's time starts at its widget's
  top edge and sits just above the date line, and a climate popup's setpoint no longer draws a few
  pixels higher than the panel
- Preview: a **Simulated** preview draws the same background pictures the display compiles — its
  pictures are rendered from the background tiles, and a check fails while a tile or a preview
  picture is stale ([Simulated](docs/user/editor/README.md#simulated))

## [0.6.3] — 2026-12-10

### Added

- Notifications: a camera can be shown as **one snapshot** instead of a live stream
  (`camera_mode: still`), and the notification picks its own **picture quality** (`camera_quality`) —
  the same `high`/`mid`/`low` presets the Camera panel offers — instead of always using the popup's
  option, so a doorbell shows the moment it rang without holding the camera
  ([Notifications](docs/user/actions.md#nspanel_hauisend_notification))
- Preview: a camera panel's **Simulated** preview streams a moving picture by itself — a new panel's
  camera names one of the sample world's cameras and no Home Assistant camera answers to that entity,
  so its stream showed the page's placeholder for ever. The virtual app now answers with the sample
  world's visitor walking across the same scene the cards draw, so a picture quality can be watched in
  the editor without a camera and without a panel
  ([Camera](docs/user/panels/entities.md#camera))

### Changed

- Display: a **Clock or Camera shortcut taps anywhere on it** — a hotspot over each button and the
  label under it carries the tap the button alone used to answer, so a shortcut no longer has to be
  aimed at its icon; the portrait rows sit 10 px higher and the portrait **Camera** picture ends
  above them ([Clock](docs/user/panels/backgrounds.md#clock), [Camera](docs/user/panels/entities.md#camera))
- Display: the portrait **Grid**'s power button sits in each tile's **top-right corner** instead of
  beside its icon, so the two no longer overlap on the narrower tile
  ([Grid](docs/user/panels/grouping.md#grid))
- Display: the **Row** panel's controls fill their row — in landscape the toggle sits at the row's
  right edge, where the slider, its value and the cover buttons end, and in portrait the slider is
  10 px wider with its value and its toggle beside it instead of under it
  ([Row](docs/user/panels/grouping.md#row))
- Select popup: the entry in force is **filled with the accent colour** in a single-choice list too, so
  a reopened fan speed, source or preset list shows its current value the way a room list marks its
  picks ([Popups](docs/user/panels/popups.md#select))
- Camera stream: a frame is paced on the pass that was just sent, not on the quality's interval — the
  next frame follows as soon as the panel has drawn the last one, between a tenth of a second and the
  quality's own slot, so a scene whose blocks change little is shown faster than the quality's frames a
  second and a still picture keeps its slower cadence (no snapshot flood)
  ([Camera](docs/user/panels/entities.md#camera))
- Editor: the **Camera stream** diagnostics report the frames a second of the **last 30 seconds**
  instead of an average since the stream began, so the rate the panel is really achieving is not
  dragged down by the seconds the picture was arriving, the display was dark or the camera was
  silent — and the quality's own rate is shown beside it as the slowest the stream is paced at, since
  a stream is expected to beat it rather than to fall short of it
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: the refinement is laid down **a band at a time**, a second of fills each, instead of one
  program of up to forty seconds — the passes in between paint whatever moves, so a room is never held
  behind the density of a picture that is sharpening, and a scene that never goes calm still gets it
  (after at most eight passes of movement)
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: **what moves is painted coarse first** — a frame whose moved cells would cost more than
  half its slot goes out in the quality's 8-pixel blocks, a sixth to a twentieth of the fills the
  picture's own cells take, and the passes after it paint that area back at the picture's density, so a
  subject crossing the room arrives at the rate it moves instead of a second per position. Only what
  moved is coarse: the rest of the picture keeps its detail, *Low* keeps its density throughout, and the
  summary line counts the washed passes
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: a picture arrives in **two** passes instead of four or five — one coarse wash of
  16-pixel blocks that is up in a seventh of a second, then the picture at the block size its time
  pays for. The 16- and 8-pixel layers between them are gone: each held the display for its own
  length while the camera moved on, and the detail they were reaching one step at a time is what the
  refinement paints once the scene is calm
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: the refinement paints the **detail** the coarser picture could not show, not the
  picture again — a cell is sent only where the block the panel shows for it is further off than a
  third of the dead band, so a flat sky or a wall costs nothing and a photograph's detail is 467–2 228
  fills at **High** where the whole picture at two pixels is 13 700. Every block it paints is the finer
  picture's own colour and every block it leaves is one the coarser picture already showed, so nothing
  on the panel gets worse while it sharpens, and a still picture is done in one to four seconds at
  **High** and under one at *Medium* instead of fifteen and seven
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: a still picture is sharpened back to the block size its quality names — not only at
  **High** but at *Medium* and *Low* too, so a busy frame that landed a block or two coarser is no
  longer stuck there for the rest of the stream; the pass happens in a calm frame, once per picture,
  and is given up on when the picture's detail would cost more than the refinement may spend
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: one frame is one pass of at most a second — a frame's budget is capped at one second of
  fills (`MAX_FRAME_RUNS`) whatever rate the picture is drawn at, and a pass the panel never confirms
  holds the stream for that second plus its grace rather than for a fixed startup wait
- Camera stream: a frame that moved more than a pass carries widens its dead band until the frame fits
  one pass, instead of leaving the blocks it cannot send behind — a panning picture is one whole frame
  per pass, and no block is more than the widest band (`MAX_WIDEN_BAND`, 48) off; a still camera keeps
  the band its quality chose, and the stream's summary line counts the passes that widened
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: a picture is painted in the frame's own colours — every block carries a colour the
  camera sent, and neighbouring blocks are never merged because they look alike, which is what turned
  a sky or a wall into flat patches with hard edges
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: one frame is one bounded pass — a frame that changed more than a pass carries is
  finished over the passes after it, its most visible block first, and it keeps the block size the
  picture was drawn at, so a busy picture stays current without a long program that holds the display
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: the next pass is planned while the panel paints the last one — the snapshot, the
  decode and the plan overlap the paint instead of sitting between two passes, and a frame that several
  passes are planned from is decoded once
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: **High** aims at the display's own pixel — a smooth scene (a sky, a wall, a glow) is
  drawn block for block as the panel can show it, and a frame too busy for the time a picture may take
  lands a block or two coarser instead of in pieces at two sizes
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: **High** spends one more pass on a picture once the scene is calm — the same picture,
  whole, at two-pixel blocks, so a photograph is not stuck at the three-pixel density its first pass
  had to give up; a moving scene never pays for it, and the Diagnostics card says whether that pass is
  still to come, has landed, or the area's own size puts it out of reach
  ([Camera](docs/user/panels/entities.md#camera))
- Display: the pages are laid out to a **10 px content margin** — the Info, Notify and Media text and
  picture areas are wider, the grid tiles are 5 px apart, and the shortcut rows of the Info, Clock and
  Camera pages sit higher, each button with a label under its icon that shows that item's **current
  value** (a sensor's reading with its unit, fitted to the label) and is hidden for an empty slot
  ([Info](docs/user/panels/tools.md#info), [Clock](docs/user/panels/backgrounds.md#clock),
  [Camera](docs/user/panels/entities.md#camera))
- Clock and Weather: the **date line is drawn in capitals only** (`MONDAY, 01.01.`) while the big text
  keeps the case of its value, and a big text holding a lowercase letter is drawn at most in font 6 —
  a lowercase letter's descender reaches out of its line and the date line's box sits on the time
  widget's, so the tail of a `Monday` was drawn into the big time
  ([Background Panels](docs/user/panels/backgrounds.md#cycle-cards))
- Display: TFT **1.2.4** moves the landscape **Clock** panel's big time and the date line under it 5 px
  down, leaving more room between them and the top line above
  ([Background Panels](docs/user/panels/backgrounds.md#cycle-cards))
- Display: a picture travels **denser and in longer slices** on a firmware that reports draw format 3 —
  each rectangle is one base-62 number (nine bits per coordinate, then the RGB565 colour: under ten
  characters) instead of five base-36 fields, and a slice carries 12 000 characters instead of 8 000,
  so a full-page photo is a quarter fewer bytes and about half the slices; the picture itself, its
  colours and its rate on the panel are unchanged
  ([Firmware](docs/develop/esphome.md#actions))
- Hub: the per-slice `Draw program finished` line is a **DEBUG** message — a full-page picture writes
  about nine of them, so the routine INFO log no longer carries them; set the panel's log level to
  **DEBUG** to measure a panel's real draw rate
  ([Nextion](docs/develop/nextion.md#measuring-a-panels-real-draw-rate))

### Fixed

- Editor: a **local TFT or firmware file can be chosen again** for another install; the file dialog
  offers only `.tft` files for the display and `.bin` files for the firmware
  ([Updates](docs/user/update.md))
- Panel: **Clock Two** reads in German the way German counts — *ES IST FÜNF VOR HALB ZWEI* at :25 and
  *ES IST FÜNF NACH HALB ZWEI* at :35 instead of lighting *vor* and *nach* at once, *VIERTEL VOR* on
  the three-quarter mark instead of *DREIVIERTEL VOR*, and *EIN UHR* on the full hour. A render writes
  the whole letter matrix again, so a command the display lost in a buffer overflow no longer leaves a
  letter dark or lit until the panel is opened again
  ([#139](https://github.com/happydasch/nspanel_haui/issues/139), [Panel Clock Two](docs/user/panels/backgrounds.md#clocktwo))
- Display: the **idle button** stays on a **Grid** home panel whose items paginate — pagination claims
  the inner-right header slot, so the notifications button fell back onto the idle button's slot, where
  it is hidden while the queue is empty and the sleep button vanished. The slot is shared now: the bell
  shows while a notification waits and the idle button returns when the queue is empty
  ([Header buttons](docs/user/editor/panels.md#header-buttons))
- Panel: **Rooms** on a **Vacuum** panel takes more than one room — every tapped room is marked (a
  filled row, and the count beside the title) and the check button in the header cleans all of them in
  one area clean, where the list closed on the first tap and left a single room
  ([Vacuum](docs/user/panels/entities.md#vacuum), [Popups](docs/user/panels/popups.md#select))
- Preview: a vacuum's **Rooms** pick starts its clean in the editor's Simulated preview — the sandbox
  simulated every vacuum service but `clean_area`, so the popup closed and the panel stayed on its old
  state with nothing to show the room was sent
  ([Vacuum](docs/user/panels/entities.md#vacuum))
- Preview: the editor's Simulated preview and its panel cards draw a media cover again — a device
  that has not reported its firmware version yet, and a host built before any device info arrived,
  gave the virtual app a version of `""`, which reads as firmware too old to draw, so the sleeve kept
  the player's icon while the wall panel showed the picture
  ([Media](docs/user/panels/entities.md#media))
- Camera stream: the Live preview and a camera card get their picture again — the page replay that
  seeds them held one 12 000-fill picture, less than a two-pixel whole paint (13 700 fills at the
  camera page's own area, 23 300 enlarged), so it trimmed the picture while recording it and could no
  longer describe the area at all ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: the extra pass of **High** is no longer starved by a live camera — it waited for a
  frame with nothing in it at all, and a real camera moves a few cells every second, so the picture
  stayed at three pixels for ever; a frame whose changes fit a quarter of a pass now lets the whole pass
  take its place ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: the extra pass can reach two pixels on every rectangle the camera page has — one
  program's ceiling was below what two pixels of a photograph cost there, so the pass gave up without
  saying so ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: a pass longer than 12 seconds is awaited for its own length instead of being abandoned
  and repainted — the whole-picture pass and the extra detail pass both outlast that, so every one of
  them was declared lost and the picture never reached the density it was painted at
  ([Camera](docs/user/panels/entities.md#camera))
- Camera stream: a picture is drawn at one block size from edge to edge — the quality's own, or the
  finest the time a picture may take can afford — instead of staying on the blocks of the startup
  layers and being sharpened patch by patch, so a photographic frame no longer shows hard-edged
  patches, an 8–32 pixel mosaic under part of its own detail, or — on a dark scene — one flat rectangle
  ([Camera](docs/user/panels/entities.md#camera))
- Notifications: a notification's camera at **`camera_quality: high`** is a finer picture than at the
  popup's default again — a still is one paint, and a busy picture the still budget had to coarsen
  landed on the same block size at `high` and at `mid`, so the setting looked ignored. The preset's
  refinement is planned into the same program, which is the picture a live camera settles on
  ([Notifications](docs/user/actions.md#nspanel_hauisend_notification))

- Media: the sleeve takes the **next track's cover** when a player runs from one song into the next
  without ever stopping — the cover changed only when the player reported a stop, so an album or a
  playlist that kept playing showed the first track's art for the rest of it. The new picture is taken
  once the player has stayed on it for a few seconds, which is what keeps the art a player publishes
  *before* it says the track changed from painting over the song that is still playing
  ([Media](docs/user/panels/entities.md#media))

## [0.6.2] — 2026-12-02

### Added

- Panel: a **Vacuum** panel that cleans by area or can spot-clean carries **Rooms** and **Spot**
  buttons under its four actions — **Rooms** lists the areas Home Assistant maps to the vacuum's
  segments (the mapping `vacuum.clean_area` reads) and cleans the one you pick, so a room is one tap
  away instead of a script ([Vacuum](docs/user/panels/entities.md#vacuum))
- Editor: the quick start's **Home overview** and **Entry & alarm** setups offer a **camera page**
  where Home Assistant has a camera, and **Home overview** an **info page** of your own text or
  picture, so the two panel types the setups left out are one switch away
  ([Quick Start](docs/user/get-started.md#3-add-your-first-panel))
- Panel: a **Media** panel's **− / +** pair moves the volume by the panel's own **Volume step**
  (1–50 %, 10 % unless set) instead of whatever step the player's `volume_up`/`volume_down` service
  happens to use — a player's own step is not in its state, so a 1 % player and a 10 % player used to
  feel like two different pages; a player that publishes no volume level keeps stepping itself
  ([Media](docs/user/panels/entities.md#media))
- Panel: an **Info** panel's text pages carry their own **Text size** — `Auto` (the largest of
  three fonts that page's text fits in, as before) or `Large`, `Medium`, `Small` for that page — so a
  short sign can be large while a long page stays readable, without one size for all of them
  ([Info](docs/user/panels/tools.md#info))
- Panel: a **Media** panel has **Show cover art** (on unless turned off), so a panel can keep the
  player icon in the sleeve instead of the album cover — no artwork is fetched or painted then, which
  is what a slow link or a player with artwork you do not want in the sleeve needs
  ([Media](docs/user/panels/entities.md#media))

- Panel: a **Cover** panel whose cover has a tilt gives the header's secondary right button to
  switching the slider between the position and the tilt — lit while it sets the tilt, with the status
  line naming it (`Tilt 80%`) — so a venetian blind can be slatted as well as moved; the button only
  claims the slot on a cover that supports `SET_TILT_POSITION`
  ([Entity panels](docs/user/panels/entities.md#cover))

- Editor: **Today** under Fleet's inventory and latest events draws every device's schedule as a
  24-hour rail — the window wherever an entry applies, tinted by what it does, sun boundaries marked,
  and the next boundary across the fleet closing the header band — from the hub's resolved `schedule` status
  (`haui/schedule.py:snapshot`), so the browser never resolves a sun event; each row's pencil opens
  that device's schedule in the settings sidebar over Fleet, so the dashboard stays behind it
  ([Schedule](docs/user/editor/device.md#schedule))
- Editor: a schedule entry carries **Auto dimming**, so a window can keep the display at full
  brightness — with dimming off the entry's dimming fields fold away — and while entries exist the
  active entry sets both automatic switches, handing them back to the **Auto dimming** and
  **Auto display off** settings when the last entry is removed
  ([Schedule](docs/user/editor/device.md#schedule))
- Panel: a **Fan** panel with power, a speed slider (or the up and down step buttons for a fan with
  three speeds or fewer, like Home Assistant's own dialog), one-step up and down, and a settings list for
  the fan's preset modes, oscillation and direction — each of them shown only when the fan supports it —
  and `popup_fan` for a fan tapped on a grid tile or a row ([#130](https://github.com/happydasch/nspanel_haui/issues/130));
  the **Room panel** setup offers its fan page where the area has a fan
- Panel: the **Cover**, **Fan** and **Light** panels carry up to five **value buttons** beside the
  slider — one tap sets that position, speed, brightness or colour temperature — and the editor takes
  both how many of them show (1, 3, 5 or none) and what each applies, one field per button in the unit
  the page prints: percent, kelvin, or mireds while a light's readout is in mireds; a button left empty
  takes the page's own spread, so a blind, a fan and a lamp reach their usual two or three values in one
  touch, and the row follows what the slider sets, so a light's switches between brightness and colour
  temperature with its function and a cover's between position and tilt — running, on all three pages,
  the way its slider runs: full at the top where the slider's 100 % is, down to a quarter at the bottom,
  so a cover reads open to closed and a lamp's colour temperature warm to cool down the row; a shorter
  row keeps its place on the column, three buttons taking its top, middle and bottom and one its middle
  ([Entity panels](docs/user/panels/entities.md#light))
- Display: TFT **1.2.2** carries the **Fan** page, the five **value buttons** beside the slider on
  the **Light**, **Cover** and **Fan** pages, and a slimmer **Clock** and **Weather** layout in both
  orientations whose one top line holds the panel's own entries — right-aligned beside the icon in
  portrait, where it grows towards the icon as it fills; it draws every slider's cursor as a
  1-pixel line across its track instead of a knob or a flat bar, and lays the light page out around its
  colour wheel with the reading under the slider
  ([Entity panels](docs/user/panels/entities.md#light),
  [Background panels](docs/user/panels/backgrounds.md#weather))
- Editor: an item takes **Decimals**, the number of decimals its value is drawn with — `0` shows
  `25`, `2` shows `25.26` — for any item and its **Value** override included, so one reading can read
  finer than the rest of the panel ([Items](docs/user/editor/items.md#fields))

### Changed

- Panel: the **Weather** and **Clock** panels read the **inside** and the **outside temperature** as
  cycle cards, both on by default, and each card takes a sensor of its own — **Outside temperature
  sensor** (empty: the weather entity's temperature) and **Inside temperature sensor** (empty: the
  NSPanel's own sensor) — so a reading no longer has to be added as an entry to be shown; the two
  reading lines draw an **icon and a value** with the unit the entity measures in, `21°C  48%`, and
  no longer a name, which holds twice the readings on the landscape line beside the icon, both in
  the theme's **Text** colour like the time and date they sit beside
  ([Background panels](docs/user/panels/backgrounds.md#weather),
  [Clock](docs/user/panels/backgrounds.md#clock))
- Formats: **one time format and one date format** replace the old `time_format`, `date_format` and
  `date_format_locale` triple — every clock and timestamp draws the time pattern, every date the
  display shows draws the date pattern (see [Device](docs/user/editor/device.md#language-and-formats)),
  and the two places with no room for it keep their own compact form: the date card shows the weekday
  and the day and a daily forecast row its weekday, as before. A stored `date_format` is kept as it
  is, a stored weekday layout becomes `%a`/`%A` and a stored length the language's own date, so dates
  look as they did. **Default** is the
  numeric date the language writes — `%d.%m.%Y` (`12.11.2026`), and `%m/%d/%Y` (`11/12/2026`) for
  English, which reads its own order instead of the German one — with the month-name and weekday forms
  one preset away
- Idle page: with more than one idle panel the panel **keeps cycling while the idle page stays** —
  every **Page timeout** seconds after the last switch it shows the next one, instead of sitting on
  the first until someone touches it, and a page that holds automatic switching (an enlarged QR code
  or camera picture) is left where it is ([Device](docs/user/editor/device.md#home-idle))
- Editor: an item list that fills fixed places (grid tiles, rows, shortcut buttons, clock buttons, a
  QR page's text places, the clock and weather pages' two reading lines) **opens with a place for every
  slot**, the unused ones as `skip` entries, so a place is filled in rather than added
  ([Items](docs/user/editor/items.md))
- Editor: a clock or weather panel's **Top line** and **Date line** are **sections of their own** in
  the panel editor, so each line's two entries are edited apart from the panel's other item lists
  ([Clock](docs/user/panels/backgrounds.md#clock))
- Panel: an item configured as `skip` **draws nothing and keeps its place** — the clock, shortcut,
  QR and weather places no longer show an empty button, and the items after a skip stay where they are
  ([Items](docs/user/editor/items.md#internal-items))
- Editor: the Panels view's **panel details card is one surface** — its heading paints on the card
  ground like the Device screen's cards, and the panel's actions (Edit, Duplicate, Delete) close it
  in the card's footer instead of trailing its facts ([Editor architecture](docs/develop/frontend.md#device-screen-regions))
- Editor: a running install's **progress sits in the Updates sidebar's install section**, under the
  version rows and above **Check for updates**, instead of at the card's bottom past that row
  ([Update process](docs/develop/update-process.md#progress))
- Panel: a **Climate** panel's off is the **header's power button**, not a mode icon in the row — the row
  carries the entity's other modes only, filled from its middle out, so four modes use the middle four of
  the six buttons instead of starting at the left edge ([Entity panels](docs/user/panels/entities.md#climate))
- Panel: a **Fan** panel's power is the **tile in the middle of the page** and the **power icon in the
  header**, as a light page carries it, instead of the small button between the up and down steps — the tile
  shares its place with the speed slider, so a running fan with a slider is switched off from the header,
  and the settings list moved to that freed middle button so a fan with presets keeps it on both
  orientations ([Entity panels](docs/user/panels/entities.md#fan))
- Panel: a picture area carries **no text of its own** — the camera page, an **Info** panel's picture
  page and a notification popup that sets no message stay empty until the picture is painted, instead
  of showing *Waiting for the camera*, *No camera selected* or the picture's file name
  ([Entity panels](docs/user/panels/entities.md#camera), [Info](docs/user/panels/tools.md#info),
  [Notifications](docs/user/actions.md#notifications))
- Camera: **High** aims at the display's own pixels and may spend **ten seconds** of the panel's time on
  a whole picture (Medium five, Low three) instead of six and four, so a detailed scene stays at
  two-pixel blocks where it used to coarsen to three; the progressive startup layers add up to about
  1.7 s of that, and a moving scene keeps its separate update budget
  ([Entity panels](docs/user/panels/entities.md#camera), [A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))
- Panel: a **Vacuum** panel's page is its status, the four actions and the **Rooms**/**Spot** buttons —
  the six shortcut buttons under them are gone, so the page has no **Secondary Items** option and a
  saved panel's entries there are ignored ([Vacuum](docs/user/panels/entities.md#vacuum))

- Firmware: a **TFT install uses the stock Nextion uploader** — the vendored component now carries only
  the first-chunk retry fix, and a transfer that fails at the fast link rate is power-cycled and retried
  once at 115200 from the firmware, so one TFT works on both fast and slow displays; a failure that
  survives the retry publishes a generic event and the panel's ESPHome log has the detailed cause, and
  the editor shows the elapsed install time without a countdown
  ([ESPHome component](docs/develop/esphome.md))

- Panel: a **Clock** or **Weather** panel's **Date line** draws its entries before the date, so the
  date ends the line — `18.5°C  06/12/2026` — instead of splitting them
  ([Background panels](docs/user/panels/backgrounds.md#weather),
  [Clock](docs/user/panels/backgrounds.md#clock))

### Fixed

- Panel: a **Weather** panel's top line is cut by the 210 px it is shown in and no longer by what the
  widget stores, so an entry pair that fits the row is drawn whole — `21°C  1013 hPa` beside the
  weather icon, where 20 stored bytes cut the pressure to `1013..`
  ([Background panels](docs/user/panels/backgrounds.md#weather))
- Panel: an entity's value is drawn the way Home Assistant draws it — rounded to the display precision
  Home Assistant holds for the sensor, the user's own setting else the one its integration suggests —
  instead of the raw state, so `25.25554847` reads `25.3` on the panel as it does on a dashboard
  ([Items](docs/user/editor/items.md#fields))
- Editor: a **Latest events** row's level badge sits on its message's first line again instead of
  4 px below it, where the warning and error discs read as dropped against the text, and the rail
  stops at the last badge's centre
- Preview: an **Info** panel's picture page shows its picture on its card and thumbnail too — the hub plans the picture before a card renders (as it does a camera card's snapshot) and replays it after the hide that clears the text area, where a card had nothing to draw and showed the area empty while the **Simulated** preview showed the picture ([Info](docs/user/panels/tools.md#info)).
- Editor: the Diagnostics card's **Camera stream** group is there in **Simulated** mode too — its
  numbers came from the panel's own status, which knows nothing about the stream the virtual app
  draws on the preview, so previewing a camera panel showed the picture with no rate, fills or drops;
  the virtual app now reports its stream the way the panel's app does, the card shows the numbers of
  the app the preview draws with, and **Copy report** carries them
  ([Camera panel](docs/user/panels/entities.md#camera))
- Panel: a **Fan** panel's up and down steps, speed slider and settings button responded to no touch at
  all — the page registered them hidden and left touch switched off when it showed them, so `tsw …,0`
  reached the display; a shown control is now touchable
- Panel: a **Media** panel's favorites start on a player that keeps no source per favorite — a Music Assistant player has the favorite's name searched in its own library (`music_assistant.search`, once per name) and plays the item that carries it, where it used to be asked for a source and failed with `Source '<name>' not found for player`; a favorite its library does not hold is skipped with a warning instead of being handed to the player's fuzzy search, and a Sonos player still selects its favorite as a source ([Media](docs/user/panels/entities.md#media)).
- Panel: a **Media** panel's cover is no longer rubbed out while it is painted — the sleeve's widget is the picture's from the pass' first fill to its last acknowledgement, so a title, a volume tick, a refresh or the page's own theme colours write nothing into `tIcon` until the picture is there, an icon that has to replace a cover is written once the pass is over (no `ref` over a half-painted rectangle), a pass the display did not take whole leaves the icon instead of half an image, and leaving the panel cuts the pass short instead of painting the old track over the next page ([The media sleeve](docs/develop/nextion.md#the-media-sleeve)).
- Panel: a **Media** panel's cover is no longer wiped when the player publishes no `entity_picture` for a moment between tracks — the player icon is the fallback for a sleeve with no picture, so a picture that blinks away, or that arrives a moment after the next track's title, leaves the cover that is up and is not fetched a second time, while a failed fetch or a re-entered panel still puts the icon back, and a pass that lands after the page moved on writes nothing; the sleeve changes with the player's **state**, not with `entity_picture` — a player publishes the next track's art a moment before it says the track changed, so pressing next no longer draws the next cover over a song that is still playing; the sleeve shows whatever cover the player publishes, playing or paused, so a paused song keeps its cover and a player that is paused when the page opens gets its cover too, while the icon only goes in when the player publishes no picture — cutting the pass that was still painting, because a pass is seconds of bands and the ones it still owes would land over what comes next, and the next cover takes the sleeve at the stop between two tracks; a picture the hub could not draw is remembered, so it is not fetched again on every update of a player that sits there paused; a **pause** leaves the sleeve alone altogether — a paused player still holds its song, so its cover stays even when it stops publishing `entity_picture` for a moment or republishes the same art under another URL (a refetch would paint the rectangle from its first fill and read as a reset), while the next track it is moved to takes the sleeve; a player's picture path with no internal URL to resolve it against is answered with the error instead of leaving the last track's cover up for ever, and the sleeve is not written at all while a picture it asked for is on its way — the program is streamed straight to the display while the page's own writes wait in a batch, so the icon used to land under the pass and repaint the cover that had started, which also showed in a media card; a cover that arrives broken — the display dropped bands of it, or a write still reached the sleeve while it was painted, from the theme's `tIcon.pco` to a page rendered again — is **painted again whole** instead of being settled on, because the icon over a half-drawn cover is the one thing the sleeve must never show; only a picture that keeps failing leaves the icon ([The media sleeve](docs/develop/nextion.md#the-media-sleeve)).
- Editor: a camera stream's **rate is the draws the panel confirmed**, not every accepted frame — a still scene no longer reports the quality's full frame rate while sending nothing, and **Copy report** names accepted, confirmed and still frames apart (`completed / age`, [A stream measures itself](docs/develop/nextion.md#a-stream-measures-itself)).
- Preview: a widget that is **shown or updated clears the shapes drawn over it** — a `cirs`/`xpic` from a page's own code no longer stays visible under a widget whose rectangle the panel repaints, the way `ref` already cleared it ([The browser simulator](docs/develop/preview.md#the-browser-simulator)).
- Editor: a device card's **hover card stays in the window** — a tile's facts, the Connection card and the Diagnostics card open under their trigger, over it when there is no room below, and capped and scrollable when neither side has room, so a tile low on the page no longer runs its card off the bottom of the screen ([Editor architecture](docs/develop/frontend.md#overlays)).
- Editor: the **Display (TFT)** picker offers the release the firmware needs or **a file you hold**, and
  nothing else — its **From URL** source is gone. The chosen `.tft` stays in place with its name and its
  length beside **Remove** instead of vanishing into a hover hint, the input stays usable, and the picker is
  no longer left in **Uploading…** (the upload answers the picker that started it), so a failed install keeps
  the file chosen with its reason in place; the hub also refuses a `.tft` that ends before the length its
  container declares, instead of staging a truncated file that leaves the display blank. The sidebar is two
  sections and nothing loose between them: the install card carries the picker, progress and failures it
  reports, and the **Update settings** card follows it instead of blocks floating over the sidebar's ground;
  each row's **Install** opens its picker under that row — the TFT's under **Display (TFT)**, the firmware's
  under **Firmware (YAML)** — instead of in one block below both
- Panel: a picture stops being painted the moment the content it belongs to goes — the **Info** panel's
  **next** button turns the page without leaving the Nextion page, so nothing ended the pass that was
  still drawing the picture and its remaining bands landed over the text (or over the next page's
  picture) for as long as a whole pass takes; the page now cuts its own pass before changing what the
  area shows, a closed popup cuts the one painting its picture, and every page switch cuts the pass
  before `goto_page` instead of at the display's acknowledgement, a page too late for the bands already
  on their way ([A draw paces itself instead](docs/develop/nextion.md#a-draw-paces-itself-instead))
- Editor: **Latest events** marks a warning and an error with a filled glyph of its own in the level
  badge — an error is an octagon, so the shape says which level it is and not the amber or red alone —
  and the mark is small enough (11 px in the 19 px disc) that the tint rings it, where the same thin
  outline triangle filled the disc to its edge and read as a clipped circle rather than a warning
  ([Fleet screen regions](docs/develop/frontend.md#fleet-screen-regions))
- Panel: an **Info** panel's picture arrives whole — the text area was hidden *after* the pass that paints
  the picture had started, and hiding a widget repaints its whole rectangle, so the passes still to come
  only painted the blocks they had planned as changed and the rest of the picture stayed black holes; the
  widget now goes before the first fill, the way a notification's picture does
  ([Panel Info](docs/user/panels/tools.md#info))

### Breaking changes

- Panel: the **Weather** and **Clock** panels no longer carry **Show temperature** or **Show home
  temperature** — TFT 1.2.2 draws one top line instead of a temperature line and a line under the
  time, and both reading lines are filled by the panel's own entries, so a panel that showed a
  temperature adds the weather entity (or the room's sensor) to its **Top line**; the stored options
  are ignored, and the air pressure is drawn only where an entry's **Value** asks for it
  ([Upgrading](docs/user/update.md#breaking-changes))

## [0.6.1] — 2026-11-30

### Breaking changes

- Hub: `nspanel_haui.start_camera_stream` takes one setting instead of four — `fps`, `cell`, `band` and `max_runs` are gone and Home Assistant refuses a call that still passes one, so an automation that tuned them stops with a validation error; set `quality` (`high`, `mid` or `low`) instead, the same three the camera panel offers ([Upgrading](docs/user/update.md#breaking-changes))

### Added

- Notifications: a notification can carry **a picture** — `send_notification` takes `image` (an `http(s)` URL, a `/local/…` file or an uploaded picture) or `camera` (a live stream while the popup is open), one of the two, drawn into the popup's body area beside the icon or over its whole width; the message shows until the picture is there, the notification popup's own **Picture quality** option sets how fine a camera frame is, and older firmware keeps the message instead ([Pictures in a notification](docs/user/actions.md#pictures-in-a-notification))
- Panel: the **Camera** panel opens as a popup (`popup_camera`) — tapping a camera on a grid, a row or any other panel shows the picture on top of it and closing the popup returns to where you came from; the camera comes from the item that opened the popup, everything else is the popup's own, it is edited like the other entity popups in **Add panel → Extend a popup**, and its card previews the picture instead of the placeholder ([Panel Camera](docs/user/panels/entities.md#camera)).
- Hub: a camera stream writes one line every 30 s with what a frame cost — `fps`, `fills`, `snapshot`, `plan`, `ack`, `busy`, `cell` — and the device diagnostics carry the same numbers, so a quality is tuned against the panel instead of a guess ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))
- Editor: the **Diagnostics** card shows what a streaming camera is doing — a **Camera stream** tile reads across the card with the frames a second it really manages against the quality's own, the fills, snapshot, plan and draw time of a frame, the block size it settled on (said in words when a busy scene coarsened it) and the frames it lost; the numbers arrive with the status the card already polls and **Copy report** carries them, without the camera's entity id ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))

### Changed

- Panel: the **Media** panel says **Nothing playing** with the source the player is set to — otherwise its channel, otherwise its name — while no track plays, instead of leaving the rail empty, and a player that still publishes its last track keeps showing it ([Panel Media](docs/user/panels/entities.md#media)).
- Panel: the **QR** panel's big code and the **Camera** panel's enlarged picture keep the display at **full brightness** — a page that already holds the idle page off now holds automatic dimming and display-off too, so a code or a picture is never dimmed while it is being scanned or watched ([Panel QR](docs/user/panels/tools.md#qr-code), [Panel Camera](docs/user/panels/entities.md#camera))
- Panel: a **Media** panel's card and thumbnail show the album cover the panel is showing — the program the panel confirmed for that very picture is replayed (`hub/media_cover.py`'s `CoverPrograms`), so the sleeve is no longer a player icon on the cards; a track the device has not drawn keeps the icon ([Panel Media](docs/user/panels/entities.md#media))
- Editor: every tile of the device settings shows what its group currently holds after the group's name, on the tile's one line — the landing shows those values on every tile or, while one group's values would not fit, on none of them, so the list never mixes the two (the values then stay in the tiles' tooltips) ([Device Settings](docs/user/editor/device.md)).
- Editor: the four tools of the Device screen are one dock of icon-over-label cells at the top of the side column, above the **Connection** and **Diagnostics** cards, instead of four full-width pill rows below them — 68px of column where four rows took 184px, 50px on a narrow column, where the labels give way and only the glyph stays (the name and the hover title keep what each one opens); the Themes cell wears the device theme's background colour and the Updates cell a warn dot while a version waits; the **Connection** and **Diagnostics** cards under it ground on the dock's colour — their headings take the card's background instead of the band every other card heading carries, so a folded card is no grey strip between the white dock and the white body ([Editor architecture](docs/develop/frontend.md#screens)).
- Hub: a camera picture is **no longer painted one line per row** — cells merge into rectangles that grow down as well as right, so a night frame shows blocks instead of the horizontal lines a row-only merge left, 266 of its 305 rectangles being one row high ([A picture is not painted one row at a time](docs/develop/nextion.md#a-picture-is-not-painted-one-row-at-a-time))
- Hub: a **grainy frame is drawn from its averaged cells** instead of a step coarser — the smoothing is a fallback at the quality's own cell, never a step in front of every frame, so a detailed scene keeps its texture ([A picture is not painted one row at a time](docs/develop/nextion.md#a-picture-is-not-painted-one-row-at-a-time))
- Hub: a camera stream's **whole paint no longer clears the area to one background colour first** — it sends the picture's own blocks, so a redraw (the first frame, a repair after something drew over the picture, a finer grid) never flashes the panel in the picture's most common colour for a moment; every pixel is still painted, and the stream names its rectangle so a card and Live preview still get the whole picture ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))
- Hub: a camera stream **no longer repaints its whole rectangle on a timer** — the first frame paints whole, an invalidated baseline is repaired whole, and a scene delta that exceeds its run budget may be cheaper to paint whole. A whole pass over its full-paint budget is coarsened to fit, and each whole paint logs its reason ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))
- Hub: a camera stream **keeps its detail** — a busy scene still coarsens the picture to keep up, but a scene that calms down for three frames gets the cells the coarse one got wrong painted at the cell its quality asks for, at most every 4 s, so a page set to *High* no longer spends the rest of its life on 3-pixel blocks after one panning second; the pass is detail over the picture rather than a redraw of it, so nothing flashes, and it is a fraction of a whole paint at that cell (a textured background: 2 818–3 199 fills against 6 100–10 982) ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))
- Hub: **High** targets the display's own pixels, increasing its full-picture budget to ten seconds so the 12 sample backgrounds finish at one or two pixels; the snapshot the camera is asked for is three times the picture area, so a photograph's grain is averaged away by the block that *is* a cell instead of being filtered off the picture or paid for as detail, and the planner compares the RGB565 colours the panel can actually show ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))
- Hub: **every pass of a camera picture builds on the one before it** — only the first layer of a stream covers the area, and every pass after it (the finer layers and the picture itself) sends just the cells whose colour the panel does not already have, so a High start costs 1–7 100 fills including the ladder (median 811 in the standard landscape area; up to 10.9 s enlarged); a pass that does not fit its budget is now drawn a block coarser *over* what is there rather than repainting the picture. *Medium* and *Low* keep their own block size on all 12 sample backgrounds ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))
- Hub: a camera picture is **never made cheap by blurring it**, and a whole paint is bounded by what the panel paints in a handful of seconds — the 3x3 grain median that softened a one-pixel grid is gone, and the panel's measured 650 blocks a second is what a picture may spend (about ten seconds at *High*, four at *Medium*, three at *Low*, against 6 500/2 600/1 950 fills): a picture that does not fit is drawn a block coarser and asks for the rest once the scene calms ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))
- Hub: **Medium** and **Low** aim at 3 and 6 frames a second, and carry their own wider dead band (28 and 32 a channel against 24) — a bigger cell moves further between frames, so the band grows with the cell instead of the picture paying for its noise ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))
- Hub: a camera frame **costs its paint** — the next snapshot is fetched while the panel draws the last one instead of after it, and a display that is still painting is looked at again 100 ms later instead of a whole interval later ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel))
- Hub: a camera frame **no longer waits for its own fence between programs** — a firmware that reports `draw_pipeline` holds one program while it streams another, so the panel goes from one program straight into the next instead of idling for a round trip; every report names its program, and a program the hub cannot place ends the pass in a whole paint ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel), [A panel that takes one program ahead](docs/develop/nextion.md#a-panel-that-takes-one-program-ahead))
- Hub: a picture drawn in passes **clears its rectangle once** — the first pass paints the whole area in the picture's own dominant colour and every pass after it repaints only the blocks that are visibly off, so a cover or an info panel's picture sharpens in place instead of blinking back to a flat colour between passes, at no cost to its detail (`show_image`, a media player's cover art and an info panel's picture alike)
- Hub: a picture drawn in passes **sharpens in even steps** — the layers are 16-pixel blocks, then 8, then 4, then the picture (they were 32 then 8), so a media panel's sleeve and an info panel's picture are recognisable within a fraction of a second and never sit on a coarse grid for the seconds the whole paint takes; the picture's own grid is unchanged in every case, because a layer still spends only what its plan leaves over ([Panel Media](docs/user/panels/entities.md#media), [Images on the panel](docs/user/actions.md#images-on-the-panel))
- Hub: a still picture is **no longer painted one line per row** — cells are merged into rectangles that grow down as well as right, the same way a camera frame is (one shared helper for both), so a cover or an info panel's photo shows blocks instead of the horizontal lines it had ([Images on the panel](docs/user/actions.md#images-on-the-panel), [Panel Media](docs/user/panels/entities.md#media))
- Docs: the user guide is shorter and grouped by task — the 21 panel and popup pages became five (backgrounds, grouping, entities, tools, popups), hub settings, backup and version compatibility merged into the setup pages, and the FAQ merged into troubleshooting. The developer guide lost its five frontend pages and the Nextion script inventory to the pages they belonged to, and every page was cut to its facts. Old addresses redirect ([Docs](README.md)).
- Editor: the **Simulated** preview draws a camera stream the way a panel does — the sandbox firmware reports `draw_pipeline` and holds one program behind the one it paints, so the preview takes the hub's lookahead path instead of a slower one no current panel runs, and a refused program, a `draw_cancel` or a page change drops the held one just as the firmware does ([Live preview and cards](docs/develop/preview.md#simulated-and-live))

### Fixed

- Hub: a physical hardware button with **no entity assigned and its relay turned off** no longer toggles that relay — the hub used to fall back to the built-in relay when it had no entity to run, so pressing the button switched the relay even though **Use Relay** was off ([#129](https://github.com/happydasch/nspanel_haui/issues/129), [Hardware buttons](docs/user/editor/device.md#hardware-buttons)).
- Panel: a **Vacuum** panel's battery icon no longer disappears — the header slot the page draws it in is its own, so a notification event can no longer hide it (or tint it as the notification indicator) — and a full or nearly empty battery shows the battery glyph instead of the alert circle that stood in for the missing `mdi:battery-100` / `mdi:battery-0` ([Panel Vacuum](docs/user/panels/entities.md#vacuum)).
- Editor: opening a sidebar over the preview no longer ends **Live** or restarts the preview behind it — the screen keeps running and its session stays attached, so a setting can be changed while watching the panel, and the sidebar's scrim keeps the panel out of reach meanwhile; only leaving the preview itself (another device, the **Panels** view, Fleet) ends Live ([The Live Preview](docs/user/editor/README.md#live)).
- Panel: **every program of a camera pass keeps the display's own pace** — the firmware put the 2 ms render pace back under a program that had already started behind the one reporting, so from the second program of a pass on the panel was fed at the render pace instead of its own; the pacing now comes back when the last program has ended ([A draw paces itself instead](docs/develop/nextion.md#a-draw-paces-itself-instead))
- Firmware: **drawing no longer costs the panel its responsiveness** — a display write now goes into a transmit ring instead of blocking the loop, and the command pass that runs on every acknowledgement costs the commands still waiting instead of the whole queue, so a picture or a camera stream is painted at the same speed while the device stays as responsive as it is when idle ([Every acknowledgement runs a component phase](docs/develop/nextion.md#every-acknowledgement-runs-a-component-phase))

## [0.6.0] — 2026-11-29

### Added

- Hub: `nspanel_haui.show_image` draws an image into a rectangle on whatever page the panel is showing — the hub downloads it, rebuilds it from a few hundred `fill` rectangles in the display's own 65 536 colours and hands that program to a new firmware action (`draw_runs`), which streams it to the display in slices in about half a second — and `nspanel_haui.clear_image` paints the rectangle back to the page's background colour; a logo, an icon, a QR code or a chart comes out crisp, a photograph as a coarse mosaic, the editor's **Simulated** preview shows the same image while it shows that page, and neither the HMI nor the TFT changes ([Images on the panel](docs/user/actions.md#images-on-the-panel), [firmware surface](docs/develop/esphome.md#actions)).
- Hub: `nspanel_haui.show_image` also takes `path` instead of `url` — a file in the `www` folder of the configuration, the one Home Assistant already publishes at `/local`, so an image you have as a file needs no web server to reach the panel ([Images on the panel](docs/user/actions.md#images-on-the-panel)).
- Hub: `nspanel_haui.start_camera_stream` keeps a camera's picture on the panel — a snapshot a few times a second, drawn as only the rectangles that actually changed since the last frame the panel received, so a still scene sends nothing at all and one person walking costs a handful of rectangles per frame — with `nspanel_haui.stop_camera_stream` to end it; a frame the panel is still drawing is skipped instead of queued, the stream ends by itself on a page change, a sleeping display, a TFT install or a camera that stops answering, and no firmware change is needed ([A camera on the panel](docs/user/actions.md#a-camera-on-the-panel), [why it needs no firmware](docs/develop/esphome.md#a-camera-stream-needs-no-firmware-of-its-own)).
- Panel: a **Camera** panel type keeps one camera's picture on the display — the camera is picked in the panel editor and the hub's stream paints the camera page's big text area — the `tText` widget's own rectangle, cropped to fill it, the way the media panel's cover art goes where its icon is, while painting only what changed; the picture is painted whole when it appears and again only when the area was drawn over, so a plain refresh never flashes it — the paint that shows it may spend six times an update's rectangles, so it arrives at the quality's detail instead of as a coarse mosaic; one **Picture quality** setting decides that detail and the rate together, because on this display they are one budget: *High* draws 2-pixel cells at a frame a second, *Medium* 3-pixel cells at two, *Low* 6-pixel cells at four, where a frame rate the display cannot paint was a knob that did nothing; the editor's preview — **Live** as well as Simulated — and a panel card show that picture rather than an empty area; the page says *Waiting for the camera* until the first snapshot is drawn and *No camera selected* when it has none, and the stream starts when the page is shown and ends when it is left, so nothing runs in the background ([Camera panel](docs/user/panels/entities.md#camera)).
- Panel: the **Media** panel's **Media favorites** list is offered again — the page's star opens the panel's media favorites and Sonos favorites in one list, a Sonos favorite selects a source and a content id starts with `play_media`, and the star only appears while there is one to play; the sleeve is painted as a card of its own, so it stays a rectangle even when no cover art is drawn in it ([Panel Media](docs/user/panels/entities.md#media)).
- Panel: the **Media** panel draws the player's cover art in place of the music icon while it publishes one - its `entity_picture`, fetched and rebuilt as `fill` rectangles inside the icon widget's own rectangle (the position and size come from the TFT's layout for each display model), drawn in a coarse pass first so the sleeve shows the picture at once and then sharpened to one fill per display pixel, and replaced whenever the track, station or source changes; a player without one, a picture that cannot be loaded and a panel whose firmware cannot draw all keep the icon, and the page stays responsive while a cover loads because nothing waits for the download ([Panel Media](docs/user/panels/entities.md#media)).
- Panel: a **Camera** panel's card and thumbnail show its picture instead of *Waiting for the camera* - the panel list, the panel editor and the Add panel catalog ask the hub for one whole paint of the picture area planned from the camera's own snapshot at the quality the panel is set to (`plan_still_frame`), and a device that does show that panel for that camera keeps being replayed as it was, so a card looks like the panel and not like a screenshot of another screen - a sample camera, which is what a new panel is previewed with, shows one of the instance's own cameras while it has one, and a drawn picture only when it has none, so the committed docs screenshots stay the same on every machine - a camera that does not answer leaves the card on the placeholder, and a camera card's render is no longer kept in the browser, because a picture is stale by the next visit and far too large for the kept-render list ([Panel Camera](docs/user/panels/entities.md#camera)).
- Panel: an **Info** panel holds pages you fill in yourself — each entry of its *Pages* option is a text written over as many lines as you like and fitted to the largest font that holds it, or a picture from a URL, a `/local/…` path or a file you pick in the editor, which is uploaded to Home Assistant and served back to the panel; the panel shows one page at a time, the header's inner right button turns to the next and wraps, and the panel is left on the page it was turned to — a picture is cropped to fill the page's own picture area with its name standing in until it is there, and a page's text longer than the area is cut after the first screen with a warning in the log; a panel you have not written yet starts on two demo pages, and a text draws any icon it names by its own name — `mdi:lightbulb` becomes the icon, while a name no icon matches stays as written with a line in the log — ([Panel Info](docs/user/panels/tools.md#info)).
- Display: **Cool Glow**, **Warm Glow** and **Dusk** join the *Background* pictures — a cool teal-and-amber, a warm rust-and-orange and a violet dusk gradient that already carry the contrast for white text, so they are used as drawn instead of dimmed, and they slot in ahead of the seasonal tiles at picture ids 4–6 in both display models ([Background pages](docs/user/editor/themes.md#background-pages)).
- Panel: the **Camera** panel's header carries the QR panel's magnifier, which shows the picture over the whole content below the header — full visible width in landscape, the whole area under it in portrait — and a new **Start enlarged** option opens a panel that way; the page's own shortcut buttons are hidden while it is on, because the display sends a touch to the widget under the finger and never to the pixels a picture painted over it, pressing the button again brings them back, and an enlarged picture holds off the idle page the way the big QR code does — the picture is a stream per rectangle, so the switch ends one and the next paints its whole area ([Panel Camera](docs/user/panels/entities.md#camera)).

### Changed

- Panel: the **Media** panel's favorites star sits in the title bar instead of the page — the page compiles no favorites widget any more, so the star takes the header's second right slot and only a panel whose options list a favorite shows it; that slot is not the player's power or stop button, which the media page no longer has at all ([Panel Media](docs/user/panels/entities.md#media)).
- Display: the **info** and **camera** pages show one row of buttons that shows the panel's **Shortcuts**, and the info page keeps one large text area that a panel's pages are shown in, instead of compiled pages you turn; the media page has no shortcut row and no favorites widget — its sleeve sits at 170 px beside a track rail, with the progress bar across the full visible width in the strip right under the title bar, the track title and artist aligned to the rail's right edge above the transport trio, a volume − / + pair under the sleeve, and the favorites star in the title bar's second right slot, which a media panel without favorites leaves empty because it has no power button — and its sleeve is a card that keeps its rectangle whether or not a cover is drawn in it, while the camera page's picture widget is now `tView`
- Display: TFT **1.1.4** restyles the existing [Media panel and player popup](docs/user/panels/entities.md#media) around an edge-to-edge album sleeve — the cover art fills the body, the track and artist sit beside it in landscape and below it in portrait, a volume slider replaces the −/+ buttons, and shuffle and repeat are no longer on this screen. Tap the artwork for sources, the star for favorites and the group icon for speakers; playback stays one tap away.
- Hub: the display install's step progress is estimated from the file itself instead of a fixed 15 minutes — the whole estimate follows the file's size, because a shorter file is fewer 4 KB chunks for the display to write and acknowledge, and only the wire time also follows the panel's display link rate (`display_baud`, the rate the firmware's boot scan settled on) and the length the file reports, read off-worker when the upload starts. A panel that fell back to 115200 bps gets about 31 minutes and its install timeout moves with it (20 minutes at 921600 bps, 36 at 115200) instead of failing a transfer that is still running, and a small repair or custom TFT now reads in seconds-to-minutes: the ~465 KB repair file about half a minute, where it used to promise 13. The rate and the size are frozen when the upload starts, because the new TFT can boot the link faster and a URL can be overwritten mid-transfer; a file that reports no length keeps the shipped file's, and the firmware estimate is unchanged, since that image flashes over the network ([Update process](docs/develop/update-process.md#progress)).
- Panel: an **Info** panel saved with the old one-screen text option keeps that screen — its lines stay one text — and a line that starts with `image:` there becomes a page of its own, so a panel that mixed texts and pictures now shows them as pages instead of only its first line.
- Hub: `show_image` `quality` reaches 12 000 rectangles instead of 769 — and it is the total for the whole draw, the coarse layers included, not extra — and a pass is streamed in slices the panel can hold instead of one program, so a larger rectangle is no longer limited by the panel's memory, and each run travels in a third less space (five base-36 numbers; the firmware decodes them back into `fill`) — the ceiling is now the time a caller is willing to wait: the hub plans 2 ms per rectangle, so the top of the range is at most about 24 s, and a photograph is still a mosaic that belongs in a page background picture ([Images on the panel](docs/user/actions.md#images-on-the-panel)).
- Display: a draw no longer runs at the pacer's one-instruction-per-2-ms — the firmware switches the pacer off for the length of a `draw_runs` program and keeps a window of twelve `fill` instructions in flight, adding the next only when the display acknowledged one, so an image is drawn at the display's own rate instead of at `runs × 2 ms`: several times faster on a healthy panel, up to the serial link's ~3 700 instructions a second, while a display that needs longer is throttled rather than overrun and a stalled one fails the program instead of holding the pacer off; the hub's fence timer tolerates such a panel and the log line reports the runs per second it reached ([Pacing](docs/develop/nextion.md#a-draw-paces-itself-instead)).
- Hub: `show_image` paints its rectangle as one `fill` in the picture's own most common colour plus only the blocks that differ from it — the canvas is found with the picture instead of being black, so a logo's field, a photo's sky and the margins a letterbox leaves cost a single instruction: half the runs on flat art, a quarter on a picture with a large area of one tone, and at the same `quality` a finer grid, since the budget then goes on the detail that is actually there ([Images on the panel](docs/user/actions.md#images-on-the-panel)).
- Editor: badges, count bubbles, the repeat count and the item type chip take their own type step one below the caption — `--haui-text-badge` at 11px — so a pill sits inside the row's text instead of competing with the meta line beside it ([Visual foundations](docs/develop/frontend.md#text-sizes)).
- Editor: the inventory footer's update and integration-version figures line up at the card's end, the way the events footer's actions close the card beside it
- Editor: **Live** ends by itself the moment the editor moves away from the preview it belongs to — switching device, opening the **Panels** view or Fleet, or any sidebar such as **Edit panel** — so an edit never runs against the panel on screen, and returning to the preview shows Simulated again instead of resuming a live session behind a sidebar ([The Live Preview](docs/user/editor/README.md#the-live-preview)).
- Display: in TFT **1.1.3**, the camera gets its own page, a large picture area between two columns of mode buttons in landscape and above the row of them in portrait, so the info page keeps its own text area; every slider knob is 10 px wide, the spinner draws the sprite sheets at their new picture ids, and every solid page carries its generated theme code in `Preinitialize` — so a panel installs the display file once through the ordinary update ([Editing the HMI](docs/develop/nextion-editor.md)).
- Repo: the integration manifest names its Home Assistant category — *DIY & makers → Boards & hardware interfaces*, the one the ESPHome integration sits in — so the integration is filed where its firmware lives instead of under no category at all, and the HACS validation no longer warns about it.
- Display: the **Modern** background — the System page's own backdrop, and `modern` wherever the *Background* option names it — is redrawn in the soft-glow style of the newer glow tiles: a dark navy with a cool light rising from the low-left, a warm ember high-right, a dot texture in two corners and no dimming on the way from its source picture, replacing the faceted polygons, with the spinner frames re-rendered onto it ([Editing the HMI](docs/develop/nextion-editor.md)).
- Editor: the panel editor's collapsible sections — **Configuration**, the panel's item lists and **Advanced** — all start folded, so the sidebar opens on the panel preview and the section headings; a section still opens by itself when a marked field inside it explains why Save is refused.
- Display: the **Spring**, **Summer**, **Autumn** and **Winter** backgrounds are redrawn as distinct illustrated scenes — blossoms over a dusk meadow, a sail on a warm evening coast, autumn canopy over layered hills, and moonlit alpine ridges — and dimmed less so their colours and details read more clearly without losing the dark text palette ([Editing the HMI](docs/develop/nextion-editor.md)).
- Hub: an image now arrives in three passes instead of two — a coarse layer of 32-pixel blocks, then one of 8, then the picture — so a media panel's sleeve and an info panel's picture step from big blocks to the artwork they show instead of jumping from a colour wash to the finished draw, and the layers cost the picture nothing because they may only use the runs its own plan leaves over: the plan keeps the grid the same `quality` buys in one pass, where the old 60-run preview could cost it a block step ([Images on the panel](docs/user/actions.md#images-on-the-panel), [Panel Media](docs/user/panels/entities.md#media)).

### Fixed

- Editor: the selected panel's Home and Idle toggles and its Edit, Duplicate and Delete buttons take a row each when their labels no longer fit beside each other, and a label wraps inside its own chip as a last resort, so a longer translation or a larger text size no longer pushes the label out of the card.
- Updates: **From local file** no longer needs an **Internal URL** — the panel downloads the uploaded TFT or firmware from the address Home Assistant detects for itself when none is set (`helpers.network.get_url`, the address a media cover is fetched from), and only an instance that knows of no reachable address refuses the install, naming the setting and where to change it ([Installing a local TFT or firmware image](docs/user/update.md#installing-a-local-tft-or-firmware-image)).
- Updates: **From local file** takes a file every time it is chosen — the input holds the file it was given, so choosing the same one again (the retry after a failed upload, or a rebuilt `.tft` of the same name) raised no change and kept the first contents queued; the chosen file's name is shown under the field, and picking any file, the same included, replaces what the install sends ([Installing a local TFT or firmware image](docs/user/update.md#installing-a-local-tft-or-firmware-image)).
- Updates: **From local file** no longer fills the staging area — a staged file is released five minutes after the panel last read it (it asks for 4 KB at a time, so a running transfer keeps it) or 20 minutes after the upload when the panel never read it, instead of an hour; a retry for the same panel replaces the file its earlier attempt left behind, and the *Too many update files are currently staged* refusal names the wait instead of saying *shortly* ([Installing a local TFT or firmware image](docs/user/update.md#installing-a-local-tft-or-firmware-image)).
- Panels: the **Camera**, **Info** and **Clock** pages' shortcut buttons sit flat instead of on a lighter card — a filled tile behind an icon read as a switch, and these buttons only ever showed their item's state in the icon's colour; the solid pages now use the page colour and the clock page the tone of the *Background* picture itself, and the press still lifts ([Panel Camera](docs/user/panels/entities.md#camera), [Panel Info](docs/user/panels/tools.md#info), [Panel Clock](docs/user/panels/backgrounds.md#clock)).
- Preview: replay confirmed image and camera updates for late viewers, preserve unrelated drawings during repaints, and keep stale page acknowledgements or reconnects from clearing or restoring the wrong screen ([Preview](docs/develop/preview.md)).
- Camera: show the first snapshot in progressively finer layers, recover from lost draw reports, and avoid repainting the scene when a sharper grid cannot fit.
- Camera: the **Picture quality** now draws the picture it names — a whole paint could only merge neighbouring cells whose colours were *identical*, so a photograph cost one `fill` per cell and the run budget then coarsened the grid a step, leaving every quality one coarser than promised (*High* drew 3-pixel cells, with a quarter more error than the 2-pixel picture it replaced) and never sharpening back; neighbours within twelve colour steps now share one rectangle on the paint that shows the picture, which fits 2-pixel cells inside *High*'s budget on every camera area, while an update stays exact ([Panel Camera](docs/user/panels/entities.md#camera)).
- Camera: a stream pauses while the display is dark and paints the whole area again when it wakes, and a camera that stops answering is retried (slowing to one attempt every 30 s) instead of ending the stream — both used to leave the panel frozen on its last picture until the page was opened again.
- Camera: a dashboard card or thumbnail of a camera panel no longer sits on *Waiting for the camera* once the stream has run for a while — when the replay can no longer describe the area, the render asks the stream for a fresh whole picture and the next one carries it.
- Hub: a `fill` a page sends into the camera's rectangle now tells the stream that owns it, the way `show_image`, `clear_image` and a media cover already did — the picture is painted whole again instead of keeping the ghost of the wiped area.
- Hub: the picture a camera stream is still painting stops with the rectangle it belongs to — the magnifier that gives the camera page its buttons back, another camera or another quality drops the rest of the pass in flight in the same worker turn that clears the area, so the new area shows its own picture at once instead of after a full-screen frame nobody is looking at.
- Hub: a still image is planned on the **finest** grid its run budget allows — the search probed only one way while the run count can rise as the grid coarsens, so a budget could land on a grid that was both coarser and dearer than one below it (at `quality: 200` a test photo was cell 10 where cell 6 cost fewer runs).
- Hub: two panels showing the same camera fetch and decode one snapshot between them instead of one each per frame, and a camera frame is planned on a copy of the stream's planner taken on the panel's worker rather than read while the worker may replace it.
- Hub: saving a camera panel while it is on the screen no longer freezes the video — the stop a page's cleanup asks for is only a request, and the start that keeps the running stream withdraws it, where before the scheduled stop landed on the stream the same turn had just kept, leaving the picture on its last frame with no stream and no placeholder; a TFT install now ends the stream before the display refuses its next frame, and no draw may be started into a transfer at all ([Panel Camera](docs/user/panels/entities.md#camera)).
- Hub: a `show_image`, a `clear_image` or a media cover drawn into the camera's rectangle makes the stream paint that rectangle whole on its next frame — one owner per rectangle, and any other writer tells it — so the picture no longer keeps a hole where the other program painted; the page replay is also bounded now, because a camera page never repaints its rectangle whole and every distinct fill a moving scene produced used to stay in it for the length of the stream ([Panel Camera](docs/user/panels/entities.md#camera), [Preview](docs/develop/preview.md)).
- Preview: a late Live viewer is never seeded with a composite of leftovers — when the replay can no longer describe the camera's area whole, the stream paints it for the viewer instead — and the Simulated preview now answers a draw slice with the same fence the panel sends, so it shows the busy display and the refused slice a real panel has ([Preview](docs/develop/preview.md)).
- Hub: a camera frame skipped because the display is still drawing no longer advances the stream's painted-image model; the next delta is planned against the frame that actually reached the panel.
- Panel: a camera page that is drawn again — a reload, a theme change, a second panel on the page — has its picture painted whole by the stream instead of replaying the frame the page remembers, and so does a picture the panel did not take whole (a slice it never took, one it refused twice, one another draw cut short): a delta is only true while the panel still shows what the stream painted, and nothing else ever cleared that rectangle again, so the page used to end up with changed rectangles over a picture that was no longer there ([Panel Camera](docs/user/panels/entities.md#camera)).
- Editor: a picture in the Simulated preview, the Live preview and a panel card is painted into one canvas instead of one element per rectangle — no white seam between scaled pixel rectangles either, which the crisp-edged SVG layer was working around — and a stream no longer makes the editor page sluggish: a 6 000-run picture held 6 000 nodes and the browser spent ~71 % of its time painting them, where it is now 14 nodes. A frame also paints only the rectangles it added to the picture instead of the whole picture again — a 100-rectangle delta used to repaint all 1 851 rectangles of the picture, and the canvas it painted into was recreated every frame — so a Simulated preview no longer flashes the picture whole on every frame; a picture sent again replaces the one under it instead of stacking on it, and a page re-render keeps a camera stream that had to coarsen instead of starting it again from a full paint ([Preview](docs/develop/preview.md)).
- Editor: the update triangle on the Device screen's selected device chip is as readable as the name beside it in a light theme — the mark takes the chip's label colour instead of the warning tone, which the blue fill left at 1.3:1
- Firmware: a page change stops a draw in flight instead of letting the rest of the image paint onto the new page — `goto_page` stops both draw scripts, clears the program and restores the pacer, and the hub drops its slice queue at the same point, so the band already on its way finishes on the old page and a report for the cancelled pass is ignored ([Pacing](docs/develop/nextion.md#a-draw-paces-itself-instead)).
- Firmware: a run the queue did not take now fails the slice instead of being counted as sent, so the hub re-sends the image once and a gap cannot be reported as success; the report also forgets a finished program, so a later buffer overflow cannot repaint a band of an image that is long done, and a retry stays one-shot ([Pacing](docs/develop/nextion.md#a-draw-paces-itself-instead)).
- Hub: `show_image` keeps two images in different rectangles on the page replay instead of deleting every earlier fill — a late editor viewer, a card render or a reconnect sees both; drawing over the same rectangle still replaces that image, and `clear_image` only removes what it covers ([Images on the panel](docs/user/actions.md#images-on-the-panel)).
- Hub: `show_image` refuses an empty `path` or `url` with a validation message instead of reading the `www` folder or fetching nothing, and an image that would decode to more than 16 million pixels is refused before it is decoded ([Images on the panel](docs/user/actions.md#images-on-the-panel)).
- Editor: a widget the hub updates over a drawn image now shows through it in the Live preview and the card replay — the image is split around the widget's rectangle and survives everywhere else, instead of covering every widget on the page; a touch only cuts it where the widget has a pressed look, so tapping a label or a hotspot leaves the picture whole ([Images on the panel](docs/user/actions.md#images-on-the-panel)).
- Hub: `show_image` re-sends an image once when the panel reports that it did not take every rectangle, instead of leaving the picture with the gaps that lost runs leave — and a panel whose firmware predates the acknowledged draw (`draw_format` 1) is sent slices of 64 rectangles instead of 8 000 characters, so the display can drain its receive buffer between them instead of overflowing it (which a detailed image of one-pixel-high rectangles does, leaving thin gaps and stray coloured strips), with one warning naming the old firmware ([Pacing](docs/develop/nextion.md#a-panel-that-drops-runs)).
- Release: a development build continues the version cycle the branch reports instead of falling back to the newest stable tag's next patch, so a cycle opened with `base: 0.6.0.dev0` keeps building `0.6.0.dev<run>` — the dispatch after it no longer publishes a *lower* version than the branch, and one that queued behind another build fast-forwards to the tip of `dev` before it derives its own ([Published development firmware](docs/develop/release.md#published-development-firmware)).
- Release: a development build never publishes a version that orders below a dev release already tagged — the `X.Y.Z.devN` tags are a floor under the cycle, the way the newest stable tag's next patch already is, so the newest dev build is the highest version in Home Assistant, in the hub's **Development** channel and in the GitHub release list instead of reading as an older release that is never offered as an update — and the branch reports the `0.6.0` cycle again, which the bug had reset to `0.5.9` ([Published development firmware](docs/develop/release.md#published-development-firmware)).
- Hub: `show_image` sends the run format the panel's firmware reports (`draw_format`, new in the handshake) instead of always the base-36 one — a panel on firmware that predates the packing refused every run and drew nothing at all while the editor's preview showed the image, so the wire format is negotiated now and such a panel is sent the `fill` instructions themselves ([Images on the panel](docs/user/actions.md#images-on-the-panel)).
- Editor: a Simulated preview's states end with the preview itself — leaving it for another device, the **Panels** view, Fleet or a sidebar, or closing the browser tab, drops them instead of leaving them on the device's virtual app for the next ten idle minutes, where a card render drew a simulated state as the panel's own; **Reset sandbox** in the Diagnostics card still does the same while the preview stays open ([The Live Preview](docs/user/editor/README.md#the-live-preview)).

## [0.5.8] — 2026-11-27

### Added

- Hub: **Configure** on the NSPanel HAUI integration card opens the hub's own settings — the **Hub name** Home Assistant shows for the integration, and the **Default time format**, **Default date format** and **Default locale-aware date layout** every panel inherits while its own format is **Default** — so a hub can be renamed and its display defaults changed after setup without opening the editor, and per-panel settings stay in the editor ([Hub settings](docs/user/install.md#hub-settings)).
- Editor: the Device screen's **Updates** sidebar offers **Repair display** under the installed versions — after a confirmation the hub installs the release's minimal repair TFT for the panel's display model and then the TFT this firmware needs, so a display that stays blank, sits on **Waiting for Initialization** or never finishes the 11 MB file is recovered from the editor instead of a Nextion Editor session ([Repair display](docs/user/editor/device.md#updates)). The action, the manifest's `repair` block and both repair TFTs ship together — a one-page Editor project per display model at about 465 KB, a twenty-fifth of the normal file — so a release publishes the block and the sidebar offers the repair ([The repair TFTs](docs/develop/nextion-editor.md#the-repair-tfts)).

### Changed

- Display: both release TFTs report **1.1.0** where they reported 0.4.8, and the firmware requires that version, so every panel installs the display file once through the ordinary update — the pages, widgets and scripts are unchanged, only `system.tftVersion` moved, so a repaired display ends on the same number an ordinary install does and the repair file (`1`) stays distinct from the release file ([Display repair](docs/develop/update-process.md#display-repair)).
- Editor: one type role per text, so the editor stops drifting — badges, count bubbles, the repeat count and the item type chip are one quiet pill look (12px, text weight, no uppercase) instead of 10, 12 and 13px with weights from 400 to 600; a value is 13px at 500 everywhere (Fleet's footer figures, the tile values, the event scope) and secondary text 12px at 400; the name a row or card is listed by takes a new 14px step between a value and a card title — a Fleet card's device name, an inventory row's device, a panel row, an item row, the dashboard card's device — while the name of a choice inside a control stays on the 13px value step; buttons and menu items take the 13px text step instead of inheriting the body step; and the eyebrow step is one recipe (10px, 600, `.05em`, uppercase). The whole ladder also sits one step below Home Assistant's own type — body text 15px to HA's 16px, card titles 15px, names and values 13px — so the dense screens read a little tighter at every depth, and `check_frontend_styles.py` now refuses a raw or off-scale size, half an eyebrow, 600 or tracking outside it, and a pill that resizes its own text ([Visual foundations](docs/develop/frontend.md#text-sizes)).
- Editor: the screens' content column stops at 1440px and centres instead of stretching across a wide monitor — Fleet's cards and device table and the Device screen's workspace and side stack keep their proportions, while the titlebar and the footer stay full-bleed ([Editor](docs/user/editor/README.md)).
- Editor: a card's header and footer bands are a quiet neutral step instead of the theme's heavy grey bar — one `--haui-surface-band` token mixes 6% of the theme's text colour into the card ground, so Fleet's inventory and events cards, the Device screen's workspace strip, the sidebars' title strips, the panel groups and every card heading open and close a card on the same neutral note, in light and dark themes alike, and a theme change moves all of them at once ([Editor](docs/user/editor/README.md)).
- Editor: Fleet's two overview cards now close with a footer — the inventory's **Updates** and **Integration version** figures sit under the device table instead of beside its title, as one line of `label value` runs that never wraps, and the update button keeps the title's row at its end on a phone instead of dropping to a row of its own; **Latest events** keeps **Reset**, **Last 24 hours** and **Logs** under the timeline instead of on its title line, so both headers stay short and the actions stay at hand ([Editor](docs/user/editor/README.md)).
- Editor: Fleet's two overview cards now read title then value the same way — **Latest events** carries the window it covers beside its title, right after the count, where **Last 24 hours** or **Since 14:32** used to sit in the header's bottom corner, so its second line is the device scope alone, exactly as the inventory heads its own card with **connected / total** and the sentence under it ([Editor](docs/user/editor/README.md)).
- Docs: the display-side script cleanup is recorded as shipped instead of pending — both TFTs (1.1.0) already carry it and recompiling the committed HMIs reproduces them byte for byte — and [Editing the HMI](docs/develop/nextion-editor.md#compiling-a-tft) now walks through turning an `.HMI` into a `.tft` in the Nextion Editor: the two steps that make a compile, the `Component overlap` warnings that are by design, and the artifact check that proves a TFT belongs to its source ([HMI event scripts](docs/develop/nextion.md#the-hmis-event-script)).

### Fixed

- Editor: reordering works by touch — a finger or a pen on a grip now drags a Fleet card or row, a panel row, an item or a swipe, where mobile Safari and Chrome start no HTML5 drag and the grip did nothing at all; the same drop markers show as for a mouse, panels still cross between Navigation and Hidden in one drop, the click a drag ends with no longer selects the row it landed on, and a grip held near the edge of a long list scrolls it ([Editor](docs/user/editor/README.md)).

## [0.5.7] — 2026-11-27

### Added

- Editor: the Device screen's side stack opens **Logs** for the device shown, between **Themes** and **Updates**, so a device's log lines no longer need the fleet overview ([Editor](docs/user/editor/README.md)).
- Editor: the device's **Diagnostics** card names the **Display link** — the UART baud the panel runs at, 921600 bps with a current TFT and lower with an older one — in the Versions tile and in **Copy report**, so a panel that fell back to a slow display link is visible without the ESPHome log ([Editor](docs/user/editor/README.md)).

### Fixed

- Display: the boot baud scan now recovers a display that stays silent instead of giving up for the rest of the boot — the probe re-enables the display's command returns (a just power-cycled Nextion answers nothing without it), a failed scan leaves the link at 115200 rather than at a rate nothing answers, and the scan is retried three times a minute apart. A panel that sat on the TFT's **Waiting for Initialization** page is brought back by a firmware update in the meantime; this keeps the scan from needing one.
- Display: a **TFT install** the display cannot hold at 921600 bps is retried once at 115200 bps — the panel power-cycles the display first, because a failed transfer leaves it waiting for data, and reports the install as failed only if the retry fails too; a download or heap error is not retried, since another transfer would not fix it ([Troubleshooting](docs/user/troubleshooting.md#the-panel-refuses-every-tft-upload)).
- Display: a failed boot scan now keeps its 115200 bps fallback for the retries instead of switching back to the rate nothing answered at, so the fallback gets the window it exists for ([Display baud](docs/develop/esphome.md#display-baud)).
- Editor: a fact keeps its reading on its label's line. The tile card is wide enough for the widest translation's label beside a reading such as **921600 bps**, and a label that still does not fit wraps instead of pushing the reading onto a line of its own, so **Diagnostics -> Versions** shows **Display link** on one line ([Editor](docs/user/editor/README.md)).
- Firmware: the vendored `nextion` patch resolves from the directory the package was fetched into instead of from `master`, so a build compiles the patch that shipped beside its own YAML — a panel installed from `dev` used to stop at `no member named 'tft_upload_display_fault'`, and no `ref:` is left to drift from the package or to serve a stale component cache ([Troubleshooting](docs/user/troubleshooting.md#esphome-stops-with-couldnt-find-remote-ref)).
- Update: the TFT version check logs `Checking installed version` once per check instead of twice when the display has already reported its version, so the line whose `installed=` is empty is the only one that means the display told the hub nothing ([Troubleshooting](docs/user/troubleshooting.md#the-panel-refuses-every-tft-upload)).
- Hardware buttons: a button assigned a scene, script, button, lock, vacuum or input select now runs that domain's own action instead of sending a `toggle` the domain does not provide, so a scene on a hardware button with its relay off activates instead of failing with a Home Assistant service error ([Hardware buttons](docs/user/editor/device.md#hardware-buttons)).
- Grid: a tile's power button sends `turn_on`/`turn_off` only to a domain that has them; a scene, script, button, lock, vacuum or input select runs that domain's own action, so a lock tile's power button locks and unlocks instead of failing with a Home Assistant service error ([Grid](docs/user/panels/grouping.md#grid)).
- Editor: a failure above the **Fleet** inventory is now red like every other failure in the editor instead of amber, so a status refresh that failed no longer reads as a warning; the refresh failure is still announced politely rather than as an alert ([Editor](docs/user/editor/README.md)).

### Changed

- Editor: the Device screen's **Themes**, **Logs**, **Updates** and **Backups** buttons no longer take four full-width lines on a narrow screen — two per line below 980px and one row of icon tiles on a phone, where the value each one showed takes no room and stays in its name for a screen reader ([Editor](docs/user/editor/README.md)).
- Editor: the Fleet inventory's title and device count stay visible on phones, with update and integration-version labels beside their values in a compact two-column strip instead of crowding the header's right edge ([Editor](docs/user/editor/README.md)).
- Editor: every card heading now sits on the soft surface, one step above its body — **Device inventory**, **Latest events** and **Discovered Devices** on Fleet, the Device screen's workspace strip and its side cards, a sidebar's title strip and the panel groups inside it — so a card reads title band then content on every page instead of one flat ground ([Editor](docs/user/editor/README.md)).

- Display: both TFTs (version 0.4.8) now boot the Nextion at 921600 bps, and the firmware starts its UART at the same rate, scanning down only for an older or stock TFT; there is still one TFT per display model, and existing panels get the faster link with their next display update. A display install moves the same 11 MB over that link, so the file spends about two minutes on the wire instead of about seventeen ([Display baud](docs/develop/nextion.md#display-baud)).
- Display: a page paints its body widgets' theme foreground from four `Program.s` globals in the TFT's Preinitialize code instead of from one hub command per widget, so opening a row panel sends 24 commands fewer and opening a grid panel 6 fewer; a TFT older than 0.4.7 keeps the hub's per-widget colours ([Design](docs/develop/design.md)).
- Release: `dev` is the integration branch again and `master` stays stable-only and is the repository default, so a clone and any link without a ref read released code while a **Development** firmware build carries unreleased code, and a stable release still arrives through a promotion pull request and a `vX.Y.Z` tag ([Release process](docs/develop/release.md)).
- Repo: GitHub's source archives leave out `nextion/`, so a HACS or Marketplace install downloads ~15 MB instead of ~74 MB; the raw TFT URLs, the release assets and a fresh clone are unchanged, and git already delta-compresses successive HMI and TFT revisions, so a history rewrite would save little ([Release process](docs/develop/release.md#guardrails-and-known-gaps)).
- Editor: a **Scan** that fails and a **Device status could not be refreshed** notice read as banners above **Device inventory** instead of a line of red text under the device carousel, and the failed status keeps its polite announcement ([Editor](docs/user/editor/README.md)).
- Editor: the Fleet inventory card ends with its device table — the bar of one coloured segment per device and its hover tip are gone, since every row already carries its device's connection icon and a selected row names it ([Editor](docs/user/editor/README.md)).

## [0.5.6] — 2026-11-23

### Fixed

- Firmware: the vendored Nextion override is fetched from `master`, so building your own firmware works again — every ESPHome build of the package used to stop at config validation with `couldn't find remote ref dev`, because 0.5.5 deleted that branch ([Troubleshooting](docs/user/troubleshooting.md#esphome-stops-with-couldnt-find-remote-ref)).
- Docs: the README images and links name `master` instead of the deleted `dev` branch, so the HACS and Marketplace listing shows its screenshots again ([README](README.md)).
- Editor: the footer's **Documentation** link opens the published docs instead of the deleted `/dev/` site, which answered 404 on a development build.

## [0.5.5] — 2026-11-23

### Changed

- Release: `master` is the only long-lived branch. A release is a pull request merged plus a `vX.Y.Z` tag; the post-release sync, `release/X.Y.Z` preparation on a second branch, `make release-preflight` and `publish_stable.py` are gone, and a development build reports its version through `esphome -s` instead of committing it, so no workflow pushes to a branch ([Release process](docs/develop/release.md#published-development-firmware)).
- Device: a **Development** firmware build no longer changes the integration's installed version — it carries its own version in the image, so a panel on the **Development** channel updates firmware and display while the integration stays on the last stable release ([Release process](docs/develop/release.md#published-development-firmware)).

### Fixed

- Display: the hub holds every display command while a TFT install is in flight, so a page switch, a timer or a notification can no longer be written into the transfer; the panel stops acknowledging pages during an upload, which used to make the page-ack timeout redraw the whole panel into it ([Troubleshooting](docs/user/troubleshooting.md#the-panel-refuses-every-tft-upload)).

## [0.5.4] — 2026-11-23

### Breaking changes

- Firmware: the **Display Model** config entity is a `select` with **Landscape** / **Portrait** instead of a `0`/`1` number, so the panel's device page offers a dropdown; `number.<device>_display_model` becomes `select.<device>_display_model` ([Upgrading](docs/user/update.md#breaking-changes)).
- Display: `nspanel_haui.update_tft` raises with the hub's reason when a TFT install does not start — no matching device, updates off, an install already running, an unusable URL — and answers with the update state, where it used to return as if it had started and only log the refusal. It also installs the URL on a panel that has not handshaked yet, instead of deriving a manifest install ([Updating](docs/user/update.md#if-something-goes-wrong)).

### Changed

- Editor: **Backups** says what an **Import** and a **Copy to other devices** replace in a warning banner instead of a line under the buttons ([Backups](docs/user/editor/README.md)).
- Editor: the connection segments at the foot of the Device inventory name their device and state in a popover on hover or focus, instead of the browser's own tooltip ([Editor](docs/user/editor/README.md)).
- Editor: the **Updates** sidebar opens the install picker for a display or firmware update above the **Update settings** card instead of at the sidebar's foot, so the choice sits with the versions and installs it belongs to ([Updates](docs/user/update.md)).
- Editor: the **Device inventory** header shows its pending updates and integration version as toned figures — a green check when nothing is waiting, an amber download when one is, and a warning tag while the panels report different versions — in the diagnostics tiles' type (13 px muted name above a 14 px/500 value), so the value reads first without growing the strip.
- Release: the release workflow merges the release into `dev` and `dev` into `master` once it published, so both branches end on one commit instead of a manual merge-back ([Release process](docs/develop/release.md)).
- Device: the **Page settle delay** default drops from `0.1` to `0.05` s, halving the wait before a new page is drawn; the display's page ack already means the page is active, so the delay is only a margin ([Device settings](docs/user/editor/device.md)). A device that already stores `0.1` keeps it until it is changed in the editor.
- Logging: the hub logs each ESPHome command chunk at **Debug** instead of **Info**, so a ticking page no longer writes about a line per second to the Home Assistant log.

### Fixed

- Firmware: the panel draws fast again — opening a panel and paging inside one. The component phase is gated on `esphome: loop_interval` (ESPHome's default is 16 ms) and the Nextion pacer sends one command per phase, so `command_spacing: 2ms` was really 16 ms per command; opening a panel (112–156 commands) took 1.8–2.5 s and a paging step 0.4–0.5 s, and a full command queue needed longer to drain than its 8 s stale age, so the tail of a heavy render was dropped unsent and left stale widgets. The firmware runs the loop every 2 ms again ([Nextion component](docs/develop/nextion.md#command-pacing-costs-one-component-phase-per-command)).
- Display: a TFT install from a URL or a local file is no longer skipped in silence. It starts on a panel that has not handshaked yet instead of turning into a manifest install, a second request names the install that is still running instead of answering as if it started, and `nspanel_haui.update_tft` raises with the hub's reason (and answers with the update state) instead of only logging it ([Updating](docs/user/update.md#if-something-goes-wrong)).
- Firmware: the panel reports a failed TFT upload with its reason as soon as the upload ends, so the hub fails the install within seconds instead of after its 20-minute timeout. Home Assistant also checks a TFT URL first — a `404`, a server that ignores range requests, an oversized file — and refuses it before the panel is sent off to download it ([Troubleshooting](docs/user/troubleshooting.md#tft-upload-failures)).

## [0.5.3] — 2026-11-21

### Breaking changes

- Panels: the Clock, ClockTwo and Weather **Background** names a picture — **Dark Color** (default), **Light Color** or a decorative one — instead of **Use color scheme**, which those pages never drew; a stored `scheme` falls back to the theme's plain fill ([Upgrading](docs/user/update.md#breaking-changes)).

### Added

- Dashboard card: a read-only status area — connection, display state, queued notifications, firmware and TFT versions, button lights — and `fleet`/`device` modes with `big`, `small` or `status` display modes ([Dashboard Card](docs/user/dashboard-card.md)).
- Dashboard card: the editor stores the panel's device id, so renaming the device no longer breaks cards, and offers a disabled device marked *(disabled)*.
- Dashboard card: `scale` draws the big preview at 20–100 % of the card's space.
- Editor: **Copy to other devices** writes device settings, panels or update settings onto other devices ([Backups](docs/user/editor/README.md)).
- Editor: **Quick start** builds a room, whole-home, status, entry/alarm, kitchen-timer or guest-Wi-Fi setup from an area's entities ([Quick Start Guide](docs/user/get-started.md)).
- Editor: the quick start's second step selects the **Theme** the created pages draw in ([Quick Start Guide](docs/user/get-started.md)).
- Editor: the panel detail card sets and unsets the **Home panel** and **Idle panel** roles ([Panel Configuration](docs/user/editor/panels.md)).
- Device: the firmware reports a `hub_api_version` contract version and the hub compares its major part, logging a mismatch and exposing `hub_api_compatible` in the diagnostics instead of guessing at an unknown payload; firmware that predates the field stays compatible ([Version compatibility](docs/user/update.md#supported-versions)).

### Changed

- Dashboard card: `mode` is `fleet` or `device` and `display_mode` is `big`, `small` or `status`; saved `overview`/`home`/`live`/`tile` cards keep their view, and `devices`/`focus_mode` are unused ([Dashboard Card](docs/user/dashboard-card.md)).
- Dashboard card: the compact preview stacks above the status on narrow cards, and a disabled device keeps its render.
- Editor: **Add panel** drops **Start from a template** and its endpoint; a panel starts from a type, a built-in popup or a copy ([The Panel List](docs/user/editor/README.md)).
- Editor: the Add panel and Quick start catalogs share one card style.
- Editor: the Device screen orders **Themes**, **Updates** and **Backups**.
- Editor: the device settings order **General**, **Home & idle**, **Hardware buttons**, **Screen buttons**, **Screen**, **Sounds**, **Gestures** and **Advanced**.
- Editor: the Panels group counts share one soft block.
- Editor: the panel detail card uses equal-width action columns with **Delete** across the row.
- Editor: every panel of the idle sequence carries a marker in the Panels list ([Panel Configuration](docs/user/editor/panels.md)).
- Editor: the quick start uses role icons, speaks of the idle panel and puts needs and warnings in one banner ([Quick Start Guide](docs/user/get-started.md)).
- Editor: the quick start fills grid and row pages with available entities and creates them even when empty ([Quick Start Guide](docs/user/get-started.md)).
- Editor: Backups lays **Export** and **Import** side by side, and **Copy to other devices** has select all, clear and a status line ([Backups](docs/user/editor/README.md)).
- Editor: the titlebar stays pinned while a screen scrolls, and device sticky panels pin below it.
- Editor: **Latest events** keeps the moment **Reset** set across a reload, and **Last 24 hours** clears it ([Logs](docs/user/editor/README.md#logs)).
- Editor: an internal item's **Action** and **Action data** use Home Assistant's wording instead of **Service** and **Service data** ([Items](docs/user/editor/items.md#internal-items)).
- Development: `make check` runs the frontend, version, icon and translation checks, `make screens-check` verifies the screen overview, and the git hook refuses unstaged layout inputs ([Development](docs/develop/development.md)).
- Development: `make esphome-compile` and `make esphome-size` compile a firmware config and fail an image that fills 92 % of its app partition ([ESPHome](docs/develop/esphome.md)).
- Release: `make release-preflight`, `scripts/release/publish_stable.py`, uv-based CI installs and a separate screen-render job ([Release process](docs/develop/release.md)).
- CI: a pull request that touches the firmware compiles it, every action is pinned to a commit SHA with `persist-credentials: false`, and Dependabot, a shellcheck job and a Conventional Commits PR-title check guard the repository ([Release process](docs/develop/release.md)).
- Firmware: the dev, universal and hub-managed configs share `esphome/nspanel_haui/packages.yaml` ([ESPHome](docs/develop/esphome.md)).
- Firmware: local builds need ESPHome 2026.11; the vendored `nextion` patch is that release plus the TFT upload retry fix ([ESPHome](docs/develop/esphome.md)).
- Docs: the developer guide is rewritten and grouped by subsystem — General, ESPHome & display, Frontend and Releases; the live preview and the dashboard card transport move to their own page, and the upgrade history to `docs/develop/upgrading.md` ([Development setup](docs/develop/development.md)).
- Docs: **Editor architecture** is split into the overview, **Screens**, **Sidebars and overlays**, **Visual foundations**, **Components** and **Tests**, one page each ([Editor architecture](docs/develop/frontend.md)).
- Docs: feature ideas live in `FEATURE_WISHLIST.md` ([Feature wishlist](FEATURE_WISHLIST.md)).
- Docs: the user guide is reorganised into Setup, Editor and Panel types; the editor guide lives in `docs/user/editor/` and absorbs the device description ([The Editor](docs/user/editor/README.md)).
- Docs: **Version compatibility** lists which Home Assistant, integration, firmware and display versions work together ([Version compatibility](docs/user/update.md#supported-versions)).
- Docs: **Back up the stock firmware** keeps the Sonoff firmware and its eWeLink credentials before the first flash ([Back up the stock firmware](docs/user/install.md#back-up-the-stock-firmware-first-optional)).
- Docs: the user guide shows the editor screens, the panels' popups and the dashboard card in screenshots ([The Editor](docs/user/editor/README.md)).
- Docs: the README's quick start, editor and panels banners are captured from HTML pages like the hero, next to the editor screenshots and the dashboard card captures, and `tests/test_docs_images.py` fails a page that points at a missing picture ([Design Guidelines](docs/develop/design.md)).
- Docs: the generated **Screens overview** and **Icons cheatsheet** are pages of the guide, embedded in the site so the navigation stays, and still open full screen in a new tab ([Screens Overview](docs/user/screens.md), [Icons Cheatsheet](docs/user/icons.md)).
- Docs: the services reference is the **Actions** page at `user/actions.html`, following Home Assistant's name for them; every link points there ([Actions](docs/user/actions.md)).
- Repository: `CONTRIBUTING.md`, `SECURITY.md` and issue forms state how to contribute, report a vulnerability and file a bug ([Contributing](CONTRIBUTING.md)).
- Licensing: `licenses/` carries the notices for Roboto, Material Design Icons and the bundled Nextion and ESPHome tooling ([Third-party notices](licenses/README.md)).

### Fixed

- Panels: light themes keep body text and control icons readable ([Color Themes](docs/user/editor/themes.md)).
- Panels: a grid tile whose item is on lifts off the page in the selected theme's on color and draws its power button in that color, so the tile follows a theme change instead of the theme the setup was created in; the store clears the theme colors a quick start wrote into grid tiles ([Panel Grid](docs/user/panels/grouping.md#grid)).
- Editor: a saved theme's new colors reach the panel previews and the dashboard card, instead of every card keeping the old palette until the editor is reloaded ([Color Themes](docs/user/editor/themes.md)).
- Panels: a collapsed single-navigation header button stays correct when a page updates it ([Panel QR-Code](docs/user/panels/tools.md#qr-code)).
- Panels: the quick start's word clock no longer stores the muted text tone for unlit letters ([Panel Clock Two](docs/user/panels/backgrounds.md#clocktwo)).
- Editor: the quick start's configurations and the pages they create use the editor's language ([Quick Start Guide](docs/user/get-started.md)).
- Editor: the log level, display model and time/date format choices and the dashboard card's picker description use the editor's language, and German, French, Dutch and Polish cover every editor string ([Editor](docs/user/editor/README.md)).
- Panels: ClockTwo's top-left dot keeps its background patch on light pages ([Panel Clock Two](docs/user/panels/backgrounds.md#clocktwo)).
- Panels: an empty or unresolved **Background** falls back to the theme's plain fill ([Background pages](docs/user/editor/themes.md#background-pages)).
- Panels: the Clock's entity buttons follow a light or decorative background's palette ([Panel Clock](docs/user/panels/backgrounds.md#clock)).
- Editor: deleted panels no longer count as **Home panel** or **Idle panel** ([Panel Configuration](docs/user/editor/panels.md)).
- Editor: **Home & idle** says a device has no panels yet instead of two empty pickers, and its tile names it ([Panel Configuration](docs/user/editor/panels.md)).
- Editor: deleting or moving a panel drops its stale key from the device's **Home & idle** settings ([Panel Configuration](docs/user/editor/panels.md)).
- Panels: a keyless panel no longer breaks a device's header buttons.
- Editor: **Themes**, **Home & idle** and **Gestures** name themes and untitled panels instead of keys.
- Editor: the device carousel fades an edge only when more cards follow.
- Dashboard card: a new card starts with all devices, missing selections are prompted, failed lists retry and hub errors read as sentences.
- Editor: **Add** on an empty list option adds a plain entry or opens the entity picker ([Media Panel](docs/user/panels/entities.md#media)).
- Dashboard card: the status area shows firmware and TFT versions for home and live sessions.
- Device: an `unknown` display model or brightness no longer aborts start-up.
- Device: the display model defaults to `eu`.
- Editor: a failed render shows the hub's message as `role="alert"`.
- Editor: a render racing the virtual app's stop ends as a plain hub answer.

## [0.5.2] — 2026-11-17

### Breaking changes

- Themes: the **Theme variant** device setting is gone; a theme's own page background picks its weather, alarm and climate icon palette, and the Theme sidebar edits only that one ([Upgrading](docs/user/update.md#breaking-changes)).
- Schedule: an entry with its own dimmed brightness needs the device's **Brightness dimmed**; stored devices without one get 20 % ([Upgrading](docs/user/update.md#breaking-changes)).

### Added

- Themes: six colorful predefined themes — **Midnight**, **Ocean**, **Forest**, **Sunset**, **Violet** and the light **Sky** — beside Dark, Light, White and Black ([Themes](docs/user/editor/themes.md)).
- Dashboard card (`custom:nspanel-haui-card`): a device's home panel or live screen on any dashboard, view-only, for every signed-in user ([Dashboard Card](docs/user/dashboard-card.md)).
- Editor: a dashboard device is selected from its **Device inventory** row or the name strip under its card, with both highlighted.
- Editor: the device settings open on a grid of tiles, one per group and naming what it holds, with the group's page behind it ([Device Settings](docs/user/editor/device.md#device-settings)).
- Editor: the schedule sits in the **Screen** group, **Schedule** and **Gestures** are settings groups, and the device theme choice is in **General** ([Schedule](docs/user/editor/device.md#schedule), [Gestures](docs/user/editor/device.md#gestures)).
- Editor: **Move to…** moves a panel to another device and keeps its key unless that device uses it ([The Panel List](docs/user/editor/panels.md#panel-list)).
- Editor: item name, icon, color and value switch between **One value** and **Per state** rows instead of typed JSON ([Values that depend on the state](docs/user/editor/items.md#values-that-depend-on-the-state)).
- Editor: **Latest events** names its selected device and window, with **Reset** and **Last 24 hours** ([Logs](docs/user/editor/README.md#logs)).
- Editor: the **Device inventory** closes with one connection segment per device ([Managing devices](docs/user/editor/README.md#device-cards-and-inventory)).

### Changed

- Editor: entity pickers, item lists, **Diagnostics** and preview tooltips use the entity's own name without the device prefix.
- Editor: every switch sits at the right end of its row.
- Editor: schedule, gestures and theme are part of the device settings draft, while **Backups**, **Updates** and **Themes** remain sidebars ([Backups](docs/user/editor/README.md#backups)).
- Editor: the **Backups** sidebar replaces the **Backup** card ([Backups](docs/user/editor/README.md#backups)).
- Editor: **Themes** opens below **Connection** and **Diagnostics**, **Updates** above it, and both name what they hold and span the width.
- Editor: **Connection & device** is now **Connection**.
- Editor: a selected device scopes **Latest events** and **Logs**, otherwise both list every device ([Logs](docs/user/editor/README.md#logs)).
- Fleet: **Latest events** lists only the last 24 hours' warnings and errors; the full log is the **Logs** sidebar.
- Editor: one type scale at Home Assistant's sizes, following its font-size setting.
- Editor: panel group headings say **Navigation (1 panel)**.
- Editor: **Update settings** uses a channel list and switches like the other forms.
- Editor: device settings show one field per row with pickers at the right edge.
- Updates: an offered update is one installed-to-new badge, the integration version moved to the **Check for updates** row, and narrow sidebars shorten labels.
- Fleet: the **Device inventory** summary strip matches the **Latest events** header height.
- Fleet: the dashboard fills wide windows, a long inventory scrolls under its headings, and **Latest events** takes its height.
- Fleet: the device carousel always fades its right edge and dashed outlines fill leftover width.
- Device screen: **Connection** and **Diagnostics** use smaller values with the Wi-Fi bars at the tile's edge.
- Fleet and device: Wi-Fi strength stays visible offline, the dot keeps connection state, and uptime is green while online and stable.
- Editor: **Hub version**, **Hub log** and **Hub details** are now **Integration version**, **Integration log** and **Integration details**.
- Panels: the **Home panel** and **Idle panel** tiles show role icons and stack on narrow cards.

### Fixed

- Schedule: an entry's dimmed brightness no longer stays after it ends.
- Schedule: saving **Auto display off** during an entry no longer overrides it, and removing the schedule restores it.
- Schedule: entries start on time on DST change and sunrise/sunset entries resume after polar night.
- Editor: the Home Assistant app's status bar takes the header colour.
- Editor: with **Show entities in the preview**, Row panel buttons, switches and sliders show their entity.
- Editor: with **Show entities in the preview**, hardware buttons show the entity they switch.
- Editor: with **Show entities in the preview**, the Live preview names the entity under the mouse instead of erroring.
- Editor: with **Show entities in the preview**, unknown or unavailable entities are named too.
- Updates: withheld or refused firmware reasons and the "firmware is installing" notice are translated.
- Integration: the device holding a panel's notify and update entities is named after the panel.
- Updates: an unreadable manifest or missing check reads as the reason, not **Up to date**, and **Check for updates** shows release-list errors.
- Updates: an offline panel offers no **Install**, and the editor marks values as last read.
- Updates: a failed install clears when another firmware reconnects, and a second install is refused instead of started.
- Updates: the dashboard sees rollouts from other editors, finished rollouts can be dismissed, and disabled or reloaded devices are skipped.
- Editor: the dashboard meets WCAG AA contrast and screen readers hear headings, event levels, device cards, table columns and rollout changes.
- Fleet: event level dots use their tone instead of the dark text tone.
- Editor: icons in a tone keep the tone instead of a darker shade.
- Editor: tile fact cards keep long labels and readings inside their border.

## [0.5.1] — 2026-11-14

### Added

- Fleet: filter **Latest events** to the last 24 hours, with improved keyboard accessibility.

### Fixed

- Clock panel item buttons now open the configured item; Clock, Weather and Clock Two component IDs match the display layouts ([#97](https://github.com/happydasch/nspanel_haui/issues/97)).

## [0.5.0] — 2026-11-14

### Breaking changes

- Themes replace the color schemes: custom palettes live in a shared theme library, per-device `color_overrides` and `theme_overrides` are not converted, and hand-written config uses `theme_id` and `theme_variant`; the **Device Colors** sidebar is now the **Theme** sidebar on Preview ([Themes](docs/user/editor/themes.md), [Upgrading](docs/user/update.md#breaking-changes)).
- A **Schedule** of entries (from/to as a time, or sunrise or sunset with an offset; sound, brightness, screen off and its duration) replaces the Day/Night profiles and the quiet hours; saved settings are not converted, and **Brightness** is a new device setting ([Upgrading](docs/develop/upgrading.md#050)).

### Added

- Editor: a Fleet/Device dashboard with linkable routes replaces the **Device Manager** and **Device Info** dialogs and the header's ⋯ menu ([Screens](docs/develop/frontend.md#page-structure-and-navigation)).
- Fleet: scans for new panels when it opens, enables, disables and removes devices from their inventory row, and shows a summary strip (health, updates, versions, one segment per device), the device inventory and **Latest events**, the dated hub log of every device with repeated messages counted ([Screens](docs/develop/frontend.md#fleet-screen-regions)).
- Device screen: a card of next actions (**Add panel**, the **Settings** cog, **Install update** while one is offered), the **Connection & device** card (uptime, Wi-Fi, current page, IP; opens **Updates**) and **Diagnostics** ([The Device Screen](docs/user/editor/README.md#device-view)).
- Diagnostics: the display state, the idle page countdown, the disconnects and late heartbeats of the last 24 hours, the current page's entities and the firmware and display versions; **Copy report** builds a bug report without entity ids or addresses ([Diagnostics](docs/user/editor/README.md#diagnostics)).
- Logs: a sidebar on the Device and Fleet screens, newest first and grouped by day, filtered by level or text, with warnings and errors tagged and a copy button for bug reports ([Device](docs/user/editor/device.md)).
- Themes: a shared library of predefined and custom palettes; the **Theme** sidebar edits their semantic and state-icon colors and imports or exports the library, and the device settings pick the device's theme from the same list, with **New theme**, **Export all** and **Import** ([Themes](docs/user/editor/themes.md)).
- Themes: every panel, including editable popups, can choose its own theme; an empty selection follows the device, and panel and item colors stay explicit overrides ([Panels](docs/user/editor/panels.md), [Themes](docs/user/editor/themes.md)).
- Schedule: any number of time windows (a time, or sunrise or sunset with an offset, also across midnight), each with sound, brightness, dimming and display-off settings ([Schedule](docs/user/editor/device.md#schedule)).
- Panels: search, inline rename, duplicate and copy from another device; a panel is reordered by dragging its grip (the row menu no longer has **Move up** and **Move down**), and the list shows only the popups the device extends.
- Panels: a selected row is described in the side column — its render (foldable, remembered per browser), type, key, group, item count, Home/Idle role and **Edit**, **Duplicate** and **Delete**; with no selection the card explains the panel groups and names the Home and Idle panels ([Panels](docs/user/editor/panels.md)).
- Add panel: collapsible groups (**Backgrounds**, **Entities**, **Grouping**, **Tools**, **Extend a popup**, **Copy an existing panel**) with a search; every type is previewed with sample entities and values, an entity popup with an entity of its domain, and a thumbnail enlarges on hover or tap ([The Panel List](docs/user/editor/panels.md#panel-list)).
- Add panel: eight starter templates under **Start from a template**, which open in the editor with the entities they need marked ([The Panel List](docs/user/editor/panels.md#panel-list)).
- Panel editor: each option is checked against its panel type (entity domain, required entity, number range, choices, item limit, color) in the editor and on the hub; a new or changed panel that breaks a rule cannot be saved, an unknown entity only warns, and older panels show **Check settings** ([The Panel Editor](docs/user/editor/panels.md#the-panel-editor)).
- Updates: an automatic firmware install waits 10 minutes first; the Updates sidebar can install it now, put it off by an hour or a day, or skip the version ([Update Process](docs/develop/update-process.md#firmware)).
- Updates: **Install updates** on Fleet installs one device at a time on the hub, stops at the first failure and can cancel the devices still queued ([Update Process](docs/develop/update-process.md#installing-every-device-one-at-a-time)).
- Updates: a running firmware or display install shows its step and an estimate of the time left in the Updates sidebar and on Fleet ([Update Process](docs/develop/update-process.md#progress)).
- Slovak: the display, the editor and the integration's dialogs are translated, and **Slovenčina** (`sk_SK`) is a device language with Slovak dates ([#94](https://github.com/happydasch/nspanel_haui/pull/94), [Device Configuration](docs/user/editor/device.md#general)).

### Changed

- Device settings: seven sections instead of nine — **General**, **Screen**, **Home & idle**, **Screen buttons & gestures**, **Hardware buttons**, **Sounds** and **Advanced** — whose rows open the **Theme**, **Schedule**, **Gestures** and **Updates** sidebars and show what each holds ([Device Configuration](docs/user/editor/device.md#device-settings)).
- Device settings: the extra idle panels (`idle_panel_extra`) are an ordered list to add, remove and reorder in **Home & idle**, beside the home panel ([Panels](docs/user/editor/panels.md#home-and-idle-panels)).
- Gestures: single swipes and multi-swipe sequences are one list, the device setting `gestures`: each gesture can step to the next or previous panel or open a panel, and saved `swipe_actions` and `gesture_sequences` are converted ([Gestures](docs/user/editor/device.md#gestures)).
- Editor: **Manage this device** on the Preview opens **Theme**, **Schedule** and **Gestures** in the sidebar (a full-screen page on a phone); **Schedule** and **Gestures** save with an explicit **Save** and use collapsible entry rows with summaries and counts, a new entry opening for editing ([Configuration](docs/user/editor/themes.md#choose-and-edit)).
- Editor: sidebars resize by dragging their edge; the panel editor pins its preview as a thumbnail once scrolled, previews unsaved edits, marks the field that cannot be saved and uses compact item rows ([The Panel Editor](docs/user/editor/panels.md#the-panel-editor)).
- Editor: field hints show only while the pointer rests on the field or keyboard focus is in it, floating over the form instead of taking space; touch screens keep them visible.
- Editor: cards and the preview no longer redraw on every state change, one status poll runs and pauses in a background tab, modules are cached, and the entity picker lists at most 100 matches.
- Preview: sounds and errors show as toasts, **Reset sandbox**, **Reset interaction** and **Redraw display** are in the expanded **Diagnostics** card, and a click on the **Current page** tile shows that page in the Simulated preview ([Controls](docs/user/editor/README.md#controls)).
- Preview: panel cards show their last render, kept in the browser, until the hub's new one arrives, instead of a placeholder after every reload ([The Live Preview](docs/user/editor/README.md#the-live-preview)).
- Display: the device's time and date formats apply to every panel: date, time, date-and-time, `input_datetime` and `event` entities and timestamp and date sensors show their state in them instead of as ISO text ([Device Configuration](docs/user/editor/device.md#general)).
- Display: the About page labels its versions **Integration** and **Firmware** instead of **HAUI-Version** and **YAML-Version**.
- Firmware: dimmed brightness is capped at the active full brightness, so a schedule entry with a low brightness cannot brighten the display when dimming begins.
- Updates: the Updates sidebar leads with one status (up to date, update available, installing, failed, or why no update fits) above the versions; its **Update settings** card shows the channel, how often to check (15 minutes to one week, or **Never**) and whether a new version waits for you or installs automatically, with the rest under **Advanced**, and each change saves by itself ([Update Process](docs/develop/update-process.md#editor-the-updates-sidebar)).
- Updates: a failed automatic firmware or display install is retried after **Wait between attempts** and stops after its attempt limit (3 by default), instead of retrying the firmware hourly forever and the display never ([Update Process](docs/develop/update-process.md#settings)).
- Updates: **Download firmware** and the `/api/nspanel_haui/firmware` endpoint are gone; download `nspanel_haui.bin` from the GitHub release.
- REST API: editor saves go to scoped endpoints for one device's settings or panels and to a device-order endpoint, and the whole-store panels route is read-only, so a save never touches another device and reordering does not reload the hub; `/api/nspanel_haui/color_schemes` is replaced by `/api/nspanel_haui/themes` ([Hub](docs/develop/hub.md)).
- REST API: the device status replaces `idle_page_active` with `idle_page`, renames `haui_version` and `haui_version_mismatch` to `integration_version` and `integration_version_mismatch`, and adds `display_state`, `connection_health` and `current_panel`; the `reset_interaction` endpoint is gone (the Live preview resets the timer), and hub log lines carry an ISO timestamp and the full level name.
- Translations: the editor strings are complete in English, German, French, Dutch and Polish, including the theme, schedule and gesture controls.
- Docs: the documentation is split into a user guide (`docs/user/`) and a developer guide (`docs/develop/`), so page addresses changed (`install.html` is now `user/install.html`); the user pages are rewritten in plainer language and **Custom Integration** is merged into [Installation](docs/user/install.md).
- Development builds: this cycle publishes `0.5.0.devN` instead of continuing the `0.4.8` patch line, and the Development Firmware workflow's version commit runs CI and deploys its screen overview to the dev docs, without a skip-CI trailer ([Release process](docs/develop/release.md#published-development-firmware)).
- Release checks: stable and development releases refuse a TFT that does not carry the configured `tft_version`, CI requires a `tft_version` bump when a compiled TFT changes as well as an HMI, and the redundant `verify_nextion.py` gate is folded into the layout spec checks and the test suite ([Release process](docs/develop/release.md#ci-gates-and-local-checks)).

### Fixed

- Unlock popup: the keypad takes the code again; since 0.4.5 it ignored every key, on the panel and in the preview, so a locked panel could not be opened.
- Hub: grid and row updates and light color drags run on the device's worker instead of a second thread, entity service calls reach Home Assistant in order, and a slow weather forecast no longer stalls the panel.
- Hub: a touch that recovers a lost page switch no longer leaves the page timeout armed to reload the page again 10 s later; a command the panel did not receive is sent again instead of being dropped as a duplicate; clearing the notifications closes an open notification list.
- Hub: every panel option, device setting and update setting has its default in one place (the panel type's option, `DEVICE_CONFIG`, `DEFAULT_CONFIG["update"]`); the pages and controllers no longer keep second copies, some of which had drifted from the declared default.
- Hub log: a panel's missing entity is warned about once, until it exists again, instead of on every render, which filled the log and pushed every other message out.
- Connection: a panel that reboots without the hub timing out first is reported disconnected before it reconnects (`nspanel_haui.connection_changed` fires `false`, then `true`), so the update and idle handling reset as after any other drop.
- Panels: a page no longer carries one panel's state into the next: the select popup forgets the previous popup's multiple selection and page, the unlock popup opens without the last code, light, weather and timer panels start from their own options, and a tap still being told apart from a swipe never reaches the next panel.
- Cover, climate, media and vacuum panels show their controls again when their entity comes back after being unavailable, instead of keeping them hidden until the panel is opened again.
- Light panel: the color marker no longer stays on the display after switching from the color wheel to another control.
- Idle page: saving while a later idle panel of the carousel is shown keeps it the idle page, so a touch still leaves it.
- Gestures: the last swipe of a gesture sequence no longer also runs its own swipe action, which navigated away from the panel the sequence had just opened.
- Updates: a check always answers the editor and the update entity, also for a release without a title or notes (which used to break the check); a firmware install never starts during a TFT upload, nor a TFT upload during a firmware install, even when one began while the other's files were fetched.
- Updates: a firmware or TFT install and the TFT release list always answer the editor and the update entity, also when they fail on the hub after fetching or when the device's app stops meanwhile, instead of leaving the request waiting forever.
- Updates: a working TFT install no longer shows the error of an earlier failed attempt in the update entity, and a TFT install or release list whose check a newer one replaced says so instead of acting on a manifest that may be stale.
- Update notices: the release notice and the firmware install notice are queued notifications, so they never replace a notification you are reading; they appear in the notification list and fire `nspanel_haui.notification`, and the install notice leaves the queue when the install ends ([Update Process](docs/develop/update-process.md#on-the-display)).
- Device settings: a **Date format** other than Default now takes effect; the default **Locale-aware date layout** overrode it.
- Device settings: a number field no longer snaps to its minimum (or loses an unfinished entry) while it is being edited.
- Editor sidebar: Tab and Shift+Tab stay inside the open panel editor or device settings instead of jumping to the close button or leaving the sidebar.
- Editor: a page left open across a Home Assistant restart that changed the editor reloads itself, instead of failing with "nspanel-simulator-frame has already been used" and showing a blank panel.
- Theme sidebar: built-in theme names are translated.
- Preview: the **Idle** control explains when the device has no idle panels instead of doing nothing.

### Contributors

Thanks to [@pikas1](https://github.com/pikas1) for the Slovak translation
([#94](https://github.com/happydasch/nspanel_haui/pull/94)).

## [0.4.7] — 2026-11-11

### Changed

- CI is consolidated into three workflows: `ci.yml` runs every push/PR gate
  (plus the nightly validators) and deploys Pages from a docs build made once
  per run, and the development build commits the version and the regenerated
  screen overview as one `[skip ci]` bot commit (`screens_only` regenerates the
  screens alone).
- Development firmware builds are dispatched manually instead of running on
  every `dev` push, so commits no longer publish a prerelease, push a bot
  version commit or regenerate the screens.
- The editor now runs on one observable store and one typed API client behind
  the existing views, with the v0.5 frontend architecture documented in
  `docs/develop/frontend.md`.
- The preview's idle control toggles the idle page: pressing it again wakes
  back to the panel it covered (or home) and restarts the interaction timer, in
  both Simulated and Live mode
  ([Configuration](docs/user/editor/README.md#the-live-preview)).

### Fixed

- Opening the Simulated preview starts the virtual panel over on its home panel
  with the real entity states, as switching back from Live already did.

## [0.4.6] — 2026-11-09

### Fixed

- The Marketplace no longer reports Home Assistant 2026.11.0 as too old:
  `hacs.json` declares the minimum as `2026.11.0`
  ([#90](https://github.com/happydasch/nspanel_haui/issues/90)).

## [0.4.5] — 2026-11-09

### Breaking changes

- Home Assistant 2026.11 is required; install and update through its
  Marketplace, which migrates HACS installs
  ([Upgrading](docs/develop/upgrading.md#045)).
- Firmware updates moved from the firmware to the integration's **HAUI
  Firmware** entity; panels on firmware 0.4.3 or older are updated once by hand
  ([Upgrading](docs/develop/upgrading.md#045)).
- Custom firmware builds are never offered the universal release image; the
  manifest and the device state name the build variant.
- The display TFT follows the firmware manifest; another release's TFT installs
  only **From URL**
  ([Upgrading](docs/develop/upgrading.md#045)).
- Native OTA is encrypted with the API key; the `ota_password` substitution is
  gone, and panels on 0.4 firmware need no migration install
  ([#81](https://github.com/happydasch/nspanel_haui/issues/81),
  [ESPHome](docs/develop/esphome.md#encrypted-native-ota)).
- The **Current Page** sensor moved to the firmware; delete the old integration
  entity ([Upgrading](docs/develop/upgrading.md#045)).
- The firmware drops the `haui_discover`, `req_device_info` and `req_reconnect`
  actions and the `use_relay_left`/`use_relay_right` events, which the hub
  never used ([Upgrading](docs/develop/upgrading.md#045)).
- The services raise an error when their `device` matches no running panel,
  instead of logging a warning and doing nothing
  ([Upgrading](docs/develop/upgrading.md#045)).
- The firmware drops the **Use Auto-Page** switch, **Timeout Page** number and `esphome.timeout` event; automatic page switching and each page's hold move to the hub. Empty Night idle keys no longer inherit Day; `use_auto_page`/`timeout_page` remain device settings.
- The `hub_idle_timeout` device setting is gone; the hub's own idle-page check replaces it ([Device Configuration](docs/user/editor/device.md#home-idle)).
- Update the integration first, then install matching firmware and TFT; mixed hub and firmware versions are unsupported ([Upgrade guide](docs/user/update.md#breaking-changes)).
- Notification `type` (`info`/`warning`/`critical`) is replaced by `icon_color` and `sound` on `nspanel_haui.send_notification`; the `nspanel_haui.notification` event carries both instead of `notif_type`, and the ESPHome `send_notification` action requires the two new variables ([Upgrading](docs/develop/upgrading.md#045)).
- Persistent notifications now open immediately on every path and may re-open over the idle page; the `critical`-only idle guard is gone ([Notifications](docs/user/actions.md#notifications)).

### Added

- Live preview in the editor: an interactive virtual panel run by the hub, in
  sandbox or live mode ([#85](https://github.com/happydasch/nspanel_haui/pull/85),
  [#86](https://github.com/happydasch/nspanel_haui/pull/86)).
- The live preview mirrors the device's queued notifications, read-only.
- Panel cards drawn by the hub: every card replays the hub's own render of its
  panel, unsaved edits included.
- [Screens overview](docs/screens.html) of every screen in landscape and
  portrait, regenerated after each dev build.
- [Development docs](https://happydasch.github.io/nspanel_haui/dev/) built from
  `dev`; the editor footer opens them on dev builds.
- Every popup can be edited; System, Blank, Settings and About stay fixed.
- **HAUI Firmware** update entity in the integration, with the **Firmware update
  channel** (`stable`/`dev`) and **Firmware manifest URL** settings.
- Day/Night profiles for brightness, dimming, idle page and display-off, by time
  window or sunrise/sunset.
- Cycle cards on the weather panel, up to four entity cards and configurable
  card timing.
- Inside temperature sensor picker for clock and weather panels.
- **Long press to go back** option for Clock, ClockTwo and Weather panels.
- Alarm panel action-button options: hidden arm modes and action icons
  ([#75](https://github.com/happydasch/nspanel_haui/pull/75)).
- **Current Page Number** sensor (the Nextion page id); it and **Current
  Page** are disabled by default ([ESPHome](docs/develop/esphome.md#page)).
- **Install update** in the **Device Info** dialog installs the display TFT or
  the firmware, also from a URL or a local file
  ([Updating](docs/user/update.md#installing-a-local-tft-or-firmware-image)).
- **Firmware mismatch** in the Device Manager and Device Info when the HAUI
  version differs from the panel firmware's `yaml_version`; missing versions
  are not a mismatch ([Update Process](docs/develop/update-process.md#in-the-editor)).
- **Enable updates** master switch and **Enable periodic update checks** toggle
  per panel.
- **Color scheme library** in **Device Colors**: built-in **Dark Color**,
  **Light Color**, **White** and **Black** schemes, plus custom schemes shared
  by every device in the hub and importable/exportable as JSON.
- Dark- and light-background weather, alarm and climate icon colors in each
  scheme; a device chooses its default icon variant, and pages with a static
  background use that background's variant.
- **Use color scheme** background for clock, word clock and weather panels:
  the TFT's solid dark/light fill in the scheme's background color with the
  scheme's text and state colors (new display TFT).
- The device YAML export carries the selected custom color scheme; importing it
  restores the scheme.

### Changed

- Changing a color of a built-in scheme in the Colors dialog creates and selects a custom copy automatically.
- Changing the display model asks before installing the matching TFT; saving the setting alone no longer flashes the display.
- Portrait function buttons are back in the header; portrait pages use the full
  height (portrait TFT).
- Repository scripts use `python -m` from the repository root, without import-path setup.
- Row toggles are a switch icon instead of a filled box.
- Cycle cards are off by default on clock and weather panels: only the time
  shows until **Show date**, **Show outside temperature** or other cards are
  enabled (clock panels cycled date and outside temperature before;
  [Upgrading](docs/develop/upgrading.md#045)).
- A clock panel without a weather entity skips the outside temperature card
  instead of showing `--°C`.
- **Screen Power** is disabled by default, like **Restart Display**.
- The **Touch** and **Brightness** sensors are disabled by default; enable them
  on the device page before using them in automations.
- Firmware versions compare like Home Assistant's: a final release is offered
  over its dev builds, an unparseable version counts as unknown, and the
  editor's version chips use the same ordering.
- Dev prereleases ship both display TFTs, and dev panels install the TFT their
  firmware needs ([Release](docs/develop/release.md#published-development-firmware)).
- CI fails a PR or push that changes a Nextion HMI without advancing the display
  TFT version and recompiling both TFTs, reading the base HMI's version when the
  base predates `tft_version`
  ([Release](docs/develop/release.md#published-development-firmware)).
- Panel titles and built-in popup titles are single words where possible, and
  every title is fitted to its header widget (longer ones end in `..`).
- **Auto-install firmware updates** is off by default; the display TFT still
  follows a firmware update on its own.
- The Device Manager finds new panels when it opens; its install picker moved
  to the **Info** dialog (**Install update**, **Redraw display**, **Download
  firmware**), preparing the 0.5 frontend redesign.
- The About page labels the integration version **HAUI Version** (it was
  **AD-Version**).
- The release notice opens once per release instead of after every update check;
  it can appear again after a restart or a channel change
  ([Update Process](docs/develop/update-process.md#on-the-display)).
- A notification sent without an icon shows none and uses the full text width;
  its icon colour and sound are general notification fields
  ([Actions](docs/user/actions.md#nspanel_hauisend_notification)).
- Grid tile, alarm keypad/action-button and Clock Two word colors default to the
  active color scheme; their optional color settings override it per panel or
  item. Values saved from older versions keep overriding until **Reset existing
  panel and item color overrides**.
- Single-entity panels (light, media, vacuum, cover, climate, alarm) accept no
  item and hide their controls when the entity is unavailable or `unknown`;
  light, media and vacuum also show **Unavailable**, and an `unknown` item
  opens the Unavailable message instead of running its action.
- The live preview's hardware buttons show their relay (blue) or the state of
  any entity they switch (yellow; covers report open/closed by position and
  locks, climate, alarm, media and timer entities report their active state);
  **Simulated/Live** is a toolbar switch, and **More tools** shows **Show
  entities** and **Reset sandbox** (Simulated mode only, disabled until a
  simulated state changed).
- A hub reconnect no longer counts as an interaction: the current page is restored at full brightness for the configured dimming timeout, then normal brightness timeouts resume. The hub restarts the idle-page timeout after restoring the page; the idle page and auto-navigate-home now run from one level-triggered hub check ([Device](docs/user/editor/device.md#screen)).

### Fixed

- The Colors dialog shows the device's saved color scheme in its selector again instead of the first built-in scheme.
- On hub disconnect, the firmware shows System at full brightness for `timeout_dim`, then dims without powering off; reconnect restores the current panel with the same grace ([Device](docs/user/editor/device.md#screen)).
- Repeated automation changes to HAUI-owned display switches now trigger a warning and pause corrections until the next connect or settings save, preventing on/off feedback loops ([Device Configuration](docs/user/editor/device.md#screen)).
- The idle page opens reliably again after popups and reconnects: the hub
  checks the activity clock every second instead of relying on one-shot timers
  and firmware events.
- The display turns off after the display-off timeout with auto-dimming
  disabled; one firmware script now owns brightness and display state.
- The display state is published only when it actually changes.
- A tap shorter than the 200 ms coordinate poll counts as an interaction, so
  the display does not dim or turn off during use (firmware).
- Cycle cards switch to a shorter form instead of running past the time area,
  and use a smaller font when a character has no glyph in the large one.
- The `background`, `component_background` and `component_pressed` colour
  overrides reach flat widgets, sliders and pressed buttons.
- Pages load in the device's colours instead of changing colour after they
  are shown, and saved colours apply at once (new display TFT).
- A saved background of the shown clock, word clock or weather panel, and the
  word clock's options, apply at once instead of on the next page change.
- The clock, word clock and weather time/date text and cycle cards follow the
  scheme's text color, and the temperature text no longer turns from grey to
  white after the page is shown (new display TFT).
- The QR page's SSID/password text and the Settings brightness labels,
  percentages and icons use the scheme colors instead of the HMI's dark-only
  ones.
- The Light panel falls back to the panel title when its entity has no name.
- An open notification is no longer replaced by a force-shown one, and the open
  list refreshes.
- Stacked panels and popups show up and home; stacked grids and rows keep their
  close button.
- Grid, row and clock tiles that open a stacked panel or run an action
  (`navigate:`, `action:`) work again instead of showing the entity-unavailable
  notification.
- The unlock popup shows its keypad and title again, has the header of the
  panel it locks (previous and next in navigation), and its navigation works
  on every opening.
- A cleared number field in the panel editor resets the option to its default
  instead of saving 0.
- ESPHome entity ids resolve through the entity registry again, so config sync
  and the inside temperature work with area-prefixed ids
  ([#77](https://github.com/happydasch/nspanel_haui/pull/77)).
- System Health no longer crashes; deprecated device registry calls are gone
  ([#77](https://github.com/happydasch/nspanel_haui/pull/77)).
- The light power button no longer turns black for lights without colour.
- Clock and weather panels and weather rows show 0 °C.
- The home temperature stays visible when the weather entity reports no
  temperature.
- The clock's temperature card shows the panel's own weather on opening.
- Whole numbers print without ".0" (`1012hPa`, `21°C`).
- Dev releases are tagged with their version (`X.Y.Z.devN`), so the Marketplace
  orders them and offers updates correctly.
- Clock, word clock, weather and alarm pages are current after waking the
  display.
- The panel's update notice compares the firmware version, not the TFT version.
- TFT checks no longer guess the required version when the firmware does not
  report it.
- An unchanged display TFT is no longer reinstalled under a newer firmware
  release: the manifest names the TFT's own version and only a newer one
  installs ([#83](https://github.com/happydasch/nspanel_haui/issues/83)).
- Notification paging keeps the **Dismiss** button.
- Notification popups no longer keep the display lit.
- The persistent alert sound starts after quiet hours and is silent inside them.
- The notification indicator blink runs on the hub's worker thread.
- Notification text is wrapped with the display fonts' real glyph widths, and
  the page counter stays visible next to a long title
  ([#84](https://github.com/happydasch/nspanel_haui/issues/84)).
- The update notice shows the release notes as plain text instead of raw
  Markdown ([#84](https://github.com/happydasch/nspanel_haui/issues/84)).
- Notification ids are unique.
- Multi-line notification text renders its line breaks.
- Quotes and backslashes in display text are escaped.
- The services accept the NSPanel HAUI device their device selector offers, not
  only the panel's ESPHome device.
- A TFT upload or firmware install that ends without the panel rebooting is
  reported as failed instead of done.
- A failed TFT upload can be retried without rebooting the panel; the retry
  stopped after 4 KB (vendored `nextion` patch).
- Custom firmware builds find their required TFT in the release of their
  firmware version when the update channel's manifest ships none.
- Device dialogs: the TFT picker names the required TFT version, not the
  firmware version; **Download firmware** skips dev prereleases; disabled
  devices offer no actions that need a running panel; a failed reorder keeps
  the old order; **Remove** asks for confirmation.
- A firmware install request with an unreadable body is refused instead of
  installing the offered firmware on every panel.
- Update checks and installs no longer stall the panel, and a busy hub no
  longer drops the panel's connection.
- Popups, the settings panel and the big QR code no longer leave auto-dimming,
  the idle page or display-off switched off when a saved config reopens them.
- The display no longer turns off with auto display-off disabled: the hub sets
  an auto switch toggled anywhere else back to its setting right away.
- The relays keep their last state across firmware updates and reboots instead
  of switching off on every boot ([ESPHome](docs/develop/esphome.md#interaction)).

### Contributors

Thanks to [@jameshiscott](https://github.com/jameshiscott) for the live preview
([#85](https://github.com/happydasch/nspanel_haui/pull/85),
[#86](https://github.com/happydasch/nspanel_haui/pull/86)) and **Long press to
go back**, and to [@quentinjourdan](https://github.com/quentinjourdan) for the
alarm action-button options ([#75](https://github.com/happydasch/nspanel_haui/pull/75))
and the entity registry fixes ([#77](https://github.com/happydasch/nspanel_haui/pull/77)).

## [0.4.4] — 2026-11-02

### Fixed

- `nspanel_haui.send_notification` accepts `timeout` again, so a notification
  can auto-dismiss ([#78](https://github.com/happydasch/nspanel_haui/issues/78);
  thanks to [@liviusefu](https://github.com/liviusefu)).

## [0.4.3] — 2026-10-28

### Breaking changes

- TFT installs moved from the firmware to the integration; the **Update
  Display** button and the `upload_tft` action are gone
  ([Upgrading](docs/develop/upgrading.md#045)).

### Added

- **HAUI Display** update entity for the display TFT.
- Install another firmware or TFT release, or one from a URL:
  `nspanel_haui.update_firmware` / `nspanel_haui.update_tft` with `version` or
  `url`, and pickers in the Device Manager.
- Device Manager actions **Check for updates** and **Install firmware**.
- `nspanel_haui.update_tft` targets a single panel.
- `scripts/dev_release.py` builds a local test firmware release.

### Changed

- Sounds are off by default (`sound_on_startup`, `sound_on_notification`).
- Production firmware leaves out the diagnostic sensors.
- The update settings are editable per device in the editor.
- Editor dialogs close on a click outside or Escape.

### Fixed

- **Return to the home panel after** works with an idle page.
- Panels can be deleted on the integration page.
- The buzzer no longer sticks on during firmware updates or reboots
  ([#62](https://github.com/happydasch/nspanel_haui/issues/62)).
- Universal-image panels keep their Wi-Fi across firmware updates.
- TFT installs from GitHub releases and GitHub manifest downloads work again
  (larger HTTP buffers).
- **Check for updates** reports its result and installs an outdated TFT.
- Firmware builds fetch the `nextion` patch together with the package.
- The TFT install after a firmware update finds the new release.
- The idle page exits on one touch when the display is on or dimmed.
- The update settings take effect; `check_on_connect` and an hourly
  `update_interval` are the defaults.
- Firmware auto-updates no longer depend on a TFT update.
- Update checks share one cached GitHub request per hub.
- Grid tiles resolve state-keyed colours, and their power buttons are no longer
  cut off.
- The internal temperature sensor is found through the entity registry.
- **Install TFT** stays available when the TFT version is unknown.

## [0.4.2] — 2026-10-27

### Breaking changes

- The ESPHome web server is no longer enabled by default
  ([ESPHome → Web server](docs/develop/esphome.md#web-server-optional)).

### Added

- Firmware auto-update: an **HAUI Firmware** entity and a
  `firmware-manifest.json` per release; the firmware installs before the TFT.
- `scripts/bump_version.py` bumps every version source, the HMI files included.

### Changed

- CI checks version consistency and translations; the release rejects a tag
  that disagrees with `manifest.json`.

### Fixed

- Display reads work on released ESPHome (vendored `nextion` patch).
- The TFT no longer reinstalls after every reboot
  ([#63](https://github.com/happydasch/nspanel_haui/issues/63)).
- The buzzer stops when a TFT upload starts
  ([#62](https://github.com/happydasch/nspanel_haui/issues/62)).
- Portrait weather time and date are centred
  ([#64](https://github.com/happydasch/nspanel_haui/issues/64)).
- Failed TFT installs report why.

### Contributors

Thanks to [@jsenecal](https://github.com/jsenecal) for the reports behind
[#62](https://github.com/happydasch/nspanel_haui/issues/62),
[#63](https://github.com/happydasch/nspanel_haui/issues/63) and
[#64](https://github.com/happydasch/nspanel_haui/issues/64).

## [0.4.1] — 2026-10-26

### Fixed

- Display commands are paced so the Nextion serial buffer no longer overflows;
  Clock Two font size and background fixes.

## [0.4.0] — 2026-10-26

### Breaking changes

- Home Assistant 2026.10 and ESPHome 2026.10 are required.
- Both the ESPHome firmware and the Nextion TFT must be updated; the release
  ships the universal firmware `nspanel_haui.bin`.
- The idle-page service, display settings and ESPHome actions/events were
  renamed, without aliases.
- Notification auto-dismiss (`timeout`) was removed.
- Saved panels are not migrated; the renamed device settings are.
- Compatibility paths were removed: validation is required, and YAML imports,
  colours, templates, function buttons and vacuum batteries follow the
  documented formats.

See [Updating](docs/user/update.md) for the steps.

### Added

- Universal prebuilt firmware: one `nspanel_haui.bin` for any number of EU and
  US/portrait panels.
- Gesture navigation and named gesture sequences.
- Device discovery in the editor (**Device Manager → Scan**).
- Per-device dimming, page and display-off timeouts, and a display-off schedule.
- US display model (`display_model`) with the portrait TFT and US time/date
  formats.
- `nspanel_haui.send_notification` with per-notification text size, `notify`
  entities and `nspanel_haui.reset_last_interaction`.
- Home Assistant events `nspanel_haui.page_changed`, `nspanel_haui.notification`
  and `nspanel_haui.connection_changed`.
- Current page sensor per device.
- Device Manager with panel status, TFT install, firmware download and update
  state; connection details in Device Info.
- Idle panel carousel (`idle_panel_extra`).
- Vacuum battery sensor option and alarm keypad styling.
- Climate panel, `action` item type, preview thumbnails, entity picker with
  search and editor toasts.
- Nextion release gate (`verify_nextion.py`) and installation docs.

### Changed

- Device settings live in the panel store; one worker thread per device.
- The TFT auto-update compares versions on every connect.
- Tapping the clock's time advances the card.
- Edge swipes follow the display model.
- The startup sound plays only after a fresh boot.
- Long notifications are split into pages.
- Dark theme refresh with stepped surfaces.
- Settings and panels save without reloading the hub; removed devices stay
  removed.
- Device settings reach the firmware on save and on every connect.
- The `wakeup` service works without a wakeup panel.
- Climate, weather, row and QR pages follow their entities' state.
- Complete editor translations for de, en, fr, nl and pl.

### Fixed

- Touches, page changes and the heartbeat stay responsive.
- Actions for services without a target run.
- `hub_availability` resets on the last disconnect, not the first.
- Row pages flag stale entity values (`stale_data_seconds`).
- Popups pause auto-dimming on devices named with capitals or `-`.
- Text widgets on grid, row, select, notify and alarm keypad pages sit flat on
  the page background.
- Device settings from 0.3.x are migrated on upgrade.
- The notification indicator takes the idle button's slot when no right header
  slot is free.

[0.6.4]: https://github.com/happydasch/nspanel_haui/compare/v0.6.3...v0.6.4
[0.6.3]: https://github.com/happydasch/nspanel_haui/compare/v0.6.2...v0.6.3
[0.6.2]: https://github.com/happydasch/nspanel_haui/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/happydasch/nspanel_haui/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/happydasch/nspanel_haui/compare/v0.5.8...v0.6.0
[0.5.8]: https://github.com/happydasch/nspanel_haui/compare/v0.5.7...v0.5.8
[0.5.7]: https://github.com/happydasch/nspanel_haui/compare/v0.5.6...v0.5.7
[0.5.6]: https://github.com/happydasch/nspanel_haui/compare/v0.5.5...v0.5.6
[0.5.5]: https://github.com/happydasch/nspanel_haui/compare/v0.5.4...v0.5.5
[0.5.4]: https://github.com/happydasch/nspanel_haui/compare/v0.5.3...v0.5.4
[0.5.3]: https://github.com/happydasch/nspanel_haui/compare/v0.5.2...v0.5.3
[0.5.2]: https://github.com/happydasch/nspanel_haui/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/happydasch/nspanel_haui/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/happydasch/nspanel_haui/compare/v0.4.7...v0.5.0
[0.4.7]: https://github.com/happydasch/nspanel_haui/compare/v0.4.6...v0.4.7
[0.4.6]: https://github.com/happydasch/nspanel_haui/compare/v0.4.5...v0.4.6
[0.4.5]: https://github.com/happydasch/nspanel_haui/compare/v0.4.4...v0.4.5
[0.4.4]: https://github.com/happydasch/nspanel_haui/releases/tag/v0.4.4
[0.4.3]: https://github.com/happydasch/nspanel_haui/releases/tag/v0.4.3
[0.4.2]: https://github.com/happydasch/nspanel_haui/releases/tag/v0.4.2
[0.4.1]: https://github.com/happydasch/nspanel_haui/releases/tag/v0.4.1
[0.4.0]: https://github.com/happydasch/nspanel_haui/releases/tag/v0.4.0
