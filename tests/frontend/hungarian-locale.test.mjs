import './support/browser.mjs';

import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { fetchTranslations, getLanguage, t } from '../../custom_components/nspanel_haui/frontend/localize.js';
import { LOCALE_OPTIONS } from '../../custom_components/nspanel_haui/frontend/constants.js';

test('Hungarian HA language loads the real editor catalog', async () => {
  for (const language of ['hu', 'hu-HU', 'hu_HU', 'HU-hu']) {
    assert.equal(getLanguage({ language }), 'hu');
  }
  assert.ok(LOCALE_OPTIONS.some(({ value, label }) => value === 'hu_HU' && label === 'Magyar'));
  const catalog = JSON.parse(await readFile(new URL('../../custom_components/nspanel_haui/haui/locale/hu.json', import.meta.url), 'utf8'));
  await fetchTranslations({ editor: { translations: async (language) => {
    assert.equal(language, 'hu');
    return catalog.text;
  } } }, getLanguage({ language: 'hu' }));
  assert.equal(t('Settings'), 'Beállítások');
  assert.equal(t('Save'), 'Mentés');
});
