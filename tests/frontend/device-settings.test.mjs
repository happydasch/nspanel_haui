import './support/browser.mjs';

import { test } from 'node:test';
import assert from 'node:assert/strict';

import '../../custom_components/nspanel_haui/frontend/haui-editor.js';
import { DEVICE_CONFIG_DEFAULTS } from '../../custom_components/nspanel_haui/frontend/constants.js';
import {
  SETTINGS_SECTIONS, settingsSection,
} from '../../custom_components/nspanel_haui/frontend/device-settings-sections.js';
import { mount, render } from './support/render.mjs';

/** A settings instance without Lit's update cycle, rendered on demand. */
function settings(props = {}) {
  const events = [];
  const dlg = document.createElement('nspanel-device-settings');
  Object.assign(dlg, {
    requestUpdate() {}, dispatchEvent(event) { events.push(event); return true; },
  }, props);
  return { dlg, events };
}

test('the landing shows one tile per settings group and no field', () => {
  const config = { ...DEVICE_CONFIG_DEFAULTS };
  const { dlg } = settings({ config, _deviceConfigForm: config });
  const root = render(dlg.render());

  const tiles = [...root.querySelectorAll('[data-settings-tile]')];
  assert.deepEqual(tiles.map((tile) => tile.dataset.settingsTile), SETTINGS_SECTIONS.map((entry) => entry.key));
  // A tile is one button whose name is the group, with what the group holds under it.
  for (const [index, tile] of tiles.entries()) {
    assert.equal(tile.tagName, 'BUTTON');
    const name = SETTINGS_SECTIONS[index].label();
    assert.ok(tile.textContent.includes(name), `${name} tile names its group`);
    assert.ok(tile.textContent.includes(SETTINGS_SECTIONS[index].summary(config, {})), `${name} tile carries a value line`);
  }
  // Only the grid is on the landing: no group's fields are in the form.
  assert.equal(root.querySelector('#device-config-form input, #device-config-form select'), null);
  assert.equal(root.querySelector('#dc-brightness'), null);
});

test('the landing shows the values on every tile or on none of them', () => {
  const config = { ...DEVICE_CONFIG_DEFAULTS };
  const tiles = (props) => [...render(settings({ config, _deviceConfigForm: config, ...props }).dlg.render())
    .querySelectorAll('[data-settings-tile]')];

  // One flag for the whole landing: a group never decides for itself.
  assert.deepEqual(tiles({ _valuesHidden: false }).map((tile) => tile.classList.contains('is-name-only')),
    SETTINGS_SECTIONS.map(() => false));
  const hidden = tiles({ _valuesHidden: true });
  assert.deepEqual(hidden.map((tile) => tile.classList.contains('is-name-only')),
    SETTINGS_SECTIONS.map(() => true));
  // What a name-only tile no longer shows stays reachable in its tooltip.
  const hardware = SETTINGS_SECTIONS.find((entry) => entry.key === 'hardware');
  const tile = hidden.find((entry) => entry.dataset.settingsTile === 'hardware');
  assert.equal(tile.getAttribute('title'), `${hardware.label()} · ${hardware.summary(config, {})}`);
});

test('one group whose values do not fit takes them off the whole landing, and back', async () => {
  const config = { ...DEVICE_CONFIG_DEFAULTS };
  // happy-dom has no layout, so the resize signal is the only way to drive the measurement.
  const observers = [];
  const RealResizeObserver = globalThis.ResizeObserver;
  globalThis.ResizeObserver = class {
    constructor(callback) { this.callback = callback; observers.push(this); }
    observe() {}
    disconnect() {}
  };
  try {
    const element = await mount('nspanel-device-settings', { config, _deviceConfigForm: config });
    const line = (key) => element.shadowRoot
      .querySelector(`[data-settings-tile="${key}"] .haui-settings-tile-text`);
    const tile = (key) => element.shadowRoot.querySelector(`[data-settings-tile="${key}"]`);
    const widths = (values) => {
      for (const [width, key] of values) {
        Object.defineProperty(line(key), 'scrollWidth', { value: width, configurable: true });
        Object.defineProperty(line(key), 'clientWidth', { value: 320, configurable: true });
      }
      observers.at(-1).callback();
    };

    // The hardware tile's line needs more room than the sidebar holds: no tile keeps its
    // values, not even the ones that would have fitted.
    widths([[420, 'hardware'], [220, 'general']]);
    await element.updateComplete;
    assert.ok(tile('hardware').classList.contains('is-name-only'));
    assert.ok(tile('general').classList.contains('is-name-only'));
    // A wider sidebar fits them all again.
    widths([[220, 'hardware']]);
    await element.updateComplete;
    assert.equal(tile('hardware').classList.contains('is-name-only'), false);
    assert.equal(tile('general').classList.contains('is-name-only'), false);
    element.remove();
  } finally {
    globalThis.ResizeObserver = RealResizeObserver;
  }
});

