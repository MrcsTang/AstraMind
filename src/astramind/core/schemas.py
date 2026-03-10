from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class PerspectiveAnalysis(BaseModel):
    """单个视角对候选方案的分析结果"""

    perspective: str  # "conservative" | "innovative" | "engineering"
    assessment: str = ""
    strengths: list[str] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    theory_alignment_score: float = 0.0
    recommendation: str = "neutral"  # "support" | "neutral" | "oppose"


class SolutionCandidate(BaseModel):
    """A4 生成的候选解决方案（含多视角辩论分析）"""

    name: str
    description: str = ""
    architecture: str = ""
    perspective_analyses: list[PerspectiveAnalysis] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    innovation_score: float = 0.0
    feasibility_score: float = 0.0


class PaperCard(BaseModel):
    title: str
    source: str | None = None
    venue: str | None = None
    year: int | None = None
    url: str | None = None
    code_available: bool = False
    code_url: str | None = None
    problem_setting: str | None = None
    core_method: str | None = None
    experiment_setup: str | None = None
    main_findings: str | None = None
    limitations: list[str] = Field(default_factory=list)
    review_evidence: list[str] = Field(default_factory=list)
    topic_cluster: str | None = None


class RepoRecommendation(BaseModel):
    name: str
    url: str
    stars: int | None = None
    fit_reason: str = ""
    todo_modules: list[str] = Field(default_factory=list)


class SolutionPlan(BaseModel):
    objective: str = ""
    architecture: str = ""
    training_flow: list[str] = Field(default_factory=list)
    inference_flow: list[str] = Field(default_factory=list)
    key_tricks: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class ExperimentDesign(BaseModel):
    tasks: list[str] = Field(default_factory=list)
    datasets: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)
    baselines: list[str] = Field(default_factory=list)
    ablations: list[str] = Field(default_factory=list)
    expected_findings: list[str] = Field(default_factory=list)
    failure_modes: list[str] = Field(default_factory=list)
    repo_recommendations: list[RepoRecommendation] = Field(default_factory=list)
    mvp_plan: SolutionPlan = Field(default_factory=SolutionPlan)
    full_plan: SolutionPlan = Field(default_factory=SolutionPlan)


class Metadata(BaseModel):
    timeline: str | None = None
    compute_budget: str | None = None
    target_venues: list[str] = Field(default_factory=list)
    preferences: list[str] = Field(default_factory=list)
    auto_iterate: bool = False
    max_iterations: int = 0
    iteration_count: int = 0
    iteration_focus: str | None = None


class EvidenceNode(BaseModel):
    evidence_id: str
    source_tool: str
    title: str
    url: str | None = None
    snippet: str | None = None
    quality_score: float | None = None
    retrieved_at: str
    subtopic_query: str | None = None


class ClaimLink(BaseModel):
    claim_id: str
    claim_text: str
    evidence_ids: list[str] = Field(default_factory=list)
    confidence: float = 0.0


class RunEvent(BaseModel):
    run_id: str
    node: str
    stage: str
    ts: str
    latency_ms: int = 0
    token_estimated: int = 0
    cost_estimated_usd: float = 0.0
    tool_calls: int = 0
    tool_failures: int = 0
    quality_flags: list[str] = Field(default_factory=list)


class ResearchPlan(BaseModel):
    run_id: str = Field(default_factory=lambda: f"run_{uuid4().hex[:12]}")
    idea: str
    phenomena_challenges: str | None = None
    upgraded_idea_candidates: list[str] = Field(default_factory=list)
    related_work: list[PaperCard] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    core_contributions: list[str] = Field(default_factory=list)
    problem_modeling: str | None = None
    theoretical_insights: str | None = None
    new_solution: str | None = None
    exp_design: ExperimentDesign = Field(default_factory=ExperimentDesign)
    metadata: Metadata = Field(default_factory=Metadata)

    selected_upgraded_idea: str | None = None
    route_choice: str | None = None  # deprecated — kept for checkpoint compat; use selected_solution
    selected_solution: str | None = None  # 用户从候选方案中选择的方案名
    theoretical_contributions: list[str] = Field(default_factory=list)  # A3 产出的理论贡献
    methodological_contributions: list[str] = Field(default_factory=list)  # A4 产出的方法贡献
    solution_candidates: list[SolutionCandidate] = Field(default_factory=list)  # A4 产出的候选方案
    execution_log: list[dict[str, Any]] = Field(default_factory=list)
    evidence_nodes: list[EvidenceNode] = Field(default_factory=list)
    claim_links: list[ClaimLink] = Field(default_factory=list)
    run_events: list[RunEvent] = Field(default_factory=list)
    markdown_output_path: str | None = None

    def log(self, node: str, message: str, payload: dict[str, Any] | None = None) -> None:
        self.execution_log.append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "node": node,
                "message": message,
                "payload": payload or {},
            }
        )
