/* ============================================================
   AstraMind — app.js (v3)
   Main entry point: workflow actions, event bindings,
   agent interaction, tower chat, memory search, initialization.
   ============================================================ */

/* ---- Step Phases (for thinking panel) ---- */
const STEP_PHASES = {
  2: ['🔍 分析原始 Idea，理解核心研究方向...', '🎯 识别关键现象与挑战...', '💡 生成升级候选方案...', '⏳ AstraCritic 正在生成最终结果...'],
  3: ['📚 检索 ArXiv / OpenAlex 等文献源...', '📝 构建论文卡片，提取核心方法与发现...', '🔎 分析现有研究局限性...', '⏳ AstraSurvey 正在整合文献调研结果...'],
  4: ['� 分析现象与挑战，识别关键约束...', '🔍 检索排行榜 SOTA 定位答案间隙...', '🧭 形式化问题框架与目标函数...', '💡 推导理论基础与创新点...', '⏳ AstraTheorist 正在生成理论分析结果...'],
  5: ['🏗️ 基于理论框架构建候选方案...', '🛡️ 保守派评估：可行性与验证性分析...', '🚀 创新派评估：新颖与范式创新分析...', '⚙️ 工程派评估：实现路径与复杂度分析...', '📊 合并方法贡献，计算创新度得分...', '⏳ AstraArchitect 正在生成候选方案...'],
  6: ['🧪 设计实验任务与评估方案...', '📦 选择数据集、指标与基线方法...', '🔬 规划消融实验与失败模式...', '🔗 检索推荐代码仓库...', '⏳ AstraForge 正在整合实验设计...'],
  7: ['📄 整合所有研究内容...', '✍️ 使用 Schema 渲染器格式化文档...', '🎨 LLM 润色最终研究计划...', '⏳ AstraScribe 正在撰写最终文档...'],
};

let isContextAssigning = false;

/**
 * Collect metadata from the structured form fields (P1-6 fix).
 * Returns a metadata object compatible with the backend Metadata model.
 */
function collectMetadataForm() {
  const metadata = {};
  const timeline = $('meta_timeline')?.value?.trim();
  const compute = $('meta_compute')?.value?.trim();
  const venues = $('meta_venues')?.value?.trim();
  const preferences = $('meta_preferences')?.value?.trim();
  if (timeline) metadata.timeline = timeline;
  if (compute) metadata.compute_budget = compute;
  if (venues) metadata.target_venues = venues.split(/[,，]/).map(v => v.trim()).filter(Boolean);
  if (preferences) metadata.preferences = preferences.split('\n').map(l => l.trim()).filter(Boolean);
  return metadata;
}

/* ==== Workflow Actions ==== */

/* ---- Init Progress Dialog ---- */

/** 当前初始化流的 AbortController，用于中断 */
let _initStreamController = null;

/**
 * 显示初始化进度对话框（带进度条、步骤列表、中断按钮）。
 * @param {string[]} phases  阶段文案列表
 * @returns {{ updatePhase(i, total): void, setError(msg): void, close(): void }}
 */
