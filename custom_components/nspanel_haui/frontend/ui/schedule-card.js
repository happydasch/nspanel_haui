// @ts-check
import { html, nothing } from '../lit-import.js';
import { t } from '../localize.js';
import { badge, statusDot } from './badge.js';
import { iconButton } from './button.js';
import { icon } from './icon.js';
import { sectionHeading } from './surface.js';
import { scheduleWindowLabel } from './schedule-editor.js';
import { deviceConnectionState } from '../device-status.js';

/** One day of the rail, in minutes. */
export const MINUTES_IN_DAY = 1440;

/* A window narrower than this carries no text of its own: it would be clipped. */
const LABEL_MINUTES = 180;

/**
 * Minutes of the local day as the clock time the schedule editor writes, e.g.
 * `22:00`. A value past midnight wraps, so tomorrow morning's 07:00 reads 07:00.
 *
 * @param {number} minutes
 */
export function clockLabel(minutes) {
  const value = ((Math.round(minutes) % MINUTES_IN_DAY) + MINUTES_IN_DAY) % MINUTES_IN_DAY;
  return `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`;
}

/**
 * What one window does to the panel, read from the entry's own settings: a
 * window that turns the screen off, one that dims the brightness, one that sets
 * a brightness, and one that only changes the sound.
 *
 * @param {any} entry
 */
export function windowTone(entry) {
  if (!entry) return 'unknown';
  if (entry.display_off === true) return 'off';
  if (entry.brightness_dim != null && entry.auto_dimming !== false) return 'dim';
  if (entry.brightness != null) return 'lit';
  return 'silent';
}

/**
 * Where one window sits on the day, as minutes from its start to its end. A
 * window whose end is earlier than its start runs past midnight, so it is two
 * spans; an entry that does not apply today has none.
 *
 * @param {{ start: number|null, end: number|null }|null} window
 * @returns {{ from: number, to: number }[]}
 */
export function windowSpans(window) {
  const { start, end } = window || {};
  if (start == null || end == null || start === end) return [];
  const clamp = (minutes) => Math.min(MINUTES_IN_DAY, Math.max(0, minutes));
  if (start < end) return [{ from: clamp(start), to: clamp(end) }];
  return [
    { from: clamp(start), to: MINUTES_IN_DAY },
    { from: 0, to: clamp(end) },
  ].filter((span) => span.to > span.from);
}

/**
 * What an entry changes, in the words the row's summary and the next line read;
 * a value the entry leaves empty follows the device settings.
 *
 * @param {any} entry
 */
export function windowSummary(entry) {
  if (!entry) return t('Device settings');
  const parts = [];
  if (entry.display_off === true) parts.push(t('Screen off'));
  if (entry.brightness != null) {
    parts.push(t('Brightness {value}%').replace('{value}', String(entry.brightness)));
  }
  // Dimming off keeps the display at that brightness: the dimmed value an
  // entry still holds does not apply.
  if (entry.auto_dimming === false) parts.push(t('No dimming'));
  else if (entry.brightness_dim != null) {
    parts.push(t('Dimmed {value}%').replace('{value}', String(entry.brightness_dim)));
  }
  if (entry.sound === false) parts.push(t('Silent'));
  return parts.length ? parts.join(' · ') : t('Device settings');
}

/** The short label a wide enough window carries inside itself. @param {string} tone @param {any} entry */
function blockLabel(tone, entry) {
  if (tone === 'off') return t('Screen off');
  if (tone === 'dim') {
    return entry?.brightness_dim != null
      ? t('Dimmed {value}%').replace('{value}', String(entry.brightness_dim))
      : t('Dimmed');
  }
  if (tone === 'lit') {
    return entry?.brightness != null
      ? t('Brightness {value}%').replace('{value}', String(entry.brightness))
      : t('Brightness');
  }
  // A window with no brightness of its own changes the sound, the dimming or
  // nothing at all: the summary already says which of those it is.
  return windowSummary(entry);
}

/** A moment on the rail as the rail's own percentage. @param {number} minutes */
const percent = (minutes) => `${(minutes / MINUTES_IN_DAY) * 100}%`;

