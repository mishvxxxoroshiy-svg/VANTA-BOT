import pytest
from pydantic import ValidationError

from vanta.config import Settings


def test_settings_parse_allowed_user_ids() -> None:
    settings = Settings(
        telegram_bot_token='test-token',
        allowed_telegram_user_ids_raw='123, 456',
    )
    assert settings.allowed_telegram_user_ids == [123, 456]
    assert settings.proactive_messages_enabled is False


def test_settings_empty_allowlist_is_safe() -> None:
    settings = Settings(telegram_bot_token='test-token', allowed_telegram_user_ids_raw='')
    assert settings.allowed_telegram_user_ids == []


def test_settings_reject_unsupported_provider() -> None:
    with pytest.raises(ValidationError):
        Settings(telegram_bot_token='test-token', llm_provider='unknown')