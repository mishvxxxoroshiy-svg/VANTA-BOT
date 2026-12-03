"""User-scoped persistence repositories for conversations and relationships."""

from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value

from vanta.character.state import CharacterState
from vanta.infrastructure.database import (
    CharacterContributionRecord,
    CharacterDevelopmentEventRecord,
    CharacterStateRecord,
    ConversationRecord,
    MessageRecord,
    RelationshipEpisodeRecord,
    RelationshipProfileRecord,
    UserRecord,
    utc_now,
)
from vanta.relationships.models import (
    InterpretationConfidence,
    RelationshipEpisode,
    RelationshipProfile,
    RelationshipSignal,
)
from vanta.security.private_fields import (
    message_ciphertext,
    reveal_message,
    reveal_private_text,
    seal_private_text,
)


async def delete_user_data(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
) -> bool:
    """Erase one user's private archive, memories, relationships, vectors, and consent."""
    user = await session.get(UserRecord, authenticated_telegram_user_id)
    if user is None:
        return False
    await session.delete(user)
    await session.flush()
    return True


def _user_profile_context(owner_id: int, field: str) -> str:
    return f"user_profile:{owner_id}:{field}"


async def ensure_user(
    session: AsyncSession,
    telegram_user_id: int,
    *,
    username: str | None = None,
    first_name: str | None = None,
) -> UserRecord:
    """Create/update account metadata encrypted at rest when a keyring is configured."""
    user = await session.get(UserRecord, telegram_user_id)
    if user is None:
        user = UserRecord(
            telegram_user_id=telegram_user_id,
            username=(
                seal_private_text(
                    session, username,
                    context=_user_profile_context(telegram_user_id, "username"),
                ) if username is not None else None
            ),
            first_name=(
                seal_private_text(
                    session, first_name,
                    context=_user_profile_context(telegram_user_id, "first_name"),
                ) if first_name is not None else None
            ),
        )
        session.add(user)
        await session.flush()
        # Keep plaintext available to this request without marking it for persistence.
        if username is not None:
            set_committed_value(user, "username", username)
        if first_name is not None:
            set_committed_value(user, "first_name", first_name)
        return user

    # Existing ciphertext is decoded only in memory. set_committed_value prevents
    # SQLAlchemy from accidentally writing the plaintext back on a later flush.
    for field in ("username", "first_name"):
        stored = getattr(user, field)
        if stored is not None:
            plaintext = reveal_private_text(
                session, stored,
                context=_user_profile_context(telegram_user_id, field),
            )
            if plaintext != stored:
                set_committed_value(user, field, plaintext)

    if username is not None:
        setattr(
            user,
            "username",
            seal_private_text(
                session, username,
                context=_user_profile_context(telegram_user_id, "username"),
            ),
        )
    if first_name is not None:
        setattr(
            user,
            "first_name",
            seal_private_text(
                session, first_name,
                context=_user_profile_context(telegram_user_id, "first_name"),
            ),
        )
    if username is not None or first_name is not None:
        await session.flush()
        if username is not None:
            set_committed_value(user, "username", username)
        if first_name is not None:
            set_committed_value(user, "first_name", first_name)
    return user


async def get_or_create_conversation(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    telegram_chat_id: int,
    chat_type: str,
) -> ConversationRecord:
    """Return a conversation scoped to both the authenticated user and Telegram chat."""
    await ensure_user(session, authenticated_telegram_user_id)
    record = await session.scalar(
        select(ConversationRecord).where(
            ConversationRecord.telegram_user_id == authenticated_telegram_user_id,
            ConversationRecord.telegram_chat_id == telegram_chat_id,
        )
    )
    if record is None:
        record = ConversationRecord(
            telegram_user_id=authenticated_telegram_user_id,
            telegram_chat_id=telegram_chat_id,
            chat_type=chat_type,
        )
        session.add(record)
        await session.flush()
    else:
        record.chat_type = chat_type
    return record


