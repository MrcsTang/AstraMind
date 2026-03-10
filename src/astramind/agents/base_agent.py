from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any

from astramind.core.schemas import ResearchPlan
from astramind.core.utils import safe_json_loads
from astramind.llm.model_router import resolve_model
from astramind.llm.openrouter_client import OpenRouterClient


class BaseAgent(ABC):
    name: str
    code: str

    def __init__(self, client: OpenRouterClient | None = None) -> None:
        self.client = client or OpenRouterClient()

    @property
    def model(self) -> str:
        return resolve_model(self.code)

    @abstractmethod
    def run(self, plan: ResearchPlan) -> ResearchPlan:
        raise NotImplementedError

    def ask_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        content = self.client.chat_completion(
            model=self.model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.2,
            response_format={"type": "json_object"},
        )
        return self._safe_json_loads(content)

    def get_last_usage(self) -> dict[str, Any] | None:
        usage = getattr(self.client, "last_usage", None)
        return usage if isinstance(usage, dict) else None

    @staticmethod
    def _safe_json_loads(raw: str) -> dict[str, Any]:
        return safe_json_loads(raw)

    @staticmethod
    def to_text(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value.strip()
        if isinstance(value, list):
            if all(isinstance(item, str) for item in value):
                return "\n".join(f"- {item}" for item in value)
            return json.dumps(value, ensure_ascii=False, indent=2)
        if isinstance(value, dict):
            return json.dumps(value, ensure_ascii=False, indent=2)
        return str(value)
