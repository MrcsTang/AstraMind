# AstraMind Research Studio：多智体研究方案生成系统

> 当前代码库实现基线：AstraMind 2.0  
> 最后更新：2026-03

## 0. 系统概览

- **系统名**：AstraMind Research Studio（星研工作室）  
- **目标**：从一个科研 idea 出发，经过 6 个 AI Agent 的串行协作，自动生成一份高质量、可落地的 Markdown 研究方案。  
- **核心产出**：结构化 `research_plan.md`，包含：
  - 摘要  
  - 现象与挑战  
  - 现有工作及其不足  
  - 核心贡献  
  - 问题建模  
  - 理论分析  
  - 新的解决方案  
  - 实验设计（含推荐代码仓库、MVP 方案、完整方案）  
- **技术栈**：

  | 层次 | 技术 |
  |---|---|
  | 工作流编排 | LangGraph StateGraph（6 节点 + 条件回路 + A2 一层子题分支汇总） |
  | 多角色辩论 | AutoGen GroupChat（A3 三视角 + 裁判） |
  | LLM 推理 | OpenRouter API（统一后端，按 Agent 可路由不同模型） |
  | 工具层 | 11 个 MCP 适配器（文献检索、代码库检索、符号数学、实验模板等） |
  | 后端 | FastAPI + Uvicorn，~25 个 REST 端点 |
  | 前端 | Vanilla JS 单页应用（6 模块 + CSS custom properties 暗色主题） |
  | 存储 | JSON checkpoint + JSON 向量索引 + 历史归档 |
  | 嵌入 | OpenRouter embedding API + 纯 Python TF 词袋降级方案 |

---

## 1. Agent 总览与命名

六个核心 Agent：

| # | 产品名 | 角色 | 对应模块 |
|---|---|---|---|
| A1 | AstraCritic | Idea & Phenomena Reviewer（想法评审官） | `agents/a1_critic.py` |
| A2 | AstraSurvey | Related Work Mapper（文献图谱官） | `agents/a2_survey.py` |
| A3 | AstraTheorist | Modeling & Theory Architect（问题建模与理论架构师） | `agents/a3_theorist.py` |
| A4 | AstraArchitect | Solution Architect & Debate（创新方案设计与辩论师） | `agents/a4_architect.py` |
| A5 | AstraForge | Experiment Designer（实验方案锻造师） | `agents/a5_forge.py` |
| A6 | AstraScribe | Research Plan Writer（研究文案官） | `agents/a6_scribe.py` |

- 每个 Agent 通过环境变量可独立指定 LLM 模型（`A1_MODEL` ~ `A6_MODEL`），未配置时统一使用 `OPENROUTER_DEFAULT_MODEL`。
- 所有 Agent 共同维护一个 **`ResearchPlan`** 状态对象，最终由 A6 渲染为 Markdown。

---

## 2. 全局状态：ResearchPlan 结构

`ResearchPlan`（Pydantic v2 BaseModel）核心字段：

| 字段 | 类型 | 来源 |
|---|---|---|
| `idea` | `str` | 用户输入 |
| `metadata` | `Metadata` | 用户输入（时间、算力、目标会议、偏好） |
| `phenomena_challenges` | `str` | A1 |
| `upgraded_idea_candidates` | `list[str]` | A1 生成的 2-3 个升级候选 |
| `selected_upgraded_idea` | `str` | 用户从候选中选择 |
| `related_work` | `list[PaperCard]` | A2（含 venue/年份/URL/代码/方法/局限性/review 证据/主题聚类） |
| `limitations` | `list[str]` | A2 |
| `core_contributions` | `list[str]` | A3 理论贡献 + A4 方法贡献，A6 合并 |
| `theoretical_contributions` | `list[str]` | A3（理论层面的贡献声明） |
| `methodological_contributions` | `list[str]` | A4（方法层面的贡献声明） |
| `problem_modeling` | `str` | A3（完整版，含输入输出空间/假设/目标函数/约束） |
| `theoretical_insights` | `str` | A3 |
| `solution_candidates` | `list[SolutionCandidate]` | A4（多个候选方案及其多视角分析） |
| `selected_solution` | `str` | 用户从候选中选择 |
| `new_solution` | `str` | A4（用户选定后的完整方案描述） |
| `exp_design` | `ExperimentDesign` | A5（任务/数据集/指标/基线/消融/repo 推荐/MVP/完整方案） |
| `markdown_output_path` | `str` | A6 |
| `execution_log` | `list[dict]` | 自动追加的运行日志（含节点、消息、payload） |

