from __future__ import annotations

import xml.etree.ElementTree as ET
from urllib.parse import quote_plus

import httpx

from astramind.tools.base import ToolResult, tool_err, tool_ok


def search_arxiv(query: str, max_results: int = 8) -> ToolResult:
    source = "arxiv"
    url = (
        "https://export.arxiv.org/api/query?search_query=all:"
        f"{quote_plus(query)}&start=0&max_results={max_results}"
    )
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()

        root = ET.fromstring(resp.text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = []
        for entry in root.findall("atom:entry", ns):
            title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip().replace("\n", " ")
            summary = (entry.findtext("atom:summary", default="", namespaces=ns) or "").strip().replace("\n", " ")
            published = (entry.findtext("atom:published", default="", namespaces=ns) or "")
            link = ""
            link_node = entry.find("atom:id", ns)
            if link_node is not None and link_node.text:
                link = link_node.text.strip()

            year = None
            if len(published) >= 4 and published[:4].isdigit():
                year = int(published[:4])

            entries.append(
                {
                    "title": title,
                    "summary": summary,
                    "year": year,
                    "url": link,
                    "venue": "arXiv",
                }
            )

        return tool_ok(source, entries)
    except Exception as exc:
        return tool_err(source, exc)
