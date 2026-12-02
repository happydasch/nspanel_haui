// @ts-check
import { html, nothing } from '../lit-import.js';
import { icon } from './icon.js';

/**
 * A tile that only shows a setting: its label (with an optional icon), its
 * value and an optional detail at the end of the value's row. It looks like an `infoTile` but
 * has no card and no action. Place it in a `<dl class="haui-diag-tiles">`: the
 * label is the term, the value and the detail describe it.
 *
 * @param {{ label: string, value: unknown, detail?: unknown, iconName?: string|null, muted?: boolean }} options
 *   `muted` greys out a value that turns something off.
 */
export function valueTile({ label, value, detail = '', iconName = null, muted = false }) {
  return html`<div class="haui-diag-tile haui-value-tile">
    <dt class="haui-diag-tile-label">${iconName ? icon(iconName) : nothing}${label}</dt>
    <dd class=${`haui-diag-tile-value${muted ? ' is-muted' : ''}`}>${value}</dd>
    ${detail ? html`<dd class="haui-value-tile-detail">${detail}</dd>` : nothing}
  </div>`;
}

const CARD_GAP = 6;
const CARD_MARGIN = 12;
/** The hover cards the device screen anchors to a trigger, in one lookup. */
const CARD_SELECTOR = '.haui-tile-card, .haui-conn-card';

/**
 * Where a hover card sits for its trigger and the window: under the trigger
 * when the card fits there, over it when only the space above does, and — when
 * it fits neither side — flush inside the window, capped so it scrolls inside
 * itself instead of running off the bottom of the screen.
 *
 * @param {{ top: number, bottom: number }} trigger - the trigger's box, in viewport coordinates
 * @param {{ height: number }} card - the card's natural size
 * @param {{ height: number }} viewport - the window's inner size
 * @param {{ gap?: number, margin?: number }} [options]
 * @returns {{ top: number, maxHeight: number|null }} the card's top edge, in viewport
 *   coordinates, and the height it is capped to (null when its whole content fits)
 */
export function hoverCardPlacement(
  trigger, card, viewport, { gap = CARD_GAP, margin = CARD_MARGIN } = {},
) {
  const below = viewport.height - margin - (trigger.bottom + gap);
  if (card.height <= below) return { top: trigger.bottom + gap, maxHeight: null };
  const above = trigger.top - gap - margin;
  if (card.height <= above) return { top: trigger.top - gap - card.height, maxHeight: null };
  const height = Math.min(card.height, Math.max(viewport.height - margin * 2, 0));
  return {
    top: Math.max(margin, viewport.height - margin - height),
    maxHeight: height < card.height ? height : null,
  };
}

/**
 * Place a hover card against its trigger before it shows, in the trigger's own
 * containing block, so the card never leaves the window: a tile low on the page
 * opens its card upwards instead of running the facts off the bottom.
 *
 * @param {any} card
 * @param {any} trigger
 * @param {any} [win]
 */
export function placeHoverCard(card, trigger, win = globalThis) {
  const block = card?.offsetParent;
  if (!card || !trigger || !block) return;
  card.style.top = '';
  card.style.maxHeight = '';
  card.style.overflowY = '';
  card.style.pointerEvents = '';
  const placement = hoverCardPlacement(
    trigger.getBoundingClientRect(),
    { height: card.offsetHeight },
    { height: win.innerHeight },
  );
  card.style.top = `${Math.round(placement.top - block.getBoundingClientRect().top)}px`;
  if (placement.maxHeight !== null) {
    card.style.maxHeight = `${placement.maxHeight}px`;
    // A capped card is read by scrolling it, and a hover card takes no pointer by default.
    card.style.overflowY = 'auto';
    card.style.pointerEvents = 'auto';
  }
}

/**
 * Place a tile's card when the pointer or the focus reaches the tile, before it
 * shows: a hover, a tap and a keyboard focus are its three ways in.
 *
 * @param {Event} event - `pointerenter` or `focusin` on the wrapper holding the card
 */
export function revealHoverCard(event) {
  const wrap = /** @type {any} */ (event.currentTarget);
  placeHoverCard(wrap?.querySelector?.(CARD_SELECTOR), wrap?.querySelector?.('button'));
}

/** Toggle a hover card on tap; it closes again when its button loses focus. */
export function toggleHoverCard(/** @type {Event} */ event) {
  const trigger = /** @type {HTMLElement} */ (event.currentTarget);
  const open = trigger.getAttribute('aria-expanded') !== 'true';
  trigger.setAttribute('aria-expanded', String(open));
  // Safari does not focus a tapped button, and focus is what closes the card again.
  if (open) trigger.focus();
  // A tap without a hover (the second tap on a scrolled page) still places the card.
  if (open) placeHoverCard(trigger.parentElement?.querySelector(CARD_SELECTOR), trigger);
}

export function closeHoverCard(/** @type {Event} */ event) {
  const trigger = /** @type {HTMLElement} */ (event.currentTarget);
  if (event.type === 'keydown' && /** @type {KeyboardEvent} */ (event).key !== 'Escape') return;
  trigger.setAttribute('aria-expanded', 'false');
}

/**
 * A status tile with its label and value only; hover, focus or a tap opens a
 * card under it with the full value (the tile cuts a long one off) and the
 * tile's other facts. A tile with `onClick` runs that on a tap instead, so its
 * card opens on hover and focus only.
 *
 * @param {{ key: string, label: string, value: unknown, facts?: unknown[][],
 *   tone?: string, heading?: unknown, note?: string, aside?: unknown, onClick?: (() => void)|null }} options
 *   `key` is unique within the shadow root (the card's id); each fact is its
 *   label, value and an optional tone; `heading` is the value as the card shows
 *   it, when the tile's own carries more than text; `aside` is a decorative
 *   glyph on the tile's trailing edge, beside both the label and the value.
 */
export function infoTile({
  key, label, value, facts = [], tone = '', heading = value, note = '', aside = nothing, onClick = null,
}) {
  const id = `haui-tile-card-${key}`;
  const body = html`<span class="haui-diag-tile-label">${label}</span>
    <span class=${`haui-diag-tile-value ${tone}`.trim()}>${value}</span>
    ${aside === nothing ? nothing : html`<span class="haui-diag-tile-aside" aria-hidden="true">${aside}</span>`}`;
  // The aria-expanded attribute is static so a status poll never closes an open card.
  const trigger = onClick
    ? html`<button type="button" class="haui-diag-tile" aria-describedby=${id} @click=${onClick}>${body}</button>`
    : html`<button type="button" class="haui-diag-tile" aria-describedby=${id} aria-expanded="false"
        @click=${toggleHoverCard} @blur=${closeHoverCard} @keydown=${closeHoverCard}>${body}</button>`;
  return html`<div class="haui-tile-info" @pointerenter=${revealHoverCard} @focusin=${revealHoverCard}>
    ${trigger}
    <div class="haui-tile-card" id=${id} role="tooltip">
      <strong>${heading}</strong>
      ${facts.length ? html`<dl>${facts.map(([name, fact, factTone = '']) => html`<div>
        <dt>${name}</dt><dd class=${String(factTone)}>${fact}</dd>
      </div>`)}</dl>` : nothing}
      ${note ? html`<p>${note}</p>` : nothing}
    </div>
  </div>`;
}
