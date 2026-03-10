/* ============================================================
   AstraMind — render.js (v3)
   Rendering: sidebar, toolbar, main content, editable preview,
   agent interaction, paper cards, exp-design editors.
   ============================================================ */

/* ---- Progress Bar ---- */
function renderProgressBar() {
  const bar = $('progressBar');
  let html = '';
  const doneCount = STEPS.filter(s =>
    stepStatus[s.id] === 'done' || stepStatus[s.id] === 'accepted' || stepStatus[s.id] === 'edited'
  ).length;
  STEPS.forEach((s, idx) => {
    const st = stepStatus[s.id];
    let cls = '';
    if (st === 'accepted') cls = 'accepted';
    else if (st === 'done' || st === 'edited') cls = 'done';
    else if (s.id === currentStep) cls = 'active';
    html += `<div class="progress-dot ${cls}" title="Step ${s.id}: ${s.name}"></div>`;
    if (idx < STEPS.length - 1) {
      html += `<div class="progress-seg ${(st === 'done' || st === 'accepted' || st === 'edited') ? 'done' : ''}"></div>`;
    }
  });
  html += `<span class="progress-text">${doneCount}/7</span>`;
  bar.innerHTML = html;
}

/* ---- Step List (Sidebar) ---- */
function renderStepList() {
  const c = $('stepList');
  c.innerHTML = '';
  STEPS.forEach((s, idx) => {
    const st = stepStatus[s.id];
    const isActive = s.id === currentStep;
    const locked = !canAccessStep(s.id);
    const div = document.createElement('div');
    div.className = `step-item${isActive ? ' is-active' : ''} is-${st}${locked ? ' is-locked' : ''}`;
    div.setAttribute('role', 'button');
    div.setAttribute('tabindex', '0');
    div.setAttribute('aria-label', `Step ${s.id}: ${s.name}`);
    div.innerHTML = `
      <div class="step-num">${st === 'accepted' ? '&#10003;' : s.id}</div>
      <div class="step-info">
        <div class="step-name">${s.name}</div>
        <div class="step-desc">${s.agent !== '' ? s.agent + '  ' : ''}${s.desc}</div>
        <div class="step-pill ${pillClass(st)}">${pillLabel(st)}</div>
      </div>
      ${idx < STEPS.length - 1 ? '<div class="step-connector"></div>' : ''}`;
    div.onclick = () => {
      if (locked) {
        toast('请先接受当前步骤才能进入下一步', 'error');
        return;
      }
      goToStep(s.id);
    };
    div.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); div.click(); } };
    c.appendChild(div);
  });
}

/* ---- Toolbar ---- */
function renderToolbar() {
  const bar = $('toolbarActions');
  bar.innerHTML = '';
  const step = viewingStep || currentStep;
  if (step === 1) return;
  const st = stepStatus[step];

  // Read-only mode: show badge + back button, no action buttons
  if (isReadOnlyStep(step)) {
    const badge = document.createElement('span');
    badge.style.cssText = 'font-size:12px;color:var(--accent);font-weight:600;padding:4px 10px;background:var(--accent-ghost);border:1px solid var(--accent);border-radius:var(--radius-sm);';
    badge.textContent = '👁 只读回顾';
    bar.appendChild(badge);
    const btnBack = document.createElement('button');
    btnBack.className = 'btn btn-primary btn-sm';
    btnBack.innerHTML = '<span class="btn-text">↩ 返回当前步骤</span>';
    btnBack.onclick = () => goToStep(currentStep);
    bar.appendChild(btnBack);
    return;
  }

  // Accept → Next step (only when done/edited)
  if (st === 'done' || st === 'edited') {
    const btnA = document.createElement('button');
    btnA.className = 'btn btn-success btn-sm';
    btnA.id = 'btnAccept';
    const nl = currentStep < 7 ? '接受 → 下一步' : '接受 → 完成';
    btnA.innerHTML = `<div class="spinner"></div><span class="btn-text">${nl}</span>`;
    btnA.onclick = runAccept;
    bar.appendChild(btnA);
  } else if (st === 'accepted') {
    const badge = document.createElement('span');
    badge.style.cssText = 'font-size:12px;color:var(--success);font-weight:600;padding:4px 10px;background:var(--success-ghost);border:1px solid var(--success);border-radius:var(--radius-sm);';
    badge.textContent = '✓ 已接受';
    bar.appendChild(badge);
  }

  // Retry button (when failed)
  if (st === 'failed') {
    const btnRetry = document.createElement('button');
    btnRetry.className = 'btn btn-primary btn-sm';
    btnRetry.id = 'btnRetry';
    btnRetry.innerHTML = '<div class="spinner"></div><span class="btn-text">🔄 重新生成</span>';
    btnRetry.title = '重新运行当前步骤';
    btnRetry.onclick = () => {
      setStatus(currentStep, 'pending');
      runRegenerate();
    };
    bar.appendChild(btnRetry);
  }

  // Interrupt button
  const btnInterrupt = document.createElement('button');
  btnInterrupt.className = 'btn btn-warning btn-sm';
  btnInterrupt.id = 'btnInterrupt';
  btnInterrupt.innerHTML = '<span class="btn-text">⏪ 中断</span>';
  btnInterrupt.title = '回撤到本步骤推理之前的状态';
  btnInterrupt.onclick = runInterrupt;
  bar.appendChild(btnInterrupt);

  // Destroy button
  const btnDestroy = document.createElement('button');
  btnDestroy.className = 'btn btn-danger btn-sm';
  btnDestroy.id = 'btnDestroy';
  btnDestroy.innerHTML = '<span class="btn-text">🗑️ 销毁</span>';
  btnDestroy.title = '清除所有记录，回到第一步';
  btnDestroy.onclick = runDestroy;
  bar.appendChild(btnDestroy);
}

/* ---- Main Content ---- */
function renderMainContent() {
  const body = $('mainBody');
  body.innerHTML = '';
  const step = viewingStep || currentStep;
  if (step === 1) { renderStep1Content(body); }
  else { renderStepNContent(body, step); }
}

