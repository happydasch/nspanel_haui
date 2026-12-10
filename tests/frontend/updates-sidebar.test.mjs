import './support/browser.mjs';

import { test } from 'node:test';
import assert from 'node:assert/strict';

import { updateStateLabel, updateSummary } from'../../custom_components/nspanel_haui/frontend/dialogs/updates.js';
import * as DeviceEvents from '../../custom_components/nspanel_haui/frontend/device-events.js';
import { mount, render, settle } from './support/render.mjs';
import { window } from './support/browser.mjs';
import { updatesStyles } from '../../custom_components/nspanel_haui/frontend/styles/updates-styles.js';

function element(props = {}) {
  const UpdatesSidebar = customElements.get('nspanel-updates-sidebar');
  return Object.assign(document.createElement('nspanel-updates-sidebar'), {
    open: true,
    deviceName: 'kitchen',
    entryId: 'entry1',
    deviceStatus: {
      connected: true,
      integration_version: '0.5.0',
      device_info: { tft_version: '1.2.3', tft_required_version: '1.2.4' },
      update: { enabled: true, state: 'idle', tft_update_available: true },
    },
    _picker: null,
    _actionBusy: false,
    ...props,
  });
}

test('compact labels override their defaults inside a narrow overview, and offline copy is inset', () => {
  const css = updatesStyles.cssText;
  const compactDefaults = css.indexOf('.haui-update-label-narrow, .haui-update-version-label-narrow { display: none; }');
  const compactRules = css.indexOf('@container haui-update-overview (max-width: 440px)');
  const compactOverrides = css.indexOf('.haui-update-label-narrow, .haui-update-version-label-narrow { display: inline; }');
  assert.ok(compactDefaults >= 0 && compactDefaults < compactRules);
  assert.ok(compactOverrides > compactRules);
  assert.match(css, /\.haui-update-stale \{[^}]*padding: 0 12px 8px;/);
});

function flatten(value) {
  if (Array.isArray(value)) return value.map(flatten).join('');
  if (typeof value === 'string') return value;
  if (!value || typeof value !== 'object') return '';
  if (Array.isArray(value.strings) && Array.isArray(value.values)) {
    return value.strings.map((part, index) => `${part}${flatten(value.values[index] ?? '')}`).join('');
  }
  return '';
}

