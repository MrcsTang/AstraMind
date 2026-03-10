/* ============================================================
   AstraMind — config.js
   Constants, step definitions, labels, and phase descriptions.
   ============================================================ */

const STEPS = [
  { id: 1, name: '研究想法输入', node: 'init',  agent: '',               desc: '输入原始 Idea 与约束条件' },
  { id: 2, name: 'Idea 分析升级', node: 'a1',   agent: 'AstraCritic',    desc: 'A1 分析改进，候选升级 Idea' },
  { id: 3, name: '文献调研',      node: 'a2',   agent: 'AstraSurvey',    desc: 'A2 搜索相关论文，识别局限性' },
  { id: 4, name: '理论建模',      node: 'a3',   agent: 'AstraTheorist',  desc: 'A3 问题形式化与理论贡献' },
  { id: 5, name: '方案设计',      node: 'a4',   agent: 'AstraArchitect', desc: 'A4 多视角辩论，生成候选方案' },
  { id: 6, name: '实验设计',      node: 'a5',   agent: 'AstraForge',     desc: 'A5 实验方案、数据集与代码仓库' },
  { id: 7, name: '论文撰写',      node: 'a6',   agent: 'AstraScribe',    desc: 'A6 生成完整研究计划 Markdown' },
];

const FIELD_LABELS = {
  selected_upgraded_idea:       '选定的升级 Idea',
  phenomena_challenges:         '现象与挑战',
  upgraded_idea_candidates:     '升级 Idea 候选列表',
  limitations:                  '现有研究局限',
  related_work:                 '相关文献',
  route_choice:                 '路线选择 (已弃用)',
  problem_modeling:             '问题建模',
  theoretical_insights:         '理论洞察',
  theoretical_contributions:    '理论贡献',
  solution_candidates:          '候选方案',
  selected_solution:            '选定方案',
  methodological_contributions: '方法贡献',
  core_contributions:           '核心贡献 (合并后)',
  new_solution:                 '新方案',
  exp_design:                   '实验设计',
};

const STEP_ICONS = {
  1: '🌟', 2: '🔬', 3: '📚', 4: '🗺️', 5: '📐', 6: '🧪', 7: '✍️',
};

const STEP_DESCRIPTIONS = {
  2: 'AstraCritic (A1) 将自动分析你的原始 Idea，生成多个升级候选方案。点击下方候选卡片查看各方案的优势分析与针对的痛点，选中后可在预览区直接编辑内容。满意后点击「接受 → 下一步」，或通过与智能体交互进一步改进方案。',
  3: 'AstraSurvey (A2) 将自动搜索相关学术文献，构建论文卡片并总结现有研究的局限性。你可以直接编辑局限性描述和论文卡片，也可以通过对话与智能体协作改进。满意后接受进入下一步。',
  4: 'AstraTheorist (A3) 将研究问题形式化，推导理论基础并提炼理论贡献声明。你可以直接编辑问题建模、理论洞察和理论贡献，满意后接受进入下一步。',
  5: 'AstraArchitect (A4) 基于理论框架生成 2–3 个候选方案，并通过保守派/创新派/工程派三视角辩论评估。你可以查看各候选方案的分析和评分，选定后接受进入实验设计。',
  6: 'AstraForge (A5) 自动设计实验方案与推荐代码仓库。你可以直接编辑新方案和实验设计详情，或通过对话调整实验策略。满意后接受进入下一步。',
  7: 'AstraScribe (A6) 将前六步成果通过 schema-to-markdown 渲染器和 LLM 整合、润色为完整研究计划。上方预览区显示全文，可直接编辑。通过下方对话与智能体交互修改，接受后可下载文件。',
};

const STEP_AGENT_NAMES = {
  2: 'AstraCritic',
  3: 'AstraSurvey',
  4: 'AstraTheorist',
  5: 'AstraArchitect',
  6: 'AstraForge',
  7: 'AstraScribe',
};
