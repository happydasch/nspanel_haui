---
title: Themes
description: Choose and customise the display colours, icon palettes and panel backgrounds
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

Clock, ClockTwo and Weather have a **Background** picture. Only **Light Color** draws a light page;
every other picture is paired with the dark palette, so text and icons stay readable on it.

| Background | Name | Landscape | Portrait |
|------------|------|-----------|----------|
| **Dark Color** | `dark` | <img src="../../assets/backgrounds/landscape/dark.png" alt="Dark Color background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/dark.png" alt="Dark Color background, portrait" width="107" height="160"> |
| **Light Color** | `light` | <img src="../../assets/backgrounds/landscape/light.png" alt="Light Color background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/light.png" alt="Light Color background, portrait" width="107" height="160"> |
| **Modern** | `modern` | <img src="../../assets/backgrounds/landscape/system.png" alt="Modern background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/system.png" alt="Modern background, portrait" width="107" height="160"> |
| **Cool Glow** | `cool_glow` | <img src="../../assets/backgrounds/landscape/cool_glow.png" alt="Cool Glow background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/cool_glow.png" alt="Cool Glow background, portrait" width="107" height="160"> |
| **Warm Glow** | `warm_glow` | <img src="../../assets/backgrounds/landscape/warm_glow.png" alt="Warm Glow background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/warm_glow.png" alt="Warm Glow background, portrait" width="107" height="160"> |
| **Dusk** | `dusk` | <img src="../../assets/backgrounds/landscape/dusk.png" alt="Dusk background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/dusk.png" alt="Dusk background, portrait" width="107" height="160"> |
| **Dog 1** | `dog_1` | <img src="../../assets/backgrounds/landscape/dog_1.png" alt="Dog 1 background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/dog_1.png" alt="Dog 1 background, portrait" width="107" height="160"> |
| **Dog 2** | `dog_2` | <img src="../../assets/backgrounds/landscape/dog_2.png" alt="Dog 2 background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/dog_2.png" alt="Dog 2 background, portrait" width="107" height="160"> |
| **Cat** | `cat` | <img src="../../assets/backgrounds/landscape/cat.png" alt="Cat background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/cat.png" alt="Cat background, portrait" width="107" height="160"> |

### Seasonal scenes

**Seasonal** is the last entry of **Background** and names no picture of its own: it follows the
calendar and the sun, and each season is drawn twice, its scene by day and after dark the same scene
at night with the moon where the sun was. Each of the eight is drawn for the landscape screen and for
the portrait one, so a rotated panel shows the same scene composed for its own screen rather than a
crop of the other.

| Scene | Name | Landscape | Portrait |
|-------|------|-----------|----------|
| **Spring**, day | `spring` | <img src="../../assets/backgrounds/landscape/spring.png" alt="Spring day background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/spring.png" alt="Spring day background, portrait" width="107" height="160"> |
| **Spring**, night | `spring_night` | <img src="../../assets/backgrounds/landscape/spring_night.png" alt="Spring night background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/spring_night.png" alt="Spring night background, portrait" width="107" height="160"> |
| **Summer**, day | `summer` | <img src="../../assets/backgrounds/landscape/summer.png" alt="Summer day background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/summer.png" alt="Summer day background, portrait" width="107" height="160"> |
| **Summer**, night | `summer_night` | <img src="../../assets/backgrounds/landscape/summer_night.png" alt="Summer night background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/summer_night.png" alt="Summer night background, portrait" width="107" height="160"> |
| **Autumn**, day | `autumn` | <img src="../../assets/backgrounds/landscape/autumn.png" alt="Autumn day background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/autumn.png" alt="Autumn day background, portrait" width="107" height="160"> |
| **Autumn**, night | `autumn_night` | <img src="../../assets/backgrounds/landscape/autumn_night.png" alt="Autumn night background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/autumn_night.png" alt="Autumn night background, portrait" width="107" height="160"> |
| **Winter**, day | `winter` | <img src="../../assets/backgrounds/landscape/winter.png" alt="Winter day background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/winter.png" alt="Winter day background, portrait" width="107" height="160"> |
| **Winter**, night | `winter_night` | <img src="../../assets/backgrounds/landscape/winter_night.png" alt="Winter night background, landscape" width="240" height="160"> | <img src="../../assets/backgrounds/portrait/winter_night.png" alt="Winter night background, portrait" width="107" height="160"> |

Choosing **Seasonal** puts two selectors under **Background**:

| Selector | Values | Auto |
|----------|--------|------|
| **Season** | Auto, Spring, Summer, Autumn, Winter | The meteorological season of the month: March to May spring, June to August summer, September to November autumn, December to February winter. It follows the half of the world Home Assistant is set up in, so a panel south of the equator sees summer in January |
| **Day or night** | Auto, Day, Night | Day is the time between today's sunrise and sunset, which the hub calculates; where the sun does not cross the horizon, Home Assistant's `sun` entity decides |

A pinned selector keeps the other one on **Auto**, so **Season** *Winter* with **Day or night**
*Auto* draws winter's day scene until sunset and its night scene after dark. With both selectors on
**Auto** the panel draws itself again when the season or the sun changes the picture, so a clock left
on the wall turns to its night picture in the evening without a touch; pinning both leaves it on one
picture, which needs no redraw.

The two selectors only apply to **Seasonal** and are shown beside it: a background that names a
picture keeps the choice, so switching back and forth loses nothing. A **Template…** may render
`seasonal`, or one of the eight scenes by name (`spring_night`), which draws that picture.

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
