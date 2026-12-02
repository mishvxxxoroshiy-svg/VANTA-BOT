from vanta.bot.handlers import split_telegram_text


def _utf16_units(value: str) -> int:
    return len(value.encode("utf-16-le")) // 2


def test_short_reply_is_returned_unchanged():
    text = "Привет! Как дела?"
    assert split_telegram_text(text) == [text]


def test_long_reply_is_split_without_losing_characters():
    text = ("Это длинный ответ VANTA. " * 250) + "Конец."
    chunks = split_telegram_text(text, limit=300)

    assert len(chunks) > 1
    assert "".join(chunks) == text
    assert all(_utf16_units(chunk) <= 300 for chunk in chunks)


def test_long_emoji_reply_respects_utf16_limit():
    text = "🙂" * 1_000
    chunks = split_telegram_text(text, limit=300)

    assert len(chunks) > 1
    assert "".join(chunks) == text
    assert all(_utf16_units(chunk) <= 300 for chunk in chunks)


def test_empty_reply_produces_no_chunks():
    assert split_telegram_text("") == []


def test_non_positive_limit_is_rejected():
    import pytest

    with pytest.raises(ValueError):
        split_telegram_text("text", limit=0)