function showInitProgressDialog(phases) {
  // 移除旧对话框（防止重复）
  const old = document.getElementById('initProgressDialog');
  if (old) old.remove();

  const total = phases.length;
  const dialog = document.createElement('div');
  dialog.id = 'initProgressDialog';
  dialog.className = 'init-progress-overlay';
  dialog.innerHTML = `
    <div class="init-progress-card">
      <div class="init-progress-header">
        <span class="init-progress-title">🚀 正在初始化研究计划</span>
        <button class="init-progress-abort" id="btnAbortInit" title="中断初始化">✕ 中断</button>
      </div>
      <div class="init-progress-bar-wrap">
        <div class="init-progress-bar-track">
          <div class="init-progress-bar-fill" id="initProgressFill" style="width:0%"></div>
        </div>
        <span class="init-progress-pct" id="initProgressPct">0%</span>
      </div>
      <ul class="init-progress-steps" id="initProgressSteps">
        ${phases.map((p, i) => `
          <li class="init-step-item" id="initStep${i}" data-idx="${i}">
            <span class="init-step-icon">⏳</span>
            <span class="init-step-text">${escapeHtml(p)}</span>
          </li>`).join('')}
      </ul>
      <div class="init-progress-status" id="initProgressStatus">准备中…</div>
    </div>`;
  document.body.appendChild(dialog);

  // 中断按钮
  document.getElementById('btnAbortInit').onclick = () => {
    if (_initStreamController) {
      _initStreamController.abort();
      _initStreamController = null;
    }
    dialog.remove();
    const btn = $('btnInit');
    if (btn) btnLoading(btn, false);
    toast('初始化已中断', 'warn');
  };

  return {
    updatePhase(index, total) {
      const pct = Math.round(((index + 1) / total) * 100);
      const fill = document.getElementById('initProgressFill');
      const pctEl = document.getElementById('initProgressPct');
      if (fill) fill.style.width = pct + '%';
      if (pctEl) pctEl.textContent = pct + '%';

      // 更新步骤状态
      for (let i = 0; i < total; i++) {
        const item = document.getElementById(`initStep${i}`);
        if (!item) continue;
        const icon = item.querySelector('.init-step-icon');
        if (i < index) {
          item.classList.add('done');
          item.classList.remove('active');
          if (icon) icon.textContent = '✅';
        } else if (i === index) {
          item.classList.add('active');
          item.classList.remove('done');
          if (icon) icon.textContent = '⚡';
        } else {
          item.classList.remove('active', 'done');
          if (icon) icon.textContent = '⏳';
        }
      }

      const statusEl = document.getElementById('initProgressStatus');
      if (statusEl && phases[index]) statusEl.textContent = phases[index];
    },
    setError(msg) {
      const statusEl = document.getElementById('initProgressStatus');
      if (statusEl) {
        statusEl.textContent = '❌ ' + msg;
        statusEl.style.color = 'var(--error, #f87171)';
      }
      const fill = document.getElementById('initProgressFill');
      if (fill) fill.style.background = 'var(--error, #f87171)';
    },
    close() {
      const el = document.getElementById('initProgressDialog');
      if (el) {
        el.classList.add('init-progress-fade-out');
        setTimeout(() => el.remove(), 300);
      }
    },
  };
}

function runInit() {
  if (isContextAssigning) {
    toast('项目上下文仍在分配中，请稍候', 'warn');
    return;
  }
  const idea = $('idea').value.trim();
  if (!idea) { toast('请先输入研究想法', 'error'); return; }
  const btn = $('btnInit');
  btnLoading(btn, true);

  const INIT_PHASES = [
    '📋 解析研究想法与元数据…',
    '🗂️ 创建研究计划对象…',
    '💾 保存初始检查点…',
    '🔍 预热本地知识索引（后台）…',
    '✅ 初始化完成，准备进入 Step 2…',
  ];

  const progressDialog = showInitProgressDialog(INIT_PHASES);
  const metadata = collectMetadataForm();

  _initStreamController = streamInit(idea, metadata, {
    onPhase(evt) {
      progressDialog.updatePhase(evt.index, evt.total);
    },
    onResult(data) {
      _initStreamController = null;
      progressDialog.close();
      btnLoading(btn, false);
      setCheckpoint(data.latest_checkpoint);
      setStatus(1, 'done');
      toast('初始化成功！自动进入 Step 2', 'success');
      setStatus(1, 'accepted');
      goToStep(2);
    },
    onError(evt) {
      _initStreamController = null;
      progressDialog.setError(evt.detail || '初始化失败');
      setTimeout(() => {
        progressDialog.close();
        btnLoading(btn, false);
      }, 2000);
      setStatus(1, 'failed');
      toast('初始化失败: ' + (evt.detail || '未知错误'), 'error');
    },
    onDone() {
      // 如果 onResult/onError 没有关闭，这里兜底
      _initStreamController = null;
      const el = document.getElementById('initProgressDialog');
      if (el) {
        setTimeout(() => progressDialog.close(), 500);
      }
      btnLoading(btn, false);
    },
  });
}

async function runAll() {
  if (isContextAssigning) {
    toast('项目上下文仍在分配中，请稍候', 'warn');
    return;
  }
  const idea = $('idea').value.trim();
  if (!idea) { toast('请先输入研究想法', 'error'); return; }
  const btn = $('btnRunAll');
  btnLoading(btn, true);
  showOverlay('一键运行全流程 A1-A6，预计需要数分钟…');
  try {
    const metadata = collectMetadataForm();
    // 全流程运行耗时较长，超时设为 10 分钟
    const data = await apiRequest('/api/new-plan', { method: 'POST', body: JSON.stringify({ idea, metadata }), timeoutMs: 600000 });
    setCheckpoint(data.latest_checkpoint);
    STEPS.forEach(s => setStatus(s.id, 'accepted'));
    toast('全流程运行完成！', 'success');
    goToStep(7);
    await refreshSidebarMarkdown();
      await loadHistory();
    switchTab('markdown');
  } catch (e) {
    toast('运行失败: ' + e.message, 'error');
  } finally {
    btnLoading(btn, false);
    hideOverlay();
  }
}