function renderStep1Content(container) {
  const st = stepStatus[1];
  const isDone = st === 'done' || st === 'accepted';
  container.innerHTML = `
    <div class="guide-card">
      <div class="guide-icon">${STEP_ICONS[1]}</div>
      <div class="guide-body">
        <div class="guide-title">欢迎使用 AstraMind 研究助手</div>
        <div class="guide-text">输入你的研究想法，AstraMind 将通过 7 个专家 Agent 逐步帮你完成：想法升级 → 文献调研 → 理论建模 → 方案设计 → 实验设计 → 论文撰写。<br>当前支持两种模式：逐步研究与一键全流程。自动编排模式后续再开放。</div>
      </div>
    </div>
    ${isDone ? `<div class="s1-success-banner"><span class="s1-success-icon">✓</span><div class="s1-success-body"><span class="s1-success-title">研究计划已初始化</span><span class="s1-success-hint">点击左侧 Step 2 或下方按钮继续</span></div><button class="btn btn-success btn-sm" onclick="goToStep(2)">前往 Step 2 →</button></div>` : ''}
    <div class="card">
      <div class="card-title">💡 研究想法</div>
      <div class="card-body">
        <div><label class="field-label">核心研究想法 *</label><textarea id="idea" placeholder="描述你的科研思路、研究假设或技术方向…\n\n例：利用大语言模型的 In-Context Learning 能力来自动化科学假设生成与实验设计" style="min-height:140px;"></textarea></div>
      </div>
    </div>
    <div class="card s1-meta-card">
      <div class="s1-meta-header" id="s1MetaToggle">
        <div class="card-title" style="margin-bottom:0;">⚙️ 约束与元数据<span class="s1-meta-optional">可选</span></div>
        <span class="s1-meta-arrow" id="s1MetaArrow">▾</span>
      </div>
      <div class="s1-meta-body" id="s1MetaBody">
        <div class="two-col">
          <div><label class="field-label">⏱ 时间线</label><input type="text" id="meta_timeline" placeholder="例：2 months" /></div>
          <div><label class="field-label">🖥 算力预算</label><input type="text" id="meta_compute" placeholder="例：1xA100" /></div>
        </div>
        <div><label class="field-label">🎯 目标会议/期刊（逗号分隔）</label><input type="text" id="meta_venues" placeholder="例：ICLR, NeurIPS, CVPR" /></div>
        <div><label class="field-label">📋 其他偏好/约束（每行一条）</label><textarea id="meta_preferences" placeholder="例：偏好 Transformer 架构&#10;只用开源数据集" style="min-height:50px;"></textarea></div>
      </div>
    </div>
    <div class="s1-action-bar">
      <button class="btn btn-primary btn-lg s1-btn-main" id="btnInit"><div class="spinner"></div><span class="btn-text">${isDone ? '🔄 重新初始化' : '🚀 开始研究'}</span></button>
      <div class="s1-action-divider"><span>或</span></div>
      <button class="btn btn-neutral s1-btn-alt" id="btnRunAll" title="一次性运行全部 6 个 Agent，耗时较长"><div class="spinner"></div><span class="btn-text">⚡ 一键运行全流程（A1-A6）</span></button>
    </div>
    <div class="card ctx-module">
      <div class="card-title">📁 项目上下文环境（Vibe Research）</div>
      <div class="card-body">
        <div class="ctx-dropzone" id="ctxDropzone">
          <input id="ctxFileInput" type="file" multiple class="ctx-dropzone-input" />
          <div class="ctx-dropzone-content">
            <div class="ctx-dropzone-icon">📂</div>
            <div class="ctx-dropzone-text">拖拽文件到此处，或 <span class="ctx-dropzone-link">点击选择文件</span></div>
            <div class="ctx-dropzone-hint">支持 .md .pdf .py .json .yaml .csv .ipynb 等格式，可多选</div>
          </div>
          <div class="ctx-dropzone-status" id="ctxAssignStatus"></div>
        </div>
        <div id="ctxBindings" class="ctx-file-list">
          <div class="ctx-empty">
            <div class="ctx-empty-icon">📭</div>
            <div class="ctx-empty-text">尚未添加项目上下文文件</div>
            <div class="ctx-empty-hint">上传代码、论文、数据描述等文件，系统会自动分配给最匹配的智能体</div>
          </div>
        </div>
      </div>
    </div>`;
  $('btnInit').onclick = runInit;
  $('btnRunAll').onclick = runAll;
  // Meta section collapsible toggle
  const metaToggle = $('s1MetaToggle');
  if (metaToggle) {
    metaToggle.onclick = () => {
      const body = $('s1MetaBody');
      const arrow = $('s1MetaArrow');
      if (body) body.classList.toggle('collapsed');
      if (arrow) arrow.classList.toggle('collapsed');
    };
  }
  if (typeof initProjectContextBindings === 'function') initProjectContextBindings();
}

/* ---- Step N Content (Steps 2-7) ---- */
function renderStepNContent(container, step) {
  const stepInfo = STEPS.find(s => s.id === step);
  const st = stepStatus[step];
  const icon = STEP_ICONS[step] || '🤖';
  const desc = STEP_DESCRIPTIONS[step] || '';

  let html = `
    <div class="guide-card">
      <div class="guide-icon">${icon}</div>
      <div class="guide-body">
        <div class="guide-title">Step ${step} — ${stepInfo.name}</div>
        <div class="guide-text">${desc}</div>
      </div>
    </div>`;

  // Step 2: Idea candidates card carousel
  if (step === 2) {
    html += `
      <div class="card" id="panel-candidates">
        <div class="card-title">💡 Idea 候选方案</div>
        <div class="card-body">
          <div id="candidatesHint" style="display:flex;align-items:center;gap:10px;padding:10px 12px;background:var(--primary-ghost);border:1px solid var(--primary);border-radius:var(--radius-md);">
            <span style="font-size:18px;">💡</span>
            <div style="flex:1;">
              <div style="font-size:12px;font-weight:600;color:var(--primary);">等待 AstraCritic (A1) 自动运行</div>
              <div style="font-size:11px;color:var(--text-secondary);margin-top:2px;">进入本步骤后自动启动，分析 Idea 并生成升级候选方案</div>
            </div>
          </div>
          <div id="candidatesCarousel" class="idea-cards-scroll" style="display:none;"></div>
          <div id="candidatesCarouselHint" class="idea-cards-hint" style="display:none;">← 左右滑动查看所有候选方案，点击卡片选择</div>
        </div>
      </div>`;
  }

  // Editable preview (all steps 2-7)
  if (step >= 2) {
    html += `
      <div class="card" id="panel-context-preview">
        <div class="card-title">📎 当前智能体上下文</div>
        <div class="card-body" id="agentContextBody">
          <div class="md-empty">未配置与当前智能体匹配的项目上下文文件</div>
        </div>
      </div>`;

    html += `
      <div class="card" id="panel-preview">
        <div class="preview-label">当前步骤产出预览</div>
        <div class="editable-preview" id="editablePreview">
          <div class="md-empty">等待智能体生成内容…</div>
        </div>
      </div>`;
  }

  if (step === 7) {
    const isReady = ['done', 'edited', 'accepted'].includes(stepStatus[step]);
    html += `
      <div class="card" id="panel-download">
        <div class="card-title">📥 下载研究计划</div>
        <div class="card-body">
          <p style="font-size:12px;color:var(--text-secondary);margin-bottom:10px;">智能体已将前六步的成果整合为完整研究计划文档，可在上方预览区查看和编辑。</p>
          <div class="btn-row">
            <button class="btn btn-primary btn-sm" id="btnDownloadMd" ${isReady ? '' : 'disabled'} title="${isReady ? '' : '请先等待智能体完成'}"><div class="spinner"></div><span class="btn-text">📄 下载 Markdown</span></button>
            <button class="btn btn-neutral btn-sm" id="btnDownloadPdf" ${isReady ? '' : 'disabled'} title="${isReady ? '' : '请先等待智能体完成'}"><div class="spinner"></div><span class="btn-text">📑 下载 PDF</span></button>
          </div>
        </div>
      </div>`;
  }

  // Agent interaction module (for all steps 2-7) — hidden in read-only mode
  if (!isReadOnlyStep(step)) {
    html += `
      <div class="card" id="panel-agent-chat">
        <div class="card-title">💬 与智能体交互改进</div>
        <div class="card-body">
          <div class="agent-chat-messages" id="agentChatMessages"></div>
          <label class="field-label">提出修改建议（Ctrl+Enter 发送）</label>
          <textarea id="agentChatInput" placeholder="针对上方产出内容提出改进建议，智能体将据此重新生成…" style="min-height:80px;"></textarea>
          <div class="btn-row" style="margin-top:6px;">
            <button class="btn btn-primary btn-sm" id="btnAgentChat"><div class="spinner"></div><span class="btn-text">发送建议</span></button>
          </div>
        </div>
      </div>`;
  }

  container.innerHTML = html;

  // --- Event bindings ---
  if (step === 2) {
    // Card clicks are bound inside renderIdeaCards()
  }

  if (step === 7) {
    const btnMd = $('btnDownloadMd');
    if (btnMd) btnMd.onclick = () => downloadFile('/api/download/markdown', 'research_plan.md');
    const btnPdf = $('btnDownloadPdf');
    if (btnPdf) btnPdf.onclick = () => downloadFile('/api/download/pdf', 'research_plan.pdf');
  }

  const btnChat = $('btnAgentChat');
  if (btnChat) btnChat.onclick = sendStepChat;

  const chatInput = $('agentChatInput');
  if (chatInput) {
    chatInput.addEventListener('keydown', e => {
      if (e.key === 'Enter' && e.ctrlKey) { e.preventDefault(); if (btnChat) btnChat.click(); }
    });
  }

  autoLoadStep(step);
}

