// @ts-check
import './support/browser.mjs';

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { render } from './support/render.mjs';

import {
  clockLabel,
  nextChange,
  scheduleCard,
  windowSpans,
  windowSummary,
  windowTone,
} from '../../custom_components/nspanel_haui/frontend/ui/schedule-card.js';

/** One device as Fleet builds it: its saved settings, and the hub's reading. */
function device(name, { entries = [], schedule = null, connected = true } = {}) {
  return {
    name,
    device: { friendlyName: name, config: { schedule: entries } },
    status: { connected, schedule },
  };
}

const window_ = (start, end, holds = false) => ({ start, end, holds });

const entry = (fields = {}) => ({ start: '22:00', end: '07:00', sound: true, display_off: true, ...fields });

const snapshot = (fields = {}) => ({ now: 21 * 60 + 40, windows: [], applying: null, next: null, ...fields });

const textOf = (template) => render(template).textContent;

test('clockLabel writes a moment of the day, wrapping past midnight', () => {
  assert.equal(clockLabel(0), '00:00');
  assert.equal(clockLabel(22 * 60), '22:00');
  assert.equal(clockLabel(60 + 5), '01:05');
  // Tomorrow morning's 07:00 in minutes of today.
  assert.equal(clockLabel(24 * 60 + 7 * 60), '07:00');
});

test('windowSpans splits a window that runs past midnight', () => {
  assert.deepEqual(windowSpans(window_(22 * 60, 7 * 60)), [
    { from: 22 * 60, to: 24 * 60 },
    { from: 0, to: 7 * 60 },
  ]);
  assert.deepEqual(windowSpans(window_(17 * 60, 22 * 60)), [{ from: 17 * 60, to: 22 * 60 }]);
});

test('windowSpans draws nothing for a window that does not apply today', () => {
  assert.deepEqual(windowSpans(window_(null, null)), []);
  assert.deepEqual(windowSpans(window_(22 * 60, 22 * 60)), []);
});

test('windowTone follows what the entry sets', () => {
  assert.equal(windowTone(entry()), 'off');
  assert.equal(windowTone(entry({ display_off: false })), 'silent');
  assert.equal(windowTone(entry({ display_off: false, brightness: 60 })), 'lit');
  assert.equal(windowTone(entry({ display_off: false, brightness: 60, brightness_dim: 10 })), 'dim');
  // A window that does not dim keeps the full brightness its entry sets.
  assert.equal(windowTone(entry({
    display_off: false, brightness: 60, brightness_dim: 10, auto_dimming: false,
  })), 'lit');
});

test('windowSummary names what an entry changes', () => {
  assert.equal(textOf(windowSummary(entry())), 'Screen off');
  assert.match(textOf(windowSummary(entry({ brightness: 60, display_off: false, sound: false }))), /60%/);
  assert.match(textOf(windowSummary(entry({ display_off: false, sound: false }))), /Silent/);
  // An entry that sets nothing follows the device settings.
  assert.equal(textOf(windowSummary(entry({ display_off: false }))), 'Device settings');
  // Dimming off is said, and the dimmed brightness it still holds is not.
  const noDimming = textOf(windowSummary(entry({
    display_off: false, brightness: 60, brightness_dim: 10, auto_dimming: false,
  })));
  assert.match(noDimming, /No dimming/);
  assert.doesNotMatch(noDimming, /Dimmed 10%/);
});

test('the card draws one rail per device', () => {
  const html = render(scheduleCard({
    devices: [
      device('Kitchen', { entries: [entry()], schedule: snapshot({ windows: [window_(22 * 60, 7 * 60, true)], applying: 0 }) }),
      device('Hallway', { schedule: snapshot() }),
    ],
  }));

  assert.equal(html.querySelectorAll('.haui-schedule-row').length, 2);
  assert.equal(html.querySelectorAll('.haui-schedule-block').length, 2);
  assert.equal(html.querySelectorAll('.haui-schedule-swatch').length, 5);
});

