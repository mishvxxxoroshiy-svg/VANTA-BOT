"""Access checks for incoming Telegram users."""

from collections.abc import Sequence


def is_user_allowed(user_id: int, allowed_user_ids: Sequence[int]) -> bool:
    """Allow everyone when no allowlist is configured; otherwise require an exact ID match."""
    return not allowed_user_ids or user_id in allowed_user_ids


def is_private_chat(chat_type: str) -> bool:
    """Return whether Telegram routes this conversation to one user's private inbox."""
    return chat_type == "private"
