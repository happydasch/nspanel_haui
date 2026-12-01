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

test('the current step is marked and the time left is estimated', () => {
  const root = render(updateProgress({ progress: progress('transferring'), now: at(300), label: 'Display update' }));
  const bar = root.querySelector('[role="progressbar"]');

  assert.equal(bar.getAttribute('aria-label'), 'Display update');
  assert.equal(bar.getAttribute('aria-valuenow'), '33');
  assert.equal(root.querySelector('[aria-current="step"]').textContent.trim(), 'Transferring');
  assert.match(root.textContent, /About 10 min left/);
});

test('the estimate stops short of done until the device confirms', () => {
  const root = render(updateProgress({ progress: progress('verifying'), now: at(1200), label: 'Update' }));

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

test('a display transfer counts the bytes the panel acknowledged', () => {
  const root = render(updateProgress({
    progress: progress('transferring', {
      byte_progress: true,
      transferred_bytes: 3_110_400,
      total_bytes: 12_441_600,
      remaining_seconds: 40,
      measured_at: new Date(at(300)).toISOString(),
    }),
    now: at(300),
    label: 'Display update',
  }));

  assert.equal(root.querySelector('[role="progressbar"]').getAttribute('aria-valuenow'), '25');
  assert.match(root.textContent, /5 min running/);
  assert.match(root.textContent, /About 40s left/);
});

test('a measured remaining time counts down between two polls', () => {
  const root = render(updateProgress({
    progress: progress('transferring', {
      byte_progress: true,
      transferred_bytes: 6_220_800,
      total_bytes: 12_441_600,
      remaining_seconds: 60,
      measured_at: new Date(at(300)).toISOString(),
    }),
    now: at(320),
    label: 'Display update',
  }));

  assert.match(root.textContent, /About 40s left/);
});

test('no remaining time is shown before the panel reports a rate', () => {
  const root = render(updateProgress({
    progress: progress('transferring', { byte_progress: true }),
    now: at(20),
    label: 'Display update',
  }));

  assert.match(root.textContent, /20s/);
  assert.doesNotMatch(root.textContent, /left|min/);
  // The bar has no bytes to follow yet, so it is the model's, not a claim.
  assert.ok(Number(root.querySelector('[role="progressbar"]').getAttribute('aria-valuenow')) < 95);
});

test('a display transfer with every byte acknowledged waits for the confirmation', () => {
  const root = render(updateProgress({
    progress: progress('transferring', {
      byte_progress: true,
      transferred_bytes: 12_441_600,
      total_bytes: 12_441_600,
      remaining_seconds: 0,
      measured_at: new Date(at(50)).toISOString(),
    }),
    now: at(52),
    label: 'Display update',
  }));

  assert.equal(root.querySelector('[role="progressbar"]').getAttribute('aria-valuenow'), '95');
  assert.match(root.textContent, /Restarting and checking/);
});

test('a transfer that outlasts its measured remaining time says it is taking longer', () => {
  const root = render(updateProgress({
    progress: progress('transferring', {
      byte_progress: true,
      transferred_bytes: 6_220_800,
      total_bytes: 12_441_600,
      remaining_seconds: 0,
      measured_at: new Date(at(120)).toISOString(),
    }),
    now: at(120),
    label: 'Display update',
  }));

  assert.match(root.textContent, /Taking longer than usual/);
});