辅助数据模型：`PaperCard`、`RepoRecommendation`、`SolutionCandidate`、`PerspectiveAnalysis`、`SolutionPlan`、`ExperimentDesign`、`Metadata`。

`SolutionCandidate` 结构：

| 字段 | 类型 | 说明 |
|---|---|---|
| `name` | `str` | 候选方案名称 |
| `description` | `str` | 方案核心思路描述 |
| `architecture` | `str` | 高层架构 |
| `perspective_analyses` | `list[PerspectiveAnalysis]` | 各视角智能体的分析结果 |
| `strengths` | `list[str]` | 综合优势 |
| `risks` | `list[str]` | 综合风险 |
| `innovation_score` | `float` | 创新性评分 (0-1) |
| `feasibility_score` | `float` | 可行性评分 (0-1) |

`PerspectiveAnalysis` 结构：

| 字段 | 类型 | 说明 |
|---|---|---|
| `perspective` | `str` | 视角名称（conservative / innovative / engineering） |
| `assessment` | `str` | 评估意见 |
| `strengths` | `list[str]` | 该视角下的优势 |
| `concerns` | `list[str]` | 该视角下的顾虑 |

---

## 3. 各 Agent 设计

### 3.1 A1 – AstraCritic

**职责**：
- 接收原始 idea + 资源约束 `Metadata`。
- 调用 `arxiv_search`、`scholar_search`、`github_search` 工具检查前沿：
  - 返回近 1-2 年同领域论文和开源项目信息。
- 严格评估 idea 的新颖度、可行性、潜在影响。
- 生成 2-3 个 **升级版 idea**，每个附改动说明与优劣分析。
- 用户在前端以 **水平滑动卡片** 选择候选方案。

**Prompt**：`a1_critic_system.md` + `a1_critic_user.md`

### 3.2 A2 – AstraSurvey

**职责**：
- 从选定 idea 出发，构造一层子题查询（主查询 / 方法子题 / 实验子题）。
- 基于领域词表与历史反馈（`limitations`、`preferences`、`problem_modeling`）执行 query rewrite。
- 对每个子题分支调用 `arxiv_search`、`openalex_search`、`scholar_search`、`openreview_search`，并统一汇总证据。
- 按策略调用工具：重试、降级回退、预算上限（由 MCP 注册中心策略控制）。
- 在汇总前执行证据质量打分与过滤（相关性、来源权重、时效性、摘要完整度），降低噪声样本。
- 可选调用 `pdf_parse` 获取论文片段补充证据。
- 顶会/顶刊硬过滤 + 双层摘要聚类。
- 为每篇论文生成 `PaperCard`（含 review 证据字段）。
- 在方法空间/数据空间/评测维度做空白区域分析。
- 输出写入 `related_work` 和 `limitations`。

**Prompt**：`a2_survey_system.md` + `a2_survey_user.md`

### 3.3 A3 – AstraTheorist

**职责**：
- 接收 A1 的现象分析 + A2 的文献图谱与空白区分析，**从现象出发构建形式化问题框架**。
- **形式化问题定义**：
  - 明确输入空间、输出空间、约束条件。
  - 定义目标函数与假设。
  - 建立概念之间的形式化关系。
- **理论分析**：
  - 推导关键性质与可行性界。
  - 分析计算复杂度（如适用）。
  - 识别理论空白与潜在突破点。
- **理论贡献声明**：基于形式化分析自然推导出理论层面的贡献点（`theoretical_contributions`）。
- 可选调用 `symbolic_math` 工具（SymPy）验证数学表达式正确性。
- 可选调用 `leaderboard_search` 获取 SOTA 数据辅助问题定位。
- 输出 `problem_modeling`（完整版）+ `theoretical_insights` + `theoretical_contributions`。

**设计理念**：先建模再推导贡献——贡献声明是理论分析的**结论**而非**前提**。参考 ResearchAgent 的"学术图谱构建"思路，在方法设计之前先建立严谨的问题框架。

**Prompt**：`a3_theorist_system.md` + `a3_theorist_user.md`

### 3.4 A4 – AstraArchitect

**职责**：
- 在 A3 的理论框架上**设计有创新性的解决方案**。
- **多路候选方案生成**：基于 `problem_modeling` + `theoretical_insights`，生成 2~3 个候选解决方案（`solution_candidates`）。
- **多视角辩论评估**（AutoGen 三角色，目标为评估具体方案而非选择抽象路线）：
  - 保守评审员 — `a4_role_conservative.md`：评估方案理论一致性与风险
  - 激进创新研究员 — `a4_role_innovative.md`：评估方案创新性与突破潜力
  - 工程负责人 — `a4_role_engineering.md`：评估方案工程可行性与实现复杂度
