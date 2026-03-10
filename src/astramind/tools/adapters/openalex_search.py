from __future__ import annotations

import httpx

from astramind.tools.base import ToolResult, tool_err, tool_ok


def search_openalex(query: str, per_page: int = 8) -> ToolResult:
    source = "openalex"
    url = "https://api.openalex.org/works"
    params = {"search": query, "per-page": per_page}
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            payload = resp.json()

        results = []
        for item in payload.get("results", []):
            title = item.get("display_name")
            year = item.get("publication_year")
            item_url = item.get("id")
            venue = None
            host = item.get("primary_location", {}).get("source", {})
            if isinstance(host, dict):
                venue = host.get("display_name")
            abstract = ""
            abstract_idx = item.get("abstract_inverted_index")
            if isinstance(abstract_idx, dict) and abstract_idx:
                words = sorted(
                    ((pos, token) for token, positions in abstract_idx.items() for pos in positions),
                    key=lambda x: x[0],
                )
                abstract = " ".join(token for _, token in words[:120])

            results.append(
                {
                    "title": title,
                    "summary": abstract,
                    "year": year,
                    "url": item_url,
                    "venue": venue,
                }
            )

        return tool_ok(source, results)
    except Exception as exc:
        return tool_err(source, exc)
