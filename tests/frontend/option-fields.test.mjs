import './support/browser.mjs';

import { test } from 'node:test';
import assert from 'node:assert/strict';

import { renderOptionField } from '../../custom_components/nspanel_haui/frontend/form-fields.js';

/** All functions (event handlers) in a Lit TemplateResult tree, in template order. */
function handlers(v, out = []) {
  if (Array.isArray(v)) v.forEach((x) => handlers(x, out));
  else if (v && v.values) v.values.forEach((x) => handlers(x, out));
  else if (typeof v === 'function') out.push(v);
  return out;
}

function host() {
  return { _editingPanel: { index: 0, data: { title: 'x' } }, updates: 0, requestUpdate() { this.updates++; } };
}

test('an int option stores the parsed number, an empty field unsets it', () => {
  const h = host();
  const [onInput] = handlers(renderOptionField(h, { key: 'timeout', kind: 'int' }, 5));
  onInput({ target: { value: '42' } });
  assert.deepEqual(h._editingPanel.data, { title: 'x', timeout: 42 });
  assert.equal(h.updates, 1);
  onInput({ target: { value: '' } });
  assert.equal(h._editingPanel.data.timeout, undefined);
  assert.equal(JSON.stringify(h._editingPanel.data), '{"title":"x"}');
});

test('a float option stores the parsed float', () => {
  const h = host();
  const [onInput] = handlers(renderOptionField(h, { key: 'ratio', kind: 'float' }, null));
  onInput({ target: { value: '1.5' } });
  assert.equal(h._editingPanel.data.ratio, 1.5);
});

test('a text option stores the raw text', () => {
  const h = host();
  const [onInput] = handlers(renderOptionField(h, { key: 'name', kind: 'str' }, 'a'));
  onInput({ target: { value: 'b' } });
  assert.equal(h._editingPanel.data.name, 'b');
});

test('a number field keeps what is being typed until the field is left', async () => {
  const { renderNumberInput } = await import('../../custom_components/nspanel_haui/frontend/form-fields.js');
  const { noChange } = await import('../../custom_components/nspanel_haui/frontend/lit-import.js');
  const input = { id: 'dc-timeout', value: '', isConnected: true };
  let stored = 10;
  const store = (raw) => { stored = raw === '' ? 0 : Number(raw); };
  const [onInput, onBlur] = handlers(renderNumberInput('dc-timeout', stored, store));

  // Emptying the field stores the minimum, but a render must not write "0" into the box.
  onInput({ target: input });
  assert.equal(stored, 0);
  assert.ok(renderNumberInput('dc-timeout', stored, store).values.includes(noChange));
  // Other number fields still follow their stored value.
  assert.ok(renderNumberInput('dc-other', 5, store).values.includes('5'));

  // Leaving the field hands it back to the stored value.
  onBlur();
  assert.ok(renderNumberInput('dc-timeout', stored, store).values.includes('0'));

  // A field that was removed while it was being typed in is not remembered.
  onInput({ target: input });
  input.isConnected = false;
  assert.ok(renderNumberInput('dc-timeout', stored, store).values.includes('0'));
});

import { colorFieldText } from '../../custom_components/nspanel_haui/frontend/form-fields.js';

test('colour fields show plain colours as #rrggbb and keep templates as written', () => {
  assert.equal(colorFieldText([251, 86, 7]), '#fb5607');
  assert.equal(colorFieldText('#00ff00'), '#00ff00');
  assert.equal(colorFieldText('{{ "red" }}'), '{{ "red" }}');
  assert.equal(colorFieldText(null), '');
});

const background = {
  key: 'background',
  kind: 'select',
  allow_template: true,
  choices: [{ value: 'dark', label: 'Dark Color' }, { value: 'modern', label: 'Modern' }],
};

test('a select that allows templates offers a template field for a non-choice value', () => {
  const h = host();
  const [, onTemplateInput] = handlers(renderOptionField(h, background, "{{ 'dark' }}"));
  onTemplateInput({ target: { value: "{{ 'modern' }}" } });
  assert.equal(h._editingPanel.data.background, "{{ 'modern' }}");
});

test('picking "Template…" clears the value so the template field shows', () => {
  const h = host();
  const [onSelect] = handlers(renderOptionField(h, background, 'dark'));
  onSelect({ target: { value: '__template__' } });
  assert.equal(h._editingPanel.data.background, '');
});

import { render } from './support/render.mjs';
import { byLabel, byRole, byText } from './support/queries.mjs';
import { renderItemEditFields } from '../../custom_components/nspanel_haui/frontend/item-renderers.js';

