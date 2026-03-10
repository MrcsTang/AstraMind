from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def has_all(text: str, patterns: list[str]) -> bool:
    return all(p in text for p in patterns)


def run_checks() -> list[CheckResult]:
    results: list[CheckResult] = []

    service = read_text(SRC / "astramind" / "api" / "service.py")
    graph = read_text(SRC / "astramind" / "workflow" / "graph.py")
    a2 = read_text(SRC / "astramind" / "agents" / "a2_survey.py")
    a5 = read_text(SRC / "astramind" / "agents" / "a5_forge.py")
    a6 = read_text(SRC / "astramind" / "agents" / "a6_scribe.py")
    memory = read_text(SRC / "astramind" / "core" / "vector_memory.py")
    settings = read_text(SRC / "astramind" / "config" / "settings.py")
    registry = read_text(SRC / "astramind" / "tools" / "mcp_registry.py")
    leaderboard_adapter = read_text(SRC / "astramind" / "tools" / "adapters" / "leaderboard_mcp.py")
    web_app = read_text(SRC / "astramind" / "web" / "app.py")
    web_html = read_text(SRC / "astramind" / "web" / "static" / "index.html")
    cli = read_text(SRC / "astramind" / "api" / "cli.py")
    readme = read_text(ROOT / "README.md")
    astramind_md = read_text(ROOT / "AstraMind.md")

    # 1) 控制塔开放动作 + 复合拆解
    ok = has_all(
        service,
        [
            "_normalize_tower_actions",
            '"action": "compound"',
            'if action_name == "run_agent"',
            'if action_name == "call_tool"',
            'if action_name == "render_schema_markdown"',
            "_tower_route_rule_plan",
        ],
    )
    results.append(CheckResult("控制塔复合+开放动作", ok, "service.py 包含复合拆解与开放动作执行器"))

    # 2) leaderboard 工具（当前不部署 mcp，直连 PWC）
    ok = has_all(leaderboard_adapter, ["search_leaderboard", "_from_pwc", "direct-pwc"]) and has_all(
        registry,
        ["name=\"leaderboard_search\"", "name=\"leaderboard_mcp_search\""],
    ) and ("leaderboard_mcp_endpoint" not in settings)
    results.append(CheckResult("Leaderboard 免部署模式", ok, "默认直连 PWC，且无 endpoint 依赖"))

    # 3) A2 双层摘要/聚类/顶会过滤
    ok = has_all(
        a2,
        [
            "TOP_VENUE_HINTS",
            "_topic_cluster",
            "_single_paper_summary",
            "_cluster_and_compare",
            "_is_top_venue",
            "review_evidence",
        ],
    )
    results.append(CheckResult("A2 双层摘要与聚类", ok, "A2 包含主题聚类、顶会过滤与评审证据"))

    # 4) A5 结构化 MVP/Full + related_work repo 优先
    ok = has_all(
        a5,
        [
            "_repos_from_related_work",
            "_normalize_solution_plan",
            '"mvp_plan"',
            '"full_plan"',
            "_default_todo_modules",
        ],
    )
    results.append(CheckResult("A5 结构化方案与仓库优先", ok, "A5 包含 mvp/full 与 related_work repo 优先策略"))

    # 5) A6 schema 渲染 + LLM 润色
    ok = has_all(a6, ["render_research_plan", "_polish_markdown", "a6_scribe_system.md", "a6_scribe_user.md"])
    results.append(CheckResult("A6 渲染与润色", ok, "A6 包含模板渲染+LLM 润色"))

    # 6) 向量记忆 embedding + 回退
    ok = has_all(memory, ["_embed_with_openrouter", "_to_vector(_tokenize(text))", "httpx.Client"]) and (
        "embedding_model" in settings and "EMBEDDING_MODEL" in settings
    )
    results.append(CheckResult("向量库语义检索", ok, "VectorMemory 包含 embedding 与词袋回退"))

    # 7) LangGraph 图内自动回路
    ok = has_all(graph, ["graph.add_conditional_edges(\"a6\"", "_next_after_a6", "auto_iterate", "iteration_count"])
    results.append(CheckResult("图内自动回路", ok, "a6 后存在条件回跳逻辑"))

    # 8) slide 代码已移除（仅文档保留）
    slide_renderer_exists = (SRC / "astramind" / "renderers" / "slide_deck_renderer.py").exists()
    slide_api_in_code = "slides/draft" in web_app or "create_slide_draft" in service or "slides-draft" in cli
    ok = (not slide_renderer_exists) and (not slide_api_in_code)
    results.append(CheckResult("Slide 代码去冗余", ok, "代码路径中不再包含 slide 生成功能"))

    # 9) 文档：AstraMind 的 Web 前端交互章节
    ok = "### 5.4 Web 前端（当前实现）" in astramind_md
    results.append(CheckResult("AstraMind Web 交互文档", ok, "AstraMind.md 已补充 Web 前端交互描述"))

    # 10) 文档：README 对齐描述
    ok = has_all(
        readme,
        [
            "POST /api/render/schema-markdown",
            "paper-slide-deck",
            "P13（图内自动回路）",
        ],
    )
    results.append(CheckResult("README 对齐说明", ok, "README 包含新增能力与后续项说明"))

    # 11) Web 前端仍可执行核心交互（非 slide）
    ok = has_all(web_html, ["btnRenderSchema", "btnTower", "btnRunAll"]) and ("btnSlideDraft" not in web_html)
    results.append(CheckResult("Web 核心交互", ok, "Web 保留核心操作并移除 slide 按钮"))

    return results


def main() -> None:
    results = run_checks()
    passed = sum(1 for r in results if r.ok)
    total = len(results)

    print("AstraMind 对齐验收清单（自动检查）")
    print("=" * 48)
    for idx, r in enumerate(results, start=1):
        status = "PASS" if r.ok else "FAIL"
        print(f"{idx:02d}. [{status}] {r.name} - {r.detail}")
    print("-" * 48)
    print(f"Summary: {passed}/{total} passed")

    failed = [r for r in results if not r.ok]
    if failed:
        print("\nFailed items:")
        for r in failed:
            print(f"- {r.name}")


if __name__ == "__main__":
    main()
