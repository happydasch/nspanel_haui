// @ts-check
/**
 * NSPanel HAUI - device diagnostics for the Device side stack.
 *
 * The card has two states: a simple one (one status line) and an expanded one
 * (the status tiles, the preview's Show entities switch and tools, and the hub
 * details, which end with Copy report). Both are
 * plain render functions over the status payload the editor already polls; the
 * shell supplies the actions they can trigger.
 */
import { html, nothing } from '../lit-import.js';
import { t } from '../localize.js';
import { rssiStrengthClass, rssiBarCount, fmtRssi, fmtBaud, isOlderVersion } from '../device-info.js';
import { displayLabel, relativeTime, uptimeLabel } from './format.js';
import { button } from './button.js';
import { icon } from './icon.js';
import { closeHoverCard, infoTile, revealHoverCard, toggleHoverCard } from './info-tile.js';
import { deviceConnectionState } from '../device-status.js';
import { entityDisplayName } from '../haui-entity.js';

const LOG_PROBLEM = /^\[([^\]]*)\]\s+(WARNING|ERROR|CRITICAL)\b/;
// From this many drops in 24 hours the connection counts as an issue.
const UNSTABLE_DROPS = 3;
// Like the drops, a log warning older than a day is history, not an issue.
const LOG_WINDOW_MS = 86_400_000;

/** A WARNING or ERROR line of the last 24 hours; an undated one always counts. */
function recentLogProblem(/** @type {unknown} */ line, /** @type {number} */ now) {
  const match = typeof line === 'string' ? LOG_PROBLEM.exec(line) : null;
  if (!match) return false;
  const time = Date.parse(match[1]);
  return !Number.isFinite(time) || now - time <= LOG_WINDOW_MS;
}

/** "1 log warning" or "3 log warnings". */
function logWarnings(count) {
  return count === 1 ? t('1 log warning') : t('{count} log warnings').replace('{count}', String(count));
}

/** "1 disconnect in 24 h" or "3 disconnects in 24 h". */
function disconnects(count) {
  return count === 1 ? t('1 disconnect in 24 h') : t('{count} disconnects in 24 h').replace('{count}', String(count));
}