- **不设裁判**：三视角分析结果直接呈现给用户，由用户在前端选择最终方案。
- **方法贡献声明**：为每个候选方案提炼方法层面的贡献点（`methodological_contributions`）。
- 可选调用 `leaderboard_search` 和 `github_search` 确认方案的 SOTA 定位。
- AutoGen 可通过 `AUTOGEN_ENABLED=false` 降级为单 LLM 生成所有视角分析。
- 输出 `solution_candidates`（含各视角分析）+ `new_solution`（用户选定后）+ `methodological_contributions`。

**设计理念**：参考 AI Co-Scientist 的锦标赛机制——多个候选方案并行生成后对比，而非线性单路。辩论从"选路线"变为"评估具体方案"，在有理论基础后辩论更有深度。移除裁判角色，由用户做最终决策，提升用户控制感。

**Prompt**：`a4_architect_system.md` + `a4_architect_user.md` + 三个角色 prompt

### 3.5 A5 – AstraForge

**职责**：
- 基于 A4 确定的 `new_solution` + A3 的 `problem_modeling` + `theoretical_insights`，**将解决方案转化为可执行的实验计划**。
- 通过策略化工具路由调用：
  - `github_search` — 搜索相关开源仓库
  - `leaderboard_search` — 获取 SOTA 排行（Papers with Code）
  - `repo_introspect` — 分析推荐仓库结构
  - `experiment_template` — 生成实验脚本模板
- 当主查询无效时自动触发回退查询，并受预算上限约束。
- 对 GitHub 候选仓库执行质量打分排序（stars、更新时间、idea 匹配度、语言偏好），再进入推荐列表。
- **可执行性审查**：基于资源约束（来自 `Metadata`）评估实验方案可行性，给出时间线建议。
- 输出结构化 `ExperimentDesign`：
  - 任务、数据集、指标、基线、消融、预期现象、失败模式
  - 推荐代码仓库列表（`RepoRecommendation`）
  - MVP 方案（`SolutionPlan`）
  - 完整方案（`SolutionPlan`）
- 自动从 `related_work` 中提取已有开源仓库。

**设计理念**：A5 不再负责方案设计（已由 A4 完成），专注于实验的可操作性和完整性。参考 AI Scientist 中实验规划与方案设计分离的设计，实验规划可以做得更深入、更具可执行性。

**Prompt**：`a5_forge_system.md` + `a5_forge_user.md`

### 3.6 A6 – AstraScribe

**职责**：
- **合并贡献声明**：将 A3 的 `theoretical_contributions` 与 A4 的 `methodological_contributions` 合并为统一的 `core_contributions`。
- 采用 **schema 渲染 + LLM 润色** 两阶段策略：
  1. `render_research_plan()` 将 `ResearchPlan` 模板渲染为结构化 Markdown。
  2. LLM 对全文进行术语统一、过渡句补充、逻辑连贯性优化。
- 输出写入 `plans/research_plan.md`。
- 未填充字段显示"待补充"占位。

**Prompt**：`a6_scribe_system.md` + `a6_scribe_user.md`

---

## 4. 工作流引擎（LangGraph）

### 4.1 流水线拓扑

```
用户输入 → [a1] → [a2] → [a3] → [a4](用户选方案) → [a5] → [a6] → 输出
                                    ↑                               │
                                    └──── auto-iterate ────────────┘
```

**A4 用户交互点**：A4 生成多个候选方案及多视角辩论分析后，暂停等待用户选择。用户在前端以卡片形式查看各候选方案及其三视角分析，选定后 A4 完成方案细化，流程继续到 A5。

### 4.2 条件回路

`a6` 完成后，通过 `_next_after_a6` 判断是否需要自动迭代：
- 若 `metadata.auto_iterate=True` 且未达 `max_iterations`：
  - 按 `iteration_focus` 路由回 `a3`（theory）、`a4`（solution）或 `a5`（experiment）。
- 否则结束。

### 4.3 运行模式

| 函数 | 说明 |
|---|---|
| `run_full_workflow(plan)` | 从 a1 跑到 a6 |
| `run_partial_workflow(plan, start_node)` | 从任意节点开始到 a6 |
| `run_single_node_workflow(plan, node)` | 只跑单节点 |

### 4.4 观察者系统

每个节点包装了 `_build_observed_runner`：
- 记录耗时、token 估算、输入/输出摘要。
- 每步自动保存 checkpoint（JSON 文件）。
- 失败时也保存 checkpoint 供恢复。

