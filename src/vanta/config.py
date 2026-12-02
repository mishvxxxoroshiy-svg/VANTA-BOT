"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    telegram_bot_token: SecretStr
    llm_provider: str = "gemini"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    database_url: str = "sqlite+aiosqlite:///./data/vanta.db"
    allowed_telegram_user_ids_raw: str = Field(
        default="",
        validation_alias="ALLOWED_TELEGRAM_USER_IDS",
    )
    proactive_messages_enabled: bool = False
    log_level: str = "INFO"

    @property
    def allowed_telegram_user_ids(self) -> list[int]:
        """Return the optional comma-separated Telegram user allowlist."""
        return [
            int(item.strip())
            for item in self.allowed_telegram_user_ids_raw.split(",")
            if item.strip()
        ]

    @field_validator("llm_provider")
    @classmethod
    def normalize_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"gemini"}:
            raise ValueError("Unsupported LLM_PROVIDER. Currently supported: gemini.")
        return normalized


@lru_cache
def get_settings() -> Settings:
    return Settings()
