from __future__ import annotations

from pathlib import Path

from astramind.agents.base_agent import BaseAgent
from astramind.config.settings import get_settings
from astramind.core.prompt_store import load_prompt, render_prompt
from astramind.core.schemas import ResearchPlan
from astramind.renderers.research_plan_renderer import render_research_plan


class AstraScribeAgent(BaseAgent):
    name = "AstraScribe"
    code = "A6"

    def run(self, plan: ResearchPlan) -> ResearchPlan:
        # 合并 A3 理论贡献 + A4 方法贡献 → core_contributions
        self._merge_contributions(plan)

        settings = get_settings()
        output_path = Path(settings.plan_output_dir) / settings.plan_output_filename
        output_path.parent.mkdir(parents=True, exist_ok=True)

        markdown = render_research_plan(plan)
        polished = self._polish_markdown(plan=plan, draft_markdown=markdown)
        final_markdown = polished or markdown
        output_path.write_text(final_markdown, encoding="utf-8")

        plan.markdown_output_path = str(output_path)
        plan.log(
            self.name,
            "Markdown rendered",
            {
                "path": str(output_path),
                "polished": bool(polished),
            },
        )
        return plan

    def _polish_markdown(self, plan: ResearchPlan, draft_markdown: str) -> str | None:
        system_prompt = load_prompt("a6_scribe_system.md")
        user_prompt = render_prompt(
            "a6_scribe_user.md",
            draft_markdown=draft_markdown,
            idea=plan.selected_upgraded_idea or plan.idea,
            route_choice=plan.selected_solution or plan.route_choice or "",
        )
        try:
            content = self.client.chat_completion(
                model=self.model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.1,
            )
            text = content.strip()
            if "## 7. 实验设计" not in text:
                return None
            if not text.startswith("# 摘要"):
                return None
            return text
        except Exception:
            return None

    @staticmethod
    def _merge_contributions(plan: ResearchPlan) -> None:
        """将 A3 理论贡献和 A4 方法贡献合并为 core_contributions。

        合并规则：
        - 理论贡献加 [理论] 前缀
        - 方法贡献加 [方法] 前缀
        - 保留原有 core_contributions 中的内容（兼容旧 checkpoint 和用户手动编辑）
        """
        merged: list[str] = []
        for tc in plan.theoretical_contributions:
            item = f"[理论] {tc}" if not tc.startswith("[") else tc
            if item not in merged:
                merged.append(item)
        for mc in plan.methodological_contributions:
            item = f"[方法] {mc}" if not mc.startswith("[") else mc
            if item not in merged:
                merged.append(item)
        # 保留用户手动编辑 / 旧 checkpoint 的贡献
        for cc in plan.core_contributions:
            if cc not in merged:
                merged.append(cc)
        if merged:
            plan.core_contributions = merged