/* ---- Auto Load Step Fields ---- */
async function autoLoadStep(step) {
  const effectiveStep = viewingStep || currentStep;
  if (effectiveStep < 2) return;
  try {
    await loadStepFields();
    if (!isReadOnlyStep(effectiveStep) && typeof loadAgentContextForCurrentStep === 'function') {
      await loadAgentContextForCurrentStep();
    }
  } catch (_) {}
}

/* ---- Editable Preview Rendering ---- */
function renderEditablePreview() {
  const preview = $('editablePreview');
  if (!preview) return;
  const step = viewingStep || currentStep;
  const readOnly = isReadOnlyStep(step);
  const roAttr = readOnly ? ' readonly' : '';
  const fields = stepFieldsCache[step];
  if (!fields || !Object.values(fields).some(v => v !== null && v !== undefined && v !== '')) {
    preview.innerHTML = '<div class="md-empty">等待智能体生成内容…</div>';
    return;
  }

  let html = '';

  if (step === 2) {
    const idea = fields.selected_upgraded_idea || '';
    const challenges = fields.phenomena_challenges || '';
    html = `
      <div class="preview-field">
        <label class="field-label">选定的升级 Idea</label>
        <textarea id="prev_selected_upgraded_idea" style="min-height:120px;">${escapeHtml(idea)}</textarea>
      </div>
      <div class="preview-field">
        <label class="field-label">选择理由 — 针对的痛点与优势分析</label>
        <textarea id="prev_phenomena_challenges" style="min-height:150px;">${escapeHtml(challenges)}</textarea>
      </div>`;
  } else if (step === 3) {
    const limitations = Array.isArray(fields.limitations) ? fields.limitations.join('\n') : (fields.limitations || '');
    html = `
      <div class="preview-field">
        <label class="field-label">现有研究局限（每行一条）</label>
        <textarea id="prev_limitations" style="min-height:100px;font-family:var(--mono);font-size:12px;">${escapeHtml(limitations)}</textarea>
      </div>
      <div class="preview-field">
        <label class="field-label">相关文献</label>
        <div id="prevPaperCardsContainer"></div>
      </div>`;
  } else if (step === 4) {
    const modeling = fields.problem_modeling || '';
    const insights  = fields.theoretical_insights || '';
    const tContribs = Array.isArray(fields.theoretical_contributions)
      ? fields.theoretical_contributions.join('\n') : (fields.theoretical_contributions || '');
    html = `
      <div class="preview-field">
        <label class="field-label">问题建模</label>
        <textarea id="prev_problem_modeling" style="min-height:140px;">${escapeHtml(modeling)}</textarea>
      </div>
      <div class="preview-field">
        <label class="field-label">理论洞察</label>
        <textarea id="prev_theoretical_insights" style="min-height:140px;">${escapeHtml(insights)}</textarea>
      </div>
      <div class="preview-field">
        <label class="field-label">理论贡献（每行一条）</label>
        <textarea id="prev_theoretical_contributions" style="min-height:100px;font-family:var(--mono);font-size:12px;">${escapeHtml(tContribs)}</textarea>
      </div>`;
  } else if (step === 5) {
    // Don't pre-fill before A4 has actually run.
    if (stepStatus[5] === 'pending') {
      preview.innerHTML = '<div class="md-empty">等待 AstraArchitect (A4) 生成内容…</div>';
      return;
    }
    const candidates = Array.isArray(fields.solution_candidates) ? fields.solution_candidates : [];
    const selectedName = fields.selected_solution || '';
    // Determine selected index
    let selectedIdx = 0;
    candidates.forEach((c, i) => {
      if ((c.name || '').trim().toLowerCase() === selectedName.trim().toLowerCase()) selectedIdx = i;
    });
    // Build idea-card style horizontal carousel (mirrors Step 2 design)
    const cardsHtml = candidates.map((c, i) => {
      const name = escapeHtml(c.name || `方案 ${i + 1}`);
      const descFull = c.description || '';
      const desc = escapeHtml(descFull.slice(0, 200)) + (descFull.length > 200 ? '…' : '');
      const innov = typeof c.innovation_score === 'number' ? (c.innovation_score * 100).toFixed(0) : '-';
      const feasib = typeof c.feasibility_score === 'number' ? (c.feasibility_score * 100).toFixed(0) : '-';
      const perspHtml = Array.isArray(c.perspective_analyses) ? c.perspective_analyses.map(p => {
        const icon = p.perspective === 'conservative' ? '🛡️' : p.perspective === 'innovative' ? '🚀' : '⚙️';
        const label = p.perspective === 'conservative' ? '保守派' : p.perspective === 'innovative' ? '创新派' : '工程派';
        return `<div class="idea-card-section">
          <div class="idea-card-label">${icon} ${label} · ${(p.theory_alignment_score || 0).toFixed(2)}</div>
          <div class="idea-card-content">${escapeHtml((p.recommendation || 'neutral').slice(0, 120))}${(p.recommendation || '').length > 120 ? '…' : ''}</div>
        </div>`;
      }).join('') : '';
      return `<div class="idea-card${i === selectedIdx ? ' selected' : ''}" data-sol-idx="${i}" onclick="selectSolutionCard(${i})">
        <div class="idea-card-header" style="display:flex;justify-content:space-between;align-items:center;">
          <span>方案 ${i + 1} &nbsp;&#127775; ${innov}% &nbsp;&#9989; ${feasib}%</span>
          <button class="btn btn-neutral" style="font-size:10px;padding:2px 8px;height:auto;min-height:0;flex-shrink:0;"
            onclick="event.stopPropagation();openSolutionModal(${i})">查看详情</button>
        </div>
        <div class="idea-card-idea" style="font-weight:600;">${name}</div>
        <div class="idea-card-section" style="padding:5px 8px;">
          <div class="idea-card-content">${desc}</div>
        </div>
        ${perspHtml}
      </div>`;
    }).join('');
    // Per-candidate methodological contributions for initially selected card
    const selCandidate = candidates[selectedIdx] || {};
    const perContribs  = Array.isArray(selCandidate.methodological_contributions) && selCandidate.methodological_contributions.length
      ? selCandidate.methodological_contributions
      : (Array.isArray(fields.methodological_contributions) ? fields.methodological_contributions : []);
    const mContribs = perContribs.join('\n');
    html = `
      ${candidates.length ? `
        <div class="preview-field">
          <label class="field-label">候选方案（点击卡片选定）</label>
          <div class="idea-cards-scroll" id="solutionCarousel">${cardsHtml}</div>
          <div class="idea-cards-hint">${candidates.length > 1 ? '← 左右滑动查看所有候选方案，点击卡片选择' : ''}</div>
        </div>` : ''}
      <input type="hidden" id="prev_selected_solution" value="${escapeHtml(selectedName)}">
      <div class="preview-field" id="solutionContribPanel">
        <label class="field-label">已选方案 — 方法贡献</label>
        <textarea id="prev_methodological_contributions" style="min-height:100px;font-family:var(--mono);font-size:12px;">${escapeHtml(mContribs)}</textarea>
      </div>
      ${fields.new_solution ? `
      <div class="preview-field" id="solutionNewSolPanel">
        <label class="field-label">新的解决方案（A4 自动展开，可编辑）</label>
        <textarea id="prev_new_solution" style="min-height:140px;">${escapeHtml(fields.new_solution)}</textarea>
      </div>` : ''}`;
  } else if (step === 6) {
    const solution = fields.new_solution || '';
    html = `
      <div class="preview-field">
        <label class="field-label">新方案</label>
        <textarea id="prev_new_solution" style="min-height:150px;">${escapeHtml(solution)}</textarea>
      </div>
      <div class="preview-field">
        <label class="field-label">实验设计</label>
        <div id="prevExpDesignContainer"></div>
      </div>`;
  } else if (step === 7) {
    const mdContent = fields.markdown_content || '';
    if (!mdContent) {
      preview.innerHTML = '<div class="md-empty">等待 AstraScribe (A6) 生成内容…</div>';
      return;
    }
    html = `
      <div class="preview-field">
        <label class="field-label">研究计划全文（可直接编辑 Markdown）</label>
        <textarea id="prev_markdown_content" style="min-height:420px;font-family:var(--mono);font-size:12px;">${escapeHtml(mdContent)}</textarea>
      </div>`;
  }

  if (!html.trim()) {
    preview.innerHTML = '<div class="md-empty">当前步骤暂无产出内容</div>';
  } else {
    preview.innerHTML = html;
    // Read-only mode: disable all inputs
    if (readOnly) {
      preview.querySelectorAll('textarea, input, select').forEach(el => {
        el.setAttribute('readonly', '');
        el.style.opacity = '0.7';
        el.style.cursor = 'default';
      });
      preview.querySelectorAll('button').forEach(el => {
        el.disabled = true;
        el.style.opacity = '0.5';
      });
    }
    // Initialize embedded editors for complex fields
    if (step === 3 && fields.related_work) {
      renderPaperCardsEditor('related_work', fields.related_work, 'prevPaperCardsContainer');
    }
    if (step === 6 && fields.exp_design) {
      renderExpDesignEditor('exp_design', fields.exp_design, 'prevExpDesignContainer');
    }
    // Step 7: attach real-time sidebar sync listener
    if (step === 7 && !readOnly) {
      attachStep7RealtimeSync();
    }
  }
}