test('the Updates sidebar combines update status and installed versions in one compact card', () => {
  const view = flatten(element().render());
  const root = render(element().render());
  const overview = root.querySelector('.haui-update-overview');
  assert.match(view, /haui-update-sidebar/);
  assert.ok(overview);
  assert.ok(overview.querySelector('.haui-update-summary'));
  assert.ok(overview.querySelector('.haui-update-versions'));
  assert.equal(root.querySelectorAll('.haui-update-overview').length, 1);
  // The sidebar frame carries the title and the close control.
  assert.doesNotMatch(view, /haui-popover|mdi:close/);
  assert.match(view, /0\.5\.0/);
  assert.match(view, /1\.2\.3/);
  assert.match(view, /1\.2\.4/);
  assert.match(view, /Check for updates/);
  assert.equal((view.match(/>\s*Install\s*</g) || []).length, 2);
  assert.doesNotMatch(view, /Install update/);
  assert.match(view, /haui-update-status-warning/);
  assert.match(view, /A display update is ready to install\./);
  assert.doesNotMatch(view, />idle</);
});
test('the sidebar is two sections: the install rows, then the settings — nothing loose between', () => {
  const now = new Date().toISOString();
  const root = render(element({
    config: { update: { enabled: true } },
    _checkError: 'the release list could not be read',
    _picker: {
      kind: 'tft', device: 'kitchen', releases: [], releasesError: '', choice: '',
      url: '', file: null, error: '', uploading: false,
    },
    deviceStatus: {
      connected: true,
      integration_version: '0.5.0',
      device_info: { tft_version: '1.2.3', tft_required_version: '1.2.4' },
      update: {
        enabled: true,
        state: 'installing',
        firmware_scheduled: { version: '0.5.1', starts_at: now },
        firmware_progress: {
          phase: 'transferring', phase_started_at: now, started_at: now, expected_seconds: 600,
        },
        tft_auto: { next_attempt_at: now, attempts: 1, max_attempts: 3 },
      },
    },
  }).render());
  const sidebar = root.querySelector('.haui-update-sidebar');
  const overview = sidebar.querySelector('.haui-update-overview');
  const settings = sidebar.querySelector('.haui-update-settings');

  // Two children, two cards: no block floats on the sidebar's ground.
  assert.deepEqual([...sidebar.children].map((child) => child.className), [
    'haui-surface haui-update-overview',
    'haui-surface haui-update-settings',
  ]);
  assert.equal(root.querySelectorAll('.haui-surface').length, 2, 'no card inside a card');
  // What an install reports belongs to the install section, not to the settings.
  for (const selector of ['.haui-update-scheduled', '.haui-update-progress',
    '.haui-update-retry', '.haui-update-error', '.haui-update-picker']) {
    assert.ok(overview.querySelector(selector), `${selector} sits in the install section`);
    assert.equal(settings.contains(overview.querySelector(selector)), false);
  }
  // A running install's progress sits in the install section, under the rows its
  // Install buttons started and above the check row — not in the status header.
  assert.equal(overview.querySelector('.haui-update-summary .haui-update-progress'), null,
    'the status header keeps the headline alone');
  const progress = overview.querySelector('.haui-update-progress[role="progressbar"]');
  assert.ok(progress, 'the install section draws the progress');
  const blocks = [...overview.children];
  const versions = overview.querySelector('.haui-update-versions');
  const check = overview.querySelector('.haui-update-check-action');
  assert.ok(blocks.indexOf(versions) < blocks.indexOf(progress),
    'the progress follows the install buttons');
  assert.ok(blocks.indexOf(progress) < blocks.indexOf(check),
    'the progress sits above the check row');
});
test('each version row opens its own picker directly under it', () => {
  const entryOf = (root, label) => [...root.querySelectorAll('.haui-update-entry')]
    .find((entry) => entry.querySelector('.haui-update-version-label-wide').textContent === label);
  const pickerProps = (kind) => ({
    kind, device: 'kitchen', releases: [], releasesError: '', choice: '',
    url: '', file: null, error: '', uploading: false,
  });

  const tft = render(element({ _picker: pickerProps('tft') }).render());
  const tftEntry = entryOf(tft, 'Display (TFT)');
  assert.ok(tftEntry.querySelector('.haui-update-picker'), 'the TFT picker sits in the TFT row');
  assert.equal(tft.querySelectorAll('.haui-update-picker').length, 1);
  // Under that row: the picker follows the row it installs for.
  assert.equal(tftEntry.lastElementChild.className, 'haui-update-picker');
  assert.equal(entryOf(tft, 'Firmware (YAML)').querySelector('.haui-update-picker'), null);

  const firmware = render(element({
    _picker: { ...pickerProps('firmware'), choice: 'v0.5.1' },
  }).render());
  const firmwareEntry = entryOf(firmware, 'Firmware (YAML)');
  assert.equal(firmwareEntry.lastElementChild.className, 'haui-update-picker');
  assert.equal(firmware.querySelectorAll('.haui-update-picker').length, 1);
  assert.equal(entryOf(firmware, 'Display (TFT)').querySelector('.haui-update-picker'), null);
});



test('the integration version ends the check row, also with updates off', () => {
  const versions = (props) => {
    const overview = render(element(props).render()).querySelector('.haui-update-overview');
    const checkRow = overview.querySelector('.haui-update-check-action');
    return {
      list: overview.querySelector('.haui-update-versions').textContent,
      checkRow: checkRow.textContent,
      checkButton: Boolean(checkRow.querySelector('ha-button')),
    };
  };
  const on = versions();
  assert.doesNotMatch(on.list, /Integration|0\.5\.0/);
  assert.match(on.checkRow, /Check for updates[\s\S]*Integration\s*0\.5\.0/);
  const off = versions({
    deviceStatus: { integration_version: '0.5.0', device_info: {}, update: { enabled: false } },
  });
  assert.equal(off.checkButton, false);
  assert.match(off.checkRow, /Integration\s*0\.5\.0/);
});