---

## 5. 工具层（MCP 注册中心）

`MCPRegistry` 提供统一的工具注册与调用接口。每个工具可通过 `.env` 独立开关。

同时提供策略化调用接口 `call_with_policy`：
- 重试：`TOOL_POLICY_MAX_RETRIES`
- 预算：`TOOL_POLICY_BUDGET`
- 回退：`TOOL_POLICY_ENABLE_FALLBACK`
- 状态快照：`policy_snapshot()`（总预算 / 已使用 / 剩余）

扩展预算维度（用于单用户调测阶段的质量-成本控制）：
- Token 预算：`TOOL_POLICY_TOKEN_BUDGET`
- 成本预算：`TOOL_POLICY_COST_BUDGET_USD`
- 估算单价：`TOOL_POLICY_ESTIMATED_USD_PER_1K_TOKENS`
- `policy_snapshot()` 额外返回 token/cost 的 total/used/remaining。

| 工具名 | 外部服务 | 开关 |
|---|---|---|
| `arxiv_search` | ArXiv API | `TOOL_ARXIV_ENABLED` |
| `openalex_search` | OpenAlex API | `TOOL_OPENALEX_ENABLED` |
| `scholar_search` | Google Scholar (Semantic Scholar API) | `TOOL_SCHOLAR_ENABLED` |
| `openreview_search` | OpenReview API | `TOOL_OPENREVIEW_ENABLED` |
| `github_search` | GitHub Search API | `TOOL_GITHUB_ENABLED` |
| `pdf_parse` | PDF URL 在线解析 | `TOOL_PDF_PARSE_ENABLED` |
| `repo_introspect` | GitHub Repo 结构分析 | `TOOL_REPO_INTROSPECT_ENABLED` |
| `experiment_template` | 实验模板生成（内置） | `TOOL_EXPERIMENT_TEMPLATE_ENABLED` |
| `symbolic_math` | SymPy 符号计算 | `TOOL_SYMBOLIC_MATH_ENABLED` |
| `leaderboard_search` | Papers with Code 排行榜 | `TOOL_LEADERBOARD_ENABLED` |

注意事项：
- `github_search` 支持可选 `GITHUB_TOKEN` 认证以提高速率上限。
- `scholar_search` 支持可选 `SEMANTIC_SCHOLAR_API_KEY`。
- `leaderboard_mcp_search` 保留为 `leaderboard_search` 的兼容别名。

策略调用当前已接入：
- A2 文献调研主路径
- A5 仓库与榜单检索路径

---

## 6. 向量记忆系统

`VectorMemory` 提供文档级语义检索：
- **存储**：JSON 文件索引（`.astramind/memory/index.json`）。
- **写入**：`upsert(doc_id, doc_type, text)` — 支持 `paper`、`idea`、`plan` 等类型。
- **检索**：`query(text, top_k, doc_type)` — 余弦相似度排序。
- **嵌入策略**：
  1. 优先调用 OpenRouter embedding API（`text-embedding-3-small`）。
  2. 降级到纯 Python TF 词袋模型（零外部依赖）。

---

## 7. 交互方式

### 7.1 CLI 命令行

| 命令 | 功能 |
|---|---|
| `astramind ping-llm` | 测试 OpenRouter 连通性 |
| `astramind new-plan --idea "..." [--metadata JSON]` | 端到端生成研究计划 |
| `astramind rerun --section theory\|solution\|experiment` | 从 checkpoint 局部重跑 |
| `astramind inspect-state [--observer-only] [--summary] [--tail N]` | 查看 plan 状态 / 观察者日志 |
| `astramind search-memory --query "..." [--top-k N]` | 向量记忆检索 |
| `astramind render-markdown` | 将当前 schema 渲染为 Markdown |

### 7.2 Web 前端

启动：`astramind-web` → `http://127.0.0.1:8000`

#### 布局

三栏布局（暗色主题）：
- **左侧**：7 步状态面板，可视化追踪进度，已完成步骤标记绿色对勾。
- **中间**：步骤操作区（核心交互区域）。
- **右侧**：Markdown 预览（TOC 大纲导航）+ 历史记录。

#### Step 1：输入与初始化

- 研究想法输入（textarea）。
- 结构化元数据表单（时间线、算力预算、目标会议、偏好方向）——可折叠。
- **项目上下文库**：拖拽上传文件，系统自动智能分配到 A1~A6。
  - 基于扩展名、关键词、文件内容多维度加权打分。
  - 上传过程中门控：禁用"开始研究"和"一键全流程"按钮。
  - 文件以卡片形式展示，带 Agent 标签。
