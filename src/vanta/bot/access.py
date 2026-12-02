"""Access checks for incoming Telegram users."""

from collections.abc import Sequence


def is_user_allowed(user_id: int, allowed_user_ids: Sequence[int]) -> bool:
    """Fail closed unless the user's ID is explicitly present in the allowlist."""
    return user_id in allowed_user_ids


def is_private_chat(chat_type: str) -> bool:
    """Return whether Telegram routes this conversation to one user's private inbox."""
    return chat_type == "private"