async def append_message(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    conversation_id: int,
    role: str,
    content: str,
    telegram_message_id: int | None = None,
    reply_to_message_id: int | None = None,
) -> MessageRecord:
    """Append a message only after verifying that its conversation belongs to the caller."""
    if role not in {"user", "assistant"}:
        raise ValueError("Message role must be 'user' or 'assistant'.")
    if not content.strip():
        raise ValueError("Message content must not be empty.")

    conversation = await session.scalar(
        select(ConversationRecord).where(
            ConversationRecord.id == conversation_id,
            ConversationRecord.telegram_user_id == authenticated_telegram_user_id,
        )
    )
    if conversation is None:
        raise PermissionError("Conversation does not belong to the authenticated user.")

    if reply_to_message_id is not None:
        if role != "assistant":
            raise ValueError("Only assistant messages can reference a reply target.")
        source = await session.scalar(
            select(MessageRecord).where(
                MessageRecord.id == reply_to_message_id,
                MessageRecord.conversation_id == conversation_id,
                MessageRecord.role == "user",
            )
        )
        if source is None:
            raise PermissionError("Reply target must be a user message in this conversation.")

    if telegram_message_id is not None:
        existing = await session.scalar(
            select(MessageRecord).where(
                MessageRecord.conversation_id == conversation_id,
                MessageRecord.telegram_message_id == telegram_message_id,
            )
        )
        if existing is not None:
            if (
                existing.role != role
                or reveal_message(
                    session, existing, owner_id=authenticated_telegram_user_id
                ).content != content
                or existing.reply_to_message_id != reply_to_message_id
            ):
                raise ValueError("Telegram message ID already exists with different content.")
            return existing

    context_id = str(uuid4())
    record = MessageRecord(
        conversation_id=conversation_id,
        telegram_message_id=telegram_message_id,
        encryption_context_id=context_id,
        reply_to_message_id=reply_to_message_id,
        role=role,
        content=message_ciphertext(
            session,
            owner_id=authenticated_telegram_user_id,
            conversation_id=conversation_id,
            role=role,
            context_id=context_id,
            content=content,
        ),
    )
    session.add(record)
    await session.flush()
    # Return plaintext to the current handler without marking it as a DB modification.
    from sqlalchemy.orm.attributes import set_committed_value

    set_committed_value(record, "content", content)
    return record


async def load_message_by_telegram_id(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    telegram_chat_id: int,
    telegram_message_id: int,
) -> MessageRecord | None:
    """Find one previously persisted Telegram update inside its owner's chat."""
    record = await session.scalar(
        select(MessageRecord)
        .join(
            ConversationRecord,
            MessageRecord.conversation_id == ConversationRecord.id,
        )
        .where(
            ConversationRecord.telegram_user_id == authenticated_telegram_user_id,
            ConversationRecord.telegram_chat_id == telegram_chat_id,
            MessageRecord.telegram_message_id == telegram_message_id,
        )
    )
    return (
        reveal_message(session, record, owner_id=authenticated_telegram_user_id)
        if record is not None
        else None
    )


async def has_assistant_reply_after_message(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    message_id: int,
) -> bool:
    """Check whether this exact incoming update has a persisted assistant reply."""
    source = await session.scalar(
        select(MessageRecord)
        .join(
            ConversationRecord,
            MessageRecord.conversation_id == ConversationRecord.id,
        )
        .where(
            MessageRecord.id == message_id,
            ConversationRecord.telegram_user_id == authenticated_telegram_user_id,
        )
    )
    if source is None:
        raise LookupError("Incoming message not found for this user.")
    reply_id = await session.scalar(
        select(MessageRecord.id)
        .where(
            MessageRecord.conversation_id == source.conversation_id,
            MessageRecord.role == "assistant",
            MessageRecord.reply_to_message_id == source.id,
        )
        .limit(1)
    )
    return reply_id is not None


async def load_recent_messages(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    telegram_chat_id: int,
    limit: int = 12,
) -> list[MessageRecord]:
    """Load chronological history for exactly one user in exactly one Telegram chat."""
    if limit < 1:
        return []
    records = (
        await session.scalars(
            select(MessageRecord)
            .join(
                ConversationRecord,
                MessageRecord.conversation_id == ConversationRecord.id,
            )
            .where(
                ConversationRecord.telegram_user_id == authenticated_telegram_user_id,
                ConversationRecord.telegram_chat_id == telegram_chat_id,
            )
            .order_by(MessageRecord.id.desc())
            .limit(limit)
        )
    ).all()
    decoded = [
        reveal_message(session, record, owner_id=authenticated_telegram_user_id)
        for record in records
    ]
    return list(reversed(decoded))



async def search_user_messages(
    session: AsyncSession,
    *,
    authenticated_telegram_user_id: int,
    terms: list[str],
    limit: int = 8,
) -> list[MessageRecord]:
    """Search the user's complete archive across chats without crossing user boundaries."""
    if limit < 1:
        return []
    clean_terms = [term.strip() for term in terms if term.strip()]
    if not clean_terms:
        return []

    records = await session.scalars(
        select(MessageRecord)
        .join(
            ConversationRecord,
            MessageRecord.conversation_id == ConversationRecord.id,
        )
        .where(ConversationRecord.telegram_user_id == authenticated_telegram_user_id)
        .order_by(MessageRecord.id.desc())
        .limit(5_000)
    )
    matches = []
    for record in records.all():
        decoded = reveal_message(
            session, record, owner_id=authenticated_telegram_user_id
        )
        if any(term.casefold() in decoded.content.casefold() for term in clean_terms):
            matches.append(decoded)
            if len(matches) >= limit:
                break
    return list(reversed(matches))


