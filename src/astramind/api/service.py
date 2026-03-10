from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from astramind.config.settings import get_settings
from astramind.core.utils import safe_json_loads as _shared_safe_json_loads
from astramind.core.history_store import HistoryStore
from astramind.core.observability_store import ObservabilityStore
from astramind.core.project_context_store import ProjectContextStore
from astramind.core.schemas import Metadata, ResearchPlan
from astramind.core.state_store import StateStore
from astramind.core.vector_memory import VectorMemory
from astramind.llm.openrouter_client import OpenRouterClient
from astramind.llm.model_router import resolve_model
from astramind.renderers.research_plan_renderer import render_research_plan
from astramind.tools import get_mcp_registry
from astramind.workflow.graph import run_full_workflow, run_partial_workflow, run_single_node_workflow


SECTION_TO_NODE = {
    "theory": "a3",
    "solution": "a4",
    "experiment": "a5",
}

WIZARD_STEP_TO_NODE = {
    2: "a1",
    3: "a2",
    4: "a3",
    5: "a4",
    6: "a5",
    7: "a6",
}

NODE_TO_WIZARD_STEP = {node: step for step, node in WIZARD_STEP_TO_NODE.items()}

WIZARD_STEP_ALLOWED_FIELDS = {
    2: {"phenomena_challenges", "selected_upgraded_idea", "upgraded_idea_candidates"},
    3: {"related_work", "limitations"},
    4: {"problem_modeling", "theoretical_insights", "theoretical_contributions"},
    5: {"solution_candidates", "selected_solution", "new_solution", "methodological_contributions"},
    6: {"new_solution", "exp_design"},
    7: {"markdown_content"},
}


