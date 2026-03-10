from __future__ import annotations

import warnings
from typing import Any

from astramind.config.settings import get_settings
from astramind.core.utils import safe_json_loads


class AutoGenClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.available = False
        self._assistant_cls = None
        self._user_proxy_cls = None

        if not self.settings.autogen_enabled:
            return

        try:
            warnings.filterwarnings(
                "ignore",
                message=r"flaml\.automl is not available.*",
                category=UserWarning,
            )
            from autogen import AssistantAgent, UserProxyAgent

            self._assistant_cls = AssistantAgent
            self._user_proxy_cls = UserProxyAgent
            self.available = True
        except Exception:
            self.available = False

    def ask_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        agent_name: str,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        if not self.settings.openrouter_api_key:
            raise RuntimeError("OPENROUTER_API_KEY is missing.")
        if not self.available:
            raise RuntimeError("pyautogen is not installed or failed to import.")

        llm_config = {
            "config_list": [
                {
                    "model": model,
                    "api_key": self.settings.openrouter_api_key,
                    "base_url": self.settings.openrouter_base_url,
                    "api_type": "openai",
                    "price": [0, 0],
                }
            ],
            "temperature": temperature,
            "timeout": 60,
        }

        assistant = self._assistant_cls(
            name=agent_name,
            system_message=system_prompt,
            llm_config=llm_config,
        )
        user_proxy = self._user_proxy_cls(
            name="AstraMindUser",
            human_input_mode="NEVER",
            code_execution_config=False,
            llm_config=False,
        )

        chat_result = user_proxy.initiate_chat(
            assistant,
            message=user_prompt,
            max_turns=max(1, int(self.settings.autogen_max_turns)),
            silent=True,
        )

        return self._extract_json_payload(chat_result, assistant_name=agent_name)

    @staticmethod
    def _extract_json_payload(chat_result: Any, assistant_name: str) -> dict[str, Any]:
        history = getattr(chat_result, "chat_history", None)
        candidates: list[str] = []

        if isinstance(history, list):
            for item in reversed(history):
                if not isinstance(item, dict):
                    continue
                content = item.get("content", "")
                role = str(item.get("role", "")).lower()
                name = str(item.get("name", ""))
                if role == "assistant" or name == assistant_name:
                    text = AutoGenClient._normalize_content(content)
                    if text:
                        candidates.append(text)

        summary = getattr(chat_result, "summary", None)
        if isinstance(summary, str) and summary.strip():
            candidates.append(summary)

        last_error: Exception | None = None
        for text in candidates:
            try:
                return AutoGenClient._safe_json_loads(text)
            except Exception as exc:
                last_error = exc
                continue

        if last_error is not None:
            raise RuntimeError(f"AutoGen returned non-JSON assistant content: {last_error}")
        raise RuntimeError("AutoGen returned no assistant content.")

    @staticmethod
    def _normalize_content(content: Any) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            chunks: list[str] = []
            for item in content:
                if isinstance(item, dict):
                    text = item.get("text")
                    if isinstance(text, str) and text.strip():
                        chunks.append(text)
                elif isinstance(item, str) and item.strip():
                    chunks.append(item)
            return "\n".join(chunks)
        return str(content)

    @staticmethod
    def _safe_json_loads(raw: str) -> dict[str, Any]:
        return safe_json_loads(raw)