/* ---- Collect Editable Preview as Patch ---- */
function collectPreviewPatch(step) {
  const patch = {};
  if (step === 2) {
    const idea = $('prev_selected_upgraded_idea');
    const chall = $('prev_phenomena_challenges');
    if (idea) patch.selected_upgraded_idea = idea.value.trim();
    if (chall) patch.phenomena_challenges = chall.value.trim();
  } else if (step === 3) {
    const lim = $('prev_limitations');
    if (lim) patch.limitations = lim.value.split('\n').map(l => l.trim()).filter(Boolean);
    patch.related_work = collectPaperCardsValue('related_work');
  } else if (step === 4) {
    const modelEl = $('prev_problem_modeling');
    const insEl = $('prev_theoretical_insights');
    const tcEl = $('prev_theoretical_contributions');
    if (modelEl) patch.problem_modeling = modelEl.value.trim();
    if (insEl)   patch.theoretical_insights = insEl.value.trim();
    if (tcEl)    patch.theoretical_contributions = tcEl.value.split('\n').map(l => l.trim()).filter(Boolean);
  } else if (step === 5) {
    const selEl = $('prev_selected_solution');
    const mcEl  = $('prev_methodological_contributions');
    const nsEl  = $('prev_new_solution');
    if (selEl) patch.selected_solution = selEl.value.trim();
    if (mcEl)  patch.methodological_contributions = mcEl.value.split('\n').map(l => l.trim()).filter(Boolean);
    if (nsEl && nsEl.value.trim()) patch.new_solution = nsEl.value.trim();
  } else if (step === 6) {
    const sol = $('prev_new_solution');
    if (sol) patch.new_solution = sol.value.trim();
    patch.exp_design = collectExpDesignValue('exp_design');
  } else if (step === 7) {
    const mc = $('prev_markdown_content');
    if (mc) patch.markdown_content = mc.value;
  }
  return patch;
}

/* ---- Step 7: Real-time Sidebar Sync ---- */

/**
 * Debounce helper: returns a debounced version of fn.
 */
function _debounce(fn, ms) {
  let t;
  return function(...args) {
    clearTimeout(t);
    t = setTimeout(() => fn.apply(this, args), ms);
  };
}

/**
 * Attach an oninput listener to the Step 7 markdown textarea so that
 * typing in the editor updates the right sidebar panel in real-time.
 * Also override the download buttons to use the live textarea content.
 */
