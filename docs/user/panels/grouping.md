---
title: Grouping Panels
description: Grid and Row — several entities on one panel
---

# Grouping Panels

Panels that show and control several entities at once. Add the entities you want as **items**; for
each one you can change the name, icon and colour, see [Items](../editor/items.md).

## Grid

<img src="../../assets/screens/landscape/grid.png" alt="grid panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/grid.png" alt="grid panel, portrait" width="142" height="213">

Large tiles, six per page, each with a name and an icon whose colour follows the entity's state. A good
first panel for lights, switches, sensors and scenes.

### Colors

The tiles use the colours of the selected theme: an off tile stays flat on the page and an on tile
lifts off it in the theme's on colour. Each item can set its own tile colours in the **Advanced**
section of its editor:

| Field | Colors |
|-------|--------|
| **Text color** | the tile's text and icon |
| **Background color** | the tile's background |
| **Pressed text color**, **Pressed background color** | the text and background while the tile is pressed |
| **Power button color** | the power button while the item is on, the theme's on colour by default |
| **Show power button** | shows a power button that turns the item on or off; a domain without on or off — a scene, script, button, lock, vacuum or input select — runs that domain's own action instead |

Set only the colours you want to change; the others keep following the theme. Like the item's own
**Color**, which changes the icon only, each tile colour can be one colour or one colour per state, see
[values that depend on the state](../editor/items.md#values-that-depend-on-the-state). Clear a field to
follow the theme again.

### How it behaves

- **Tapping a tile** opens the popup for the entity, for example the light popup for a light. Entities
  without a popup are toggled or pressed.
- **Confirm action** on an item, in the **Advanced** section of its editor, makes the tile ask first:
  its own toggle, press or action opens a question with the item's name, **Cancel** and **Confirm**,
  and nothing happens until you confirm. A question nobody answers closes itself after 15 seconds
  without a tap and changes nothing either. A notification that arrives meanwhile waits until the
  question is answered or has closed, so it never takes the question away. A tile's power button asks
  the same way. A tile that opens a popup or navigates to a panel never asks. Off by default.
- **More than 6 items:** a next-page button appears in the header. The panel remembers the page you
  were on and opens it again next time.
- A name that is too long for its tile is cut and ends in `..`.

## Row

<img src="../../assets/screens/landscape/row.png" alt="row panel, landscape" width="300" height="213"> <img src="../../assets/screens/portrait/row.png" alt="row panel, portrait" width="142" height="213">

Rows, five per page, each with an icon, a name and a control that fits the entity. A good choice for
simple switches, sensors and quick actions.

| Entity type | Control |
|-------------|---------|
| `cover` | Open, stop and close buttons. Stop is only active while the cover moves. |
| `number`, `input_number` | A slider. Releasing it sets the value. |
| `switch`, `input_boolean`, `automation`, `light` | A toggle |
| `button`, `input_button`, `scene`, `script`, `lock`, `vacuum` | A button |
| Everything else, including `timer` | The value as text |

- **More than 5 items:** a next-page button appears in the header, and the panel remembers the page
  you were on.
- A name or value that is too long is cut and ends in `..`. While a `number` entity is unavailable, its
  state is shown next to the slider instead of a value.
- With the device setting [stale data threshold](../editor/device.md#advanced), a value that has not
  updated for a while is dimmed and ends in `…`.
