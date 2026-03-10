"""Shared utility functions for the AstraMind package."""

from __future__ import annotations

import json
import re
from typing import Any


def safe_json_loads(raw: str) -> dict[str, Any]:
    """Parse a JSON string, tolerating leading/trailing non-JSON text.

    Attempts ``json.loads`` first.  On failure, extracts the outermost
    ``{ ... }`` substring and retries.
    """
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        left = raw.find("{")
        right = raw.rfind("}")
        if left >= 0 and right > left:
            return json.loads(raw[left : right + 1])
        raise


def safe_format(template: str, **kwargs: Any) -> str:
    """Format *template* with *kwargs* without crashing on stray ``{``/``}``.

    Standard ``str.format()`` raises ``KeyError`` when the template contains
    literal braces (common in JSON examples and math formulas).  This helper
    escapes unrecognised placeholders before formatting.
    """
    # Identify known placeholder names and escape everything else.
    known_keys = set(kwargs.keys())
    # Match {word} patterns
    def _replacer(m: re.Match) -> str:
        name = m.group(1)
        if name in known_keys:
            return m.group(0)  # keep known placeholder
        return "{{" + name + "}}"  # escape unknown

    escaped = re.sub(r"\{(\w+)\}", _replacer, template)
    # Also escape lone braces that aren't part of a placeholder
    # (e.g. "{\n" or "}," in JSON examples)
    try:
        return escaped.format(**kwargs)
    except (KeyError, IndexError, ValueError):
        # Last resort — just do plain replacement
        result = template
        for key, value in kwargs.items():
            result = result.replace("{" + key + "}", str(value))
        return result
