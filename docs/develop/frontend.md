---
title: Editor architecture
description: The editor's constraints, boot sequence, layers, screens, overlays, visual rules, components and tests
---

# Editor architecture

The editor is the static Lit custom panel where devices, panels, themes and updates are configured; [Live preview and
cards](preview.md) covers the preview stage, the panel cards and the browser Nextion simulator.

## Constraints

- **No build step, no bundler.** The integration is installed by copying `custom_components/nspanel_haui/` into Home Assistant, so `frontend/` holds plain ES modules the browser loads at runtime.
- **Static and unauthenticated.** `web/editor.py` registers the `nspanel-haui-editor` panel element and serves `frontend/` under a content-hashed URL (`<integration version>-<digest>`); no Python file belongs in `frontend/`.
- **Vendored Lit only.** `frontend/vendor/lit/index.js` supplies `html`, `css` and `LitElement` through `lit-import.js`; no framework, no bundler, no second Lit copy.
- **No runtime dependency.** `typescript` and `happy-dom` only type-check the `// @ts-check` modules and run the tests; they never ship with the integration.
- **Restart Home Assistant, then reload the browser** after editing `frontend/`; `haui-editor.js` reloads the page when Home Assistant imports it into a tab that still holds an editor, instead of defining every element a second time.

## How the editor boots

1. `haui-editor.js` is the registered entry: it imports `app/shell.js` and re-exports `NSPanelEditor`, the shell element that is the editor.
2. The shell receives `hass` and creates one API client (`api/client.js`, over `hass.fetchWithAuth` and the WebSocket) and one store (`store/store.js`); `store/controller.js` re-renders it on every commit.
3. The store loads the hub entry, panel store, panel types, notifications and the initial device status, and owns the single 5 s status poll: Fleet and a multi-device rail read the aggregate response, which carries rollout progress, while a lone Device screen polls that device. It skips a tick while a request is pending or the tab is hidden, and stops when the editor detaches.
4. `app/router.js` parses and serializes the hash and binds back/forward to the store; `fleet-screen.js` and `device-screen.js` compose the screen out of `views/` and `ui/`.

## Where features live

| Feature | Where |
|---|---|
| Add, scan, select, enable and remove devices | Fleet: scan on load and on request, Discovered Devices, the inventory row menu |
| Display, idle, update, gesture, schedule and button settings | The Device settings sidebar, as one draft, opened from the lead card's cog or a Fleet schedule row's pencil — the one sidebar Fleet opens over itself |
| Add, edit, remove, reorder, show and hide panels, home and idle roles | Panel groups, row menu, catalog, panel manager, editor sidebar |
| Popup overrides | The Popups group lists extended popups only; the catalog's *Extend a popup* section offers the rest |
| Panel options, items and overrides | The descriptor-driven panel editor with inline item editing (`item-renderers.js`) |
| Themes | **General**'s theme field names the device's theme; the **Themes** cell of the side stack's dock opens its colors and icon palettes and wears that theme's background colour |
| Updates | The Updates sidebar; **Install updates** on Fleet starts the hub's one-at-a-time rollout |
| YAML import and export | The Backups sidebar, through the server YAML endpoint, never a client parser |
| Notifications | The bell and the notification centre, fed by the store's WebSocket subscription |
| Logs and diagnostics | Device details: the Connection card, the Diagnostics card (`ui/device-diagnostics.js`), the Logs sidebar; the card's **Camera stream** tile is what a streaming camera reports (`camera_stream` in the status payload — in Simulated mode the stream the preview draws, which its session reports, `preview-state`'s `cameraStream`) |
| Confirm remove, reset and install | The confirmation dialog |
| The diagnostics report | **Copy report** at the end of the Diagnostics card's hub internals |
| Option rules | `option-rules.js`, which mirrors `haui/option_rules.py` (`tests/fixtures/option_rules_cases.json` runs through both) |
| A device without panels | The quick start dialog, opened from its device card or the Panels view's setup state |
| Version, docs and GitHub | The global editor footer |

## Boundaries

