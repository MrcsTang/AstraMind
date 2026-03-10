from __future__ import annotations

import httpx

from astramind.tools.base import ToolResult, tool_err, tool_ok


def search_openreview(query: str, limit: int = 8) -> ToolResult:
    source = "openreview"
    url = "https://api2.openreview.net/notes/search"
    params = {"term": query, "limit": limit}
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            payload = resp.json()

        notes = payload.get("notes", []) if isinstance(payload, dict) else []
        results = []
        for note in notes:
            content = note.get("content", {}) if isinstance(note, dict) else {}
            title = content.get("title")
            if isinstance(title, dict):
                title = title.get("value")
            abstract = content.get("abstract")
            if isinstance(abstract, dict):
                abstract = abstract.get("value")
            venue = content.get("venue")
            if isinstance(venue, dict):
                venue = venue.get("value")
            note_id = note.get("id")
            results.append(
                {
                    "title": title,
                    "summary": abstract or "",
                    "venue": venue or "OpenReview",
                    "url": f"https://openreview.net/forum?id={note_id}" if note_id else None,
                    "year": None,
                }
            )
        return tool_ok(source, results)
    except Exception as exc:
        return tool_err(source, exc)
