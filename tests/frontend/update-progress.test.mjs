import './support/browser.mjs';

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { render } from './support/render.mjs';

import { updateProgress } from '../../custom_components/nspanel_haui/frontend/ui/update-progress.js';

const START = Date.parse('2026-11-13T12:00:00Z');
const at = (seconds) => START + seconds * 1000;
const progress = (phase, extra = {}) => ({
  phase,
  started_at: new Date(START).toISOString(),
  phase_started_at: new Date(START).toISOString(),
  expected_seconds: 900,
  ...extra,
});

test('the current step is marked and a firmware install counts down', () => {
  const root = render(updateProgress({
    progress: progress('transferring', { countdown: true }),
    now: at(300),
    label: 'Firmware update',
  }));
  const bar = root.querySelector('[role="progressbar"]');

  assert.equal(bar.getAttribute('aria-label'), 'Firmware update');
  assert.equal(bar.getAttribute('aria-valuenow'), '33');
  assert.equal(root.querySelector('[aria-current="step"]').textContent.trim(), 'Transferring');
  assert.match(root.textContent, /About 10 min left/);
});

test('the countdown stops short of done until the device confirms', () => {
  const root = render(updateProgress({
    progress: progress('verifying', { countdown: true }), now: at(1200), label: 'Update',
  }));

  assert.equal(root.querySelector('[role="progressbar"]').getAttribute('aria-valuenow'), '95');
  assert.match(root.textContent, /Taking longer than usual/);
  assert.equal(root.querySelector('[aria-current="step"]').textContent.trim(), 'Restarting and checking');
});

test('a finished update is complete', () => {
  const root = render(updateProgress({ progress: progress('done'), now: at(600), label: 'Update' }));

  assert.equal(root.querySelector('[role="progressbar"]').getAttribute('aria-valuenow'), '100');
  assert.equal(root.querySelector('[aria-current="step"]').textContent.trim(), 'Done');
});

test('a failed update says so in text', () => {
  const root = render(updateProgress({ progress: progress('failed'), now: at(600), label: 'Update' }));

  assert.equal(root.querySelector('[role="progressbar"]'), null);
  assert.match(root.textContent, /The update failed/);
});

test('nothing shows before an install starts', () => {
  assert.equal(render(updateProgress({ progress: null, label: 'Update' })).textContent.trim(), '');
  assert.equal(render(updateProgress({ progress: progress('scheduled'), label: 'Update' })).textContent.trim(), '');
});

test('a display install shows the elapsed time, not the yardstick', () => {
  const root = render(updateProgress({
    progress: progress('transferring', { countdown: false }),
    now: at(20),
    label: 'Display update',
  }));

  assert.match(root.textContent, /20s/);
  assert.doesNotMatch(root.textContent, /left|min/);
  // The bar follows the yardstick until the display reboots; it is not a claim.
  assert.ok(Number(root.querySelector('[role="progressbar"]').getAttribute('aria-valuenow')) < 95);
});

test('a display install past the yardstick only says how long it ran', () => {
  const root = render(updateProgress({
    progress: progress('transferring', { countdown: false }),
    now: at(1000),
    label: 'Display update',
  }));

  assert.match(root.textContent, /16 min running/);
  assert.doesNotMatch(root.textContent, /Taking longer than usual/);
});

test('an install that outlasts its countdown says it is taking longer', () => {
  const root = render(updateProgress({
    progress: progress('transferring', { countdown: true, expected_seconds: 60 }),
    now: at(120),
    label: 'Firmware update',
  }));

  assert.match(root.textContent, /Taking longer than usual/);
});
