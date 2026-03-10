from __future__ import annotations

from uuid import uuid4
from datetime import datetime, timezone

from astramind.agents.base_agent import BaseAgent
from astramind.core.prompt_store import load_prompt, render_prompt
from astramind.core.schemas import ClaimLink, ExperimentDesign, RepoRecommendation, ResearchPlan, SolutionPlan
from astramind.tools import ToolCall, get_mcp_registry


class AstraForgeAgent(BaseAgent):
    name = "AstraForge"
    code = "A5"

    @staticmethod
    def _year_from_iso_like(value: str | None) -> int | None:
        if not isinstance(value, str) or len(value) < 4:
            return None
        prefix = value[:4]
        return int(prefix) if prefix.isdigit() else None

    @classmethod
    def _repo_quality_score(cls, repo: dict, idea: str) -> float:
        stars = repo.get("stars") if isinstance(repo.get("stars"), int) else 0
        language = str(repo.get("language") or "").lower()
        name = str(repo.get("name") or "").lower()
        desc = str(repo.get("description") or "").lower()
        updated_at = repo.get("updated_at")

        # 1) star score: smooth cap
        star_score = min(1.0, (stars / 5000.0))

        # 2) recency score
        now_year = datetime.now(timezone.utc).year
        updated_year = cls._year_from_iso_like(updated_at)
        if updated_year is None:
            recency_score = 0.45
        elif updated_year >= now_year - 1:
            recency_score = 1.0
        elif updated_year >= now_year - 3:
            recency_score = 0.8
        else:
            recency_score = 0.6

        # 3) idea-language relevance
        idea_text = (idea or "").lower()
        keyword_hits = 0
        for kw in ["graph", "gnn", "retrieval", "transformer", "routing", "reasoning"]:
            if kw in idea_text and (kw in name or kw in desc):
                keyword_hits += 1
        relevance_score = min(1.0, keyword_hits / 3.0)

        # 4) language preference for this project phase
        lang_bonus = 0.2 if language in {"python", "jupyter notebook"} else 0.0

        return (0.45 * star_score) + (0.25 * recency_score) + (0.25 * relevance_score) + lang_bonus

    @classmethod
    def _rank_repos(cls, repos: list[dict], idea: str, limit: int = 8) -> list[dict]:
        scored: list[tuple[float, dict]] = []
        for item in repos:
            if not isinstance(item, dict):
                continue
            if not item.get("url"):
                continue
            score = cls._repo_quality_score(item, idea=idea)
            enriched = dict(item)
            enriched["quality_score"] = round(score, 4)
            scored.append((score, enriched))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [repo for _, repo in scored[: max(1, limit)]]

    def run(self, plan: ResearchPlan) -> ResearchPlan:
        registry = get_mcp_registry()
        query = " ".join((plan.selected_upgraded_idea or plan.idea).split()[:10])
        results = {
            "github_search": registry.call_with_policy(
                "github_search",
                kwargs={"query": f"{query} pytorch", "per_page": 8},
                fallback_calls=[
                    ToolCall(
                        name="github_search",
                        kwargs={
                            "query": " ".join((plan.idea or "deep learning").split()[:6]) + " implementation",
                            "per_page": 8,
                        },
                    )
                ],
            ),
            "leaderboard_search": registry.call_with_policy(
                "leaderboard_search",
                kwargs={"query": query, "limit": 8},
                fallback_calls=[
                    ToolCall(name="leaderboard_search", kwargs={"query": "machine learning", "limit": 8}),
                ],
            ),
        }
        github_result = results.get("github_search")
        leaderboard_result = results.get("leaderboard_search")

        github_repo_candidates = []
        if github_result:
            github_repo_candidates = registry.list_data(github_result, limit=8)
        github_repo_candidates = self._rank_repos(github_repo_candidates, idea=plan.selected_upgraded_idea or plan.idea, limit=8)
        leaderboard_candidates = registry.list_data(leaderboard_result, limit=8)

        repo_introspection = None
        if github_repo_candidates:
            first_repo_url = github_repo_candidates[0].get("url")
            if isinstance(first_repo_url, str) and first_repo_url:
                repo_introspection = registry.call("repo_introspect", repo_url=first_repo_url, max_entries=120)

        template_result = registry.call("experiment_template", framework="pytorch")
        experiment_template = template_result.data if template_result.ok else None

        payload = self.ask_json(
            system_prompt=load_prompt("a5_forge_system.md"),
            user_prompt=render_prompt(
                "a5_forge_user.md",
                problem_modeling=plan.problem_modeling,
                theoretical_insights=plan.theoretical_insights,
                new_solution=plan.new_solution or "",
                related_work_count=len(plan.related_work),
                github_repo_candidates={
                    "candidates": github_repo_candidates,
                    "leaderboard": leaderboard_candidates,
                    "repo_introspection": repo_introspection.data if repo_introspection and repo_introspection.ok else None,
                    "experiment_template": experiment_template,
                },
            ),
        )

        # new_solution is now produced by A4 (AstraArchitect); A5 only reads it.
        exp_data = payload.get("exp_design") or {}
        mvp_data = payload.get("mvp_plan") or exp_data.get("mvp_plan") or {}
        full_data = payload.get("full_plan") or exp_data.get("full_plan") or {}

        repo_items = self._repos_from_related_work(plan)
        existing_urls = {repo.url for repo in repo_items if repo.url}

        for item in exp_data.get("repo_recommendations", []):
            try:
                repo = RepoRecommendation.model_validate(item)
                if repo.url and repo.url not in existing_urls:
                    repo_items.append(repo)
                    existing_urls.add(repo.url)
            except Exception:
                continue

        for repo in github_repo_candidates:
            if not isinstance(repo, dict):
                continue
            repo_url = repo.get("url") or ""
            if not repo_url or repo_url in existing_urls:
                continue
            name = repo.get("name") or "unknown"
            stars = repo.get("stars")
            language = repo.get("language") or "unknown"
            repo_items.append(
                RepoRecommendation(
                    name=name,
                    url=repo_url,
                    stars=stars if isinstance(stars, int) else None,
                    fit_reason=f"Popular {language} implementation candidate from GitHub search.",
                    todo_modules=self._default_todo_modules(plan),
                )
            )
            existing_urls.add(repo_url)
            if len(repo_items) >= 6:
                break

        baselines = self._ensure_list_of_str(exp_data.get("baselines"))
        if not baselines and leaderboard_candidates:
            baselines = [str(item.get("title") or "").strip() for item in leaderboard_candidates if str(item.get("title") or "").strip()]
            baselines = baselines[:5]

        if not baselines and repo_items:
            baselines = [repo.name for repo in repo_items[:4]]

        existing_claims = {c.claim_text for c in plan.claim_links}
        for repo in repo_items[:6]:
            claim_text = f"推荐仓库：{repo.name}"
            if claim_text in existing_claims:
                continue
            evidence_ids = [
                e.evidence_id
                for e in plan.evidence_nodes
                if repo.name.lower() in (e.title or "").lower()
            ][:3]
            if not evidence_ids:
                evidence_ids = [e.evidence_id for e in plan.evidence_nodes[:2]]
            plan.claim_links.append(
                ClaimLink(
                    claim_id=f"C{uuid4().hex[:10]}",
                    claim_text=claim_text,
                    evidence_ids=evidence_ids,
                    confidence=0.72 if evidence_ids else 0.55,
                )
            )
            existing_claims.add(claim_text)

        normalized_exp_data = {
            "tasks": self._ensure_list_of_str(exp_data.get("tasks")),
            "datasets": self._ensure_list_of_str(exp_data.get("datasets")),
            "metrics": self._ensure_list_of_str(exp_data.get("metrics")),
            "baselines": baselines,
            "ablations": self._ensure_list_of_str(exp_data.get("ablations")),
            "expected_findings": self._ensure_list_of_str(exp_data.get("expected_findings")),
            "failure_modes": self._ensure_list_of_str(exp_data.get("failure_modes")),
            "repo_recommendations": [r.model_dump() for r in repo_items],
            "mvp_plan": self._normalize_solution_plan(mvp_data, fallback_title="MVP"),
            "full_plan": self._normalize_solution_plan(full_data, fallback_title="Full"),
        }

        try:
            plan.exp_design = ExperimentDesign.model_validate(normalized_exp_data)
        except Exception:
            pass

        plan.log(
            self.name,
            "Solution and experiment designed",
            {
                "repo_count": len(plan.exp_design.repo_recommendations),
                "github_hits": len(github_repo_candidates),
                "tool_status": {
                    **registry.status_map(results),
                    "repo_introspect": bool(repo_introspection and repo_introspection.ok),
                    "experiment_template": bool(template_result.ok),
                },
                "tool_policy": registry.policy_snapshot(),
                "leaderboard_hits": len(leaderboard_candidates),
                "ranked_repo_candidates": len(github_repo_candidates),
            },
        )
        return plan

    def _repos_from_related_work(self, plan: ResearchPlan) -> list[RepoRecommendation]:
        repos: list[RepoRecommendation] = []
        seen: set[str] = set()
        for card in plan.related_work:
            if not card.code_available or not card.code_url:
                continue
            url = str(card.code_url).strip()
            if not url or url in seen:
                continue
            seen.add(url)
            repos.append(
                RepoRecommendation(
                    name=(card.title or "related-work-repo")[:80],
                    url=url,
                    stars=None,
                    fit_reason="Directly linked from selected related_work evidence.",
                    todo_modules=self._default_todo_modules(plan),
                )
            )
        return repos

    @staticmethod
    def _default_todo_modules(plan: ResearchPlan) -> list[str]:
        items = ["training entry", "model module", "evaluation script"]
        if plan.problem_modeling:
            items.append("problem modeling constraints")
        if plan.theoretical_insights:
            items.append("theory-motivated loss/regularizer")
        return items

    def _normalize_solution_plan(self, value, fallback_title: str) -> dict:
        if not isinstance(value, dict):
            value = {}

        objective = self.to_text(value.get("objective")).strip()
        architecture = self.to_text(value.get("architecture")).strip()
        training_flow = self._ensure_list_of_str(value.get("training_flow"))
        inference_flow = self._ensure_list_of_str(value.get("inference_flow"))
        key_tricks = self._ensure_list_of_str(value.get("key_tricks"))
        risks = self._ensure_list_of_str(value.get("risks"))

        if not objective:
            objective = f"{fallback_title} implementation for validating the current research hypothesis"
        if not architecture:
            architecture = "Modular architecture derived from new_solution"
        if not training_flow:
            training_flow = ["prepare data", "train baseline", "integrate proposed modules", "evaluate"]
        if not inference_flow:
            inference_flow = ["load best checkpoint", "run standardized evaluation"]

        try:
            plan = SolutionPlan.model_validate(
                {
                    "objective": objective,
                    "architecture": architecture,
                    "training_flow": training_flow,
                    "inference_flow": inference_flow,
                    "key_tricks": key_tricks,
                    "risks": risks,
                }
            )
            return plan.model_dump()
        except Exception:
            return SolutionPlan().model_dump()

    def _ensure_list_of_str(self, value) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            out = []
            for item in value:
                text = self.to_text(item).strip()
                if text:
                    out.append(text)
            return out
        text = self.to_text(value).strip()
        return [text] if text else []