/** Render a panel option into a container that re-renders on every requestUpdate. */
function mountOption(opt, data, extra = {}) {
  const container = document.createElement('div');
  const h = {
    ...extra,
    _editingPanel: { index: 0, data },
    _openColorPresets: new Set(),
    requestUpdate() { render(renderOptionField(h, opt, h._editingPanel.data[opt.key]), container); },
  };
  h.requestUpdate();
  return { h, container };
}

const accent = { key: 'accent', kind: 'color', label: 'Accent', description: 'Accent of the panel.' };

test('a colour option is a labelled text field with a colour picker and hidden presets', () => {
  const { container } = mountOption(accent, { accent: [255, 120, 0] });
  assert.equal(byLabel(container, 'Accent').value, '#ff7800');
  assert.ok(byRole(container, 'textbox', { name: 'Pick color' }), 'the swatch opens the browser colour picker');
  const toggle = byRole(container, 'button', { name: 'Presets' });
  assert.equal(toggle.getAttribute('aria-expanded'), 'false');
  assert.equal(container.querySelector(`#${toggle.getAttribute('aria-controls')}`).hidden, true);
});

test('the presets toggle shows preset colours, and a picked preset keeps the stored format', () => {
  const { h, container } = mountOption(accent, { accent: [255, 120, 0] });
  byRole(container, 'button', { name: 'Presets' }).click();
  const toggle = byRole(container, 'button', { name: 'Presets' });
  assert.equal(toggle.getAttribute('aria-expanded'), 'true');
  assert.equal(container.querySelector(`#${toggle.getAttribute('aria-controls')}`).hidden, false);
  byRole(container, 'button', { name: '#F44336' }).click();
  assert.deepEqual(h._editingPanel.data.accent, [244, 67, 54]);
  assert.equal(byLabel(container, 'Accent').value, '#f44336');
});

test('typing in a colour option stores the parsed value', () => {
  const { h, container } = mountOption(accent, {});
  const input = byLabel(container, 'Accent');
  input.value = '[1, 2, 3]';
  input.dispatchEvent(new Event('input'));
  input.dispatchEvent(new Event('change'));
  assert.deepEqual(h._editingPanel.data.accent, [1, 2, 3]);
});

test('typing an RGB565 number keeps the typed text and stores the number on change', () => {
  const { h, container } = mountOption(accent, {});
  const input = byLabel(container, 'Accent');
  let typed = '';
  for (const key of '63488') {
    typed += key;
    input.value = typed;
    input.dispatchEvent(new Event('input'));
    assert.equal(input.value, typed);
  }
  input.dispatchEvent(new Event('change'));
  assert.equal(h._editingPanel.data.accent, 63488);
});

// The API serializes an option without choices as `choices: []`, which is no dropdown.
const favourites = {
  key: 'media_favorites',
  kind: 'list_items',
  label: 'Media favorites',
  choices: [],
};

test('a list option whose choices are empty adds a plain entry instead of a dropdown', () => {
  const { h, container } = mountOption(favourites, { media_favorites: [] });
  container.querySelector('.haui-item-add-button').click();
  assert.deepEqual(h._editingPanel.data.media_favorites, ['']);
  assert.equal(container.querySelectorAll('.haui-item-list select').length, 0);
});

test('an entity list option whose choices are empty offers the entity picker', () => {
  const { container } = mountOption(
    { key: 'group_items', kind: 'list_entities', domain: 'media_player', label: 'Group', choices: [] },
    { group_items: ['media_player.kitchen'] },
    { hass: { states: { 'media_player.kitchen': { attributes: {} } } } },
  );
  assert.equal(byRole(container, 'combobox'), container.querySelector('.haui-entity-picker-input'));
  assert.equal(container.querySelectorAll('.haui-item-list select').length, 0);
});

/** Render the inline item editor for one item of a panel with `itemOptions`. */
function mountItemEditor(itemOptions, config, itemType = 'text') {
  const container = document.createElement('div');
  const descriptor = { type_key: 'grid', item_options: itemOptions };
  const h = {
    _editingPanel: { index: 0, data: { type: 'grid' } },
    _editingItem: { optKey: 'entities', index: 0, config, domain: '' },
    _editingItemType: itemType,
    requestUpdate() { render(renderItemEditFields(h, descriptor), container); },
  };
  h.requestUpdate();
  return { h, container };
}

