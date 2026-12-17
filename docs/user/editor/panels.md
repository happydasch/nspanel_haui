---
title: Panels
description: Add, edit and arrange panels, popups and navigation
---

# Panels

A panel is one screen on the display. Add and edit panels in the **Panels** view: **Add panel** for a
new one, or select a panel to edit it. What each type shows is in the
[panel types](../panels/README.md).

## Panel list

The view groups the panels in three lists: **Navigation** (reached by swiping or with the header
buttons), **Hidden** (opened from another panel) and **Popups** (built-in popups changed on this
device). Each row shows a picture of the panel with the current entity states; markers show the home
panel and the idle panels. Search by title, key or type, and select a row to see its role buttons and
**Edit**, **Duplicate**, **Move to…** and **Delete**.

- **Set up this device** — a device without panels offers a preset; see the
  [Quick Start](../get-started.md#3-add-your-first-panel).
- **Add panel** — opens the catalog with **Backgrounds**, **Entities**, **Grouping** and **Tools**,
  each type with a preview. Below them, **Extend a popup** edits a built-in popup and **Copy an
  existing panel** starts from panel of any device, under a free key.
- **Duplicate**, **Move to…**, **Delete** sit in the row's **More** menu. A moved panel goes to the
  end of the target's list and keeps its key unless that key is taken; a message then names the new
  key. The source's home and idle assignments drop it, while gestures and items that name its key keep
  it. Extended popups stay with the source device.
- **Reorder** a row by its grip, also between Navigation and Hidden.

A panel whose saved options do not fit its type shows **Check settings**. The fixed panels
**System**, **Blank**, **Settings** and **About** cannot be changed and are not listed.

=== "Light"

    <img src="../../assets/readme/editor-panels-light.png" alt="Panel list in the light theme with navigation, hidden and popup groups and a preview of each panel" width="800" height="500">

=== "Dark"

    <img src="../../assets/readme/editor-panels-dark.png" alt="Panel list in the dark theme with navigation, hidden and popup groups and a preview of each panel" width="800" height="500">

## The panel editor

Selecting a panel opens its editor in a sidebar.

| Field | What it does |
|-------|--------------|
| **Type** | The panel type, e.g. `clock`, `grid` or `light`. Set when the panel is added and cannot be changed; delete and re-add it instead. |
| **Title** | Header text. A title too long for the header is cut and ends in `..`. |
| **Key** | Unique name of the panel on this device, used by items, gestures and actions. |
| **Show in navigation** | On (default): reached by swiping and header buttons. Off: opened stacked on another panel. |
| **Panel pin** | A numeric PIN the panel asks for before it opens. |
| **Close automatically after (seconds)** | Closes the panel and goes back after this many seconds without a touch; the countdown starts again with every tap. `0` (default) keeps it open. |
| **Long press to go back** | Clock, ClockTwo and Weather only: hold anywhere for about a second to go back. Default: off. |
| **Color theme** | Colours for this panel only; empty follows the device theme. |

**Title** is the header text. A panel that controls a single entity, such as a light or cover panel,
shows the entity's name while its title is empty; on any other panel an empty title shows the panel
type's name, e.g. *Grid*. Of the standard fields, only **Type** and **Title** sit above the **Advanced**
section; between them the **Configuration** section holds the options of the panel type. Every section
starts folded, and one opens by itself when a field inside it is the reason **Save** is disabled. A
field that only applies to one choice of another option is on the form beside that choice — the
**Season** and **Day or night** selectors sit under a **Seasonal** **Background** only — and a value it
holds is kept while the field is hidden.

- **Preview** follows every unsaved change; **Items** lists the panel's items with their count and
  lets you edit or reorder them.
- **Errors** mark an invalid field and keep **Save** disabled: a duplicate key, a wrong entity type, a
  missing entity, a value out of range, too many items, an invalid choice or an unreadable colour. An
  entity Home Assistant does not know right now is only a warning.
- **Width** — drag the left edge of a sidebar; double-click it to restore the default.

## Opening a panel

Navigation panels are reached by swiping or with the header buttons. Any panel can also be opened by
its key from a `navigate` item ([internal items](items.md#internal-items)), an item's `popup_key`
([override a default popup](items.md#override-a-default-popup)), a gesture
([gestures](device.md#gestures)) or the [`nspanel_haui.open_panel`](../actions.md#nspanel_hauiopen_panel)
action.

## Stacked panels and popups

A panel with **Show in navigation** off opens *on top of* the current panel; closing it returns to
where you came from. Any panel type can be used this way, which suits detail views and sub-pages.

The built-in popups open the same way: the entity popups (`popup_light`, `popup_media_player`,
`popup_vacuum`, `popup_climate`, `popup_cover`, `popup_fan`, `popup_timer`, `popup_alarm`,
`popup_camera`), `popup_notify`, `popup_select` and `popup_unlock`, plus Settings and About.

### Header buttons

The header buttons are set automatically:

| Panel | Left | Second left | Right |
|-------|------|-------------|-------|
| Navigation panel | Previous panel | Home | Next panel |
| Stacked panel or popup | Up | Home | Close |

**Up** and **Close** return to the panel you came from. **Home** appears only when **Show home
button** is on, and never on the home panel itself — with **Show idle button** on, the home panel
shows the idle button in its place. The second button on the right shows the next-page button on a
grid or row with several pages, the unlock button on a locked panel, or otherwise the notifications
button while **Show notifications button** is on. With the right side of the header full, the
notifications button borrows the idle button's slot while a notification is waiting and gives it back
when the queue is empty.

### Locked panels

A panel with a **Panel pin** opens the unlock popup first. That popup carries the header of the panel
it protects — previous, home and next in front of a navigation panel; up, home and close in front of a
stacked one — so you can move on without unlocking. Closing it never opens the locked panel, and in
front of a locked navigation panel closing goes to the home panel.

## System panel overrides

You can change the built-in **popups**, not the other built-in panels. Choose **Add panel → Extend a
popup** and select the popup; saving stores your version for this device and lists it under
**Popups**, and **Reset to default** in its row menu removes it.

- **Entity popups** offer everything their panel type offers. The entity still comes from the item
  that opens the popup.
- **Notify**, **Select** and **Unlock** keep their own few options and nothing that would get in the
  way, such as a PIN field or an auto-close: **Title**, **Color theme**, and for the notify popup its
  **Icon color** and **Picture quality**. That quality is the density and rate a notification sent with
  a `camera` is drawn at (default **Medium**), and a notification may name its own with
  `camera_quality` ([notifications](../actions.md#pictures-in-a-notification)).

A changed popup keeps the built-in value for everything you leave unset. Its key and **Show in
navigation** cannot be changed; it stays a popup.

## Home and idle panels

Home and idle are device settings, not panel settings: set them in **Device Settings → Home & idle**
or with the **Home panel** and **Idle panel** role buttons in the **Panels** detail card. A popup has
no roles.

Both roles resolve against the panels the device has: a missing panel counts as unset, the idle list
drops it and home falls back to the first navigation panel. Deleting or moving a panel also removes
its key from those settings, and a stale key from a restored backup is shown as `Unknown key "…"` and
can be removed there. In the list, the home panel carries a home marker, and the first idle panel a
solid idle marker with the rest numbered in cycle order.