function attachStep7RealtimeSync() {
  const ta = $('prev_markdown_content');
  if (!ta) return;

  // Real-time sidebar update (debounced 400ms)
  const syncSidebar = _debounce((text) => {
    if (typeof updateSidebarMarkdownDirect === 'function') {
      updateSidebarMarkdownDirect(text);
    }
  }, 400);

  ta.addEventListener('input', () => syncSidebar(ta.value));

  // Override Markdown download: use live textarea content
  const btnMd = $('btnDownloadMd');
  if (btnMd) {
    btnMd.onclick = () => {
      const text = ta ? ta.value : '';
      if (!text) { toast('暂无内容可下载', 'warn'); return; }
      const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = 'research_plan.md';
      document.body.appendChild(a); a.click();
      document.body.removeChild(a); URL.revokeObjectURL(url);
    };
  }

  // Override PDF download: POST current content to server for rendering
  const btnPdf = $('btnDownloadPdf');
  if (btnPdf) {
    btnPdf.onclick = async () => {
      const text = ta ? ta.value : '';
      if (!text) { toast('暂无内容可下载', 'warn'); return; }
      btnLoading(btnPdf, true);
      try {
        // First save the current content, then request PDF
        await apiRequest('/api/wizard/update', {
          method: 'POST',
          body: JSON.stringify({ step: 7, patch: { markdown_content: text } }),
        });
        await downloadFile('/api/download/pdf', 'research_plan.pdf');
      } catch (e) {
        toast('PDF 下载失败: ' + e.message, 'error');
      } finally {
        btnLoading(btnPdf, false);
      }
    };
  }
}




/* ---- Paper Cards Editor ---- */
function normalizePaperCard(card = {}) {
  return {
    title: toText(card.title), source: toText(card.source), venue: toText(card.venue), year: toText(card.year),
    url: toText(card.url), code_available: Boolean(card.code_available), code_url: toText(card.code_url),
    problem_setting: toText(card.problem_setting), core_method: toText(card.core_method),
    experiment_setup: toText(card.experiment_setup), main_findings: toText(card.main_findings),
    limitations: toArray(card.limitations),
  };
}

function renderPaperCardsEditor(key, rawValue, containerId) {
  const targetId = containerId || 'stepFields';
  editorState[key] = toArray(rawValue).map(normalizePaperCard);
  const old = document.getElementById(`editor_${key}`);
  if (old) old.remove();
  const box = document.createElement('div');
  box.className = 'editor-box';
  box.id = `editor_${key}`;

  const addRow = document.createElement('div');
  addRow.className = 'btn-row';
  const addBtn = document.createElement('button');
  addBtn.className = 'btn btn-neutral btn-sm';
  addBtn.textContent = '+ 新增论文卡片';
  addBtn.onclick = () => { editorState[key].push(normalizePaperCard({})); renderPaperCardsEditor(key, editorState[key], targetId); };
  addRow.appendChild(addBtn);
  const cs = document.createElement('span');
  cs.style.cssText = 'font-size:11px;color:var(--text-muted);';
  cs.textContent = `共 ${editorState[key].length} 篇`;
  addRow.appendChild(cs);
  box.appendChild(addRow);

  if (!editorState[key].length) {
    const e = document.createElement('div');
    e.style.cssText = 'color:var(--text-muted);font-size:12px;padding:8px 0;';
    e.textContent = '暂无论文，点击「+ 新增论文卡片」添加。';
    box.appendChild(e);
  }

  editorState[key].forEach((card, idx) => {
    const item = document.createElement('div');
    item.className = 'editor-item';
    item.innerHTML = `
      <div class="editor-item-header"><span class="editor-item-title">论文 ${idx + 1} ${card.title ? '— ' + card.title.slice(0, 40) : ''}</span></div>
      <div><label class="field-label">标题</label><input type="text" id="pc_${key}_${idx}_title" value="${card.title.replaceAll('"', '&quot;')}" placeholder="论文标题"/></div>
      <div class="two-col"><div><label class="field-label">来源</label><input type="text" id="pc_${key}_${idx}_source" value="${card.source.replaceAll('"', '&quot;')}" placeholder="ArXiv/NeurIPS"/></div><div><label class="field-label">会议/期刊</label><input type="text" id="pc_${key}_${idx}_venue" value="${card.venue.replaceAll('"', '&quot;')}" placeholder="ICLR/CVPR"/></div></div>
      <div class="two-col"><div><label class="field-label">年份</label><input type="number" id="pc_${key}_${idx}_year" value="${card.year}" placeholder="2024"/></div><div><label class="field-label">链接</label><input type="url" id="pc_${key}_${idx}_url" value="${card.url.replaceAll('"', '&quot;')}" placeholder="https://"/></div></div>
      <div class="two-col"><div class="checkbox-row"><input type="checkbox" id="pc_${key}_${idx}_code_available" ${card.code_available ? 'checked' : ''}/><label>代码可用</label></div><div><label class="field-label">代码链接</label><input type="url" id="pc_${key}_${idx}_code_url" value="${card.code_url.replaceAll('"', '&quot;')}" placeholder="https://github.com/"/></div></div>
      <div><label class="field-label">问题设定</label><textarea id="pc_${key}_${idx}_problem_setting">${escapeHtml(card.problem_setting)}</textarea></div>
      <div><label class="field-label">核心方法</label><textarea id="pc_${key}_${idx}_core_method">${escapeHtml(card.core_method)}</textarea></div>
      <div><label class="field-label">实验设置</label><textarea id="pc_${key}_${idx}_experiment_setup">${escapeHtml(card.experiment_setup)}</textarea></div>
      <div><label class="field-label">主要发现</label><textarea id="pc_${key}_${idx}_main_findings">${escapeHtml(card.main_findings)}</textarea></div>
      <div><label class="field-label">局限性（每行一条）</label><textarea id="pc_${key}_${idx}_limitations" style="font-family:var(--mono);font-size:12px;">${toArray(card.limitations).join('\n')}</textarea></div>`;
    const rmBtn = document.createElement('button');
    rmBtn.className = 'btn btn-danger btn-sm';
    rmBtn.textContent = '删除';
    rmBtn.onclick = () => { editorState[key].splice(idx, 1); renderPaperCardsEditor(key, editorState[key], targetId); };
    item.querySelector('.editor-item-header').appendChild(rmBtn);
    box.appendChild(item);
  });
  const parentEl = $(targetId);
  if (parentEl) parentEl.appendChild(box);
}

function collectPaperCardsValue(key) {
  const cards = [];
  const items = toArray(editorState[key]);
  for (let i = 0; i < items.length; i++) {
    const title = document.getElementById(`pc_${key}_${i}_title`)?.value?.trim() || '';
    if (!title) continue;
    const yr = document.getElementById(`pc_${key}_${i}_year`)?.value?.trim() || '';
    const yrN = Number(yr);
    cards.push({
      title,
      source: document.getElementById(`pc_${key}_${i}_source`)?.value?.trim() || null,
      venue: document.getElementById(`pc_${key}_${i}_venue`)?.value?.trim() || null,
      year: yr && Number.isFinite(yrN) ? yrN : null,
      url: document.getElementById(`pc_${key}_${i}_url`)?.value?.trim() || null,
      code_available: Boolean(document.getElementById(`pc_${key}_${i}_code_available`)?.checked),
      code_url: document.getElementById(`pc_${key}_${i}_code_url`)?.value?.trim() || null,
      problem_setting: document.getElementById(`pc_${key}_${i}_problem_setting`)?.value?.trim() || null,
      core_method: document.getElementById(`pc_${key}_${i}_core_method`)?.value?.trim() || null,
      experiment_setup: document.getElementById(`pc_${key}_${i}_experiment_setup`)?.value?.trim() || null,
      main_findings: document.getElementById(`pc_${key}_${i}_main_findings`)?.value?.trim() || null,
      limitations: (document.getElementById(`pc_${key}_${i}_limitations`)?.value || '').split('\n').map(l => l.trim()).filter(Boolean),
    });
  }
  return cards;
}

