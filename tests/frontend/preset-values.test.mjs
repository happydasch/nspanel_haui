import { test } from 'node:test';
import assert from 'node:assert/strict';

import {
  presetBounds, presetCount, presetSlots, presetUnit, shownValue, spread, storedValue, usedSlots,
} from '../../custom_components/nspanel_haui/frontend/preset-values.js';

// The same cases as tests/test_preset_buttons.py: a slot must carry the number
// the display prints, ties rounded to even like Python's round().

test('spread places the fallbacks over the range, ends included', () => {
  assert.deepEqual(spread(0, 100, 5), [0, 25, 50, 75, 100]);
  // a row may run downward, as a cover's does beside its slider
  assert.deepEqual(spread(100, 0, 5), [100, 75, 50, 25, 0]);
  assert.deepEqual(spread(0, 100, 4), [0, 33, 67, 100]);
  assert.deepEqual(spread(0, 100, 3), [0, 50, 100]);
  // one button is a step in the middle, not a reset to the bottom
  assert.deepEqual(spread(25, 100, 1), [62]);
  assert.deepEqual(spread(25, 100, 5), [25, 44, 62, 81, 100]);
  assert.deepEqual(spread(2000, 6500, 5), [2000, 3125, 4250, 5375, 6500]);
  assert.deepEqual(spread(0, 100, 0), []);
});

const countOption = {
  key: 'preset_count',
  default: '5',
  choices: [{ value: '' }, { value: '1' }, { value: '3' }, { value: '5' }],
};

test('the count option says how many slots the row has', () => {
  assert.equal(presetCount(countOption, {}), 5);
  assert.equal(presetCount(countOption, { preset_count: '3' }), 3);
  assert.equal(presetCount(countOption, { preset_count: '' }), 0);
  // a count above the page's widgets is capped at them
  assert.equal(presetCount(countOption, { preset_count: '7' }), 5);
});

test('a row of fewer buttons spans the column instead of collecting at its top', () => {
  // the same cases as tests/test_preset_buttons.py: the display's button numbers
  assert.deepEqual(usedSlots(5), [0, 1, 2, 3, 4]);
  assert.deepEqual(usedSlots(3), [0, 2, 4]);
  assert.deepEqual(usedSlots(2), [0, 4]);
  assert.deepEqual(usedSlots(4), [0, 1, 3, 4]);
  // a single button sits in the middle, as its one value does in the range
  assert.deepEqual(usedSlots(1), [2]);
  assert.deepEqual(usedSlots(0), []);
});

test('a slot shows its own value, and the value it falls back to', () => {
  const slots = presetSlots([10, null, 80], 3, [0, 100]);

  assert.deepEqual(slots.map((slot) => slot.stored), [10, null, 80]);
  assert.deepEqual(slots.map((slot) => slot.fallback), [0, 50, 100]);
});

test('without a range only the panel values show, and empty slots stay empty', () => {
  const slots = presetSlots([10], 2, null);

  assert.deepEqual(slots, [
    { stored: 10, fallback: null },
    { stored: null, fallback: null },
  ]);
});

test('the unit follows the readout, and the values stay kelvin', () => {
  const opt = { presets: { unit: 'K', kelvin_key: 'show_kelvin' } };
  const options = [{ key: 'show_kelvin', default: true }];

  assert.equal(presetUnit(opt, {}, options), 'K');
  assert.equal(presetUnit(opt, { show_kelvin: false }, options), 'mired');

  assert.equal(shownValue(2700, 'K'), 2700);
  assert.equal(shownValue(2700, 'mired'), 370);
  assert.equal(storedValue('370', 'mired'), 2703);
  assert.equal(storedValue('2700', 'K'), 2700);
  // an emptied field is a hole, and mireds have no zero
  assert.equal(storedValue('', 'K'), null);
  assert.equal(storedValue('0', 'mired'), null);
});

test('the bounds follow the unit the values are typed in', () => {
  const opt = { min: 1500, max: 9000 };

  assert.deepEqual(presetBounds(opt, 'K'), { min: 1500, max: 9000 });
  assert.deepEqual(presetBounds(opt, 'mired'), { min: 111, max: 667 });
  assert.equal(presetBounds({}, 'K'), null);
});
