"""Central configuration for AETHER.

All values can be overridden with environment variables prefixed with ``AETHER_``
or by placing a ``.env`` file next to this package. Keeping the gateway settings
here means the model alias / endpoint can be changed without touching code.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AETHER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LiteLLM gateway. The frontend never sees these values.
    llm_gateway_url: str = Field(default="http://localhost:4000")
    llm_model: str = Field(default="aether-qwen")
    llm_api_key: str = Field(default="")
    llm_request_timeout: float = Field(default=180.0, gt=0)
    llm_health_timeout: float = Field(default=12.0, gt=0)
    llm_think: bool = Field(default=False)

    # Compatibility aliases for the simulation engine and existing helper
    # scripts. AETHER now reaches models through LiteLLM, not Ollama directly.
    @property
    def ollama_url(self) -> str:
        return self.llm_gateway_url

    @property
    def ollama_model(self) -> str:
        return self.llm_model

    @property
    def ollama_request_timeout(self) -> float:
        return self.llm_request_timeout

    @property
    def ollama_health_timeout(self) -> float:
        return self.llm_health_timeout

    @property
    def ollama_think(self) -> bool:
        return self.llm_think

    # Simulation tuning
    simulation_start_sol: int = 14
    simulation_start_seconds: int = 6 * 3600 + 42 * 60
    auto_event_interval_ticks: int = 8

    # LangGraph orchestration. Aria plans, agent nodes infer, one validation
    # stage gates every proposal, and only validated decisions are committed.
    orchestration_enabled: bool = True
    orchestration_max_attempts: int = Field(default=2, ge=1, le=4)
    orchestration_max_parallel: int = Field(default=3, ge=1, le=5)

    # Local persistence (SQLite, stdlib only). Relative paths resolve against
    # the backend/ directory. Set AETHER_PERSISTENCE_ENABLED=false to disable.
    persistence_enabled: bool = True
    db_path: str = "data/aether.db"

    # API
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
