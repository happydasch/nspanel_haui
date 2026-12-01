import './support/browser.mjs';

import { test } from 'node:test';
import assert from 'node:assert/strict';

import '../../custom_components/nspanel_haui/frontend/haui-editor.js';
import { HauiDialog } from '../../custom_components/nspanel_haui/frontend/dialogs/haui-dialog.js';
import { createApiClient } from '../../custom_components/nspanel_haui/frontend/api/client.js';
import { NSPanelEditor } from '../../custom_components/nspanel_haui/frontend/app/shell.js';

import { hexToRgb565 } from '../../custom_components/nspanel_haui/frontend/color-utils.js';
import { openThemeSidebar, saveTheme } from '../../custom_components/nspanel_haui/frontend/theme-editor.js';
import { filterLogEntries, logEntries, logText } from '../../custom_components/nspanel_haui/frontend/dialogs/logs.js';

const DIALOGS = [
  'nspanel-panel-editor',
  'nspanel-dialog-confirm',
  'nspanel-device-settings',
  'nspanel-backup-sidebar',
  'nspanel-updates-sidebar',
  'nspanel-logs-sidebar',
  'nspanel-theme-sidebar',
];

/** A dialog instance without Lit's constructor (which needs a real DOM), recording its events. */
function dialog(tag, props = {}) {
  const dlg = document.createElement(tag);
  const events = [];
  Object.assign(dlg, {
    api: createApiClient(() => dlg.hass), requestUpdate() {}, dispatchEvent(e) { events.push(e); return true; } }, props);
  return { dlg, events };
}

function collectTemplateStrings(value, result = []) {
  if (typeof value === 'string') result.push(value);
  else if (Array.isArray(value)) value.forEach((item) => collectTemplateStrings(item, result));
  else if (value && typeof value === 'object') {
    if (Array.isArray(value.strings)) collectTemplateStrings(value.strings, result);
    if (Array.isArray(value.values)) collectTemplateStrings(value.values, result);
  }
  return result;
}

test('the TFT picker names the required TFT version, not the firmware version', () => {
  const { dlg } = picker('tft', { releases: [] });
  dlg.deviceStatus.device_info.tft_required_version = '0.4.3';
  const labels = collectTemplateStrings(
    dlg._renderPicker('haui', dlg.deviceStatus.device_info.tft_required_version, {}),
  ).join(' ');
  assert.ok(labels.includes('Version the firmware needs (0.4.3)'));
});

test('the TFT picker does not list the required version twice', () => {
  const { dlg } = picker('tft', { releases: ['0.4.2'] });
  const strings = collectTemplateStrings(dlg._renderPicker('haui', '0.4.2', {}));
  assert.ok(strings.includes('Version the firmware needs (0.4.2)'));
  assert.ok(!strings.includes('0.4.2'));
});

function picker(kind, props = {}) {
  return dialog('nspanel-updates-sidebar', {
    deviceName: 'haui',
    deviceStatus: { device_info: {}, update: { enabled: true } },
    _picker: {
      kind,
      device: 'haui',
      releases: ['v0.4.2', 'v0.4.1'],
      releasesError: '',
      choice: '',
      url: '',
      error: '',
      ...props,
    },
  });
}

function releasesHass(urls, releases) {
  return {
    async fetchWithAuth(url) {
      urls.push(url);
      return { ok: true, status: 200, json: async () => ({ releases, required: '0.4.2', error: null }) };
    },
  };
}

test('the TFT picker offers the required version, the releases and a local file, but no URL', () => {
  const { dlg } = picker('tft');
  const labels = collectTemplateStrings(dlg._renderPicker('haui', '0.4.2', {})).join(' ');
  assert.match(labels, /Version the firmware needs \(0\.4\.2\)/);
  assert.match(labels, /v0\.4\.1/);
  assert.match(labels, /From local file/);
  // A display file is installed from the release or from a file the user holds.
  assert.doesNotMatch(labels, /From URL/);
});

test('the TFT picker loads the releases of the device', async () => {
  const urls = [];
  const { dlg } = picker('tft', {});
  Object.assign(dlg, {
    api: createApiClient(() => dlg.hass), entryId: 'entry1', hass: releasesHass(urls, ['v0.4.2', 'v0.4.1']) });

  await dlg._openPicker('tft', 'haui');

  assert.deepEqual(urls, ['/api/nspanel_haui/tft_releases/entry1?device=haui']);
  assert.deepEqual(dlg._picker.releases, ['v0.4.2', 'v0.4.1']);
  assert.equal(dlg._picker.choice, '');
});