test('a window that only switches dimming off says so instead of reading as silent', () => {
  const labelsFor = (/** @type {any} */ one) => Array.from(render(scheduleCard({
    devices: [device('Kitchen', {
      entries: [one],
      schedule: snapshot({ windows: [window_(22 * 60, 7 * 60, true)], applying: 0 }),
    })],
  })).querySelectorAll('.haui-schedule-block-label')).map((node) => node.textContent);

  assert.deepEqual(labelsFor(entry({ display_off: false, auto_dimming: false })), ['No dimming']);
  assert.deepEqual(labelsFor(entry({ display_off: false, sound: false })), ['Silent']);
});


test('a row says what its windows do in words, for a screen reader', () => {
  const html = render(scheduleCard({
    devices: [device('Kitchen', {
      entries: [entry()],
      schedule: snapshot({ windows: [window_(22 * 60, 7 * 60, true)], applying: 0 }),
    })],
  }));

  const summary = html.querySelector('.haui-sr-only')?.textContent || '';
  assert.match(summary, /22:00 → 07:00/);
  assert.match(summary, /Screen off/);
});

test('a device without a schedule reads as the device settings', () => {
  const text = textOf(scheduleCard({ devices: [device('Hallway', { schedule: snapshot() })] }));

  assert.match(text, /No schedule: the device settings apply all day/);
});

test('a device whose schedule was not read says so instead of inventing windows', () => {
  const html = render(scheduleCard({
    devices: [device('Attic', { entries: [entry()], schedule: null, connected: false })],
  }));

  assert.match(html.textContent || '', /Schedule not read/);
  assert.equal(html.querySelectorAll('.haui-schedule-block').length, 0);
});

test('the header counts the devices inside a window', () => {
  const text = textOf(scheduleCard({
    devices: [
      device('Kitchen', { schedule: snapshot({ windows: [window_(22 * 60, 7 * 60, true)], applying: 0 }) }),
      device('Attic', { schedule: snapshot() }),
    ],
  }));

  assert.match(text, /1 in a window/);
  assert.match(text, /Now 21:40/);
});

test('nextChange takes the earliest moment and groups the devices on it', () => {
  const change = nextChange([
    device('Kitchen', {
      entries: [entry()],
      schedule: snapshot({ next: { at: 22 * 60, window: 0, starts: true } }),
    }),
    device('Attic', {
      entries: [entry()],
      schedule: snapshot({ next: { at: 22 * 60, window: 0, starts: true } }),
    }),
    device('Bedroom', {
      entries: [entry()],
      schedule: snapshot({ next: { at: 23 * 60, window: 0, starts: true } }),
    }),
  ]);

  assert.equal(change?.at, 22 * 60);
  assert.deepEqual(change?.names, ['Kitchen', 'Attic']);
  assert.equal(textOf(change?.what), 'Screen off');
});

test('the header closes with the next boundary, and tomorrow when it is not today', () => {
  const html = render(scheduleCard({
    devices: [device('Kitchen', {
      entries: [entry()],
      schedule: snapshot({ next: { at: 24 * 60 + 7 * 60, window: 0, starts: false } }),
    })],
  }));

  const text = html.textContent || '';
  assert.match(text, /Next/);
  assert.match(text, /Tomorrow 07:00/);
  assert.match(text, /Kitchen/);
  // The boundary belongs to the title band, so the card ends with its legend.
  assert.ok(html.querySelector('.haui-schedule-head .haui-schedule-next'));
  assert.equal(html.querySelectorAll('.haui-schedule-footer .haui-schedule-next').length, 0);
});

test('each row closes with the control that opens its schedule', () => {
  const edited = [];
  const html = render(scheduleCard({
    devices: [device('Kitchen', { schedule: snapshot() }), device('Attic', { schedule: snapshot() })],
    onEdit: (name) => edited.push(name),
  }));

  const buttons = [...html.querySelectorAll('.haui-schedule-edit')];
  assert.equal(buttons.length, 2);
  // The accessible name says which device the control edits.
  assert.match(buttons[0].getAttribute('aria-label') || '', /Kitchen/);
  buttons[1].click();
  assert.deepEqual(edited, ['Attic']);
});

test('a card without an edit action shows no control, so the row stays text', () => {
  const html = render(scheduleCard({ devices: [device('Kitchen', { schedule: snapshot() })] }));

  assert.equal(html.querySelectorAll('.haui-schedule-edit').length, 0);
});
