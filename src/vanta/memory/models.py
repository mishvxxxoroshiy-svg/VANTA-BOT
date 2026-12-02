"""Evidence-linked episodic memory domain models."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class MemoryKind(StrEnum):
    PROMISE = "promise"
    COMMITMENT = "commitment"
    PLAN = "plan"
    UNFINISHED_TOPIC = "unfinished_topic"
    IMPORTANT_EVENT = "important_event"
    RELATIONSHIP_EVENT = "relationship_event"
    USER_FACT = "user_fact"


class MemoryActor(StrEnum):
    USER = "user"
    VANTA = "vanta"
    SHARED = "shared"


class MemoryConfidence(StrEnum):
    UNKNOWN = "unknown"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"


class MemoryStatus(StrEnum):
    ACTIVE = "active"
    FULFILLED = "fulfilled"
    BROKEN = "broken"
    CANCELLED = "cancelled"
    DISPUTED = "disputed"
    SUPERSEDED = "superseded"


class EpisodicMemory(BaseModel):
    """A durable memory with evidence kept separate from interpretation."""

    model_config = ConfigDict(extra="forbid")

    memory_id: str | None = None
    telegram_user_id: int
    source_message_id: int | None = None
    memory_kind: MemoryKind
    actor: MemoryActor
    event_summary: str = Field(min_length=1, max_length=2_000)
    evidence_text: str = Field(min_length=1, max_length=2_000)
    interpretation: str | None = Field(default=None, max_length=2_000)
    confidence: MemoryConfidence = MemoryConfidence.UNKNOWN
    status: MemoryStatus = MemoryStatus.ACTIVE
    due_at: datetime | None = None
    last_recalled_at: datetime | None = None
    supersedes_memory_id: str | None = None


class MemoryCandidate(BaseModel):
    """A proposed memory extracted from a single conversation turn."""

    model_config = ConfigDict(extra="forbid")

    memory_kind: MemoryKind
    actor: MemoryActor
    event_summary: str = Field(min_length=1, max_length=2_000)
    evidence_text: str = Field(min_length=1, max_length=2_000)
    interpretation: str | None = Field(default=None, max_length=2_000)
    confidence: MemoryConfidence = MemoryConfidence.UNKNOWN
    due_at: datetime | None = None
