"""Persistence helpers that keep relationship records scoped to one Telegram user."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vanta.infrastructure.database import (
    RelationshipEpisodeRecord,
    RelationshipProfileRecord,
    UserRecord,
)
from vanta.relationships.models import (
    InterpretationConfidence,
    RelationshipEpisode,
    RelationshipProfile,
    RelationshipSignal,
)


async def ensure_user(
    session: AsyncSession,
    telegram_user_id: int,
    *,
    username: str | None = None,
    first_name: str | None = None,
) -> UserRecord:
    """Create or update the minimal Telegram user record."""
    user = await session.get(UserRecord, telegram_user_id)
    if user is None:
        user = UserRecord(
            telegram_user_id=telegram_user_id,
            username=username,
            first_name=first_name,
        )
        session.add(user)
        await session.flush()
    else:
        if username is not None:
            user.username = username
        if first_name is not None:
            user.first_name = first_name
    return user


async def load_relationship_profile(
    session: AsyncSession,
    telegram_user_id: int,
) -> RelationshipProfile | None:
    """Load one user's relationship profile and episodes, never another user's."""
    record = await session.get(RelationshipProfileRecord, telegram_user_id)
    if record is None:
        return None

    episode_records = (
        await session.scalars(
            select(RelationshipEpisodeRecord)
            .where(RelationshipEpisodeRecord.telegram_user_id == telegram_user_id)
            .order_by(RelationshipEpisodeRecord.occurred_at, RelationshipEpisodeRecord.episode_id)
        )
    ).all()

    episodes = [
        RelationshipEpisode(
            episode_id=item.episode_id,
            occurred_at=item.occurred_at,
            signal=RelationshipSignal(item.signal),
            event_description=item.event_description,
            observed_user_response=item.observed_user_response,
            vanta_interpretation=item.vanta_interpretation,
            interpretation_confidence=InterpretationConfidence(
                item.interpretation_confidence
            ),
            unresolved=item.unresolved,
            revision_note=item.revision_note,
        )
        for item in episode_records
    ]
    return RelationshipProfile(
        telegram_user_id=str(telegram_user_id),
        created_at=record.created_at,
        updated_at=record.updated_at,
        relationship_summary=record.relationship_summary,
        communication_observations=record.communication_observations or [],
        boundaries=record.boundaries or [],
        episodes=episodes,
    )


async def save_relationship_profile(
    session: AsyncSession,
    profile: RelationshipProfile,
    *,
    authenticated_telegram_user_id: int,
) -> None:
    """Persist a profile only when its owner matches the authenticated Telegram user."""
    try:
        telegram_user_id = int(profile.telegram_user_id)
    except ValueError as exc:
        raise ValueError("telegram_user_id must be a numeric Telegram user ID") from exc
    if telegram_user_id != authenticated_telegram_user_id:
        raise PermissionError("Cannot save another user's relationship profile.")

    await ensure_user(session, telegram_user_id)
    record = await session.get(RelationshipProfileRecord, telegram_user_id)
    if record is None:
        record = RelationshipProfileRecord(telegram_user_id=telegram_user_id)
        session.add(record)

    record.relationship_summary = profile.relationship_summary
    record.communication_observations = list(profile.communication_observations)
    record.boundaries = list(profile.boundaries)

    for episode in profile.episodes:
        item = await session.get(RelationshipEpisodeRecord, episode.episode_id)
        if item is not None and item.telegram_user_id != telegram_user_id:
            raise PermissionError("Relationship episode belongs to another user.")
        if item is None:
            item = RelationshipEpisodeRecord(
                episode_id=episode.episode_id,
                telegram_user_id=telegram_user_id,
            )
            session.add(item)

        item.signal = episode.signal.value
        item.event_description = episode.event_description
        item.observed_user_response = episode.observed_user_response
        item.vanta_interpretation = episode.vanta_interpretation
        item.interpretation_confidence = episode.interpretation_confidence.value
        item.unresolved = episode.unresolved
        item.revision_note = episode.revision_note
        item.occurred_at = episode.occurred_at

    await session.flush()
