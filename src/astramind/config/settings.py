from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openrouter_api_key: str = Field(default="", alias="OPENROUTER_API_KEY")
    openrouter_base_url: str = Field(default="https://openrouter.ai/api/v1", alias="OPENROUTER_BASE_URL")
    openrouter_default_model: str = Field(
        default="qwen/qwen3.5-plus-02-15",
        alias="OPENROUTER_DEFAULT_MODEL",
    )

    a1_model: str | None = Field(default=None, alias="A1_MODEL")
    a2_model: str | None = Field(default=None, alias="A2_MODEL")
    a3_model: str | None = Field(default=None, alias="A3_MODEL")
    a4_model: str | None = Field(default=None, alias="A4_MODEL")
    a5_model: str | None = Field(default=None, alias="A5_MODEL")
    a6_model: str | None = Field(default=None, alias="A6_MODEL")

    autogen_enabled: bool = Field(default=True, alias="AUTOGEN_ENABLED")
    autogen_max_turns: int = Field(default=1, alias="AUTOGEN_MAX_TURNS")

    plan_output_dir: str = Field(default="plans", alias="PLAN_OUTPUT_DIR")
    plan_output_filename: str = Field(default="research_plan.md", alias="PLAN_OUTPUT_FILENAME")
    state_dir: str = Field(default=".astramind/state", alias="STATE_DIR")

    tools_enabled: bool = Field(default=True, alias="TOOLS_ENABLED")
    tool_arxiv_enabled: bool = Field(default=True, alias="TOOL_ARXIV_ENABLED")
    tool_openalex_enabled: bool = Field(default=True, alias="TOOL_OPENALEX_ENABLED")
    tool_github_enabled: bool = Field(default=True, alias="TOOL_GITHUB_ENABLED")
    tool_scholar_enabled: bool = Field(default=True, alias="TOOL_SCHOLAR_ENABLED")
    tool_openreview_enabled: bool = Field(default=True, alias="TOOL_OPENREVIEW_ENABLED")
    tool_pdf_parse_enabled: bool = Field(default=True, alias="TOOL_PDF_PARSE_ENABLED")
    tool_repo_introspect_enabled: bool = Field(default=True, alias="TOOL_REPO_INTROSPECT_ENABLED")
    tool_experiment_template_enabled: bool = Field(default=True, alias="TOOL_EXPERIMENT_TEMPLATE_ENABLED")
    tool_symbolic_math_enabled: bool = Field(default=True, alias="TOOL_SYMBOLIC_MATH_ENABLED")
    tool_leaderboard_enabled: bool = Field(default=True, alias="TOOL_LEADERBOARD_ENABLED")
    tool_policy_max_retries: int = Field(default=1, alias="TOOL_POLICY_MAX_RETRIES")
    tool_policy_budget: int = Field(default=24, alias="TOOL_POLICY_BUDGET")
    tool_policy_enable_fallback: bool = Field(default=True, alias="TOOL_POLICY_ENABLE_FALLBACK")
    tool_policy_token_budget: int = Field(default=36000, alias="TOOL_POLICY_TOKEN_BUDGET")
    tool_policy_cost_budget_usd: float = Field(default=0.6, alias="TOOL_POLICY_COST_BUDGET_USD")
    tool_policy_estimated_usd_per_1k_tokens: float = Field(
        default=0.002,
        alias="TOOL_POLICY_ESTIMATED_USD_PER_1K_TOKENS",
    )

    tower_llm_routing_enabled: bool = Field(default=True, alias="TOWER_LLM_ROUTING_ENABLED")

    semantic_scholar_api_key: str = Field(default="", alias="SEMANTIC_SCHOLAR_API_KEY")
    github_token: str = Field(default="", alias="GITHUB_TOKEN")

    memory_index_path: str = Field(default=".astramind/memory/index.json", alias="MEMORY_INDEX_PATH")
    memory_local_index_path: str = Field(default=".astramind/memory/local_index.json", alias="MEMORY_LOCAL_INDEX_PATH")
    embedding_model: str = Field(default="openai/text-embedding-3-small", alias="EMBEDDING_MODEL")

    local_retrieval_enabled: bool = Field(default=True, alias="LOCAL_RETRIEVAL_ENABLED")
    local_retrieval_min_score: float = Field(default=0.35, alias="LOCAL_RETRIEVAL_MIN_SCORE")
    local_retrieval_topk: int = Field(default=8, alias="LOCAL_RETRIEVAL_TOPK")
    local_paths: str = Field(default="plans,src", alias="LOCAL_PATHS")

    observability_events_path: str = Field(
        default=".astramind/observability/events.jsonl",
        alias="OBSERVABILITY_EVENTS_PATH",
    )

    @property
    def output_path(self) -> Path:
        return Path(self.plan_output_dir) / self.plan_output_filename


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
