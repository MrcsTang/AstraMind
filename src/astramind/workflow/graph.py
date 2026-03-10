from __future__ import annotations

from datetime import datetime, timezone
from time import perf_counter
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from astramind.agents.a1_critic import AstraCriticAgent
from astramind.agents.a2_survey import AstraSurveyAgent
from astramind.agents.a3_theorist import AstraTheoristAgent
from astramind.agents.a4_architect import AstraArchitectAgent
from astramind.agents.a5_forge import AstraForgeAgent
from astramind.agents.a6_scribe import AstraScribeAgent
from astramind.config.settings import get_settings
from astramind.core.observability_store import ObservabilityStore
from astramind.core.schemas import ResearchPlan, RunEvent
from astramind.core.state_store import StateStore


class FlowState(TypedDict):
    plan: ResearchPlan


NODE_ORDER = ["a1", "a2", "a3", "a4", "a5", "a6"]


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text) // 4)


def _plan_summary(plan: ResearchPlan) -> dict:
    return {
        "idea_len": len(plan.idea or ""),
        "selected_idea_len": len(plan.selected_upgraded_idea or ""),
        "phenomena_len": len(plan.phenomena_challenges or ""),
        "related_work_count": len(plan.related_work),
        "limitations_count": len(plan.limitations),
        "contribution_count": len(plan.core_contributions),
        "has_problem_modeling": bool(plan.problem_modeling),
        "has_theoretical_insights": bool(plan.theoretical_insights),
        "has_new_solution": bool(plan.new_solution),
        "repo_recommendation_count": len(plan.exp_design.repo_recommendations),
        "has_output_markdown": bool(plan.markdown_output_path),
    }


def _build_observed_runner(agent, node_name: str, store: StateStore, obs_store: ObservabilityStore):
    def runner(plan: ResearchPlan) -> ResearchPlan:
        settings = get_settings()
        input_summary = _plan_summary(plan)
        before_dump = plan.model_dump_json()
        started_at = perf_counter()
        try:
            updated = agent.run(plan)
            duration_ms = int((perf_counter() - started_at) * 1000)
            output_summary = _plan_summary(updated)
            after_dump = updated.model_dump_json()
            usage = agent.get_last_usage() if hasattr(agent, "get_last_usage") else None
            usage_payload = usage or {
                "estimated_input_tokens": _estimate_tokens(before_dump),
                "estimated_output_tokens": _estimate_tokens(after_dump),
            }
            total_tokens = int(
                usage_payload.get("total_tokens")
                or (
                    int(usage_payload.get("prompt_tokens") or usage_payload.get("estimated_input_tokens") or 0)
                    + int(usage_payload.get("completion_tokens") or usage_payload.get("estimated_output_tokens") or 0)
                )
            )
            est_cost = (max(0, total_tokens) / 1000.0) * float(settings.tool_policy_estimated_usd_per_1k_tokens or 0.0)
            run_event = RunEvent(
                run_id=updated.run_id,
                node=node_name,
                stage="end",
                ts=datetime.now(timezone.utc).isoformat(),
                latency_ms=duration_ms,
                token_estimated=max(0, total_tokens),
                cost_estimated_usd=round(est_cost, 6),
                tool_calls=0,
                tool_failures=0,
                quality_flags=[],
            )
            updated.run_events.append(run_event)
            obs_store.append_event(run_event)

            updated.log(
                "WorkflowObserver",
                f"node_completed:{node_name}",
                {
                    "node": node_name,
                    "agent": getattr(agent, "name", node_name),
                    "duration_ms": duration_ms,
                    "input_summary": input_summary,
                    "output_summary": output_summary,
                    "usage": usage_payload,
                },
            )
            store.save_checkpoint(updated, node_name)
            return updated
        except Exception as exc:
            duration_ms = int((perf_counter() - started_at) * 1000)
            run_event = RunEvent(
                run_id=plan.run_id,
                node=node_name,
                stage="error",
                ts=datetime.now(timezone.utc).isoformat(),
                latency_ms=duration_ms,
                token_estimated=0,
                cost_estimated_usd=0.0,
                tool_calls=0,
                tool_failures=1,
                quality_flags=["node_error"],
            )
            plan.run_events.append(run_event)
            obs_store.append_event(run_event)
            plan.log(
                "WorkflowObserver",
                f"node_failed:{node_name}",
                {
                    "node": node_name,
                    "agent": getattr(agent, "name", node_name),
                    "duration_ms": duration_ms,
                    "input_summary": input_summary,
                    "error": str(exc),
                },
            )
            store.save_checkpoint(plan, f"{node_name}_error")
            raise

    return runner


