import './support/browser.mjs';

import { test } from 'node:test';
import assert from 'node:assert/strict';

import {
  contentPages,
  isContentPage,
  renderContentPagesField,
} from '../../custom_components/nspanel_haui/frontend/content-pages.js';
import { render, settle } from './support/render.mjs';

const OPTION = {
  key: 'pages',
  kind: 'list_content',
  label: 'Pages',
  description: 'A page per entry: a text, or a picture from an address or a file.',
};

/** The option with the per-page sizes the descriptor carries, as the API serves them. */
const SIZE_OPTION = {
  ...OPTION,
  choices: [
    { value: 'auto', label: 'Auto' },
    { value: '3', label: 'Large' },
    { value: '1', label: 'Small' },
  ],
};

/** A panel editor holding one panel's data, with the API client the field calls. */
function host(data = {}) {
  return {
    _editingPanel: { index: -1, data: { ...data } },
    updates: 0,
    requestUpdate() {
      this.updates += 1;
    },
    api: {
      images: {
        upload: async (file) => ({ url: `/api/nspanel_haui/image/${file.name}` }),
      },
    },
  };
}

/** The button whose text is `label`, the "+ " prefix of an add row included. */
function button(root, label) {
  return [...root.querySelectorAll('button')].find((node) => node.textContent.trim() === `+ ${label}`);
}

test('the stored entries are the pages, an empty one dropped, a text keeping its lines', () => {
  assert.deepEqual(
    contentPages([
      { type: 'text', text: 'Doors are locked.\nBins go out.' },
      { type: 'image', image: '  ' },
      { type: 'image', image: '/local/hallway.jpg' },
    ]),
    [
      { type: 'text', text: 'Doors are locked.\nBins go out.' },
      { type: 'image', image: '/local/hallway.jpg' },
    ],
  );
});

test('a value that is no list of entries holds no pages', () => {
  assert.deepEqual(contentPages(undefined), []);
  assert.deepEqual(contentPages('Doors are locked.'), []);
  assert.deepEqual(contentPages([{ item: 'light.hall' }, 'text: x']), []);
});

test('only an entry of one of the two kinds is a page', () => {
  assert.equal(isContentPage({ type: 'text', text: 'x' }), true);
  assert.equal(isContentPage({ type: 'image', image: 'x' }), true);
  assert.equal(isContentPage({ item: 'light.hall' }), false);
  assert.equal(isContentPage('image: /local/x.jpg'), false);
});

test('a page whose size is not one the option offers reads as the automatic one', () => {
  const editor = host({ pages: [{ type: 'text', text: 'x', size: '9' }] });
  const root = render(renderContentPagesField(editor, SIZE_OPTION, editor._editingPanel.data.pages));

  assert.deepEqual(pickedSize(root, 0), ['auto']);
});

test('opening a saved panel shows its pages and stores the entries the editor edits', () => {
  const editor = host({ pages: [{ type: 'image', image: '/local/hallway.jpg' }] });

  render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));

  assert.deepEqual(editor._editingPanel.data.pages, [
    { type: 'image', image: '/local/hallway.jpg' },
  ]);
});

test('a panel with no pages yet starts on the ones its type declares', () => {
  const editor = host({});
  const demo = [
    { type: 'text', text: 'Your own page of text.' },
    { type: 'image', image: '/local/hallway.jpg' },
  ];

  render(renderContentPagesField(editor, { ...OPTION, default: demo }, undefined));

  assert.deepEqual(editor._editingPanel.data.pages, demo);
});

test('a panel that saved no pages keeps the empty field it was given', () => {
  const editor = host({ pages: [] });

  const root = render(
    renderContentPagesField(editor, { ...OPTION, default: [{ type: 'text', text: 'demo' }] }, []),
  );

  assert.deepEqual(editor._editingPanel.data.pages, []);
  assert.match(root.textContent, /No pages yet/);
});

