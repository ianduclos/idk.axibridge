// Shared popup lifecycle. No generator, event, history or project mutation logic.
const $ = id => document.getElementById(id);
let session = null;
let opener = null;
let inertBefore = [];
let returnTo = null;
let wired = false;
let epoch = 0;
export const benchProjectEpoch = () => epoch;

export function initBenchHost() {
  if (wired || !$('process-popup')) return;
  wired = true;
  const popup = $('process-popup');
  popup.setAttribute('role', 'dialog');
  popup.setAttribute('aria-modal', 'true');
  popup.setAttribute('aria-labelledby', 'process-title');
  popup.tabIndex = -1;
  $('process-expand').onclick = () => {
    const expanded = popup.classList.toggle('expanded');
    $('process-expand').textContent = expanded ? 'Restore' : 'Expand';
    $('process-expand').setAttribute('aria-pressed', String(expanded));
  };
  $('process-controls-toggle').onclick = () => {
    const visible = popup.classList.toggle('controls-open');
    $('process-controls-toggle').textContent = visible ? 'Hide controls' : 'Controls';
    $('process-controls-toggle').setAttribute('aria-expanded', String(visible));
  };
  $('process-close').onclick = () => session?.close();
  $('bench-return').onclick = () => returnTo?.();
  $('process-stop').onclick = () => $('btn-stop')?.click();
  const stop = $('btn-stop');
  const syncStop = () => { $('process-stop').disabled = !stop || stop.disabled || Boolean(stop.closest('[hidden]')); };
  syncStop();
  if (stop) new MutationObserver(syncStop).observe(stop.closest('#machine-state') || stop, { attributes:true, subtree:true, attributeFilter:['disabled','hidden'] });
  popup.addEventListener('mousedown', e => {
    if (e.target === popup) session?.close();
  });
  document.addEventListener('keydown', e => {
    if (!session || popup.hidden) return;
    if (e.key === 'Escape') {
      e.preventDefault(); e.stopImmediatePropagation();
      if (!session.cancelGesture?.()) session.close();
    } else if (e.key === 'Tab') {
      const controls = [...popup.querySelectorAll('button,input,select,textarea,summary,a[href],[tabindex="0"]')]
        .filter(el => !el.disabled && el.getClientRects().length && !el.closest('[hidden]'));
      const first = controls[0], last = controls.at(-1);
      if (!first) { e.preventDefault(); popup.focus(); return; }
      if (e.shiftKey && (document.activeElement === first || !popup.contains(document.activeElement))) {
        e.preventDefault(); last.focus();
      } else if (!e.shiftKey && (document.activeElement === last || !popup.contains(document.activeElement))) {
        e.preventDefault(); first.focus();
      }
    } else if (!e.target.matches('input,textarea,select,[contenteditable="true"]')) {
      // Let the adapter's capture-phase local undo run first; do not let the
      // hidden composition consume Delete or document shortcuts.
      if (e.key === 'Delete' || e.key === 'Backspace' || e.metaKey || e.ctrlKey) {
        e.preventDefault(); e.stopImmediatePropagation();
      }
    }
  }, true);
}

export function openBenchShell({ close, cancelGesture, reopen, origin = '' }) {
  initBenchHost();
  const popup = $('process-popup');
  if (!session) {
    opener = document.activeElement;
    inertBefore = [...document.body.children]
      .filter(el => el !== popup && el.tagName !== 'SCRIPT')
      .map(el => [el, el.inert]);
    inertBefore.forEach(([el]) => { el.inert = true; });
    // Opening is always the default popup. Expand/Restore never opens a new draft.
    popup.classList.remove('expanded', 'controls-open');
    $('process-expand').textContent = 'Expand';
    $('process-expand').setAttribute('aria-pressed', 'false');
    $('process-controls-toggle').textContent = 'Controls';
    $('process-controls-toggle').setAttribute('aria-expanded', 'false');
    resetBenchStatus();
  }
  session = { close, cancelGesture };
  returnTo = reopen || null;
  $('bench-return').hidden = !returnTo;
  $('process-origin').textContent = origin;
  clearBenchError();
  popup.hidden = false;
  $('process-close').focus({ preventScroll: true });
}
export function closeBenchShell() {
  $('process-popup').hidden = true;
  session = null;
  resetBenchStatus();
  inertBefore.forEach(([el, value]) => { el.inert = value; });
  inertBefore = [];
  clearBenchError();
  if (opener?.isConnected && opener.getClientRects().length) opener.focus({ preventScroll: true });
  else $('bench-return')?.focus({ preventScroll: true });
}
export function clearBenchError() {
  if (!$('process-error')) return;
  $('process-error').hidden = true;
  $('process-error-message').textContent = '';
  $('process-retry').onclick = null;
}
export function showBenchError(error, retry = null) {
  $('process-error-message').textContent = error?.message || String(error);
  $('process-error').hidden = false;
  $('process-retry').hidden = !retry;
  $('process-retry').onclick = retry;
}
export function resetBenchProject() {
  session?.close();
  epoch++;
  returnTo = null;
  if ($('bench-return')) $('bench-return').hidden = true;
  document.dispatchEvent(new Event('bench-project-reset'));
}


