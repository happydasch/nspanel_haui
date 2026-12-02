/**
 * NSPanel HAUI - the firmware/display update surface.
 *
 * The Updates sidebar's body; it owns every update concern: version rows, the
 * check action, the install picker (the offered release, or a local file — the
 * display takes a release or a file the user holds, the firmware also a URL)
 * and the device's update settings. The sidebar frame carries the title and the
 * close control. Device facts and diagnostics live in the Device side stack.
 */
import { html, nothing } from '../lit-import.js';
import { HauiDialog } from './haui-dialog.js';
import { t } from '../localize.js';
import { hasUpdateAvailable } from '../device-status.js';
import {
  DEFAULT_FIRMWARE_MANIFEST_URL, DEVICE_CONFIG_DEFAULTS, FIRMWARE_UPDATE_CHANNELS,
} from '../constants.js';
import {
  renderField, renderNumberInput, renderSelect, renderToggle, renderToggleField,
} from '../form-fields.js';
import { badge } from '../ui/badge.js';
import { button } from '../ui/button.js';
import { durationLabel, fileSizeLabel, relativeTime, updateOfferLabel, versionLabel } from '../ui/format.js';
import { updateProgress } from '../ui/update-progress.js';
import { icon } from '../ui/icon.js';
import { sectionHeading } from '../ui/surface.js';
/** How often the hub can look for a new version, in seconds; 0 never does. */
const UPDATE_INTERVAL_CHOICES = [0, 900, 1800, 3600, 7200, 21600, 43200, 86400, 604800];
/** The waits offered before an automatic firmware install, in seconds. */
const INSTALL_DELAY_CHOICES = [0, 300, 600, 1800, 3600];
/** The waits offered between two automatic attempts, in seconds. */
const RETRY_INTERVAL_CHOICES = [900, 3600, 21600, 86400];

function updateIntervalLabel(value) {
  switch (value) {
    case 0: return t('Never');
    case 900: return t('Every 15 minutes');
    case 1800: return t('Every 30 minutes');
    case 3600: return t('Every hour');
    case 7200: return t('Every 2 hours');
    case 21600: return t('Every 6 hours');
    case 43200: return t('Every 12 hours');
    case 86400: return t('Every day');
    case 604800: return t('Every week');
    default: return t('Every {duration}').replace('{duration}', durationLabel(value));
  }
}


/**
 * A running or finished display (TFT) update the hub reports, in words.
 * @param {string} state
 */
export function updateStateLabel(state) {
  switch (state) {
    case 'checking': return t('Checking for a display update…');
    case 'installing': return t('Installing the display update…');
    case 'done': return t('Display update installed');
    case 'error': return t('Display update failed');
    default:
      console.warn(`NSPanel HAUI: unknown display update state ${state}`);
      return t('Update status unavailable');
  }
}

/**
 * What the Updates sidebar leads with: the one thing to know about the
 * device's updates. A running install outranks a failure, a failure an offer.
 *
 * @param {import('../api/types.js').UpdateState & Record<string, any>} update
 * @returns {{ tone: 'neutral'|'busy'|'danger'|'warning'|'success', iconName: string, title: string, detail?: string|null }}
 */
export function updateSummary(update) {
  const { state } = update;
  if (update.enabled === false) {
    return { tone: 'neutral', iconName: 'sync-off', title: t('Updates are disabled for this device.') };
  }
  if (update.firmware_installing) {
    return { tone: 'busy', iconName: 'loading', title: t('Installing the firmware…') };
  }
  if (state === 'checking' || state === 'installing') {
    return { tone: 'busy', iconName: 'loading', title: updateStateLabel(state) };
  }
  if (state === 'error') {
    return { tone: 'danger', iconName: 'alert-circle-outline', title: updateStateLabel(state), detail: update.last_error };
  }
  if (update.firmware_install_error) {
    return {
      tone: 'danger', iconName: 'alert-circle-outline',
      title: t('Firmware update failed'), detail: update.firmware_install_error,
    };
  }
  if (hasUpdateAvailable(update)) {
    return { tone: 'warning', iconName: 'update', title: t('Update available'), detail: updateOfferLabel(update) };
  }
  if (state === 'done') {
    return { tone: 'success', iconName: 'check-circle-outline', title: updateStateLabel(state) };
  }
  if (state === 'idle') {
    // The hub's reason why the release cannot serve this device.
    const reason = update.firmware_update_reason || update.tft_update_reason;
    return reason
      ? { tone: 'neutral', iconName: 'information-outline', title: t('No update available'), detail: reason }
      : { tone: 'success', iconName: 'check-circle-outline', title: t('Up to date') };
  }
  return {
    tone: 'neutral', iconName: 'help-circle-outline',
    title: state ? updateStateLabel(state) : t('Update status unavailable'),
  };
}