test('an offered update shows as the version, with the version it updates to', () => {
  const firmwareRow = (update) => {
    const root = render(element({
      deviceStatus: {
        integration_version: '0.5.0',
        device_info: { yaml_version: '0.5.0', tft_version: '1.2.3' },
        update: { enabled: true, state: 'idle', firmware_update_version: '0.5.1', ...update },
      },
    }).render());
    const row = root.querySelector('.haui-update-versions .haui-update-version');
    return { text: row.textContent, badges: [...row.querySelectorAll('.haui-badge')].map((b) => b.textContent) };
  };
  const offered = firmwareRow({ firmware_update_available: true });
  assert.deepEqual(offered.badges.map((text) => text.replace(/\s+/g, '')), ['0.5.0→0.5.1']);
  assert.doesNotMatch(offered.text, /Update available|Latest release/);
  const current = firmwareRow({ firmware_update_available: false });
  assert.deepEqual(current.badges, []);
  assert.match(current.text, /Latest release: 0\.5\.1[\s\S]*0\.5\.0/);
});

test('version labels keep full accessible names and provide compact phone labels', () => {
  const overview = render(element().render()).querySelector('.haui-update-overview');
  const checkRow = overview.querySelector('.haui-update-check-action');
  assert.equal(checkRow.querySelector('ha-button').getAttribute('aria-label'), 'Check for updates');
  assert.equal(checkRow.querySelector('.haui-update-integration').getAttribute('title'), 'Integration');
  assert.deepEqual(
    [...overview.querySelectorAll('.haui-update-version')].map((row) => [
      row.querySelector('.haui-update-version-label-wide').textContent,
      row.querySelector('.haui-update-version-label-narrow').textContent,
    ]),
    [['Firmware (YAML)', 'YAML'], ['Display (TFT)', 'TFT']],
  );
  assert.deepEqual(
    [...overview.querySelectorAll('.haui-update-versions ha-button')].map((b) => b.getAttribute('aria-label')),
    ['Install Firmware (YAML)', 'Install Display (TFT)'],
  );
});

test('the Updates sidebar leads with one status', () => {
  const summary = (update) => {
    const { tone, title, detail } = updateSummary({ enabled: true, state: 'idle', ...update });
    return [tone, title, detail];
  };
  assert.deepEqual(summary({}), ['success', 'Up to date', undefined]);
  assert.deepEqual(
    summary({ firmware_update_available: true, firmware_update_version: '0.5.1' }),
    ['warning', 'Update available', 'Firmware 0.5.1 is ready to install.'],
  );
  assert.deepEqual(
    summary({ firmware_update_reason: 'Built for another display' }),
    ['neutral', 'No update available', 'Built for another display'],
  );
  // A running install outranks a failure, a failure an offer.
  assert.deepEqual(
    summary({ firmware_installing: true, firmware_install_error: 'timeout' }),
    ['busy', 'Installing the firmware…', undefined],
  );
  assert.deepEqual(
    summary({ state: 'error', last_error: 'upload failed', tft_update_available: true }),
    ['danger', 'Display update failed', 'upload failed'],
  );
  assert.deepEqual(
    summary({ firmware_install_error: 'timeout', firmware_update_available: true }),
    ['danger', 'Firmware update failed', 'timeout'],
  );
  assert.deepEqual(summary({ enabled: false }), ['neutral', 'Updates are disabled for this device.', undefined]);
  assert.deepEqual(summary({ state: undefined }), ['neutral', 'Update status unavailable', undefined]);
});

test('every display update state the hub reports reads as words', () => {
  assert.equal(updateStateLabel('checking'), 'Checking for a display update…');
  assert.equal(updateStateLabel('installing'), 'Installing the display update…');
  assert.equal(updateStateLabel('done'), 'Display update installed');
  assert.equal(updateStateLabel('error'), 'Display update failed');
});

test('the Updates sidebar requests a fresh update check and reports completion', async () => {
  const calls = [];
  const events = [];
  const view = element({
    api: { updates: { async check(entryId, device) { calls.push([entryId, device]); } } },
    _emit(name) { events.push(name); },
  });
  await view._checkForUpdates();
  assert.deepEqual(calls, [['entry1', 'kitchen']]);
  assert.deepEqual(events, ['update-check']);
  assert.equal(view._actionBusy, false);
});