/* ---- Experiment Design Editor ---- */
function normalizeRepo(r = {}) {
  return { name: toText(r.name), url: toText(r.url), stars: toText(r.stars), fit_reason: toText(r.fit_reason), todo_modules: toArray(r.todo_modules) };
}

function normalizeSolutionPlan(v = {}) {
  return {
    objective: toText(v.objective), architecture: toText(v.architecture),
    training_flow: toArray(v.training_flow), inference_flow: toArray(v.inference_flow),
    key_tricks: toArray(v.key_tricks), risks: toArray(v.risks),
  };
}

function renderExpDesignEditor(key, rawValue, containerId) {
  const targetId = containerId || 'stepFields';
  const value = rawValue || {};
  editorState[key] = {
    tasks: toArray(value.tasks), datasets: toArray(value.datasets), metrics: toArray(value.metrics),
    baselines: toArray(value.baselines), ablations: toArray(value.ablations),
    expected_findings: toArray(value.expected_findings), failure_modes: toArray(value.failure_modes),
    repo_recommendations: toArray(value.repo_recommendations).map(normalizeRepo),
    mvp_plan: normalizeSolutionPlan(value.mvp_plan || {}),
    full_plan: normalizeSolutionPlan(value.full_plan || {}),
  };

  const old = document.getElementById(`editor_${key}`);
  if (old) old.remove();
  const box = document.createElement('div');
  box.className = 'editor-box';
  box.id = `editor_${key}`;

  const efl = { tasks: '任务', datasets: '数据集', metrics: '评估指标', baselines: '基线方法', ablations: '消融实验', expected_findings: '预期发现', failure_modes: '失败模式' };
  ['tasks', 'datasets', 'metrics', 'baselines', 'ablations', 'expected_findings', 'failure_modes'].forEach(field => {
    const div = document.createElement('div');
    div.innerHTML = `<label class="field-label">${efl[field] || field}（每行一条）</label><textarea id="ed_${key}_${field}" style="font-family:var(--mono);font-size:12px;">${toArray(editorState[key][field]).join('\n')}</textarea>`;
    box.appendChild(div);
  });

  const rh = document.createElement('div');
  rh.className = 'editor-item-header';
  rh.style.marginTop = '4px';
  rh.innerHTML = '<span class="editor-item-title">推荐代码仓库</span>';
  const arb = document.createElement('button');
  arb.className = 'btn btn-neutral btn-sm';
  arb.textContent = '+ 新增仓库';
  arb.onclick = () => { editorState[key].repo_recommendations.push(normalizeRepo({})); renderExpDesignEditor(key, editorState[key], targetId); };
  rh.appendChild(arb);
  box.appendChild(rh);

  editorState[key].repo_recommendations.forEach((repo, idx) => {
    const item = document.createElement('div');
    item.className = 'editor-item';
    item.innerHTML = `
      <div class="editor-item-header"><span class="editor-item-title">仓库 ${idx + 1}${repo.name ? ' — ' + repo.name : ''}</span></div>
      <div class="two-col"><div><label class="field-label">名称</label><input type="text" id="repo_${key}_${idx}_name" value="${repo.name.replaceAll('"', '&quot;')}" placeholder="仓库名称"/></div><div><label class="field-label">链接</label><input type="url" id="repo_${key}_${idx}_url" value="${repo.url.replaceAll('"', '&quot;')}" placeholder="https://github.com/"/></div></div>
      <div><label class="field-label">Star 数</label><input type="number" id="repo_${key}_${idx}_stars" value="${repo.stars}" placeholder="1234"/></div>
      <div><label class="field-label">适用原因</label><textarea id="repo_${key}_${idx}_fit_reason">${escapeHtml(repo.fit_reason)}</textarea></div>
      <div><label class="field-label">需要修改的模块（每行一条）</label><textarea id="repo_${key}_${idx}_todo_modules" style="font-family:var(--mono);font-size:12px;">${toArray(repo.todo_modules).join('\n')}</textarea></div>`;
    const rmBtn = document.createElement('button');
    rmBtn.className = 'btn btn-danger btn-sm';
    rmBtn.textContent = '删除';
    rmBtn.onclick = () => { editorState[key].repo_recommendations.splice(idx, 1); renderExpDesignEditor(key, editorState[key], targetId); };
    item.querySelector('.editor-item-header').appendChild(rmBtn);
    box.appendChild(item);
  });

  const plbl = { mvp_plan: 'MVP 实施计划', full_plan: '完整实施计划' };
  const pflbl = { objective: '目标', architecture: '架构设计', training_flow: '训练流程（每行一步）', inference_flow: '推理流程（每行一步）', key_tricks: '关键技巧（每行一条）', risks: '风险（每行一条）' };
  ['mvp_plan', 'full_plan'].forEach(variant => {
    const v = editorState[key][variant] || normalizeSolutionPlan({});
    const item = document.createElement('div');
    item.className = 'editor-item';
    item.innerHTML = `
      <div class="editor-item-title">${plbl[variant]}</div>
      <div><label class="field-label">${pflbl.objective}</label><input type="text" id="${variant}_${key}_objective" value="${toText(v.objective).replaceAll('"', '&quot;')}" placeholder="目标"/></div>
      <div><label class="field-label">${pflbl.architecture}</label><textarea id="${variant}_${key}_architecture">${escapeHtml(toText(v.architecture))}</textarea></div>
      <div><label class="field-label">${pflbl.training_flow}</label><textarea id="${variant}_${key}_training_flow" style="font-family:var(--mono);font-size:12px;">${toArray(v.training_flow).join('\n')}</textarea></div>
      <div><label class="field-label">${pflbl.inference_flow}</label><textarea id="${variant}_${key}_inference_flow" style="font-family:var(--mono);font-size:12px;">${toArray(v.inference_flow).join('\n')}</textarea></div>
      <div><label class="field-label">${pflbl.key_tricks}</label><textarea id="${variant}_${key}_key_tricks" style="font-family:var(--mono);font-size:12px;">${toArray(v.key_tricks).join('\n')}</textarea></div>
      <div><label class="field-label">${pflbl.risks}</label><textarea id="${variant}_${key}_risks" style="font-family:var(--mono);font-size:12px;">${toArray(v.risks).join('\n')}</textarea></div>`;
    box.appendChild(item);
  });
  const parentEl = $(targetId);
  if (parentEl) parentEl.appendChild(box);
}

