"""Application settings: each field is read from the environment variable of the same name."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings

# <repo>/api: the directory the service runs from, so defaults never depend on the CWD.
API_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime configuration (environment variables are case-insensitive and override defaults)."""

    database_url: str = "postgresql+asyncpg://eos:eos@localhost:55432/eos"
    app_now: datetime = datetime(2026, 11, 11, 15, 0, tzinfo=UTC)
    app_clock: Literal["anchored", "fixed"] = "anchored"
    session_secret: str = Field(default="dev-only-insecure-session-secret", min_length=16)
    cookie_secure: bool = False
    seed_path: Path = API_DIR / "seed" / "seed.json"

    @field_validator("app_now")
    @classmethod
    def _aware_and_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("app_now must be timezone-aware, e.g. 2026-11-11T15:00:00Z")
        return value.astimezone(UTC)

    @field_validator("seed_path")
    @classmethod
    def _absolute_seed_path(cls, value: Path) -> Path:
        # A relative SEED_PATH is relative to api/, not to whatever the CWD happens to be.
        return value if value.is_absolute() else API_DIR / value


@lru_cache
def get_settings() -> Settings:
    return Settings()