test('the Updates sidebar shows update check errors', async () => {
  const view = element({
    api: { updates: { async check() { throw new Error('offline'); } } },
    _emit() { assert.fail('failed update checks must not report success'); },
  });
  await view._checkForUpdates();
    assert.equal(view._checkError, 'offline');
});

test('a check that could not read the releases says so instead of passing silently', async () => {
  const events = [];
  const view = element({
    api: { updates: { async check() {
      return { results: { kitchen: { check_error: 'GitHub is not reachable' } } };
    } } },
    _emit(name) { events.push(name); },
  });
  await view._checkForUpdates();
  assert.equal(view._checkError, 'GitHub is not reachable');
  assert.deepEqual(events, ['update-check']);
});

test('an offline panel or a status that failed to refresh offers no install', () => {
  const installs = (props) => {
    const root = render(element(props).render());
    const buttons = [...root.querySelectorAll('.haui-update-version ha-button')];
    return {
      note: root.querySelector('.haui-update-stale[role="status"]')?.textContent.trim() || '',
      disabled: buttons.map((button) => button.hasAttribute('disabled')),
    };
  };
  const status = element().deviceStatus;

  assert.deepEqual(installs({}), { note: '', disabled: [false, false] });
  const offline = installs({ deviceStatus: { ...status, connected: false } });
  assert.match(offline.note, /offline/);
  assert.deepEqual(offline.disabled, [true, true]);
  const stale = installs({ statusError: 'Connection lost' });
  assert.match(stale.note, /could not be refreshed: Connection lost/);
  assert.deepEqual(stale.disabled, [true, true]);
});

test('nothing offered reads as the hub\'s reason, not as up to date', () => {
  assert.deepEqual(
    updateSummary({ enabled: true, state: 'idle', firmware_update_reason: 'Could not read the firmware manifest' }),
    {
      tone: 'neutral', iconName: 'information-outline', title: 'No update available',
      detail: 'Could not read the firmware manifest',
    },
  );
});

function settingsSidebar(update) {
  const sidebar = element({ config: { update } });
  sidebar._saved = [];
  sidebar._emit = (name, detail) => sidebar._saved.push([name, detail]);
  sidebar.willUpdate(new Map([['config', undefined]]));
  return sidebar;
}

test('the master switch sits in the settings heading and hides the rest while off', () => {
  const on = render(settingsSidebar({ enabled: true }).render());
  const toggle = on.querySelector('#update-enabled');
  // The settings are their own section, apart from the install rows above.
  assert.equal(on.querySelectorAll('.haui-surface').length, 2);
  assert.equal(on.querySelector('.haui-update-overview').contains(toggle), false);
  assert.ok(on.querySelector('.haui-update-header').contains(toggle));
  assert.equal(toggle.getAttribute('aria-label'), 'Enable updates');

  const off = render(settingsSidebar({ enabled: false }).render());
  assert.ok(off.querySelector('.haui-update-header #update-enabled'));
  assert.equal(off.querySelector('#update-channel'), null);
  assert.match(off.querySelector('.haui-update-settings').textContent, /Updates are disabled for this device\./);
});

test('the settings lead with the three decisions and fold the rest away', () => {
  const root = render(settingsSidebar({ enabled: true }).render());
  const advanced = root.querySelector('details.haui-update-advanced');

  assert.equal(advanced.open, false);
  for (const id of ['update-enabled', 'update-channel', 'update-firmware-auto', 'update-interval']) {
    const control = root.querySelector(`#${id}`);
    assert.ok(control, `${id} is shown`);
    assert.equal(advanced.contains(control), false, `${id} is a main setting`);
  }
  // Where versions come from and how often to look, then whether a find installs by itself.
  assert.deepEqual(
    [...root.querySelectorAll('#update-firmware-auto, #update-channel, #update-interval')].map((c) => c.id),
    ['update-channel', 'update-interval', 'update-firmware-auto'],
  );
  for (const id of ['update-firmware-manifest-url', 'update-check-on-connect', 'update-tft-auto',
    'update-max-attempts', 'update-retry-interval']) {
    assert.ok(advanced.querySelector(`#${id}`), `${id} is an advanced setting`);
  }
});