/**
 * Run the current step with SSE streaming + thinking panel.
 * Called automatically when entering a new step (no manual button).
 */
async function runRegenerate() {
  const step = currentStep;
  const phases = STEP_PHASES[step] || ['处理中...'];

  // Create and show thinking panel
  createThinkingPanel(step, phases);

  let resultReceived = false;

  try {
    await streamStep(step, latestCheckpoint, {
      onPhase(evt) {
        updateThinkingPhase(evt.index, evt.total);
      },
      onResult(data) {
        resultReceived = true;
        completeThinking();
        setCheckpoint(data.latest_checkpoint);

        // P0修复: Step 7 若未能生成 Markdown 文件，视为失败而非完成
        if (step === 7 && !data.markdown_output_path) {
          setStatus(step, 'failed');
          toast('Step 7 生成失败：Markdown 文件未产出，请检查服务日志后重试', 'error');
          setTimeout(() => renderToolbar(), 200);
          return;
        }

        setStatus(step, 'done');
        toast(`Step ${step} 生成完成`, 'success');

        if (step === 2) renderIdeaCards(data.upgraded_idea_candidates || [], data.selected_upgraded_idea);
        // Always refresh the sidebar with the latest confirmed content
        refreshSidebarMarkdown();
        if (step === 7 && data.markdown_output_path) {
          switchTab('markdown');
          // Enable download buttons now that content exists
          const btnMd  = $('btnDownloadMd');
          const btnPdf = $('btnDownloadPdf');
          if (btnMd)  btnMd.disabled  = false;
          if (btnPdf) btnPdf.disabled = false;
          loadHistory();
        }

        // Refresh fields and preview after a short delay
        setTimeout(async () => {
          await loadStepFields();
          renderToolbar();
        }, 300);
      },
      onError(evt) {
        removeThinking();
        setStatus(step, 'failed');
        toast('生成失败: ' + (evt.detail || '未知错误'), 'error');
      },
      onDone() {
        if (!resultReceived) {
          removeThinking();
        }
      },
    });
  } catch (e) {
    removeThinking();
    setStatus(step, 'failed');
    toast('生成失败: ' + e.message, 'error');
  }
}

async function runAccept() {
  const btn = $('btnAccept');
  if (btn) btnLoading(btn, true);
  try {
    // Auto-save any edits in the editable preview before accepting.
    if (currentStep >= 2) {
      const patch = collectPreviewPatch(currentStep);
      const hasMeaningfulEdit = Object.keys(patch).length > 0 &&
        Object.values(patch).some(v =>
          v !== null && v !== undefined && v !== '' &&
          !(Array.isArray(v) && v.length === 0)
        );
      if (hasMeaningfulEdit) {
        try {
          const saved = await apiRequest('/api/wizard/update', {
            method: 'POST',
            body: JSON.stringify({ step: currentStep, patch }),
          });
          if (saved.latest_checkpoint) setCheckpoint(saved.latest_checkpoint);
          stepFieldsCache[currentStep] = { ...stepFieldsCache[currentStep], ...patch };
        } catch (saveErr) {
          // Non-fatal: log and continue with accept
          console.warn('[AstraMind] Auto-save before accept failed:', saveErr);
        }
      }
    }

    const acceptTimeout = currentStep === 5 ? 180000 : 30000;
    const data = await apiRequest('/api/wizard/accept', { method: 'POST', body: JSON.stringify({ step: currentStep, from_checkpoint: latestCheckpoint }), timeoutMs: acceptTimeout });
    setCheckpoint(data.latest_checkpoint);
    setStatus(currentStep, 'accepted');
    toast(`Step ${currentStep} 已接受`, 'success');
    // Auto-update sidebar with latest confirmed content
    await refreshSidebarMarkdown();
    if (currentStep < 7) {
      goToStep(currentStep + 1);
    } else {
      renderToolbar();
      toast('\uD83C\uDF89 全部步骤已完成！查看右侧 Markdown 面板获取研究计划', 'success');
      switchTab('markdown');
        await loadHistory();
    }
  } catch (e) {
    toast('操作失败: ' + e.message, 'error');
  } finally {
    if (btn) btnLoading(btn, false);
  }
}

