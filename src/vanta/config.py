"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    telegram_bot_token: SecretStr
    llm_provider: str = "gemini"
    gemini_api_key: SecretStr | None = None
    database_url: str = "sqlite+aiosqlite:///./data/vanta.db"
    allowed_telegram_user_ids: list[int] = []
    proactive_messages_enabled: bool = False
    log_level: str = "INFO"

    @field_validator("allowed_telegram_user_ids", mode="before")
    @classmethod
    def parse_allowed_user_ids(cls, value: object) -> object:
        if isinstance(value, str):
            return [int(item.strip()) for item in value.split(",") if item.strip()]
        return value

    @field_validator("llm_provider")
    @classmethod
    def normalize_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {'gemini'}:
            raise ValueError('Unsupported LLM_PROVIDER. Currently supported: gemini.')
        return normalized


@lru_cache
def get_settings() -> Settings:
    return Settings()