test('a new version waits for the user or installs automatically', () => {
  const sidebar = settingsSidebar({ enabled: true });
  const root = render(sidebar.render());

  const automatic = root.querySelector('#update-firmware-auto');
  assert.equal(automatic.checked, false);
  assert.equal(root.querySelector('#update-install-delay'), null, 'no wait while nothing installs by itself');
  automatic.checked = true;
  automatic.dispatchEvent(new Event('change', { bubbles: true }));

  assert.deepEqual(sidebar._saved, [['save-update-settings', { update: { enabled: true, firmware_auto_update: true } }]]);
  assert.equal(render(sidebar.render()).querySelector('#update-install-delay option[selected]').value, '600');
});

test('the check interval is one list that can also turn checks off', () => {
  const sidebar = settingsSidebar({ enabled: true, update_interval: 5400 });
  const select = render(sidebar.render()).querySelector('#update-interval');

  assert.equal(select.querySelector('option[selected]').value, '5400', 'a stored odd interval stays selectable');
  select.value = '0';
  select.dispatchEvent(new Event('change', { bubbles: true }));

  assert.equal(sidebar._saved.at(-1)[1].update.update_interval, 0);
  assert.equal(render(sidebar.render()).querySelector('#update-interval option[selected]').textContent.trim(), 'Never');
});

test('a manifest URL opens Advanced, where it overrides the channel', () => {
  const root = render(settingsSidebar({ enabled: true, firmware_manifest_url: 'http://ha.local/m.json' }).render());

  assert.equal(root.querySelector('details.haui-update-advanced').open, true);
  assert.equal(root.querySelector('#update-firmware-manifest-url').value, 'http://ha.local/m.json');
});

test('the retry settings show only while something installs by itself', () => {
  const byHand = render(settingsSidebar({ enabled: true, auto_install: false }).render());
  assert.equal(byHand.querySelector('#update-max-attempts'), null);
  assert.equal(byHand.querySelector('#update-retry-interval'), null);

  const sidebar = settingsSidebar({ enabled: true, max_attempts: 3 });
  const attempts = render(sidebar.render()).querySelector('#update-max-attempts');
  attempts.value = '5';
  attempts.dispatchEvent(new Event('input', { bubbles: true }));
  sidebar._saveSettings();

  assert.equal(sidebar._saved.at(-1)[1].update.max_attempts, 5);
});

test('the status card says when the next automatic attempt follows', () => {
  const status = {
    integration_version: '0.5.0',
    device_info: { tft_version: '1.2.3' },
    update: {
      enabled: true, state: 'idle',
      firmware_auto: { attempts: 1, max_attempts: 3, next_attempt_at: '2026-11-13T14:05:00+00:00', stopped_reason: null },
      tft_auto: { attempts: 0, max_attempts: 3, next_attempt_at: null, stopped_reason: null },
    },
  };

  assert.match(flatten(element({ deviceStatus: status }).render()), /Attempt 1 of 3 failed/);
});

test('the status card says when the automatic install stopped', () => {
  const status = {
    integration_version: '0.5.0',
    device_info: { tft_version: '1.2.3' },
    update: {
      enabled: true, state: 'idle',
      firmware_auto: { attempts: 0, max_attempts: 3, next_attempt_at: null, stopped_reason: null },
      tft_auto: { attempts: 3, max_attempts: 3, next_attempt_at: null, stopped_reason: 'Automatic install of 0.5.1 stopped after 3 failed attempts.' },
    },
  };

  assert.match(flatten(element({ deviceStatus: status }).render()), /stopped after 3 failed attempts/);
});


function scheduledStatus(update = {}) {
  return {
    integration_version: '0.5.0',
    device_info: { tft_version: '1.2.3', yaml_version: '0.5.0' },
    update: {
      enabled: true, state: 'idle',
      firmware_update_available: true, firmware_update_version: '0.5.1',
      firmware_scheduled: { version: '0.5.1', starts_at: new Date(Date.now() + 600000).toISOString() },
      ...update,
    },
  };
}