/**
 * Interrupt: rollback the current step to before reasoning started.
 */
async function runInterrupt() {
  const step = currentStep;
  if (step < 2) { toast('Step 1 无需中断', 'warn'); return; }

  const confirmed = confirm(`确定要中断 Step ${step} 吗？\n将回撤到本步骤推理之前的状态。`);
  if (!confirmed) return;

  try {
    const data = await apiRequest('/api/wizard/interrupt', { method: 'POST', body: JSON.stringify({ step }) });
    setCheckpoint(data.latest_checkpoint);
    setStatus(step, 'pending');
    removeThinking();
    toast(`Step ${step} 已中断，已回撤到推理前状态`, 'info');
    renderMainContent();
    renderToolbar();
  } catch (e) {
    toast('中断失败: ' + e.message, 'error');
  }
}

/**
 * Destroy: delete all checkpoints and reset to step 1.
 */
async function runDestroy() {
  const confirmed = confirm('确定要销毁所有记录吗？\n将清除全部检查点并回到第一步。此操作不可撤销！');
  if (!confirmed) return;

  try {
    await apiRequest('/api/wizard/destroy', { method: 'POST' });
    latestCheckpoint = null;
    $('cpName').textContent = '';
    STEPS.forEach(s => { stepStatus[s.id] = 'pending'; });
    // 同时清除 sessionStorage，确保刷新后也是全新状态
    try { sessionStorage.removeItem('astramind_progress'); } catch (_) {}
    removeThinking();
    goToStep(1);
    // Reset the markdown sidebar to empty placeholder
    const mdBody = $('markdownBody');
    if (mdBody) {
      mdBody.className = 'md-body md-empty';
      mdBody.innerHTML = '完成各步骤后，此处将显示已确认的研究计划内容';
    }
    toast('已销毁所有记录，回到第一步', 'info');
  } catch (e) {
    toast('销毁失败: ' + e.message, 'error');
  }
}

/* ==== Step-Level Agent Interaction ==== */

/**
 * Send a suggestion to the agent for the current step.
 * The agent will process the suggestion and regenerate content.
 */
async function sendStepChat() {
  const input = $('agentChatInput');
  if (!input) return;
  const msg = input.value.trim();
  if (!msg) { toast('请输入建议内容', 'warn'); return; }

  const btn = $('btnAgentChat');
  if (btn) btnLoading(btn, true);

  const out = $('agentChatMessages');
  out.innerHTML += `<div class="chat-msg user">${escapeHtml(msg)}</div>`;
  input.value = '';

  try {
    const d = await apiRequest('/api/tower/chat', {
      method: 'POST',
      body: JSON.stringify({
        message: `[Step ${currentStep} 修改建议] ${msg}`,
        step: currentStep,
      }),
    });
    const reply = d.reply || d.result || d.message || JSON.stringify(d);
    out.innerHTML += `<div class="chat-msg system">${escapeHtml(reply)}</div>`;
    out.scrollTop = out.scrollHeight;
    if (d.latest_checkpoint) {
      setCheckpoint(d.latest_checkpoint);
      // Reload step fields and refresh editable preview
      await loadStepFields();
      setStatus(currentStep, 'edited');
      renderToolbar();
      // For step 7, also refresh sidebar markdown
      if (currentStep === 7) {
        await refreshSidebarMarkdown();
      }
    }
  } catch (e) {
    out.innerHTML += `<div class="chat-msg system" style="color:var(--error);">错误: ${escapeHtml(e.message)}</div>`;
  } finally {
    if (btn) btnLoading(btn, false);
  }
}

/* ==== File Download ==== */

/**
 * Download a file from a backend URL using the Fetch API.
 * This is more reliable than <a download> across Chrome versions.
 */
async function downloadFile(url, filename) {
  try {
    const response = await fetch(url);
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      toast('下载失败: ' + (data.detail || response.statusText), 'error');
      return;
    }
    const blob = await response.blob();
    const blobUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = blobUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(blobUrl);
  } catch (e) {
    toast('下载失败: ' + e.message, 'error');
  }
}


/* ==== Field Operations ==== */