/**
 * The installed version; an offered update turns it into one badge with the
 * version it updates to, which a narrow card shortens to the target alone.
 */
function versionValue(version, offered, target) {
  if (!offered) return html`<span class="haui-update-version-number">${versionLabel(version)}</span>`;
  return html`<span title=${t('Update available')}>${badge(target
    ? html`<span class="haui-update-label-wide">${versionLabel(version)}</span><span>→</span><span>${target}</span>`
    : versionLabel(version), 'warning', 'haui-update-version-badge')}</span>`;
}

/** The term and description of one version row; `_renderVersions` wraps them in its `dl`. */
function versionRow({
  iconName, label, compactLabel, version, target, note, offered, skipped = false, disabled, onInstall,
}) {
  return html`<dt>
      <span class="haui-update-version-icon">${icon(iconName)}</span>
      <span class="haui-update-version-name"><span class="haui-update-version-label-wide">${label}</span><span
        class="haui-update-version-label-narrow"
      >${compactLabel}</span>${skipped
        ? html`<span title=${t('Skipped: it installs only by hand.')}>${badge(t('Skipped'), 'neutral')}</span>`
        : nothing}${note ? html`<small>${note}</small>` : nothing}</span>
    </dt>
    <dd>
      ${versionValue(version, offered, target)}
      ${onInstall ? html`<ha-button
        size="s"
        appearance=${offered ? 'outlined' : 'plain'}
        variant=${offered ? 'brand' : 'neutral'}
        ?disabled=${disabled}
        aria-label=${`${t('Install')} ${label}`}
        @click=${onInstall}
      >
        <ha-icon slot="start" icon="mdi:download"></ha-icon>
        <span class="haui-update-label-wide">${t('Install')}</span>
      </ha-button>` : nothing}
    </dd>`;
}

/** Read a stored update option; one the device never stored takes its default. */
function settingValue(settings, key, fallback = DEVICE_CONFIG_DEFAULTS.update[key]) {
  return settings?.[key] ?? fallback;
}

/** Update the draft and persist it once the user pauses while editing a field. */
function setSetting(host, key, value, debounce = false) {
  host._settingsDraft = { ...(host._settingsDraft || {}), [key]: value };
  host.requestUpdate();
  if (debounce) host._scheduleSettingsSave();
  else host._saveSettings();
}

/**
 * One update preference: what it does on the left, its switch on the right,
 * and its hint as a field hint that floats under the row on hover or focus.
 */
function updateRow(host, { id, key, settings, label, hint = '' }) {
  return html`<div class="haui-field haui-update-field haui-update-choice">
    <label for=${id}>${label}</label>
    ${renderToggle(id, Boolean(settingValue(settings, key)), (next) => setSetting(host, key, next))}
    ${hint ? html`<div class="haui-field-hint">${hint}</div>` : nothing}
  </div>`;
}

/**
 * A setting counted in seconds, as a list of choices; a stored value outside
 * them stays selectable.
 * @param {any} host
 * @param {{ id: string, key: string, settings: Record<string, any>, choices: number[],
 *   label: (seconds: number) => string }} options
 */
function secondsSelect(host, { id, key, settings, choices, label }) {
  const value = Number(settingValue(settings, key));
  const values = choices.includes(value) ? choices : [...choices, value].sort((a, b) => a - b);
  return renderSelect(id, value, values.map((seconds) => ({ value: seconds, label: label(seconds) })),
    (next) => setSetting(host, key, Number(next)));
}

class UpdatesSidebar extends HauiDialog {
  static get properties() {
    return {
      deviceStatus: { type: Object },
      statusError: { type: String },
      deviceName: { type: String },
      entryId: { type: String },
      api: { type: Object },
      config: { type: Object },
      _settingsDraft: { type: Object, state: true },
      _picker: { type: Object, state: true },
      _checkError: { type: String, state: true },
      _actionBusy: { type: Boolean, state: true },
    };
  }

  constructor() {
    super();
    this.deviceStatus = null;
    /** Why the last status poll failed; the status shown is then the last one read. */
    this.statusError = null;
    this.deviceName = null;
    this.entryId = null;
    this.config = null;
    this._settingsDraft = null;
    this._settingsInitial = null;
    this._settingsDevice = null;
    this._settingsSaveTimer = null;
    this._picker = null;
    this._checkError = null;
    this._actionBusy = false;
  }