test('a scheduled firmware install can start now, wait or be skipped', () => {
  const sidebar = element({ deviceStatus: scheduledStatus() });
  const events = [];
  sidebar._emit = (name, detail) => events.push([name, detail]);
  const root = render(sidebar.render());
  const card = root.querySelector('.haui-update-scheduled');
  const click = (text) => [...card.querySelectorAll('button')].find((button) => button.textContent.includes(text)).click();

  assert.match(card.textContent, /0\.5\.1/);
  click('Install now');
  click('In 1 hour');
  click('In 1 day');
  click('Skip this version');
  assert.deepEqual(events, [
    ['update-control', { action: 'install_now' }],
    ['update-control', { action: 'defer', seconds: 3600 }],
    ['update-control', { action: 'defer', seconds: 86400 }],
    ['update-control', { action: 'skip' }],
  ]);
});

test('an install in progress shows its steps', () => {
  const status = scheduledStatus({
    firmware_scheduled: null,
    tft_progress: {
      phase: 'transferring', started_at: new Date().toISOString(),
      phase_started_at: new Date().toISOString(), expected_seconds: 900,
    },
  });

  const root = render(element({ deviceStatus: status }).render());

  assert.ok(root.querySelector('[role="progressbar"]'));
  assert.match(root.textContent, /Transferring/);
});

test('a skipped firmware version is marked', () => {
  const status = scheduledStatus({ firmware_scheduled: null, firmware_skipped_version: '0.5.1' });

  assert.match(flatten(element({ deviceStatus: status }).render()), /Skipped/);
});

test('the overview offers Repair display beside the versions, unless the release ships no repair TFT', () => {
  const overview = (update) => render(element({
    deviceStatus: {
      connected: true,
      integration_version: '0.5.0',
      device_info: { tft_version: '1.2.3', tft_required_version: '1.2.4' },
      update: { enabled: true, state: 'idle', ...update },
    },
  }).render()).querySelector('.haui-update-overview');
  const offered = overview({ repair_available: true });
  const repair = offered.querySelector('.haui-update-repair');
  assert.ok(repair);
  assert.match(repair.textContent, /Repair display/);
  // It sits under the versions and above the check row.
  const versions = offered.querySelector('.haui-update-versions');
  assert.ok(versions.compareDocumentPosition(repair) & Node.DOCUMENT_POSITION_FOLLOWING);
  const missing = overview({ repair_available: false });
  assert.equal(missing.querySelector('.haui-update-repair'), null);
  assert.match(missing.textContent, /no repair TFT for this display model/);
});

test('the repair button asks the Device screen instead of installing by itself', async () => {
  const dlg = await mount('nspanel-updates-sidebar', {
    open: true,
    deviceName: 'kitchen',
    entryId: 'entry1',
    _picker: null,
    _actionBusy: false,
    deviceStatus: {
      connected: true,
      device_info: {},
      update: { enabled: true, state: 'idle', repair_available: true },
    },
  });
  const events = [];
  dlg.addEventListener('repair-display', (event) => events.push(event.detail));

  dlg.shadowRoot.querySelector('.haui-update-repair ha-button').click();
  await settle();

  assert.deepEqual(events, [{ name: 'kitchen' }]);
});

test('the local file picker takes a chosen file again, the same file included', async () => {
  const dlg = await mount('nspanel-updates-sidebar', {
    open: true,
    deviceName: 'kitchen',
    entryId: 'entry1',
    _actionBusy: false,
    deviceStatus: { connected: true, device_info: {}, update: { enabled: true, state: 'idle' } },
    _picker: {
      kind: 'tft', device: 'kitchen', releases: [], releasesError: '',
      choice: 'file', url: '', file: null, error: '', uploading: false,
    },
  });
  const input = dlg.shadowRoot.querySelector('#di-install-file');
  assert.equal(input.getAttribute('accept'), '.tft');
  const choose = (size) => {
    const transfer = new window.DataTransfer();
    transfer.items.add(new window.File([new Uint8Array(size)], 'custom.tft'));
    input.files = transfer.files;
    input.dispatchEvent(new Event('change'));
  };

  assert.match(dlg.shadowRoot.textContent, /uploaded to Home Assistant/);

  choose(32);
  await dlg.updateComplete;

  assert.equal(dlg._picker.file.size, 32);
  // The pick leaves the input empty, so choosing the same path is a fresh change
  // instead of the selection the browser still held.
  assert.equal(input.files.length, 0);
  // The chosen file is shown in place with its length, not in a hover hint.
  assert.match(dlg.shadowRoot.textContent, /custom\.tft/);
  assert.match(dlg.shadowRoot.textContent, /32 B/);

  choose(64); // the same file name, rebuilt contents
  await dlg.updateComplete;

  assert.equal(dlg._picker.file.size, 64);
});

