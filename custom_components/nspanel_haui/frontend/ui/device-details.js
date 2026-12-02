// @ts-check
import { html, nothing } from '../lit-import.js';
import { t } from '../localize.js';
import { uptimeLabel, relativeTime } from './format.js';
import { button, expandToggle } from './button.js';
import { icon } from './icon.js';
import { surface, sectionHeading } from './surface.js';
import {
  connectionTiles, deviceDiagnostics, diagnosticsIcon, diagnosticsModel, diagnosticsSubtitle,
} from './device-diagnostics.js';
import { infoTile, toggleHoverCard, closeHoverCard, revealHoverCard } from './info-tile.js';
import { rssiBarCount, rssiStrengthClass, fmtRssi } from '../device-info.js';
import { deviceConnectionState, hasUpdateAvailable } from '../device-status.js';

/**
 * The Device side stack of the Preview view: one dock of four tools (Themes, Logs, Updates and
 * Backups) that each open a sidebar of their own, then the connection and device facts and
 * Diagnostics. Device facts and diagnostics come from
 * the real status payload: facts the device did not report stay "Unknown", and
 * while it is offline they are marked stale.
 *
 * @param {{ name: string, status: any, hass?: any,
 *   onLogs?: () => void, onBackups?: () => void, onUpdates: () => void, onEditTheme?: () => void,
 *   onCopyReport?: () => void, detailsExpanded?: boolean, onToggleDetails?: () => void,
 *   updatesDetail?: string, themeDetail?: string, themeColor?: string,
 *   diagnosticsExpanded?: boolean, onToggleDiagnostics?: () => void,
 *   showEntities?: boolean, onShowEntities?: (show: boolean) => void,
 *   previewTools?: import('./device-diagnostics.js').PreviewTools|null,
 *   onOpenPage?: (() => void)|null, statusError?: string|null }} data
 *   `onOpenPage` shows the device's current page in the simulated preview; the
 *   Current page tile runs it on a click. `statusError` says why the last
 *   status poll failed: the facts shown are then the last ones read. The dock
 *   paints `themeColor` as the Themes cell's swatch and marks Updates while the
 *   status reports one.
 */
export function deviceDetails({
  name, status, hass, onLogs, onBackups, onUpdates, onEditTheme,
  updatesDetail = '', themeDetail = '', themeColor = '',
  onCopyReport,
  detailsExpanded = true, onToggleDetails, diagnosticsExpanded = false, onToggleDiagnostics,
  showEntities = false, onShowEntities, previewTools = null, onOpenPage = null, statusError = null,
}) {
  const info = status?.device_info || {};
  const { connected, tone, label: stateLabel } = deviceConnectionState(status);
  const stale = Boolean(status) && (!connected || Boolean(statusError));
  const unknown = t('Unknown');
  const recency = connected && Number.isFinite(info.connection_uptime)
    ? t('Online for {uptime}').replace('{uptime}', uptimeLabel(info.connection_uptime))
    : !connected && info.disconnected_since
      ? t('Last seen {time}').replace('{time}', relativeTime(info.disconnected_since))
      : '';
  // Expanded, tiles like the Diagnostics card: the connection readings (once there is a status), then
  // the device facts. The card carries no actions: Updates and Themes sit in the buttons below it.
  // The versions stay in Diagnostics and the Updates sidebar.
  const model = status ? diagnosticsModel(status) : null;
  const tiles = [
    ...(model ? connectionTiles(model) : []),
    infoTile({
      key: 'page', label: t('Current page'), value: status?.current_page || unknown,
      facts: [[t('Last panel update'), info.last_panel_update ? relativeTime(info.last_panel_update) : unknown]],
      note: onOpenPage ? t('Click to show this page in the simulated preview.') : '',
      onClick: onOpenPage,
    }),
    infoTile({
      key: 'network', label: t('IP address'), value: info.ip || unknown,
      facts: [[t('SSID'), info.ssid || unknown], [t('Wi-Fi signal'), fmtRssi(info.rssi)]],
    }),
  ];
  // The dock heads the stack, before the cards that describe the device: the four tools are what a
  // tap reaches first, and folding either card never moves them.
  return html`${sideActions({
    onLogs, onBackups, onUpdates, onEditTheme, updatesDetail, themeDetail, themeColor,
    updateAvailable: hasUpdateAvailable(status?.update),
  })}${surface({
    title: t('Connection'),
    subtitle: name,
    className: 'haui-device-details',
    leading: connectionStatus({ info, status, tone, stateLabel, recency, stale }),
    actions: expandToggle(detailsExpanded, onToggleDetails),
    onToggle: onToggleDetails,
    body: detailsExpanded ? html`<div class=${`haui-diag-tiles${stale ? ' is-stale' : ''}`} data-stale=${stale ? 'true' : 'false'}>${tiles}</div>${
      statusError ? html`<p class="haui-details-stale" role="status">${
        t('Device status could not be refreshed: {error}').replace('{error}', statusError)}</p>` : nothing}` : undefined,
  })}${model ? surface({
    title: t('Diagnostics'),
    subtitle: diagnosticsSubtitle(model),
    className: 'haui-diagnostics-card',
    leading: diagnosticsIcon(model),
    actions: expandToggle(diagnosticsExpanded, onToggleDiagnostics),
    onToggle: onToggleDiagnostics,
    body: diagnosticsExpanded
      ? deviceDiagnostics({
        status, hass, expanded: true, onLogs, onCopyReport, showEntities, onShowEntities, previewTools,
      })
      : undefined,
  }) : nothing}`;
}

