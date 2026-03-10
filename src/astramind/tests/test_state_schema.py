from astramind.core.schemas import PaperCard, PerspectiveAnalysis, ResearchPlan, SolutionCandidate


def test_research_plan_defaults() -> None:
    plan = ResearchPlan(idea="test idea")
    assert plan.idea == "test idea"
    assert plan.related_work == []
    assert plan.limitations == []
    assert plan.exp_design.repo_recommendations == []
    assert plan.exp_design.mvp_plan.training_flow == []
    assert plan.exp_design.full_plan.training_flow == []
    assert plan.metadata.auto_iterate is False
    assert plan.metadata.max_iterations == 0
    # New fields
    assert plan.theoretical_contributions == []
    assert plan.methodological_contributions == []
    assert plan.solution_candidates == []
    assert plan.selected_solution is None


def test_paper_card_source_field() -> None:
    card = PaperCard(title="A Paper", source="openalex", year=2024)
    assert card.source == "openalex"
    assert card.year == 2024
    assert card.topic_cluster is None


def test_perspective_analysis_defaults() -> None:
    pa = PerspectiveAnalysis(perspective="conservative")
    assert pa.perspective == "conservative"
    assert pa.assessment == ""
    assert pa.strengths == []
    assert pa.concerns == []
    assert pa.theory_alignment_score == 0.0
    assert pa.recommendation == "neutral"


def test_solution_candidate_defaults() -> None:
    sc = SolutionCandidate(name="Method X")
    assert sc.name == "Method X"
    assert sc.description == ""
    assert sc.architecture == ""
    assert sc.perspective_analyses == []
    assert sc.strengths == []
    assert sc.risks == []
    assert sc.innovation_score == 0.0
    assert sc.feasibility_score == 0.0


def test_solution_candidate_with_perspectives() -> None:
    pa = PerspectiveAnalysis(
        perspective="innovative",
        assessment="Very bold",
        strengths=["high novelty"],
        concerns=["risky"],
        theory_alignment_score=0.8,
        recommendation="adopt",
    )
    sc = SolutionCandidate(
        name="Bold Approach",
        description="A novel approach",
        innovation_score=0.9,
        feasibility_score=0.6,
        perspective_analyses=[pa],
    )
    assert len(sc.perspective_analyses) == 1
    assert sc.perspective_analyses[0].recommendation == "adopt"
    assert sc.innovation_score == 0.9
