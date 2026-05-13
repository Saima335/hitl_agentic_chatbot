"""
app/core/config.py
------------------
Centralised application settings loaded from environment variables via
pydantic-settings.  A single `settings` singleton is imported everywhere
else so that configuration is never scattered across the codebase.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── LLM ───────────────────────────────────────────────────────────────
    openai_api_key: str = ""
    model_name: str = "gpt-4o-mini"

    # ── Database ──────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./chatbot.db"

    # ── Security ──────────────────────────────────────────────────────────
    secret_key: str = "change-me-in-production"

    # ── CORS ──────────────────────────────────────────────────────────────
    frontend_url: str = "http://localhost:3000"

    # ── External APIs ─────────────────────────────────────────────────────
    github_token: str = ""
    linkedin_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()