from __future__ import annotations

from typing import Any

import httpx

from astramind.tools.base import ToolResult, tool_err, tool_ok


PWC_SEARCH_API = "https://paperswithcode.com/api/v1/search/"


def _normalize_items(items: list[dict[str, Any]], source: str) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for item in items:
        paper = item.get("paper") if isinstance(item.get("paper"), dict) else {}
        benchmark = item.get("benchmark") if isinstance(item.get("benchmark"), dict) else {}
        repo = item.get("repository") if isinstance(item.get("repository"), dict) else {}
        normalized.append(
            {
                "title": item.get("title") or item.get("name") or paper.get("title") or "unknown",
                "task": item.get("task") or benchmark.get("task"),
                "dataset": item.get("dataset") or benchmark.get("dataset"),
                "metric": item.get("metric") or benchmark.get("metric"),
                "score": item.get("score") or benchmark.get("value"),
                "paper_url": item.get("paper_url") or paper.get("url") or item.get("url") or "",
                "code_url": item.get("code_url") or repo.get("url") or "",
                "method": item.get("method"),
                "source": source,
            }
        )
    return normalized


def _from_pwc(query: str, limit: int) -> list[dict[str, Any]]:
    with httpx.Client(timeout=20.0) as client:
        resp = client.get(PWC_SEARCH_API, params={"q": query, "page_size": limit})
        resp.raise_for_status()
        payload = resp.json()

    raw = payload.get("results") if isinstance(payload, dict) else []
    items = [item for item in raw if isinstance(item, dict)]
    return _normalize_items(items[:limit], source="paperswithcode")


def search_leaderboard(query: str, limit: int = 8) -> ToolResult:
    source = "leaderboard_search"
    try:
        items = _from_pwc(query=query, limit=limit)
        return tool_ok(source, {"mode": "direct-pwc", "items": items})
    except Exception as exc:
        return tool_err(source, exc)


def search_leaderboard_mcp(query: str, limit: int = 8) -> ToolResult:
    return search_leaderboard(query=query, limit=limit)
