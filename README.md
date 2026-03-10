<p align="center">
  <h1 align="center">🌟 AstraMind Research Studio</h1>
  <p align="center">
    <strong>从 idea 到研究方案，6 个 AI Agent 串行协作，一键生成可落地的研究计划。</strong>
  </p>
  <p align="center">
    <a href="#-快速开始">快速开始</a> •
    <a href="#-功能特性">功能特性</a> •
    <a href="#-系统架构">系统架构</a> •
    <a href="#-web-界面">Web 界面</a> •
    <a href="#-cli-命令">CLI 命令</a> •
    <a href="#-api-参考">API 参考</a> •
    <a href="#-贡献指南">贡献指南</a>
  </p>
</p>

---

## ✨ 简介

**AstraMind** 是一个多智体（Multi-Agent）研究方案自动生成系统。输入一个科研想法，AstraMind 将通过 6 个专业化 AI Agent 的串行协作——想法评审、文献调研、问题建模与理论分析、多方案辩论与用户决策、实验设计、文案撰写——自动生成一份结构完整、可落地的 Markdown 研究计划。

> 🎯 **核心价值**：将"从模糊想法到严谨研究计划"的过程从数天缩短到数分钟，并保持学术质量。

### 为什么选择 AstraMind？

- 🤖 **6 Agent 流水线** — 每个环节有专门的 AI Agent，各司其职
- 🔬 **11 个学术工具** — 自动检索 arXiv、OpenAlex、Semantic Scholar、OpenReview、GitHub、Papers with Code
- 🗣️ **多视角辩论** — A4 通过 AutoGen 三视角（保守/创新/工程）辩论评估候选方案，用户做最终决策
- 🖥️ **Web 向导** — 7 步可视化流程，每步可编辑、可回退
- ⚡ **即刻可用** — 仅需一个 OpenRouter API Key 即可启动

---

## 🚀 快速开始

### 环境要求

