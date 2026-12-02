"""Access checks for incoming Telegram users."""

from collections.abc import Sequence


def is_user_allowed(user_id: int, allowed_user_ids: Sequence[int]) -> bool:
    """Allow everyone when no allowlist is configured; otherwise require an exact ID match."""
    return not allowed_user_ids or user_id in allowed_user_ids