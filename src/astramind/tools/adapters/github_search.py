from __future__ import annotations

import httpx

from astramind.config.settings import get_settings
from astramind.tools.base import ToolResult, tool_err, tool_ok


GITHUB_API = "https://api.github.com/search/repositories"


def search_github_repos(query: str, per_page: int = 8) -> ToolResult:
    source = "github"
    params = {
        "q": query,
        "sort": "stars",
        "order": "desc",
        "per_page": per_page,
    }
    headers = {"Accept": "application/vnd.github+json"}
    token = get_settings().github_token
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(GITHUB_API, params=params, headers=headers)
            resp.raise_for_status()
            payload = resp.json()

        items = []
        for repo in payload.get("items", []):
            items.append(
                {
                    "name": repo.get("full_name") or repo.get("name") or "unknown",
                    "url": repo.get("html_url") or "",
                    "stars": repo.get("stargazers_count"),
                    "description": repo.get("description") or "",
                    "language": repo.get("language") or "",
                }
            )
        return tool_ok(source, items)
    except Exception as exc:
        return tool_err(source, exc)