- Python ≥ 3.11
- [OpenRouter API Key](https://openrouter.ai/)（必需）

### 安装

```bash
# 方式 1：Conda（推荐）
conda env create -f environment.yml
conda activate AstraMind

# 方式 2：pip
pip install -e .
```

### 配置

```bash
cp .env.example .env
# 编辑 .env，填入 OPENROUTER_API_KEY
```

### 启动

```bash
# 验证连接
astramind ping-llm

# 命令行模式 — 一键生成
astramind new-plan --idea "基于图神经网络的分子属性预测新方法"

# Web 模式 — 可视化向导
astramind-web
# 打开浏览器访问 http://127.0.0.1:8000
```

---

## 🎯 功能特性

### 智能体管线

| Agent | 名称 | 职责 |
|---|---|---|
| A1 | **AstraCritic** | 评审原始想法，检索前沿动态，生成 2-3 个升级候选方案 |
| A2 | **AstraSurvey** | 一层子题分支检索 + query rewrite + 证据评分过滤，结构化论文卡片，空白区域分析 |
| A3 | **AstraTheorist** | 形式化问题建模 + 理论分析 + 推导理论贡献，SymPy 表达式验证 |
| A4 | **AstraArchitect** | 多路候选方案生成 + AutoGen 三视角辩论评估（无裁判），用户选择最终方案 |
| A5 | **AstraForge** | 策略化工具路由 + 候选仓库质量排序下的实验方案设计，推荐开源代码库，MVP + 完整方案 |
| A6 | **AstraScribe** | 合并理论/方法贡献 + Schema 渲染 + LLM 润色，生成最终 Markdown 研究计划 |

### 学术工具集

| 工具 | 数据源 | 用途 |
|---|---|---|
| `arxiv_search` | ArXiv | 预印本检索 |
| `openalex_search` | OpenAlex | 开放学术图谱 |
| `scholar_search` | Semantic Scholar | 引用网络检索 |
| `openreview_search` | OpenReview | 会议论文与评审 |
| `github_search` | GitHub | 开源代码库搜索 |
| `repo_introspect` | GitHub | 仓库结构分析 |
| `pdf_parse` | URL | PDF 论文解析 |
| `leaderboard_search` | Papers with Code | SOTA 排行榜 |
| `experiment_template` | 内置 | 实验脚本模板 |
| `symbolic_math` | SymPy | 符号数学验证 |

> 所有工具可通过 `.env` 独立开关（`TOOL_*_ENABLED`）。

### 更多能力

- **Checkpoint 持久化** — 每步自动保存，支持刷新恢复、局部重跑
- **向量记忆** — 语义检索历史文献与方案（OpenRouter embedding + 词袋降级）
- **模型路由** — 每个 Agent 可配置不同 LLM（`A1_MODEL` ~ `A6_MODEL`）
- **自动迭代** — 可选开启 A6 → A3/A4/A5 的条件回路自动优化（theory/solution/experiment）
- **历史归档** — 成功完成的研究计划自动归档，支持回看与删除
- **工具策略路由** — 内置重试、降级回退、预算上限控制
- **预算治理扩展** — 支持调用预算 + token 预算 + cost 预算三维控制
- **子题分支调研** — A2 支持主查询 + 方法子题 + 实验子题的一层分支汇总
- **证据质量过滤** — A2 在汇总前按相关性/来源权重/时效性评分筛选证据

---

## 🏗️ 系统架构

```mermaid
block-beta
  columns 3

  block:interaction:3
    columns 2
    CLI["🖥️ CLI (argparse)"]
    Web["🌐 Web (FastAPI + SSE)"]
  end

  space:3

  block:service:3
    Service["⚙️ 业务服务层 · service.py\nwizard_init / wizard_step / tower_chat"]
  end

  space:3

  block:workflow:3
    Flow["🔄 工作流编排 · LangGraph StateGraph\na1 → a2 → a3 → a4(用户选方案) → a5 → a6 → (回路)"]
  end

  space:3

  block:agent:1
    Agent["🤖 Agent 层\nA1–A6\nAutoGen\nPrompts"]
  end
  block:tools:1
    Tools["🔧 工具层 (MCP)\n11 adapters\narXiv · Scholar\nGitHub · SymPy"]
  end
  block:storage:1
    Storage["💾 存储层\nCheckpoint\nVectorMem\nHistory"]
  end

  space:3

  block:llm:3
    LLM["🧠 LLM 推理层 · OpenRouter API\nmodel_router → openrouter_client"]
  end

  interaction --> service
  service --> workflow
  workflow --> agent
  workflow --> tools
  workflow --> storage
  agent --> LLM
  tools --> LLM
```

<details>
<summary>📐 纯文本架构图（无 Mermaid 环境时参考）</summary>

```
用户交互层        CLI (argparse)  |  Web (FastAPI + SSE)
                         ↓
业务服务层        service.py — wizard / tower_chat / plan
                         ↓
工作流编排        LangGraph StateGraph
                  a1 → a2 → a3 → a4(用户选方案) → a5 → a6 → (回路)
                         ↓
          ┌──────────────┼──────────────┐
       Agent 层      工具层 (MCP)     存储层
       A1–A6        11 adapters     Checkpoint
       AutoGen      arXiv/Scholar   VectorMem
       Prompts      GitHub/SymPy    History
          └──────────────┼──────────────┘
                         ↓
LLM 推理层        OpenRouter API
                  model_router → openrouter_client
```

</details>

### 目录结构

```
src/astramind/
├── agents/          # 6 个 AI Agent (A1-A6)
├── api/             # CLI + 业务服务层
├── config/          # Pydantic Settings
├── core/            # schemas, state_store, vector_memory, utils
├── llm/             # OpenRouter client, AutoGen client, model router
├── prompts/         # Agent system/user prompt 模板 (.md)
├── renderers/       # Markdown 渲染器
├── tools/           # MCP 注册中心 + 11 个适配器
├── web/             # FastAPI app + 静态前端
│   └── static/      # index.html + JS/CSS
└── workflow/        # LangGraph 编排
```

---

## 🖥️ Web 界面

### 7 步向导流程

| 步骤 | 内容 | 交互 |
|---|---|---|
| Step 1 | 输入想法 + 元数据 + 项目上下文 | 文本框、折叠表单、拖拽上传 |
| Step 2 | A1 候选方案展示 | 水平滑动卡片选择 |
| Step 3 | 文献调研结果 | 论文卡片编辑器 |
| Step 4 | 问题建模 + 理论分析 | 形式化编辑、理论贡献 |
| Step 5 | 候选方案 + 辩论分析 | 方案卡片选择（含三视角分析） |
| Step 6 | 实验设计 + 代码库推荐 | 结构化编辑器 |
| Step 7 | 研究计划全文 | Markdown 编辑 + 实时预览 |

### 界面特性

- **暗色主题** — CSS Custom Properties 驱动的现代深色 UI
- **SSE 流式** — 实时思考动画、进度计数器、自动折叠
- **步骤动画** — fadeIn / pulse 过渡效果
- **智能上下文分配** — 上传文件自动匹配最相关的 Agent
- **只读保护** — 已完成步骤自动锁定
- **实时预览** — Step 7 编辑同步更新右侧 Markdown 面板
- **TOC 导航** — Markdown 面板自动生成大纲目录
- **历史归档** — 卡片式历史记录，支持预览与删除

---

## ⌨️ CLI 命令

```bash
# 测试 LLM 连接
astramind ping-llm

# 生成完整研究计划
astramind new-plan --idea "..." --metadata '{"timeline":"3 months"}'

# 局部重跑（从 checkpoint 恢复）
astramind rerun --section theory|solution|experiment

# 检查当前状态
astramind inspect-state --summary
astramind inspect-state --observer-only --tail 20

# 向量记忆检索
astramind search-memory --query "attention mechanism" --top-k 5

# 渲染 Markdown
astramind render-markdown
```

---

## 📡 API 参考

### 核心端点

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/health` | 健康检查 |
| `POST` | `/api/new-plan` | 一键全流程 |
| `POST` | `/api/rerun` | 局部重跑 |
| `GET` | `/api/state` | 查看 plan 状态 |
| `GET` | `/api/checkpoints` | 列出 checkpoint |
| `GET` | `/api/markdown` | 获取生成的 Markdown |
| `GET` | `/api/preview-markdown` | 实时预览 Markdown |

### Wizard 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| `POST` | `/api/wizard/init` | 初始化 idea + metadata |
| `POST` | `/api/wizard/step` | 运行指定步骤 |
| `POST` | `/api/wizard/step/stream` | SSE 流式运行步骤 |
| `GET` | `/api/wizard/fields?step=N` | 获取步骤字段 |
| `POST` | `/api/wizard/update` | 编辑步骤字段 |
| `POST` | `/api/wizard/accept` | 接受步骤结果 |
| `POST` | `/api/wizard/interrupt` | 中断/回滚 |
| `POST` | `/api/wizard/destroy` | 重置所有数据 |
| `GET` | `/api/wizard/progress` | 恢复进度 |

### 项目上下文

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/project-context` | 列出上下文条目 |
| `POST` | `/api/project-context` | 新增/更新 |
| `POST` | `/api/project-context/upload` | 上传文件 |
| `GET` | `/api/project-context/candidates` | 候选文件 |
| `GET` | `/api/project-context/for-step?step=N` | 步骤关联上下文 |
| `DELETE` | `/api/project-context?path=...` | 删除条目 |

### 其他

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/history` | 历史记录列表 |
| `DELETE` | `/api/history/{id}` | 删除历史 |
| `GET` | `/api/download/markdown` | 下载 Markdown |
| `GET` | `/api/download/pdf` | 下载 PDF |
| `POST` | `/api/tower/chat` | 控制塔 AI 对话 |
| `POST` | `/api/search-memory` | 向量记忆检索 |
| `POST` | `/api/render/schema-markdown` | Schema → Markdown |

---

## ⚙️ 配置

所有配置通过 `.env` 文件管理，详见 [.env.example](.env.example)。

### 关键配置项

| 变量 | 必需 | 说明 |
|---|---|---|
| `OPENROUTER_API_KEY` | ✅ | OpenRouter API 密钥 |
| `OPENROUTER_DEFAULT_MODEL` | | 默认 LLM 模型 |
| `A1_MODEL` ~ `A6_MODEL` | | 各 Agent 独立模型 |
| `AUTOGEN_ENABLED` | | 是否启用 A4 多视角辩论 (默认 true) |
| `GITHUB_TOKEN` | | GitHub API 令牌（提高速率限制） |
| `SEMANTIC_SCHOLAR_API_KEY` | | Semantic Scholar API 密钥 |
| `TOOL_*_ENABLED` | | 各工具开关 |
| `TOOL_POLICY_MAX_RETRIES` | | 工具策略最大重试次数（默认 1） |
| `TOOL_POLICY_BUDGET` | | 工具策略预算上限（默认 24） |
| `TOOL_POLICY_ENABLE_FALLBACK` | | 工具策略是否启用降级回退（默认 true） |
| `TOOL_POLICY_TOKEN_BUDGET` | | 工具策略 token 预算上限（默认 36000） |
| `TOOL_POLICY_COST_BUDGET_USD` | | 工具策略成本预算上限（默认 0.6） |
| `TOOL_POLICY_ESTIMATED_USD_PER_1K_TOKENS` | | token->成本估算单价（默认 0.002） |

---

## 🛠️ 技术栈

| 组件 | 技术 | 版本要求 |
|---|---|---|
| 运行时 | Python | ≥ 3.11 |
| 数据模型 | Pydantic v2 | ≥ 2.8 |
| 工作流 | LangGraph | ≥ 0.2.45 |
| 多角色辩论 | PyAutoGen | ≥ 0.2.34 |
| Web 框架 | FastAPI | ≥ 0.115 |
| HTTP 客户端 | httpx | ≥ 0.27 |
| 符号数学 | SymPy | ≥ 1.13 |
| PDF 解析 | pypdf | ≥ 4.3 |
| PDF 导出 | WeasyPrint | 可选 |

---

## 📁 输出

```
plans/
└── research_plan.md     # 最终研究计划

.astramind/
├── state/               # Checkpoint 文件
│   ├── 20250701_120000_a1.json
│   ├── 20250701_120030_a2.json
│   └── ...
├── history/             # 历史归档
│   ├── index.json
│   └── *.md
└── memory/              # 向量记忆索引
    └── index.json
```

---

## 🗺️ 路线图

### v2.1 — 近期
- [ ] VS Code 扩展插件
- [ ] 控制塔 Chat 前端开放
- [ ] 真实 SSE 进度反馈
- [ ] 测试覆盖率 >60%

### v3.0 — 中期
- [ ] 多用户鉴权与会话隔离
- [ ] 研究方案版本对比（diff 视图）
- [ ] Markdown → 演示文稿 一键生成
- [ ] 自定义 Prompt 模板

### v4.0 — 远期
- [ ] 多语言研究计划
- [ ] 团队协作模式
- [ ] Agent 插件市场
- [ ] 研究计划 → 论文草稿

---

## 🤝 贡献指南

欢迎贡献代码、文档、测试或功能建议！

1. Fork 本仓库
2. 创建功能分支：`git checkout -b feature/your-feature`
3. 安装开发依赖：`pip install -e ".[dev]"`
4. 运行测试：`pytest`
5. 提交 Pull Request

### 开发环境

```bash
conda activate AstraMind
pip install -e ".[dev]"
astramind ping-llm        # 验证环境
astramind-web              # 启动开发服务器
```

---

## 📄 许可证

本项目采用 MIT 许可证。详见 [LICENSE](LICENSE) 文件。

---

<p align="center">
  <strong>AstraMind Research Studio</strong> — 让每一个科研想法都值得被认真对待。
</p>