async function loadStepFields() {
  const step = viewingStep || currentStep;
  if (step < 2) return;
  try {
    const data = await apiRequest(`/api/wizard/fields?step=${step}`);
    if (data.fields) stepFieldsCache[step] = data.fields;
    if (data.schema) fieldSchemaCache[step] = data.schema;
    // Render editable preview with fetched data
    renderEditablePreview();
    if (step === 2 && data.fields) {
      renderIdeaCards(data.fields.upgraded_idea_candidates || [], data.fields.selected_upgraded_idea);
    }
  } catch (e) {
    // Don't toast 404 errors (no checkpoint yet = normal)
    if (!e.message?.includes('404') && !e.message?.includes('not found')) {
      toast('加载字段失败: ' + e.message, 'error');
    }
  }
}


/* ==== Markdown ==== */

async function loadMarkdown() {
  const btn = $('btnMarkdown');
  if (btn) btnLoading(btn, true);
  try {
    const data = await apiRequest('/api/markdown');
    const body = $('markdownBody');
    body.classList.remove('md-empty');
    body.innerHTML = (typeof marked !== 'undefined') ? marked.parse(data.content || '') : `<pre style="white-space:pre-wrap">${escapeHtml(data.content || '')}</pre>`;
  } catch (e) {
    // Silently fail if no markdown yet
    if (e.message?.includes('404') || e.message?.includes('not found')) {
      const body = $('markdownBody');
      if (body) {
        body.classList.add('md-empty');
        body.innerHTML = '尚未生成 Markdown 文件，请先完成前面的步骤';
      }
    } else {
      toast('Markdown 加载失败: ' + e.message, 'error');
    }
  } finally {
    if (btn) btnLoading(btn, false);
  }
}

/* ==== Sidebar Markdown Auto-Refresh ==== */

/**
 * Refresh the right sidebar Markdown panel with the current plan preview.
 * Uses /api/preview-markdown which renders the plan WITHOUT saving to disk,
 * showing confirmed content so far with "待补充" for unfilled fields.
 * Called automatically after each step is accepted.
 */
async function refreshSidebarMarkdown() {
  const body = $('markdownBody');
  if (!body) return;
  try {
    const data = await apiRequest('/api/preview-markdown');
    const text = data.content || '';
    if (!text.trim()) {
      body.className = 'md-body md-empty';
      body.innerHTML = '完成各步骤后，此处将显示已确认的研究计划内容';
      return;
    }
    body.classList.remove('md-empty');
    const html = (typeof marked !== 'undefined')
      ? marked.parse(text)
      : `<pre style="white-space:pre-wrap">${escapeHtml(text)}</pre>`;
    body.innerHTML = html;
    buildMarkdownTOC(body);
  } catch (e) {
    // Silently ignore — sidebar update is non-critical
  }
}

/** Build a clickable Table of Contents from headings in the Markdown panel */
function buildMarkdownTOC(container) {
  const headings = container.querySelectorAll('h1, h2, h3');
  const existingToc = container.parentElement?.querySelector('.md-toc');
  if (existingToc) existingToc.remove();
  if (!headings.length) return;
  // Assign ids to headings for anchor links
  headings.forEach((h, i) => { if (!h.id) h.id = 'md-heading-' + i; });
  const items = Array.from(headings).map(h => {
    const level = h.tagName.toLowerCase(); // h1, h2, h3
    return `<li><a href="#${h.id}" class="toc-${level}" onclick="event.preventDefault();document.getElementById('${h.id}').scrollIntoView({behavior:'smooth',block:'start'})">${escapeHtml(h.textContent)}</a></li>`;
  }).join('');
  const toc = document.createElement('div');
  toc.className = 'md-toc';
  toc.innerHTML = `<div class="md-toc-title">目录</div><ul class="md-toc-list">${items}</ul>`;
  container.insertBefore(toc, container.firstChild);
}

/**
 * Update the sidebar with raw markdown text directly (no fetch).
 * Used for real-time Step7 preview sync.
 */
function updateSidebarMarkdownDirect(text) {
  const body = $('markdownBody');
  if (!body) return;
  if (!text || !text.trim()) return;
  body.classList.remove('md-empty');
  body.innerHTML = (typeof marked !== 'undefined')
    ? marked.parse(text)
    : `<pre style="white-space:pre-wrap">${escapeHtml(text)}</pre>`;
  buildMarkdownTOC(body);
}

/* ==== Project Context (Vibe Research) ==== */

function setStep1Gate(assigning, message = '') {
  isContextAssigning = assigning;
  const btnInit = $('btnInit');
  const btnRunAll = $('btnRunAll');
  if (btnInit) btnInit.disabled = assigning;
  if (btnRunAll) btnRunAll.disabled = assigning;
  const status = $('ctxAssignStatus');
  if (status) {
    status.textContent = message;
    status.style.display = message ? 'block' : 'none';
  }
}

