import { css } from '../lit-import.js';

export const dashboardComponentStyles = css`
  .haui-button,
  .haui-icon-button,
  .haui-segmented-option,
  .haui-menu-item {
    color: var(--primary-text-color, #212121);
    font: inherit;
  }
  .haui-button {
    display: inline-flex;
    min-height: 40px;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 0 16px;
    border: 1px solid var(--divider-color, #e0e0e0);
    border-radius: var(--haui-radius-pill);
    background: var(--card-background-color, #fff);
    white-space: nowrap;
    cursor: pointer;
    transition: background 120ms ease, border-color 120ms ease;
  }
  .haui-button-primary { border-color: var(--primary-color, #03a9f4); background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
  .haui-button-primary:hover:not(:disabled) { background: color-mix(in srgb, var(--primary-color, #03a9f4) 85%, #000); border-color: color-mix(in srgb, var(--primary-color, #03a9f4) 85%, #000); }
  .haui-button-quiet { border-color: transparent; background: transparent; }
  .haui-button-detail { min-width: 0; overflow: hidden; text-overflow: ellipsis; color: var(--secondary-text-color, #666); }
  /* A plain surface tint is invisible on a white card, so the hover also tints the border. */
  .haui-button-outline:hover:not(:disabled), .haui-button-quiet:hover:not(:disabled) {
    background: color-mix(in srgb, var(--primary-color, #03a9f4) 10%, var(--card-background-color, #fff));
    border-color: color-mix(in srgb, var(--primary-color, #03a9f4) 45%, var(--divider-color, #e0e0e0));
  }
  .haui-button:disabled, .haui-icon-button:disabled { cursor: not-allowed; opacity: .55; }
  /* A single ring keeps keyboard focus consistent across editor controls. */
  .haui-button:focus-visible,
  .haui-icon-button:focus-visible,
  .haui-segmented-option:focus-visible,
  .haui-menu-item:focus-visible,
  .haui-row-action:focus-visible,
  .haui-device-rail-item:focus-visible,
  .haui-device-card-select:focus-visible,
  .haui-device-card-info:focus-visible,
  .haui-device-row-name:focus-visible,
  .haui-device-row:focus-visible,
  .haui-panel-row:focus-visible,
  .haui-panel-thumb:focus-visible,
  .haui-event-list > header button:focus-visible,
  .haui-pill button:focus-visible,
  .haui-item-row-main:focus-visible,
  .haui-panel-info-preview.is-toggle:focus-visible,
  .haui-panels-overview-role-tile:focus-visible,
  .haui-panel-catalog-option:focus-visible,
  .haui-panel-catalog-section > summary:focus-visible,
  .haui-panel-catalog-group > summary:focus-visible,
  button.haui-diag-tile:focus-visible,
  button.haui-diag-entity:focus-visible,
  .haui-conn-status-button:focus-visible,
  .haui-diag-status:focus-visible,
  .haui-switch:focus-visible {
    outline: var(--haui-focus-ring);
    outline-offset: var(--haui-focus-offset);
  }
  /* The card's own edges clip these rings: an inset offset keeps them visible. */
  .haui-device-card-select:focus-visible, .haui-device-card-info:focus-visible, .haui-device-row:focus-visible, .haui-panel-row:focus-visible, .haui-item-row-main:focus-visible { outline-offset: -2px; }
  .haui-pill button:focus-visible { outline-offset: 1px; }
  .haui-icon-button {
    display: inline-grid;
    width: 40px;
    height: 40px;
    place-items: center;
    border: 0;
    border-radius: var(--haui-radius-round);
    background: transparent;
    cursor: pointer;
  }
  .haui-icon-button:hover:not(:disabled) { background: var(--haui-surface-soft); }
  /* The actions at the end of a table row or card: Edit/Settings, then More. */
  .haui-row-action { width: 32px; height: 32px; flex: 0 0 auto; padding: 0; border-radius: var(--haui-radius-control); color: var(--secondary-text-color, #666); --mdc-icon-size: 18px; transition: background 120ms ease, color 120ms ease; }
  .haui-row-action:hover:not(:disabled), .haui-row-action[aria-expanded="true"] { background: var(--haui-surface-strong); color: var(--primary-text-color, #212121); }
  /* A pill is a label on a tinted ground, not emphasis: it keeps the text weight so it reads as
     quiet as the row it sits on, and its size alone sets it apart. */
  .haui-badge {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px 8px;
    border-radius: var(--haui-radius-pill);
    background: var(--secondary-background-color, #f5f5f5);
    font-size: var(--haui-text-badge);
    font-weight: 400;
    line-height: var(--haui-line-height-tight);
  }
  /* Tinted rather than filled, so a count shows on a hovered or open row as well;
     the tones below still colour it. */
  .haui-badge-count { box-sizing: border-box; min-width: 20px; justify-content: center; background: color-mix(in srgb, var(--secondary-text-color, #666) 12%, transparent); color: var(--secondary-text-color, #666); font-variant-numeric: tabular-nums; }
  .haui-badge-primary { background: color-mix(in srgb, var(--primary-color, #03a9f4) 14%, var(--card-background-color, #fff)); color: var(--haui-accent-text); }
  .haui-badge-success { background: var(--haui-good-soft); color: var(--haui-good-text); }
  .haui-badge-warning { background: var(--haui-warn-soft); color: var(--haui-warn-text); }
  .haui-badge-danger { background: var(--haui-bad-soft); color: var(--haui-bad-text); }
  .haui-status-dot { display: inline-block; width: 8px; height: 8px; flex: 0 0 auto; border-radius: var(--haui-radius-round); background: var(--disabled-text-color, #888); }
  .haui-status-dot-online { background: var(--haui-good); }
  .haui-status-dot-offline { background: var(--haui-bad); }
  .haui-status-dot-stale { background: var(--haui-warn-icon); }
  .haui-status-dot-unknown { background: var(--secondary-text-color, #666); }
  .haui-surface { min-width: 0; overflow: hidden; border: 1px solid var(--divider-color, #e0e0e0); border-radius: var(--haui-card-radius); background: var(--card-background-color, #fff); }
  /* Every card heading sits on the band, one step above the card's body, so a card reads title band
     then content instead of one flat ground. A heading that opens its card takes the card's top
     corners with it: three cards cannot clip their contents (the update settings' floating field
     hint, the details' and diagnostics' overlays), and a square band would show there. */
  .haui-surface-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 12px 16px; border-bottom: 1px solid var(--divider-color, #e0e0e0); background: var(--haui-surface-band); }
  .haui-surface > .haui-surface-heading:first-child { border-start-start-radius: var(--haui-card-radius); border-start-end-radius: var(--haui-card-radius); }
  /* A collapsed card is its heading: the band is then the whole card and keeps every corner. */
  .haui-surface > .haui-surface-heading:only-child { border-radius: var(--haui-card-radius); }
  .haui-surface-heading:last-child { border-bottom: 0; }
  .haui-surface-heading-toggle { cursor: pointer; user-select: none; }
  .haui-surface-heading h2 { margin: 0; font-size: var(--haui-text-body); font-weight: 500; }
  .haui-surface-heading p { margin: 4px 0 0; color: var(--secondary-text-color, #666); font-size: var(--haui-text-label); }
  /* A status badge in a card heading keeps its size while the copy truncates. */
  .haui-surface-heading > .haui-badge { flex: 0 0 auto; }
  .haui-surface-heading-copy { min-width: 0; }
  .haui-surface-body { min-width: 0; padding: 12px 16px; }
  /* A card's footer closes it: the band a heading opens the card on, one rule above the card
     ground, so the actions that end a card read as its own row and not as its last content. */
  .haui-surface-footer { min-width: 0; padding: 12px 16px; border-top: 1px solid var(--divider-color, #e0e0e0); background: var(--haui-surface-band); }
  .haui-surface > .haui-surface-footer:last-child { border-end-start-radius: var(--haui-card-radius); border-end-end-radius: var(--haui-card-radius); }
  .haui-segmented { display: inline-flex; align-items: center; gap: 4px; padding: 4px; border: 1px solid var(--divider-color, #e0e0e0); border-radius: var(--haui-radius-pill); background: var(--secondary-background-color, #f5f5f5); }
  .haui-segmented-option { display: inline-flex; min-height: 32px; align-items: center; gap: 4px; padding: 0 12px; border: 0; border-radius: var(--haui-radius-pill); color: var(--secondary-text-color); background: transparent; font: inherit; cursor: pointer; }
  .haui-segmented-option.active { color: var(--primary-text-color); background: var(--card-background-color, #fff); box-shadow: var(--haui-shadow-card); }
  .haui-segmented-option:disabled { cursor: not-allowed; opacity: .5; }
  /* A labelled group of checkbox rows: a boxed row per choice, tinted and
     outlined while picked, so the box alone is not the only mark. */
  .haui-choice-group { display: grid; gap: 8px; }
  .haui-choice-head { display: flex; align-items: center; gap: 8px; }
  .haui-choice-head-extra { display: flex; margin-left: auto; align-items: center; gap: 4px; }
  /* The group action is a small control beside the heading, not a card action. */
  .haui-choice-head-extra .haui-button { min-height: 24px; padding: 0 8px; font-size: var(--haui-text-caption); }
  .haui-choice-list { display: grid; gap: 8px; }
  .haui-choice { display: flex; gap: 8px; align-items: flex-start; padding: 8px 12px; border: 1px solid var(--divider-color, #e0e0e0); border-radius: var(--haui-radius-control); cursor: pointer; }
  .haui-choice.is-checked { border-color: var(--primary-color, #03a9f4); background: var(--haui-surface-soft); }
  .haui-choice input { margin: 4px 0 0; accent-color: var(--primary-color, #03a9f4); }
  /* The ring goes around the row the whole label makes clickable. */
  .haui-choice:has(input:focus-visible) { outline: var(--haui-focus-ring); outline-offset: var(--haui-focus-offset); }
  .haui-choice-copy { display: grid; gap: 4px; min-width: 0; }
  .haui-choice-name { display: flex; align-items: center; gap: 8px; font-size: var(--haui-text-label); font-weight: 500; line-height: var(--haui-line-height-copy); }
  .haui-choice-name ha-icon { --mdc-icon-size: 18px; color: var(--secondary-text-color, #666); }
  .haui-choice-hint { color: var(--secondary-text-color, #666); font-size: var(--haui-text-caption); line-height: var(--haui-line-height-copy); }
  .haui-choice-empty { margin: 0; color: var(--secondary-text-color, #666); font-size: var(--haui-text-caption); }
  @media (hover: hover) {
    .haui-choice:hover { background: var(--haui-surface-soft); }
  }
  /* Text for screen readers only: a level, a count's unit, a column's name. */
  .haui-sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
  .haui-field-error { display: block; margin-top: 4px; color: var(--haui-bad-text); font-size: var(--haui-text-caption); }
  .haui-field-warning { display: block; margin-top: 4px; color: var(--haui-warn-text); font-size: var(--haui-text-caption); }
  .haui-empty-state { display: grid; justify-items: center; gap: 12px; padding: 40px 24px; color: var(--secondary-text-color, #666); text-align: center; }
  .haui-empty-state h2, .haui-empty-state p { margin: 0; }
  .haui-empty-state h2 { font-size: var(--haui-text-body); }
  /* The call to action stands apart from the copy above it. */
  .haui-empty-state .haui-button { margin-top: 4px; }
  .haui-empty-state-icon { display: block; --mdc-icon-size: 28px; }
  .haui-empty-state-compact { display: block; padding: 20px 16px; font-size: var(--haui-text-caption); }
  .haui-empty-state-compact p { color: var(--secondary-text-color, #666); }
  .haui-empty-state-inset { display: block; padding: 12px; border: 1px dashed var(--divider-color, #e0e0e0); border-radius: var(--haui-radius-control); font-size: var(--haui-text-caption); }
  .haui-empty-state-horizontal { display: flex; min-height: 72px; align-items: center; justify-content: center; gap: 8px; padding: 12px 16px; font-size: var(--haui-text-label); font-weight: 500; }
  .haui-empty-state-horizontal .haui-empty-state-icon { display: grid; width: 28px; height: 28px; flex: 0 0 auto; place-items: center; border-radius: var(--haui-radius-round); color: var(--haui-good-icon); background: var(--haui-good-soft); --mdc-icon-size: 16px; }
  .haui-popover { position: fixed; z-index: 30; box-sizing: border-box; max-width: min(360px, calc(100vw - 24px)); max-height: calc(100dvh - 24px); overflow-y: auto; padding: 12px; border: 1px solid var(--divider-color, #e0e0e0); border-radius: var(--haui-card-radius); background: var(--card-background-color, #fff); box-shadow: 0 8px 28px #0003; }
  .haui-popover[role="menu"] { display: grid; gap: 4px; width: max-content; min-width: min(236px, calc(100vw - 24px)); padding: 4px; }
  .haui-menu-separator { height: 1px; margin: 4px 4px; background: var(--divider-color, #e0e0e0); }
  .haui-menu-item { display: flex; width: 100%; min-height: 40px; align-items: center; gap: 8px; padding: 4px 8px; border: 0; border-radius: var(--haui-radius-control); background: transparent; text-align: left; cursor: pointer; }
  .haui-menu-item:hover { background: var(--secondary-background-color, #f5f5f5); }
  .haui-menu-item.danger { color: var(--haui-bad-text); }
  .haui-menu-item.danger ha-icon { color: var(--haui-bad-icon); }
  .haui-menu-item > span { flex: 1 1 auto; }
  .haui-menu-submenu { display: grid; gap: 4px; }
  .haui-menu-submenu-items {
    display: grid;
    max-height: 240px;
    gap: 4px;
    overflow-y: auto;
    margin-inline-start: 24px;
    padding-inline-start: 8px;
    border-inline-start: 1px solid var(--divider-color, #e0e0e0);
  }
  .haui-menu-submenu-items[hidden] { display: none; }
  .haui-menu-submenu-chevron { margin-inline-start: auto; --mdc-icon-size: 18px; }
  .haui-menu-submenu-trigger[aria-expanded="true"] .haui-menu-submenu-chevron { transform: rotate(90deg); }

  .haui-notification-popover {
    position: fixed;
    z-index: 30;
    top: 64px;
    right: 20px;
    width: min(420px, calc(100vw - 32px));
    max-width: min(420px, calc(100vw - 32px));
    max-height: min(70vh, 560px);
    overflow-y: auto;
    padding: 0;
  }
  .haui-notification-header {
    position: sticky;
    /* ha-icon is position: relative, so the list's icons paint over a header without a z-index. */
    z-index: 1;
    top: 0;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 12px 16px;
    background: var(--card-background-color, #fff);
    border-bottom: 1px solid var(--divider-color, #e0e0e0);
  }
  .haui-notification-header h2 { margin: 0; font-size: var(--haui-text-body); }
  .haui-notification-list { display: grid; gap: 0; }
  .haui-notification-item {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 12px 16px;
    border-bottom: 1px solid var(--divider-color, #e0e0e0);
  }
  .haui-notification-icon { color: var(--primary-color); padding-top: 4px; }
  .haui-notification-content { flex: 1; min-width: 0; }
  .haui-notification-content strong { display: block; overflow-wrap: anywhere; }
  .haui-notification-content p { margin: 4px 0; white-space: pre-wrap; overflow-wrap: anywhere; }
  .haui-notification-meta { display: flex; flex-wrap: wrap; gap: 12px; color: var(--secondary-text-color); font-size: var(--haui-text-caption); }
  .haui-notification-source { display: inline-flex; align-items: center; gap: 4px; overflow-wrap: anywhere; --mdc-icon-size: 16px; }
  @media (prefers-reduced-motion: reduce) {
    .haui-button, .haui-row-action { transition: none; }
  }
`;
