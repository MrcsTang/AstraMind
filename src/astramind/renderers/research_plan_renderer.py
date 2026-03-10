from __future__ import annotations

from astramind.core.schemas import ResearchPlan


def _list_lines(items: list[str]) -> str:
    if not items:
        return "- 待补充"
    return "\n".join(f"- {item}" for item in items)


def render_research_plan(plan: ResearchPlan) -> str:
    papers = "\n".join(
        f"- {p.title} ({p.venue or 'Unknown'}, {p.year or 'N/A'})"
        + (f"｜主题：{p.topic_cluster}" if p.topic_cluster else "")
        + (f"｜评审证据：{'; '.join(p.review_evidence[:1])}" if p.review_evidence else "")
        for p in plan.related_work
    ) or "- 待补充"

    repo_lines = "\n".join(
        f"- {r.name}: {r.url}（契合度：{r.fit_reason}）"
        for r in plan.exp_design.repo_recommendations
    ) or "- 待补充"

    mvp_training = _list_lines(plan.exp_design.mvp_plan.training_flow)
    mvp_infer = _list_lines(plan.exp_design.mvp_plan.inference_flow)
    mvp_tricks = _list_lines(plan.exp_design.mvp_plan.key_tricks)
    full_training = _list_lines(plan.exp_design.full_plan.training_flow)
    full_infer = _list_lines(plan.exp_design.full_plan.inference_flow)
    full_tricks = _list_lines(plan.exp_design.full_plan.key_tricks)

    evidence_lines = "\n".join(
        f"- [^{ev.evidence_id}] {ev.title}"
        + (f" | 来源：{ev.source_tool}" if ev.source_tool else "")
        + (f" | 分数：{ev.quality_score:.3f}" if isinstance(ev.quality_score, float) else "")
        + (f" | {ev.url}" if ev.url else "")
        for ev in plan.evidence_nodes
    ) or "- 待补充"

    claim_lines = "\n".join(
        f"- {c.claim_text}（证据：{', '.join(c.evidence_ids) if c.evidence_ids else '待补充'}，置信度：{c.confidence:.2f}）"
        for c in plan.claim_links
    ) or "- 待补充"

    return f"""# 摘要

{plan.selected_upgraded_idea or plan.idea}

## 1. 现象与挑战

{plan.phenomena_challenges or '待补充'}

## 2. 现有工作及其不足

### 2.1 代表性工作
{papers}

### 2.2 关键不足
{_list_lines(plan.limitations)}

## 3. 核心贡献

{_list_lines(plan.core_contributions)}

## 4. 问题建模

{plan.problem_modeling or '待补充'}

## 5. 理论分析

{plan.theoretical_insights or '待补充'}

## 6. 新的解决方案

{plan.new_solution or '待补充'}

## 7. 实验设计

### 7.1 任务与数据集
- 任务：{', '.join(plan.exp_design.tasks) if plan.exp_design.tasks else '待补充'}
- 数据集：{', '.join(plan.exp_design.datasets) if plan.exp_design.datasets else '待补充'}

### 7.2 指标与基线
- 指标：{', '.join(plan.exp_design.metrics) if plan.exp_design.metrics else '待补充'}
- 基线：{', '.join(plan.exp_design.baselines) if plan.exp_design.baselines else '待补充'}

### 7.3 消融与预期现象
- 消融：{', '.join(plan.exp_design.ablations) if plan.exp_design.ablations else '待补充'}
- 预期现象：{', '.join(plan.exp_design.expected_findings) if plan.exp_design.expected_findings else '待补充'}
- 失败模式：{', '.join(plan.exp_design.failure_modes) if plan.exp_design.failure_modes else '待补充'}

### 7.4 推荐基础代码库
{repo_lines}

### 7.5 MVP 实现方案
- 目标：{plan.exp_design.mvp_plan.objective or '待补充'}
- 架构：{plan.exp_design.mvp_plan.architecture or '待补充'}
- 训练流程：
{mvp_training}
- 推理流程：
{mvp_infer}
- 关键技巧：
{mvp_tricks}

### 7.6 完整版实现方案
- 目标：{plan.exp_design.full_plan.objective or '待补充'}
- 架构：{plan.exp_design.full_plan.architecture or '待补充'}
- 训练流程：
{full_training}
- 推理流程：
{full_infer}
- 关键技巧：
{full_tricks}

## 8. 结论与证据映射

{claim_lines}

## 9. 证据附录

{evidence_lines}
"""