function renderProjectContextBindings(items) {
  const wrap = $('ctxBindings');
  if (!wrap) return;
  if (!items || !items.length) {
    wrap.innerHTML = `
      <div class="ctx-empty">
        <div class="ctx-empty-icon">📭</div>
        <div class="ctx-empty-text">尚未添加项目上下文文件</div>
        <div class="ctx-empty-hint">上传代码、论文、数据描述等文件，系统会自动分配给最匹配的智能体</div>
      </div>`;
    return;
  }

  const iconOf = (p) => {
    p = (p || '').toLowerCase();
    if (p.endsWith('.md')) return '📝';
    if (p.endsWith('.pdf')) return '📄';
    if (p.endsWith('.py')) return '🐍';
    if (p.endsWith('.json') || p.endsWith('.yaml') || p.endsWith('.yml') || p.endsWith('.toml')) return '🧩';
    if (p.endsWith('.csv')) return '📊';
    if (p.endsWith('.ipynb')) return '📒';
    return '📁';
  };

  const AGENT_NAMES = {a1:'Critic',a2:'Survey',a3:'Theorist',a4:'Architect',a5:'Forge',a6:'Scribe'};

  wrap.innerHTML = items.map(item => {
    const path = escapeHtml(item.path || '');
    const fileName = (item.path || '').split('/').pop() || path;
    const icon = iconOf(item.path);
    const agentsList = Array.isArray(item.agents) ? item.agents : ['a1','a2','a3','a4','a5','a6'];
    const agentTags = agentsList.map(a => {
      const key = a.toLowerCase();
      const name = AGENT_NAMES[key] || key.toUpperCase();
      return `<span class="ctx-agent-tag">${key.toUpperCase()} ${name}</span>`;
    }).join('');
    const chars = item.char_count || 0;
    const charLabel = chars >= 1000 ? `${(chars/1000).toFixed(1)}k` : `${chars}`;
    const reason = item.reason ? `<div class="ctx-file-reason">${escapeHtml(item.reason)}</div>` : '';
    return `
      <div class="ctx-file-item">
        <div class="ctx-file-icon">${icon}</div>
        <div class="ctx-file-body">
          <div class="ctx-file-name" title="${path}">${escapeHtml(fileName)}</div>
          <div class="ctx-file-meta">${charLabel} chars</div>
          ${reason}
          <div class="ctx-agent-tags">${agentTags}</div>
        </div>
        <button class="ctx-file-del" title="删除此文件" onclick="deleteProjectContextBinding('${encodeURIComponent(item.path || '')}')">✕</button>
      </div>`;
  }).join('');
}

async function loadProjectContextBindings() {
  const data = await apiRequest('/api/project-context');
  renderProjectContextBindings(data.items || []);
}

async function uploadAndAssignProjectContext() {
  const input = $('ctxFileInput');
  const files = input?.files;
  if (!files || !files.length) {
    toast('请先选择至少一个文件', 'warn');
    return;
  }
  setStep1Gate(true, '正在上传并分配上下文…');
  updateDropzonePreview(files);

  try {
    const form = new FormData();
    Array.from(files).forEach(file => form.append('files', file));
    const response = await fetch('/api/project-context/upload', {
      method: 'POST',
      body: form,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || '上传失败');
    }
    const items = data.items || [];
    const skipped = items.filter(x => x && x.skipped).length;
    const added = items.length - skipped;
    toast(`上传完成：新增 ${added}，跳过 ${skipped}`, 'success');
    input.value = '';
    resetDropzoneContent();
    await loadProjectContextBindings();
    if (currentStep >= 2) await loadAgentContextForCurrentStep();
    setStep1Gate(false, '');
  } catch (e) {
    setStep1Gate(false, '');
    resetDropzoneContent();
    toast('上传或分配失败: ' + e.message, 'error');
  }
}

async function deleteProjectContextBinding(encodedPath) {
  const path = decodeURIComponent(encodedPath || '');
  if (!path) return;
  try {
    await apiRequest(`/api/project-context?path=${encodeURIComponent(path)}`, { method: 'DELETE' });
    toast('已删除上下文文件', 'info');
    await loadProjectContextBindings();
    if (currentStep >= 2) await loadAgentContextForCurrentStep();
  } catch (e) {
    toast('删除失败: ' + e.message, 'error');
  }
}