  /**
   * Adopt persisted settings without discarding newer local edits. A save can
   * finish while another control is being changed, so rebase those edits onto
   * the config that just landed.
   */
  willUpdate(changed) {
    if (!changed.has('config') && !changed.has('deviceName')) return;
    const stored = this.config?.update || {};
    if (this.deviceName === this._settingsDevice
      && JSON.stringify(stored) === JSON.stringify(this._settingsInitial)) return;

    const previous = this._settingsInitial || {};
    const draft = this._settingsDraft || previous;
    const deviceChanged = this.deviceName !== this._settingsDevice;
    const rebased = { ...stored };
    if (!deviceChanged) {
      for (const key of new Set([...Object.keys(previous), ...Object.keys(draft)])) {
        if (JSON.stringify(draft[key]) === JSON.stringify(previous[key])) continue;
        if (draft[key] === undefined) delete rebased[key];
        else rebased[key] = draft[key];
      }
    }
    this._settingsDevice = this.deviceName;
    this._settingsInitial = { ...stored };
    this._settingsDraft = rebased;
  }


  updated(changed) {
    if (changed.has('open') && !this.open) this._picker = null;
  }
  _settingsChanged() {
    return JSON.stringify(this._settingsDraft || {}) !== JSON.stringify(this._settingsInitial || {});
  }

  _scheduleSettingsSave() {
    clearTimeout(this._settingsSaveTimer);
    this._settingsSaveTimer = setTimeout(() => {
      this._settingsSaveTimer = null;
      this._saveSettings();
    }, 300);
  }

  _saveSettings() {
    clearTimeout(this._settingsSaveTimer);
    this._settingsSaveTimer = null;
    if (!this._settingsChanged()) return;
    this._emit('save-update-settings', { update: { ...this._settingsDraft } });
  }

  async _checkForUpdates() {
    if (!this.deviceName || !this.entryId || this._actionBusy) return;
    this._actionBusy = true;
    this._checkError = null;
    try {
      const result = await this.api.updates.check(this.entryId, this.deviceName);
      // The hub answers a check that could not read the releases with an error of
      // its own; a newer check that replaced this one is not a failure.
      const checkError = result?.results?.[this.deviceName]?.check_error;
      if (checkError && checkError !== 'check superseded') this._checkError = checkError;
      this._emit('update-check');
    } catch (error) {
      this._checkError = error.message || t('Failed to check for updates');
    } finally {
      this._actionBusy = false;
    }
  }

  /* ── TFT / firmware install picker ────────────────────────────────── */

  async _openPicker(kind, name, choice = '') {
    const updateStatus = this.deviceStatus?.update;
    if (
      updateStatus?.enabled === false || this._actionBusy || updateStatus?.firmware_installing ||
      updateStatus?.state === 'checking' || updateStatus?.state === 'installing'
    ) return;
    this._picker = {
      kind,
      device: name,
      releases: null,
      releasesError: '',
      choice,
      url: '',
      file: null,
      error: '',
      uploading: false,
    };
    const load = kind === 'tft'
      ? () => this.api.updates.tftReleases(this.entryId, name)
      : () => this.api.updates.firmwareReleases(this.entryId, name);
    let result;
    try {
      result = await load();
    } catch (e) {
      result = {
        releases: [],
        error: e.message || (kind === 'tft' ? t('Failed to load the TFT releases') : t('Failed to load the firmware releases')),
      };
    }
    // The picker may have been closed or opened for another install meanwhile.
    if (this._picker?.kind !== kind || this._picker.device !== name) return;
    // A hub that answers without a release list (an older API, an error body of
    // its own) must not leave the picker on "Loading releases…" for good: the
    // list becomes empty and the picker says why nothing was read.
    const responded = Array.isArray(result?.releases);
    const releases = responded ? result.releases : [];
    const pending = this._picker.choice === null;
    const required = typeof result?.required === 'string' ? result.required : null;
    const tftNeedsExplicitChoice = kind === 'tft'
      && this._picker.choice === ''
      && (!required || releases.length === 0);
    // A display has one other way in: the file the user holds. The firmware
    // offer also takes a URL.
    const fallback = kind === 'tft' ? 'file' : 'url';
    const defaultChoice = pending || tftNeedsExplicitChoice
      ? (releases[0] ?? fallback)
      : this._picker.choice;
    this._picker = {
      ...this._picker,
      releases,
      releasesError: (typeof result?.error === 'string' && result.error)
        || (responded ? '' : t('The release list could not be read')),
      choice: defaultChoice,
    };
  }

  _updatePicker(changes) { this._picker = { ...this._picker, ...changes }; }

