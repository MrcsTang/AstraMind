from langgraph.graph import END

from astramind.core.schemas import ResearchPlan
from astramind.workflow.graph import _infer_iteration_focus, _next_after_a6


def test_infer_iteration_focus() -> None:
    plan = ResearchPlan(idea="x")
    # No problem_modeling → "theory"
    assert _infer_iteration_focus(plan) == "theory"

    plan.problem_modeling = "p"
    plan.theoretical_insights = "t"
    # Has theory but no new_solution → "solution"
    assert _infer_iteration_focus(plan) == "solution"

    plan.new_solution = "n"
    # Has solution but no datasets/baselines → "experiment"
    assert _infer_iteration_focus(plan) == "experiment"

    plan.exp_design.datasets = ["d1"]
    plan.exp_design.baselines = ["b1"]
    # Has datasets/baselines but < 2 contributions → "theory"
    assert _infer_iteration_focus(plan) == "theory"

    plan.core_contributions = ["c1", "c2"]
    # All satisfied → None
    assert _infer_iteration_focus(plan) is None


def test_next_after_a6_auto_iterate() -> None:
    plan = ResearchPlan(idea="x")
    plan.problem_modeling = "p"
    plan.theoretical_insights = "t"
    plan.new_solution = "n"
    plan.exp_design.datasets = ["d1"]
    plan.exp_design.baselines = ["b1"]
    plan.core_contributions = ["c1", "c2"]
    plan.metadata.auto_iterate = True
    plan.metadata.max_iterations = 1
    plan.metadata.iteration_focus = "solution"

    route = _next_after_a6({"plan": plan})
    assert route == "a4"
    assert plan.metadata.iteration_count == 1

    route2 = _next_after_a6({"plan": plan})
    assert route2 == END
