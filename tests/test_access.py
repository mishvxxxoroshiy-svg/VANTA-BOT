from vanta.bot.access import is_user_allowed


def test_empty_allowlist_allows_any_user() -> None:
    assert is_user_allowed(123, []) is True


def test_allowlist_requires_exact_user_id() -> None:
    assert is_user_allowed(123, [123, 456]) is True
    assert is_user_allowed(789, [123, 456]) is False

def test_private_chat_guard_rejects_group_and_channel_chats() -> None:
    from vanta.bot.access import is_private_chat

    assert is_private_chat("private") is True
    assert is_private_chat("group") is False
    assert is_private_chat("supergroup") is False
    assert is_private_chat("channel") is False