class AstraMindService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.store = StateStore()
        self.memory = VectorMemory()
        self.observability = ObservabilityStore()
        self.project_context = ProjectContextStore()
        self.history = HistoryStore()

    def generate_plan(self, idea: str, metadata: Metadata | None = None) -> ResearchPlan:
        plan = ResearchPlan(idea=idea, metadata=metadata or Metadata())
        result = run_full_workflow(plan)
        self._sync_memory(result)
        return result

    def rerun(self, section: str, from_checkpoint: str | None = None) -> ResearchPlan:
        if section not in SECTION_TO_NODE:
            raise ValueError(f"Unsupported section: {section}")

        if from_checkpoint:
            plan = self.store.load_from_path(from_checkpoint)
        else:
            plan = self.store.load_latest()

        if section == "theory":
            plan.theoretical_contributions = []
            plan.problem_modeling = None
            plan.theoretical_insights = None
            plan.solution_candidates = []
            plan.selected_solution = None
            plan.methodological_contributions = []
            plan.new_solution = None
        elif section == "solution":
            plan.solution_candidates = []
            plan.selected_solution = None
            plan.methodological_contributions = []
            plan.new_solution = None
        elif section == "experiment":
            pass  # Keep solution, only re-plan experiments

        result = run_partial_workflow(plan, start_node=SECTION_TO_NODE[section])
        self._sync_memory(result)
        return result

    def inspect_latest(self) -> ResearchPlan:
        return self.store.load_latest()

    def wizard_init(self, idea: str, metadata: Metadata | None = None) -> ResearchPlan:
        plan = ResearchPlan(idea=idea, metadata=metadata or Metadata())
        self.store.save_checkpoint(plan, "init")
        # 将本地索引刷新放到后台线程，避免阻塞初始化响应
        t = threading.Thread(target=self._maybe_refresh_local_index, daemon=True)
        t.start()
        return plan

    def wizard_run_step(self, step: int, from_checkpoint: str | None = None) -> ResearchPlan:
        node = WIZARD_STEP_TO_NODE.get(step)
        if not node:
            raise ValueError(f"Unsupported wizard step: {step}")

        if from_checkpoint:
            plan = self.store.load_from_path(from_checkpoint)
        else:
            plan = self.store.load_latest()

        self._inject_project_context(plan=plan, node=node)
        result = run_single_node_workflow(plan, node=node)

        # Step 5 (A4/Architect): automatically finalize the selected solution into
        # new_solution during the streaming step so it is ready before the user
        # clicks Accept, avoiding a blocking LLM call at accept time.
        if node == "a4" and result.selected_solution and not result.new_solution:
            from astramind.agents.a4_architect import AstraArchitectAgent
            try:
                AstraArchitectAgent().finalize(result)
                self.store.save_checkpoint(result, "wizard_finalize_s5")
            except Exception as exc:
                result.log("Wizard", "finalize_failed", {"step": step, "error": str(exc)})

        if node == "a6":
            self._sync_memory(result)
            self._archive_markdown_history(result)
        return result

    def wizard_update_step(
        self,
        step: int,
        patch: dict,
        from_checkpoint: str | None = None,
    ) -> ResearchPlan:
        if step not in WIZARD_STEP_ALLOWED_FIELDS:
            raise ValueError(f"Unsupported wizard step: {step}")

        if from_checkpoint:
            plan = self.store.load_from_path(from_checkpoint)
        else:
            plan = self.store.load_latest()

        allowed = WIZARD_STEP_ALLOWED_FIELDS[step]
        unknown = [key for key in patch.keys() if key not in allowed]
        if unknown:
            raise ValueError(
                f"Unsupported fields for step {step}: {unknown}. Allowed: {sorted(list(allowed))}"
            )

        if "phenomena_challenges" in patch:
            plan.phenomena_challenges = self._string_value(patch.get("phenomena_challenges"))
        if "selected_upgraded_idea" in patch:
            plan.selected_upgraded_idea = self._string_value(patch.get("selected_upgraded_idea"))
        if "upgraded_idea_candidates" in patch:
            plan.upgraded_idea_candidates = self._list_of_str(patch.get("upgraded_idea_candidates"))
        if "limitations" in patch:
            plan.limitations = self._list_of_str(patch.get("limitations"))
        if "route_choice" in patch:
            plan.route_choice = self._string_value(patch.get("route_choice"))
        if "core_contributions" in patch:
            plan.core_contributions = self._list_of_str(patch.get("core_contributions"))
        if "theoretical_contributions" in patch:
            plan.theoretical_contributions = self._list_of_str(patch.get("theoretical_contributions"))
        if "methodological_contributions" in patch:
            plan.methodological_contributions = self._list_of_str(patch.get("methodological_contributions"))
        if "selected_solution" in patch:
            plan.selected_solution = self._string_value(patch.get("selected_solution"))
        if "solution_candidates" in patch:
            value = patch.get("solution_candidates")
            if isinstance(value, list):
                from astramind.core.schemas import SolutionCandidate

                items = []
                for item in value:
                    if isinstance(item, dict):
                        try:
                            items.append(SolutionCandidate.model_validate(item))
                        except Exception:
                            continue
                plan.solution_candidates = items
        if "problem_modeling" in patch:
            plan.problem_modeling = self._string_value(patch.get("problem_modeling"))
        if "theoretical_insights" in patch:
            plan.theoretical_insights = self._string_value(patch.get("theoretical_insights"))
        if "new_solution" in patch:
            plan.new_solution = self._string_value(patch.get("new_solution"))
        if "related_work" in patch:
            value = patch.get("related_work")
            if isinstance(value, list):
                from astramind.core.schemas import PaperCard

                items = []
                for item in value:
                    if isinstance(item, dict):
                        try:
                            items.append(PaperCard.model_validate(item))
                        except Exception:
                            continue
                plan.related_work = items
        if "exp_design" in patch:
            value = patch.get("exp_design")
            if isinstance(value, dict):
                from astramind.core.schemas import ExperimentDesign

                plan.exp_design = ExperimentDesign.model_validate(value)

        if "markdown_content" in patch:
            from pathlib import Path as _Path
            md_content = patch.get("markdown_content") or ""
            if plan.markdown_output_path:
                md_path = _Path(plan.markdown_output_path)
                md_path.write_text(md_content, encoding="utf-8")
            else:
                md_path = _Path(self.settings.output_path)
                md_path.parent.mkdir(parents=True, exist_ok=True)
                md_path.write_text(md_content, encoding="utf-8")
                plan.markdown_output_path = str(md_path)

        plan.log("Wizard", "step_updated", {"step": step, "fields": sorted(list(patch.keys()))})
        self.store.save_checkpoint(plan, f"wizard_edit_s{step}")
        return plan

    def wizard_accept_step(self, step: int, from_checkpoint: str | None = None) -> ResearchPlan:
        if step < 2 or step > 7:
            raise ValueError("step must be between 2 and 7")

        if from_checkpoint:
            plan = self.store.load_from_path(from_checkpoint)
        else:
            plan = self.store.load_latest()

        # Step 5 (A4/Architect): if user has selected a solution candidate but
        # new_solution hasn't been expanded yet, call finalize() automatically.
        if step == 5 and plan.selected_solution and not plan.new_solution:
            from astramind.agents.a4_architect import AstraArchitectAgent

            try:
                AstraArchitectAgent().finalize(plan)
                self.store.save_checkpoint(plan, "wizard_finalize_s5")
            except Exception as exc:
                plan.log("Wizard", "finalize_failed", {"step": step, "error": str(exc)})

        plan.log("Wizard", "step_accepted", {"step": step})
        self.store.save_checkpoint(plan, f"wizard_accept_s{step}")
        return plan

    def wizard_interrupt_step(self, step: int) -> dict:
        """Rollback to before the current step's reasoning started.

        Deletes all checkpoints generated by (or after) step *step*, leaving
        the pre-step state as the latest checkpoint.
        """
        node = WIZARD_STEP_TO_NODE.get(step)
        if not node:
            raise ValueError(f"Unsupported wizard step: {step}")

        files = sorted(self.store.base_dir.glob("*.json"))
        if not files:
            raise ValueError("No checkpoints found – nothing to interrupt")

        step_suffixes = [
            f"_{node}.json",
            f"_{node}_error.json",
            f"_wizard_edit_s{step}.json",
            f"_wizard_accept_s{step}.json",
        ]

        deleted = 0
        for f in files:
            if any(f.name.endswith(s) for s in step_suffixes):
                f.unlink(missing_ok=True)
                deleted += 1

        return {
            "ok": True,
            "deleted": deleted,
            "latest_checkpoint": self._latest_checkpoint_name(),
        }

    def wizard_destroy(self) -> dict:
        """Delete ALL checkpoints and reset the wizard to initial state."""
        files = sorted(self.store.base_dir.glob("*.json"))
        for f in files:
            f.unlink(missing_ok=True)
        return {"ok": True, "deleted": len(files)}

    def render_schema_markdown(self, from_checkpoint: str | None = None) -> dict:
        if from_checkpoint:
            plan = self.store.load_from_path(from_checkpoint)
        else:
            plan = self.store.load_latest()

        markdown = render_research_plan(plan)
        output_path = self.settings.output_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(markdown, encoding="utf-8")

        plan.markdown_output_path = str(output_path)
        plan.log("SchemaRenderer", "schema_markdown_rendered", {"path": str(output_path)})
        self.store.save_checkpoint(plan, "schema_render")
        self._archive_markdown_history(plan)
        return {"path": str(output_path), "content": markdown, "latest_checkpoint": self._latest_checkpoint_name()}

    def list_project_context_candidates(self, limit: int = 300) -> list[str]:
        return self.project_context.list_candidates(limit=limit)

    def list_project_context_items(self) -> list[dict]:
        return self.project_context.list_items()

    def upsert_project_context_items(self, items: list[dict]) -> list[dict]:
        created: list[dict] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path") or "").strip()
            if not path:
                continue
            agents_raw = item.get("agents")
            agents = agents_raw if isinstance(agents_raw, list) else []
            created.append(self.project_context.upsert(path=path, agents=agents))
        return created

    def upload_and_assign_project_context_files(self, files: list[dict]) -> list[dict]:
        assigned: list[dict] = []
        for item in files:
            if not isinstance(item, dict):
                continue
            filename = str(item.get("filename") or "").strip()
            content = item.get("content")
            if not filename or not isinstance(content, (bytes, bytearray)):
                continue

            raw_bytes = bytes(content)
            digest = self.project_context.content_hash(raw_bytes)
            duplicate = self.project_context.find_duplicate_upload(source_name=filename, content_hash=digest)
            if duplicate:
                assigned.append(
                    {
                        "path": duplicate.get("path"),
                        "agents": duplicate.get("agents"),
                        "reason": "同名同内容，已跳过",
                        "char_count": duplicate.get("char_count", 0),
                        "skipped": True,
                    }
                )
                continue

            rel_path = self.project_context.save_uploaded_file(filename=filename, content=raw_bytes)
            abs_path = Path(self.project_context.workspace_root / rel_path)
            text = abs_path.read_text(encoding="utf-8", errors="ignore")
            agents, reason = self._auto_assign_agents(path=rel_path, text=text)
            saved = self.project_context.upsert(
                path=rel_path,
                agents=agents,
                source_name=filename,
                content_hash=digest,
            )
            assigned.append(
                {
                    "path": saved.get("path"),
                    "agents": saved.get("agents"),
                    "reason": reason,
                    "char_count": saved.get("char_count", 0),
                    "skipped": False,
                }
            )
        return assigned

    def delete_project_context_item(self, path: str) -> bool:
        return self.project_context.delete(path)

    def get_project_context_for_step(self, step: int) -> list[dict]:
        node = WIZARD_STEP_TO_NODE.get(step)
        if not node:
            return []
        return self.project_context.contexts_for_agent(agent=node)

    def list_history_items(self) -> list[dict]:
        return self.history.list_items()

    def delete_history_item(self, item_id: str) -> bool:
        return self.history.delete(item_id)

    def tower_chat(self, message: str, from_checkpoint: str | None = None) -> dict:
        text = (message or "").strip()
        if not text:
            raise ValueError("message is required")

        if from_checkpoint:
            plan = self.store.load_from_path(from_checkpoint)
        else:
            plan = self.store.load_latest()

        decision = self._tower_route_with_llm(text=text, plan=plan)
        if decision is None:
            decision = self._tower_route_rule_plan(text=text)

        actions = self._normalize_tower_actions(decision)
        engine = decision.get("engine") or "rule"

        current_checkpoint = from_checkpoint
        results: list[dict] = []
        for action in actions:
            step_result = self._execute_tower_action(action=action, from_checkpoint=current_checkpoint, initial_plan=plan)
            results.append(step_result)
            latest = step_result.get("latest_checkpoint")
            if isinstance(latest, str) and latest.strip():
                current_checkpoint = latest

        if len(results) == 1:
            single = dict(results[0])
            single["engine"] = engine
            return single

        return {
            "action": "compound",
            "engine": engine,
            "results": results,
            "latest_checkpoint": self._latest_checkpoint_name(),
        }

    def _execute_tower_action(
        self,
        action: dict,
        from_checkpoint: str | None,
        initial_plan: ResearchPlan,
    ) -> dict:
        action_name = str(action.get("action") or "help").strip().lower()

        if action_name == "run_agent":
            node = str(action.get("agent") or action.get("node") or "").strip().lower()
            if node.startswith("a") and node[1:].isdigit():
                step = NODE_TO_WIZARD_STEP.get(node)
                if step:
                    result = self.wizard_run_step(step=step, from_checkpoint=from_checkpoint)
                    return {
                        "action": "run_agent",
                        "agent": node,
                        "step": step,
                        "latest_checkpoint": self._latest_checkpoint_name(),
                        "route_choice": result.route_choice,
                        "markdown_output_path": result.markdown_output_path,
                    }

        if action_name == "call_tool":
            tool_name = str(action.get("tool") or "").strip()
            kwargs = action.get("kwargs")
            if tool_name and isinstance(kwargs, dict):
                registry = get_mcp_registry()
                result = registry.call(tool_name, **kwargs)
                return {
                    "action": "call_tool",
                    "tool": tool_name,
                    "ok": result.ok,
                    "data": result.data,
                    "error": result.error,
                    "latest_checkpoint": self._latest_checkpoint_name(),
                }

        if action_name == "update_step":
            step = action.get("step")
            patch = action.get("patch")
            if isinstance(step, int) and isinstance(patch, dict):
                result = self.wizard_update_step(step=step, patch=patch, from_checkpoint=from_checkpoint)
                return {
                    "action": "update_step",
                    "step": step,
                    "updated_fields": sorted(list(patch.keys())),
                    "latest_checkpoint": self._latest_checkpoint_name(),
                    "route_choice": result.route_choice,
                }

        if action_name == "render_schema_markdown":
            rendered = self.render_schema_markdown(from_checkpoint=from_checkpoint)
            return {
                "action": "render_schema_markdown",
                "path": rendered.get("path"),
                "latest_checkpoint": rendered.get("latest_checkpoint"),
            }

        if action_name == "search_memory":
            query = str(action.get("query") or "").strip()
            if query:
                top_k = action.get("top_k") or 5
                doc_type = action.get("doc_type")
                results = self.search_memory(query=query, top_k=int(top_k), doc_type=doc_type)
                return {
                    "action": "search_memory",
                    "query": query,
                    "results": results,
                    "latest_checkpoint": self._latest_checkpoint_name(),
                }

        if action_name == "rerun":
            section = str(action.get("section") or "experiment")
            if section not in SECTION_TO_NODE:
                section = "experiment"
            result = self.rerun(section=section, from_checkpoint=from_checkpoint)
            return {
                "action": "rerun",
                "section": section,
                "latest_checkpoint": self._latest_checkpoint_name(),
                "route_choice": result.route_choice,
                "markdown_output_path": result.markdown_output_path,
            }

        if action_name == "accept":
            step = action.get("step") or 2
            if not isinstance(step, int) or step < 2 or step > 7:
                step = 2
            result = self.wizard_accept_step(step=step, from_checkpoint=from_checkpoint)
            return {
                "action": "accept",
                "step": step,
                "latest_checkpoint": self._latest_checkpoint_name(),
                "route_choice": result.route_choice,
            }

        if action_name == "run_step":
            step = action.get("step")
            if isinstance(step, int) and 2 <= step <= 7:
                result = self.wizard_run_step(step=step, from_checkpoint=from_checkpoint)
                return {
                    "action": "run_step",
                    "step": step,
                    "latest_checkpoint": self._latest_checkpoint_name(),
                    "route_choice": result.route_choice,
                    "markdown_output_path": result.markdown_output_path,
                }

        if action_name == "inspect":
            if from_checkpoint:
                plan = self.store.load_from_path(from_checkpoint)
            else:
                plan = initial_plan
            return {
                "action": "inspect",
                "latest_checkpoint": self._latest_checkpoint_name(),
                "idea": plan.idea,
                "selected_upgraded_idea": plan.selected_upgraded_idea,
                "route_choice": plan.route_choice,
                "contribution_count": len(plan.core_contributions),
                "related_work_count": len(plan.related_work),
                "has_markdown": bool(plan.markdown_output_path),
            }

        return {
            "action": "help",
            "message": "可用指令示例：运行 step 3 / 重跑理论 / 接受 step 4 / 查看状态",
            "latest_checkpoint": self._latest_checkpoint_name(),
        }

    def _tower_route_with_llm(self, text: str, plan: ResearchPlan) -> dict | None:
        if not self.settings.tower_llm_routing_enabled:
            return None
        if not self.settings.openrouter_api_key:
            return None

        client = OpenRouterClient()
        system_prompt = (
            "You are AstraMind Tower Router. "
            "Parse user instruction into one or more ordered actions. "
            "Return ONLY JSON. Preferred format: {\"actions\":[{\"action\":...,\"step\":...,\"section\":...,\"reason\":...}]}. "
            "For single intent, actions can contain one item. "
            "action must be one of: run_step, rerun, accept, inspect, run_agent, call_tool, update_step, render_schema_markdown, search_memory, help. "
            "step must be integer 2-7 or null. "
            "section must be one of contribution,theory,experiment or null. "
            "If calling tool, provide tool and kwargs. If running an agent directly, provide agent as a1..a6."
        )
        registry = get_mcp_registry()
        user_prompt = json.dumps(
            {
                "message": text,
                "state": {
                    "idea": plan.idea,
                    "has_related_work": bool(plan.related_work),
                    "has_route_choice": bool(plan.route_choice),
                    "has_problem_modeling": bool(plan.problem_modeling),
                    "has_new_solution": bool(plan.new_solution),
                },
                "available_tools": registry.list_tools(),
            },
            ensure_ascii=False,
            indent=2,
        )

        try:
            content = client.chat_completion(
                model=resolve_model("A6"),
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.0,
                response_format={"type": "json_object"},
            )
            payload = self._safe_json_loads(content)
            actions = payload.get("actions")
            if not isinstance(actions, list) or not actions:
                actions = [
                    {
                        "action": str(payload.get("action") or "help").strip().lower(),
                        "step": payload.get("step"),
                        "section": payload.get("section"),
                        "reason": payload.get("reason") or "",
                    }
                ]
            normalized = {"actions": actions, "engine": "llm"}
            return normalized
        except Exception:
            return None

    def _tower_route_rule_plan(self, text: str) -> dict:
        separators = re.compile(r"(?:，|,|。|；|;|然后|再|最后|then|and then)", flags=re.IGNORECASE)
        clauses = [chunk.strip() for chunk in separators.split(text) if chunk.strip()]
        if not clauses:
            clauses = [text]

        actions: list[dict] = []
        for clause in clauses:
            item = self._tower_route_rule(clause)
            action = str(item.get("action") or "help").strip().lower()
            if action == "help":
                continue
            actions.append(item)

        if not actions:
            actions = [self._tower_route_rule(text)]

        return {"actions": actions, "engine": "rule"}

    def _tower_route_rule(self, text: str) -> dict:
        lower = text.lower()

        if "schema" in lower and ("render" in lower or "渲染" in text):
            return {"action": "render_schema_markdown", "engine": "rule"}

        agent_match = re.search(r"a([1-6])", lower)
        if agent_match and ("运行" in text or "执行" in text or "run" in lower):
            idx = agent_match.group(1)
            return {"action": "run_agent", "agent": f"a{idx}", "engine": "rule"}

        if "重跑" in text or "rerun" in lower:
            if "贡献" in text or "contribution" in lower:
                section = "contribution"
            elif "理论" in text or "theory" in lower:
                section = "theory"
            else:
                section = "experiment"
            return {"action": "rerun", "section": section, "engine": "rule"}

        if "接受" in text or "accept" in lower:
            step = self._extract_step(text) or 2
            return {"action": "accept", "step": step, "engine": "rule"}

        if "运行" in text or "执行" in text or "run" in lower:
            step = self._extract_step(text)
            if step and 2 <= step <= 7:
                return {"action": "run_step", "step": step, "engine": "rule"}

        if "状态" in text or "state" in lower or "日志" in text or "log" in lower:
            return {"action": "inspect", "engine": "rule"}

        return {"action": "help", "engine": "rule"}

    @staticmethod
    def _normalize_tower_actions(decision: dict) -> list[dict]:
        raw_actions = decision.get("actions")
        if not isinstance(raw_actions, list):
            raw_actions = [decision]

        normalized: list[dict] = []
        for item in raw_actions:
            if not isinstance(item, dict):
                continue
            action = str(item.get("action") or "help").strip().lower()
            section = item.get("section")
            step = item.get("step")
            if isinstance(step, str) and step.isdigit():
                step = int(step)
            kwargs = item.get("kwargs") if isinstance(item.get("kwargs"), dict) else {}
            patch = item.get("patch") if isinstance(item.get("patch"), dict) else {}
            top_k = item.get("top_k")
            if isinstance(top_k, str) and top_k.isdigit():
                top_k = int(top_k)

            normalized.append(
                {
                    "action": action,
                    "section": section,
                    "step": step,
                    "agent": item.get("agent"),
                    "tool": item.get("tool"),
                    "kwargs": kwargs,
                    "patch": patch,
                    "query": item.get("query"),
                    "top_k": top_k,
                    "doc_type": item.get("doc_type"),
                    "reason": item.get("reason") or "",
                }
            )

        return normalized or [{"action": "help", "section": None, "step": None, "reason": ""}]

    def search_memory(self, query: str, top_k: int = 5, doc_type: str | None = None) -> list[dict]:
        return self.memory.query(query, top_k=top_k, doc_type=doc_type)

    def get_evidence_tree(self, from_checkpoint: str | None = None) -> dict:
        if from_checkpoint:
            plan = self.store.load_from_path(from_checkpoint)
        else:
            plan = self.store.load_latest()
        return {
            "run_id": plan.run_id,
            "evidence_nodes": [item.model_dump() for item in plan.evidence_nodes],
            "claim_links": [item.model_dump() for item in plan.claim_links],
        }

    def get_evidence_detail(self, evidence_id: str, from_checkpoint: str | None = None) -> dict | None:
        if from_checkpoint:
            plan = self.store.load_from_path(from_checkpoint)
        else:
            plan = self.store.load_latest()
        for item in plan.evidence_nodes:
            if item.evidence_id == evidence_id:
                return item.model_dump()
        return None

    def rebuild_local_index(self) -> dict:
        paths = self._resolve_local_paths()
        result = self.memory.index_local_paths(paths)
        return {
            **result,
            "local_paths": paths,
            "rebuilt_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_local_index_status(self) -> dict:
        status = self.memory.local_status()
        status["local_paths"] = self._resolve_local_paths()
        return status

    def local_search(self, query: str, top_k: int | None = None) -> list[dict]:
        k = int(top_k) if isinstance(top_k, int) and top_k > 0 else int(self.settings.local_retrieval_topk)
        return self.memory.query_local(
            query,
            top_k=max(1, k),
            min_score=float(self.settings.local_retrieval_min_score or 0.0),
        )

    def list_obs_runs(self, limit: int = 50) -> list[dict]:
        return self.observability.list_runs(limit=limit)

    def get_obs_run(self, run_id: str) -> list[dict]:
        return self.observability.get_run_events(run_id)

    def get_obs_summary(self, window_days: int = 7) -> dict:
        return self.observability.summary(window_days=window_days)

    def _sync_memory(self, plan: ResearchPlan) -> None:
        summary = "\n".join(
            [
                plan.selected_upgraded_idea or plan.idea,
                plan.phenomena_challenges or "",
                plan.problem_modeling or "",
                plan.theoretical_insights or "",
                plan.new_solution or "",
            ]
        ).strip()
        plan_id = f"plan::{uuid.uuid4().hex[:12]}"
        self.memory.upsert(
            doc_id=plan_id,
            doc_type="research_plan",
            text=summary,
            metadata={
                "output_path": plan.markdown_output_path,
                "related_work_count": len(plan.related_work),
                "contribution_count": len(plan.core_contributions),
            },
        )

    def _resolve_local_paths(self) -> list[str]:
        raw = (self.settings.local_paths or "").strip()
        if not raw:
            return []
        return [item.strip() for item in raw.split(",") if item.strip()]

    def _maybe_refresh_local_index(self) -> None:
        if not self.settings.local_retrieval_enabled:
            return
        try:
            paths = self._resolve_local_paths()
            if paths:
                self.memory.index_local_paths(paths)
        except Exception:
            return

    def _inject_project_context(self, plan: ResearchPlan, node: str) -> None:
        contexts = self.project_context.contexts_for_agent(agent=node)
        if not contexts:
            return

        prefs = list(plan.metadata.preferences or [])
        prefs = [item for item in prefs if not str(item).startswith("[ProjectContext-")]

        for ctx in contexts:
            path = ctx.get("path") or "unknown"
            content = str(ctx.get("content") or "").strip()
            if not content:
                continue
            prefs.append(f"[ProjectContext-{node}] {path}\n{content}")

        plan.metadata.preferences = prefs

    def _archive_markdown_history(self, plan: ResearchPlan) -> None:
        if not plan.markdown_output_path:
            return
        try:
            self.history.archive_markdown(
                markdown_path=plan.markdown_output_path,
                title=plan.idea,
            )
        except Exception:
            return

    @staticmethod
    def _auto_assign_agents(path: str, text: str) -> tuple[list[str], str]:
        """Rule-based agent assignment using file extension, path keywords,
        and content keyword frequency.  Zero LLM cost, deterministic.

        Agent roles:
          a1 Critic   — idea assessment, problem analysis, motivation
          a2 Survey   — literature search, related work, paper reading
          a3 Strategist — research positioning, contribution, roadmap
          a4 Formal   — math modelling, proofs, equations, theory
          a5 Forge    — experiment design, code, data, baselines
          a6 Scribe   — writing, outline, markdown drafting
        """
        lower_path = (path or "").lower()
        lower_text = (text or "").lower()[:8000]  # cap scan length
        scores: dict[str, float] = {"a1": 0, "a2": 0, "a3": 0, "a4": 0, "a5": 0, "a6": 0}

        # ---- 1. Extension heuristic (high confidence) ----
        ext_map: dict[str, list[tuple[str, float]]] = {
            ".pdf":   [("a2", 4)],
            ".bib":   [("a2", 5)],
            ".tex":   [("a4", 3), ("a6", 3)],
            ".md":    [("a6", 2), ("a1", 1)],
            ".txt":   [("a1", 1)],
            ".py":    [("a5", 4), ("a4", 1)],
            ".ipynb": [("a5", 4), ("a4", 1)],
            ".r":     [("a5", 3)],
            ".csv":   [("a5", 3)],
            ".tsv":   [("a5", 3)],
            ".json":  [("a5", 2), ("a3", 1)],
            ".yaml":  [("a5", 2)],
            ".yml":   [("a5", 2)],
            ".toml":  [("a5", 2)],
        }
        ext = Path(lower_path).suffix
        for agent, weight in ext_map.get(ext, []):
            scores[agent] += weight

        # ---- 2. Path keyword matching ----
        path_rules: dict[str, list[str]] = {
            "a1": ["idea", "problem", "challenge", "motivation", "critic", "review",
                    "背景", "问题", "痛点", "动机", "评审"],
            "a2": ["paper", "related", "survey", "arxiv", "openreview", "literature",
                    "reference", "citation", "bibliography",
                    "文献", "综述", "相关工作", "参考"],
            "a3": ["strategy", "route", "position", "contribution", "roadmap", "plan",
                    "路线", "定位", "贡献", "策略", "规划"],
            "a4": ["theory", "proof", "equation", "formal", "theorem", "lemma",
                    "math", "derivation", "formula",
                    "建模", "理论", "公式", "证明", "推导"],
            "a5": ["experiment", "dataset", "baseline", "code", "repo", "train",
                    "eval", "benchmark", "result", "model", "config", "script",
                    "实验", "数据集", "仓库", "训练", "评估", "模型", "基线"],
            "a6": ["markdown", "draft", "writing", "outline", "abstract", "readme",
                    "摘要", "写作", "大纲", "草稿"],
        }
        for agent, words in path_rules.items():
            for token in words:
                if token in lower_path:
                    scores[agent] += 3

        # ---- 3. Content keyword frequency (weighted count, capped) ----
        content_rules: dict[str, list[str]] = {
            "a1": ["research gap", "limitation", "unsolved", "open problem",
                    "motivation", "challenge", "novelty", "hypothesis",
                    "研究空白", "局限", "假设", "创新点", "挑战"],
            "a2": ["related work", "prior work", "state of the art", "sota",
                    "literature review", "survey", "arxiv", "et al.",
                    "citation", "bibliography", "reference",
                    "相关工作", "前人工作", "文献综述", "引用"],
            "a3": ["contribution", "positioning", "research question", "objective",
                    "strategy", "roadmap", "milestone", "scope",
                    "贡献", "路线", "研究问题", "定位", "目标"],
            "a4": ["theorem", "proof", "lemma", "equation", "formulation",
                    "loss function", "optimization", "gradient", "convergence",
                    "objective function", "∀", "∃", "\\sum", "\\int",
                    "定理", "证明", "公式", "损失函数", "收敛", "优化"],
            "a5": ["accuracy", "precision", "recall", "f1", "auc", "bleu",
                    "epoch", "batch size", "learning rate", "hyperparameter",
                    "train", "validation", "test set", "ablation",
                    "import torch", "import tensorflow", "sklearn",
                    "实验结果", "超参数", "消融", "准确率", "数据集"],
            "a6": ["abstract", "introduction", "conclusion", "section",
                    "figure", "table", "appendix", "outline",
                    "摘要", "引言", "结论", "章节", "大纲"],
        }
        for agent, phrases in content_rules.items():
            agent_hits = 0
            for phrase in phrases:
                count = lower_text.count(phrase)
                if count > 0:
                    agent_hits += min(count, 5)  # cap per-phrase
            scores[agent] += min(agent_hits * 0.6, 8)  # cap total content bonus

        # ---- 4. Rank and select ----
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        top_score = ranked[0][1]

        if top_score < 2:
            # Very low confidence — assign to all
            assigned = ["a1", "a2", "a3", "a4", "a5", "a6"]
            return assigned, "关键词置信度较低，已分配给全部智能体"

        # Take agents within 40% of top score, minimum score 2
        threshold = max(2.0, top_score * 0.6)
        assigned = [agent for agent, score in ranked if score >= threshold]
        if not assigned:
            assigned = [ranked[0][0]]
        if len(assigned) > 3:
            assigned = [a for a, _ in ranked[:3]]

        top3 = [(a, round(s, 1)) for a, s in ranked[:3]]
        reason = f"规则匹配完成：{top3}"
        return assigned, reason

    def _latest_checkpoint_name(self) -> str | None:
        files = sorted(self.store.base_dir.glob("*.json"))
        if not files:
            return None
        return files[-1].name

    @staticmethod
    def _extract_step(text: str) -> int | None:
        digits = []
        for ch in text:
            if ch.isdigit():
                digits.append(ch)
        if not digits:
            return None
        try:
            value = int("".join(digits))
            return value
        except Exception:
            return None

    @staticmethod
    def _string_value(value) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            text = value.strip()
            return text if text else None
        return str(value)

    @staticmethod
    def _list_of_str(value) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            out = []
            for item in value:
                text = str(item).strip()
                if text:
                    out.append(text)
            return out
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return []
            if text.startswith("["):
                try:
                    loaded = json.loads(text)
                    if isinstance(loaded, list):
                        return [str(x).strip() for x in loaded if str(x).strip()]
                except Exception:
                    pass
            return [line.strip("- ").strip() for line in text.splitlines() if line.strip()]
        text = str(value).strip()
        return [text] if text else []

    @staticmethod
    def _safe_json_loads(raw: str) -> dict:
        return _shared_safe_json_loads(raw)
