from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable

from astramind.config.settings import get_settings
from astramind.tools.adapters.arxiv_search import search_arxiv
from astramind.tools.adapters.experiment_template import get_experiment_template
from astramind.tools.adapters.github_search import search_github_repos
from astramind.tools.adapters.leaderboard_mcp import search_leaderboard
from astramind.tools.adapters.openalex_search import search_openalex
from astramind.tools.adapters.openreview_search import search_openreview
from astramind.tools.adapters.pdf_parse import parse_pdf_url
from astramind.tools.adapters.repo_introspect import introspect_repo
from astramind.tools.adapters.scholar_search import search_scholar
from astramind.tools.adapters.symbolic_math import simplify_expression
from astramind.tools.base import ToolResult, tool_err


ToolHandler = Callable[..., ToolResult]


@dataclass
class ToolSpec:
    name: str
    enabled: Callable[[], bool]
    handler: ToolHandler


@dataclass
class ToolCall:
    name: str
    kwargs: dict[str, Any] = field(default_factory=dict)


class MCPRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}
        settings = get_settings()
        self._budget_total = max(0, int(settings.tool_policy_budget or 0))
        self._budget_used = 0
        self._token_budget_total = max(0, int(settings.tool_policy_token_budget or 0))
        self._token_budget_used = 0
        self._cost_budget_total = max(0.0, float(settings.tool_policy_cost_budget_usd or 0.0))
        self._cost_budget_used = 0.0
        self._estimated_usd_per_1k_tokens = max(
            0.0,
            float(settings.tool_policy_estimated_usd_per_1k_tokens or 0.0),
        )

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def list_tools(self) -> list[str]:
        return sorted(self._tools.keys())

    def call(self, name: str, **kwargs) -> ToolResult:
        settings = get_settings()
        if not settings.tools_enabled:
            return tool_err(name, "tools disabled by TOOLS_ENABLED=false")

        spec = self._tools.get(name)
        if spec is None:
            return tool_err(name, f"tool not registered: {name}")

        if not spec.enabled():
            return tool_err(name, f"tool disabled: {name}")

        try:
            return spec.handler(**kwargs)
        except Exception as exc:
            return tool_err(name, exc)

    @staticmethod
    def _has_usable_data(result: ToolResult | None) -> bool:
        if result is None or not result.ok:
            return False
        data = result.data
        if data is None:
            return False
        if isinstance(data, list):
            return len(data) > 0
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return len(data.get("items")) > 0
        if isinstance(data, str):
            return bool(data.strip())
        return True

    def _consume_budget(self, units: int = 1) -> bool:
        if self._budget_total <= 0:
            return True
        if self._budget_used + max(1, units) > self._budget_total:
            return False
        self._budget_used += max(1, units)
        return True

    def _estimate_tokens(self, payload: dict[str, Any]) -> int:
        serialized = " ".join(str(v) for v in payload.values())
        return max(1, len(serialized) // 4)

    def _consume_token_and_cost_budget(self, estimated_tokens: int) -> bool:
        tokens = max(1, int(estimated_tokens or 0))
        if self._token_budget_total > 0 and (self._token_budget_used + tokens > self._token_budget_total):
            return False

        estimated_cost = (tokens / 1000.0) * self._estimated_usd_per_1k_tokens
        if self._cost_budget_total > 0 and (self._cost_budget_used + estimated_cost > self._cost_budget_total):
            return False

        self._token_budget_used += tokens
        self._cost_budget_used += estimated_cost
        return True

    def policy_snapshot(self) -> dict[str, Any]:
        remaining = max(0, self._budget_total - self._budget_used)
        token_remaining = max(0, self._token_budget_total - self._token_budget_used)
        cost_remaining = max(0.0, self._cost_budget_total - self._cost_budget_used)
        return {
            "budget_total": self._budget_total,
            "budget_used": self._budget_used,
            "budget_remaining": remaining,
            "token_budget_total": self._token_budget_total,
            "token_budget_used": self._token_budget_used,
            "token_budget_remaining": token_remaining,
            "cost_budget_total_usd": round(self._cost_budget_total, 6),
            "cost_budget_used_usd": round(self._cost_budget_used, 6),
            "cost_budget_remaining_usd": round(cost_remaining, 6),
            "estimated_usd_per_1k_tokens": round(self._estimated_usd_per_1k_tokens, 6),
        }

    def call_with_policy(
        self,
        name: str,
        *,
        kwargs: dict[str, Any] | None = None,
        fallback_calls: list[ToolCall] | None = None,
        retries: int | None = None,
        budget_units: int = 1,
    ) -> ToolResult:
        settings = get_settings()
        max_retries = max(0, int(settings.tool_policy_max_retries if retries is None else retries))

        if not self._consume_budget(units=budget_units):
            return tool_err(name, "tool budget exceeded")

        payload = kwargs or {}
        estimated_tokens = self._estimate_tokens(payload)
        if not self._consume_token_and_cost_budget(estimated_tokens):
            return tool_err(name, "tool token/cost budget exceeded")

        last_result: ToolResult | None = None
        for _ in range(max_retries + 1):
            last_result = self.call(name, **payload)
            if self._has_usable_data(last_result):
                return last_result

        if not settings.tool_policy_enable_fallback:
            return last_result or tool_err(name, "call failed without fallback")

        for fb in fallback_calls or []:
            if not self._consume_budget(units=budget_units):
                return last_result or tool_err(name, "tool budget exceeded during fallback")
            if not self._consume_token_and_cost_budget(self._estimate_tokens(fb.kwargs or {})):
                return last_result or tool_err(name, "tool token/cost budget exceeded during fallback")
            fb_result = self.call(fb.name, **fb.kwargs)
            if self._has_usable_data(fb_result):
                return fb_result
            last_result = fb_result

        return last_result or tool_err(name, "call failed after retries and fallback")

    def call_many(self, calls: list[ToolCall]) -> dict[str, ToolResult]:
        results: dict[str, ToolResult] = {}
        for call in calls:
            results[call.name] = self.call(call.name, **call.kwargs)
        return results

    @staticmethod
    def status_map(results: dict[str, ToolResult]) -> dict[str, bool]:
        return {name: result.ok for name, result in results.items()}

    @staticmethod
    def list_data(result: ToolResult, limit: int | None = None) -> list[dict[str, Any]]:
        if not result.ok:
            return []
        data = result.data
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            data = data.get("items")
        if not isinstance(data, list):
            return []
        items = [item for item in data if isinstance(item, dict)]
        return items[:limit] if isinstance(limit, int) and limit > 0 else items

    @staticmethod
    def merge_list_data(
        results: dict[str, ToolResult],
        tool_names: list[str],
        per_tool_limit: int = 8,
    ) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        for name in tool_names:
            result = results.get(name)
            if result is None:
                continue
            merged.extend(MCPRegistry.list_data(result, limit=per_tool_limit))
        return merged

    @staticmethod
    def build_evidence_brief(
        items: list[dict[str, Any]],
        fields: list[str] | None = None,
        limit: int = 12,
    ) -> list[dict[str, Any]]:
        keep_fields = fields or ["title", "venue", "year", "url"]
        brief: list[dict[str, Any]] = []
        for item in items[:limit]:
            brief.append({field: item.get(field) for field in keep_fields})
        return brief


def _build_registry() -> MCPRegistry:
    settings = get_settings()
    registry = MCPRegistry()

    registry.register(
        ToolSpec(
            name="arxiv_search",
            enabled=lambda: settings.tool_arxiv_enabled,
            handler=search_arxiv,
        )
    )
    registry.register(
        ToolSpec(
            name="openalex_search",
            enabled=lambda: settings.tool_openalex_enabled,
            handler=search_openalex,
        )
    )
    registry.register(
        ToolSpec(
            name="github_search",
            enabled=lambda: settings.tool_github_enabled,
            handler=search_github_repos,
        )
    )
    registry.register(
        ToolSpec(
            name="scholar_search",
            enabled=lambda: settings.tool_scholar_enabled,
            handler=search_scholar,
        )
    )
    registry.register(
        ToolSpec(
            name="openreview_search",
            enabled=lambda: settings.tool_openreview_enabled,
            handler=search_openreview,
        )
    )
    registry.register(
        ToolSpec(
            name="pdf_parse",
            enabled=lambda: settings.tool_pdf_parse_enabled,
            handler=parse_pdf_url,
        )
    )
    registry.register(
        ToolSpec(
            name="repo_introspect",
            enabled=lambda: settings.tool_repo_introspect_enabled,
            handler=introspect_repo,
        )
    )
    registry.register(
        ToolSpec(
            name="experiment_template",
            enabled=lambda: settings.tool_experiment_template_enabled,
            handler=get_experiment_template,
        )
    )
    registry.register(
        ToolSpec(
            name="symbolic_math",
            enabled=lambda: settings.tool_symbolic_math_enabled,
            handler=simplify_expression,
        )
    )
    registry.register(
        ToolSpec(
            name="leaderboard_mcp_search",
            enabled=lambda: settings.tool_leaderboard_enabled,
            handler=search_leaderboard,
        )
    )
    registry.register(
        ToolSpec(
            name="leaderboard_search",
            enabled=lambda: settings.tool_leaderboard_enabled,
            handler=search_leaderboard,
        )
    )
    return registry


@lru_cache(maxsize=1)
def get_mcp_registry() -> MCPRegistry:
    return _build_registry()
