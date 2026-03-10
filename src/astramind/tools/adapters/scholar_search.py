from __future__ import annotations

import httpx

from astramind.config.settings import get_settings
from astramind.tools.base import ToolResult, tool_err, tool_ok


def search_scholar(query: str, limit: int = 8) -> ToolResult:
    source = "scholar"
    settings = get_settings()
    headers = {}
    if settings.semantic_scholar_api_key:
        headers["x-api-key"] = settings.semantic_scholar_api_key

    params = {
        "query": query,
        "limit": limit,
        "fields": "title,year,url,abstract,venue",
    }
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get("https://api.semanticscholar.org/graph/v1/paper/search", params=params, headers=headers)
            resp.raise_for_status()
            payload = resp.json()

        results = []
        for item in payload.get("data", []):
            results.append(
                {
                    "title": item.get("title"),
                    "year": item.get("year"),
                    "url": item.get("url"),
                    "summary": item.get("abstract") or "",
                    "venue": item.get("venue") or "SemanticScholar",
                }
            )
        return tool_ok(source, results)
    except Exception as exc:
        return tool_err(source, exc)
