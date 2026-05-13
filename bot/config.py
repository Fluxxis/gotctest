"""Centralized configuration loaded from .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    BOT_TOKEN: str = Field(..., description="Telegram bot token")
    ADMIN_IDS: List[int] = Field(default_factory=list)
    COMMISSION_PERCENT: float = 5.0
    GUARANTOR_WALLET: str = "not-configured"

    WEBAPP_URL: str = "https://example.trycloudflare.com"
    WEBAPP_HOST: str = "127.0.0.1"
    WEBAPP_PORT: int = 8080

    DATABASE_URL: str = "sqlite+aiosqlite:///./trustify.db"

    @field_validator("ADMIN_IDS", mode="before")
    @classmethod
    def _parse_admin_ids(cls, v):
        if v is None or v == "":
            return []
        if isinstance(v, str):
            return [int(x.strip()) for x in v.split(",") if x.strip()]
        return [int(x) for x in v]

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.ADMIN_IDS

    @property
    def start_photo_path(self) -> Path:
        return PROJECT_ROOT / "start.png"


@lru_cache
def get_settings() -> Settings:
    return Settings()
