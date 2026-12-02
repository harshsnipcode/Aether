"""Central configuration for AETHER.

All values can be overridden with environment variables prefixed with ``AETHER_``
or by placing a ``.env`` file next to this package.  Keeping the Ollama settings
here means the model / endpoint can be changed without touching code.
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

    # Local Ollama. The frontend never sees these values.
    ollama_url: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="qwen3.5:4b")
    ollama_request_timeout: float = Field(default=180.0, gt=0)
    ollama_health_timeout: float = Field(default=12.0, gt=0)
    ollama_think: bool = Field(default=False)

    # Simulation tuning
    simulation_start_sol: int = 14
    simulation_start_seconds: int = 6 * 3600 + 42 * 60
    auto_event_interval_ticks: int = 8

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