async function loadAgentContextForCurrentStep() {
  if (currentStep < 2) return;
  const body = $('agentContextBody');
  if (!body) return;
  try {
    const data = await apiRequest(`/api/project-context/for-step?step=${currentStep}`);
    const items = data.items || [];
    if (!items.length) {
      body.classList.remove('context-chip-row');
      body.innerHTML = '<div class="md-empty">未配置与当前智能体匹配的项目上下文文件</div>';
      return;
    }

    const iconForFile = (path) => {
      const p = (path || '').toLowerCase();
      if (p.endsWith('.md')) return '📝';
      if (p.endsWith('.pdf')) return '📄';
      if (p.endsWith('.py')) return '🐍';
      if (p.endsWith('.json') || p.endsWith('.yaml') || p.endsWith('.yml') || p.endsWith('.toml')) return '🧩';
      if (p.endsWith('.csv')) return '📊';
      if (p.endsWith('.ipynb')) return '📒';
      return '📁';
    };

    body.innerHTML = items.map(item => {
      const path = escapeHtml(item.path || '');
      const content = escapeHtml(item.content || '');
      const icon = iconForFile(item.path || '');
      const name = escapeHtml((item.path || '').split('/').pop() || item.path || 'file');
      return `
        <div class="context-chip" title="${path}">
          <div class="context-chip-icon">${icon}</div>
          <div class="context-chip-name">${name}</div>
          <div class="context-chip-preview">${content}</div>
        </div>`;
    }).join('');
    body.classList.add('context-chip-row');
  } catch (_) {
    body.classList.remove('context-chip-row');
    body.innerHTML = '<div class="md-empty">上下文加载失败</div>';
  }
}

async function initProjectContextBindings() {
  try {
    await loadProjectContextBindings();
    setStep1Gate(false, '');

    // File input change → auto upload
    const fileInput = $('ctxFileInput');
    if (fileInput) {
      fileInput.addEventListener('change', () => {
        if (fileInput.files && fileInput.files.length) {
          uploadAndAssignProjectContext();
        }
      });
    }

    // Dropzone drag-and-drop enhancement
    const dropzone = $('ctxDropzone');
    if (dropzone) {
      ['dragenter', 'dragover'].forEach(evt => {
        dropzone.addEventListener(evt, e => { e.preventDefault(); e.stopPropagation(); dropzone.classList.add('drag-over'); });
      });
      ['dragleave', 'drop'].forEach(evt => {
        dropzone.addEventListener(evt, e => { e.preventDefault(); e.stopPropagation(); dropzone.classList.remove('drag-over'); });
      });
      dropzone.addEventListener('drop', e => {
        const input = $('ctxFileInput');
        if (input && e.dataTransfer?.files?.length) {
          input.files = e.dataTransfer.files;
          updateDropzonePreview(input.files);
          uploadAndAssignProjectContext();
        }
      });
    }
  } catch (e) {
    toast('加载项目上下文失败: ' + e.message, 'error');
  }
}

/** Show selected file names inside the dropzone before upload completes */
function updateDropzonePreview(files) {
  const content = document.querySelector('#ctxDropzone .ctx-dropzone-content');
  if (!content || !files || !files.length) return;
  const names = Array.from(files).map(f => f.name);
  const label = names.length <= 3
    ? names.join(', ')
    : `${names.slice(0, 3).join(', ')} 等 ${names.length} 个文件`;
  content.innerHTML = `
    <div class="ctx-dropzone-icon" style="font-size:22px">📤</div>
    <div class="ctx-dropzone-text" style="color:var(--primary);font-weight:600">正在上传: ${escapeHtml(label)}</div>
    <div class="ctx-dropzone-hint">上传完成后将自动分配给智能体</div>`;
}

/** Reset dropzone to default state */
function resetDropzoneContent() {
  const content = document.querySelector('#ctxDropzone .ctx-dropzone-content');
  if (!content) return;
  content.innerHTML = `
    <div class="ctx-dropzone-icon">📂</div>
    <div class="ctx-dropzone-text">拖拽文件到此处，或 <span class="ctx-dropzone-link">点击选择文件</span></div>
    <div class="ctx-dropzone-hint">支持 .md .pdf .py .json .yaml .csv .ipynb 等格式，可多选</div>`;
}

/* ==== History ==== */

