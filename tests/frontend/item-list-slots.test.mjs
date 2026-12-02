// @ts-check
import './support/browser.mjs';

import { beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';
import { resetBrowser } from './support/browser.mjs';
import { render } from './support/render.mjs';
import { renderItemListField } from '../../custom_components/nspanel_haui/frontend/item-renderers.js';

beforeEach(resetBrowser);

/** A panel editor host whose item list is the field under test. */
function host(items = [], listKey = 'items') {
  return {
    _itemListData: { [listKey]: items.map((item) => ({ item })) },
    _editingItem: null,
    updates: 0,
    requestUpdate() {
      this.updates += 1;
    },
  };
}

/** An item list rendered into the document, as the panel editor shows it. */
function field(instance, option = {}, listKey = 'items') {
  const container = render(
    renderItemListField(instance, { key: listKey, kind: 'item_list', label: 'Items', ...option }, []),
  );
  document.body.append(container);
  return container;
}

const rows = (container) => [...container.querySelectorAll('.haui-item-list-row')];

const removeButton = (container, index) => rows(container)[index].querySelector('.haui-item-row-remove');

/** The list's add control: the button the editor renders under the rows. */
const hasAddButton = (container) => container.querySelector('.haui-item-add-button') !== null;

test('a fixed list opens with a place for every slot, the unused ones skip', () => {
  const instance = host(['light.a']);

  const container = field(instance, { slots: 3 });

  assert.equal(rows(container).length, 3);
  // The unused places are skip entries, so nothing has to be added by hand.
  assert.deepEqual(instance._itemListData.items, [
    { item: 'light.a' },
    { item: null },
    { item: null },
  ]);
});

test('a capped list of places offers nothing more to add', () => {
  const capped = field(host(['light.a']), { slots: 2, max_items: 2 });

  assert.equal(hasAddButton(capped), false);
});

test('a paged list of places still adds the item that starts the next page', () => {
  const paged = field(host(['light.a', 'light.b']), { slots: 2 });

  assert.equal(rows(paged).length, 2);
  assert.equal(hasAddButton(paged), true);
});

test('emptying a place keeps the places around it', () => {
  const instance = host(['light.a', 'light.b', 'light.c']);

  const container = field(instance, { slots: 3 });
  removeButton(container, 1).click();

  assert.deepEqual(instance._itemListData.items, [
    { item: 'light.a' },
    { item: null },
    { item: 'light.c' },
  ]);
});

test('a list without slots closes the gap when a row is removed', () => {
  const instance = host(['light.a', 'light.b']);

  const container = field(instance);
  removeButton(container, 0).click();

  assert.deepEqual(instance._itemListData.items, [{ item: 'light.b' }]);
});