  /**
   * Take the file the picker's input just chose and clear the input.
   *
   * A file input keeps its selection and the browser fires no `change` when the
   * same path is chosen again, so after a failed upload (the picker stays open)
   * the file could not be chosen a second time — and a file rebuilt under the
   * same name kept uploading the first contents, which the browser still held.
   * Clearing the value makes every pick a fresh `change`; `_renderPicker` shows
   * the chosen name beside a control that drops it again.
   * @param {HTMLInputElement} input
   */
  _chooseLocalFile(input) {
    const file = input.files?.[0] || null;
    input.value = '';
    if (!file) return;
    const problem = this._localFileProblem(file);
    this._updatePicker({ file: problem ? null : file, error: problem });
  }

  /** Why the picker cannot install `file`, or '' when it can. @param {File} file */
  _localFileProblem(file) {
    const tft = this._picker?.kind === 'tft';
    const extension = tft ? '.tft' : '.bin';
    const name = String(file?.name || '').toLowerCase();
    if (!name.endsWith(extension)) {
      return tft
        ? t('Choose a Nextion TFT file (.tft)')
        : t('Choose an ESPHome OTA image (.bin)');
    }
    return '';
  }

  /** Drop the chosen file: the picker installs nothing until another one is chosen. */
  _clearLocalFile() {
    this._updatePicker({ file: null, error: '' });
  }

  _finishLocalUpload(error = '') {
    if (!this._picker?.uploading) return;
    // A started upload ends the picker; a failed one stays open with its file
    // still chosen, so the same file or another one can be tried again.
    this._picker = error ? { ...this._picker, uploading: false, error } : null;
  }

  _installFromPicker() {
    const { kind, device: name, choice } = this._picker;
    if (this.deviceStatus?.update?.enabled === false) return;
    if (choice === null) return;
    const event = kind === 'tft' ? 'update-tft' : 'update-firmware';
    if (choice === 'url') {
      // Only the firmware offer keeps a URL source: a display file is installed
      // from the release or from a file the user holds.
      const url = this._picker.url.trim();
      if (!/^https?:\/\/\S+$/i.test(url)) {
        this._updatePicker({
          error: t('Enter the http(s) URL of a firmware OTA image (.bin)'),
        });
        return;
      }
      this._emit(event, { name, url });
    } else if (choice === 'file') {
      const file = this._picker.file;
      if (!file) {
        this._updatePicker({ error: t('Choose a local update file') });
        return;
      }
      const problem = this._localFileProblem(file);
      if (problem) {
        this._updatePicker({ error: problem });
        return;
      }
      this._updatePicker({ uploading: true, error: '' });
      // The upload answers the picker that started it. Handing the callback over
      // with the event keeps the busy state correct even when a wrapper (not the
      // element's own listener) handles it.
      this._emit(event, {
        name,
        file,
        onSettled: (error) => this._finishLocalUpload(error || ''),
      });
      return;
    } else if (choice) {
      this._emit(event, { name, version: choice });
    } else {
      this._emit(event, { name });
    }
    this._picker = null;
  }

