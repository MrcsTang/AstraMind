from pathlib import Path

from astramind.api.service import AstraMindService
from astramind.config.settings import get_settings
from astramind.core.schemas import ResearchPlan
from astramind.llm.openrouter_client import OpenRouterClient
from astramind.tools.mcp_registry import get_mcp_registry


def _reset_caches() -> None:
    get_settings.cache_clear()
    get_mcp_registry.cache_clear()


def test_tower_chat_llm_route_inspect(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy")
    monkeypatch.setenv("TOWER_LLM_ROUTING_ENABLED", "true")
    _reset_caches()

    service = AstraMindService()
    service.wizard_init("test idea")

    def fake_chat_completion(self, **kwargs):
        _ = kwargs
        return '{"action":"inspect","step":null,"section":null,"reason":"查看状态"}'

    monkeypatch.setattr(OpenRouterClient, "chat_completion", fake_chat_completion)

    result = service.tower_chat("帮我查看当前状态")
    assert result["action"] == "inspect"
    assert result["engine"] == "llm"


def test_tower_chat_rule_fallback_accept(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("TOWER_LLM_ROUTING_ENABLED", "true")
    _reset_caches()

    service = AstraMindService()
    service.wizard_init("test idea")

    def fake_accept(step: int, from_checkpoint=None) -> ResearchPlan:
        _ = from_checkpoint
        plan = service.inspect_latest()
        plan.log("Wizard", "accepted_in_test", {"step": step})
        return plan

    monkeypatch.setattr(service, "wizard_accept_step", fake_accept)

    result = service.tower_chat("接受 step 4")
    assert result["action"] == "accept"
    assert result["step"] == 4
    assert result["engine"] == "rule"


def test_leaderboard_tool_registered(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("TOOLS_ENABLED", "true")
    monkeypatch.setenv("TOOL_LEADERBOARD_ENABLED", "false")
    _reset_caches()

    registry = get_mcp_registry()
    result = registry.call("leaderboard_search", query="graph learning", limit=1)

    assert result.ok is False
    assert result.error is not None
    assert "tool disabled" in result.error


def test_tower_chat_llm_compound_actions(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy")
    monkeypatch.setenv("TOWER_LLM_ROUTING_ENABLED", "true")
    _reset_caches()

    service = AstraMindService()
    service.wizard_init("test idea")

    called: list[str] = []

    def fake_chat_completion(self, **kwargs):
        _ = kwargs
        return (
            '{"actions":['
            '{"action":"rerun","section":"theory","step":null},'
            '{"action":"run_step","step":6,"section":null},'
            '{"action":"accept","step":6,"section":null}'
            ']}'
        )

    def fake_rerun(section: str, from_checkpoint=None) -> ResearchPlan:
        _ = from_checkpoint
        called.append(f"rerun:{section}")
        return service.inspect_latest()

    def fake_run(step: int, from_checkpoint=None) -> ResearchPlan:
        _ = from_checkpoint
        called.append(f"run:{step}")
        return service.inspect_latest()

    def fake_accept(step: int, from_checkpoint=None) -> ResearchPlan:
        _ = from_checkpoint
        called.append(f"accept:{step}")
        return service.inspect_latest()

    monkeypatch.setattr(OpenRouterClient, "chat_completion", fake_chat_completion)
    monkeypatch.setattr(service, "rerun", fake_rerun)
    monkeypatch.setattr(service, "wizard_run_step", fake_run)
    monkeypatch.setattr(service, "wizard_accept_step", fake_accept)

    result = service.tower_chat("先重跑理论，再运行 step 6，最后接受 step 6")
    assert result["action"] == "compound"
    assert result["engine"] == "llm"
    assert len(result["results"]) == 3
    assert called == ["rerun:theory", "run:6", "accept:6"]


def test_tower_chat_rule_compound_split(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("TOWER_LLM_ROUTING_ENABLED", "true")
    _reset_caches()

    service = AstraMindService()
    service.wizard_init("test idea")

    called: list[str] = []

    def fake_rerun(section: str, from_checkpoint=None) -> ResearchPlan:
        _ = from_checkpoint
        called.append(f"rerun:{section}")
        return service.inspect_latest()

    def fake_run(step: int, from_checkpoint=None) -> ResearchPlan:
        _ = from_checkpoint
        called.append(f"run:{step}")
        return service.inspect_latest()

    def fake_accept(step: int, from_checkpoint=None) -> ResearchPlan:
        _ = from_checkpoint
        called.append(f"accept:{step}")
        return service.inspect_latest()

    monkeypatch.setattr(service, "rerun", fake_rerun)
    monkeypatch.setattr(service, "wizard_run_step", fake_run)
    monkeypatch.setattr(service, "wizard_accept_step", fake_accept)

    result = service.tower_chat("先重跑理论，然后运行step6，最后接受step6")
    assert result["action"] == "compound"
    assert result["engine"] == "rule"
    assert len(result["results"]) == 3
    assert called == ["rerun:theory", "run:6", "accept:6"]


def test_tower_chat_open_plan_run_agent_and_tool(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy")
    monkeypatch.setenv("TOWER_LLM_ROUTING_ENABLED", "true")
    _reset_caches()

    service = AstraMindService()
    service.wizard_init("test idea")

    def fake_chat_completion(self, **kwargs):
        _ = kwargs
        return (
            '{"actions":['
            '{"action":"run_agent","agent":"a2"},'
            '{"action":"call_tool","tool":"leaderboard_search","kwargs":{"query":"graph learning","limit":1}}'
            ']}'
        )

    def fake_run(step: int, from_checkpoint=None) -> ResearchPlan:
        _ = (step, from_checkpoint)
        return service.inspect_latest()

    monkeypatch.setattr(OpenRouterClient, "chat_completion", fake_chat_completion)
    monkeypatch.setattr(service, "wizard_run_step", fake_run)

    result = service.tower_chat("先运行A2，再查一下leaderboard")
    assert result["action"] == "compound"
    assert result["engine"] == "llm"
    assert len(result["results"]) == 2
    assert result["results"][0]["action"] == "run_agent"
    assert result["results"][1]["action"] == "call_tool"


def test_schema_render_markdown(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("PLAN_OUTPUT_DIR", str(tmp_path / "plans"))
    _reset_caches()

    service = AstraMindService()
    service.wizard_init("test idea")

    rendered = service.render_schema_markdown()
    assert rendered["path"]
