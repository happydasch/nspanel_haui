import { css } from '../lit-import.js';

export const updatesStyles = css`  /* ── Updates sidebar ────────────────────────────────────────────────
     Its body scrolls inside the sidebar's strip: a column of cards, the
     status lead first, then the installed versions, the install picker,
     then the settings. */
  .haui-update-sidebar {
    display: flex;
    box-sizing: border-box;
    width: 100%;
    height: 100%;
    min-height: 0;
    flex-direction: column;
    align-items: stretch;
    gap: 12px;
    padding: 16px;
    overflow-x: hidden;
    overflow-y: auto;
    overscroll-behavior: contain;
  }
  .haui-update-sidebar > * { flex: 0 0 auto; }

  /* One surface for the status, the check action, the installed versions and
     everything an install reports — its picker, its retries, its failures; it
     sizes its own labels, as the sidebar is resizable and full-screen on a phone.
     Not clipped: a floating field hint of the install picker may hang over its
     bottom edge. A running install's progress sits under the install rows, above
     the check row. */
  .haui-update-overview { overflow: visible; container: haui-update-overview / inline-size; }
  .haui-update-label-narrow, .haui-update-version-label-narrow { display: none; }
  @container haui-update-overview (max-width: 440px) {
    .haui-update-label-wide, .haui-update-version-label-wide { display: none; }
    .haui-update-label-narrow, .haui-update-version-label-narrow { display: inline; }
    /* The version alone; the label stays for screen readers and in the tooltip. */
    .haui-update-integration-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
  }
  /* The status headline: the state line alone, with the versions below its rule. */
  .haui-update-summary { display: grid; gap: 8px; padding: 8px 12px; border-bottom: 1px solid var(--divider-color, #e0e0e0); }
  .haui-update-summary-status { --update-tone: var(--secondary-text-color, #666); display: flex; min-width: 0; align-items: center; gap: 8px; }
  .haui-update-status-success { --update-tone: var(--haui-good); }
  .haui-update-status-warning { --update-tone: var(--haui-warn); }
  .haui-update-status-danger { --update-tone: var(--haui-bad); }
  .haui-update-status-busy { --update-tone: var(--primary-color, #03a9f4); }
  .haui-update-status-icon { display: grid; width: 24px; height: 24px; flex: 0 0 auto; place-items: center; color: var(--update-tone); --mdc-icon-size: 20px; }
  .haui-update-status-busy .haui-update-status-icon ha-icon { animation: haui-update-spin 1s linear infinite; }
  .haui-update-summary-copy { min-width: 0; }
  .haui-update-summary-copy strong { display: block; font-size: var(--haui-text-body); font-weight: 500; line-height: var(--haui-line-height-tight); overflow-wrap: anywhere; }
  .haui-update-summary-copy p { margin: 4px 0 0; color: var(--secondary-text-color); font-size: var(--haui-text-caption); line-height: var(--haui-line-height-copy); overflow-wrap: anywhere; }
  .haui-update-check-action { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 8px 12px; border-top: 1px solid var(--divider-color, #e0e0e0); }
  /* The repair sits between the versions and the check row: a recovery action, not a routine one. */
  .haui-update-repair { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 0 12px 8px; }
  .haui-update-repair ha-icon { --mdc-icon-size: 18px; }
  .haui-update-repair-unavailable { margin: 0; padding: 0 12px 8px; color: var(--secondary-text-color); font-size: var(--haui-text-caption); }
  .haui-update-check-action ha-icon { --mdc-icon-size: 18px; }
  .haui-update-integration { display: flex; align-items: baseline; gap: 8px; margin-inline-start: auto; color: var(--secondary-text-color); font-size: var(--haui-text-caption); }
  @keyframes haui-update-spin { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .haui-update-status-busy .haui-update-status-icon ha-icon { animation: none; } }

  /* Installed versions and their optional per-component update actions. One entry
     per component: its row, then the picker its Install button opened, so the
     choice is made under the button that applies it. */
  .haui-update-versions { margin: 0; padding: 0; }
  .haui-update-entry + .haui-update-entry { border-top: 1px solid var(--divider-color, #e0e0e0); }
  /* The name keeps room for its words: the version and its action wrap under it before they squeeze it. */
  .haui-update-version { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 4px 8px; margin: 0; padding: 8px 12px; }
  .haui-update-version dt { display: grid; min-width: 0; flex: 1 1 160px; grid-template-columns: 24px minmax(0, 1fr); align-items: center; gap: 8px; }
  .haui-update-version-icon { display: grid; width: 24px; height: 24px; place-items: center; color: var(--secondary-text-color); --mdc-icon-size: 20px; }
  /* Name and badges wrap as words, so a badge that moves to the next line starts at the name's edge. */
  .haui-update-version-name { display: flex; min-width: 0; flex-wrap: wrap; align-items: center; gap: 4px 8px; font-size: var(--haui-text-label); font-weight: 500; overflow-wrap: anywhere; }
  .haui-update-version-name .haui-badge { white-space: nowrap; }
  .haui-update-version-name small { flex-basis: 100%; color: var(--secondary-text-color); font-size: var(--haui-text-caption); font-weight: 400; line-height: var(--haui-line-height-copy); }
  .haui-update-version dd { display: flex; flex: 0 0 auto; align-items: center; justify-content: flex-end; gap: 8px; margin: 0; }
  .haui-update-version-number { color: var(--secondary-text-color); font-family: var(--haui-mono); font-size: var(--haui-text-caption); white-space: nowrap; }
  .haui-update-version-badge { font-family: var(--haui-mono); white-space: nowrap; }
  .haui-update-version ha-button { flex: 0 0 auto; }
  .haui-update-stale { margin: 8px 0 0; padding: 0 12px 8px; color: var(--secondary-text-color); font-size: var(--haui-text-caption); line-height: var(--haui-line-height-copy); }
  /* A failed check is a banner inside the card, not a note under a field. */
  .haui-update-overview > .haui-update-error {
    margin: 0 16px 12px;
    padding: 8px 12px;
    border-radius: var(--haui-radius-control);
    background: var(--haui-bad-soft);
    color: var(--haui-bad-text);
    font-size: var(--haui-text-label);
    line-height: var(--haui-line-height-copy);
    overflow-wrap: anywhere;
  }

  /* Update settings: its own section under the install one — a heading with the
     master switch, the decisions, then the folded rest. */
  .haui-update-settings-icon { display: grid; width: 36px; height: 36px; flex: 0 0 auto; place-items: center; border-radius: var(--haui-radius-control); background: var(--haui-surface-soft); color: var(--primary-color, #03a9f4); --mdc-icon-size: 20px; }
  .haui-update-header { padding: 12px 16px; border-bottom: 1px solid var(--divider-color, #e0e0e0); }
  /* The copy fills the row between the icon and the switch, which keeps the right edge. */
  .haui-update-header .haui-surface-heading-copy { min-width: 0; flex: 1 1 auto; }
  .haui-update-header h2 { margin: 0; font-size: var(--haui-text-body); font-weight: 500; }
  .haui-update-header p { margin: 4px 0 0; color: var(--secondary-text-color); font-size: var(--haui-text-label); line-height: var(--haui-line-height-copy); }
  .haui-update-header .haui-switch { flex: 0 0 auto; }
  .haui-update-off-note { margin: 0; padding: 12px 16px; color: var(--secondary-text-color); font-size: var(--haui-text-caption); }
  .haui-update-group { display: grid; gap: 12px; padding: 12px 16px 16px; }
  .haui-update-group + .haui-update-group { border-top: 1px solid var(--divider-color, #e0e0e0); }
  .haui-update-field { display: grid; gap: 4px; }
  .haui-update-field.haui-field { margin-bottom: 0; }
  .haui-update-field label { line-height: var(--haui-line-height-copy); }
  /* A switch: label and control share a row, the hint runs below both. */
  .haui-update-choice { grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 4px 12px; }
  .haui-update-choice > label { margin: 0; }
  .haui-update-choice > .haui-field-hint { grid-column: 1 / -1; margin: 0; }
  /* The shared switch row, spaced like the card's other rows. */
  .haui-update-group > .haui-checkbox-wrap, .haui-update-group > .haui-checkbox-wrap .haui-checkbox-row { margin: 0; }
  .haui-update-group > .haui-checkbox-wrap label { line-height: var(--haui-line-height-copy); }
  .haui-update-group > .haui-checkbox-wrap > .haui-field-hint { margin: 4px 0 0; }
  /* Out of the grid's flow a floating hint would sit at the field's top; keep it under the field.
     The settings card lets it hang over its bottom edge instead of clipping it. */
  @media (hover: hover) {
    .haui-update-field > .haui-field-hint:not(.is-persistent) { top: 100%; margin-top: 4px; }
  }
  .haui-surface.haui-update-settings { overflow: visible; }
  /* What most devices leave alone: folded away until a manifest URL is set. */
  .haui-update-advanced > summary { display: flex; align-items: center; gap: 8px; color: var(--secondary-text-color); font-size: var(--haui-text-caption); font-weight: 500; cursor: pointer; list-style: none; }
  .haui-update-advanced > summary::-webkit-details-marker { display: none; }
  .haui-update-advanced > summary::before { content: ""; width: 0; height: 0; flex: 0 0 auto; border-top: 4px solid transparent; border-bottom: 4px solid transparent; border-left: 5px solid currentColor; transition: transform 140ms ease; }
  .haui-update-advanced[open] > summary { color: var(--primary-text-color); }
  .haui-update-advanced[open] > summary::before { transform: rotate(90deg); }
  .haui-update-advanced-body { display: grid; gap: 12px; padding-top: 12px; }
  .haui-update-retry { margin: 0; padding: 8px 16px; color: var(--secondary-text-color); font-size: var(--haui-text-caption); }
  .haui-update-retry.is-stopped { color: var(--haui-bad-text); }
  /* A block of the install section, under the check row: the same inset as the
     rows, one rule above it, so it reads as part of that card. */
  .haui-update-scheduled { display: grid; gap: 8px; padding: 12px 16px; border-top: 1px solid var(--divider-color, #e0e0e0); }
  .haui-update-scheduled p { margin: 0; font-size: var(--haui-text-label); }
  .haui-update-scheduled-actions { display: flex; flex-wrap: wrap; gap: 8px; }
  /* A running install's progress sits under the install rows and above the check
     row: it reports on the rows above it, so it keeps their inset and lets the
     check row's own rule close the block. */
  .haui-update-overview > .haui-update-progress { padding: 4px 12px 12px; }
  .haui-update-progress { display: grid; gap: 8px; padding: 12px 16px; }
  .haui-update-steps { display: flex; flex-wrap: wrap; gap: 8px; margin: 0; padding: 0; list-style: none; font-size: var(--haui-text-caption); color: var(--secondary-text-color); }
  .haui-update-steps li.is-current { color: var(--primary-text-color); font-weight: 500; }
  .haui-update-progress-bar { height: 4px; border-radius: var(--haui-radius-pill); background: var(--divider-color, #e0e0e0); overflow: hidden; }
  .haui-update-progress-bar span { display: block; height: 100%; width: var(--haui-update-progress, 0%); background: var(--primary-color, #03a9f4); }
  .haui-update-progress-time { margin: 0; font-size: var(--haui-text-caption); color: var(--secondary-text-color); }
  .haui-update-progress.is-failed .haui-update-progress-time { color: var(--haui-bad-text); }
  /* The install picker opens under the version row whose Install button opened it:
     the card look of the sidebar, inset to the row's own text edge. */
  .haui-update-sidebar .haui-update-picker { margin: 0 12px 12px; padding: 12px; border: 1px solid var(--divider-color, #e0e0e0); border-radius: var(--haui-card-radius); background: var(--haui-card-background); }
  /* The file the picker will upload: its name stays in place, with the length
     that tells a full display file from a repair one and a control to drop it. */
  .haui-update-file { display: flex; flex-wrap: wrap; align-items: center; gap: var(--haui-space-2); margin-top: var(--haui-space-1); padding: var(--haui-space-2); border-radius: var(--haui-radius-control); background: var(--haui-surface-soft); font-size: var(--haui-text-label); }
  .haui-update-file-name { min-width: 0; flex: 1 1 auto; font-weight: 500; overflow-wrap: anywhere; }
  .haui-update-file-size { flex: 0 0 auto; color: var(--secondary-text-color); font-family: var(--haui-mono); font-size: var(--haui-text-caption); }
  .haui-update-file ha-button { flex: 0 0 auto; }
  .haui-update-file ha-icon { --mdc-icon-size: 18px; }
  .haui-update-file.is-busy { color: var(--secondary-text-color); }
`;
