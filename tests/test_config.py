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


def test_settings_empty_allowlist_remains_empty_for_fail_closed_access() -> None:
    settings = Settings(telegram_bot_token='test-token', allowed_telegram_user_ids_raw='')
    assert settings.allowed_telegram_user_ids == []


def test_settings_reject_unsupported_provider() -> None:
    with pytest.raises(ValidationError):
        Settings(telegram_bot_token='test-token', llm_provider='unknown')


def test_empty_gemini_key_is_treated_as_unconfigured() -> None:
    settings = Settings(
        telegram_bot_token="test-token",
        gemini_api_key="",
    )
    assert settings.gemini_api_key is None


def test_whitespace_gemini_key_is_treated_as_unconfigured() -> None:
    settings = Settings(
        telegram_bot_token="test-token",
        gemini_api_key="   ",
    )
    assert settings.gemini_api_key is None


def test_settings_reject_empty_telegram_token() -> None:
    with pytest.raises(ValidationError):
        Settings(telegram_bot_token="")


def test_settings_reject_non_numeric_allowlist() -> None:
    with pytest.raises(ValidationError):
        Settings(
            telegram_bot_token="test-token",
            allowed_telegram_user_ids_raw="123,not-a-number",
        )