test('an item colour option uses the same colour field as a panel option', () => {
  const { h, container } = mountItemEditor(
    [{ key: 'back_color', kind: 'color', label: 'Background color', description: 'Background of the tile.' }],
    { item: 'Hello', back_color: '#00ff00' },
  );
  assert.equal(byLabel(container, 'Background color').value, '#00ff00');
  const toggles = [...container.querySelectorAll('button[aria-controls]')]
    .filter((button) => button.getAttribute('aria-label') === 'Presets');
  assert.equal(toggles.length, 2, 'the item colour and the item option colour each have presets');
  toggles[1].click();
  const presets = container.querySelector(`#${toggles[1].getAttribute('aria-controls')}`);
  byRole(presets, 'button', { name: '#2196F3' }).click();
  assert.equal(h._editingItem.config.back_color, '#2196F3');
});

test('the next item opens with its colour presets closed', () => {
  const { h, container } = mountItemEditor([], { item: 'Hello' });
  byRole(container, 'button', { name: 'Presets' }).click();
  assert.equal(byRole(container, 'button', { name: 'Presets' }).getAttribute('aria-expanded'), 'true');
  h._editingItem = { optKey: 'entities', index: 1, config: { item: 'World' }, domain: '' };
  h.requestUpdate();
  assert.equal(byRole(container, 'button', { name: 'Presets' }).getAttribute('aria-expanded'), 'false');
});

test('emptying an item number option unsets it instead of storing 0', () => {
  const { h, container } = mountItemEditor(
    [{ key: 'size', kind: 'int', label: 'Size', description: 'Tile size.' }],
    { item: 'Hello', size: 2 },
  );
  const input = byLabel(container, 'Size');
  input.value = '';
  input.dispatchEvent(new Event('input'));
  assert.equal(h._editingItem.config.size, undefined);
});

test('an item takes the decimals its value is drawn with, and an emptied field unsets them', () => {
  const kept = mountEntityItemEditor({ item: 'light.desk', precision: 2 });
  assert.equal(byLabel(kept.container, 'Decimals').value, '2');
  typeInto(byLabel(kept.container, 'Decimals'), '0');
  assert.equal(kept.h._editingItem.config.precision, 0);
  applyItem(kept.container);
  assert.equal(kept.h._itemListData.entities[0].precision, 0);

  const cleared = mountEntityItemEditor({ item: 'light.desk', precision: 2 });
  typeInto(byLabel(cleared.container, 'Decimals'), '');
  assert.equal('precision' in cleared.h._editingItem.config, false);
});

test('every item field shows its description', () => {
  const { container } = mountItemEditor([], { item: 'Hello' });
  const hints = [...container.querySelectorAll('.haui-field-hint')].map((hint) => hint.textContent);
  for (const start of ['Custom display name', 'An MDI icon name', 'A CSS hex color', 'A display value', 'An attribute name', 'The key of a popup']) {
    assert.ok(hints.some((hint) => hint.startsWith(start)), `missing hint: ${start}`);
  }
});

test('the advanced item fields fold behind a native disclosure', () => {
  const { container } = mountItemEditor([], { item: 'Hello' });
  const summary = byText(container, 'Advanced');
  assert.equal(summary.closest('summary')?.parentElement?.tagName, 'DETAILS');
});

test('an action item passes what is typed into Action data as service_data', () => {
  const { h, container } = mountItemEditor([], { item: 'action:light/turn_on' }, 'action');
  const data = byLabel(container, 'Action data');
  assert.equal(data.tagName, 'TEXTAREA', 'the action data field is the action item\'s data box');
  typeInto(data, '{"brightness": 255}');
  assert.deepEqual(h._editingItem.config, { item: 'action:light/turn_on', service_data: { brightness: 255 } });
});

/** Render the inline item editor for an entity item; `hass` has the entity's state. */
function mountEntityItemEditor(config, { itemOptions = [], state = 'on' } = {}) {
  const container = document.createElement('div');
  const descriptor = { type_key: 'grid', item_options: itemOptions };
  const h = {
    hass: { states: { 'light.desk': { state, attributes: { friendly_name: 'Desk' } } } },
    renderRoot: container,
    _editingPanel: { index: 0, data: { type: 'grid' } },
    _itemListData: { entities: [{ ...config }] },
    _editingItem: { optKey: 'entities', index: 0, config: { ...config }, domain: '' },
    _editingItemType: 'entity_id',
    requestUpdate() { render(renderItemEditFields(h, descriptor), container); },
  };
  h.requestUpdate();
  return { h, container };
}