/** A duration in seconds as 45s / 12m / 1.5h; a missing value stays a dash. */
function fmtInterval(seconds) {
  if (seconds == null) return '-';
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`;
  return `${Number((seconds / 3600).toFixed(1))}h`;
}

/**
 * The readings both states show, derived once from the status payload.
 *
 * @param {any} status
 * @param {number} [now]
 */
export function diagnosticsModel(status, now = Date.now()) {
  const info = status?.device_info || {};
  const update = status?.update || {};
  const { connected } = deviceConnectionState(status);
  const logs = Array.isArray(status?.logs) ? status.logs : [];
  const logProblems = logs.filter((line) => recentLogProblem(line, now)).length;
  const requiredTft = info.tft_required_version;
  const tftPending = Boolean(info.tft_version && requiredTft && isOlderVersion(info.tft_version, requiredTft));
  const weakSignal = connected && rssiBarCount(info.rssi) === 1;
  const mismatch = status?.integration_version_mismatch === true;
  const updateFailed = update.state === 'error';
  const health = status?.connection_health || null;
  const drops = Number.isFinite(health?.drops_24h) ? health.drops_24h : 0;
  const unstable = drops >= UNSTABLE_DROPS;
  /** @type {{ key: string, label: string }[]} */
  const issues = [];
  if (!connected) issues.push({ key: 'offline', label: t('Offline') });
  if (mismatch) issues.push({ key: 'mismatch', label: t('Firmware version does not match the integration') });
  if (updateFailed) issues.push({ key: 'update', label: t('Display update failed') });
  else if (tftPending) issues.push({ key: 'tft', label: t('Display update pending') });
  if (weakSignal) issues.push({ key: 'wifi', label: t('Weak Wi-Fi signal') });
  if (unstable) issues.push({ key: 'unstable', label: disconnects(drops) });
  if (logProblems) {
    issues.push({ key: 'logs', label: logWarnings(logProblems) });
  }
  return {
    info, update, connected, logs, logProblems, tftPending, weakSignal, mismatch, updateFailed, issues,
    health, drops, unstable, stream: status?.camera_stream || null,
    uptime: connected && Number.isFinite(info.connection_uptime) ? info.connection_uptime : null,
  };
}

/** The header status button and its popover of current diagnostic findings. */
export function diagnosticsIcon(/** @type {ReturnType<typeof diagnosticsModel>} */ model) {
  const count = model.issues.length;
  const summary = count === 0 ? t('All good')
    : count === 1 ? t('1 issue') : t('{count} issues').replace('{count}', String(count));
  const labels = model.issues.map((issue) => issue.label);
  const label = `${t('Diagnostics')}: ${summary}`;
  const id = 'haui-diag-status-card';
  return html`<span class="haui-diag-status-wrap"
    @pointerenter=${revealHoverCard} @focusin=${revealHoverCard}>
    <button type="button" class=${`haui-diag-status ${count === 0 ? 'is-good' : 'is-warning'}`}
      aria-label=${label} aria-describedby=${id} aria-expanded="false"
      @click=${toggleHoverCard} @blur=${closeHoverCard} @keydown=${closeHoverCard}>
      ${icon(count === 0 ? 'check-circle-outline' : 'alert-circle-outline')}
      ${count ? html`<span class="haui-diag-status-count" aria-hidden="true">${count}</span>` : nothing}
    </button>
    <div class="haui-conn-card haui-diag-popover" id=${id} role="tooltip">
      <strong>${t('Diagnostics')}</strong>
      <p>${summary}</p>
      ${count ? html`<ul>${labels.map((issue) => html`<li>${issue}</li>`)}</ul>` : nothing}
    </div>
  </span>`;
}

export function diagnosticsSubtitle(model) {
  if (model.connected) {
    return model.uptime != null
      ? t('Online for {uptime}').replace('{uptime}', uptimeLabel(model.uptime))
      : t('Online');
  }
  return model.info.disconnected_since
    ? `${t('Offline')} · ${t('Last seen {time}').replace('{time}', relativeTime(model.info.disconnected_since))}`
    : t('Offline');
}

function signalBars(rssi) {
  const bars = rssiBarCount(rssi);
  const cls = rssiStrengthClass(rssi);
  return html`<span class="haui-rssi-bars" aria-hidden="true">
    ${[1, 2, 3, 4].map((index) => html`<span class=${`haui-rssi-bar ${bars >= index ? cls : ''}`}></span>`)}
  </span>`;
}

function displayState(model) {
  const { info, update } = model;
  const version = info.tft_version || t('Unknown');
  if (model.updateFailed) return html`${version} · <span class="is-danger">${t('update failed')}</span>`;
  if (update.state === 'installing') return html`${version} · <span class="is-warning">${t('installing')}</span>`;
  if (model.tftPending) return html`${version} · <span class="is-warning">${t('update pending')}</span>`;
  return version;
}

/**
 * The connection readings of the Connection card: how long the device has
 * been online (or that it is offline) and its Wi-Fi signal.
 */
export function connectionTiles(/** @type {ReturnType<typeof diagnosticsModel>} */ model) {
  const { info } = model;
  const unknown = t('Unknown');
  const latest = model.health?.recent_drops?.[0];
  // Offline, the drop that is going on; online, the latest the hub saw today.
  const dropReason = model.connected ? latest?.reason : info.last_disconnect_reason;
  const uptimeFacts = [
    model.connected
      ? [t('Last connected'), info.last_connection ? relativeTime(info.last_connection) : unknown]
      : [t('Disconnected'), info.disconnected_since ? relativeTime(info.disconnected_since) : unknown],
    ...(model.health ? [[t('Disconnects (24 h)'),
      model.drops ? `${model.drops} · ${relativeTime(latest?.time)}` : t('None'), model.unstable ? 'is-warning' : '']] : []),
    ...(dropReason ? [[t('Last drop'), dropReason]] : []),
  ];
  return [
    infoTile({
      key: 'uptime',
      label: model.connected ? t('Online for') : t('Status'),
      value: model.connected ? (model.uptime != null ? uptimeLabel(model.uptime) : t('Online')) : t('Offline'),
      tone: !model.connected ? 'is-danger' : model.unstable ? 'is-warning' : 'is-good',
      facts: uptimeFacts,
    }),
    infoTile({
      key: 'wifi', label: t('Wi-Fi'),
      value: fmtRssi(info.rssi), aside: signalBars(info.rssi),
      tone: model.weakSignal ? 'is-warning' : '',
      facts: [[t('SSID'), info.ssid || unknown], [t('IP address'), info.ip || unknown]],
    }),
  ];
}

/**
 * The camera stream's own numbers, for a panel that is showing one.
 *
 * A frame's cost is the panel's - the fills the display draws, the camera's
 * snapshot, the plan, the fence - and the stream writes them to the log once every
 * 30 s. The card reads the same totals, so a picture quality is judged from the
 * editor instead of from an integration log.
 *
 * @param {any} stream
 * @param {any} hass
 */
function streamTile(stream, hass) {
  if (!stream) return nothing;
  const confirmed = Number(stream.completed) || 0;
  const coarser = Number(stream.cell) > Number(stream.requested_cell);
  // The detail pass is what a coarser picture may still gain, so it is not the same
  // warning: `pending` is a pass that comes with the next calm frame and `added` is one
  // that landed, while `skipped` is the size of the area, not a fault of the stream.
  const detail = stream.detail === 'pending'
    ? t('{cell} px, with the next calm frame').replace('{cell}', String(stream.detail_cell))
    : stream.detail === 'added'
      ? t('{cell} px, added').replace('{cell}', String(stream.detail_cell))
      : stream.detail === 'skipped' ? t('not reachable at this size') : '';
  const dropped = ['busy', 'idle', 'stale', 'failed']
    .reduce((sum, key) => sum + (Number(stream[key]) || 0), 0);
  // A whole paint at High takes seconds, so the rate is worth showing only once a
  // draw has been confirmed; before that the stream is still drawing the picture.
  // An accepted frame that is still painting, or one that painted nothing, is no
  // frame achieved, which is why this gate and the rate are not `frames`.
  // The quality's number is the slowest a frame is paced at, so a stream is expected to
  // beat it: the tile shows the rate it is achieving and names the quality beside it,
  // because a comparison of the two reads as if beating it were a fault.
  const rate = confirmed
    ? t('{rate} fps').replace('{rate}', Number(stream.rate).toFixed(1))
    : t('Starting');
  const quality = t('{asked} fps or more').replace('{asked}', String(stream.fps));
  const blocks = t('{cell} px').replace('{cell}', String(stream.cell));
  return html`<div class="haui-diag-tile-wide">${infoTile({
    key: 'diag-camera-stream', label: t('Camera stream'), value: rate,
    tone: coarser ? 'is-warning' : '',
    facts: [
      [t('Camera'), entityDisplayName(hass, stream.entity) || stream.entity],
      [t('Picture quality'), quality],
      // The size a busy scene coarsens the picture to is the one fact a user can
      // act on, so it says both numbers rather than only the current one.
      [t('Block size'), coarser
        ? t('{cell} px, coarsened from {asked} px').replace('{cell}', String(stream.cell))
          .replace('{asked}', String(stream.requested_cell))
        : blocks, coarser && !detail ? 'is-warning' : ''],
      ...(detail ? [[t('Detail'), detail, stream.detail === 'skipped' ? '' : 'is-good']] : []),
      [t('Fills a frame'), String(Number(stream.fills) || 0)],
      [t('Snapshot'), `${Number(stream.snapshot_ms) || 0} ms`],
      [t('Plan'), `${Number(stream.plan_ms) || 0} ms`],
      [t('Draw time'), `${Number(stream.ack_ms) || 0} ms`],
      [t('Still frames'), String(Number(stream.unchanged) || 0)],
      [t('Frames dropped'), String(dropped), dropped ? 'is-warning' : ''],
    ],
    // What the number above sums, so a loss is not a black box: the log line and
    // Copy report are where each reason is counted on its own.
    note: t('A frame is dropped when the display was still painting, was dark, or the picture moved while it was planned; a refused draw counts too.'),
  })}</div>`;
}

/** The expanded state's readings: versions, the log, and a streaming camera's numbers. */
function tiles(model, status, hass, onLogs) {
  const { info } = model;
  const unknown = t('Unknown');
  const logValue = model.logProblems === 1 ? t('1 warning')
    : model.logProblems ? t('{count} warnings').replace('{count}', String(model.logProblems)) : t('No warnings');
  return html`<div class="haui-diag-tiles">
    ${infoTile({
      key: 'diag-firmware', label: t('Versions'),
      value: model.mismatch ? t('Mismatch') : info.yaml_version ? t('Matches') : unknown,
      tone: model.mismatch ? 'is-danger' : '',
      facts: [
        [t('Integration'), status?.integration_version || unknown],
        [t('Firmware (YAML)'), info.yaml_version || unknown, model.mismatch ? 'is-danger' : ''],
        [t('Display (TFT)'), displayState(model)],
        // The speed of the display link, beside the TFT it talks to: a panel
        // whose boot scan fell back to an older TFT runs slower than 921600.
        [t('Display link'), fmtBaud(info.display_baud)],
      ],
    })}
    ${infoTile({
      key: 'diag-log', label: t('Integration log'), value: logValue, tone: model.logProblems ? 'is-warning' : '',
      note: t('in the last 24 h'), onClick: onLogs,
    })}
    ${streamTile(model.stream, hass)}
  </div>`;
}

function idlePageLabel(idlePage) {
  switch (idlePage?.state) {
    case 'active': return t('Shown');
    case 'suspended': return t('Paused by an overlay');
    case 'offline': return t('Paused while offline');
    case 'held': return t('Held by the current page');
    case 'pending': return t('In {time}').replace('{time}', uptimeLabel(idlePage.idle_in));
    case 'off': return t('Off');
    default: return t('Unknown');
  }
}

/**
 * The entities the current page listens to, one entry per entity with the
 * attributes it reads, and their live state from Home Assistant.
 *
 * @param {any[]} listeners
 * @param {any} hass
 */
export function watchedEntities(listeners, hass) {
  /** @type {Map<string, string[]>} */
  const byEntity = new Map();
  for (const listener of listeners) {
    const attributes = byEntity.get(listener.item_id) || [];
    if (listener.attribute && !attributes.includes(listener.attribute)) attributes.push(listener.attribute);
    byEntity.set(listener.item_id, attributes);
  }
  return [...byEntity].map(([entityId, attributes]) => {
    const stateObj = hass?.states?.[entityId];
    const missing = Boolean(hass) && !stateObj;
    return {
      entityId,
      attributes,
      stateObj,
      name: entityDisplayName(hass, entityId) || entityId,
      value: !hass ? '' : missing ? t('Not found') : hass.formatEntityState(stateObj),
      problem: missing || stateObj?.state === 'unavailable',
    };
  });
}

/** Opens Home Assistant's own entity dialog. */
function openMoreInfo(/** @type {Event} */ event, /** @type {string} */ entityId) {
  /** @type {HTMLElement} */ (event.currentTarget).dispatchEvent(new CustomEvent('hass-more-info', {
    detail: { entityId }, bubbles: true, composed: true,
  }));
}

function entityRow(/** @type {ReturnType<typeof watchedEntities>[number]} */ entity) {
  const body = html`<span class="haui-diag-entity-name">${entity.name}</span>
    <span class=${`haui-diag-entity-state${entity.problem ? ' warn' : ''}`}>${entity.value}</span>
    <span class="haui-diag-entity-id">${[entity.entityId, entity.attributes.join(', ')].filter(Boolean).join(' · ')}</span>`;
  return entity.stateObj
    ? html`<button type="button" class="haui-diag-entity" title=${entity.entityId}
        @click=${(/** @type {Event} */ event) => openMoreInfo(event, entity.entityId)}>${body}</button>`
    : html`<div class="haui-diag-entity" title=${entity.entityId}>${body}</div>`;
}

/** The drops of the last 24 hours: the count and the latest, every one in the tooltip. */
function dropsRow(model) {
  const drops = model.health.recent_drops || [];
  const latest = drops[0];
  return {
    label: t('Disconnects (24 h)'),
    value: latest ? `${model.drops} · ${latest.reason} · ${relativeTime(latest.time)}` : t('None'),
    title: drops.map((drop) => `${relativeTime(drop.time)}: ${drop.reason}`).join('\n'),
    tone: model.unstable ? 'is-warning' : '',
  };
}

/** Device heartbeats that came late: the count and the longest gap. */
function lateHeartbeatsRow(health) {
  const count = health.late_heartbeats_24h || 0;
  return {
    label: t('Late heartbeats (24 h)'),
    value: count
      ? `${count} · ${t('longest {time}').replace('{time}', uptimeLabel(health.longest_heartbeat_gap))}`
      : t('None'),
    title: t('A heartbeat is late when it comes more than 1.5 intervals after the previous one'),
    tone: '',
  };
}

/**
 * What the hub is doing with the panel: the display, the idle page, how
 * steady the connection was and the entities the current page watches. The
 * raw listener and timer lists are developer detail and go into the report,
 * copied from the end of the section.
 */
function hubDetails(model, status, hass, onCopyReport) {
  const { connected } = model;
  const listeners = status?.active_listeners || [];
  const listenerCount = status?.active_listener_count ?? listeners.length;
  const timerCount = status?.active_timer_count ?? (status?.active_timers || []).length;
  const entities = watchedEntities(listeners, hass);
  const problems = entities.filter((entity) => entity.problem).length;
  const rows = [
    // Offline, the hub's display and idle readings are stale; the connection history is not.
    ...(connected ? [
      { label: t('Display'), value: displayLabel(status?.device_info?.display_state), title: '', tone: '' },
      { label: t('Idle page'), value: idlePageLabel(status?.idle_page), title: '', tone: '' },
    ] : []),
    ...(model.health ? [dropsRow(model), lateHeartbeatsRow(model.health)] : []),
  ];
  return html`<details class="haui-details-more haui-diag-internals">
    <summary>${t('Integration details')} ·${entities.length === 1 ? t('1 watched entity')
      : t('{count} watched entities').replace('{count}', String(entities.length))}${problems
      ? html` · <span class="is-warning">${problems === 1 ? t('1 unavailable')
        : t('{count} unavailable').replace('{count}', String(problems))}</span>` : nothing}</summary>
    ${rows.length ? html`<dl>${rows.map((row) => html`<div>
      <dt>${row.label}</dt><dd class=${row.tone} title=${row.title || nothing}>${row.value}</dd>
    </div>`)}</dl>` : nothing}
    ${entities.length ? html`<div class="haui-diag-entities" role="group" aria-label=${t('Watched entities')}>
      ${entities.map(entityRow)}
    </div>` : nothing}
    <p class="haui-diag-internals-note">${t('Listeners')} ${listenerCount} · ${t('Timers')} ${timerCount} · ${t('the report lists them')}</p>
    ${button({ label: t('Copy report'), iconName: 'content-copy', onClick: onCopyReport, disabled: !onCopyReport })}
  </details>`;
}

/** The preview's entity hover switch; the hover itself is mouse-only. */
function showEntitiesCheck(/** @type {boolean} */ checked, /** @type {(show: boolean) => void} */ onChange) {
  return html`<label class="haui-diag-check">
    <input type="checkbox" .checked=${checked} aria-describedby="haui-diag-check-hint"
      @change=${(/** @type {Event} */ event) => onChange(/** @type {HTMLInputElement} */ (event.currentTarget).checked)}>
    <span class="haui-diag-check-copy">
      <span>${t('Show entities in the preview')}</span>
      <span class="haui-diag-check-hint" id="haui-diag-check-hint">${t('Hover over a widget in the preview to see the Home Assistant entity it shows')}</span>
    </span>
  </label>`;
}

/**
 * @typedef {{ live: boolean, ready: boolean, canInteract: boolean, sandboxChanged: boolean,
 *   onReset: () => void, onRedraw: () => void }} PreviewTools
 */

/**
 * The preview's tools: in Simulated, the sandbox reset once an entity has a
 * simulated state; in Live, the interaction reset and the redraw, which wait
 * for the connected panel.
 */
function previewToolButtons(/** @type {PreviewTools} */ tools) {
  const { live, ready, canInteract, sandboxChanged, onReset, onRedraw } = tools;
  if (!live && !sandboxChanged) return nothing;
  return html`<div class="haui-diag-tools" role="group" aria-label=${t('Preview tools')}>
    ${live
      ? html`${button({ label: t('Reset interaction'), iconName: 'timer-refresh', onClick: onReset, disabled: !canInteract })}
        ${button({ label: t('Redraw display'), iconName: 'refresh', onClick: onRedraw, disabled: !canInteract })}`
      : button({ label: t('Reset sandbox'), iconName: 'refresh', onClick: onReset, disabled: !ready })}
  </div>`;
}

/**
 * The diagnostics card body for one device.
 *
 * @param {{ status: any, hass?: any, expanded?: boolean, onLogs?: () => void, onCopyReport?: () => void,
 *   showEntities?: boolean, onShowEntities?: (show: boolean) => void, previewTools?: PreviewTools|null }} options
 */
export function deviceDiagnostics({
  status, hass, expanded = false, onLogs, onCopyReport, showEntities = false, onShowEntities,
  previewTools = null,
}) {
  if (!status || !expanded) return '';
  const model = diagnosticsModel(status);
  return html`<section class="haui-device-diagnostics expanded" aria-label=${t('Diagnostics')}>
    ${tiles(model, status, hass, onLogs)}
    ${onShowEntities ? showEntitiesCheck(showEntities, onShowEntities) : nothing}
    ${previewTools ? previewToolButtons(previewTools) : nothing}
    ${hubDetails(model, status, hass, onCopyReport)}
  </section>`;
}

const ENTITY_ID = /\b([a-z_]+)\.[a-z0-9_]+\b/g;
const IPV4 = /\b\d{1,3}(?:\.\d{1,3}){3}\b/g;

/**
 * The camera stream's numbers, in the report's own English (it is read by
 * maintainers). Only the camera's domain is named, like a log line: an entity id
 * carries the room it points at.
 *
 * @param {any} stream
 */
function cameraStreamReport(stream) {
  if (!stream) return [];
  const domain = String(stream.entity || '').split('.')[0] || 'camera';
  const coarser = Number(stream.cell) > Number(stream.requested_cell);
  return [
    `Camera stream: ${domain}.<entity>, ${Number(stream.rate).toFixed(1)} fps`
      + ` over the last ${stream.rate_window}s, up ${stream.age}s`
      + ` (picture quality asks ${stream.fps} fps or more)`,
    `  Picture: ${stream.cell} px cells${coarser ? ` (coarsened from ${stream.requested_cell})` : ''}`
      + `, band ${stream.band}`,
    `  Per frame: ${stream.fills} fills, snapshot ${stream.snapshot_ms} ms, plan ${stream.plan_ms} ms`
      + `, draw ${stream.ack_ms} ms`,
    `  Frames: ${stream.frames} accepted, ${stream.completed} confirmed, ${stream.unchanged} still`
      + `, ${stream.busy} busy, ${stream.idle} dark, ${stream.stale} stale, ${stream.failed} failed`,
  ];
}

/** Hub log lines name entities and addresses: keep only an entity's domain. */
function scrubLogLine(/** @type {string} */ line) {
  return line.replace(IPV4, '<ip>').replace(ENTITY_ID, '$1.<entity>');
}

/**
 * A plain-text report for a bug report. It stays in English on purpose (it is
 * read by maintainers) and leaves out the SSID, the IP and the entity ids,
 * since it is meant to be pasted into a public issue.
 *
 * @param {string} name
 * @param {any} status
 * @param {Date} [now]
 */
export function diagnosticsReport(name, status, now = new Date()) {
  const model = diagnosticsModel(status, now.getTime());
  const { info, update, health } = model;
  const idlePage = status?.idle_page;
  const listeners = status?.active_listeners || [];
  const timers = status?.active_timers || [];
  const yesNo = (value) => (value ? 'yes' : 'no');
  const displayBaud = Number(info.display_baud);
  const lines = [
    'NSPanel HAUI diagnostics',
    `Device: ${name}`,
    `Generated: ${now.toISOString()}`,
    `Integration: ${status?.integration_version || 'unknown'}`,
    `Firmware (YAML): ${info.yaml_version || 'unknown'} (matches hub: ${yesNo(!model.mismatch)})`,
    `Display (TFT): ${info.tft_version || 'unknown'}${info.tft_required_version ? ` (required ${info.tft_required_version})` : ''}`,
    `Display link: ${Number.isFinite(displayBaud) && displayBaud > 0 ? `${displayBaud} bps` : 'unknown'}`,
    `Display update: ${update.state || 'idle'}${update.version ? ` ${update.version}` : ''}${update.last_error ? ` (${update.last_error})` : ''}`,
    `Connection: ${status?.connection_state || (model.connected ? 'connected' : 'disconnected')}`
      + (model.uptime != null ? `, up ${model.uptime}s` : ''),
    `Last disconnect: ${info.last_disconnect_reason || 'none'}${info.disconnected_since ? ` (${info.disconnected_since})` : ''}`,
    `Disconnects (24 h): ${health ? health.drops_24h : 'unknown'}`,
    ...(health?.recent_drops || []).map((drop) => `  ${drop.time} ${drop.reason}`),
    `Late heartbeats (24 h): ${health ? health.late_heartbeats_24h : 'unknown'}`
      + (health?.longest_heartbeat_gap != null ? `, longest ${health.longest_heartbeat_gap}s` : ''),
    `Wi-Fi signal: ${info.rssi != null && info.rssi !== '' ? `${info.rssi} dBm` : 'unknown'}`,
    `Current page: ${status?.current_page || 'unknown'}`,
    `Display: ${info.display_state || 'unknown'}`,
    `Idle page: ${idlePage?.state || 'unknown'}${idlePage?.idle_in != null ? ` (in ${idlePage.idle_in}s)` : ''}`,
    ...cameraStreamReport(status?.camera_stream),
    `Issues: ${model.issues.map((issue) => issue.key).join(', ') || 'none'}`,
    '',
    `Listeners (${status?.active_listener_count ?? listeners.length}):`,
    // Only the domain: entity ids carry room and people names.
    ...listeners.map((listener) => `  ${String(listener.item_id).split('.')[0]} [${listener.attribute || 'state'}] -> ${listener.callback_name}`),
    `Timers (${status?.active_timer_count ?? timers.length}):`,
    ...timers.map((timer) => `  ${timer.callback_name} (${timer.type} ${fmtInterval(timer.interval)})`),
    '',
    `Recent integration log (${model.logs.length} lines):`,
    ...model.logs.map(scrubLogLine),
  ];
  return `${lines.join('\n')}\n`;
}