test('each page shows its own heading and field', () => {
  const editor = host({
    pages: [
      { type: 'text', text: 'Doors are locked.' },
      { type: 'image', image: '/local/hallway.jpg' },
    ],
  });

  const root = render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));

  assert.deepEqual(
    [...root.querySelectorAll('.haui-item-list-row label')].map((node) => node.textContent.trim()),
    ['Page 1 (text)', 'Page 2 (picture)'],
  );
  assert.equal(root.querySelectorAll('textarea').length, 1);
  assert.equal(root.querySelectorAll('input[type=file]').length, 1);
});

test('the add buttons append a text page and a picture page', () => {
  const editor = host({ pages: [] });
  const root = render(renderContentPagesField(editor, OPTION, []));

  button(root, 'Add text page').click();
  assert.deepEqual(editor._editingPanel.data.pages, [{ type: 'text', text: '' }]);

  const added = render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));
  button(added, 'Add picture page').click();
  assert.deepEqual(editor._editingPanel.data.pages, [
    { type: 'text', text: '' },
    { type: 'image', image: '' },
  ]);
});

test('the field counts its pages, and an added one changes the count', () => {
  const editor = host({
    pages: [
      { type: 'text', text: 'Doors are locked.' },
      { type: 'image', image: '/local/hallway.jpg' },
    ],
  });
  const root = render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));
  assert.equal(root.querySelector('.haui-badge-count').textContent.trim(), '2');

  const added = render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));
  button(added, 'Add text page').click();
  const after = render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));
  assert.equal(after.querySelector('.haui-badge-count').textContent.trim(), '3');
});

test('a page moves up and down, and the ends stop the move', () => {
  const editor = host({
    pages: [
      { type: 'text', text: 'first' },
      { type: 'text', text: 'second' },
    ],
  });
  const root = render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));

  assert.equal(root.querySelectorAll('button[aria-label="Move up"]')[0].disabled, true);
  root.querySelectorAll('button[aria-label="Move down"]')[0].click();

  assert.deepEqual(editor._editingPanel.data.pages, [
    { type: 'text', text: 'second' },
    { type: 'text', text: 'first' },
  ]);
});

test('a page is removed, and typing stores what the field holds', () => {
  const editor = host({
    pages: [
      { type: 'text', text: 'first' },
      { type: 'image', image: '' },
    ],
  });
  const root = render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));

  const address = root.querySelector('input[type=text]');
  address.value = '/local/hallway.jpg';
  address.dispatchEvent(new Event('input'));
  assert.equal(editor._editingPanel.data.pages[1].image, '/local/hallway.jpg');

  root.querySelectorAll('button[aria-label="Remove"]')[0].click();
  assert.deepEqual(editor._editingPanel.data.pages, [
    { type: 'image', image: '/local/hallway.jpg' },
  ]);
});

test('typing a text stores it in its page', () => {
  const editor = host({ pages: [{ type: 'text', text: '' }] });
  const root = render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));
  const area = root.querySelector('textarea');

  area.value = 'Doors are locked.';
  area.dispatchEvent(new Event('input'));

  assert.deepEqual(editor._editingPanel.data.pages, [
    { type: 'text', text: 'Doors are locked.' },
  ]);
});

/** The sizes a page's select shows as selected: happy-dom's `select.value` is stale. */
function pickedSize(root, index) {
  const select = root.querySelectorAll('select')[index];
  return [...select.options].filter((o) => o.hasAttribute('selected')).map((o) => o.value);
}

test('a text page offers the sizes the option declares, automatic first', () => {
  const editor = host({ pages: [{ type: 'text', text: 'Doors are locked.' }] });
  const root = render(
    renderContentPagesField(editor, SIZE_OPTION, editor._editingPanel.data.pages),
  );

  const select = root.querySelector('select');
  assert.deepEqual(
    [...select.options].map((option) => [option.value, option.textContent.trim()]),
    [['auto', 'Auto'], ['3', 'Large'], ['1', 'Small']],
  );
  // A page that pinned nothing reads as the automatic size.
  assert.deepEqual(pickedSize(root, 0), ['auto']);
});

