from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ToolResult(BaseModel):
    ok: bool
    source: str
    data: dict | list | str | None = None
    error: str | None = None


def tool_ok(source: str, data: dict | list | str | None) -> ToolResult:
    return ToolResult(ok=True, source=source, data=data)


def tool_err(source: str, error: Exception | str) -> ToolResult:
    return ToolResult(ok=False, source=source, error=str(error))
