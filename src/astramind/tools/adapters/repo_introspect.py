from __future__ import annotations

from urllib.parse import urlparse

import httpx

from astramind.config.settings import get_settings
from astramind.tools.base import ToolResult, tool_err, tool_ok


def _parse_github_repo(repo_url: str) -> tuple[str, str] | None:
    try:
        parsed = urlparse(repo_url)
        if "github.com" not in parsed.netloc:
            return None
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) < 2:
            return None
        return parts[0], parts[1]
    except Exception:
        return None


def introspect_repo(repo_url: str, max_entries: int = 200) -> ToolResult:
    source = "repo_introspect"
    parsed = _parse_github_repo(repo_url)
    if not parsed:
        return tool_err(source, "Only GitHub repository URLs are supported")

    owner, repo = parsed
    settings = get_settings()
    headers = {"Accept": "application/vnd.github+json"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    try:
        with httpx.Client(timeout=20.0) as client:
            repo_resp = client.get(f"https://api.github.com/repos/{owner}/{repo}", headers=headers)
            repo_resp.raise_for_status()
            repo_data = repo_resp.json()

            branch = repo_data.get("default_branch", "main")
            tree_resp = client.get(
                f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}?recursive=1",
                headers=headers,
            )
            tree_resp.raise_for_status()
            tree_data = tree_resp.json()

        entries = tree_data.get("tree", [])
        files = [item.get("path") for item in entries if item.get("type") == "blob"][:max_entries]

        return tool_ok(
            source,
            {
                "name": repo_data.get("full_name"),
                "default_branch": branch,
                "language": repo_data.get("language"),
                "stars": repo_data.get("stargazers_count"),
                "files": files,
            },
        )
    except Exception as exc:
        return tool_err(source, exc)
