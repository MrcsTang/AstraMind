/* ============================================================
   AstraMind — thinking.js
   Thinking process display panel for each wizard step.
   Shows phased progress with timer during LLM processing.
   ============================================================ */

let _thinkingTimer = null;
let _thinkingStartTime = null;

/**
 * Create and insert a thinking panel into the main body.
 * @param {number} step - The wizard step number (2-7)
 * @param {string[]} phases - Array of phase descriptions
 * @returns {HTMLElement} The thinking panel element
 */
function createThinkingPanel(step, phases) {
  // Remove existing panel if any
  const existing = $('thinkingPanel');
  if (existing) existing.remove();

  const agentName = STEP_AGENT_NAMES[step] || `Agent ${step}`;
  const icon = STEP_ICONS[step] || '🤖';

  const panel = document.createElement('div');
  panel.className = 'thinking-panel';
  panel.id = 'thinkingPanel';

  let phasesHtml = '';
  phases.forEach((phase, i) => {
    phasesHtml += `
      <div class="thinking-phase pending" id="thinkPhase_${i}">
        <div class="phase-dot" id="phaseDot_${i}"></div>
        <span class="phase-text" id="phaseText_${i}">${escapeHtml(phase)}</span>
      </div>`;
    if (i < phases.length - 1) {
      phasesHtml += `<div class="phase-connector" id="phaseConn_${i}"></div>`;
    }
  });

  panel.innerHTML = `
    <div class="thinking-header">
      <div class="thinking-icon">${icon}</div>
      <div class="thinking-title">${agentName} 正在思考...</div>
      <div class="thinking-progress" id="thinkingProgress" style="font-size:11px;color:var(--text-muted);margin-left:auto;margin-right:8px">0/${phases.length}</div>
      <div class="thinking-timer" id="thinkingTimerDisplay">00:00</div>
    </div>
    <div class="thinking-phases">${phasesHtml}</div>
    <div class="thinking-summary" id="thinkingSummary"></div>
    <div class="thinking-footer">
      <div class="thinking-dots"><span></span><span></span><span></span></div>
      <span class="thinking-hint">Agent 正在处理，请稍候...</span>
    </div>`;

  // Insert after guide card in main body
  const body = $('mainBody');
  if (body) {
    const guide = body.querySelector('.guide-card');
    if (guide && guide.nextSibling) {
      body.insertBefore(panel, guide.nextSibling);
    } else {
      body.appendChild(panel);
    }
  }

  // Start timer
  _thinkingStartTime = Date.now();
  _thinkingTimer = setInterval(() => {
    const elapsed = Math.floor((Date.now() - _thinkingStartTime) / 1000);
    const m = String(Math.floor(elapsed / 60)).padStart(2, '0');
    const s = String(elapsed % 60).padStart(2, '0');
    const timerEl = $('thinkingTimerDisplay');
    if (timerEl) timerEl.textContent = `${m}:${s}`;
  }, 1000);

  return panel;
}

/**
 * Update the thinking panel to show a phase as active.
 * All phases before it become "done".
 */
function updateThinkingPhase(index, total) {
  // Mark previous phases as done
  for (let i = 0; i < index; i++) {
    const phaseEl = $(`thinkPhase_${i}`);
    const dotEl = $(`phaseDot_${i}`);
    const connEl = $(`phaseConn_${i}`);
    if (phaseEl) { phaseEl.className = 'thinking-phase done'; }
    if (dotEl) { dotEl.className = 'phase-dot done'; }
    if (connEl) { connEl.className = 'phase-connector done'; }
    if (phaseEl && !phaseEl.querySelector('.phase-check')) {
      const check = document.createElement('span');
      check.className = 'phase-check';
      check.textContent = '✓';
      phaseEl.appendChild(check);
    }
  }

  // Mark current phase as active
  const currentPhase = $(`thinkPhase_${index}`);
  const currentDot = $(`phaseDot_${index}`);
  if (currentPhase) { currentPhase.className = 'thinking-phase active'; }
  if (currentDot) { currentDot.className = 'phase-dot active'; }

  // Update progress counter
  const prog = $('thinkingProgress');
  if (prog) {
    const pct = total > 0 ? Math.round(((index + 1) / total) * 100) : 0;
    prog.textContent = `${index + 1}/${total} (${pct}%)`;
  }
}

/**
 * Mark all phases as done and show completion state.
 */
function completeThinking() {
  // Stop timer
  if (_thinkingTimer) { clearInterval(_thinkingTimer); _thinkingTimer = null; }

  // Calculate elapsed time
  const elapsed = _thinkingStartTime ? Math.floor((Date.now() - _thinkingStartTime) / 1000) : 0;
  const m = String(Math.floor(elapsed / 60)).padStart(2, '0');
  const s = String(elapsed % 60).padStart(2, '0');

  // Mark all phases as done
  let phaseCount = 0;
  let i = 0;
  while (true) {
    const phaseEl = $(`thinkPhase_${i}`);
    const dotEl = $(`phaseDot_${i}`);
    const connEl = $(`phaseConn_${i}`);
    if (!phaseEl) break;
    phaseEl.className = 'thinking-phase done';
    if (dotEl) dotEl.className = 'phase-dot done';
    if (connEl) connEl.className = 'phase-connector done';
    if (!phaseEl.querySelector('.phase-check')) {
      const check = document.createElement('span');
      check.className = 'phase-check';
      check.textContent = '✓';
      phaseEl.appendChild(check);
    }
    phaseCount++;
    i++;
  }

  // Update progress to 100%
  const prog = $('thinkingProgress');
  if (prog) prog.textContent = `${phaseCount}/${phaseCount} (100%)`;

  // Update title
  const panel = $('thinkingPanel');
  if (panel) {
    const title = panel.querySelector('.thinking-title');
    if (title) { title.textContent = '思考完成！'; title.style.color = 'var(--success)'; }

    // Build summary line
    const summary = $('thinkingSummary');
    if (summary) {
      summary.innerHTML = `✓ 已完成 ${phaseCount} 个阶段 · 耗时 ${m}:${s} — <span style="color:var(--text-muted)">点击展开详情</span>`;
      summary.onclick = () => panel.classList.toggle('expanded');
    }

    // Auto-collapse after short delay
    setTimeout(() => {
      if (panel) panel.classList.add('completed');
    }, 1200);
  }
}

/**
 * Remove the thinking panel and stop the timer.
 */
function removeThinking() {
  if (_thinkingTimer) { clearInterval(_thinkingTimer); _thinkingTimer = null; }
  const panel = $('thinkingPanel');
  if (panel) panel.remove();
}
