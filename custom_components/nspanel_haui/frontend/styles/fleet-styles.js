import { css } from '../lit-import.js';

export const fleetStyles = css`
  .haui-toolbar-brand { display: flex; align-items: baseline; gap: 12px; min-width: 0; flex: 1; }
  .haui-toolbar-brand .haui-toolbar-title { flex-grow: 0; }
  @container haui-editor (max-width: 600px) { .haui-toolbar-context { display: none; } }
  .haui-toolbar-context { color: var(--secondary-text-color); font-size: var(--haui-text-body); font-weight: 500; }
  .haui-dashboard-content {
    width: calc(100% - 56px);
    max-width: var(--haui-content-max-width);
    margin: 0 auto;
    padding: 28px 0 32px;
    box-sizing: border-box;
    flex: 1 0 auto;
    color: var(--primary-text-color);
  }
  /* Section headers: one quiet rank for both cards, with the count as a badge. The badge sits on
     the title's baseline, not centred on the title and subtitle together. */
  .haui-section-heading.haui-surface-heading { justify-content: flex-start; align-items: baseline; gap: 8px; padding: 0; border: 0; }
  .haui-section-heading h2 { margin: 0; }
  .haui-event-list > header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 16px;
    padding: 12px 12px;
    border-bottom: 1px solid var(--divider-color);
  }
  /* Long log lists shrink into their scroll area, never into the heading. The first line carries the
     title with its count and the window it covers, the way the inventory card heads its own; the
     line under it names the device the timeline is scoped to; the quiet actions sit in the footer
     under the timeline. The header is as tall as the summary band beside it, whichever of the two
     carries less. */
  .haui-event-list > header { flex-wrap: wrap; flex-shrink: 0; align-content: center; box-sizing: border-box; min-height: var(--fleet-band-height); row-gap: var(--haui-space-1); }
  .haui-event-list > header > .haui-surface-heading { min-width: 0; flex: 1 1 100%; align-items: baseline; }
  /* Neither line wraps: the title gives way to its count and to the window, and the scope takes
     what its own line leaves, each ellipsizing instead of pushing the other out of the card. */
  .haui-event-list > header h2,
  .haui-event-list > header .haui-event-window { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  /* The scope line: the name fills the line under the title, ellipsizing when it is long. The whole
     fleet reads quieter than a device name, since it is the list's scope and not one of its
     devices. */
  .haui-event-list > header .haui-event-bar { display: flex; min-width: 0; flex: 1 1 100%; align-items: baseline; gap: var(--haui-space-2); line-height: var(--haui-line-height-tight); }
  .haui-event-list > header .haui-event-scope { min-width: 0; flex: 1 1 0; overflow: hidden; color: var(--primary-text-color); font-size: var(--haui-text-caption); text-overflow: ellipsis; white-space: nowrap; }
  .haui-event-list > header .haui-event-scope.is-all { color: var(--secondary-text-color); }
  .haui-event-list > header .haui-event-window { flex: 0 1 auto; min-width: 0; color: var(--secondary-text-color); font-size: var(--haui-text-caption); }
  .haui-device-inventory h2,
  .haui-event-list h2 {
    margin: 0;
    font-size: var(--haui-text-body);
    font-weight: 500;
    line-height: var(--haui-line-height-tight);
  }
  .haui-device-card, .haui-discovered, .haui-device-inventory, .haui-event-list, .haui-schedule-card {
    box-sizing: border-box;
    border: var(--haui-card-border);
    border-radius: var(--haui-card-radius);
    background: var(--haui-card-background);
    box-shadow: var(--haui-card-shadow);
  }
  /* A card's header and footer sit on the band, a step above the sticky column heads, which keep a
     paler half of that band so the table's head stays in the same family, and above the rows: the
     card reads title band, column heads, rows instead of one flat ground, and the title no longer
     floats in the same colour as the table it heads. The footers that close the two cards take the
     same band, so each card ends where it began. */
  .haui-inventory-overview,
  .haui-inventory-footer,
  .haui-event-list > header,
  .haui-event-list > footer,
  .haui-schedule-head,
  .haui-schedule-footer,
  .haui-discovered > header { background: var(--haui-surface-band); }
  .haui-fleet-carousel {
    display: grid; grid-auto-flow: column; grid-auto-columns: minmax(280px, 320px);
    gap: 16px; overflow-x: auto; padding: 4px 4px 16px;
    scroll-snap-type: x mandatory; scrollbar-width: thin;
  }
  .haui-fleet-carousel-wrap { position: relative; }
  /* An edge fades while the row has more real cards beyond it, so the card it stops on at either
     end is never faded; a row that fits keeps no fade and leaves its ghost outlines to their own
     mask. The mask leaves whatever theme surface is behind the row visible, and its second layer
     keeps the bottom padding, where the scrollbar runs, opaque. */
  .haui-fleet-carousel.is-clipped-start { --carousel-fade-start: transparent; }
  .haui-fleet-carousel.has-right-fade { --carousel-fade-end: transparent; }
  .haui-fleet-carousel.is-clipped-start,
  .haui-fleet-carousel.has-right-fade {
    mask:
      linear-gradient(to right, var(--carousel-fade-start, #000), #000 40px, #000 calc(100% - 40px), var(--carousel-fade-end, #000)) top / 100% calc(100% - 16px) no-repeat,
      linear-gradient(#000, #000) bottom / 100% 16px no-repeat;
  }
  /* Centred on the preview of a 280px card: the row only scrolls once its cards have shrunk to that width. */
  .haui-carousel-arrow { position: absolute; z-index: 1; top: 90px; display: grid; place-items: center; width: 34px; height: 34px; border: 1px solid var(--divider-color); border-radius: var(--haui-radius-round); color: var(--primary-text-color); background: var(--card-background-color); box-shadow: var(--haui-shadow-card); --mdc-icon-size: 18px; line-height: 1; cursor: pointer; transition: opacity 150ms ease; }
  .haui-carousel-arrow.is-left { left: -4px; }
  .haui-carousel-arrow.is-right { right: -4px; }
  /* The scroll extents keep the first and the last card at their edge; every card between them snaps
     to the centre. A card clips its contents, so the preview's corners are the card's own. */
  .haui-device-card { scroll-snap-align: center; display: flex; flex-direction: column; min-width: 0; overflow: hidden; }
  /* The selected device: a primary ring, its border plus one outer shadow — the positioned cover
     would paint over an inset outline — which replaces the card's shadow. */
  .haui-device-card.is-selected { border-color: var(--primary-color); box-shadow: 0 0 0 1px var(--primary-color); }
  .haui-device-card.is-dragging, .haui-device-row.is-dragging { opacity: .5; }
  .haui-device-card.is-drop-target, .haui-device-row.is-drop-target { outline: 2px dashed var(--primary-color); outline-offset: -2px; }
  /* The card's top is the panel's own preview: no bezel and no pad around the screen, which fills the
     card's width and is clipped by the card's corners. The cover sits on the muted surface, so the
     room a narrower screen leaves reads as the area around the panel and not as part of the strip
     under it. */
  .haui-device-card-cover { position: relative; background: var(--haui-surface-soft); }
  .haui-device-card-select { display: block; width: 100%; border: 0; padding: 0; background: transparent; cursor: pointer; }
  /* Until the first render: the screen's shape in the display's own colour. */
  .haui-device-card-bezel { display: block; aspect-ratio: 450 / 320; background: var(--haui-bezel); }
  /* A device without panels: its screen's shape, saying what it is missing. The card's cover button
     is the only control, so the placeholder carries no second target of its own. */
  .haui-device-card-setup {
    display: flex;
    box-sizing: border-box;
    align-items: center;
    justify-content: center;
    flex-direction: column;
    gap: 8px;
    aspect-ratio: 450 / 320;
    padding: 16px;
    background: var(--haui-bezel);
    color: #fff;
    text-align: center;
  }
  .haui-device-card-setup-icon { --mdc-icon-size: 20px; }
  .haui-device-card-setup-title { font-size: var(--haui-text-subtitle); font-weight: 500; }
  /* A portrait screen keeps its own shape, centred, and fills the cover's height: the cover is as
     tall as a landscape screen on the same card width, so a row mixing both shapes keeps one card
     height and a portrait preview no longer sits in empty space. */
  .haui-device-card.is-portrait .haui-device-card-select { display: flex; justify-content: center; aspect-ratio: 450 / 320; }
  .haui-device-card.is-portrait .haui-device-card-select > * { width: auto; max-width: 100%; aspect-ratio: 320 / 480; }
  /* The overlays float on the preview; the strip under it is the card's bottom, level in every card
     of the row however tall its preview is. */
  /* The overlay takes the shared badge (device-card.js adds it); only its place over the preview is
     the card's own. */
  .haui-device-update-badge { position: absolute; right: 12px; bottom: 12px; }
  .haui-device-sort { position: absolute; top: 12px; left: 12px; transition: opacity 150ms ease; }
  .haui-device-card-info { display: flex; box-sizing: border-box; min-width: 0; align-items: center; gap: 8px; margin-top: auto; padding: 8px 12px 12px; }
  button.haui-device-card-info { width: 100%; border: 0; color: inherit; background: transparent; font: inherit; text-align: start; cursor: pointer; }
  .haui-device-card-name { overflow: hidden; min-width: 0; text-overflow: ellipsis; white-space: nowrap; }
  /* Decorative outlines are a clipped overlay, never carousel children: they cannot change real
     card sizing, scroll extents, snapping or the edge fades. */
  .haui-device-slots {
    position: absolute;
    inset: 0;
    overflow: hidden;
    pointer-events: none;
  }
  .haui-device-slots.has-right-fade {
    mask: linear-gradient(to right, #000 calc(100% - 40px), transparent);
  }
  .haui-device-slot-card {
    position: absolute;
    top: var(--haui-device-slots-top);
    left: var(--haui-device-slot-left);
    width: var(--haui-device-slot-width);
    height: var(--haui-device-slot-height);
    box-sizing: border-box;
    border: 2px dashed var(--divider-color);
    border-radius: var(--haui-card-radius);
    background: transparent;
    box-shadow: none;
  }
  .haui-device-menu { min-width: 220px; }
  /* A failure above the inventory is a banner, not a line of text: the ground is tinted red and the
     glyph repeats what it says, so the colour is never the only cue. */
  .haui-fleet-notice {
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 8px 0 0;
    padding: 12px 16px;
    border-radius: var(--haui-radius-control);
    background: var(--haui-bad-soft);
    color: var(--haui-bad-text);
    font-size: var(--haui-text-label);
    line-height: var(--haui-line-height-copy);
  }
  .haui-fleet-notice ha-icon { flex: 0 0 auto; --mdc-icon-size: 18px; }
  .haui-discovered { margin-top: 8px; overflow: hidden; }
  .haui-discovered > header { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 12px 16px; border-bottom: 1px solid var(--divider-color); }
  .haui-discovered h2 { margin: 0; font-size: var(--haui-text-body); font-weight: 500; }
  .haui-discovered header p { margin: 4px 0 0; color: var(--secondary-text-color); font-size: var(--haui-text-label); }
  .haui-discovered ul { margin: 0; padding: 0; list-style: none; }
  .haui-discovered li { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 58px; padding: 0 16px; border-top: 1px solid var(--divider-color); }
  .haui-discovered li:first-child { border-top: 0; }
  .haui-discovered li > div { display: flex; min-width: 0; flex-direction: column; }
  .haui-discovered li > div > span { color: var(--secondary-text-color); font-family: var(--haui-mono); font-size: var(--haui-text-caption); }
  .haui-discovered li .haui-button { min-height: 34px; }
  .haui-device-card-name, .haui-device-row-name { border: 0; padding: 0; color: var(--primary-text-color); background: transparent; font: inherit; font-weight: 500; text-align: start; cursor: pointer; }
  /* The name a card or a row is listed by takes the subtitle step, above the facts beside it and
     below a real title; the reset above is shared, so this follows it rather than joining it. */
  .haui-device-card-name, .haui-device-row-name { font-size: var(--haui-text-subtitle); }
  .haui-carousel-arrow:disabled { opacity: 0; pointer-events: none; }
  /* A mouse shows the arrows and the grip on hover or focus; a touch screen keeps them
     shown, since a tap cannot hover and a hidden control would still take the tap. */
  @media (hover: hover) {
    .haui-carousel-arrow, .haui-device-sort { opacity: 0; }
    .haui-fleet-carousel-wrap:hover .haui-carousel-arrow:not(:disabled),
    .haui-fleet-carousel-wrap:focus-within .haui-carousel-arrow:not(:disabled),
    .haui-device-card:hover .haui-device-sort, .haui-device-card:focus-within .haui-device-sort { opacity: 1; }
  }
  .haui-fleet-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.65fr) minmax(280px, .85fr);
    gap: 16px;
    margin-top: 8px;
  }
  /* Fleet's schedule, under the inventory and the log card: the fleet's day as one rail per device,
     so a panel that never goes dark or starts an hour late stands out against its neighbours. The
     rail is decorative; each row carries the same windows as text for a screen reader. */
  .haui-schedule-card { margin-top: 16px; overflow: hidden; --schedule-action: 30px; }
  /* The title band carries the card's heading, the count of panels inside a window, and the fleet's
     next boundary at the band's end; on a card too narrow for the sentence it drops to a second line
     under the title, left-aligned, where it can run the band's width. */
  .haui-schedule-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; padding: 12px 16px; border-bottom: 1px solid var(--divider-color); }
  .haui-schedule-heading { min-width: 0; flex: 1 1 auto; }
  .haui-schedule-rows { display: grid; margin: 0; padding: 8px 0; list-style: none; }
  /* The hours above the rails, on the same columns — the row's closing control included, so the
     scale ends where the rails do — so a window's place in the day is readable. */
  .haui-schedule-ticks { display: grid; grid-template-columns: minmax(120px, 180px) minmax(0, 1fr) var(--schedule-action); gap: 12px; padding: 8px 16px 0; }
  .haui-schedule-scale { display: flex; justify-content: space-between; color: var(--secondary-text-color); font-size: var(--haui-text-badge); }
  .haui-schedule-row { display: grid; grid-template-columns: minmax(120px, 180px) minmax(0, 1fr) var(--schedule-action); align-items: center; gap: 12px; padding: 4px 16px; }
  /* The row's edit control: the settings the entries live in, one step in from the rail's end. */
  .haui-schedule-edit { width: 30px; height: 30px; color: var(--secondary-text-color); --mdc-icon-size: 17px; }
  .haui-schedule-who { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .haui-schedule-name { overflow: hidden; font-size: var(--haui-text-label); font-weight: 500; text-overflow: ellipsis; white-space: nowrap; }
  .haui-schedule-row.is-unknown .haui-schedule-name { color: var(--secondary-text-color); font-weight: 400; }
  /* The day: a dashed ground is "the device settings", so a panel that is never dark reads as one. */
  .haui-schedule-track {
    position: relative;
    height: 22px;
    overflow: hidden;
    border-radius: var(--haui-radius-control);
    background: repeating-linear-gradient(135deg, transparent 0 5px, var(--haui-surface-soft) 5px 10px);
    box-shadow: inset 0 0 0 1px var(--divider-color);
  }
  /* A block is square at both ends: two windows that meet share one straight edge, so a boundary
     reads where the row's summary says it falls, and the track's own radius clips the day's ends. */
  .haui-schedule-block {
    position: absolute;
    inset: 0 auto 0 var(--from);
    display: flex;
    align-items: center;
    gap: 4px;
    box-sizing: border-box;
    width: var(--to);
    overflow: hidden;
    padding: 0 8px;
  }
  .haui-schedule-block.is-off { color: var(--haui-schedule-off-ink); background: var(--haui-schedule-off); }
  .haui-schedule-block.is-dim { color: var(--haui-warn-text); background: var(--haui-schedule-dim); }
  .haui-schedule-block.is-lit { color: var(--haui-good-text); background: var(--haui-schedule-lit); }
  .haui-schedule-block.is-silent { color: var(--secondary-text-color); outline: 1px dashed var(--haui-border-strong); outline-offset: -2px; }
  /* A window whose stored entry is not in hand: outlined, never tinted, since what it does is unknown. */
  .haui-schedule-block.is-unknown { color: var(--secondary-text-color); outline: 1px dashed var(--divider-color); outline-offset: -2px; }
  /* The off glyph sits inside the band, so it takes the badge's size: the 24px of a control filled
     the 22px rail and was clipped at both edges. */
  .haui-schedule-block ha-icon { flex: 0 0 auto; --mdc-icon-size: 14px; }
  .haui-schedule-block-label { overflow: hidden; font-size: var(--haui-text-badge); font-weight: 400; text-overflow: ellipsis; white-space: nowrap; }
  .haui-schedule-sun { position: absolute; top: 2px; left: var(--at); display: inline-flex; margin-left: -4px; color: var(--haui-warn-text); --mdc-icon-size: 12px; }
  .haui-schedule-now { position: absolute; inset: 0 auto 0 var(--at); width: 2px; background: var(--primary-color); }
  .haui-schedule-now::before { content: ''; position: absolute; top: 0; left: -3px; width: 8px; height: 8px; border-radius: var(--haui-radius-round); background: var(--primary-color); }
  .haui-schedule-now.is-idle { background: var(--disabled-text-color); }
  .haui-schedule-now.is-idle::before { background: var(--disabled-text-color); }
  .haui-schedule-note { position: absolute; inset: 0; display: flex; align-items: center; padding: 0 8px; color: var(--secondary-text-color); font-size: var(--haui-text-badge); }
  .haui-schedule-footer { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; padding: 8px 16px; border-top: 1px solid var(--divider-color); }
  .haui-schedule-legend { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 0; padding: 0; list-style: none; color: var(--secondary-text-color); font-size: var(--haui-text-caption); }
  .haui-schedule-legend li { display: inline-flex; align-items: center; gap: 8px; }
  .haui-schedule-legend ha-icon { --mdc-icon-size: 14px; }
  .haui-schedule-swatch { width: 10px; height: 10px; border-radius: var(--haui-radius-round); box-shadow: inset 0 0 0 1px var(--haui-surface-strong); }
  .haui-schedule-swatch.is-off { background: var(--haui-schedule-off); }
  .haui-schedule-swatch.is-dim { background: var(--haui-schedule-dim); }
  .haui-schedule-swatch.is-lit { background: var(--haui-schedule-lit); }
  .haui-schedule-swatch.is-silent { outline: 1px dashed var(--haui-border-strong); outline-offset: -1px; }
  .haui-schedule-swatch.is-none { background: var(--haui-surface-soft); box-shadow: inset 0 0 0 1px var(--divider-color); }
  /* The next boundary: at the band's end beside the title on a wide card, under the title on a
     narrow one, where the sentence can run the band's width instead of a squeezed column. */
  .haui-schedule-next { min-width: 0; flex: 1 1 100%; margin: 0; color: var(--secondary-text-color); font-size: var(--haui-text-caption); }
  @container haui-editor (min-width: 981px) {
    .haui-schedule-head { flex-wrap: nowrap; }
    /* The title keeps its width, so a long list of names cannot squeeze it into a wrapped column. */
    .haui-schedule-heading { flex: 0 0 auto; }
    .haui-schedule-next { flex: 1 1 0; margin-inline-start: auto; text-align: end; }
  }
  @container haui-editor (max-width: 720px) {
    .haui-schedule-row { grid-template-columns: minmax(0, 1fr) var(--schedule-action); gap: 4px; padding: 8px 12px; }
    /* Stacked, the rail takes the row's full width under the name and its edit control. */
    .haui-schedule-track { grid-column: 1 / -1; }
    .haui-schedule-edit { grid-area: 1 / 2; align-self: center; }
    .haui-schedule-head, .haui-schedule-footer { padding: 8px 12px; }
    /* Stacked, the scale spans the whole card instead of the rail's column. */
    .haui-schedule-ticks { grid-template-columns: minmax(0, 1fr); padding: 8px 12px 0; }
    .haui-schedule-ticks > span { display: none; }
  }

  /* The summary strip is the inventory's header, and it is as tall as the Latest events header
     beside it — that one carries the title line, the scope line under it and its padding, plus the
     hairline over the timeline — so the first row under either card starts level. The 36px are the
     strip's own 20px/16px padding. */
  .haui-inventory-overview {
    display: grid;
    align-content: center;
    box-sizing: border-box;
    min-height: var(--fleet-band-height);
    padding: 20px 28px 16px;
  }
  /* The figures that need acting on close the card under the table, so the header keeps the fleet's
     health and the numbers a user works from stay at hand however many devices there are. They line
     up at the strip's end, the way the events footer's actions close the card beside it. */
  .haui-inventory-footer { display: flex; flex: 0 0 auto; align-items: center; justify-content: flex-end; padding: 12px 20px; border-top: 1px solid var(--divider-color); }
  /* On a phone the title line gives way — it ellipsizes — so the update button keeps its place at
     the end of that line instead of dropping onto a row of its own. */
  .haui-fleet-inventory-heading { min-width: 0; flex: 0 1 auto; }
  .haui-fleet-inventory-heading h2 { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .haui-fleet-summary { display: grid; gap: 0; padding: 0; }
  .haui-fleet-band-top { display: flex; min-width: 0; flex-wrap: wrap; align-items: center; gap: 12px; }
  .haui-fleet-orb {
    display: grid;
    width: 32px;
    height: 32px;
    flex: 0 0 auto;
    place-items: center;
    border-radius: var(--haui-radius-round);
    color: var(--haui-good);
    background: color-mix(in srgb, currentcolor 15%, transparent);
    --mdc-icon-size: 18px;
  }
  .haui-fleet-band-warning .haui-fleet-orb { color: var(--haui-warn); }
  .haui-fleet-band-danger .haui-fleet-orb { color: var(--haui-bad); }
  .haui-fleet-band-neutral .haui-fleet-orb { color: var(--secondary-text-color); }
  .haui-fleet-lead { display: grid; min-width: 0; gap: 4px; }
  .haui-fleet-lead-heading { display: flex; min-width: 0; align-items: center; gap: 16px; }
  .haui-fleet-lead strong { flex: 0 0 auto; color: var(--secondary-text-color); font-size: var(--haui-text-label); font-variant-numeric: tabular-nums; font-weight: 500; line-height: var(--haui-line-height-tight); }
  .haui-fleet-lead > span { color: var(--secondary-text-color); font-size: var(--haui-text-caption); }
  /* The footer is one line of text: each figure is its tone-tinted glyph beside "label value" as a
     single run, so both numbers read across the strip instead of stacking two lines under every
     label. It never wraps; a version too long for the room ellipsizes. */
  .haui-fleet-facts { display: flex; flex-wrap: nowrap; min-width: 0; align-items: center; gap: 20px; }
  .haui-fleet-fact { display: flex; min-width: 0; align-items: center; gap: 8px; }
  .haui-fleet-fact-icon {
    display: grid;
    width: 20px;
    height: 20px;
    flex: 0 0 auto;
    place-items: center;
    border-radius: var(--haui-radius-round);
    color: var(--secondary-text-color);
    background: color-mix(in srgb, currentcolor 14%, transparent);
    --mdc-icon-size: 12px;
  }
  .haui-fleet-fact.is-good .haui-fleet-fact-icon { color: var(--haui-good); }
  .haui-fleet-fact.is-warn .haui-fleet-fact-icon { color: var(--haui-warn); }
  .haui-fleet-fact-body { display: flex; min-width: 0; align-items: baseline; gap: 4px; }
  .haui-fleet-fact-label { flex: 0 0 auto; color: var(--secondary-text-color); font-size: var(--haui-text-caption); line-height: var(--haui-line-height-tight); white-space: nowrap; }
  .haui-fleet-fact-value { overflow: hidden; color: var(--primary-text-color); font-size: var(--haui-text-label); font-variant-numeric: tabular-nums; font-weight: 500; line-height: var(--haui-line-height-tight); text-overflow: ellipsis; white-space: nowrap; }
  /* A pending figure is a placeholder the size of its value, on the line's own baseline. */
  .haui-fleet-fact .haui-stat-placeholder { width: 40px; height: 15px; margin: 0; }
  .haui-stat-placeholder { display: block; width: 64px; height: 15px; margin: 4px 0; border-radius: var(--haui-radius-control); background: var(--secondary-background-color); }
  /* Both card headers are as tall as the other, whichever of the two carries less: the summary strip
     has the health glyph and two lines, the events header the title line and the scope line. The
     36px are the strip's own 20px/16px padding. */
  .haui-device-inventory, .haui-event-list {
    --fleet-band-height: calc(var(--haui-text-body) * var(--haui-line-height-tight) + var(--haui-space-1) + var(--haui-text-caption) * var(--haui-line-height-tight) + 36px + 1px);
    min-width: 0;
  }
  /* The table is flush: its rows run to the card's edges. It takes the height the grid row gives
     the card — the events card beside it sets a minimum — so a longer device list scrolls under
     its column heads and the free space stays below the last row (align-content), not spread
     between the rows. */
  .haui-device-inventory { display: flex; max-height: 720px; flex-direction: column; overflow: hidden; }
  .haui-inventory-update { min-height: 32px; margin-inline-start: auto; padding: 0 12px; font-size: var(--haui-text-caption); }
  .haui-inventory-update ha-icon { --mdc-icon-size: 16px; }
  /* The rows share the table's tracks (subgrid), so the values and actions take their widest
     cell's width in every row and the device name takes the rest. */
  .haui-device-table { display: grid; grid-template-columns: minmax(200px, 1fr) repeat(3, max-content) auto; column-gap: 28px; flex: 1 1 auto; align-content: start; overflow: hidden auto; overscroll-behavior: contain; scrollbar-width: thin; }
  /* Roomy inventory rows keep device details easy to scan without making the table feel bulky. */
  .haui-device-row { display: grid; grid-column: 1 / -1; grid-template-columns: subgrid; align-items: center; min-height: 56px; padding: 0 20px; border-top: 1px solid var(--divider-color); font-size: var(--haui-text-label); }
  .haui-device-row:not(.haui-device-row-head):hover { background: color-mix(in srgb, var(--primary-text-color) 4%, transparent); }
  .haui-device-row[tabindex] { cursor: pointer; }
  .haui-device-row.is-selected,
  .haui-device-row.is-selected:hover {
    background: color-mix(in srgb, var(--primary-color) 10%, transparent);
    box-shadow: inset 3px 0 0 var(--primary-color);
  }
  .haui-device-row-head { position: sticky; z-index: 1; top: 0; min-height: 32px; background: color-mix(in srgb, var(--haui-surface-band) 55%, var(--haui-card-background)); color: var(--secondary-text-color); font-size: var(--haui-text-eyebrow); font-weight: 600; letter-spacing: .05em; text-transform: uppercase; }
  .haui-device-row-identity { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .haui-device-row-identity > div { min-width: 0; }
  .haui-device-row-name { display: block; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  /* Addresses and versions line up in the mono face, as Home Assistant aligns its table values. */
  .haui-device-row-ip, .haui-device-row-version { overflow: hidden; color: var(--secondary-text-color); font-family: var(--haui-mono); font-size: var(--haui-text-caption); text-overflow: ellipsis; white-space: nowrap; }
  .haui-device-row-actions { display: flex; align-items: center; justify-content: end; gap: 4px; }
  .haui-device-row-actions .haui-badge { margin-inline-end: 4px; }
  .haui-device-row-version.is-mismatch { display: grid; justify-items: start; gap: 4px; white-space: normal; }
  .haui-device-row-version.is-mismatch > span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .haui-device-row-version .haui-device-row-mismatch { padding: 4px 4px; }
  /* The event list follows the inventory: it has no height of its own (size containment), so it
     stretches to the row the inventory sets and scrolls inside it. Like the inventory, it clips, so
     its header's band takes the card's rounded top corners. */
  .haui-event-list { display: flex; min-height: 320px; flex-direction: column; overflow: hidden; contain: size; }
  /* The quiet actions close the card in a footer strip under the timeline: the automatic top margin
     keeps them at the card's bottom while the list is shorter than the inventory beside it, and the
     strip never shrinks when the list is longer. */
  .haui-event-list > footer { display: flex; flex: 0 0 auto; align-items: center; justify-content: flex-end; gap: var(--haui-space-1); margin-top: auto; padding: 8px 12px; border-top: 1px solid var(--divider-color); }
  .haui-event-list > footer .haui-event-logs,
  .haui-event-list > footer .haui-event-restore,
  .haui-event-list > footer .haui-event-reset { min-height: 30px; padding: 0 8px; border: 0; border-radius: var(--haui-radius-pill); color: var(--primary-color); background: transparent; font-size: var(--haui-text-caption); font-weight: 500; }
  .haui-event-list > footer .haui-event-logs { margin-inline-end: -8px; }
  .haui-event-list > footer .haui-event-logs:hover:not(:disabled),
  .haui-event-list > footer .haui-event-restore:hover:not(:disabled),
  .haui-event-list > footer .haui-event-reset:hover:not(:disabled) { background: color-mix(in srgb, var(--primary-color) 8%, transparent); }
  /* The events as a timeline: a rail through the level badges, so the eye follows time down. */
  .haui-event-list ol { display: grid; min-height: 0; flex: 1 1 auto; align-content: start; overflow-y: auto; overscroll-behavior: contain; margin: 0; padding: 4px 12px 8px; list-style: none; scrollbar-width: thin; }
  .haui-event-list li { position: relative; display: grid; grid-template-columns: 20px minmax(0, 1fr); align-items: start; gap: 8px; padding: 8px 0; border-top: 0; }
  .haui-event-list li::before { content: ''; position: absolute; top: 0; bottom: 0; left: 9px; width: 1px; background: color-mix(in srgb, var(--primary-text-color) 12%, transparent); }
  .haui-event-list li:first-child::before { top: 18px; }
  .haui-event-list li:last-child::before { bottom: calc(100% - 18px); }
  /* A level badge is a signal indicator, like the connection icon's circle: it carries the tone
     itself, mixed toward the theme's text colour only as far as it still reads amber and red.
     The 4.5:1 text tones read almost black at 12px; a recognisable amber cannot reach 3:1 on a
     pale chip, so the level in the row's accessible text carries the state. The glyph is a filled
     11px mark in the 19px disc — a third of the disc stays tint, where the outline triangle's
     stroke ran to the disc's edge and read as a clipped circle rather than a warning. The disc
     sits on the message's first line: the copy's own line box (token-scaled, so the offset follows
     a user's larger text size) is what its 19px centre is measured against. */
  .haui-event-node { position: relative; z-index: 1; display: grid; width: 19px; height: 19px; top: calc((var(--haui-line-height-copy) * var(--haui-text-label) - 19px) / 2); place-items: center; border-radius: var(--haui-radius-round); color: color-mix(in srgb, var(--state-icon-color, #44739e) 55%, var(--primary-color, #03a9f4)); background: color-mix(in srgb, currentcolor 22%, var(--card-background-color)); --mdc-icon-size: 11px; }
  .haui-event-warn .haui-event-node { color: color-mix(in srgb, var(--haui-warn) 80%, var(--primary-text-color, #212121)); }
  .haui-event-error .haui-event-node { color: color-mix(in srgb, var(--haui-bad) 92%, var(--primary-text-color, #212121)); }
  .haui-event-debug .haui-event-node { color: var(--secondary-text-color); }
  .haui-event-copy { display: grid; gap: 4px; min-width: 0; }
  .haui-event-copy p { display: -webkit-box; overflow: hidden; margin: 0; font-size: var(--haui-text-label); line-height: var(--haui-line-height-copy); overflow-wrap: anywhere; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
  .haui-event-meta { display: flex; min-width: 0; align-items: center; color: var(--secondary-text-color); font-size: var(--haui-text-caption); }
  .haui-event-device { overflow: hidden; color: var(--primary-text-color); font-weight: 500; text-overflow: ellipsis; white-space: nowrap; }
  .haui-event-device + time::before { content: '·'; margin: 0 4px; color: var(--disabled-text-color); }
  /* The device name gives way first; the time and the repeat count stay whole. */
  .haui-event-meta time, .haui-event-repeat { flex: 0 0 auto; white-space: nowrap; }
  .haui-event-repeat { margin-inline-start: 4px; padding: 0 4px; border-radius: var(--haui-radius-pill); background: var(--secondary-background-color); font-size: var(--haui-text-caption); font-variant-numeric: tabular-nums; font-weight: 400; line-height: var(--haui-line-height-tight); }
  .haui-event-warn .haui-event-repeat { background: var(--haui-warn-soft); color: var(--haui-warn-text); }
  .haui-event-error .haui-event-repeat { background: var(--haui-bad-soft); color: var(--haui-bad-text); }
  .haui-sort-handle { display: inline-flex; align-items: center; padding: 4px; border-radius: var(--haui-radius-control); color: var(--secondary-text-color); cursor: grab; --mdc-icon-size: 18px; }
  .haui-device-row .haui-row-action { width: 30px; height: 30px; --mdc-icon-size: 17px; }
  .haui-device-sort .haui-sort-handle { background: var(--card-background-color); }
  @container haui-editor (max-width: 560px) {
    /* The update button keeps the title's row at its end on a phone as well: the lead gives way
       (its title ellipsizes) instead of pushing the button onto a row of its own. */
    .haui-fleet-band-top { display: grid; grid-template-columns: 32px minmax(0, 1fr) auto; align-items: center; }
    .haui-inventory-update { margin-inline-start: 0; }
    .haui-fleet-lead > span { display: none; }
    /* Both footer figures keep the one line the room allows: without their glyphs the two
       label-and-value runs fit a phone, so nothing has to ellipsize. */
    .haui-fleet-facts { gap: 12px; }
    .haui-fleet-fact-icon { display: none; }
  }
  @container haui-editor (max-width: 1120px) { .haui-device-table { grid-template-columns: minmax(200px, 1fr) repeat(2, max-content) auto; } .haui-device-row-head > :nth-child(2), .haui-device-row > :nth-child(2) { display: none; } }
  /* Stacked, the event list has no neighbour to follow and takes its own height again. */
  @container haui-editor (max-width: 980px) { .haui-fleet-grid { grid-template-columns: minmax(0, 1fr); } .haui-event-list { min-height: 0; contain: none; } .haui-event-list ol { max-height: 480px; } }
  @container haui-editor (max-width: 720px) {
    .haui-inventory-overview { padding: 16px 12px 12px; }
    .haui-inventory-footer { padding: 12px 12px; }
  }
  @container haui-editor (max-width: 720px) { .haui-dashboard-content { width: calc(100% - 28px); padding-top: 16px; } .haui-device-table { grid-template-columns: minmax(0, 1fr) repeat(2, max-content) auto; column-gap: 12px; } .haui-device-row { padding: 4px 12px; } .haui-device-row-head > :nth-child(2), .haui-device-row > :nth-child(2) { display: none; } .haui-device-row-actions { grid-column: 4; } }
  @container haui-editor (max-width: 560px) { .haui-device-table { grid-template-columns: minmax(0, 1fr) max-content auto; } .haui-device-row-head > :nth-child(4), .haui-device-row > :nth-child(4) { display: none; } .haui-device-row-actions { grid-column: 3; } }
  @media (prefers-reduced-motion: reduce) { .haui-device-sort { transition: none; } }
  .haui-rollout { margin-bottom: 16px; }
  .haui-rollout-summary { margin: 0 0 8px; font-size: var(--haui-text-caption); color: var(--secondary-text-color); }
  .haui-rollout-list { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
  .haui-rollout-row { display: grid; gap: 4px; }
  .haui-rollout-row-head { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .haui-rollout-kind { font-size: var(--haui-text-caption); color: var(--secondary-text-color); }
  .haui-rollout-cancel { margin-left: auto; }
  .haui-rollout-row .haui-update-progress { padding: 0; }
  .haui-rollout-error { margin: 0; font-size: var(--haui-text-caption); color: var(--haui-bad-text); }
  .haui-rollout-actions { display: flex; justify-content: flex-end; margin-top: 8px; }
`;
