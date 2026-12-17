---
title: Themes
description: Choose and customise the display colours and icon palettes
---

# Themes

A theme defines a panel's semantic colours and the weather, alarm and climate icon palettes.
Predefined themes: **Dark**, **Light**, **White**, **Black**, **Midnight**, **Ocean**, **Forest**,
**Sunset**, **Violet** and **Sky**. **Light**, **White** and **Sky** draw a light page, the others a
dark one.

## Choose and edit

The **Theme** field in **Device Settings → General** selects the device theme, and the **Themes** tool
above the **Connection** and **Diagnostics** cards carries the selected theme's own background colour.
It opens the Theme sidebar, where the selected theme
and the shared library are edited; **Apply** saves the selection and colour changes, **Cancel**
discards them.

The picker shows every theme as a tile with a miniature panel in its colours, under **Predefined
themes** and **Custom themes**. **New**, **Export** and **Import** sit below; **Duplicate**,
**Rename** and **Delete** appear for a custom theme. Editing a built-in theme creates a custom copy.
**Export** downloads the selected theme including its current edited colours and icon palettes;
**Import** adds themes from a JSON file. Custom themes are shared by all devices under the same hub
entry, and each device selects its own.

A panel can choose its own **Color theme** in the editor's **Advanced** section; empty follows the
device theme. It applies to the panel, its items and icons, including an editable popup when opened
over another panel. Item and panel colour fields are explicit overrides and take precedence.

## Colour editing

**Theme colors** edits the selected theme's semantic colours. **Reset theme** restores its complete
saved palette, including icon colours; **Revert to theme color** on a row restores only that value.
Applying a theme leaves item and panel colours untouched. A theme reaches every solid page:
backgrounds, header, controls, texts and icons repaint from it, so a light theme never shows the dark
theme's white text.

## Icon colours

A theme carries weather, alarm and climate icon colours for both a dark and a light background, and
its own page brightness selects the palette — there is no separate setting. The Theme sidebar's **Icon
colors** section shows the palette the theme uses.

Clock, ClockTwo and Weather are the exception: their background is a firmware picture, so they use the
built-in colours matching that picture regardless of the selected theme. See below.

## Background pages

Clock, ClockTwo and Weather have a **Background** picture. Each picture belongs to a dark or a light
palette so text and icons stay readable.

| Background | Name | Palette |
|------------|------|---------|
| Dark Color | `dark` | Dark |
| Light Color | `light` | Light |
| Modern, Cool Glow, Warm Glow, Dusk | `modern`, `cool_glow`, `warm_glow`, `dusk` | Dark |
| Spring / Spring Night | `spring`, `spring_night` | Dark |
| Summer / Summer Night | `summer`, `summer_night` | Dark |
| Autumn / Autumn Night | `autumn`, `autumn_night` | Dark |
| Winter / Winter Night | `winter`, `winter_night` | Dark |
| Seasonal | `seasonal` | Dark |
| Dog 1, Dog 2, Cat | `dog_1`, `dog_2`, `cat` | Dark |

Each season is drawn twice: **Spring**, **Summer**, **Autumn** and **Winter** show their scene by
day, and the night picture of the same row shows it after dark, with the moon where the day scene has
the sun. Each of the eight is drawn for the landscape screen and for the portrait one, so a rotated
panel shows the same scene composed for its own screen rather than a crop of the other.

**Seasonal** chooses among those eight by itself: the season the panel is in decides the row and the
sun decides the scene, the day picture from sunrise to sunset and the night picture after dark. The
seasons are the meteorological ones — March to May spring, June to August summer, September to
November autumn, December to February winter — and they follow the half of the world Home Assistant is
set up in, so a panel south of the equator sees summer in January. The panel draws itself again when
the scene changes, so a clock left on the wall turns to its night picture in the evening without a
touch.

**Dark Color** and **Light Color** are the display's plain fills: `#1b1b1b` and `#f5f5f0`. The
picture is part of the display firmware, not a theme colour, so these panels use the built-in colours
for that picture — the dark theme's on dark pictures, the light theme's on **Light Color** — whatever
theme the device uses. Anything that is not one of these names falls back to the plain fill matching
the device theme.

For a changing background, choose **Template…** and enter a template that renders one of the names; it
is evaluated when the panel opens:

```jinja
{{ 'dark' if is_state('sun.sun', 'below_horizon') else 'light' }}
```

See [Display color behavior](../../develop/design.md#themes-and-colors).

=== "Light"

    <img src="../../assets/readme/editor-theme-light.png" alt="Theme editor in the light theme with the palette preview, the predefined theme tiles and the colour sections" width="800" height="500">

=== "Dark"

    <img src="../../assets/readme/editor-theme-dark.png" alt="Theme editor in the dark theme with the palette preview, the predefined theme tiles and the colour sections" width="800" height="500">