/** The "One value / Per state" switch of a field. */
function modeButton(container, field, mode) {
  const group = container.querySelector(`[role="group"][aria-label="Values of ${field}"]`);
  return group && byRole(group, 'button', { name: mode });
}

function typeInto(input, value) {
  input.value = value;
  input.dispatchEvent(new Event('input'));
}

/** Apply the item: Home Assistant's `ha-button` has no native button role here. */
function applyItem(container) {
  [...container.querySelectorAll('ha-button')].find((b) => b.textContent.trim() === 'Apply').click();
}

test('an entity item gives its name one value per state, starting with the current state', () => {
  const { h, container } = mountEntityItemEditor({ item: 'light.desk', name: 'Desk' });
  assert.equal(modeButton(container, 'Name', 'One value').getAttribute('aria-pressed'), 'true');

  modeButton(container, 'Name', 'Per state').click();
  assert.equal(modeButton(container, 'Name', 'Per state').getAttribute('aria-pressed'), 'true');
  assert.equal(byRole(container, 'textbox', { name: 'Name for state on' }).value, 'Desk');

  byRole(container, 'button', { name: '+ Add state' }).click();
  typeInto(byRole(container, 'textbox', { name: 'Name for state new state' }), 'Desk is off');
  typeInto([...container.querySelectorAll('li input[aria-label="State"]')][1], 'off');
  assert.deepEqual(h._editingItem.config.name, { on: 'Desk', off: 'Desk is off' });

  applyItem(container);
  assert.deepEqual(h._itemListData.entities[0], { item: 'light.desk', name: { on: 'Desk', off: 'Desk is off' } });
});

test('icons saved per state open as rows, and one value keeps the current state\'s icon', () => {
  const { h, container } = mountEntityItemEditor(
    { item: 'light.desk', icon: { off: 'mdi:lightbulb-outline', on: 'mdi:lightbulb' } },
    { state: 'on' },
  );
  assert.equal(modeButton(container, 'Icon', 'Per state').getAttribute('aria-pressed'), 'true');
  assert.equal(byRole(container, 'textbox', { name: 'Icon for state off' }).value, 'mdi:lightbulb-outline');

  modeButton(container, 'Icon', 'One value').click();
  assert.equal(h._editingItem.config.icon, 'mdi:lightbulb');
  assert.equal(byLabel(container, 'Icon').value, 'mdi:lightbulb');
});

test('a tile colour option takes a colour per state in its colour field', () => {
  const { h, container } = mountEntityItemEditor({ item: 'light.desk' }, {
    itemOptions: [{ key: 'back_color', kind: 'color', label: 'Background color', description: 'Background of the tile.' }],
  });
  modeButton(container, 'Background color', 'Per state').click();
  const field = byRole(container, 'textbox', { name: 'Background color for state on' });
  field.value = '#00ff00';
  field.dispatchEvent(new Event('change'));
  assert.deepEqual(h._editingItem.config.back_color, { on: '#00ff00' });
});

test('a state without a value is not saved, and an item without states offers no values per state', () => {
  const { h, container } = mountEntityItemEditor({ item: 'light.desk' });
  modeButton(container, 'Value', 'Per state').click();
  assert.deepEqual(h._editingItem.config.value, {});
  applyItem(container);
  assert.deepEqual(h._itemListData.entities[0], { item: 'light.desk' });

  const text = mountItemEditor([], { item: 'Hello' });
  assert.equal(modeButton(text.container, 'Name', 'Per state'), null);
});

test('an option narrowed by another one is on the form beside it only', async () => {
  const { optionShown } = await import('../../custom_components/nspanel_haui/frontend/form-fields.js');
  const season = {
    key: 'background_season',
    kind: 'select',
    default: 'auto',
    show_if: { background: ['seasonal'] },
  };
  const background = { key: 'background', kind: 'select', default: 'dark' };
  const options = [background, season];

  // The panel's own value decides, and an unset one takes the default it declares.
  assert.equal(optionShown(season, { background: 'seasonal' }, options), true);
  assert.equal(optionShown(season, { background: 'light' }, options), false);
  assert.equal(optionShown(season, {}, options), false);
  // A template may render the mode, which the form cannot resolve here.
  assert.equal(optionShown(season, { background: "{{ 'seasonal' if is_state('sun.sun', 'below_horizon') else 'dusk' }}" }, options), true);
  // An option narrowed by nothing is always shown.
  assert.equal(optionShown(background, {}, options), true);
});