async function loadHistory() {
  const container = $('historyList');
  if (!container) return;
  container.innerHTML = '<div class="md-empty">加载中...</div>';
  try {
    const data = await apiRequest('/api/history');
    const items = data.items || [];
    if (!items.length) {
      container.innerHTML = '<div class="md-empty">暂无历史记录</div>';
      return;
    }
    container.innerHTML = items.map(item => {
      const id = item.id || '';
      const title = escapeHtml(item.title || 'Untitled Research Plan');
      const preview = escapeHtml(item.preview || '').slice(0, 200);
      const raw = item.created_at || '';
      const ts = formatHistoryTime(raw);
      const idea = escapeHtml((item.idea || '').slice(0, 60));
      return `
        <div class="history-card">
          <div class="history-card-header">
            <div class="history-card-title">${title}</div>
            <div class="history-card-time">${ts}</div>
          </div>
          ${preview ? `<div class="history-card-preview">${preview}</div>` : ''}
          <div class="history-card-footer">
            ${idea ? `<span class="history-card-idea">💡 ${idea}</span>` : '<span></span>'}
            <button class="history-card-del" title="删除" onclick="deleteHistoryItem('${id}')">🗑</button>
          </div>
        </div>`;
    }).join('');
  } catch (e) {
    container.innerHTML = `<div class="md-empty">历史记录加载失败: ${escapeHtml(e.message)}</div>`;
  }
}

function formatHistoryTime(raw) {
  if (!raw) return '';
  try {
    const d = new Date(raw);
    if (isNaN(d)) return escapeHtml(raw);
    const now = new Date();
    const diff = now - d;
    if (diff < 60000) return '刚刚';
    if (diff < 3600000) return Math.floor(diff / 60000) + ' 分钟前';
    if (diff < 86400000) return Math.floor(diff / 3600000) + ' 小时前';
    if (diff < 604800000) return Math.floor(diff / 86400000) + ' 天前';
    return d.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' });
  } catch (_) { return escapeHtml(raw); }
}

async function deleteHistoryItem(itemId) {
  if (!itemId) return;
  try {
    await apiRequest(`/api/history/${encodeURIComponent(itemId)}`, { method: 'DELETE' });
    toast('历史记录已删除', 'info');
    await loadHistory();
  } catch (e) {
    toast('删除历史失败: ' + e.message, 'error');
  }
}


/* ==== Event Bindings ==== */

function initEventBindings() {
  // Health check
  $('healthBtn').onclick = async () => {
    try {
      const d = await apiRequest('/api/health');
      $('statusDot').className = 'status-dot online';
      $('statusLabel').textContent = '已连接';
      toast('服务正常: ' + JSON.stringify(d));
    } catch (e) {
      $('statusDot').className = 'status-dot error';
      $('statusLabel').textContent = '异常';
      toast('服务异常: ' + e.message, 'error');
    }
  };

  const btnRefreshHistory = $('btnRefreshHistory');
  if (btnRefreshHistory) btnRefreshHistory.onclick = () => loadHistory();

  // Tab switching
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const tab = btn.dataset.tab;
      switchTab(tab);
      if (tab === 'history') loadHistory();
    });
  });
}

/* ==== Initialization ==== */

async function init() {
  initEventBindings();

  // 先检查后端健康状态
  let backendOk = false;
  try {
    const d = await apiRequest('/api/health');
    if (d) {
      $('statusDot').className = 'status-dot online';
      $('statusLabel').textContent = '已连接';
      backendOk = true;
    }
  } catch (_) {
    // Backend not ready — use default state
  }

  // 仅从 sessionStorage 恢复进度（同一浏览器会话内的刷新）
  // 新标签页/重新打开时 sessionStorage 为空，始终从全新状态开始
  const restored = restoreProgressFromSession();

  if (restored && backendOk) {
    // 同步最新 checkpoint 名称（不覆盖步骤状态）
    await syncCheckpointFromBackend();
  }

  renderStepList();
  renderProgressBar();
  renderMainContent();
  renderToolbar();

  if (restored) {
    const step = STEPS.find(s => s.id === currentStep);
    if (step) $('stepLabel').textContent = `Step ${currentStep}  ${step.name}`;
    refreshSidebarMarkdown();
    // Load step fields for the restored step
    if (currentStep >= 2) {
      setTimeout(() => loadStepFields(), 400);
    }
  } else {
    // 全新会话 — 侧边栏显示占位符
    const mdBody = $('markdownBody');
    if (mdBody) {
      mdBody.className = 'md-body md-empty';
      mdBody.innerHTML = '完成各步骤后，此处将显示已确认的研究计划内容';
    }
  }

  loadHistory();
}

// Run on DOM ready
init();