| Directory | Owns | Rule |
|---|---|---|
| `app/` | The shell element (`shell.js`), the router, and the screen compositions `fleet-screen.js` and `device-screen.js` | Wires collaborators; no data fetching, no formatting |
| `store/` | Shared state and actions (`store.js`) and the Lit controller (`controller.js`) | Only store actions write shared state, and there is one status scheduler |
| `api/` | REST and WebSocket transport (`client.js`, `types.js`) | No rendering, no state, one namespaced client |
| `views/` | One render entry per screen region, plus the workspace, panel editor and device settings elements | Prepared data in, callbacks out; no transport, no store |
| `ui/` | The reusable template components listed under [Components](#components) | Data in, callbacks out; no transport, no store |
| `dialogs/` | The dialog and sidebar elements: backup, confirm, logs, quick start, theme, updates | Use the client, never raw `fetch` |
| `previews/`, `virtual/`, `card/` | The hub-render replay, the Nextion simulator and its sessions, the dashboard card (`card.js`, `card-editor.js`) and its card sessions | View-only, through the card sessions and `api.card`; see [Live preview and cards](preview.md) |
| `styles/` | Shared `css` fragments composed by `styles.js` | One module per surface, tokens only from `tokens.js` |
| Top-level modules | `crud.js`, `panel-utils.js`, `panel-models.js`, `panel-roles.js`, `device-*`, `form-field*`, `item-renderers.js`, `preset-values.js`, `theme-*`, `toast.js`, `toolbar.js`, `constants.js`, `localize.js`, `ha-elements.js`, `iconset.js` | No transport outside `api/` |
| Shell collaborators | `device-sidebars.js`, `editor-data.js`, `editor-preferences.js` | Take the editor element as their host, like `toolbar.js`; the shell keeps one-line wrappers |

Every REST and WebSocket call goes through `api/client.js`: no `fetch`, `fetchWithAuth`, `callWS` or `subscribeMessage` outside `api/`. Only store actions write shared state, keeping the save-in-flight guard of the settings and panels writes, the selected-device status reset and the stale-status drop. New `store/`, `api/` and `views/` modules opt into typing with `// @ts-check`: `npm ci` once, then `npm run typecheck:frontend`.

## Screens

Two screens over one overlay layer: the hash route is the single source of truth for the screen, and sidebars, menus, popovers and dialogs overlay it instead of becoming more routes.

### Page structure and navigation

| Hash | Screen | Main regions | Opens initially |
|---|---|---|---|
| `#/` | Fleet | Device carousel; fleet summary; device inventory; latest events | None |
| `#/device/<device-name>` | Device | Device rail; panel workspace; Preview with the contextual side stack | Preview + device details |
| `#/device/<device-name>/panels` | Device | Same regions | Panel list + panel manager |
| `#/device/<device-name>/panel/<panel-key>` | Device | Same regions | Panel editor sidebar for the addressed panel |

Name and key segments are URI-encoded. An unknown device resolves to Fleet and an unknown panel key to the device's Panels view, each with an error toast. User navigation between Fleet and Device pushes a history entry, while switching the panel view or normalizing an invalid route replaces the current one. Open sidebars and unsaved drafts stay out of the URL.

The titlebar (56px) is sticky and the page scrolls under it, so content that pins to the viewport starts below it at
`--haui-header-height` (`styles/tokens.js`). Fleet lays out `minmax(0, 1.65fr)` / `minmax(280px, .85fr)`
(`styles/fleet-styles.js`); Device lays out `minmax(0, 1.65fr)` / `minmax(280px, .9fr)` with the grid areas
`workspace side` (`styles/device-layout-styles.js`). Content fills the width with 28px gutters, 14px on narrow
screens, and stops at 1440px on a wide monitor (`.haui-dashboard-content` caps at `--haui-content-max-width`, the
titlebar and the footer stay full-bleed); [Breakpoints](#breakpoints) change it.

### Shared shell

| Region | Holds | Contract |
|---|---|---|
| Titlebar | HAUI title, current screen or device, notification button and count, Home Assistant's narrow-sidebar toggle | Sticky; no hub or hub configured; no notifications or a nonzero count; narrow mode |
| Global editor footer | `renderFooter()` (`toolbar.js`): integration version, `Dev` badge for prereleases only, GitHub, Documentation | `INTEGRATION_VERSION` is parsed from the hashed asset URL and both links point at the one published docs root; the footer stays after the content on loading, error and empty states, and the links never move into a menu |

### Fleet screen regions

| Region | Holds | Data and states |
|---|---|---|
| Device carousel | Scroll-snap row of real device cards between 280px and 320px wide (280px once the row scrolls), arrows, edge fades, swipe anywhere on a card | online/offline, selected, update; the spare width is filled by `deviceSlots` |
| Device card | The panel's home render as the card's whole top (a portrait screen keeps its shape, centred), the strip with status dot and name, update badge and drag grip floating on the render | loading/error cover, selected, dragging |
| Fleet summary | Header band of the Device inventory card: health icon, heading, online/total and a sentence, **Install updates** while any are installable; on a phone, the heading and connection count remain visible while the health sentence is hidden; it never collapses | loading, empty, healthy, warning/error |
| Inventory footer | `fleetFacts` (`ui/fleet-summary.js`): the updates-pending and integration-version figures closing the card under the table, each a tone-tinted glyph beside **label value** as one run of text — lined up at the strip's end, the way the events footer's actions close the card beside it, a single line at every width, with the glyphs dropped below 560px so both figures fit a phone | loading, updates waiting, mixed integration versions |
| Device inventory | Table of the same devices: device with its connection icon, IP, firmware (`yaml_version`), TFT, actions; rows drag-sort; firmware that differs from the integration version carries a danger **Mismatch** badge | online/offline, stale, update, dragging; the IP column hides at 1120px, TFT at 560px |
| Update rollout | `rolloutCard` (`ui/rollout-card.js`) above the inventory: state sentence, one row per device with kind, state badge, progress and error, cancel per device and **Cancel remaining** | running, done, stopped, cancelled |
| Latest events | The last 24 hours of warnings and errors as a timeline: a level badge on a rail, level with the message's first line (a filled warning triangle, an octagon for an error), the message's first line, the device name, relative time and a repeat count. Its header reads like the inventory's — the count and the window the list covers follow the title (**Last 24 hours**, or **Since 14:32** after a reset), with the device scope alone on the line under it; **Reset** restarts the window, **Last 24 hours** restores it, and both sit with **Logs** in the card's footer under the timeline | empty, populated, long text; info and debug lines stay in Logs |
| Schedule card | `scheduleCard` (`ui/schedule-card.js`) under the two cards, across the full width: one 24-hour rail per device, an hours scale above them, the fleet's next boundary closing the header band, and the legend in the footer. Each window is tinted by what its entry does (`off`, `dim`, `lit`, or `silent` when it only changes the sound) and drawn as a square-ended block, so two windows that meet share one straight edge and a boundary reads where the row's summary says it falls (the rail's own radius rounds the day's two outer ends), a sun boundary carries a sun mark, one marker per rail sits on `status.schedule.now`, and each row closes with the pencil that runs `_editSchedule`: it selects the row's device and opens its settings sidebar over Fleet on the **Screen** group, so a schedule is edited where it is shown (`fleet-screen.js:editSchedule`). Everything is read from the hub's resolved `schedule` (`hub.md#status-fields`) and the entry's own saved settings, so the browser never resolves a sun event; the rail is `aria-hidden` and each row carries the same windows as text for a screen reader | no schedule, a window that does not apply today (a missing sun event), a schedule that was not read, overlapping entries |

Every figure on Fleet has a real source: connection duration from `device_info.connection_uptime` / `last_connection`, IP and versions from status. **Install updates** installs what each connected device is offered, firmware first, and the shell reads `state.hub.rollout` when Fleet polling starts and on every poll while it runs. The carousel measures the real cards and the spare width itself (`views/fleet.js:carouselSlots` and `deviceSlotCount`) and adds enough dashed outlines to cover it, so the last one may be clipped.

Fleet's **Today** card is drawn from `status.schedule`, which the hub resolves on the app worker, so the browser never resolves a sun event; its `now` moves once a minute, which is the only reason the 5 s poll commits a new device map while the card shows.

The shell scans for unmanaged HAUI devices once the hub is loaded and Fleet lists them under Discovered Devices; the inventory row menu enables, disables and removes a device (`device-events.js`). Selecting a device is separate from the route: a click on a row outside its own controls, Enter or Space, or the strip under a card's cover selects it, and selecting it again clears it. The selection scopes the log surfaces — **Latest events** names and lists that device only, and **Logs** opens on it — and it comes back when the user returns to Fleet. **Reset** on the timeline is kept in `haui_fleetEventsSince` (`editor-preferences.js`), so a reload keeps the shortened window.

### Device screen regions

| Region | Holds | Data and states |
|---|---|---|
| Device rail | Compact device chips: status dot, short name, update mark; collapses into a dropdown while the chips do not fit beside the title (`ui/device-rail.js:railOverflows`) | `devices.order` and statuses; selecting navigates; narrow, overflow |
| Workspace header | Segmented `Preview` / `Panels (count)`, Live and Idle controls, the panel list's search field | no panels disables Preview; icons only at 600px or less |
| Panel workspace | The preview stage, or the panel groups (`views/workspace.js`, `views/panel-list.js`) | loading, no panel, error |
| Panel groups | Navigation, Hidden and Popups (extended popups only; fixed system panels are not listed), built by `panel-utils.js:groupPanels`; rows carry a hub-rendered thumb, Home/Idle markers, an item count and one anchored menu | panel order; drag reorder; a drop across Navigation and Hidden flips `show_in_navigation` in one save (`crud.js:movePanelToGroup`) |
| Lead card | The view's next actions (`ui/action-card.js`), primary-tinted and never collapsed: Panels has the counts, Add panel and Settings; Preview has Settings, Add panel, Install update while one is offered, then Theme and Gestures as plain buttons | sticky beside the workspace; moves above it in one column |
| Side stack | One dock of four tools (Themes, Logs, Updates, Backups) heads the column, above the `surface` cards Connection and Diagnostics: a glyph over its label per cell, on the card's ground; what each tool opens stays in its button's name for a screen reader and in the hover title, and below 400px of column only the glyph is left | one card expanded at a time, remembered in `haui_deviceDetailsExpanded` / `haui_diagnosticsExpanded`; facts marked stale while offline; the Themes cell wears the theme's background colour, the Updates cell a warn dot while a version waits |
| Panel manager | Counts, the Home and Idle selectors, and the selected panel's card (`panel-models.js:panelSideModel`): its render, facts, role toggles and Edit, Duplicate, Delete — a popup override gets Edit and Reset to default | no panels, unassigned roles; the render folds per browser (`haui_panelPreviewFolded`) |

A device with no panels shows one device-wide setup state instead of three empty groups (`setup` in `views/panel-list.js` renders an `emptyState` whose action opens the quick start). Panel rows show an explicit drag handle, a thumb (landscape 72×51, portrait 40×60), title, key, item count, role markers and one overflow menu; only user panels drag, and fixed system rows show a disabled grip so the rows line up. The idle markers follow the device's carousel — the first idle panel solid, every further one dimmed and numbered — and the Home marker follows the hub's fallback to the first navigation panel. A row the list just gained carries a New badge for `NEW_PANEL_MARK_MS` (10 s, `app/shell.js`).

A search field in the workspace header (`ui/search-field.js`, rendered by `views/device.js`) narrows the groups to matching rows and switches reordering off while it is active; the row menu duplicates a panel (`crud.js:duplicatePanel`), and menus move with the arrow, Home and End keys. Panel rows and inventory rows end in the same two quiet buttons (`haui-row-action`): Edit for a panel, Settings for a device, then More.

`frontend/panel-roles.js` owns the device's Home and Idle roles: the stored key lists (`home_panel`, `idle_panel` + `idle_panel_extra`) and one shared resolution against the panels the device has (`resolvePanelRoles`). A key whose panel is gone is no set panel for either role, and is shown as an unknown key. **Home panel** writes `home_panel` and **Idle panel** appends to the idle sequence or removes it, both through `crud.js:togglePanelRole` in one device-settings save; a popup override takes no role.

The lead card heads the side column (`.haui-device-side` is sticky) and moves above the workspace in one column, while keyboard focus follows the markup: lead card, side stack, workspace. The Diagnostics card's status icon counts the open findings and opens them in a popover, and expanded it shows two tiles and the hub internals with Copy report. Only one side-stack card is expanded at a time: opening a collapsed one closes the current one, and a click on a heading outside its controls, or on its chevron, collapses it.

The workspace element (`views/workspace.js`) owns the preview session of the Device screen; [Live preview and cards](preview.md) covers the sessions, the panel renders and the simulator.

## Overlays

Everything that sits above the current screen is one overlay layer — sidebars, the side stack's cards, menus, popovers, dialogs and the toast — and none of them is a route.

### How overlays are wired

- `ui/popover.js` is the only anchored popover: one open at a time, placed against the trigger that carries `data-overlay-anchor="<kind>[:<subject>]"`, closed by Escape or an outside click with focus returned to that trigger.
- `ui/info-tile.js` owns the device screen's hover cards — a tile's facts, the Connection card and the Diagnostics card: a hover, a focus or a tap opens one against its trigger (`placeHoverCard`), under it, over it when there is no room below, and capped and scrolling inside itself when neither side has room, so a card never leaves the window.
- A sidebar is one entry of `SIDEBAR_OVERLAY_KINDS` (`store/store.js`): `device-settings`, `panel-catalog`, `panel-editor`, `backups`, `updates`, `theme`, `logs`.
- `dialogs/confirm.js` and `dialogs/quick-start.js` are the only dialogs.

### Sidebars

Every sidebar opens 380px wide (`ui/sidebar.js`) and its inner edge resizes it: drag it, or focus it and use the arrow keys, with Home and End at the limits and a double click back to 380px. The width, between 320px and the window less 120px, is shared by all sidebars and kept in `haui_sidebarWidth`; at 600px or less a sidebar becomes a full-screen page without resize edge or scrim.

| Sidebar | Contents |
|---|---|
| Device settings (`views/device-settings.js`) | Two levels: a landing grid of `settingsTile`s, one per group of `SETTINGS_SECTIONS` (`device-settings-sections.js`: general, home, hardware, buttons, screen, sounds, gestures, advanced), then the open group's page; a tile carries what its group currently holds after the name on the same line, and the landing shows those values on every tile or on none of them — one group's values that do not fit take them off the whole list, into the tiles' tooltips; the footer **Device Enabled** / Cancel / Save is the same on both levels |
| Panel editor (`views/panel-editor.js`) | Panel identity, behaviour and roles, descriptor options grouped by `PageOption.section` with item counts in the headings, a `PageOption.show_if` field rendered beside the value that names it only, inline item editing; `option-rules.js` marks a broken rule as an error that blocks Save, an entity Home Assistant does not know as a warning, and a hub refusal (`serverErrors`) marks the field it names |
| Panel catalog (`views/panel-catalog.js`) | Shared search, a Large/Compact preview toggle (`haui_panelCatalogCompact`), one card per descriptor, popup and copy |
| Backups (`dialogs/backup.js`) | **Backup file** with Export and Import as one pair, then **Copy to other devices** with a `choiceList` per direction; each card says what it replaces in an `ha-alert` warning banner |
| Updates (`dialogs/updates.js`) | Status, the firmware and display rows, **Repair display**, a running install's `updateProgress`, **Check for updates**, a scheduled install with **Install now**, **In 1 hour**, **In 1 day** and **Skip this version** |
| Theme (`dialogs/theme.js`) | Draft palette preview, one theme picker, the icon colours of the palette the background picks, New/Export/Import and Duplicate/Rename/Delete |
| Logs (`dialogs/logs.js`) | The hub's recent lines newest first and grouped by day, a device selector, the shared search field, Copy |

The settings, editor and catalog sidebars render no header of their own: the sidebar strip carries the title and the close control, and a settings group adds a back control before the title. A sidebar's body scrolls while its footer stays put. The settings sidebar is the one sidebar Fleet opens over itself (`renderDeviceSettings` in `device-sidebars.js`, shared with the Device screen), so a schedule row edits its entries without a route change; the display model it can change asks for the matching TFT where it is opened. The panel editor asks the hub to render the unsaved form (`crud.js:buildPanelConfig`), at once on the first change and then 400 ms after typing pauses; `panelKeyError` validates the key in place and Save stays disabled while a field is marked.

### Menus, popovers and dialogs

| Overlay | Contents |
|---|---|
| Notification centre (`views/notifications.js`) | The queued notifications with per-item dismiss; the count is the queue length |
| Panel preview popover | An enlarged thumb with the panel's name and key, opened on hover, focus or tap |
| Toast (`toast.js`) | One transient success, error or info message, `role="status"`, no focus steal |
| Confirmation dialog (`dialogs/confirm.js`) | Destructive confirmation on `HauiDialog`, opened by the action it guards |
| Quick start (`dialogs/quick-start.js`) | The preset chooser of a device without panels (`quick-start-flow.js`, presets in `presets.js`, entity slots resolved from the user's own areas by `preset-entities.js`); a slot the area has no entity for is left out of an item list, so it never blocks the setup, and a slot marked `installation` (the weather outside, a camera) reads the whole installation instead of the chosen area |

### Focus and Escape

Only one anchored popover is open at a time, and a sidebar may hold one topmost menu. Escape closes the topmost layer first, then the sidebar, and returns from Device to Fleet only when no overlay is open; an outside click closes only the active popover. Closing restores focus to the trigger, opening a sidebar moves focus into it and traps Tab, and focus is never lost on render or save. Use native buttons, links, inputs and `<details>/<summary>`, keep visible focus rings, and give every control a meaningful accessible name.

## Visual foundations

The editor draws with Home Assistant's live theme variables and their legacy aliases, never with copied colour ramps or
`prefers-color-scheme` overrides. `styles/tokens.js` holds the `--haui-*` aliases and the measured scale,
`styles.js` composes the fragments of `styles/`, and an element-local style is reserved for layout specific to that
element.

### Tokens

| Token group | Rule |
|---|---|
| Color | HA primary, text, secondary, disabled, surface, divider, error, warning and success tokens, plus a small `--haui-*` alias layer for the meanings HA lacks, each with a fallback. Tonal text uses `--haui-good-text`, `-warn-text`, `-bad-text` and `-accent-text`: the tone mixed with `--primary-text-color` as far as 4.5:1 allows (65% good, 50% warn, 70% bad, 55% accent). An icon in a tone is a graphic and keeps more of it, for 3:1: `--haui-good-icon` at 94%, `--haui-warn-icon` at 71%, `--haui-bad-icon` plain. A tone is measured against the card and its soft tint, so it never carries onto a filled primary surface — the selected device chip's update mark takes that chip's label colour (`currentColor`, like its status dot) and the triangle's shape alone says what it is |
| Typography | HA body font, which `styles.js` also gives native buttons and inputs; `--haui-mono` for node, key, IP and versions. The sizes are the editor's own 10/12/13/14/15/17/19/23px scale — one step below Home Assistant's type, since its body text is 15px to HA's 16px — each following HA's font size setting, and which one a text takes is its role in [Text sizes](#text-sizes); the host's base is the label step, so an element without a rule reads as body text and never as a heading. Weights are 400 for text, 500 for headings, names, values, labels and `strong` (`styles.js` replaces the browser's 700), and 600 only inside the eyebrow step, which is uppercase and tracks `.05em`. A pill takes 400: its size alone sets it apart. Line heights: `--haui-line-height-tight`, `--haui-line-height-copy` and `--haui-line-height` |
| Spacing | 4/8/12/16/20/24/28/32/40px through `--haui-space-1` to `--haui-space-8` and `--haui-space-10`, mapped onto HA's spacing variables where they exist |
| Radius | `--haui-radius-control` for 8px controls and thumbs, `--haui-card-radius` for 12px cards, `--haui-radius-pill` for pills, `--haui-radius-round` for dots |
| Elevation | `--haui-shadow-card` for cards and `--haui-shadow-overlay` for popovers and sidebars; the preview bezel and the Device screen's cards sit flat on their borders |
| Icon | Home Assistant `<ha-icon>` with MDI names, 18px by default and 14–16px compact, the HAUI brand icon for the mark. Never build SVG `<use>` sprites, which cannot cross shadow roots |
| Motion | 120–150ms hover and colour transitions; the scrim and sidebar entrance keep their 140/180ms timing; every animation is paired with `prefers-reduced-motion` |
| Focus | `--haui-focus-ring` and `--haui-focus-offset`: a visible 2px primary outline with a 2px offset, never suppressed |
| Hover | An item whose border turns `--primary-color` on hover also takes `color-mix(in srgb, var(--primary-color) 8%, var(--card-background-color))`, 10% on small pill controls, never the border alone; a preview filled by a render and a text field keep their own background |
| Surface | `--haui-surface-band` is the band that opens and closes a card — its heading and its footer, the Device screen's workspace strip, a sidebar's title strip and the panel groups — a neutral step of the theme's text colour (6%) in the card ground, so a card reads title band, then content, then its rows and ends where it began, never one flat ground, without the theme's secondary surface, which is heavy enough in a light theme to read as a bar. Its sticky column heads keep a paler half of the same band. `--haui-surface-soft` is the plain soft ground for what holds content (tiles, chips, whole sub-cards) and for hover fills. A heading that opens a card takes the card's top corners with it, because three cards cannot clip their own contents. A card's footer closes it on the same band, one rule above the card ground, and takes the card's bottom corners: that is where the actions that end a card sit (the panel details card). The side columns are the exception: the Device screen's **Connection** and **Diagnostics** cards and the Panels view's panel details card paint their heading on the card ground (`background: none`, so the section's own fill shows through the rounded corners), the panel details its footer too, because the dock above them and their own content are one ground and a band would cut the column into grey strips |

### Breakpoints

`:host` in `styles.js` is the responsive root (`container-name: haui-editor`), because descendant container queries cannot leave a shadow tree.

| Width | What changes |
|---|---|
| 1120px | The inventory simplifies |
| 980px | The two-column screens collapse to one |
| 870px | Toolbar spacing |
| 720px | Less row and card detail, stacked role controls |
| 600px | A sidebar becomes a full-screen page |
| 560px | No inventory health sentence, no footer glyphs and no TFT column |

Elements that follow their own width declare their own containers (`haui-workspace`, `haui-panel-info`, `haui-action-card`, `haui-side` on the Device screen's side stack, whose dock drops its labels at 400px however wide the window is); anchored popovers float at every width, clamped to the viewport. The panel is registered with `handle_safe_area`, so the title header takes the top inset and the editor host the side and bottom insets. There is no breakpoint above the widest one: the content column stops at `--haui-content-max-width` (1440px) and centres, while the titlebar and the footer keep the full width.

### Text sizes

A text's size comes from what it is, not from how important it feels: pick its role below and use that token. The levels nest, so a heading stays one level above what it heads and a row's name never matches the card title.

| Level | Token | Size and weight | Used for |
|---|---|---|---|
| Title bar, page | `--haui-text-headline` | 19px / 500 | The title bar (one step above Home Assistant's own 20px title), the device screen's title, dialog titles |
| Sidebar | `--haui-text-title` | 17px / 500 | A sidebar's title in its header strip, above the sections it holds |
| Card, section | `--haui-text-body` | 15px / 500 | Card and section titles, a folding section heading, an Updates status headline, the title bar's context, a settings tile's name |
| Name of a row or card | `--haui-text-subtitle` | 14px / 500 | The name a row or card is listed by, and what opens it: a Fleet card's device name and its **No panels yet** placeholder, an inventory row's device, a panel row's title, an item row's name, the dashboard card's device name, a quick start page's title, an entry's title |
| Name, value | `--haui-text-label` | 13px / 500 | Tile and fact values, table cell values, group headings inside a card, form labels, the name of a choice inside a control (a dropdown entity, a theme option, a colour, an update's version) |
| Text | `--haui-text-label` | 13px / 400 | Running text, event copy, inputs and selects, button labels, a heading's description, menu items |
| Badge, chip, count | `--haui-text-badge` | 11px / 400 | Every pill: status and update badges, count bubbles, the repeat count, the item type chip — the size is their only distinction, never a heavier weight. A pill sits inside a row's own text, so its step is the one below the meta line beside it |
| Compact control | `--haui-text-caption` | 12px / 400 | The small controls that sit in a card's band — a compact button, a disclosure summary, an overlay tool |
| Secondary | `--haui-text-caption` | 12px / 400 | Hints, meta lines, the label beside a value, a field's error, timestamps |
| Meta list | `--haui-text-caption` + `--haui-mono` | 12px / 400 | Addresses, versions, node and key names in a `dl` |
| Eyebrow | `--haui-text-eyebrow` | 10px / 600 uppercase, `.05em` | Column heads, a small label over a figure |
| Hero figure | `--haui-text-display` | 23px / 500 | Reserved for a single large figure; no screen uses it today |

- **No size between the steps.** A `font-size` is a `--haui-text-*` token, never a pixel value, an `em` or the `font` shorthand; `scripts/check_frontend_styles.py` refuses anything else, raw line heights included.
- **The base is the label step.** The tokens' `:host` sets it, so an element without a type rule reads as body text; a heading that should be bigger says so.
- **Weight separates text of one size.** A value is 13px at 500, the text around it 13px at 400, never 700; 600 belongs to the eyebrow step alone.
- **The eyebrow step is one recipe.** Uppercase, 600 and `.05em` go together in one rule, or the text is not an eyebrow; nothing else is uppercase, tracked or 600, and a translated label is never transformed by case.
- **A pill is one look, and it is quiet.** Whatever its class (`*-badge`, `*-chip`, `*-count`), a badge, chip or count carries `--haui-text-badge`, one below the caption, at weight 400, and no container resizes it; a bare count in a row stays secondary text.
- **Every heading element gets a size.** An `h1` to `h3` or a `summary` without a rule takes the browser's default, about 21px for an `h2`, off the scale.
- **Colour, not size, makes a text quieter.** Secondary text that keeps its role takes `--secondary-text-color` at its own size and weight; a quieter state never drops below its role's weight.
- **Visually hidden text** (`.haui-sr-only`) has no visible size and stays out of the table.
- **The simulator is not editor type.** The display preview draws the Nextion fonts at the display's scale; its text never follows these levels.

### The style guard

Typography utility classes in `styles.js` (`.haui-text-caption`, `.haui-text-label`, `.haui-text-body`, `.haui-text-title`, `.haui-text-display`, `.haui-eyebrow`, `.haui-text-mono`) keep repeated type choices consistent; to check a screen, measure the computed `font-size` and `font-weight` of its visible text, where each value should sit in its role's level and no heading should share size and weight with the rows below it.

`scripts/check_frontend_styles.py` guards the scale (a `font-size` that is not a `--haui-text-*` token, the `font` shorthand and raw line heights included), the eyebrow recipe (uppercase without 600 and `.05em`, 600 or tracking outside it, any other `text-transform`), the badge step, raw colors, alias ownership, duplicate selectors, repeated style adoption and reduced-motion overrides; `tests/test_frontend_styles.py` covers valid styles and intentional violations. A fragment adopted on its own (`preview-styles.js`, `panel-editor-styles.js`) carries its own `prefers-reduced-motion` overrides, while one `styles.js` composes into a sheet shares the universal rule of `styles/content.js`.

## Components

Components are Lit template renderers in `frontend/ui/` unless a row names another file: prepared data in, callbacks out, never the store or an API. The custom elements are the exception: `nspanel-haui-editor` (the shell), `nspanel-preview-workspace`, `nspanel-simulator-frame`, `nspanel-panel-editor`, `nspanel-device-settings`, `nspanel-backup-sidebar`, `nspanel-updates-sidebar`, `nspanel-theme-sidebar`, `nspanel-logs-sidebar`, `nspanel-dialog-confirm` and `nspanel-dialog-quick-start`. Add a component to the inventory below before implementing it; split when the markup or state repeats or the accessibility contract differs, not for a one-off wrapper.

### Form fields

Shared form renderers in `form-fields.js` (`renderField`, `renderToggleField`) keep labels, controls, hints and toggle rows on one markup contract across the surfaces; `renderField` takes a `className` for surface-specific layout and `extra` content for a validation message. The low-level controls live in `form-field-controls.js`, which the item renderers import directly to avoid an import cycle, and `form-fields.js` re-exports them. `renderColorField` is the one colour control of the panel and item editors: a text field with a swatch that opens the browser's colour picker and a palette toggle (`aria-expanded`) for recent and preset colours, storing a differently shown value (an RGB565 number, an RGB list) on `change` so a keystroke never rewrites the text being typed. A field's hint floats under the field while the pointer rests on it or focus is in it, so it never moves the layout, and touch screens keep every hint visible; `is-persistent` marks a status line that must always show (`styles/form-common-styles.js`).

### Primitives

| Component | Variants and states | Contract |
|---|---|---|
| `icon` | default, small, large, semantic tone | Home Assistant `<ha-icon>`; decorative icons are `aria-hidden` and an icon-only control carries its label on the button |
| `button`, `iconButton`, `backButton`, `addButton` | primary, outline, quiet, active, icon-only, back arrow, add row; hover, pressed, focus-visible, disabled, busy | Native button, `aria-label` when icon-only, `aria-busy` when busy, `describedBy` for a destructive note; a menu trigger passes `hasPopup: 'menu'` and names its menu only while open |
| `badge`, `countBadge`, `statusDot` | neutral, primary, success, warning, danger; online, offline, stale; a hidden empty count | Colour is never the only cue, and a dot has adjacent text or a label |
| `surface`, `sectionHeading` | plain, flush or table, gradient summary, live-tinted; a body and an optional footer | Sequential heading levels; actions stay named controls; a card's closing actions live in its footer, under its body |
| `segmented` | two or more choices, an optional count, a disabled choice | `role=group` with `aria-pressed` and keyboard activation |
| `choiceList` (`ui/choice-list.js`) | checkbox rows under an eyebrow heading with an optional count and group action; picked, disabled, empty | `role=group` named by the heading; the whole row is the label; the ring goes around the row |
| `sortHandle` | compact (row), overlay (card); grabbed, dragging, drop target | The only reorder affordance; a finger drags it through `ui/drag-handle.js`, so it is `aria-hidden` and keeps its label as a tooltip |
| `emptyState` | fleet, panels, group, notifications, events; with or without action | A static message and a native button; no live-region spam |
| `popover`, `menuItem` | menu, info panel, notification panel; open, focused, disabled, destructive | Trigger `aria-expanded` and `aria-controls`, menu keyboard navigation, focus restored on close |
| `HauiDialog` (`dialogs/haui-dialog.js`) | the base of both dialogs: heading, close, scrollable body, optional footer | Dialog role labelled by the title, focus contained and restored, one Escape policy |
| `showToast` (`toast.js`) | info, success, warning, error | `role=status` polite, assertive only for an actionable failure, and it never steals focus |
| `searchField` (`ui/search-field.js`) | the one pill search field of the panel list, the catalog and the logs | Its placeholder is its label, so it carries no visible one |
| `trapTab` (`ui/focus-trap.js`) | focus containment for a sidebar, dialog or popover | Tab cycles inside the layer, focus enters on open and returns to the trigger on close |
| `renderFooter` (`toolbar.js`) | stable, prerelease; version missing | The existing `.editor-footer` markup, `target` and `rel` attributes and translated titles; the links stay focusable |
| `format.js` | no DOM: timestamp, version, RSSI and connection formatters | Missing data renders explicit unknown text, never a false value |

### Composites

| Component | Variants and states | Contract |
|---|---|---|
| `deviceCard` | landscape, portrait; fleet, compact rail; online or offline, selected, update, loading or error cover, dragging | Selection is its own button, separate from the grip and the menu, and the carousel names the device |
| `deviceSlots` (`ui/device-slot.js`) | dashed outlines covering the row's spare width | Inert and hidden from assistive technology: no cover, status, scrolling or snapping |
| `deviceRow` | desktop table, compact; online or offline, stale, update, dragging | Table semantics where practical, labelled row actions, no nested control inside one button |
| `deviceRail` | full, narrow; active, offline, pending, overflow | A named group, each chip exposing its device and connection state |
| `fleetSummary` | normal, degraded, all offline; loading, empty | Counts are text and health is readable without colour or animation; the update and version figures are `fleetFacts`, one line of `label value` runs that closes the inventory |
| `eventList` | info, warning, error; empty, populated, long text | An ordered list; the level is hidden text before the message; `<time datetime>` carries the timestamp; a repeat reads "Repeated N times" |
| `panelRow` | navigation, hidden, popup, fixed system; empty items, role set, invalid, dragging | A row is not one giant button, and a fixed entry says why it cannot be edited |
| `panelThumb` | landscape 72×51, portrait 40×60; loading, rendered, error | `alt` names the page, and hover or focus enlarges the same render |
| `panelRoleMarker` (`ui/panel-role.js`) | home, idle (numbered), navigation, hidden | `role=img` with the role's name; the icon is decorative and an unknown role draws nothing |
| `deviceDetails`, `deviceDiagnostics` | online, offline, no status; simple, expanded | Facts as a definition list with the stale ones marked; the Diagnostics card holds the tiles and the hub internals, ending with Copy report; the four tools close the stack as one dock, each a native button whose name carries what it opens |
| `panelSideCard` (`ui/panel-info.js`) | the selected panel, or the list overview | The role toggles carry `pressed`, the facts follow the type's own rules, and the row's actions close the card in its footer |
| `nspanel-device-settings` (`views/device-settings.js`) | the eight groups; landing, group open, dirty, saving, validation failure | Every field labelled and described; only the open group is in the DOM, so nothing of another group can be tabbed into |
| `settingsTile` (`ui/settings-tile.js`) | one `SETTINGS_SECTIONS` group; its values beside the name, name-only while the landing's grid has no room for them; hover, focus | One button per tile; a missing value is named, never invented, and one crowded tile takes the values off every tile (`tileValuesOverflow`), where they stay in the tooltips |
| `nspanel-panel-editor` (`views/panel-editor.js`) | new or copied panel, popup override, system popup; dirty, saving, duplicate key, option error | Key, title and type labelled; a disabled field says why; a fixed system key stays non-editable |
| `panelCatalog` (`views/panel-catalog.js`) | large or compact previews; loading, empty search, unsupported | Search labelled, the layout control a labelled segmented group, each card a button with title and description |
| `panelActions` (`ui/panel-manager.js`) | the Panels lead card: the panel counts, Add panel and Settings | The same module's `themeLabel` and `updatesSummary` name a theme and an update setting the way the editor and its sidebars do, so a choice and its editor say the same |
| `entryList`, `scheduleSection`, `gestureSection` | schedule, gestures; folded, open, just added | Native `details` and `summary` folding, with the remove button separate so it does not fold the card |
| `updateProgress` (`ui/update-progress.js`) | firmware, display; starting, transferring, done, failed | `role=progressbar` with a text value, the current step `aria-current="step"`, and the bar below 100 until the device confirms; a display install's bar and remaining time follow the bytes the panel acknowledged, and a firmware install (no byte reports) the usual duration |
| `rolloutCard` (`ui/rollout-card.js`) | running, done, stopped, cancelled; queued, installing, failed | An ordered list, state as badge text, a polite `status` summary, and cancel buttons named by device |
| `notificationItem` | ordinary, persistent, critical; queued, dismissing | Severity is text or icon plus colour, and dismiss names its notification |
| `modalSidebar`, `sidebarFrame` (`ui/sidebar.js`) | the seven sidebar kinds; opening, dirty, saving or error | Modal semantics, a labelled heading, focus moved, trapped and restored, Escape closing the topmost layer |
| `stateValues` (`ui/state-values.js`) | text, icon and colour rows per state; empty, duplicate state | A labelled list; a duplicate state is `aria-invalid` and described by its warning |
| Item renderers (`item-renderers.js`) | entity, skip, text, navigate, action; single or list item | Inline errors labelled, the entity picker's combobox contract kept, reorder announced |
| `renderOptionField`, `renderEntityPicker`, `renderIconPicker`, `renderColorField`, `renderContentPagesField` (`content-pages.js`), `scheduleTemplateRender` | the descriptor-driven form controls; an info panel's pages: empty, text, picture, uploading, upload failed, a text page's size | The control matches the option kind, labels and descriptions are linked, constraints are conveyed, and an upload's progress and failure are announced |

Reorder is a grip, never a whole row: a mouse starts the browser's own HTML5 drag on it, and a finger or a pen starts the same sequence by hand through `ui/drag-handle.js` — `dragstart` on the `draggable` element, `dragover` on whatever the finger is over, and `drop` plus `dragend` where it lifts — so `crud.js`, `item-renderers.js` and the rows only ever see drag events. A grip carries `data-drag-handle` (its `touch-action: none` rule is in `styles/content.js`, which every shadow root rendering one composes) and the bridge scrolls a long list itself while the finger rests near its edge. A row body stays a scroll target, so only the grip drags.

### Surface-to-component map

| Surface | Components used |
|---|---|
| Shared titlebar | `icon`, `button`, `badge`, `popover` |
| Fleet | `deviceCard`, `deviceSlots`, `sortHandle`, `fleetSummary`, `fleetFacts`, `surface`, `deviceRow`, `eventList`, `scheduleCard`, `emptyState`, `badge` |
| Device rail | `deviceRail`, `statusDot` |
| Workspace header and preview | `segmented`, `button`, `previewStage`, `emptyState`, `popover` |
| Panel groups | `surface`, `panelRow`, `panelThumb`, `sortHandle`, `badge`, `emptyState` |
| Device details and panel manager | `deviceDetails`, `deviceDiagnostics`, `panelActions`, `panelSideCard`, the four sidebar elements, `surface`, `button`, `badge`, `choiceList` |
| Settings, panel editor and catalog sidebars | `modalSidebar`, `nspanel-device-settings`, `settingsTile`, `scheduleSection`, `gestureSection`, `nspanel-panel-editor`, `panelCatalog`, the form renderers, the item renderers, `panelThumb` |
| Notification centre | `notificationsView`, `popover`, `notificationItem`, `emptyState`, `button` |
| Confirmation dialog | `HauiDialog`, `nspanel-dialog-confirm`, `button`, `showToast` |
| Quick start dialog | `HauiDialog`, `nspanel-dialog-quick-start`, `button`, `emptyState`, `panelRoleMarker`, the form renderers, `ha-alert`, `nspanel-simulator-frame` |

## Tests

Tests protect decisions and observable behaviour, not how the markup or styles happen to be written; they run on Node's built-in runner with the vendored Lit bundle, and `happy-dom` supplies the DOM for tests only.

### Conventions

- Import `tests/frontend/support/browser.mjs` before any module that needs browser globals.
- Render through `support/render.mjs` and find controls with `support/queries.mjs` by role, accessible name, label or text.
- Take Home Assistant and panel fixtures from `support/hass.mjs`, `support/fixtures.mjs` and `tests/frontend/fake-host.mjs`.
- `tests/frontend/ui-primitives-preview.html` renders the shipped primitives in their enabled, open, dirty and empty variants for manual review. A new primitive also needs its demo in `tests/frontend/ui-primitives-preview.js` and a semantic assertion in `ui-primitives.test.mjs`.

### Local checks

| Command | Covers |
|---|---|
| `make test-frontend` (`node --test 'tests/frontend/*.test.mjs'`) | Every editor test |
| `make typecheck-frontend` (`npm run typecheck:frontend`) | The modules marked `// @ts-check` |
| `python scripts/check_frontend_styles.py` | The style rules of [The style guard](#the-style-guard) |

### When to add a test

| Change | Add a test? | Assert |
|---|---|---|
| Pure formatter, mapper or utility | Yes, one case per branch | Exact return values |
| Store action or selector | Yes | The state transition |
| API client method | Yes | Request shape and returned value |
| New UI primitive or composite | Yes | Semantics, accessible name, callback payload |
| View composition | Only its decision branches | Empty state, disabled action, chosen callback |
| Element lifecycle (dialog, workspace, shell) | Yes for the changed branches | Mount, interact, observed event, state or result |
| Simulator behaviour | Yes | Parsed display state or emitted ESP command |
| Styling, layout, colour or spacing | No | Review in the editor preview or the gallery |
| Copy or translation text | No | A translation mapping only when it is the subject |
| Behaviour-preserving refactor | No new test | Existing behaviour tests stay green without markup-driven edits |

### Assertion boundaries

Prefer return values, emitted events and store state; then real DOM roles, accessible names, text, control presence and meaning-carrying attributes (`aria-*`, `disabled`, `href`, `checked`). Use a functional state class such as `is-*` only when no semantic alternative exists. Do not assert CSS text, pixel geometry, inline style strings, Lit `TemplateResult.strings` or `values`, or private members, and never fabricate an element with `Object.create(prototype)`: dispatch real DOM events instead of reaching into template callbacks. One test covers one behaviour and one module; split a file around 300 lines or when it covers more than two modules, and tests never depend on run order or leave global state patched. Delete an assertion whose subject is presentation or an implementation detail, and when a rename only needs an assertion changed because markup or copy moved, remove it instead of re-pinning it.