  _renderPicker(name, required, updateStatus) {
    if (updateStatus?.enabled === false) {
      return html`<div class="haui-update-picker">${t('Updates are disabled for this device.')}</div>`;
    }
    const { kind, releases, releasesError, choice, url, file, error, uploading } = this._picker;
    const tft = kind === 'tft';
    let defaults = [];
    if (tft) {
      defaults = [['', required
        ? t('Version the firmware needs ({version})').replace('{version}', required)
        : t('Version the firmware needs')]];
    } else if (updateStatus?.firmware_update_available) {
      defaults = [['', t('Offered update ({version})').replace('{version}', updateStatus.firmware_update_version || '')]];
    }
    // The manifest's TFT is normally the required one, which the default
    // already installs; list it only when it differs.
    const listed = (releases || []).filter((tag) => !(tft && required && tag === required));
    const options = [
      ...defaults,
      ...listed.map((tag) => [tag, tag]),
      ...(tft ? [] : [['url', t('From URL')]]),
      ['file', t('From local file')],
    ];
    return html`
      <div class="haui-update-picker" @click=${(e) => e.stopPropagation()}>
        <div class="haui-field">
          <label for="di-install-source">${tft ? t('TFT to install') : t('Firmware to install')}</label>
          ${renderSelect(
            'di-install-source',
            choice,
            options,
            (value) => this._updatePicker({ choice: value, file: null, error: '' }),
            { disabled: uploading },
          )}
          ${releases === null ? html`<div class="haui-field-hint is-persistent">${t('Loading releases…')}</div>` : ''}
          ${releasesError
            ? html`<div class="haui-field-hint is-persistent">${t('Releases unavailable: {error}').replace('{error}', releasesError)}</div>`
            : ''}
        </div>
        ${choice === 'url' ? html`
          <div class="haui-field">
            <label for="di-install-url">${t('Firmware OTA image URL')}</label>
            <input
              id="di-install-url"
              class="haui-input"
              type="url"
              .value=${url}
              @input=${(e) => this._updatePicker({ url: e.target.value, error: '' })}
            />
          </div>
        ` : ''}
        ${choice === 'file' ? html`
          <div class="haui-field">
            <label for="di-install-file">${tft ? t('Local TFT file') : t('Local firmware OTA image')}</label>
            <input
              id="di-install-file"
              class="haui-input"
              type="file"
              accept=${tft ? '.tft' : '.bin'}
              ?disabled=${uploading}
              @change=${(e) => this._chooseLocalFile(e.target)}
            />
          </div>
          ${file ? html`<div class="haui-update-file" role="status">
            <span class="haui-update-file-name">${file.name}</span>
            ${Number.isFinite(file.size) ? html`<span class="haui-update-file-size">${fileSizeLabel(file.size)}</span>` : nothing}
            <ha-button
              size="s"
              appearance="plain"
              variant="neutral"
              ?disabled=${uploading}
              aria-label=${t('Remove the chosen file')}
              @click=${() => this._clearLocalFile()}
            >
              <ha-icon slot="start" icon="mdi:close"></ha-icon>
              <span class="haui-update-label-wide">${t('Remove')}</span>
            </ha-button>
          </div>` : html`<div class="haui-field-hint is-persistent">${tft
            ? t('The file is uploaded to Home Assistant and downloaded by the panel from its internal address. A partial file leaves the display blank until you repair it.')
            : t('The file is uploaded to Home Assistant and downloaded by the panel from its internal address.')}</div>`}
        ` : ''}
        ${uploading ? html`<div class="haui-update-file is-busy" role="status">
          ${t('Uploading {name}…').replace('{name}', file?.name || '')}
        </div>` : nothing}
        <div class="haui-field-hint">${tft
          ? t('Another release or local file stays on the display until the firmware version changes or Home Assistant restarts.')
          : t('Another release, URL or local file pauses automatic firmware updates until Home Assistant restarts. Use the OTA image (nspanel_haui_ota.bin), not the factory image.')}</div>
        ${error ? html`<p class="haui-update-error" role="alert">${error}</p>` : ''}
        <div class="haui-update-actions">
          <ha-button
            variant="neutral"
            appearance="plain"
            ?disabled=${uploading}
            @click=${() => { this._picker = null; }}
          >
            ${t('Cancel')}
          </ha-button>
          <ha-button
            ?disabled=${uploading || choice === null || (choice === 'file' && !file)}
            @click=${() => this._installFromPicker()}
          >
            ${uploading ? t('Uploading…') : t('Install')}
          </ha-button>
        </div>
      </div>
    `;
  }

  /* ── the sidebar's cards ──────────────────────────────────────────── */

  /**
   * The compact status line above the installed versions: what the device's
   * update state reads as, and nothing else.
   *
   * @param {{ tone: string, iconName: string, title: string, detail?: string|null }} summary
   */
  _renderStatus(summary) {
    return html`<div class="haui-update-summary">
      <div class=${`haui-update-summary-status haui-update-status-${summary.tone}`} role="status">
        <span class="haui-update-status-icon">${icon(summary.iconName)}</span>
        <div class="haui-update-summary-copy">
          <strong>${summary.title}</strong>
          ${summary.detail ? html`<p>${summary.detail}</p>` : nothing}
        </div>
      </div>
    </div>`;
  }

  /**
   * What a running install reports: the firmware's and the display's progress, in
   * the install section under the rows whose Install buttons started them and
   * above the check row, so the block reads as what those installs are doing.
   *
   * @param {import('../api/types.js').UpdateState & Record<string, any>} update
   */
  _renderProgress(update) {
    return html`
      ${updateProgress({ progress: update.firmware_progress, label: t('Firmware update') })}
      ${updateProgress({ progress: update.tft_progress, label: t('Display update') })}`;
  }

