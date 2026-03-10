from __future__ import annotations

import sympy as sp

from astramind.tools.base import ToolResult, tool_err, tool_ok


def simplify_expression(expression: str) -> ToolResult:
    source = "symbolic_math"
    try:
        expr = sp.sympify(expression)
        simplified = sp.simplify(expr)
        return tool_ok(source, {"expression": expression, "simplified": str(simplified)})
    except Exception as exc:
        return tool_err(source, exc)
