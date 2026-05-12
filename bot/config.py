"""Centralized configuration loaded from environment (.env)."""
from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    BOT_TOKEN: str = Field(..., description="Telegram bot token from BotFather")
    ADMIN_IDS: List[int] = Field(default_factory=list)
    COMMISSION_PERCENT: float = 5.0
    GUARANTOR_WALLET: str = "not-configured"

    WEBAPP_URL: str = "https://example.trycloudflare.com"
    WEBAPP_HOST: str = "127.0.0.1"
    WEBAPP_PORT: int = 8080

    DATABASE_URL: str = "sqlite+aiosqlite:///./otk.db"

    @field_validator("ADMIN_IDS", mode="before")
    @classmethod
    def _parse_admin_ids(cls, v):
        if v is None or v == "":
            return []
        if isinstance(v, str):
            return [int(x.strip()) for x in v.split(",") if x.strip()]
        if isinstance(v, (list, tuple)):
            return [int(x) for x in v]
        return v

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.ADMIN_IDS


@lru_cache
def get_settings() -> Settings:
    return Settings()