- "逐步研究"按钮与"一键全流程"按钮。

#### Step 2-7：智能体生成

- 进入步骤后**自动触发**智能体生成（无需手动点击运行按钮）。
- **SSE 流式**推送思考动画与进度：
  - 思考面板：自动折叠、进度计数器、摘要条。
  - 步骤切换动画（fadeIn、pulse）。
- **可编辑产出预览**：
  - Step 2：A1 候选 idea 水平滑动卡片选择。
  - Step 3：文献卡片编辑器 + 局限性编辑。
  - Step 4：形式化问题建模 + 理论分析 + 理论贡献。
  - Step 5：候选方案卡片展示（含三视角辩论分析），用户选择最终方案。
  - Step 6：结构化实验设计编辑器（任务/数据集/基线/消融/代码库）。
  - Step 7：Markdown 全文编辑（实时同步右侧预览）。
- **已完成步骤只读**：灰色标签，禁止修改。
- **操作栏**：「接受 → 下一步」、「中断」、「销毁」。
  - 接受时自动保存 checkpoint。
  - 中断可回滚到前一状态。
  - Step 7 接受后自动归档到历史。

#### 右侧面板

- **Markdown 预览**：每步接受后自动更新，含 TOC 大纲导航。
- **历史记录**：卡片式展示，支持预览与删除。

#### 下载

- Markdown 下载：随时可用。
- PDF 下载：需 `weasyprint` 依赖（未安装时提示 501）。

### 7.3 REST API

完整 API 端点列表见 README.md（约 25 个端点）。

### 7.4 与后续 coding 的衔接

生成的 `research_plan.md` 作为后续 vibe coding 的"规范文档"：
- Coding Agent 可直接引用其中的模块拆分、实验矩阵和消融列表。
- A5 推荐的基础代码库可直接 clone 并按修改建议开发。

---

## 8. 存储与持久化

| 子系统 | 路径 | 说明 |
|---|---|---|
| Checkpoint | `.astramind/state/` | 每步保存 JSON checkpoint，支持恢复与重跑 |
| 历史归档 | `.astramind/history/` | 成功完成的研究计划 Markdown 副本 |
| 向量索引 | `.astramind/memory/` | 语义检索索引文件 |
| 研究计划 | `plans/research_plan.md` | 最终产出 |

---

## 9. 模型路由

`resolve_model(agent_name)` 从 `.env` 读取各 Agent 的模型配置：

| 环境变量 | 默认 |
|---|---|
| `A1_MODEL` ~ `A6_MODEL` | 空（使用 `OPENROUTER_DEFAULT_MODEL`） |
| `OPENROUTER_DEFAULT_MODEL` | `qwen/qwen3.5-plus-02-15` |

推荐的多模型路由（第二阶段）：
- A1 AstraCritic → 综合推理强的通用 LLM
- A2 AstraSurvey → 长文摘要/批判分析型 LLM
- A3 AstraTheorist → 数学/推理增强 LLM
- A4 AstraArchitect → 强推理 / 辩证思维 / 创新 LLM
- A5 AstraForge → 兼具代码与研究语境的 LLM
- A6 AstraScribe → 长文写作与结构控制型 LLM

---

## 10. 未来规划

### 近期（v2.1）
- [ ] VS Code 扩展插件：命令面板向导 + 原生 Chat 面板集成
- [ ] 控制塔 Chat 前端开放（后端 Tower Chat API 已完成）
- [ ] 真实 SSE 进度反馈（替换当前装饰性延迟动画）
- [ ] 前端输入验证增强（idea 非空校验、元数据格式校验）
- [ ] 测试覆盖率提升（当前 <20%，目标 >60%）

### 中期（v3.0）
- [ ] 多用户会话隔离与鉴权（OAuth / API Key）
- [ ] 研究方案版本对比（diff 视图）
- [ ] `paper-slide-deck` 集成：从 Markdown 一键生成演示文稿
- [ ] PDF 导出优化（内置轻量渲染器替代 WeasyPrint 依赖）
- [ ] 自定义 Prompt 模板（用户可编辑 Agent 系统提示词）

### 远期（v4.0）
- [ ] 多语言研究计划（英文 / 中文按需切换）
- [ ] 团队协作模式（多人同时编辑同一 plan）
- [ ] Agent 能力市场（社区贡献自定义 Agent 插件）
- [ ] 从研究计划到论文草稿的端到端生成