test('a local TFT upload stays disabled until it settles, then closes on success', async () => {
  const file = new window.File([new Uint8Array(32)], 'custom.tft');
  const dlg = await mount('nspanel-updates-sidebar', {
    open: true,
    deviceName: 'kitchen',
    entryId: 'entry1',
    deviceStatus: { connected: true, device_info: {}, update: { enabled: true, state: 'idle' } },
    _picker: {
      kind: 'tft', device: 'kitchen', releases: [], releasesError: '',
      choice: 'file', url: '', file, error: '', uploading: false,
    },
  });
  let finishUpload;
  const host = {
    entryId: 'entry1',
    api: { updates: { upload: () => new Promise((resolve) => { finishUpload = resolve; }) } },
    _showToast() {},
  };
  let request;
  dlg.addEventListener('update-tft', (event) => {
    request = DeviceEvents.installTft(host, event);
  });

  dlg._installFromPicker();
  await dlg.updateComplete;
  assert.equal(dlg.shadowRoot.querySelector('#di-install-file').disabled, true);

  finishUpload({ devices_updated: ['kitchen'] });
  await request;
  await dlg.updateComplete;

  assert.equal(dlg._picker, null);
  assert.equal(dlg.shadowRoot.querySelector('#di-install-file'), null);
});

test('a failed local TFT upload re-enables the picker and allows choosing the file again', async () => {
  const file = new window.File([new Uint8Array(32)], 'custom.tft');
  const dlg = await mount('nspanel-updates-sidebar', {
    open: true,
    deviceName: 'kitchen',
    entryId: 'entry1',
    deviceStatus: { connected: true, device_info: {}, update: { enabled: true, state: 'idle' } },
    _picker: {
      kind: 'tft', device: 'kitchen', releases: [], releasesError: '',
      choice: 'file', url: '', file, error: '', uploading: false,
    },
  });
  let failUpload;
  const host = {
    entryId: 'entry1',
    api: { updates: { upload: () => new Promise((resolve, reject) => { failUpload = reject; }) } },
    _showToast() {},
  };
  let request;
  dlg.addEventListener('update-tft', (event) => {
    request = DeviceEvents.installTft(host, event);
  });

  dlg._installFromPicker();
  await dlg.updateComplete;
  const input = dlg.shadowRoot.querySelector('#di-install-file');
  assert.equal(input.disabled, true);

  failUpload(new Error('upload failed'));
  await request;
  await dlg.updateComplete;

  assert.equal(input.disabled, false);
  assert.match(dlg.shadowRoot.textContent, /upload failed/);

  const transfer = new window.DataTransfer();
  transfer.items.add(new window.File([new Uint8Array(64)], 'custom.tft'));
  input.files = transfer.files;
  input.dispatchEvent(new Event('change'));
  await dlg.updateComplete;

  assert.equal(input.disabled, false);
  assert.equal(input.files.length, 0);
  assert.equal(dlg._picker.file.size, 64);
  assert.equal(dlg._picker.error, '');
});

test('a repair is not offered while an update is running or the panel is offline', () => {
  const button = (props) => render(element(props).render())
    .querySelector('.haui-update-repair ha-button');
  assert.equal(button({ deviceStatus: {
    connected: true, device_info: {}, update: { enabled: true, state: 'installing' },
  } }).hasAttribute('disabled'), true);
  assert.equal(button({ deviceStatus: {
    connected: false, device_info: {}, update: { enabled: true, state: 'idle' },
  } }).hasAttribute('disabled'), true);
});
