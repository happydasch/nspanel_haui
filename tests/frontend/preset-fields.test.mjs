import './support/browser.mjs';

import { test } from 'node:test';
import assert from 'node:assert/strict';

import { renderOptionField } from '../../custom_components/nspanel_haui/frontend/form-fields.js';
import { render } from './support/render.mjs';
import { byRole, byText } from './support/queries.mjs';

/** The options the cover, fan and light pages serve for their value buttons. */
const COUNT = {
  key: 'preset_count',
  kind: 'select',
  default: '5',
  choices: [{ value: '' }, { value: '1' }, { value: '3' }, { value: '5' }],
};
const POSITIONS = {
  key: 'position_presets',
  kind: 'list_ints',
  default: [],
  min: 0,
  max: 100,
  label: 'Position presets',
  description: 'Positions the value buttons apply, in percent.',
  presets: { unit: '%', spread: [0, 100], count_key: 'preset_count', kelvin_key: null },
};
const TEMPERATURES = {
  key: 'color_temp_presets',
  kind: 'list_ints',
  default: [],
  min: 1500,
  max: 9000,
  label: 'Color temperature presets',
  presets: { unit: 'K', spread: null, count_key: 'preset_count', kelvin_key: 'show_kelvin' },
};
const SHOW_KELVIN = { key: 'show_kelvin', kind: 'bool', default: true };

function host(options, data = {}) {
  return {
    _editingPanel: { index: 0, data: { type: 'cover', ...data } },
    _descriptor: () => ({ options }),
    updates: 0,
    requestUpdate() { this.updates++; },
  };
}

/** Fill a field the way a browser does, then re-render what the editor shows. */
function type(input, value) {
  input.value = value;
  input.dispatchEvent(new Event('input'));
}

function show(h, opt, currentValue) {
  return render(renderOptionField(h, opt, currentValue));
}

test('the buttons each get a field, with the fallback value as its placeholder', () => {
  const h = host([COUNT, POSITIONS]);
  const container = show(h, POSITIONS, []);

  const third = byRole(container, 'textbox', { name: 'Button 3' });
  assert.equal(third.getAttribute('placeholder'), '50');
  assert.equal(third.getAttribute('max'), '100');
  assert.equal(byRole(container, 'textbox', { name: 'Button 5' }).getAttribute('placeholder'), '100');
  assert.ok(byText(container, '%', { exact: false }));
});

test('a typed value keeps its slot, and an empty slot stays a hole', () => {
  const h = host([COUNT, POSITIONS]);
  const container = show(h, POSITIONS, []);

  type(byRole(container, 'textbox', { name: 'Button 3' }), '80');
  assert.deepEqual(h._editingPanel.data.position_presets, [null, null, 80]);

  type(byRole(container, 'textbox', { name: 'Button 1' }), '10');
  assert.deepEqual(h._editingPanel.data.position_presets, [10, null, 80]);
});

test('the count decides how many fields the row has', () => {
  const one = show(host([COUNT, POSITIONS], { preset_count: '1' }), POSITIONS, []);
  // one field, on the button the display puts in the middle of the column
  assert.equal(byRole(one, 'textbox', { name: 'Button 3' }).getAttribute('placeholder'), '50');
  assert.equal(byRole(one, 'textbox', { name: 'Button 1' }), null);

  const none = show(host([COUNT, POSITIONS], { preset_count: '' }), POSITIONS, [40]);
  assert.equal(byRole(none, 'textbox', { name: 'Button 1' }), null);
  assert.ok(byText(none, 'No value buttons: choose how many above.'));
});

test('a three-button row is numbered with the buttons it lands on', () => {
  const three = show(host([COUNT, POSITIONS], { preset_count: '3' }), POSITIONS, []);

  assert.equal(byRole(three, 'textbox', { name: 'Button 1' }).getAttribute('placeholder'), '0');
  assert.equal(byRole(three, 'textbox', { name: 'Button 3' }).getAttribute('placeholder'), '50');
  assert.equal(byRole(three, 'textbox', { name: 'Button 5' }).getAttribute('placeholder'), '100');
  // the buttons a shorter row leaves out carry nothing
  assert.equal(byRole(three, 'textbox', { name: 'Button 2' }), null);
  assert.equal(byRole(three, 'textbox', { name: 'Button 4' }), null);
});

test('the values a panel already has survive a row that shows no buttons', () => {
  const h = host([COUNT, POSITIONS], { preset_count: '' });

  show(h, POSITIONS, [40, 90]);

  assert.deepEqual(h._editingPanel.data.position_presets, [40, 90]);
});

test('colour temperatures are typed in mireds while the panel shows them so', () => {
  const h = host([COUNT, SHOW_KELVIN, TEMPERATURES], { show_kelvin: false });
  const container = show(h, TEMPERATURES, [2700]);

  const first = byRole(container, 'textbox', { name: 'Button 1' });
  assert.equal(first.value, '370');
  assert.equal(first.getAttribute('min'), '111');
  assert.equal(first.getAttribute('max'), '667');
  assert.ok(byText(container, 'Mired'));

  // what is typed in mireds is saved in kelvin, the unit the panel works in
  type(byRole(container, 'textbox', { name: 'Button 2' }), '370');
  assert.deepEqual(h._editingPanel.data.color_temp_presets, [2700, 2703]);
});

test('colour temperatures are typed in kelvin while the panel shows them so', () => {
  const container = show(host([COUNT, SHOW_KELVIN, TEMPERATURES]), TEMPERATURES, [2700]);

  assert.equal(byRole(container, 'textbox', { name: 'Button 1' }).value, '2700');
  assert.ok(byText(container, 'K'));
});

test('a value a rule rejects reads under its own field', () => {
  const container = render(
    renderOptionField(host([COUNT, POSITIONS]), POSITIONS, [120], {
      entries: new Map([[0, { error: 'Use 100 or less' }]]),
    }),
  );

  assert.equal(byRole(container, 'alert').textContent.trim(), 'Use 100 or less');
  assert.equal(byRole(container, 'textbox', { name: 'Button 1' }).value, '120');
});
