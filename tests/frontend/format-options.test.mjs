import './support/browser.mjs';

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import {
  dateFormatOptions,
  DEVICE_CONFIG_DEFAULTS,
  displayModelOptions,
  logLevelOptions,
  timeFormatOptions,
} from '../../custom_components/nspanel_haui/frontend/constants.js';

/** The presets Python offers, the list the fixture pins for both sides. */
const PRESETS = JSON.parse(
  readFileSync(new URL('../fixtures/format_presets.json', import.meta.url), 'utf8'),
);

test('the display model dropdown offers the two effective layouts', () => {
  // A US panel mounted landscape is functionally the default landscape layout
  // and is no longer offered separately (see frontend/constants.js).
  assert.deepEqual(
    displayModelOptions().map((o) => o.value),
    ['eu', 'us'],
  );
  // The portrait US model maps to the portrait TFT.
  assert.ok(displayModelOptions().some((o) => o.value === 'us'));
});

test('the presets are the ones Python offers', () => {
  // Same order and values as FORMAT_PRESETS in haui/device_config.py: a user's
  // saved pattern has to read the same in both places.
  const values = (options) => options().map((option) => option.value).filter(Boolean);
  assert.deepEqual(values(timeFormatOptions), PRESETS.time);
  assert.deepEqual(values(dateFormatOptions), PRESETS.date);
});

test('every format list starts at Default', () => {
  // Empty means the locale's own pattern, so the first entry is always Default.
  assert.equal(timeFormatOptions()[0].value, '');
  assert.equal(dateFormatOptions()[0].value, '');
});

test('the device config defaults carry the two format keys', () => {
  assert.equal(DEVICE_CONFIG_DEFAULTS.display_model, 'eu');
  for (const key of ['time_format', 'date_format']) {
    assert.equal(DEVICE_CONFIG_DEFAULTS[key], '', key);
  }
  assert.equal(DEVICE_CONFIG_DEFAULTS.date_format_short, undefined);
  assert.equal(DEVICE_CONFIG_DEFAULTS.clock_date_level, undefined);
  assert.equal(DEVICE_CONFIG_DEFAULTS.date_format_locale, undefined);
  assert.equal(DEVICE_CONFIG_DEFAULTS.idle_panel_extra, '');
  assert.equal(DEVICE_CONFIG_DEFAULTS.stale_data_seconds, 0);
  assert.equal(DEVICE_CONFIG_DEFAULTS.log_level, 'INFO');
  assert.deepEqual(
    logLevelOptions().map((o) => o.value),
    ['CRITICAL', 'ERROR', 'WARNING', 'INFO', 'DEBUG'],
  );
});
