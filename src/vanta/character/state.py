"""Validated, serializable state that may evolve between conversations."""

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    """Return an aware UTC timestamp."""
    return datetime.now(timezone.utc)


class CharacterState(BaseModel):
    """Mutable character state, separate from immutable identity."""

    model_config = ConfigDict(extra="forbid")

    version: int = 1
    updated_at: datetime = Field(default_factory=utc_now)
    current_mood: str = "не определено"
    energy: str = "не определено"
    social_openness: str = "не определено"
    current_focus: str | None = None
    active_interests: list[str] = Field(default_factory=list)
    dormant_interests: list[str] = Field(default_factory=list)
    unfinished_threads: list[str] = Field(default_factory=list)
    recent_self_reflection: str | None = None

    def snapshot(self) -> str:
        """Serialize only the current state for inclusion in a bounded prompt."""
        return self.model_dump_json(exclude_none=True, indent=2)
