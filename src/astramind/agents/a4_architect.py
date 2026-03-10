from __future__ import annotations

from typing import Any

from astramind.agents.base_agent import BaseAgent
from astramind.config.settings import get_settings
from astramind.core.prompt_store import load_prompt, render_prompt
from astramind.core.schemas import PerspectiveAnalysis, ResearchPlan, SolutionCandidate
from astramind.llm.autogen_client import AutoGenClient
from astramind.tools import get_mcp_registry


_ROLE_CONFIGS = [
    ("conservative", "a4_role_conservative.md"),
    ("innovative", "a4_role_innovative.md"),
    ("engineering", "a4_role_engineering.md"),
]


class AstraArchitectAgent(BaseAgent):
    """A4 — 创新方案设计与辩论师.

    职责：
    - 基于 A3 的理论框架生成 2-3 个候选解决方案
    - 三视角辩论评估每个候选方案（无裁判，由用户决策）
    - 提炼方法层面的贡献声明
    - 用户选择后通过 finalize() 填充 new_solution
    """

    name = "AstraArchitect"
    code = "A4"

    def run(self, plan: ResearchPlan) -> ResearchPlan:
        settings = get_settings()
        autogen_client = AutoGenClient()
        use_autogen = settings.autogen_enabled and autogen_client.available
        registry = get_mcp_registry()

        # 1. 可选：SOTA 定位（辅助判断方案新颖性）
        query = " ".join((plan.selected_upgraded_idea or plan.idea or "machine learning").split()[:10])
        leaderboard_result = registry.call("leaderboard_search", query=query, limit=5)
        leaderboard_hits = registry.list_data(leaderboard_result, limit=5)
        leaderboard_brief = registry.build_evidence_brief(
            leaderboard_hits,
            fields=["title", "metric", "score"],
            limit=5,
        )

        # 2. 生成候选方案列表 + 方法贡献
        gen_payload = self.ask_json(
            system_prompt=load_prompt("a4_architect_system.md"),
            user_prompt=render_prompt(
                "a4_architect_user.md",
                problem_modeling=plan.problem_modeling or "",
                theoretical_insights=plan.theoretical_insights or "",
                theoretical_contributions=plan.theoretical_contributions,
                limitations=plan.limitations,
                leaderboard_brief=leaderboard_brief or "",
            ),
        )

        raw_candidates: list[dict] = gen_payload.get("solution_candidates") or []
        if not isinstance(raw_candidates, list):
            raw_candidates = []

        methodological_contributions = self._ensure_list_of_str(
            gen_payload.get("methodological_contributions")
        )
        if methodological_contributions:
            plan.methodological_contributions = methodological_contributions

        # 3. 多视角辩论：为每个候选方案收集三视角分析
        validated_candidates: list[SolutionCandidate] = []
        for raw in raw_candidates:
            if not isinstance(raw, dict):
                continue
            perspective_analyses: list[PerspectiveAnalysis] = []
            for perspective, prompt_file in _ROLE_CONFIGS:
                analysis = self._evaluate_candidate(
                    candidate=raw,
                    perspective=perspective,
                    prompt_file=prompt_file,
                    plan=plan,
                    use_autogen=use_autogen,
                    autogen_client=autogen_client,
                )
                perspective_analyses.append(analysis)

            raw["perspective_analyses"] = [a.model_dump() for a in perspective_analyses]
            try:
                validated_candidates.append(SolutionCandidate.model_validate(raw))
            except Exception:
                # 保底：手动构造
                validated_candidates.append(
                    SolutionCandidate(
                        name=str(raw.get("name") or "Candidate"),
                        description=str(raw.get("description") or ""),
                        architecture=str(raw.get("architecture") or ""),
                        perspective_analyses=perspective_analyses,
                        strengths=self._ensure_list_of_str(raw.get("strengths")),
                        risks=self._ensure_list_of_str(raw.get("risks")),
                        innovation_score=float(raw.get("innovation_score") or 0.0),
                        feasibility_score=float(raw.get("feasibility_score") or 0.0),
                    )
                )

        if validated_candidates:
            plan.solution_candidates = validated_candidates

        # 4. 自动模式（或已有选择）：直接定稿
        if plan.selected_solution:
            self.finalize(plan)
        elif plan.solution_candidates and not plan.selected_solution:
            # 一键全流程时自动选 innovation_score 最高的候选
            if not plan.metadata or not hasattr(plan.metadata, "auto_iterate") or plan.metadata.auto_iterate:
                best = max(plan.solution_candidates, key=lambda c: c.innovation_score, default=None)
                if best:
                    plan.selected_solution = best.name
                    self.finalize(plan)

        plan.log(
            self.name,
            "Solution candidates generated and evaluated",
            {
                "candidates_count": len(plan.solution_candidates),
                "methodological_contributions_count": len(plan.methodological_contributions),
                "selected_solution": plan.selected_solution,
                "has_new_solution": bool(plan.new_solution),
                "engine": "autogen" if use_autogen else "native",
            },
        )
        return plan

    def finalize(self, plan: ResearchPlan) -> ResearchPlan:
        """根据 selected_solution 填充 new_solution。

        由 service 层在用户 accept Step 5 时调用，或在自动模式下由 run() 直接调用。
        """
        if not plan.selected_solution or not plan.solution_candidates:
            return plan

        chosen: SolutionCandidate | None = None
        selected_lower = plan.selected_solution.strip().lower()
        for candidate in plan.solution_candidates:
            if candidate.name.strip().lower() == selected_lower:
                chosen = candidate
                break
        if chosen is None and plan.solution_candidates:
            chosen = plan.solution_candidates[0]

        if chosen is None:
            return plan

        # 生成完整 new_solution 描述
        payload = self.ask_json(
            system_prompt=load_prompt("a4_architect_system.md"),
            user_prompt=render_prompt(
                "a4_finalize_user.md",
                selected_candidate_name=chosen.name,
                selected_candidate_description=chosen.description,
                selected_candidate_architecture=chosen.architecture,
                problem_modeling=plan.problem_modeling or "",
                theoretical_insights=plan.theoretical_insights or "",
            ),
        )
        new_solution = self.to_text(payload.get("new_solution"))
        if new_solution:
            plan.new_solution = new_solution

        plan.log(
            self.name,
            "Solution finalized",
            {"selected": chosen.name, "new_solution_len": len(plan.new_solution or "")},
        )
        return plan

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    def _evaluate_candidate(
        self,
        candidate: dict,
        perspective: str,
        prompt_file: str,
        plan: ResearchPlan,
        use_autogen: bool,
        autogen_client: AutoGenClient,
    ) -> PerspectiveAnalysis:
        """调用单个视角 agent 对候选方案进行评估。"""
        role_kwargs = dict(
            perspective=perspective,
            candidate_name=candidate.get("name", ""),
            candidate_description=candidate.get("description", ""),
            candidate_architecture=candidate.get("architecture", ""),
            problem_modeling=plan.problem_modeling or "",
            theoretical_insights=plan.theoretical_insights or "",
        )

        agent_name = f"A4Role_{perspective.capitalize()}"
        system_prompt = (
            f"You are a {perspective} expert evaluating a research solution candidate. "
            "Return strict JSON only."
        )
        user_prompt = render_prompt(prompt_file, **role_kwargs)

        if use_autogen:
            raw = autogen_client.ask_json(
                model=self.model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                agent_name=agent_name,
            )
        else:
            raw = self.ask_json(system_prompt=system_prompt, user_prompt=user_prompt)

        return PerspectiveAnalysis(
            perspective=perspective,
            assessment=str(raw.get("assessment") or ""),
            strengths=self._ensure_list_of_str(raw.get("strengths")),
            concerns=self._ensure_list_of_str(raw.get("concerns")),
            theory_alignment_score=float(raw.get("theory_alignment_score") or 0.0),
            recommendation=str(raw.get("recommendation") or "neutral"),
        )

    @staticmethod
    def _ensure_list_of_str(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        text = str(value).strip()
        return [text] if text else []
