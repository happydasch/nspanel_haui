// @ts-check
import { html, nothing } from '../lit-import.js';
import { t } from '../localize.js';

/**
 * @typedef {{ phase: string, phase_started_at: string, started_at: string|null,
 *   expected_seconds: number, countdown?: boolean }} UpdateProgress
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
 * What is left of an install, in seconds, or null when it has no countdown.
 *
 * A firmware install has a known duration, so it counts down. A display
 * install's model figure is only the timeout yardstick: the panel reports no
 * transfer position, and showing the quarter-hour yardstick as a remaining
 * time would call a one-minute transfer late from its first second.
 *
 * @param {UpdateProgress} progress
 * @param {number} elapsed
 * @returns {number|null}
 */
function remainingSeconds(progress, elapsed) {
  if (progress.countdown !== true) return null;
  return Math.max(0, progress.expected_seconds - elapsed);
}

/**
 * Where a running firmware or display install is: its steps with the current
 * one marked, the time it has run and what is left. A firmware install counts
 * down from its known duration; a display install's bar follows the yardstick
 * but it shows only the elapsed time. Both stay below done until the device
 * confirms the install.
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
  const percent = done ? 100 : Math.min(
    95, Math.round((elapsed / progress.expected_seconds) * 100),
  );
  const left = done ? null : remainingSeconds(progress, elapsed);
  const running = done ? '' : runningText(elapsed);
  const estimate = done ? t('Done')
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