test('opening the local update picker starts with fresh selection and error state', async () => {
  const { dlg } = picker('tft', {
    choice: 'file',
    url: 'http://ha.local/previous.tft',
    file: { name: 'previous.tft' },
    error: 'previous upload failed',
    uploading: true,
  });
  dlg.api = {
    updates: {
      async tftReleases() {
        return { releases: ['v0.4.3'], required: '0.4.2', error: null };
      },
    },
  };
  dlg.entryId = 'entry1';

  await dlg._openPicker('tft', 'haui');

  assert.deepEqual(
    {
      choice: dlg._picker.choice,
      url: dlg._picker.url,
      file: dlg._picker.file,
      error: dlg._picker.error,
      uploading: dlg._picker.uploading,
    },
    { choice: '', url: '', file: null, error: '', uploading: false },
  );
});

test('the TFT picker selects the available TFT when firmware has no required version', async () => {
  const { dlg, events } = picker('tft');
  Object.assign(dlg, {
    api: createApiClient(() => dlg.hass),
    entryId: 'entry1',
    hass: {
      async fetchWithAuth() {
        return {
          ok: true,
          status: 200,
          json: async () => ({ releases: ['0.4.5'], required: null, error: null }),
        };
      },
    },
    deviceStatus: { device_info: { yaml_version: '0.4.5' }, update: { enabled: true } },
  });

  await dlg._openPicker('tft', 'haui');

  assert.equal(dlg._picker.choice, '0.4.5');
  dlg._installFromPicker();
  assert.deepEqual(events.map((e) => [e.type, e.detail]), [
    ['update-tft', { name: 'haui', version: '0.4.5' }],
  ]);
});

test('the TFT picker falls back to a local file when firmware has no requirement or manifest TFT', async () => {
  const { dlg } = picker('tft');
  Object.assign(dlg, {
    api: createApiClient(() => dlg.hass),
    entryId: 'entry1',
    hass: {
      async fetchWithAuth() {
        return {
          ok: true,
          status: 200,
          json: async () => ({ releases: [], required: null, error: 'No TFT in manifest' }),
        };
      },
    },
    deviceStatus: { device_info: {}, update: { enabled: true } },
  });

  await dlg._openPicker('tft', 'haui');

  assert.equal(dlg._picker.choice, 'file');
});

test('the TFT picker offers a local file when the required TFT is not in the manifest', async () => {
  const { dlg } = picker('tft');
  Object.assign(dlg, {
    api: createApiClient(() => dlg.hass),
    entryId: 'entry1',
    hass: {
      async fetchWithAuth() {
        return {
          ok: true,
          status: 200,
          json: async () => ({ releases: [], required: '0.4.5', error: 'No TFT in manifest' }),
        };
      },
    },
    deviceStatus: { device_info: { tft_required_version: '0.4.5' }, update: { enabled: true } },
  });

  await dlg._openPicker('tft', 'haui');

  assert.equal(dlg._picker.choice, 'file');
});

test('the TFT picker installs the required version by default', () => {
  const { dlg, events } = picker('tft');
  dlg._installFromPicker();
  assert.deepEqual(events.map((e) => [e.type, e.detail]), [['update-tft', { name: 'haui' }]]);
  assert.equal(dlg._picker, null);
});

test('the TFT picker installs an older release', () => {
  const { dlg, events } = picker('tft', { choice: 'v0.4.1' });
  dlg._installFromPicker();
  assert.deepEqual(events[0].detail, { name: 'haui', version: 'v0.4.1' });
});

test('the TFT picker uploads a selected local .tft file', () => {
  const file = { name: 'custom.tft', size: 12_348_880 };
  const { dlg, events } = picker('tft', { choice: 'file', file });

  const labels = collectTemplateStrings(dlg._renderPicker('haui', '0.4.2', {})).join(' ');
  dlg._installFromPicker();

  assert.match(labels, /Local TFT file/);
  // The chosen file stays visible with its length, and with a control to drop it.
  assert.match(labels, /custom\.tft/);
  assert.match(labels, /11\.8 MB/);
  assert.match(labels, /Remove the chosen file/);
  assert.equal(dlg._picker.uploading, true);
  // The upload answers the picker that started it.
  const settled = events[0].detail.onSettled;
  assert.equal(typeof settled, 'function');
  settled('');
  assert.equal(dlg._picker, null);
  assert.deepEqual(events.map((e) => [e.type, e.detail.name, e.detail.file]), [
    ['update-tft', 'haui', file],
  ]);
});

