// @ts-check
import { html, nothing } from '../lit-import.js';
import { currentLanguage, t } from '../localize.js';
import { countBadge } from './badge.js';
import { relativeTime } from './format.js';
import { icon } from './icon.js';
import { button } from './button.js';
import { emptyState } from './empty-state.js';
import { sectionHeading } from './surface.js';

/** Parse a hub log record without assuming it has a timestamp or level. */
export function parseEvent(line) {
  // `s`: a message can span lines (an exception, a template error).
  const match = /^\[(.*?)\]\s+(INFO|WARNING|WARN|ERROR|DEBUG)\s+(.*)$/is.exec(String(line || ''));
  return match
    ? { timestamp: match[1], level: match[2].toLowerCase(), message: match[3] }
    : { timestamp: '', level: 'info', message: String(line || '') };
}

/**
 * Order the log lines of several devices by time, oldest first; a line
 * without a readable timestamp sorts before every dated one.
 * @template {{ line: string }} T
 * @param {T[]} events
 * @returns {T[]}
 */
export function eventsByTime(events) {
  return events
    .map((event) => ({ event, time: Date.parse(parseEvent(event.line).timestamp) || 0 }))
    .sort((a, b) => a.time - b.time)
    .map(({ event }) => event);
}

/** Milliseconds in the Fleet activity window. */
const EVENT_WINDOW_MS = 24 * 60 * 60 * 1000;

/**
 * Keep dated log entries from `since` (a millisecond timestamp) on, excluding
 * undated/future records.
 * @template {{ line: string }} T
 * @param {T[]} events
 * @param {number} since
 * @param {number} [now]
 * @returns {T[]}
 */
export function eventsFrom(events, since, now = Date.now()) {
  return events.filter((event) => {
    const time = Date.parse(parseEvent(event.line).timestamp);
    return Number.isFinite(time) && time >= since && time <= now;
  });
}

/** Keep dated log entries from the previous 24 hours, excluding undated/future records. */
export function eventsInLast24Hours(events, now = Date.now()) {
  return eventsFrom(events, now - EVENT_WINDOW_MS, now);
}

/**
 * What Latest events lists: the problems of the last day — warnings and errors
 * only, newest first — and a message a device repeats once, with its count and
 * its newest time. Everything the hub writes, info included, is the Logs
 * sidebar's; the hub also writes some warnings on every render (an entity that
 * does not exist), which would otherwise fill the list with one line.
 * @template {{ line: string, deviceName?: string }} T
 * @param {T[]} events - in any order
 * @param {number} [limit] - how many different events to keep
 * @returns {Array<T & { count: number }>}
 */
export function latestEvents(events, limit = Infinity) {
  /** @type {Map<string, T & { count: number }>} */
  const latest = new Map();
  for (const event of eventsByTime(events).reverse()) {
    const { level, message } = parseEvent(event.line);
    // The hub writes WARNING, which parseEvent also reports as WARN.
    if (level !== 'warning' && level !== 'warn' && level !== 'error') continue;
    const key = `${event.deviceName || ''}\n${level}\n${message}`;
    const seen = latest.get(key);
    if (seen) seen.count += 1;
    else if (latest.size < limit) latest.set(key, { ...event, count: 1 });
  }
  return [...latest.values()];
}

// Filled glyphs, one shape per level: in the badge an outline triangle smeared into the tint and
// a warning read as a broken circle, and a shape of its own keeps an error from being amber's
// only cue. `icon()` takes the `mdi:` form for a glyph the shared map does not name.
const LEVEL_ICONS = Object.freeze({
  error: 'mdi:alert-octagon', warning: 'mdi:alert', warn: 'mdi:alert', debug: 'bug-outline',
});

/** The level a screen reader says first; sighted users read it from the icon's colour. */
function levelLabel(level) {
  if (level === 'error') return t('Error');
  if (level === 'warn') return t('Warning');
  return t('Info');
}

/** A log timestamp (`2026-11-16 10:00:00,123`) as an ISO date for `<time datetime>`, or null. */
function isoTime(timestamp) {
  if (!timestamp) return null;
  const date = new Date(String(timestamp).replace(' ', 'T').replace(',', '.'));
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
}

/** The moment a reset started the timeline, as a clock time — with its date once that is not today. */
function resetLabel(since) {
  const date = new Date(since);
  const language = currentLanguage();
  if (date.toDateString() === new Date().toDateString()) {
    return date.toLocaleTimeString(language, { hour: '2-digit', minute: '2-digit' });
  }
  return date.toLocaleString(language, {
    day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
  });
}

