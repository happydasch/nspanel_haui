// @ts-check
import { html, nothing } from '../lit-import.js';
import { t } from '../localize.js';

/**
 * @typedef {{ phase: string, phase_started_at: string, started_at: string|null,
 *   expected_seconds: number, byte_progress?: boolean,
 *   transferred_bytes?: number|null, total_bytes?: number|null,
 *   remaining_seconds?: number|null, measured_at?: string|null }} UpdateProgress
 */

/** The steps an install goes through, as the hub names them. */
const STEPS = ['starting', 'transferring', 'verifying', 'done'];

/** @param {string} step */
function stepLabel(step) {
  switch (step) {
    case 'starting': return t('Starting');
    case 'transferring': return t('Transferring');
    case 'verifying': return t('Restarting and checking');
    default: return t('Done');
  }
}

/** @param {number} seconds */
function runningText(seconds) {
  return seconds < 60
    ? t('{seconds}s').replace('{seconds}', String(seconds))
    : t('{minutes} min running').replace('{minutes}', String(Math.floor(seconds / 60)));
}

/** @param {number} seconds */
function leftText(seconds) {
  return seconds < 60
    ? t('About {seconds}s left').replace('{seconds}', String(seconds))
    : t('About {minutes} min left').replace('{minutes}', String(Math.ceil(seconds / 60)));
}

/**
 * What is left of an install, in seconds, or null while nothing measures it.
 *
 * A display install measures itself: the panel reports the byte position the
 * display acknowledged, the hub turns the reports into a remaining time and the
 * moment it measured it, and this counts that down between two polls. Until the
 * reports span enough time there is no number, and inventing one is exactly
 * what made a one-minute transfer look like a quarter of an hour. A firmware
 * install reports no bytes at all, so the hub's usual duration is its estimate.
 *
 * @param {UpdateProgress} progress
 * @param {number} elapsed
 * @param {number} now
 * @returns {number|null}
 */
function remainingSeconds(progress, elapsed, now) {
  if (progress.byte_progress !== true) return progress.expected_seconds - elapsed;
  const remaining = progress.remaining_seconds;
  if (typeof remaining !== 'number' || !Number.isFinite(remaining)) return null;
  const measured = progress.measured_at ? Date.parse(progress.measured_at) : NaN;
  const since = Number.isFinite(measured) ? Math.max(0, (now - measured) / 1000) : 0;
  return Math.max(0, Math.round(remaining - since));
}

/**
 * Where a running firmware or display install is: its steps with the current
 * one marked, the time it has run and what is left. A display install's bar and
 * remaining time follow the bytes the panel acknowledged; a firmware install has
 * no such reports and follows the hub's usual duration. Both stay below done
 * until the device confirms the install.
 *
 * @param {{ progress: UpdateProgress|null|undefined, label: string, now?: number }} options
 */
export function updateProgress({ progress, label, now = Date.now() }) {
  if (!progress || !STEPS.includes(progress.phase) && progress.phase !== 'failed') return nothing;
  if (progress.phase === 'failed') {
    return html`<div class="haui-update-progress is-failed">
      <p class="haui-update-progress-time" role="status">${t('The update failed')}</p>
    </div>`;
  }
  const started = Date.parse(progress.started_at || progress.phase_started_at);
  const elapsed = Number.isFinite(started) ? Math.max(0, Math.round((now - started) / 1000)) : 0;
  const done = progress.phase === 'done';
  const total = progress.total_bytes || 0;
  const sent = progress.transferred_bytes || 0;
  const measured = progress.byte_progress === true && total > 0;
  const percent = done ? 100 : Math.min(95, Math.round(
    (measured ? sent / total : elapsed / progress.expected_seconds) * 100,
  ));
  const left = done ? null : remainingSeconds(progress, elapsed, now);
  const running = done ? '' : runningText(elapsed);
  // Every byte acknowledged means the display is writing the file and will
  // reboot; only the reconnect confirms the install itself.
  const complete = measured && sent >= total;
  const estimate = done ? t('Done')
    : complete ? t('Restarting and checking')
      : left === null ? ''
        : left > 0 ? leftText(left) : t('Taking longer than usual');
  const text = done || !running ? estimate : estimate ? `${running} · ${estimate}` : running;
  return html`<div class="haui-update-progress" role="progressbar" aria-label=${label}
    aria-valuemin="0" aria-valuemax="100" aria-valuenow=${String(percent)}
    aria-valuetext=${`${stepLabel(progress.phase)}: ${estimate || running}`}>
    <ol class="haui-update-steps">${STEPS.map((step) => html`<li
      class=${step === progress.phase ? 'is-current' : ''}
      aria-current=${step === progress.phase ? 'step' : nothing}>${stepLabel(step)}</li>`)}</ol>
    <div class="haui-update-progress-bar"><span style=${`--haui-update-progress: ${percent}%`}></span></div>
    <p class="haui-update-progress-time">${text}</p>
  </div>`;
}