test('picking a size stores it on its page, and Auto takes it away again', () => {
  const editor = host({
    pages: [
      { type: 'text', text: 'Doors are locked.' },
      { type: 'text', text: 'Bins go out.' },
    ],
  });
  let root = render(renderContentPagesField(editor, SIZE_OPTION, editor._editingPanel.data.pages));

  const select = root.querySelectorAll('select')[1];
  select.value = '1';
  select.dispatchEvent(new Event('change'));

  assert.deepEqual(editor._editingPanel.data.pages, [
    { type: 'text', text: 'Doors are locked.' },
    { type: 'text', text: 'Bins go out.', size: '1' },
  ]);

  root = render(renderContentPagesField(editor, SIZE_OPTION, editor._editingPanel.data.pages));
  assert.deepEqual(pickedSize(root, 1), ['1']);

  const back = root.querySelectorAll('select')[1];
  back.value = 'auto';
  back.dispatchEvent(new Event('change'));

  assert.deepEqual(editor._editingPanel.data.pages, [
    { type: 'text', text: 'Doors are locked.' },
    { type: 'text', text: 'Bins go out.' },
  ]);
});

test('a page keeps its size while its text changes', () => {
  const editor = host({ pages: [{ type: 'text', text: 'Bins go out.', size: '3' }] });
  const root = render(renderContentPagesField(editor, SIZE_OPTION, editor._editingPanel.data.pages));

  const area = root.querySelector('textarea');
  area.value = 'Bins go out on Tuesday.';
  area.dispatchEvent(new Event('input'));

  assert.deepEqual(editor._editingPanel.data.pages, [
    { type: 'text', text: 'Bins go out on Tuesday.', size: '3' },
  ]);
});
test('a picked picture file is uploaded and its address kept in the page', async () => {
  const editor = host({ pages: [{ type: 'image', image: '' }] });
  const root = render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));
  const picker = root.querySelector('input[type=file]');
  Object.defineProperty(picker, 'files', { value: [new File(['x'], 'hallway.jpg')] });

  picker.dispatchEvent(new Event('change'));
  await settle();

  assert.deepEqual(editor._editingPanel.data.pages, [
    { type: 'image', image: '/api/nspanel_haui/image/hallway.jpg' },
  ]);
  assert.equal(editor._contentPageUpload, null);
});

test('a picture that could not be uploaded says why and keeps the address', async () => {
  const editor = host({ pages: [{ type: 'image', image: '/local/hallway.jpg' }] });
  editor.api.images.upload = async () => {
    throw new Error('The picture is larger than the 4 MiB a picture may be');
  };
  const root = render(renderContentPagesField(editor, OPTION, editor._editingPanel.data.pages));
  const picker = root.querySelector('input[type=file]');
  Object.defineProperty(picker, 'files', { value: [new File(['x'], 'plan.png')] });

  picker.dispatchEvent(new Event('change'));
  await settle();

  assert.deepEqual(editor._editingPanel.data.pages, [
    { type: 'image', image: '/local/hallway.jpg' },
  ]);
  assert.equal(editor._contentPageUpload.error, 'The picture is larger than the 4 MiB a picture may be');
});

test('a save sends the pages the editor holds', async () => {
  const { buildPanelConfig } = await import('../../custom_components/nspanel_haui/frontend/crud.js');
  const pages = [
    { type: 'text', text: 'Doors are locked.' },
    { type: 'image', image: '/local/hallway.jpg' },
  ];

  const config = buildPanelConfig(
    { type: 'info', key: 'info_0', title: 'House Rules', show_in_navigation: true, pages },
    { options: [{ key: 'pages', kind: 'list_content' }] },
  );

  assert.deepEqual(config.pages, pages);
});