test('one crowded tile means the landing has no room for any group values', async () => {
  const { tileValuesOverflow } = await import('../../custom_components/nspanel_haui/frontend/ui/settings-tile.js');
  const tile = (key, scrollWidth, clientWidth) => ({
    dataset: { settingsTile: key },
    querySelector: (selector) => (selector === '.haui-settings-tile-text' ? { scrollWidth, clientWidth } : null),
  });
  const root = (tiles) => ({ querySelectorAll: (selector) => (selector === '[data-settings-tile]' ? tiles : []) });

  // Room for every line keeps the values; a single line that needs more takes them off all.
  assert.equal(tileValuesOverflow(root([tile('general', 220, 320), tile('hardware', 318, 320)])), false);
  assert.equal(tileValuesOverflow(root([tile('general', 220, 320), tile('hardware', 420, 320)])), true);
  // A tile without a value line is never crowded, and neither is one that is not rendered.
  assert.equal(tileValuesOverflow(root([{ dataset: { settingsTile: 'screen' }, querySelector: () => null }])), false);
  assert.equal(tileValuesOverflow({ querySelectorAll: () => [] }), false);
  assert.equal(tileValuesOverflow(null), false);
});

test('a tile click asks the shell for that group', () => {
  const config = { ...DEVICE_CONFIG_DEFAULTS };
  const { dlg, events } = settings({ config, _deviceConfigForm: config });
  const root = render(dlg.render());

  root.querySelector('[data-settings-tile="screen"]')
    .dispatchEvent(new Event('click', { bubbles: true }));

  assert.equal(events.at(-1).type, 'section-change');
  assert.deepEqual(events.at(-1).detail, { section: 'screen' });
});

test('a group page renders only its own fields', () => {
  const config = { ...DEVICE_CONFIG_DEFAULTS };
  const section = (key) => render(settings({ config, _deviceConfigForm: config, section: key }).dlg.render());

  const screen = section('screen');
  assert.ok(screen.querySelector('#dc-brightness'));
  // The schedule is part of Screen: its entries close the group's page.
  assert.ok(screen.querySelector('#panel-schedule_add'));
  assert.equal(screen.querySelector('#panel-gesture_add'), null);
  assert.equal(screen.querySelector('#dc-log_level'), null);
  assert.equal(screen.querySelector('[data-settings-tile]'), null);

  const advanced = section('advanced');
  assert.ok(advanced.querySelector('#dc-log_level'));
  assert.equal(advanced.querySelector('#dc-brightness'), null);

  const gestures = section('gestures');
  assert.ok(gestures.querySelector('#panel-gesture_add'));
  assert.equal(gestures.querySelector('#panel-schedule_add'), null);
});

test('hardware entity buttons expose an offline relay fallback choice', () => {
  const config = {
    ...DEVICE_CONFIG_DEFAULTS,
    use_relay_left: false,
    button_left_offline_relay: 'both',
  };
  const root = render(settings({
    config, _deviceConfigForm: config, section: 'hardware',
  }).dlg.render());
  const fallback = root.querySelector('#dc-button_left_offline_relay');
  assert.ok(fallback);
  assert.deepEqual([...fallback.options].map((option) => option.value), [
    'none', 'left', 'right', 'both',
  ]);
  assert.ok(fallback.querySelector('option[value="both"]').hasAttribute('selected'));
  assert.equal(root.querySelector('#dc-button_right_offline_relay'), null);
});

test('an unknown group is a bug, not a blank page', () => {
  assert.throws(() => settingsSection('nope'), /Unknown device settings section: nope/);
  const config = { ...DEVICE_CONFIG_DEFAULTS };
  const { dlg } = settings({ config, _deviceConfigForm: config, section: 'nope' });
  assert.throws(() => dlg.render(), /Unknown device settings section: nope/);
});
test('an untitled panel is named by its type, not by its key', () => {
  const clock = { key: 'clock_0', type: 'clock', items: [] };
  const weather = { key: 'weather_0', type: 'weather', items: [] };
  const panelTypes = [
    { type_key: 'clock', label: 'Clock' },
    { type_key: 'weather', label: 'Weather' },
  ];
  const config = { ...DEVICE_CONFIG_DEFAULTS, home_panel: 'clock_0' };

  // The tile line and the pills both carry the name the hub shows.
  assert.equal(settingsSection('home').summary(config, { panels: [clock, weather], panelTypes }), 'Clock · 0 idle panels');
  const root = render(settings({
    config, _deviceConfigForm: config, section: 'home',
    panels: [clock, weather], panelTypes,
  }).dlg.render());
  const homePill = root.querySelector('.haui-pill');
  assert.equal(homePill.textContent.trim(), 'Clock');
  assert.equal(root.querySelector('#dc-idle-panels option[value="weather_0"]').textContent, 'Weather');
});