  /**
   * The installed versions, one row each, with what the release offers. A row's
   * Install button opens that row's picker directly beneath it (the display's
   * under **Display (TFT)**, the firmware's under **Firmware (YAML)**), so the
   * choice is made where it applies instead of in a block below both rows.
   */
  _renderVersions({ info, update, requiredTft, updatesEnabled, installDisabled }) {
    const picker = (kind) => (this._picker?.kind === kind
      ? this._renderPicker(this.deviceName, requiredTft, update)
      : nothing);
    return html`<div class="haui-update-versions">
      <div class="haui-update-entry">
        <dl class="haui-update-version">
          ${versionRow({
            iconName: 'chip', label: t('Firmware (YAML)'), compactLabel: t('YAML'), version: info.yaml_version,
            target: update.firmware_update_version,
            // An offered release is in the version badge already.
            note: update.firmware_update_version && !update.firmware_update_available
              ? t('Latest release: {version}').replace('{version}', update.firmware_update_version) : '',
            offered: update.firmware_update_available,
            skipped: Boolean(update.firmware_update_version)
              && update.firmware_skipped_version === update.firmware_update_version,
            disabled: installDisabled,
            onInstall: updatesEnabled
              ? () => this._openPicker('firmware', this.deviceName, update.firmware_update_available ? '' : null)
              : null,
          })}
        </dl>
        ${picker('firmware')}
      </div>
      <div class="haui-update-entry">
        <dl class="haui-update-version">
          ${versionRow({
            iconName: 'monitor', label: t('Display (TFT)'), compactLabel: t('TFT'), version: info.tft_version,
            target: requiredTft,
            note: requiredTft ? t('The firmware needs {version}').replace('{version}', requiredTft) : '',
            offered: update.tft_update_available,
            disabled: installDisabled,
            onInstall: updatesEnabled ? () => this._openPicker('tft', this.deviceName) : null,
          })}
        </dl>
        ${picker('tft')}
      </div>
    </div>`;
  }

  /**
   * The repair action sits under the versions: a display whose own file is
   * broken or half-installed cannot take the usual update, so the release's
   * minimal repair TFT goes in first and the TFT the firmware needs follows.
   */
  _renderRepair({ available, disabled }) {
    if (available === false) {
      return html`<p class="haui-update-repair-unavailable">${t('This release ships no repair TFT for this display model.')}</p>`;
    }
    return html`<div class="haui-update-repair">
      <ha-button
        size="s"
        appearance="plain"
        variant="neutral"
        ?disabled=${disabled}
        title=${t('Install the repair TFT, then the TFT this firmware needs.')}
        @click=${this._askRepair}
      >
        <ha-icon slot="start" icon="mdi:backup-restore"></ha-icon>
        <span class="haui-update-label-wide">${t('Repair display')}</span>
        <span class="haui-update-label-narrow">${t('Repair')}</span>
      </ha-button>
    </div>`;
  }

  /** Ask before repairing; the confirmation lives on the Device screen. */
  _askRepair() {
    if (this.deviceStatus?.update?.enabled === false) return;
    this._emit('repair-display', { name: this.deviceName });
  }

  /**
   * The check action sits after the installed version rows, the integration's
   * version at the row's end: the hub updates through the Marketplace, so it has
   * nothing to install here. The version stays when updates are off. A narrow
   * card shows the short label and only the version.
   */
  _renderCheckAction(updatesEnabled, integrationVersion) {
    const label = this._actionBusy ? t('Checking…') : t('Check for updates');
    return html`<div class="haui-update-check-action">
      ${updatesEnabled ? html`<ha-button
        size="s"
        appearance="plain"
        ?disabled=${this._actionBusy}
        aria-busy=${this._actionBusy ? 'true' : nothing}
        aria-label=${label}
        @click=${this._checkForUpdates}
      >
        <ha-icon slot="start" icon="mdi:refresh"></ha-icon>
        ${this._actionBusy ? label : html`<span class="haui-update-label-wide">${label}</span><span
          class="haui-update-label-narrow">${t('Check')}</span>`}
      </ha-button>` : nothing}
      <span class="haui-update-integration" title=${t('Integration')}>
        <span class="haui-update-integration-label">${t('Integration')}</span>
        <span class="haui-update-version-number">${versionLabel(integrationVersion)}</span>
      </span>
    </div>`;
  }

  /** What an update needs decided: where versions come from, how often to look, what to do with a find. */
  _renderDecisions(settings) {
    const automatic = Boolean(settingValue(settings, 'firmware_auto_update'));
    return html`<section class="haui-update-group">
      <div class="haui-field haui-update-field">
        <label for="update-channel">${t('Update channel')}</label>
        ${renderSelect('update-channel', settingValue(settings, 'firmware_update_channel'),
          FIRMWARE_UPDATE_CHANNELS.map((value) => ({
            value, label: value === 'dev' ? t('Development') : t('Stable'),
          })),
          (value) => setSetting(this, 'firmware_update_channel', value))}
        ${settings.firmware_manifest_url
          ? html`<div class="haui-field-hint is-persistent">${t('The custom manifest URL under Advanced overrides the channel for firmware.')}</div>`
          : html`<div class="haui-field-hint">${t('Stable releases, or published development builds, for firmware and display.')}</div>`}
      </div>
      ${renderField({
        id: 'update-interval',
        label: t('Check for a new version'),
        className: 'haui-update-field',
        control: secondsSelect(this, {
          id: 'update-interval', key: 'update_interval', settings,
          choices: UPDATE_INTERVAL_CHOICES, label: updateIntervalLabel,
        }),
      })}
      ${renderToggleField({
        id: 'update-firmware-auto',
        checked: automatic,
        label: t('Install firmware updates automatically'),
        hint: automatic
          ? t('A newer firmware installs by itself; the display file it needs follows after the restart.')
          : t('A newer firmware waits until you press Install.'),
        onChange: (next) => setSetting(this, 'firmware_auto_update', next),
      })}
    </section>`;
  }