test('a failed local TFT upload keeps the file chosen and the picker open', () => {
  const file = { name: 'custom.tft', size: 1024 };
  const { dlg, events } = picker('tft', { choice: 'file', file });

  dlg._installFromPicker();
  events[0].detail.onSettled('The upload exceeded the device limit');

  assert.equal(dlg._picker.uploading, false);
  assert.equal(dlg._picker.error, 'The upload exceeded the device limit');
  assert.equal(dlg._picker.file, file);
});

test('the picker drops a chosen file again, and with it the install', () => {
  const { dlg } = picker('tft', { choice: 'file', file: { name: 'custom.tft' } });

  dlg._clearLocalFile();

  assert.equal(dlg._picker.file, null);
  const labels = collectTemplateStrings(dlg._renderPicker('haui', '0.4.2', {})).join(' ');
  assert.match(labels, /downloaded by the panel from its internal address/);
});

test('a chosen file that is not the kind the picker installs is refused at once', () => {
  const { dlg } = picker('tft', { choice: 'file', file: null });
  dlg.deviceStatus.update.enabled = true;

  dlg._chooseLocalFile({ files: [{ name: 'panel.bin' }], value: 'x' });

  assert.equal(dlg._picker.file, null);
  assert.equal(dlg._picker.error, 'Choose a Nextion TFT file (.tft)');
});

test('the TFT picker requires a .tft file before install', () => {
  const { dlg, events } = picker('tft', { choice: 'file', file: { name: 'wrong.bin' } });
  dlg._installFromPicker();
  assert.equal(events.length, 0);
  assert.equal(dlg._picker.error, 'Choose a Nextion TFT file (.tft)');
});

test('the firmware picker offers the offered update, the releases and a URL', () => {
  const { dlg } = picker('firmware');
  const labels = collectTemplateStrings(dlg._renderPicker('haui', '0.4.2', {
    firmware_update_available: true, firmware_update_version: '0.4.3',
  })).join(' ');
  assert.match(labels, /Offered update \(0\.4\.3\)/);
  assert.match(labels, /v0\.4\.1/);
  assert.match(labels, /From URL/);
});

test('without an offered update the firmware picker preselects the newest release', async () => {
  const urls = [];
  const { dlg } = picker('firmware');
  Object.assign(dlg, {
    api: createApiClient(() => dlg.hass), entryId: 'entry1', hass: releasesHass(urls, ['v0.4.3', 'v0.4.2']) });

  const opening = dlg._openPicker('firmware', 'haui', null);
  assert.equal(dlg._picker.choice, null);
  await opening;

  assert.deepEqual(urls, ['/api/nspanel_haui/firmware_releases/entry1?device=haui']);
  assert.equal(dlg._picker.choice, 'v0.4.3');
  const labels = collectTemplateStrings(dlg._renderPicker('haui', '0.4.2', {})).join(' ');
  assert.doesNotMatch(labels, /Offered update/);
});

test('the firmware picker installs an older release or a URL', () => {
  const release = picker('firmware', { choice: 'v0.4.2' });
  release.dlg._installFromPicker();
  assert.deepEqual(release.events.map((e) => [e.type, e.detail]), [['update-firmware', { name: 'haui', version: 'v0.4.2' }]]);

  const url = picker('firmware', { choice: 'url', url: 'http://ha.local/firmware.ota.bin' });
  url.dlg._installFromPicker();
  assert.deepEqual(url.events[0].detail, { name: 'haui', url: 'http://ha.local/firmware.ota.bin' });
});

test('the firmware picker uploads a selected local OTA image', () => {
  const file = { name: 'nspanel_haui_ota.bin', size: 1_572_864 };
  const { dlg, events } = picker('firmware', { choice: 'file', file });

  const labels = collectTemplateStrings(dlg._renderPicker('haui', '0.4.2', {})).join(' ');
  dlg._installFromPicker();

  assert.match(labels, /Local firmware OTA image/);
  assert.match(labels, /1\.5 MB/);
  assert.deepEqual(events.map((e) => [e.type, e.detail.name, e.detail.file]), [
    ['update-firmware', 'haui', file],
  ]);
});

test('the firmware picker installs nothing before a release is chosen', () => {
  const { dlg, events } = picker('firmware', { releases: null, choice: null });
  dlg._installFromPicker();
  assert.equal(events.length, 0);
});