/**
 * One window's blocks on the rail, one per span of the day. A window wide
 * enough carries its own short label; the row's summary says the same in words
 * for a screen reader either way.
 *
 * @param {{ start: number|null, end: number|null }} window
 * @param {any} entry
 */
function windowBlocks(window, entry) {
  const tone = windowTone(entry);
  return windowSpans(window).map((span) => html`<span
    class=${`haui-schedule-block is-${tone}`}
    style=${`--from: ${percent(span.from)}; --to: ${percent(span.to - span.from)}`}
  >${tone === 'off' ? icon('displayOff') : nothing}${
    span.to - span.from >= LABEL_MINUTES ? html`<span class="haui-schedule-block-label">${
      blockLabel(tone, entry)}</span>` : nothing}</span>`);
}

/**
 * The sun ticks of one window: where a boundary is a sun event rather than a
 * clock time, so the rail says why the window moves with the season.
 *
 * @param {{ start: number|null, end: number|null }} window
 * @param {any} entry
 */
function sunTicks(window, entry) {
  const sun = (/** @type {any} */ value) => value === 'sunrise' || value === 'sunset';
  return [
    sun(entry?.start) && window.start != null ? window.start : null,
    sun(entry?.end) && window.end != null ? window.end : null,
  ].filter((minutes) => minutes != null).map((minutes) => html`<span
    class="haui-schedule-sun" style=${`--at: ${percent(/** @type {number} */ (minutes))}`}
    title=${t('Sun boundary')}>${icon('brightness')}</span>`);
}

/**
 * One device's rail: its windows, the sun boundaries, the marker of the day's
 * moment, or the reason there is nothing to draw, and the control that opens
 * the settings its entries live in.
 *
 * @param {{ name: string, device: any, status: any }} item
 * @param {((name: string) => void)|null} onEdit
 */
function scheduleRow(item, onEdit) {
  const snapshot = item.status?.schedule || null;
  const entries = Array.isArray(item.device?.config?.schedule) ? item.device.config.schedule : [];
  const windows = snapshot?.windows || [];
  const displayName = item.device?.friendlyName || item.name;
  const { tone, label } = deviceConnectionState(item.status);
  const summary = !snapshot
    ? t('Schedule not read: the device is not running')
    : windows.length
      ? windows.map((/** @type {any} */ window, /** @type {number} */ index) => {
        const entry = entries[index] || null;
        const windowText = window.start == null
          ? t('Inactive today')
          : `${clockLabel(window.start)}–${clockLabel(window.end)}`;
        return `${scheduleWindowLabel(entry || {})} ${windowText} · ${windowSummary(entry)}`;
      }).join('; ')
      : t('No schedule: the device settings apply all day');
  return html`<li class=${`haui-schedule-row ${!snapshot ? 'is-unknown' : ''}`}>
    <div class="haui-schedule-who">
      ${statusDot(tone, label)}
      <span class="haui-schedule-name">${displayName}</span>
    </div>
    <div class="haui-schedule-track" aria-hidden="true">
      ${windows.length ? windows.map((/** @type {any} */ window, /** @type {number} */ index) => html`
        ${windowBlocks(window, entries[index])}${sunTicks(window, entries[index])}`) : nothing}
      ${!snapshot ? html`<span class="haui-schedule-note">${t('Unknown')}</span>`
        : !windows.length ? html`<span class="haui-schedule-note">${t('Device settings')}</span>` : nothing}
      ${snapshot && windows.length ? html`<span
        class=${`haui-schedule-now ${snapshot.applying != null ? '' : 'is-idle'}`}
        style=${`--at: ${percent(snapshot.now)}`}></span>` : nothing}
    </div>
    <span class="haui-sr-only">${summary}</span>
    ${onEdit ? iconButton({
      label: t('Edit schedule for {name}').replace('{name}', displayName),
      iconName: 'edit',
      className: 'haui-schedule-edit',
      onClick: () => onEdit(item.name),
    }) : nothing}
  </li>`;
}

