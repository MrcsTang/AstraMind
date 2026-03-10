/* ============================================================
   AstraMind — state.js
   Global state management: current step, statuses, navigation.
   Strict forward-only step locking.
   ============================================================ */

let currentStep = 1;
let latestCheckpoint = null;
let stepStatus = Object.fromEntries(STEPS.map(s => [s.id, 'pending']));
let currentSchema = {};
let editorState = {};
let stepFieldsCache = {};
let fieldSchemaCache = {};

/* ---- Helpers ---- */
const $ = id => document.getElementById(id);

function setCheckpoint(name) {
  if (name) {
    latestCheckpoint = name;
    $('cpName').textContent = name.replace(/\.json$/, '');
    saveProgressToSession();
  }
}

function setStatus(step, status) {
  stepStatus[step] = status;
  renderStepList();
  renderProgressBar();
  saveProgressToSession();
}

/**
 * Access control: the current step is fully interactive.
 * Past accepted/done/edited steps can be viewed in read-only mode.
 * Future steps remain locked.
 */
function canAccessStep(id) {
  if (id === currentStep) return true;
  // Allow read-only access to completed past steps
  const st = stepStatus[id];
  if (id < currentStep && (st === 'accepted' || st === 'done' || st === 'edited')) return true;
  return false;
}

/** Whether a step is in read-only review mode (past accepted step). */
function isReadOnlyStep(id) {
  return id !== currentStep && canAccessStep(id);
}

/** Track which step we are viewing (may differ from currentStep for read-only review). */
let viewingStep = 1;

function goToStep(id) {
  const step = STEPS.find(s => s.id === id);
  // If navigating to a past completed step, enter read-only view mode
  if (isReadOnlyStep(id)) {
    viewingStep = id;
    $('stepLabel').textContent = `Step ${id}  ${step.name}（只读回顾）`;
    renderStepList();
    renderProgressBar();
    renderMainContent();
    renderToolbar();
    return;
  }
  currentStep = id;
  viewingStep = id;
  $('stepLabel').textContent = `Step ${id}  ${step.name}`;
  renderStepList();
  renderProgressBar();
  renderMainContent();
  renderToolbar();

  // Auto-trigger generation for steps 2-7 if not yet done
  if (id >= 2 && stepStatus[id] === 'pending') {
    setTimeout(() => runRegenerate(), 600);
  }
}

/** Persist progress to sessionStorage so page refresh doesn't lose state. */
function saveProgressToSession() {
  try {
    sessionStorage.setItem('astramind_progress', JSON.stringify({
      currentStep,
      stepStatus,
      latestCheckpoint,
    }));
  } catch (_) {}
}

/**
 * 从 sessionStorage 恢复进度（仅限同一浏览器会话内的刷新）。
 * 新标签页/新窗口打开时 sessionStorage 为空，不会恢复旧进度。
 */
function restoreProgressFromSession() {
  try {
    const raw = sessionStorage.getItem('astramind_progress');
    if (!raw) return false;
    const saved = JSON.parse(raw);
    if (!saved || !saved.currentStep) return false;
    currentStep = saved.currentStep;
    viewingStep = currentStep;
    if (saved.stepStatus) {
      for (const [k, v] of Object.entries(saved.stepStatus)) {
        stepStatus[Number(k)] = v;
      }
    }
    if (saved.latestCheckpoint) {
      latestCheckpoint = saved.latestCheckpoint;
      $('cpName').textContent = latestCheckpoint.replace(/\.json$/, '');
    }
    return true;
  } catch (_) {
    return false;
  }
}

/**
 * 从后端 checkpoint 恢复进度（仅在 sessionStorage 有记录时调用，
 * 用于同步最新 checkpoint 名称）。
 * 新会话（新标签页/重新打开）不调用此函数，始终从全新状态开始。
 */
async function syncCheckpointFromBackend() {
  try {
    const data = await apiRequest('/api/wizard/progress');
    if (!data || !data.latest_checkpoint) return;
    // 只同步 checkpoint 名称，不覆盖 sessionStorage 中的步骤状态
    latestCheckpoint = data.latest_checkpoint;
    $('cpName').textContent = latestCheckpoint.replace(/\.json$/, '');
  } catch (_) {}
}

/* ---- UI Utilities ---- */
function toast(msg, type = 'info') {
  const el = document.createElement('div');
  el.className = `toast toast-${type}`;
  el.textContent = msg;
  $('toast-container').appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateX(20px)'; el.style.transition = 'all .3s'; }, 4000);
  setTimeout(() => el.remove(), 4500);
}

function showOverlay(msg = '处理中，请稍候') {
  $('overlayMsg').textContent = msg;
  $('overlay').classList.add('show');
}

function hideOverlay() {
  $('overlay').classList.remove('show');
}

function btnLoading(btn, on) {
  if (!btn) return;
  btn.classList.toggle('loading', on);
  btn.disabled = on;
}

function switchTab(tab) {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('is-active', b.dataset.tab === tab));
  document.querySelectorAll('.tab-content').forEach(c => c.classList.toggle('is-active', c.id === `tab-${tab}`));
}

function escapeHtml(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function toArray(v) { return Array.isArray(v) ? v : []; }
function toText(v) { return (v === null || v === undefined) ? '' : String(v); }

function pillClass(s) { return { done: 'done', accepted: 'accepted', edited: 'edited', failed: 'failed' }[s] || ''; }
function pillLabel(s) { return { done: '已生成', accepted: '已接受', edited: '已修改', failed: '失败', pending: '待处理' }[s] || '待处理'; }