  /** The settings most devices leave alone, folded away until a manifest URL is set. */
  _renderAdvanced(settings) {
    const automatic = Boolean(settingValue(settings, 'firmware_auto_update'));
    return html`<section class="haui-update-group">
      <details class="haui-update-advanced" ?open=${Boolean(settings.firmware_manifest_url)}>
        <summary>${t('Advanced')}</summary>
        <div class="haui-update-advanced-body">
          ${renderField({
            id: 'update-firmware-manifest-url',
            label: t('Custom manifest URL'),
            className: 'haui-update-field',
            control: html`<input id="update-firmware-manifest-url" class="haui-input" type="url"
              placeholder=${settingValue(settings, 'firmware_update_channel') === 'dev' ? '' : DEFAULT_FIRMWARE_MANIFEST_URL}
              .value=${String(settingValue(settings, 'firmware_manifest_url', ''))}
              @input=${(event) => setSetting(this, 'firmware_manifest_url', event.target.value.trim() || undefined, true)} />`,
            hint: t('The manifest names the firmware the HAUI Firmware entity offers. Leave empty to follow the channel above; a URL here overrides it (e.g. point a test panel at the manifest of a local test release to follow test builds).'),
          })}
          ${updateRow(this, {
            id: 'update-check-on-connect', key: 'check_on_connect', settings,
            label: t('Check for updates on connect'),
            hint: t('Run a release check after the device connects to Home Assistant.'),
          })}
          ${automatic ? renderField({
            id: 'update-install-delay',
            label: t('Wait before an automatic firmware install'),
            className: 'haui-update-field',
            control: secondsSelect(this, {
              id: 'update-install-delay', key: 'install_delay', settings, choices: INSTALL_DELAY_CHOICES,
              label: (seconds) => (seconds === 0 ? t('Start right away') : durationLabel(seconds)),
            }),
            hint: t('Time to install it now, put it off or skip the version in Updates.'),
          }) : nothing}
          ${updateRow(this, {
            id: 'update-tft-auto', key: 'auto_install', settings,
            label: t('Install display updates automatically'),
            hint: t('A firmware update restarts the device, which then needs a matching display file. When off, the display asks before it installs it.'),
          })}
          ${automatic || settingValue(settings, 'auto_install') ? html`${renderField({
            id: 'update-max-attempts',
            label: t('Failed attempts before it stops'),
            className: 'haui-update-field',
            control: renderNumberInput('update-max-attempts', settingValue(settings, 'max_attempts'), (raw) => {
              const attempts = parseInt(raw, 10);
              if (attempts >= 1 && attempts <= 10) setSetting(this, 'max_attempts', attempts, true);
            }, { min: 1, max: 10 }),
            hint: t('After this many failed automatic attempts at one version, the install waits for you or a newer version.'),
          })}${renderField({
            id: 'update-retry-interval',
            label: t('Wait between attempts'),
            className: 'haui-update-field',
            control: secondsSelect(this, {
              id: 'update-retry-interval', key: 'retry_interval', settings,
              choices: RETRY_INTERVAL_CHOICES, label: durationLabel,
            }),
          })}` : nothing}
        </div>
      </details>
    </section>`;
  }

  /**
   * The automatic firmware install waiting to start: when it starts, and the
   * choice to start it now, put it off or skip its version.
   */
  _renderScheduled(update) {
    const scheduled = update.firmware_scheduled;
    if (!scheduled) return nothing;
    const control = (action, seconds) => () => this._emit('update-control',
      seconds === undefined ? { action } : { action, seconds });
    // A block of the install section, not a card of its own: it reports on the
    // install the versions above offer.
    return html`<div class="haui-update-scheduled" role="status">
      <p>${t('Firmware {version} installs automatically {when}.')
        .replace('{version}', scheduled.version)
        .replace('{when}', relativeTime(scheduled.starts_at))}</p>
      <div class="haui-update-scheduled-actions">
        ${button({ label: t('Install now'), iconName: 'download', variant: 'primary', onClick: control('install_now') })}
        ${button({ label: t('In 1 hour'), iconName: 'clock-outline', onClick: control('defer', 3600) })}
        ${button({ label: t('In 1 day'), iconName: 'calendar', onClick: control('defer', 86400) })}
        ${button({ label: t('Skip this version'), iconName: 'skip-next', variant: 'quiet', onClick: control('skip') })}
      </div>
    </div>`;
  }

