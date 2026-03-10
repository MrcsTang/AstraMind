from __future__ import annotations

import re as _re
from typing import Any

from astramind.agents.base_agent import BaseAgent
from astramind.core.prompt_store import load_prompt, render_prompt
from astramind.core.schemas import ResearchPlan
from astramind.tools import ToolCall, get_mcp_registry


class AstraTheoristAgent(BaseAgent):
    """A3 — 问题建模与理论架构师.

    职责：
    - 接收 A1 的现象分析 + A2 的文献图谱，构建形式化问题框架
    - 产出完整的 problem_modeling、theoretical_insights 和 theoretical_contributions
    - 不再负责贡献声明的最终合并（由 A6 完成）
    """

    name = "AstraTheorist"
    code = "A3"

    def run(self, plan: ResearchPlan) -> ResearchPlan:
        registry = get_mcp_registry()

        # 1. 可选：leaderboard 数据辅助问题定位
        query = " ".join((plan.selected_upgraded_idea or plan.idea or "machine learning").split()[:10])
        leaderboard_result = registry.call_many(
            [ToolCall(name="leaderboard_search", kwargs={"query": query, "limit": 6})]
        ).get("leaderboard_search")
        leaderboard_hits = registry.list_data(leaderboard_result, limit=6)
        leaderboard_brief = registry.build_evidence_brief(
            leaderboard_hits,
            fields=["title", "task", "dataset", "metric", "score", "paper_url"],
            limit=6,
        )

        # 2. 构建精简的文献摘要传给 LLM
        related_work_brief = self._build_related_work_brief(plan)

        # 3. LLM 调用：形式化建模 + 理论分析
        payload = self.ask_json(
            system_prompt=load_prompt("a3_theorist_system.md"),
            user_prompt=render_prompt(
                "a3_theorist_user.md",
                phenomena_challenges=plan.phenomena_challenges or "",
                limitations=plan.limitations,
                related_work_brief=related_work_brief,
                leaderboard_brief=leaderboard_brief or "",
                idea=plan.selected_upgraded_idea or plan.idea or "",
            ),
        )

        # 4. 写入字段
        problem_modeling = self.to_text(payload.get("problem_modeling"))
        theoretical_insights = self.to_text(payload.get("theoretical_insights"))
        theoretical_contributions = self._ensure_list_of_str(payload.get("theoretical_contributions"))

        if problem_modeling:
            plan.problem_modeling = problem_modeling
        if theoretical_insights:
            plan.theoretical_insights = theoretical_insights
        if theoretical_contributions:
            plan.theoretical_contributions = theoretical_contributions

        # 5. 可选 SymPy 验证（从原 A4 迁移）
        symbolic_status = self._verify_symbolic(registry, plan)

        plan.log(
            self.name,
            "Problem modeled and theory analyzed",
            {
                "has_problem_modeling": bool(plan.problem_modeling),
                "has_theoretical_insights": bool(plan.theoretical_insights),
                "theoretical_contributions_count": len(plan.theoretical_contributions),
                "leaderboard_hits": len(leaderboard_hits),
                "symbolic_math_ok": symbolic_status,
            },
        )
        return plan

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_related_work_brief(plan: ResearchPlan) -> str:
        """构建论文摘要字符串，控制 token 量。"""
        if not plan.related_work:
            return "（暂无文献）"
        lines = []
        for p in plan.related_work[:12]:
            line = f"- {p.title}"
            if p.year:
                line += f" ({p.year})"
            if p.limitations:
                line += f"；局限：{'; '.join(p.limitations[:2])}"
            lines.append(line)
        return "\n".join(lines)

    @staticmethod
    def _verify_symbolic(registry: Any, plan: ResearchPlan) -> bool:
        """尝试从 problem_modeling 中提取并验证数学表达式。"""
        if not plan.problem_modeling:
            return False
        expr_match = _re.search(
            r"[a-zA-Z_]\w*\s*[=]\s*[^,;\n]{3,60}", plan.problem_modeling
        )
        if not expr_match:
            return False
        candidate = expr_match.group(0).split("=", 1)[-1].strip()
        symbolic_result = registry.call("symbolic_math", expression=candidate)
        return bool(symbolic_result.ok)

    @staticmethod
    def _ensure_list_of_str(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        text = str(value).strip()
        return [text] if text else []