/**
 * The four tools as one dock at the head of the side stack, above the Connection and Diagnostics
 * cards: an icon over its label, one cell per tool, on a ground of the card's own. **Themes** and
 * **Updates** carry a mark instead of the value they used to show on their trailing edge — the
 * current theme's background colour, a warn dot when an update is waiting. **Backups** opens the
 * device's YAML export and import, **Themes** the theme library with the device's theme selected,
 * **Logs** the hub's log lines with this device selected. What each one opens stays in its name for
 * a screen reader (`detail`) and in the hover title, so nothing is lost while the cells are too
 * narrow to show it; only the icon remains below 400px of column
 * (`styles/device-panel-styles.js`).
 *
 * @param {{ onLogs?: () => void, onBackups?: () => void, onUpdates: () => void,
 *   updatesDetail?: string, onEditTheme?: (() => void)|null, themeDetail?: string,
 *   themeColor?: string, updateAvailable?: boolean }} data
 */
function sideActions({
  onLogs, onBackups, onUpdates, onEditTheme, updatesDetail = '', themeDetail = '',
  themeColor = '', updateAvailable = false,
}) {
  // One computed custom property on the dock: the swatch the Themes cell paints, which CSS cannot
  // read otherwise. An unknown theme leaves it unset, so the cell carries no mark at all.
  const swatch = themeColor ? `--haui-theme-swatch: ${themeColor}` : nothing;
  /** @param {{ label: unknown, iconName: string, detail?: unknown, className?: string,
   *   onClick?: (() => void)|null }} tool */
  const cell = ({ label, iconName, detail = '', className = '', onClick }) => button({
    label, iconName, detail, onClick,
    className: `haui-dock-action ${className}`.trim(),
    title: String(detail ? `${label} – ${detail}` : label),
  });
  // An update waiting says so first, and the settings summary stays behind it: a cell has no room
  // for the value, so its name is the only place either fact is readable.
  const updatesText = updateAvailable
    ? [t('Update available'), updatesDetail].filter(Boolean).join(' · ')
    : updatesDetail;
  return html`<div class="haui-details-actions" style=${swatch}>${onEditTheme ? cell({
    label: t('Themes'), iconName: 'color', detail: themeDetail,
    className: themeColor ? 'is-theme' : '', onClick: onEditTheme,
  }) : nothing}${onLogs ? cell({
    label: t('Logs'), iconName: 'log', onClick: onLogs,
  }) : nothing}${cell({
    label: t('Updates'), iconName: 'update',
    detail: updatesText,
    className: updateAvailable ? 'is-pending' : '', onClick: onUpdates,
  })}${onBackups ? cell({
    label: t('Backups'), iconName: 'backup-restore', onClick: onBackups,
  }) : nothing}</div>`;
}

/**
 * The MDI icon of the connection state: the Wi-Fi strength the panel reports,
 * crossed out when there is no reading. A status without a hub connection
 * still shows its reading; the dot beside it keeps the connection tone.
 * Shared by the card heading and the Fleet device table.
 *
 * @param {any} status - the device status payload, or null while unavailable
 */
function connectionIconName(status) {
  const bars = rssiBarCount(status?.device_info?.rssi);
  if (!status) return 'wifi-strength-off-outline';
  if (bars) return `wifi-strength-${bars}`;
  return status.connected === true ? 'wifi-strength-outline' : 'wifi-off';
}

/**
 * The connection icon, coloured by the Wi-Fi strength the panel reports; the
 * status dot beside it keeps the connection tone.
 *
 * @param {any} status - the device status payload, or null while unavailable
 */
export function connectionIcon(status) {
  const bars = rssiBarCount(status?.device_info?.rssi);
  const strength = bars ? rssiStrengthClass(status.device_info.rssi) : '';
  return icon(connectionIconName(status), strength);
}

/**
 * The connection state as one icon in the card heading. Hover, focus or a tap
 * opens the details.
 *
 * @param {{ info: any, status: any, tone: string, stateLabel: string,
 *   recency: string, stale: boolean }} data
 */
function connectionStatus({ info, status, tone, stateLabel, recency, stale }) {
  const unknown = t('Unknown');
  const facts = [
    [t('Wi-Fi signal'), fmtRssi(info.rssi)],
    [t('SSID'), info.ssid || unknown],
    [t('IP address'), info.ip || unknown],
    [t('Last connected'), info.last_connection ? relativeTime(info.last_connection) : unknown],
  ];
  const label = recency ? `${stateLabel} · ${recency}` : stateLabel;
  // The aria-expanded attribute is static so a status poll never closes an open card.
  return html`<div class=${`haui-conn-status ${tone}`}
    @pointerenter=${revealHoverCard} @focusin=${revealHoverCard}>
    <button type="button" class="haui-conn-status-button" aria-label=${label}
      aria-describedby="haui-conn-card" aria-expanded="false"
      @click=${toggleHoverCard} @blur=${closeHoverCard} @keydown=${closeHoverCard}>
      ${connectionIcon(status)}<span class="haui-conn-status-dot"></span>
    </button>
    <div class="haui-conn-card" id="haui-conn-card" role="tooltip">
      ${sectionHeading({
        title: stateLabel,
        subtitle: recency,
        leading: html`<span class="haui-conn-status-dot"></span>`,
        className: 'haui-conn-card-head',
      })}
      ${status ? html`<dl>${facts.map(([name, value]) => html`<div><dt>${name}</dt><dd>${value}</dd></div>`)}</dl>` : nothing}
      ${stale ? html`<p class="haui-details-stale">${t('These values were reported before the device disconnected.')}</p>` : nothing}
    </div>
  </div>`;
}