test('a device without panels says so instead of drawing an empty picker', () => {
  const config = { ...DEVICE_CONFIG_DEFAULTS };
  const root = render(settings({ config, _deviceConfigForm: config, section: 'home', panels: [] }).dlg.render());

  // Neither role has anything to offer, and the usual hints talk about a first
  // navigation panel and an idle cycle that do not exist: name what is missing.
  assert.equal(root.querySelector('#dc-home-panel'), null);
  assert.equal(root.querySelector('#dc-idle-panels'), null);
  const notices = [...root.querySelectorAll('.haui-field-hint.is-persistent')].map((hint) => hint.textContent.trim());
  assert.deepEqual(notices, [
    'This device has no panels yet. Add a panel, then set the home panel here.',
    'This device has no panels yet. Add a panel, then set the idle panels here.',
  ]);
  // The tile that opens the group says it too, without an idle count.
  assert.equal(settingsSection('home').summary(config, { panels: [] }), 'No panels yet');
});

test('the General group edits the theme choice in the settings draft', () => {
  const config = { ...DEVICE_CONFIG_DEFAULTS };
  const { dlg } = settings({
    config, _deviceConfigForm: config, section: 'general',
    builtinThemes: { dark: {}, light: {}, black: {} },
    customThemes: { evening: { name: 'Evening' } },
  });
  const root = render(dlg.render());

  // The hub's built-in and custom themes are the list's options.
  const theme = root.querySelector('#dc-theme_id');
  assert.deepEqual([...theme.options].map((option) => [option.value, option.textContent.trim()]), [
    ['dark', 'Dark Color'], ['light', 'Light Color'], ['black', 'Black'], ['evening', 'Evening'],
  ]);

  theme.value = 'evening';
  theme.dispatchEvent(new Event('change', { bubbles: true }));
  assert.equal(dlg._deviceConfigForm.theme_id, 'evening');
});

test('the theme select keeps the stored theme while the library is still loading', () => {
  const config = { ...DEVICE_CONFIG_DEFAULTS, theme_id: 'black' };
  const root = render(settings({ config, _deviceConfigForm: config, section: 'general' }).dlg.render());

  const theme = root.querySelector('#dc-theme_id');
  assert.deepEqual([...theme.options].map((option) => option.value), ['black']);
  assert.equal(theme.value, 'black');
});
test('the General group offers one time format and one date format', () => {
  // Two format fields: no retired layout select, and no date level to pick.
  const config = { ...DEVICE_CONFIG_DEFAULTS };
  const { dlg } = settings({ config, _deviceConfigForm: config, section: 'general' });
  const root = render(dlg.render());

  for (const id of ['dc-time_format', 'dc-date_format']) {
    const select = root.querySelector(`#${id}`);
    assert.ok(select, `${id} is in the General group`);
    // The first entry is Default, so an untouched setting says what it means.
    assert.equal([...select.options][0].value, '', `${id} starts at Default`);
  }
  assert.equal(root.querySelector('#dc-date_format_locale'), null);
  assert.equal(root.querySelector('#dc-clock_date_level'), null);
  const presets = [...root.querySelector('#dc-date_format').options].map((option) => option.value);
  assert.ok(presets.includes('%d.%m.'), 'the date format can hold a day and month');
});


test('an empty brightness field names the brightness the panel uses', () => {
  const config = { ...DEVICE_CONFIG_DEFAULTS, brightness: null, brightness_dim: null };
  const root = render(settings({
    config, _deviceConfigForm: config, section: 'screen',
    deviceBrightness: { full: 62, dimmed: 15 },
  }).dlg.render());

  assert.equal(root.querySelector('#dc-brightness').placeholder, 'Panel: 62');
  assert.equal(root.querySelector('#dc-brightness_dim').placeholder, 'Panel: 15');
});

test('a brightness field without a panel reading has no placeholder', () => {
  const config = { ...DEVICE_CONFIG_DEFAULTS, brightness: 80, brightness_dim: null };
  const root = render(settings({ config, _deviceConfigForm: config, section: 'screen' }).dlg.render());

  assert.equal(root.querySelector('#dc-brightness').value, '80');
  assert.equal(root.querySelector('#dc-brightness_dim').placeholder, '');
});