/**
 * The moment the fleet's next boundary falls on, and what it does, gathered
 * from every device that has a schedule: the same moment on several devices
 * reads once.
 *
 * @param {Array<{ name: string, device: any, status: any }>} devices
 */
export function nextChange(devices) {
  const changes = devices.map((item) => {
    const next = item.status?.schedule?.next;
    if (!next) return null;
    const entries = Array.isArray(item.device?.config?.schedule) ? item.device.config.schedule : [];
    return {
      at: next.at,
      name: item.device?.friendlyName || item.name,
      what: next.starts ? windowSummary(entries[next.window]) : t('Device settings'),
    };
  }).filter(Boolean);
  if (!changes.length) return null;
  const first = changes.reduce((earliest, change) => (change.at < earliest.at ? change : earliest));
  const same = changes.filter((change) => change.at === first.at);
  const actions = [...new Set(same.map((change) => change.what))];
  return {
    at: first.at,
    names: same.map((change) => change.name),
    what: actions.length === 1 ? actions[0] : actions.join(' · '),
  };
}

/**
 * Fleet's schedule: one 24-hour rail per device, so the day of every panel reads
 * against the others — who goes dark, and where one panel is the odd one out.
 * Every figure comes from the hub (`status.schedule`) and the entry's own saved
 * settings; the rail itself is decorative and repeats in each row's summary.
 * With `onEdit`, each row closes with the control that opens that device's
 * schedule.
 *
 * @param {{ devices: Array<{ name: string, device: any, status: any }>, className?: string,
 *   onEdit?: ((name: string) => void)|null }} data
 */
export function scheduleCard({ devices, className = '', onEdit = null }) {
  const snapshots = devices.map((item) => item.status?.schedule).filter(Boolean);
  const now = snapshots.length ? snapshots[0].now : null;
  const active = snapshots.filter((snapshot) => snapshot.applying != null).length;
  const next = nextChange(devices);
  // A boundary after today's midnight reads as tomorrow's clock time.
  const atLabel = !next ? ''
    : next.at >= MINUTES_IN_DAY
      ? t('Tomorrow {time}').replace('{time}', clockLabel(next.at))
      : clockLabel(next.at);
  return html`<section class=${`haui-schedule-card ${className}`.trim()} aria-labelledby="haui-schedule-heading">
    <header class="haui-schedule-head">
      ${sectionHeading({
        title: t('Today'),
        subtitle: now == null ? nothing : t('Now {time}').replace('{time}', clockLabel(now)),
        className: 'haui-section-heading haui-schedule-heading',
        titleId: 'haui-schedule-heading',
      })}
      ${active ? badge(t('{count} in a window').replace('{count}', String(active)), 'neutral') : nothing}
      ${next ? html`<p class="haui-schedule-next">
        ${t('Next {time}').replace('{time}', atLabel)} · ${next.names.join(', ')} · ${next.what}
      </p>` : nothing}
    </header>
    <div class="haui-schedule-ticks" aria-hidden="true">
      <span></span>
      <div class="haui-schedule-scale">${[0, 6, 12, 18, 24].map((hour) => html`<span>${
        String(hour).padStart(2, '0')}</span>`)}</div>
    </div>
    <ul class="haui-schedule-rows" role="list">${devices.map((item) => scheduleRow(item, onEdit))}</ul>
    <footer class="haui-schedule-footer">
      <ul class="haui-schedule-legend" role="list">
        <li><span class="haui-schedule-swatch is-off"></span>${t('Screen off')}</li>
        <li><span class="haui-schedule-swatch is-dim"></span>${t('Dimmed')}</li>
        <li><span class="haui-schedule-swatch is-lit"></span>${t('Brightness')}</li>
        <li><span class="haui-schedule-swatch is-silent"></span>${t('Silent')}</li>
        <li><span class="haui-schedule-swatch is-none"></span>${t('Device settings')}</li>
        <li>${icon('brightness')}${t('Sun boundary')}</li>
      </ul>
    </footer>
  </section>`;
}
