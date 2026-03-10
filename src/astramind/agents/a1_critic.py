from __future__ import annotations

import json

from astramind.agents.base_agent import BaseAgent
from astramind.core.prompt_store import load_prompt, render_prompt
from astramind.core.schemas import ResearchPlan
from astramind.tools import ToolCall, get_mcp_registry


class AstraCriticAgent(BaseAgent):
    name = "AstraCritic"
    code = "A1"

    def run(self, plan: ResearchPlan) -> ResearchPlan:
        registry = get_mcp_registry()
        results = registry.call_many(
            [
                ToolCall(name="arxiv_search", kwargs={"query": plan.idea, "max_results": 5}),
                ToolCall(name="github_search", kwargs={"query": plan.idea, "per_page": 5}),
            ]
        )
        arxiv_items = registry.list_data(results.get("arxiv_search"), limit=5) if results.get("arxiv_search") else []
        github_items = registry.list_data(results.get("github_search"), limit=5) if results.get("github_search") else []

        arxiv_titles = [item.get("title", "") for item in arxiv_items]
        github_repos = [item.get("name", "") for item in github_items]

        payload = self.ask_json(
            system_prompt=load_prompt("a1_critic_system.md"),
            user_prompt=render_prompt(
                "a1_critic_user.md",
                idea=plan.idea,
                metadata=plan.metadata.model_dump_json(),
                recent_arxiv_titles=arxiv_titles,
                github_related_repos=github_repos,
            ),
        )
        upgraded = payload.get("upgraded_ideas") or []
        # Store each candidate as a JSON string for rich frontend rendering.
        # Handles both legacy string format and the new structured object format.
        serialized: list[str] = []
        for item in upgraded:
            if isinstance(item, dict):
                serialized.append(json.dumps(item, ensure_ascii=False))
            elif item and str(item).strip():
                serialized.append(str(item).strip())
        plan.upgraded_idea_candidates = serialized
        plan.phenomena_challenges = payload.get("phenomena_challenges") or plan.phenomena_challenges
        if not plan.selected_upgraded_idea:
            plan.selected_upgraded_idea = plan.upgraded_idea_candidates[0] if plan.upgraded_idea_candidates else plan.idea
        plan.log(
            self.name,
            "Idea reviewed and upgraded",
            {
                "upgraded_count": len(upgraded),
                "arxiv_hits": len(arxiv_titles),
                "github_hits": len(github_repos),
                "tool_status": registry.status_map(results),
            },
        )
        return plan