  /** When the automatic install tries again, or that it stopped trying. */
  _renderRetry(update) {
    /** @type {Array<[string, string]>} */
    const kinds = [['firmware_auto', t('Firmware')], ['tft_auto', t('Display')]];
    return kinds.map(([key, label]) => {
      const auto = update[key];
      if (auto?.stopped_reason) {
        return html`<p class="haui-update-retry is-stopped" role="status">${label}: ${
          t('Automatic install stopped after {count} failed attempts. Install it by hand or wait for a newer version.')
            .replace('{count}', String(auto.attempts))}</p>`;
      }
      if (auto?.next_attempt_at) {
        return html`<p class="haui-update-retry" role="status">${label}: ${
          t('Attempt {count} of {max} failed; the next try is {when}.')
            .replace('{count}', String(auto.attempts))
            .replace('{max}', String(auto.max_attempts))
            .replace('{when}', relativeTime(auto.next_attempt_at))}</p>`;
      }
      return nothing;
    });
  }

  /**
   * The settings that govern the install rows: the master switch, the three
   * decisions, then the folded rest. It is its own section, directly under the
   * install section, so a device's policy reads apart from its versions instead
   * of as a further block inside the same card.
   */
  _renderSettings() {
    if (!this.config) return nothing;
    const settings = this._settingsDraft || this.config.update || {};
    return html`<section class="haui-surface haui-update-settings" aria-label=${t('Update settings')}>
      ${sectionHeading({
        title: t('Update settings'),
        subtitle: t('How this device finds and installs updates.'),
        leading: html`<span class="haui-update-settings-icon">${icon('tune-variant')}</span>`,
        actions: renderToggle('update-enabled', Boolean(settingValue(settings, 'enabled')),
          (checked) => setSetting(this, 'enabled', checked), { label: t('Enable updates') }),
        className: 'haui-update-header',
      })}
      ${settingValue(settings, 'enabled')
        ? html`${this._renderDecisions(settings)}${this._renderAdvanced(settings)}`
        : html`<p class="haui-update-off-note">${t('Updates are disabled for this device.')}</p>`}
    </section>`;
  }

  render() {
    if (!this.open) return '';
    const status = this.deviceStatus;
    if (!status) {
      return html`<div class="haui-update-sidebar">${this._renderSettings()}</div>`;
    }
    const info = status.device_info || {};
    const update = status.update || {};
    const requiredTft = info.tft_required_version;
    const updatesEnabled = update.enabled !== false;
    const installing = update.firmware_installing || update.state === 'checking' || update.state === 'installing';
    // The hub installs only on a connected panel, and a status that failed to
    // refresh may describe one that went offline.
    const stale = status.connected !== true || Boolean(this.statusError);
    // Two sections, nothing loose between them: the install section carries the
    // status, the versions, their Install buttons (each with its picker under
    // it), a running install's progress and everything else an install reports
    // (failures, retries), and the settings section follows it. A block floating
    // on the sidebar's ground read as a third area.
    return html`<div class="haui-update-sidebar">
      <section class="haui-surface haui-update-overview">
        ${this._renderStatus(updateSummary(update))}
        ${stale ? html`<p class="haui-update-stale" role="status">${this.statusError
          ? t('Device status could not be refreshed: {error}').replace('{error}', this.statusError)
          : t('The panel is offline. These are the last versions it reported; install once it is back.')}</p>` : nothing}
        ${this._renderVersions({
          info, update, requiredTft, updatesEnabled,
          installDisabled: installing || this._actionBusy || stale,
        })}
        ${updatesEnabled ? this._renderRepair({
          available: update.repair_available,
          disabled: installing || this._actionBusy || stale,
        }) : nothing}
        ${this._renderProgress(update)}
        ${this._renderCheckAction(updatesEnabled, status.integration_version)}
        ${this._renderScheduled(update)}
        ${this._renderRetry(update)}
        ${this._checkError ? html`<p class="haui-update-error">${this._checkError}</p>` : nothing}
      </section>
      ${this._renderSettings()}
    </div>`;
  }
}

customElements.define('nspanel-updates-sidebar', UpdatesSidebar);
