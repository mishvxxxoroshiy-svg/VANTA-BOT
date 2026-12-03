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
    app_environment: str = Field(default="development", validation_alias="APP_ENV")
    vanta_encryption_keys: SecretStr | None = Field(
        default=None, validation_alias="VANTA_ENCRYPTION_KEYS"
    )
    vanta_active_encryption_key_id: str | None = Field(
        default=None, validation_alias="VANTA_ACTIVE_ENCRYPTION_KEY_ID"
    )
    allowed_telegram_user_ids_raw: str = Field(
        default="",
        validation_alias="ALLOWED_TELEGRAM_USER_IDS",
    )
    proactive_messages_enabled: bool = False
    log_level: str = "INFO"

    @field_validator("telegram_bot_token")
    @classmethod
    def require_telegram_token(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("TELEGRAM_BOT_TOKEN must not be empty.")
        return value

    @field_validator("gemini_api_key", mode="before")
    @classmethod
    def normalize_empty_gemini_key(cls, value):
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        if isinstance(value, SecretStr) and not value.get_secret_value().strip():
            return None
        return value

    @field_validator("allowed_telegram_user_ids_raw")
    @classmethod
    def validate_allowed_user_ids(cls, value: str) -> str:
        items = [item.strip() for item in value.split(",") if item.strip()]
        if any(not item.isdecimal() or int(item) <= 0 for item in items):
            raise ValueError("ALLOWED_TELEGRAM_USER_IDS must contain positive numeric IDs.")
        return ",".join(items)

    @property
    def allowed_telegram_user_ids(self) -> list[int]:
        """Return the optional comma-separated Telegram user allowlist."""
        return [
            int(item.strip())
            for item in self.allowed_telegram_user_ids_raw.split(",")
            if item.strip()
        ]

    @field_validator("app_environment")
    @classmethod
    def normalize_environment(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"development", "test", "production"}:
            raise ValueError("APP_ENV must be development, test, or production.")
        return normalized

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
