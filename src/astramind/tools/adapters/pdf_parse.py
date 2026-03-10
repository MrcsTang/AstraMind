from __future__ import annotations

import io

import httpx
from pypdf import PdfReader

from astramind.tools.base import ToolResult, tool_err, tool_ok


def parse_pdf_url(url: str, max_pages: int = 3) -> ToolResult:
    source = "pdf_parse"
    try:
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            content = resp.content

        reader = PdfReader(io.BytesIO(content))
        pages = []
        for page in reader.pages[:max_pages]:
            text = page.extract_text() or ""
            pages.append(text.strip())

        extracted = "\n".join(pages).strip()
        return tool_ok(source, {"text": extracted[:6000], "pages": min(max_pages, len(reader.pages))})
    except Exception as exc:
        return tool_err(source, exc)