def _build_node_runners(store: StateStore):
    obs_store = ObservabilityStore()
    a1 = AstraCriticAgent()
    a2 = AstraSurveyAgent()
    a3 = AstraTheoristAgent()
    a4 = AstraArchitectAgent()
    a5 = AstraForgeAgent()
    a6 = AstraScribeAgent()

    return {
        "a1": _build_observed_runner(a1, "a1", store, obs_store),
        "a2": _build_observed_runner(a2, "a2", store, obs_store),
        "a3": _build_observed_runner(a3, "a3", store, obs_store),
        "a4": _build_observed_runner(a4, "a4", store, obs_store),
        "a5": _build_observed_runner(a5, "a5", store, obs_store),
        "a6": _build_observed_runner(a6, "a6", store, obs_store),
    }


def build_graph(start_node: str = "a1"):
    if start_node not in NODE_ORDER:
        raise ValueError(f"Unsupported start node: {start_node}")

    store = StateStore()
    node_runners = _build_node_runners(store)

    graph = StateGraph(FlowState)
    graph.add_node("a1", lambda state: {"plan": node_runners["a1"](state["plan"])})
    graph.add_node("a2", lambda state: {"plan": node_runners["a2"](state["plan"])})
    graph.add_node("a3", lambda state: {"plan": node_runners["a3"](state["plan"])})
    graph.add_node("a4", lambda state: {"plan": node_runners["a4"](state["plan"])})
    graph.add_node("a5", lambda state: {"plan": node_runners["a5"](state["plan"])})
    graph.add_node("a6", lambda state: {"plan": node_runners["a6"](state["plan"])})

    graph.add_edge(START, start_node)

    start_index = NODE_ORDER.index(start_node)
    for index in range(start_index, len(NODE_ORDER) - 1):
        graph.add_edge(NODE_ORDER[index], NODE_ORDER[index + 1])
    graph.add_conditional_edges("a6", _next_after_a6)

    return graph.compile()


def _next_after_a6(state: FlowState):
    plan = state["plan"]
    md = plan.metadata
    if not md.auto_iterate:
        return END

    max_iter = max(0, int(md.max_iterations or 0))
    iter_count = max(0, int(md.iteration_count or 0))
    if max_iter <= 0 or iter_count >= max_iter:
        return END

    focus = (md.iteration_focus or _infer_iteration_focus(plan) or "").strip().lower()
    route_map = {
        "theory": "a3",
        "solution": "a4",
        "experiment": "a5",
    }
    target = route_map.get(focus)
    if target is None:
        return END

    md.iteration_count = iter_count + 1
    plan.log(
        "WorkflowObserver",
        "auto_iterate_reroute",
        {
            "target": target,
            "focus": focus,
            "iteration_count": md.iteration_count,
            "max_iterations": max_iter,
        },
    )
    return target


def _infer_iteration_focus(plan: ResearchPlan) -> str | None:
    if not plan.problem_modeling or not plan.theoretical_insights:
        return "theory"
    if not plan.new_solution:
        return "solution"
    if not plan.exp_design.datasets or not plan.exp_design.baselines:
        return "experiment"
    if len(plan.core_contributions) < 2:
        return "theory"
    return None


def run_full_workflow(plan: ResearchPlan) -> ResearchPlan:
    app = build_graph(start_node="a1")
    result = app.invoke({"plan": plan})
    return result["plan"]


def run_partial_workflow(plan: ResearchPlan, start_node: str) -> ResearchPlan:
    if start_node not in NODE_ORDER:
        raise ValueError(f"Unsupported start node: {start_node}")
    app = build_graph(start_node=start_node)
    result = app.invoke({"plan": plan})
    return result["plan"]


def run_single_node_workflow(plan: ResearchPlan, node: str) -> ResearchPlan:
    if node not in NODE_ORDER:
        raise ValueError(f"Unsupported node: {node}")

    store = StateStore()
    node_runners = _build_node_runners(store)
    return node_runners[node](plan)
