"""Application settings.

Values are read from environment variables (and a local .env in development).
Secrets such as EODHD_API_KEY are read server-side only and never logged or
forwarded to the browser.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Which data world the app runs in. "demo" works with no API key.
    mode: Literal["demo", "live"] = "demo"

    # SQLAlchemy database URL. Docker Compose supplies a PostgreSQL URL.
    # The default here is only a safety fallback for local experiments.
    database_url: str = "postgresql+psycopg://forkfolio:forkfolio@localhost:5432/forkfolio"

    # EODHD market-data key. Optional in demo mode; required for live mode.
    # Never logged, never sent to the frontend.
    eodhd_api_key: str | None = None

    # CORS: which browser origins may call the API during local development.
    frontend_origin: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()
