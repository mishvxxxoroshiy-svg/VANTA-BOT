"""Structured, user-scoped relationship records without numeric scores."""

from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    """Return an aware UTC timestamp."""
    return datetime.now(UTC)


class RelationshipSignal(StrEnum):
    POSITIVE_MOMENT = "positive_moment"
    CONFLICT = "conflict"
    APOLOGY = "apology"
    BOUNDARY = "boundary"
    DISTANCE = "distance"
    RECONNECTION = "reconnection"
    MILESTONE = "milestone"
    OBSERVATION = "observation"


class InterpretationConfidence(StrEnum):
    UNKNOWN = "unknown"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"


class RelationshipEpisode(BaseModel):
    """One event, separating observable details from VANTA's interpretation."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(default_factory=lambda: str(uuid4()))
    occurred_at: datetime = Field(default_factory=utc_now)
    signal: RelationshipSignal
    event_description: str = Field(min_length=1, max_length=2_000)
    observed_user_response: str | None = Field(default=None, max_length=2_000)
    evidence_text: str | None = Field(default=None, max_length=2_000)
    evidence_actor: str | None = Field(default=None, max_length=16)
    source_message_id: int | None = None
    vanta_interpretation: str | None = Field(default=None, max_length=2_000)
    interpretation_confidence: InterpretationConfidence = InterpretationConfidence.UNKNOWN
    unresolved: bool = False
    revision_note: str | None = Field(default=None, max_length=1_000)


class RelationshipProfile(BaseModel):
    """The relationship record for exactly one Telegram user."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = 1
    telegram_user_id: str = Field(min_length=1, max_length=128)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    relationship_summary: str | None = Field(default=None, max_length=4_000)
    communication_observations: list[str] = Field(default_factory=list)
    boundaries: list[str] = Field(default_factory=list)
    episodes: list[RelationshipEpisode] = Field(default_factory=list)

    def snapshot(self) -> str:
        """Serialize the profile for future persistence."""
        return self.model_dump_json(exclude_none=True, indent=2)
