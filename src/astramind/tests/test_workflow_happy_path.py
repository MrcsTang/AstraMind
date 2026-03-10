import json
from pathlib import Path

from astramind.agents.base_agent import BaseAgent
from astramind.config.settings import get_settings
from astramind.tools.mcp_registry import get_mcp_registry
from astramind.workflow.graph import run_full_workflow
from astramind.core.schemas import ResearchPlan


def test_workflow_happy_path(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("TOOLS_ENABLED", "false")
    monkeypatch.setenv("AUTOGEN_ENABLED", "false")
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("PLAN_OUTPUT_DIR", str(tmp_path / "plans"))

    get_settings.cache_clear()
    get_mcp_registry.cache_clear()

    # Total ask_json calls: A1(1) + A2(1) + A3(1) + A4(1 gen + 6 perspectives + 1 finalize) + A5(1) = 12
    # A6 uses client.chat_completion directly, which fails silently → falls back to draft
    responses = iter(
        [
            # === A1: AstraCritic ===
            {
                "phenomena_challenges": "sparse labels in dynamic traffic routing",
                "upgraded_ideas": [
                    "self-supervised graph routing with contrastive pretraining",
                    "few-shot routing with transfer",
                    "physics-guided graph routing",
                ],
                "selection_reason": "balanced novelty and feasibility",
            },
            # === A2: AstraSurvey ===
            {
                "related_work": [
                    {
                        "title": "Dynamic GNN Routing",
                        "source": "arxiv",
                        "venue": "arXiv",
                        "year": 2024,
                        "url": "https://arxiv.org/abs/0000.00001",
                        "limitations": ["limited labels"],
                    }
                ],
                "limitations": ["insufficient adaptation to topology shift"],
            },
            # === A3: AstraTheorist ===
            {
                "problem_modeling": "routing optimization under sparse supervision with dynamic graph signals",
                "theoretical_insights": "contrastive objectives improve representation stability in dynamic graphs",
                "theoretical_contributions": [
                    "sparse-label routing formalization",
                    "contrastive pretraining convergence bound",
                ],
                "sympy_check": None,
            },
            # === A4: AstraArchitect — candidates generation ===
            {
                "solution_candidates": [
                    {
                        "name": "ContrastiveRoutingNet",
                        "description": "GNN with contrastive pretraining and adaptive masking",
                        "architecture": "GNN encoder + contrastive loss + physics-guided decoder",
                        "strengths": ["theoretical grounding", "improved generalization"],
                        "risks": ["complex training pipeline"],
                        "innovation_score": 0.85,
                        "feasibility_score": 0.75,
                    },
                    {
                        "name": "FewShotTransferRouter",
                        "description": "Few-shot routing with meta-learning adaptation",
                        "architecture": "Meta-learner + routing policy network",
                        "strengths": ["fast adaptation"],
                        "risks": ["requires diverse source tasks"],
                        "innovation_score": 0.70,
                        "feasibility_score": 0.80,
                    },
                ],
                "methodological_contributions": [
                    "contrastive training objective for sparse routing",
                    "adaptive masking strategy",
                ],
            },
            # === A4 perspective: Candidate 1 — Conservative ===
            {
                "assessment": "Solid incremental advance with theoretical backing.",
                "strengths": ["well-grounded", "reproducible"],
                "concerns": ["limited novelty in architecture"],
                "theory_alignment_score": 0.85,
                "recommendation": "adopt",
            },
            # === A4 perspective: Candidate 1 — Innovative ===
            {
                "assessment": "Contrastive pretraining is promising but could push further.",
                "strengths": ["high potential", "opens new research directions"],
                "concerns": ["could be bolder in architecture design"],
                "theory_alignment_score": 0.80,
                "recommendation": "revise",
            },
            # === A4 perspective: Candidate 1 — Engineering ===
            {
                "assessment": "Feasible with standard GNN libraries.",
                "strengths": ["reuses existing components", "clear implementation path"],
                "concerns": ["contrastive loss tuning can be tricky"],
                "theory_alignment_score": 0.75,
                "recommendation": "adopt",
            },
            # === A4 perspective: Candidate 2 — Conservative ===
            {
                "assessment": "Incremental with established meta-learning techniques.",
                "strengths": ["solid baseline approach"],
                "concerns": ["limited theoretical novelty"],
                "theory_alignment_score": 0.65,
                "recommendation": "revise",
            },
            # === A4 perspective: Candidate 2 — Innovative ===
            {
                "assessment": "Few-shot transfer is moderately novel.",
                "strengths": ["practical applicability"],
                "concerns": ["not sufficiently differentiated from prior work"],
                "theory_alignment_score": 0.60,
                "recommendation": "revise",
            },
            # === A4 perspective: Candidate 2 — Engineering ===
            {
                "assessment": "Easiest to implement of the two.",
                "strengths": ["clean pipeline", "fast iteration"],
                "concerns": ["dependent on source task quality"],
                "theory_alignment_score": 0.70,
                "recommendation": "adopt",
            },
            # === A4: AstraArchitect — finalize ===
            {
                "new_solution": (
                    "ContrastiveRoutingNet: two-stage training — "
                    "contrastive pretraining on unlabeled dynamic graph data followed by "
                    "supervised fine-tuning with physics-guided constraints."
                ),
            },
            # === A5: AstraForge ===
            {
                "mvp_plan": {
                    "objective": "validate contrastive routing on METR-LA",
                    "architecture": "2-layer GNN with contrastive head",
                    "training_flow": ["pretrain 50 epochs", "finetune 20 epochs"],
                    "inference_flow": ["encode graph state", "predict routing"],
                    "key_tricks": ["temperature scaling", "momentum encoder"],
                    "risks": ["overfitting on small labeled set"],
                },
                "full_plan": {
                    "objective": "full-scale evaluation across multiple cities",
                    "architecture": "scalable GNN with distributed training",
                    "training_flow": ["large-scale pretrain", "multi-city finetune"],
                    "inference_flow": ["batch encode", "online route"],
                    "key_tricks": ["multi-task learning", "curriculum scheduling"],
                    "risks": ["compute cost", "distribution shift across cities"],
                },
                "exp_design": {
                    "tasks": ["dynamic routing"],
                    "datasets": ["METR-LA"],
                    "metrics": ["MAE", "RMSE"],
                    "baselines": ["DCRNN", "STGCN"],
                    "ablations": ["without contrastive loss", "without physics constraint"],
                    "expected_findings": ["better robustness under sparse labels"],
                    "failure_modes": ["distribution shift", "OOD topology"],
                    "repo_recommendations": [
                        {
                            "name": "example/repo",
                            "url": "https://github.com/example/repo",
                            "stars": 100,
                            "fit_reason": "close task setting",
                            "todo_modules": ["trainer", "model"],
                        }
                    ],
                },
            },
        ]
    )

    def fake_ask_json(self: BaseAgent, system_prompt: str, user_prompt: str):
        _ = (system_prompt, user_prompt)
        return next(responses)

    monkeypatch.setattr(BaseAgent, "ask_json", fake_ask_json)

    plan = ResearchPlan(idea="dynamic graph routing with sparse labels")
    # Enable auto-iterate mode so A4 auto-selects the best candidate and calls finalize
    plan.metadata.auto_iterate = True
    plan.metadata.max_iterations = 0  # prevent actual re-iterations after A6

    result = run_full_workflow(plan)

    assert result.selected_solution == "ContrastiveRoutingNet"
    assert result.new_solution is not None
    assert len(result.theoretical_contributions) >= 1
    assert len(result.methodological_contributions) >= 1
    assert len(result.core_contributions) >= 2  # merged from theoretical + methodological
    assert len(result.related_work) >= 1
    assert result.markdown_output_path is not None

    output_path = Path(result.markdown_output_path)
    assert output_path.exists()
    text = output_path.read_text(encoding="utf-8")
    assert "## 7. 实验设计" in text

    observer_logs = [item for item in result.execution_log if item.get("node") == "WorkflowObserver"]
    assert len(observer_logs) == 6
    assert all("duration_ms" in item.get("payload", {}) for item in observer_logs)

    state_dir = tmp_path / "state"
    files = list(state_dir.glob("*.json"))
    assert files
    loaded = json.loads(files[-1].read_text(encoding="utf-8"))
    assert "execution_log" in loaded