// ---- bench status bar ------------------------------------------------------
// THE standard for every bench (docs/MODULES.md, "Bench status bar"): wrap any
// call that can take more than a moment in one line,
//
//   const out = await benchTask('Recomposing', task => api.post(url, body, task), { done: 'Recomposed' });
//
// The bar shows the label and a live elapsed timer while it runs, and
// "Recomposed in 3.2 s" once it is done (kept until the next task). Passing
// `task` as the request options sends its id (X-Axb-Task); the server tags the
// progress events that request emits with it (events.progress_sink), so the bar
// turns determinate with the stage message — and only for its own tasks, never
// for Compose's generator or another tab. A call that reports nothing stays
// indeterminate: busy + elapsed + how long the last step took. Job-style work
// (polling) feeds the bar itself with `task.progress(frac, msg)`; frac null
// means "a stage message, share unknown". Errors are re-thrown untouched (show
// them with showBenchError as before); an aborted call is not a failure, and
// work that returns early because it was superseded calls `task.abandon()`.
// Overlapping tasks stack: the newest running one is shown, the count beside it.

const SHOW_AFTER_MS = 150;          // quicker than this never flashes a busy state
const tasks = new Map();            // id -> { label, done, started, frac, msg }
let taskSeq = 0;
let ticker = null;
let lastStep = null;                // { text, failed }

const seconds = ms => {
  const s = ms / 1000, whole = Math.round(s);
  return s < 9.95 ? `${s.toFixed(1)} s` : whole < 60 ? `${whole} s` : `${Math.floor(whole / 60)} min ${String(whole % 60).padStart(2, '0')} s`;
};
const cancelled = error => error?.name === 'AbortError' || error?.code === 'render_cancelled';

export async function benchTask(label, fn, { done = null } = {}) {
  const id = `bt-${Date.now().toString(36)}-${(++taskSeq).toString(36)}`;
  const entry = { label, done, started: performance.now(), frac: null, msg: '' };
  tasks.set(id, entry);
  const task = {
    task: id,
    progress(frac, msg = '') {
      if (tasks.get(id) !== entry) return;
      entry.frac = Number.isFinite(frac) ? Math.min(1, Math.max(0, frac)) : null;
      entry.msg = msg || '';
      renderBenchStatus();
    },
    // superseded work that returns normally (a cancelled job): not a finished step
    abandon() { entry.abandoned = true; },
  };
  startTicker();
  try {
    const out = await fn(task);
    finishTask(id, entry, entry.abandoned ? 'cancelled' : 'done');
    return out;
  } catch (error) {
    finishTask(id, entry, cancelled(error) ? 'cancelled' : 'failed');
    throw error;
  }
}

// SSE `gen` events carrying a `task` (main.js routes them here).
export function benchProgressEvent(ev) {
  const entry = tasks.get(ev?.task);
  if (!entry) return;                // not ours, or already finished
  entry.frac = typeof ev.frac === 'number' ? Math.min(1, Math.max(0, ev.frac)) : null;
  entry.msg = ev.msg || '';
  renderBenchStatus();
}

function finishTask(id, entry, how) {
  if (tasks.get(id) !== entry) return;   // the bench closed or reopened meanwhile
  tasks.delete(id);
  const took = seconds(performance.now() - entry.started);
  if (how === 'done') lastStep = { text: entry.done ? `${entry.done} in ${took}` : `${entry.label} · ${took}`, failed: false };
  else if (how === 'failed') lastStep = { text: `${entry.label} failed after ${took}`, failed: true };
  if (!tasks.size) stopTicker();
  renderBenchStatus();
}

function startTicker() {
  if (!ticker) ticker = setInterval(renderBenchStatus, 100);
  renderBenchStatus();
}
function stopTicker() { clearInterval(ticker); ticker = null; }

export function resetBenchStatus() {
  tasks.clear(); lastStep = null; stopTicker(); renderBenchStatus();
}

function renderBenchStatus() {
  const bar = $('bench-status');
  if (!bar) return;
  const now = performance.now();
  const running = [...tasks.values()].filter(t => now - t.started >= SHOW_AFTER_MS);
  const current = running.at(-1);
  const label = $('bench-status-label'), fill = $('bench-status-bar');
  if (!current) {
    bar.dataset.state = lastStep?.failed ? 'failed' : (lastStep ? 'done' : 'idle');
    const text = lastStep?.text || 'Ready';
    if (label.textContent !== text) label.textContent = text;
    $('bench-status-elapsed').textContent = '';
    $('bench-status-msg').textContent = '';
    $('bench-status-last').textContent = '';
    fill.style.width = '';
    return;
  }
  const determinate = current.frac != null;
  bar.dataset.state = determinate ? 'progress' : 'busy';
  const more = running.length > 1 ? ` (+${running.length - 1} more)` : '';
  const text = `${current.label}…${more}`;
  if (label.textContent !== text) label.textContent = text;   // the live region speaks on change only
  $('bench-status-elapsed').textContent = `${determinate ? `${Math.round(current.frac * 100)}% · ` : ''}${seconds(now - current.started)}`;
  $('bench-status-msg').textContent = current.msg;
  $('bench-status-last').textContent = lastStep && !lastStep.failed ? `last: ${lastStep.text}` : '';
  fill.style.width = determinate ? `${(current.frac * 100).toFixed(1)}%` : '';
}
