// @ts-check
import { html, nothing } from '../lit-import.js';
import { icon } from './icon.js';

/**
 * One device-settings group as a tile: its icon, its name, the values it holds on
 * the same line, and the chevron that opens it. A tile is a single native button,
 * so Enter and Space open it and its accessible name is the group name plus those
 * values.
 *
 * `nameOnly` is the landing's call, not one tile's: the grid shows every group's
 * values or none of them (`tileValuesOverflow`), because a list where only some
 * groups name what they hold reads as if the others had nothing to say.
 *
 * @param {{ key: string, iconName: string, label: string, summary?: string,
 *   nameOnly?: boolean, onClick: () => void }} options
 */
export function settingsTile({ key, iconName, label, summary = '', nameOnly = false, onClick }) {
  // A name-only tile moves its values to the tooltip: what the group holds is never
  // invented and never silently dropped.
  const title = nameOnly && summary ? `${label} · ${summary}` : label;
  return html`<button type="button" class=${`haui-settings-tile${nameOnly ? ' is-name-only' : ''}`}
      data-settings-tile=${key} title=${title} @click=${onClick}>
    <span class="haui-settings-tile-icon">${icon(iconName)}</span>
    <span class="haui-settings-tile-text"><span class="haui-settings-tile-name">${label}</span>${
      summary ? html` <span class="haui-settings-tile-value">${summary}</span>` : nothing}</span>
    <span class="haui-settings-tile-go" aria-hidden="true">${icon('chevronRight')}</span>
  </button>`;
}

/**
 * Whether any tile's line needs more room than the tile gives it. The landing shows
 * every tile's values or none of them — a list where only some groups name what they
 * hold reads as if the others had nothing to say — so one crowded tile decides for
 * all, and the settings element measures after every render and every resize.
 *
 * @param {ParentNode|null|undefined} root - the settings element's render root
 * @returns {boolean} true when the values do not all fit; false while none is rendered
 */
export function tileValuesOverflow(root) {
  const tiles = /** @type {any[]} */ (Array.from(root?.querySelectorAll?.('[data-settings-tile]') ?? []));
  return tiles.some((tile) => {
    const line = tile.querySelector('.haui-settings-tile-text');
    // Exact, with no tolerance: the values are hidden whole, so a line one pixel too
    // long must not pass as fitting and be cut at the tile's edge.
    return Boolean(line) && line.scrollWidth > line.clientWidth;
  });
}