def _relationship_context(owner_id: int, record_id: str, field: str) -> str:
    return f"relationship:{owner_id}:{record_id}:{field}"


def _encode_relationship_list(
    session: AsyncSession, *, owner_id: int, record_id: str, field: str, values: list[str]
) -> list[str]:
    return [
        seal_private_text(
            session,
            value,
            context=_relationship_context(owner_id, record_id, f"{field}:{index}"),
        )
        for index, value in enumerate(values)
    ]


def _decode_relationship_list(
    session: AsyncSession, *, owner_id: int, record_id: str, field: str, values: list[str]
) -> list[str]:
    return [
        reveal_private_text(
            session,
            value,
            context=_relationship_context(owner_id, record_id, f"{field}:{index}"),
        )
        for index, value in enumerate(values or [])
    ]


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

    relationship_summary = reveal_private_text(
        session,
        record.relationship_summary,
        context=_relationship_context(telegram_user_id, "profile", "relationship_summary"),
    ) if record.relationship_summary is not None else None
    communication_observations = _decode_relationship_list(
        session,
        owner_id=telegram_user_id,
        record_id="profile",
        field="communication_observations",
        values=record.communication_observations or [],
    )
    boundaries = _decode_relationship_list(
        session,
        owner_id=telegram_user_id,
        record_id="profile",
        field="boundaries",
        values=record.boundaries or [],
    )
    if relationship_summary != record.relationship_summary:
        set_committed_value(record, "relationship_summary", relationship_summary)
    if communication_observations != record.communication_observations:
        set_committed_value(record, "communication_observations", communication_observations)
    if boundaries != record.boundaries:
        set_committed_value(record, "boundaries", boundaries)

    episodes = []
    for item in episode_records:
        decoded = {}
        for field in (
            "event_description",
            "observed_user_response",
            "evidence_text",
            "vanta_interpretation",
            "revision_note",
        ):
            value = getattr(item, field)
            decoded[field] = (
                reveal_private_text(
                    session,
                    value,
                    context=_relationship_context(telegram_user_id, item.episode_id, field),
                )
                if value is not None
                else None
            )
            if decoded[field] != value:
                set_committed_value(item, field, decoded[field])
        episodes.append(
            RelationshipEpisode(
                episode_id=item.episode_id,
                occurred_at=item.occurred_at,
                signal=RelationshipSignal(item.signal),
                event_description=decoded["event_description"],
                observed_user_response=decoded["observed_user_response"],
                evidence_text=decoded["evidence_text"],
                evidence_actor=item.evidence_actor,
                source_message_id=item.source_message_id,
                vanta_interpretation=decoded["vanta_interpretation"],
                interpretation_confidence=InterpretationConfidence(
                    item.interpretation_confidence
                ),
                unresolved=item.unresolved,
                revision_note=decoded["revision_note"],
            )
        )
    return RelationshipProfile(
        telegram_user_id=str(telegram_user_id),
        created_at=record.created_at,
        updated_at=record.updated_at,
        relationship_summary=relationship_summary,
        communication_observations=communication_observations,
        boundaries=boundaries,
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

    record.relationship_summary = (
        seal_private_text(
            session,
            profile.relationship_summary,
            context=_relationship_context(telegram_user_id, "profile", "relationship_summary"),
        )
        if profile.relationship_summary is not None
        else None
    )
    record.communication_observations = _encode_relationship_list(
        session,
        owner_id=telegram_user_id,
        record_id="profile",
        field="communication_observations",
        values=list(profile.communication_observations),
    )
    record.boundaries = _encode_relationship_list(
        session,
        owner_id=telegram_user_id,
        record_id="profile",
        field="boundaries",
        values=list(profile.boundaries),
    )

    for episode in profile.episodes:
        if episode.evidence_text is not None:
            if episode.source_message_id is None or episode.evidence_actor not in {"user", "vanta"}:
                raise ValueError("Relationship evidence requires a source message and actor.")
            source = await session.scalar(
                select(MessageRecord)
                .join(
                    ConversationRecord,
                    MessageRecord.conversation_id == ConversationRecord.id,
                )
                .where(
                    MessageRecord.id == episode.source_message_id,
                    ConversationRecord.telegram_user_id == authenticated_telegram_user_id,
                )
            )
            expected_role = "user" if episode.evidence_actor == "user" else "assistant"
            if source is None or source.role != expected_role:
                raise PermissionError("Relationship evidence source does not belong to this user.")
            source = reveal_message(
                session, source, owner_id=authenticated_telegram_user_id
            )
            if episode.evidence_text not in source.content:
                raise ValueError("Relationship evidence must be verbatim source-message text.")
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
        item.event_description = seal_private_text(
            session,
            episode.event_description,
            context=_relationship_context(telegram_user_id, episode.episode_id, "event_description"),
        )
        item.observed_user_response = (
            seal_private_text(
                session,
                episode.observed_user_response,
                context=_relationship_context(telegram_user_id, episode.episode_id, "observed_user_response"),
            )
            if episode.observed_user_response is not None
            else None
        )
        item.evidence_text = (
            seal_private_text(
                session,
                episode.evidence_text,
                context=_relationship_context(telegram_user_id, episode.episode_id, "evidence_text"),
            )
            if episode.evidence_text is not None
            else None
        )
        item.evidence_actor = episode.evidence_actor
        item.source_message_id = episode.source_message_id
        item.vanta_interpretation = (
            seal_private_text(
                session,
                episode.vanta_interpretation,
                context=_relationship_context(telegram_user_id, episode.episode_id, "vanta_interpretation"),
            )
            if episode.vanta_interpretation is not None
            else None
        )
        item.interpretation_confidence = episode.interpretation_confidence.value
        item.unresolved = episode.unresolved
        item.revision_note = (
            seal_private_text(
                session,
                episode.revision_note,
                context=_relationship_context(telegram_user_id, episode.episode_id, "revision_note"),
            )
            if episode.revision_note is not None
            else None
        )
        item.occurred_at = episode.occurred_at

    await session.flush()



async def load_character_state(session: AsyncSession) -> CharacterState:
    """Load VANTA's one shared character state, independent of user relationships."""
    record = await session.get(CharacterStateRecord, "global")
    if record is None:
        return CharacterState(version=0)
    payload = dict(record.payload or {})
    payload["version"] = record.version
    return CharacterState.model_validate(payload)


async def save_character_state(
    session: AsyncSession,
    state: CharacterState,
    *,
    expected_version: int | None,
) -> CharacterState:
    """Save the shared state with an atomic optimistic version check."""
    record = await session.get(CharacterStateRecord, "global")
    next_version = 1 if record is None else record.version + 1
    if record is None:
        if expected_version not in (None, 0):
            raise RuntimeError("Global character state changed; reload before saving.")
    elif expected_version != record.version:
        raise RuntimeError("Global character state changed; reload before saving.")

    saved_state = state.model_copy(
        update={"version": next_version, "updated_at": utc_now()}
    )
    payload = saved_state.model_dump(mode="json", exclude={"version"})

    if record is None:
        session.add(
            CharacterStateRecord(
                state_key="global",
                version=next_version,
                payload=payload,
            )
        )
    else:
        result = await session.execute(
            update(CharacterStateRecord)
            .where(
                CharacterStateRecord.state_key == "global",
                CharacterStateRecord.version == expected_version,
            )
            .values(
                version=next_version,
                payload=payload,
                updated_at=saved_state.updated_at,
            )
        )
        if result.rowcount != 1:
            raise RuntimeError("Global character state changed; reload before saving.")

    await session.flush()
    return saved_state



async def set_character_contribution(
    session: AsyncSession,
    *,
    telegram_user_id: int,
    enabled: bool,
) -> None:
    """Set explicit opt-in for generalized contribution to VANTA's shared growth."""
    await ensure_user(session, telegram_user_id)
    record = await session.get(CharacterContributionRecord, telegram_user_id)
    if record is None:
        record = CharacterContributionRecord(
            telegram_user_id=telegram_user_id,
            enabled=enabled,
        )
        session.add(record)
    else:
        record.enabled = enabled
    await session.flush()


async def character_contribution_enabled(
    session: AsyncSession,
    *,
    telegram_user_id: int,
) -> bool:
    """Return whether this user explicitly opted into shared character development."""
    record = await session.get(CharacterContributionRecord, telegram_user_id)
    return bool(record and record.enabled)


async def append_character_development_event(
    session: AsyncSession,
    *,
    decision: str,
    summary: str,
    state_version: int,
) -> CharacterDevelopmentEventRecord:
    """Append a sanitized VANTA-owned development decision to the global audit log."""
    if not summary.strip():
        raise ValueError("Development event summary must not be empty.")
    record = CharacterDevelopmentEventRecord(
        decision=decision,
        summary=summary[:500],
        state_version=state_version,
    )
    session.add(record)
    await session.flush()
    return record



async def load_character_development_history(
    session: AsyncSession,
    *,
    limit: int = 8,
) -> list[CharacterDevelopmentEventRecord]:
    """Load recent global development decisions for VANTA's own continuity."""
    if limit < 1:
        return []
    records = await session.scalars(
        select(CharacterDevelopmentEventRecord)
        .order_by(
            CharacterDevelopmentEventRecord.created_at.desc(),
            CharacterDevelopmentEventRecord.event_id.desc(),
        )
        .limit(min(limit, 50))
    )
    return list(reversed(records.all()))
