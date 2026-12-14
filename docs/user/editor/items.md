---
title: Items
description: The item fields, state-dependent values and internal items
---

# Items

An **item** is one thing a panel shows or acts on: a tile on a grid, a row on a row panel, the light
of a light panel. Select an item in the panel editor to edit it, or drag it to reorder.

**Entity picker** searches for an entity or chooses an internal item type. **Name**, **Icon** and
**Color** each take one value, one value per state, or a template. The rest sits under **Advanced**:
the value, the decimals, the state, the popup and the panel type's own item options, such as the grid's
tile colours. An invalid field is marked and **Save** stays disabled.

- **Entity items** show a Home Assistant entity, e.g. `light.kitchen`.
- **Internal items** have no entity: they show text, open a panel or call an action.

A panel whose items sit in fixed places — the grid's tiles, a row panel's rows, the clock's bottom
buttons, the shortcut row, the QR page's text places, the clock and weather pages' **Top line** and
**Date line**, the clock's **Small line** — lists every place at once. The places a panel does not use
yet are **Skip** entries, so
a place is filled in rather than added, and a place emptied with the bin stays empty instead of closing
up. A grid or row panel keeps its **Add Item** button: an item added past the last place starts the
next page.

## Fields

Empty fields use the entity's own values.

| Field | What it changes | Default |
|-------|-----------------|---------|
| **Entity** | The entity, or the type of an internal item | |
| **Name** | The name shown | The entity's name |
| **Value** | The value shown | The entity's state |
| **Decimals** (`precision`) | How many decimals the value is drawn with, `0` included | The entity's display precision in Home Assistant |
| **Icon** | The icon | The entity's icon |
| **Color** | The icon colour | A colour for the entity type and state |
| **State** | Which attribute counts as the state | The entity's state |
| **Popup** (`popup_key`) | The panel opened on tap | The popup for the entity type, if it has one |

A reading is rounded the way Home Assistant draws it: a sensor Home Assistant shows with one decimal
reads `25.3` on the panel for the state `25.25554847`, and a sensor without a display precision keeps
its state as it is. **Decimals** overrides that for one item — `25` with `0`, `25.26` with `2` — and it
rounds the item's **Value** override too. A value that is not a number (`on`, a date) is drawn as it is.

## Values that depend on the state

`name`, `value`, `icon` and `color` accept a fixed value (`Kitchen`, `mdi:lightbulb`), one value per
state (*Lights On* for `on`, *Lights Off* for `off`), or a template in Home Assistant syntax:

```jinja
{{ states('sensor.temperature') }} °C
```

The editor previews the result and shows `mdi:` names inside a template as icons. **One value** /
**Per state** switches the field: **Per state** turns it into rows of **State** and **Value**.
Suggestions include the current state, the usual states of that entity kind (`on`/`off`,
`home`/`not_home`, select options) and `unavailable`; **+ Add state** adds a row and the bin removes
one. A state without a row, or a row without a value, uses the default; the first row of a state
counts and a duplicate is marked and ignored. Switching back to **One value** keeps the value of the
entity's current state.

When the **State** is an attribute, the rows match that attribute's text value. The rows are stored as
a JSON object, e.g. `{"on": "Lights On", "off": "Lights Off"}`; typing such an object opens it as rows.

**Value** takes a number (`42`, `3.14`), text, one value per state or a template — a person can show
*At home* for `home` and *Away* for `not_home`. **Icon** is picked in the icon picker, or one per state
(`mdi:lightbulb` for `on`, `mdi:lightbulb-outline` for `off`); the [icons cheatsheet](../icons.md)
lists every icon.

### Color

Click the swatch to open the colour picker, choose a preset or recent colour, or type one:

| Format | Example |
|--------|---------|
| Hex | `#ff6600` |
| RGB | `[255, 102, 0]` |
| RGB565 number | `63488` |
| Template | `{{ ... }}` |

A typed RGB list or number is stored when you leave the field and then shown as its hex colour.

### State

By default the entity's state is used. To use an attribute instead, enter its name, e.g.
`brightness`, or a JSON path for a nested value: `["forecast", 0, "condition"]`.

## Internal items

Choose the type in the item's type selector, then enter its value.

| Type | What it does | Value |
|------|--------------|-------|
| `skip` | Leaves the place empty, and the items after it keep their places | |
| `text` | Shows text | The text |
| `navigate` | Opens another panel | The panel key |
| `action` | Calls a Home Assistant action | The action, e.g. `light.toggle` |

An `action` can pass data as a JSON object in **Action data** (the item's `service_data`), for example
`{"brightness": 255, "transition": 2}`. The keys are available as variables when the action is a
script.

## Override a default popup

Tapping an item opens the popup for its entity type:

| Entity type | Popup |
|-------------|-------|
| `light` | `popup_light` |
| `media_player` | `popup_media_player` |
| `vacuum` | `popup_vacuum` |
| `cover` | `popup_cover` |
| `fan` | `popup_fan` |
| `climate` | `popup_climate` |
| `alarm_control_panel` | `popup_alarm` |
| `camera` | `popup_camera` |

Other types run their normal action, such as toggle or press.

To open something else, enter a panel key in `popup_key`:

- **Another popup**, e.g. `popup_timer`; works for every item, including types without their own
  popup.
- **Your own panel**, e.g. a cover panel outside navigation. It opens for the item's entity, on top of
  the current panel; see [stacked panels](panels.md#stacked-panels-and-popups).

To change the popup for *all* items of a type, change the popup itself in
[system panel overrides](panels.md#system-panel-overrides).
