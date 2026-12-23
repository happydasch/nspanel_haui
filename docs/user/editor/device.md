---
title: Device Settings
description: Every device setting in the editor and what it changes on the panel
---

# Device Settings

Open the settings with the **Settings** cog in the **Device** or **Panels** action card. They open on
a grid of groups: **General**, **Home & idle**, **Hardware buttons**, **Screen buttons**, **Screen**,
**Sounds**, **Gestures**, **Advanced**. Select a tile to open its group; the back arrow returns to the
grid. Every group is one draft: **Cancel** discards it and **Save** applies all of it. The footer also
carries **Device Enabled**.

Everything here belongs to this panel. The hub's name and the formats a panel inherits while its
formats are **Default** are set in Home Assistant on the integration's card; see
[Hub settings](../install.md#hub-settings).

## General

### Display model

**Display Model** tells the editor and the updater which panel you have:

| Setting | Mounting | Layout |
|---------|----------|--------|
| **European (standard)** — the default | Landscape | 480 × 320 |
| **US (portrait)** | Portrait | 320 × 480 |

The firmware is the same for both; only the display file (TFT) differs, and every release includes
both. A US panel mounted in landscape works like an EU panel and uses the default. Saving a changed
model asks whether to install the matching TFT when updates are enabled; answer no and install it
later from the **Updates** sidebar. The display cannot report its layout, so the hub cannot detect a
wrong one on its own.

The setting decides which layout the editor's pictures and preview use, which TFT the updater
installs, and where the swipe edges are. Each model has exactly one TFT: the 921600 bps display link
is part of the file, so there is no speed variant of the same layout.

### Language and formats

**Language** sets the display language and how dates and times are written: `en_US`, `de_DE`, `nl_NL`,
`pl_PL`, `fr_FR`, `sk_SK` or `hu_HU`. It is the only source of a language: Home Assistant's own locale never
reaches the display, so a panel reads the same after you change your Home Assistant profile.

There is **one time format** and **one date format**. **Time format** draws every clock and every
timestamp's time; **Date format** draws every date. Presets cover 24-hour, US 12-hour and 12-hour
without AM/PM for the time, and a numeric, a month-name and a weekday form for the date; **Custom
strftime…** accepts any [strftime](https://strftime.org/) pattern. **Default** inherits the hub's own
format, and when that is empty too the built-in pattern is used: `%H:%M` for the time, and the date
the language writes for the date.

| Language | Default date format | 12 November 2026 reads |
|----------|---------------------|------------------------|
| English (`en_US`) | `%m/%d/%Y` | `11/12/2026` |
| Deutsch, Nederlands, Polski, Français, Slovenčina | `%d.%m.%Y` | `12.11.2026` |
| Magyar (`hu_HU`) | `%Y. %B %-d.` | `2026. november 12.` |

The language decides two things, and nothing else:

- **The order** of the default date: month first in English, year first and with the month name in
  Hungarian, day first in the other five languages.
- **The weekday and month names** of a pattern that asks for them: `%A` is `Donnerstag`, `%a` is
  `Do.`, `%B` is `listopada` and `%b` is `nov`. Polish and Slovak use the month form a date takes
  (`12 listopada 2026`, `12. novembra 2026`), not the one a calendar shows.

Three things stay as strftime writes them, whatever the language: digits are ASCII, the order of a
pattern you type is the pattern's own, and a time is not translated at all — `%H:%M` is 14:30
everywhere and `%p` prints `AM`/`PM` in English, which is what the 12-hour presets show.

| Where it appears | What it draws |
|------------------|---------------|
| The big time on the Clock and Weather panels | **Time format**, and the time of an hourly forecast row |
| The line under the big time | **Date format** |
| Date, time and datetime entities, `input_datetime` and `event` entities, and sensors with the `date` or `timestamp` device class | **Date format**, then **Time format** |
| The date card (the card after the time card) | The weekday and the day, e.g. `Thu 16` |
| A daily forecast row | The weekday |

The last two have room for nothing more: the date card paints into the big time widget, and a forecast
label is 82 px wide in landscape and 58 px in portrait. Set the device language to **Slovenčina** for
Slovak and to **Magyar** for Hungarian; ClockTwo has its own clock language, English, German or Polish.

A date that does not fit the widget it is drawn in is cut short rather than wrapped, so a long format
in an entity row reads `Donnerstag, 1..`: keep `%d.%m.%Y` or `%b %d, %Y` for rows that hold dates.

### Theme

**Theme** selects the colours this panel draws with. The **Themes** tool in the row above the side
cards opens the Theme sidebar to edit the selected theme and the shared library; see [Themes](themes.md).

## Home & idle

These settings change the panel that is shown, never the brightness.

- **Home panel** is the panel shown when navigating home. Empty or missing uses the first navigation
  panel.
- **Idle panels** is an ordered list. After **Page timeout** seconds without interaction the panel
  shows the next one, and each automatic switch advances through the list and cycles. With more than
  one panel the panel keeps cycling while the idle page stays: every further **Page timeout** seconds
  of nobody touching it shows the next one. An empty list means nothing opens automatically.
- **Auto page** turns automatic page switching on or off, and **Page timeout** is the number of
  seconds before the next idle panel opens (`0` disables it, maximum 3600).
- The idle page only changes the panel; the display can be on, dimmed or off while it is shown.
- A reconnect to Home Assistant, for example after a restart, does not count as an interaction: the
  panel shows the previous page again and the timeout starts over.

**Snapshot max age** decides which panel returns when you leave the idle page: **Always restore** (the
default) returns the panel you were on, **Never restore** the home panel, and **Custom time limit…**
that panel if it is younger than the limit and the home panel otherwise. **Return to the home panel
after (seconds)** goes back to the home panel after that many seconds without interaction on another
panel; set it shorter than the dimming and display-off timeouts, and `0` turns it off.

## Hardware buttons

Each of the two hardware buttons switches its built-in relay or runs a Home Assistant entity's
default action, with an optional local fallback:

- **Left Button - Use Relay** / **Right Button - Use Relay** on (the default) switches the built-in
  relay on the panel itself, so it keeps working while Home Assistant is unreachable.
- Off runs **Left Button Entity** / **Right Button Entity** with the default action of its domain: a
  light, switch, cover, fan, input boolean or automation toggles, a scene or script runs, a button or
  input button is pressed, a lock locks or unlocks, a vacuum starts or returns to its base, an input
  select steps to the next option. Any other domain keeps the plain toggle. The action runs when you
  release the button. With no entity assigned, there is no Home Assistant action.

To keep a light controllable during an outage, leave **Use Relay** off for that button and choose
**Left Button - Offline Fallback** / **Right Button - Offline Fallback**: **None** (the default),
**Left relay**, **Right relay** or **Both relays**. Each button has its own choice, which the hub
writes to the panel's **Button Left Offline Relay** / **Button Right Offline Relay** select, where it
is saved. The light must be connected to the chosen built-in relay; the fallback cannot control a
remote entity. **Both relays** switches both off when either is on, and both on otherwise.

Once the panel detects a lost connection, pressing a button with a fallback toggles the chosen relay
locally, even after a boot without Home Assistant. An unresponsive hub with an open API connection
can take about 10 seconds to detect with the default heartbeat. After reconnecting, the next press
uses the configured Home Assistant action again. The relay is not changed on reconnect and offline
presses are not replayed.

The relays keep their state across a restart, a firmware update and a power loss, so connected loads
do not switch off during an update. **Interact on button press** (on by default) makes a button press
wake the display and leave the idle page; with it off, the button only switches its relay or entity.

## Bluetooth proxy

The panel can act as a [Bluetooth proxy](https://esphome.io/components/bluetooth_proxy/) for Home
Assistant. Turn on **Bluetooth Proxy** among the ESPHome device's configuration entities in Home
Assistant; it is off by default and saved on the panel. Home Assistant then receives nearby Bluetooth
devices through the panel, including active connections.

Bluetooth shares the radio and memory with Wi-Fi. Use it with a good Wi-Fi signal, and turn it off
if the panel responds slowly or firmware or TFT updates fail.

## Screen buttons

- **Show home button** — a home button on panels. It never appears on the home panel itself.
- **Show idle button** — a button that opens the idle page. On the home panel it takes the home
  button's place.
- **Show notifications button** — a notifications button where the header has room. If the right side
  of the header is full, it shares the idle button's slot: the bell shows there while a notification is
  waiting, and the idle button returns when the queue is empty.

See [Header buttons](panels.md#header-buttons).

## Screen

These settings only change brightness; they never change the shown panel. Turning the display off
never requires an idle page.

| State | When |
|-------|------|
| **On** | Full brightness. Every touch brings the display back to this state. |
| **Dimmed** | After **Dimming timeout** seconds without interaction, when **Auto dimming** is on. |
| **Off** | After **Display-off timeout** seconds without interaction, when **Auto display off** is on. |

- **Brightness full** is the full brightness, 0–100 %. Empty keeps the panel's own value; a schedule
  requires a value here.
- **Brightness dimmed** is the brightness the display dims to, 0–100 %. Empty keeps the panel's own
  value; a schedule entry that dims requires a value here.
- **Dimming timeout** is the seconds until the display dims (`0` disables it, maximum 3600),
  **Dimming duration** the fade between full and dimmed brightness (0–5 seconds), and
  **Display-off timeout** the seconds until the display turns off (`0` disables it, maximum 3600).
- **Auto dimming** and **Auto display off** turn the two timeouts on or off.

**Use Auto-Dimming** and **Use Auto Display-Off** also exist on the panel. The integration writes
them only when you change the setting, so automations can control them — except while a schedule has
entries: then the active entry decides both switches, and outside every entry **Auto dimming** and
**Auto display off** apply again. With a **Brightness full** or **Brightness dimmed** value, the
integration sets **Brightness Full** / **Brightness Dimmed** on every connect and at every schedule
boundary; while a field is empty, the editor shows the panel's current reading.

While the panel has no connection to Home Assistant, the display still dims after the dimming
timeout, even with auto-dimming off. It never turns off while disconnected.

### Waking the panel

A touch or a button press wakes the panel. What happens depends on the state:

| State | Touch | Hardware button |
|-------|-------|-----------------|
| Display off, idle page shown | First touch wakes the display, second touch leaves the idle page | Wakes the display and leaves the idle page |
| Display on or dimmed, idle page shown | Leaves the idle page | Leaves the idle page |
| No idle page shown | Wakes the display | Wakes the display |

A hardware button only wakes the panel when **Interact on button press** is on.

## Schedule

A schedule changes sound, brightness, dimming and display-off at set times. It is a list at the end
of **Screen**; each entry folds to a summary row and is part of the settings draft, and the **Screen**
tile shows how many entries there are.

| Field | What it does |
|-------|--------------|
| **From** / **To** | `HH:MM`, `sunrise` or `sunset`. The window may cross midnight; the end is exclusive. |
| **From offset** / **To offset** | Minutes added to a sun boundary, -720 to 720. Ignored for a clock time. |
| **Notification sound** | Off: no sounds, and a notification does not wake the display. |
| **Auto dimming** | Off: the display keeps full brightness during the entry, so the dimming fields are hidden. |
| **Brightness** | Full brightness during the entry, 0–100 %. |
| **Brightness dimmed** | Dimmed brightness during the entry, 0–100 %. |
| **Dimming timeout** | Dimming timeout, 0–3600 seconds. |
| **Dimming duration** | Fade duration, 0–5 seconds. |
| **Screen off** | Whether the display turns off during the entry. |
| **Display-off timeout** | Display-off timeout, 0–3600 seconds. |

**Brightness**, **Brightness dimmed**, **Dimming timeout**, **Dimming duration** and **Display-off
timeout** are optional and fall back to the matching **Screen** setting; **Notification sound**,
**Auto dimming** and **Screen off** are always explicit.

- Outside every entry, **Screen** and **Sounds** apply.
- A schedule needs **Brightness full** to restore after an entry. When you add the first entry with it
  empty, the editor fills in the panel's **Brightness Full** reading (100 if none), says so, and saves
  it. A **Brightness dimmed** entry needs that setting; the editor fills in the reading (20 if none).
- When entries overlap, the first one in the list wins. Automatic page switching is not part of the
  schedule.
- `sunrise` and `sunset` use Home Assistant's location; where the sun does not rise or set, an entry
  using it is inactive that day.
- While entries exist, the integration owns **Use Auto-Dimming** and **Use Auto Display-Off**: the
  active entry sets both. Removing every entry hands them back to **Auto dimming** and **Auto display
  off** and then to automations. A schedule boundary does not count as a touch.

## Sounds

Both are off by default:

- **Sound on startup** — when the panel starts shortly after boot. A later reconnect is silent.
- **Sound on notification** — when a notification arrives. Also used for the Timer alert; a schedule
  entry can override it.

**Persistent sound interval** is the number of seconds between repeats while a persistent notification
waits; the default is 5.

A schedule entry with **Notification sound** off makes the panel silent during its window — for
example 22:00–07:00 — no sound is played and the repeating persistent-notification sound pauses until
the entry ends. Notifications are still collected and shown, but they do not wake the display.

## Gestures

**Gestures** maps one or more swipes to an action. Each gesture folds to one row and is part of the
settings draft.

| Field | What it does |
|-------|--------------|
| **Swipes, in order** | One or more of **Swipe left**, **Swipe right**, **Swipe up**, **Swipe down**, in order. Drag to reorder. |
| **Action** | **Next panel**, **Previous panel**, or a panel key such as `sys_about`. Empty does nothing. |
| **Within (s)** | Seconds from the first to the last swipe, 1–60. Only multi-swipe gestures use it. |

Swipe from a screen edge to navigate. Unless you change it, a swipe does this:

| Swipe | Opens |
|-------|-------|
| Left / right | The next / previous panel |
| Up | About |
| Down | Settings |

- It runs one action at most: the completed gesture with the most swipes wins, then the first in the
  list, and the swipes it used are consumed. With a left/right gesture that opens a lights panel, the
  first swipe still steps next and the second opens the lights panel instead.
- A wrong swipe, or a last swipe after the timeframe, breaks a multi-swipe gesture; it restarts on the
  next matching first swipe. A swipe no gesture uses does nothing, as does a gesture without swipes or
  action.

Older swipe settings are converted into gestures when the device settings load and when a YAML backup
is imported.

## Advanced

- **Log Level** — how much this device writes to the Home Assistant log: Critical, Error, Warning,
  Info or Debug. Debug adds state changes and display commands.
- **Stale data threshold (seconds)** — marks old **Row** values: a value whose entity has not updated
  for this many seconds is dimmed and ends in `…`. Set it just above the slowest sensor's interval;
  `0` turns it off.
- **Page settle delay (seconds)** — how long the hub waits after the display confirms a page change
  before drawing. The default of `0.05` s is enough; `0` renders immediately. Raise it only if the log
  shows invalid-variable errors right after page changes.

For Debug messages, allow them in Home Assistant's
[logger configuration](https://www.home-assistant.io/integrations/logger/):

```yaml
logger:
  logs:
    custom_components.nspanel_haui: debug
```

## Updates

The **Update settings** card under the installed versions in the **Updates** sidebar controls checks and installs for this device;
see [Updating](../update.md#update-settings).

**Repair display**, under the installed versions in the **Updates** sidebar, restores a display the
normal update cannot: the screen stays blank or shows the TFT's **Waiting for Initialization** page,
or an install keeps failing because the panel never finishes the ~12 MB transfer. It asks first, then
installs two files, so the panel cannot be used for several minutes: a small repair screen the release
ships for your display model (about 465 KB, small enough that it always installs) and then the display
file this firmware needs. Use it instead of retrying **Install** on the **Display (TFT)** row. The
panel's settings do not change, and its ESPHome connection has to be up. If the release you follow
ships no repair screen for your model, the sidebar says so in the button's place; install the file by
hand instead ([TFT upload failures](../troubleshooting.md#the-panel-refuses-every-tft-upload)).