/**
 * Render the latest real device log entries as a timeline. The header's first line
 * carries the title, its count and the window the list covers (**Last 24 hours**,
 * or **Since 14:32** after a reset) — the value after the title, the way the
 * inventory card beside it heads its own; the second line holds what the list is
 * scoped to — `deviceName`, or the whole fleet (**All devices**) while nothing is
 * selected — so a long device name has the row to itself.
 * The quiet actions close the card in a footer under the timeline, where they stay
 * at hand however long the list grows. `since` replaces the default 24 hours with
 * everything from that moment on (a reset), and the footer offers **Reset** (start
 * again from now) plus, while reset, the way back to 24 hours.
 *
 * @param {{ events: Array<{ line: string, deviceName?: string, count?: number }>, deviceName?: string|null,
 *   since?: number|null, onOpenLogs?: () => void, onReset?: () => void, onShowWindow?: () => void }} data
 */
export function eventList({ events, deviceName, since = null, onOpenLogs, onReset, onShowWindow }) {
  const windowLabel = since !== null
    ? t('Since {time}').replace('{time}', resetLabel(since))
    : t('Last 24 hours');
  // The footer's actions, in the order a reset undoes what the user set.
  const canRestore = since !== null && onShowWindow;
  const actions = html`
    ${canRestore ? button({
      label: t('Last 24 hours'), variant: 'quiet', className: 'haui-event-restore',
      title: t('Show the last 24 hours again'), onClick: onShowWindow,
    }) : nothing}
    ${onReset ? button({
      label: t('Reset'), variant: 'quiet', className: 'haui-event-reset',
      title: t('Show only events from now on'), onClick: onReset,
    }) : nothing}
    ${onOpenLogs ? button({
      label: t('Logs'), variant: 'quiet', className: 'haui-event-logs', onClick: onOpenLogs,
    }) : nothing}`;
  // A list nobody gave an action to keeps no empty band; the footer is only the controls'.
  const footer = canRestore || onReset || onOpenLogs
    ? html`<footer class="haui-event-footer">${actions}</footer>`
    : nothing;
  // The second line names the device that scopes the timeline; the count and the window the list
  // covers follow the title, so both cards on the dashboard read title then value.
  const scope = html`<span class="haui-event-scope${deviceName ? '' : ' is-all'}">${
    deviceName || t('All devices')}</span>`;
  return html`<section class="haui-event-list">
    <header>${sectionHeading({
      title: t('Latest events'),
      className: 'haui-section-heading',
      badge: html`${events.length ? countBadge(events.length) : nothing}<span class="haui-event-window">${
        windowLabel}</span>`,
    })}<div class="haui-event-bar">${scope}</div>
    </header>
    ${events.length ? html`<ol role="list" tabindex="0" aria-label=${t('Latest events')}>
      ${events.map((event) => {
        const parsed = parseEvent(event.line);
        const level = parsed.level === 'warning' ? 'warn' : parsed.level;
        const device = event.deviceName || deviceName || '';
        const count = event.count || 1;
        // An exception's traceback belongs in Logs; the timeline keeps its first line.
        return html`<li class=${`haui-event-${level}`}>
          <span class="haui-event-node">${icon(LEVEL_ICONS[level] || 'info')}</span>
          <div class="haui-event-copy"><p><span class="haui-sr-only">${levelLabel(level)}: </span>${parsed.message.split('\n')[0]}</p>
            <div class="haui-event-meta">${device ? html`<span class="haui-event-device">${device}</span>` : nothing}<time datetime=${isoTime(parsed.timestamp) ?? nothing}>${
              parsed.timestamp ? relativeTime(parsed.timestamp) : t('Unknown')}</time>${count > 1
              ? html`<span class="haui-event-repeat" title=${t('Repeated {count} times').replace('{count}', String(count))}><span aria-hidden="true">×${count}</span><span class="haui-sr-only">${
                t('Repeated {count} times').replace('{count}', String(count))}</span></span>`
              : nothing}</div></div>
        </li>`;
      })}
    </ol>` : emptyState({
      title: since !== null ? t('No events since the reset') : t('No events yet'),
      iconName: 'check', className: 'haui-empty-state-horizontal',
    })}
    ${footer}
  </section>`;
}