function collectExpDesignValue(key) {
  const lk = ['tasks', 'datasets', 'metrics', 'baselines', 'ablations', 'expected_findings', 'failure_modes'];
  const result = {};
  lk.forEach(field => {
    result[field] = (document.getElementById(`ed_${key}_${field}`)?.value || '').split('\n').map(l => l.trim()).filter(Boolean);
  });
  const repos = [];
  const items = toArray(editorState[key]?.repo_recommendations);
  for (let i = 0; i < items.length; i++) {
    const name = document.getElementById(`repo_${key}_${i}_name`)?.value?.trim() || '';
    const url = document.getElementById(`repo_${key}_${i}_url`)?.value?.trim() || '';
    if (!name || !url) continue;
    const sr = document.getElementById(`repo_${key}_${i}_stars`)?.value?.trim() || '';
    const sn = Number(sr);
    repos.push({
      name, url,
      stars: sr && Number.isFinite(sn) ? sn : null,
      fit_reason: document.getElementById(`repo_${key}_${i}_fit_reason`)?.value?.trim() || '',
      todo_modules: (document.getElementById(`repo_${key}_${i}_todo_modules`)?.value || '').split('\n').map(l => l.trim()).filter(Boolean),
    });
  }
  result.repo_recommendations = repos;
  const rv = variant => ({
    objective: document.getElementById(`${variant}_${key}_objective`)?.value?.trim() || '',
    architecture: document.getElementById(`${variant}_${key}_architecture`)?.value?.trim() || '',
    training_flow: (document.getElementById(`${variant}_${key}_training_flow`)?.value || '').split('\n').map(l => l.trim()).filter(Boolean),
    inference_flow: (document.getElementById(`${variant}_${key}_inference_flow`)?.value || '').split('\n').map(l => l.trim()).filter(Boolean),
    key_tricks: (document.getElementById(`${variant}_${key}_key_tricks`)?.value || '').split('\n').map(l => l.trim()).filter(Boolean),
    risks: (document.getElementById(`${variant}_${key}_risks`)?.value || '').split('\n').map(l => l.trim()).filter(Boolean),
  });
  result.mvp_plan = rv('mvp_plan');
  result.full_plan = rv('full_plan');
  return result;
}

/* ---- Idea Card Carousel (Step 2) ---- */

/**
 * Try to parse a candidate entry, which may be a plain string,
 * a JSON-encoded string, or a plain object.
 */
function tryParseCandidate(c) {
  if (typeof c === 'object' && c !== null) {
    const idea = c.idea || c.title || c.content || c.description || c.text ||
      Object.values(c).find(v => typeof v === 'string' && v.length > 10) || '';
    return {
      idea,
      pros:  c.pros  || c.advantages || c.strengths || null,
      risks: c.risks || c.cons || c.pain_points || c.challenges || null,
    };
  }
  if (typeof c === 'string') {
    try {
      const obj = JSON.parse(c);
      if (typeof obj === 'object' && obj !== null) {
        const idea = obj.idea || obj.title || obj.content || obj.description || obj.text ||
          Object.values(obj).find(v => typeof v === 'string' && v.length > 10) || c.slice(0, 300);
        return {
          idea,
          pros:  obj.pros  || obj.advantages || obj.strengths || null,
          risks: obj.risks || obj.cons || obj.pain_points || obj.challenges || null,
        };
      }
    } catch (_) {}
    return { idea: c, pros: null, risks: null };
  }
  return { idea: String(c), pros: null, risks: null };
}

/**
 * Render the horizontally-scrollable idea card carousel.
 * Called after A1 completes or when re-entering Step 2.
 */
function renderIdeaCards(candidates, selected) {
  const hint    = $('candidatesHint');
  const carousel  = $('candidatesCarousel');
  const scrollHint = $('candidatesCarouselHint');

  if (!candidates || !candidates.length) {
    if (hint)    hint.style.display = 'flex';
    if (carousel)  carousel.style.display = 'none';
    if (scrollHint) scrollHint.style.display = 'none';
    return;
  }

  if (hint)    hint.style.display = 'none';
  if (carousel)  carousel.style.display = 'flex';
  if (scrollHint) scrollHint.style.display = candidates.length > 1 ? 'block' : 'none';

  // Determine currently selected index
  const selectedRaw = typeof selected === 'string' ? selected : JSON.stringify(selected);
  let selectedIdx = 0;
  candidates.forEach((c, i) => {
    const raw = typeof c === 'string' ? c : JSON.stringify(c);
    if (raw === selectedRaw) selectedIdx = i;
  });

  carousel.innerHTML = '';
  candidates.forEach((c, i) => {
    const parsed = tryParseCandidate(c);
    const card = document.createElement('div');
    card.className = `idea-card${i === selectedIdx ? ' selected' : ''}`;
    card.dataset.idx = i;

    const prosHtml  = parsed.pros
      ? `<div class="idea-card-section"><div class="idea-card-label">优势分析</div><div class="idea-card-content">${escapeHtml(parsed.pros)}</div></div>`
      : '';
    const risksHtml = parsed.risks
      ? `<div class="idea-card-section"><div class="idea-card-label">针对痛点</div><div class="idea-card-content">${escapeHtml(parsed.risks)}</div></div>`
      : '';

    card.innerHTML = `
      <div class="idea-card-header">候选 ${i + 1}</div>
      <div class="idea-card-idea">${escapeHtml(parsed.idea)}</div>
      ${prosHtml}
      ${risksHtml}`;

    card.onclick = () => selectIdeaCard(i, candidates);
    carousel.appendChild(card);
  });

  // Trigger preview update for the initially selected card
  selectIdeaCard(selectedIdx, candidates);
}

/** Handle card selection: highlight card + update editable preview + sidebar markdown. */
function selectIdeaCard(idx, candidates) {
  // In read-only review mode, suppress data/sidebar changes (only visual highlight).
  const readOnly = isReadOnlyStep(viewingStep || currentStep);

  const carousel = $('candidatesCarousel');
  if (carousel) {
    carousel.querySelectorAll('.idea-card').forEach((card, i) => {
      card.classList.toggle('selected', i === idx);
    });
  }

  const candidate = candidates[idx];
  if (!candidate) return;

  // In read-only review mode: visual highlight only — do not touch editable fields or sidebar.
  if (readOnly) return;

  const parsed = tryParseCandidate(candidate);

  // Write into the editable preview fields
  const ideaField  = $('prev_selected_upgraded_idea');
  const challField = $('prev_phenomena_challenges');

  if (ideaField) ideaField.value = parsed.idea;
  if (challField) {
    const parts = [];
    if (parsed.pros)  parts.push(`优势分析：\n${parsed.pros}`);
    if (parsed.risks) parts.push(`针对痛点：\n${parsed.risks}`);
    if (parts.length) challField.value = parts.join('\n\n');
  }

  // Update right-side markdown panel with a live preview of the selected idea
  if (typeof updateSidebarMarkdownDirect === 'function') {
    const mdParts = [`## 候选方案 ${idx + 1}\n\n${parsed.idea}`];
    if (parsed.pros)  mdParts.push(`\n\n**优势分析**\n\n${parsed.pros}`);
    if (parsed.risks) mdParts.push(`\n\n**针对痛点**\n\n${parsed.risks}`);
    updateSidebarMarkdownDirect(mdParts.join(''));
  }
}

/** Open a full-detail modal for a solution candidate (Step 5). */
function openSolutionModal(idx) {
  const fields = stepFieldsCache[5];
  if (!fields) return;
  const candidates = Array.isArray(fields.solution_candidates) ? fields.solution_candidates : [];
  const c = candidates[idx];
  if (!c) return;

  const existingModal = document.getElementById('solutionDetailModal');
  if (existingModal) existingModal.remove();

  const name   = escapeHtml(c.name || `方案 ${idx + 1}`);
  const innov  = typeof c.innovation_score  === 'number' ? (c.innovation_score  * 100).toFixed(0) : '-';
  const feasib = typeof c.feasibility_score === 'number' ? (c.feasibility_score * 100).toFixed(0) : '-';

  const perspHtml = Array.isArray(c.perspective_analyses) && c.perspective_analyses.length
    ? c.perspective_analyses.map(p => {
        const icon  = p.perspective === 'conservative' ? '🛡️' : p.perspective === 'innovative' ? '🚀' : '⚙️';
        const label = p.perspective === 'conservative' ? '保守派' : p.perspective === 'innovative' ? '创新派' : '工程派';
        const score = typeof p.theory_alignment_score === 'number' ? p.theory_alignment_score.toFixed(2) : '-';
        const pros  = Array.isArray(p.pros)  ? p.pros.join('\n')  : (p.pros  || '');
        const cons  = Array.isArray(p.cons)  ? p.cons.join('\n')  : (p.cons  || '');
        return `<div style="background:var(--bg-secondary);border:1px solid var(--border);border-radius:var(--radius-md);padding:12px 16px;margin-bottom:10px;">
          <div style="font-weight:600;font-size:13px;margin-bottom:8px;">${icon} ${label} <span style="font-size:11px;color:var(--text-muted);font-weight:400;">一致性评分 ${score}</span></div>
          <div style="font-size:12px;line-height:1.6;white-space:pre-wrap;color:var(--text-secondary);margin-bottom:4px;">${escapeHtml(p.recommendation || '')}</div>
          ${pros ? `<div style="margin-top:6px;font-size:11px;"><span style="color:var(--success);font-weight:600;">✓ 优点</span><div style="white-space:pre-wrap;color:var(--text-secondary);margin-top:2px;">${escapeHtml(pros)}</div></div>` : ''}
          ${cons ? `<div style="margin-top:6px;font-size:11px;"><span style="color:var(--error);font-weight:600;">✗ 顾虑</span><div style="white-space:pre-wrap;color:var(--text-secondary);margin-top:2px;">${escapeHtml(cons)}</div></div>` : ''}
        </div>`;
      }).join('')
    : '<div style="color:var(--text-muted);font-size:12px;">暂无视角分析数据</div>';

  const contribsHtml = Array.isArray(c.methodological_contributions) && c.methodological_contributions.length
    ? `<div style="margin-bottom:18px;"><div style="font-size:12px;font-weight:600;color:var(--primary);margin-bottom:8px;">🏆 方法贡献</div><ul style="margin:0;padding-left:18px;font-size:13px;color:var(--text-secondary);line-height:1.8;">${c.methodological_contributions.map(t => `<li>${escapeHtml(t)}</li>`).join('')}</ul></div>`
    : '';

  const overlay = document.createElement('div');
  overlay.id = 'solutionDetailModal';
  overlay.style.cssText = 'position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,0.65);display:flex;align-items:center;justify-content:center;padding:20px;';
  overlay.innerHTML = `
    <div style="background:var(--bg-primary);border:1px solid var(--border);border-radius:var(--radius-lg);max-width:740px;width:100%;max-height:88vh;overflow-y:auto;box-shadow:0 24px 64px rgba(0,0,0,0.45);">
      <div style="padding:18px 24px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:flex-start;position:sticky;top:0;background:var(--bg-primary);z-index:1;">
        <div>
          <div style="font-size:15px;font-weight:700;color:var(--text-primary);">${name}</div>
          <div style="font-size:12px;color:var(--text-muted);margin-top:4px;">🌟 创新度 ${innov}% &nbsp;·&nbsp; ✅ 可行性 ${feasib}%</div>
        </div>
        <button onclick="document.getElementById('solutionDetailModal').remove()" style="background:none;border:none;font-size:22px;cursor:pointer;color:var(--text-muted);padding:4px 8px;border-radius:4px;line-height:1;">✕</button>
      </div>
      <div style="padding:20px 24px;">
        <div style="margin-bottom:18px;">
          <div style="font-size:12px;font-weight:600;color:var(--primary);margin-bottom:8px;">📋 方案描述</div>
          <div style="font-size:13px;color:var(--text-secondary);line-height:1.7;white-space:pre-wrap;">${escapeHtml(c.description || '')}</div>
        </div>
        ${contribsHtml}
        <div>
          <div style="font-size:12px;font-weight:600;color:var(--primary);margin-bottom:10px;">💬 三方视角分析</div>
          ${perspHtml}
        </div>
      </div>
      <div style="padding:12px 24px;border-top:1px solid var(--border);display:flex;justify-content:flex-end;gap:10px;position:sticky;bottom:0;background:var(--bg-primary);">
        <button onclick="selectSolutionCard(${idx});document.getElementById('solutionDetailModal').remove()" class="btn btn-success btn-sm"><span class="btn-text">✓ 选择此方案</span></button>
        <button onclick="document.getElementById('solutionDetailModal').remove()" class="btn btn-neutral btn-sm"><span class="btn-text">关闭</span></button>
      </div>
    </div>`;
  overlay.addEventListener('click', e => { if (e.target === overlay) overlay.remove(); });
  document.body.appendChild(overlay);
}

/** Handle solution candidate card selection in Step 5: highlight + sync contributions. */
function selectSolutionCard(idx) {
  const carousel = $('solutionCarousel');
  if (!carousel) return;
  carousel.querySelectorAll('.idea-card').forEach((card, i) => {
    card.classList.toggle('selected', i === idx);
  });

  // In read-only review mode: only visual highlight — do not update selection data.
  if (isReadOnlyStep(viewingStep || currentStep)) return;

  const fields = stepFieldsCache[5];
  if (!fields) return;
  const candidates = Array.isArray(fields.solution_candidates) ? fields.solution_candidates : [];
  const candidate = candidates[idx];
  if (!candidate) return;

  // Update hidden input
  const input = $('prev_selected_solution');
  if (input) input.value = candidate.name || '';

  // Update contributions textarea with per-candidate data, fall back to overall
  const contribEl = $('prev_methodological_contributions');
  if (contribEl) {
    const perContribs = Array.isArray(candidate.methodological_contributions) && candidate.methodological_contributions.length
      ? candidate.methodological_contributions
      : (Array.isArray(fields.methodological_contributions) ? fields.methodological_contributions : []);
    contribEl.value = perContribs.join('\n');
  }
}
