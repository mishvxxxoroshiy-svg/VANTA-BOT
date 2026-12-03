"""Async SQLAlchemy database setup and initial SQLite schema."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    inspect,
)
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from vanta.security.encryption import FieldCipher


def utc_now() -> datetime:
    """Return an aware UTC timestamp."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Base for all persistent VANTA records."""


class UserRecord(Base):
    __tablename__ = "users"

    telegram_user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class ConversationRecord(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint(
            "telegram_chat_id",
            "telegram_user_id",
            name="uq_conversations_chat_user",
        ),
        Index("ix_conversations_user_id", "telegram_user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_user_id", ondelete="CASCADE"), nullable=False
    )
    telegram_chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    chat_type: Mapped[str] = mapped_column(String(32), default="private")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class MessageRecord(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
        UniqueConstraint(
            "conversation_id",
            "telegram_message_id",
            name="uq_messages_conversation_telegram_id",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    encryption_context_id: Mapped[str] = mapped_column(String(36), nullable=False, default=lambda: str(uuid4()))
    reply_to_message_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class UserMemoryRecord(Base):
    __tablename__ = "user_memories"
    __table_args__ = (Index("ix_user_memories_owner_active", "telegram_user_id", "is_active"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_user_id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_message_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class RelationshipProfileRecord(Base):
    __tablename__ = "relationship_profiles"

    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    relationship_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    communication_observations: Mapped[list[str]] = mapped_column(JSON, default=list)
    boundaries: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class RelationshipEpisodeRecord(Base):
    __tablename__ = "relationship_episodes"
    __table_args__ = (
        Index("ix_relationship_episodes_owner_time", "telegram_user_id", "occurred_at"),
    )

    episode_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("relationship_profiles.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    )
    signal: Mapped[str] = mapped_column(String(32), nullable=False)
    event_description: Mapped[str] = mapped_column(Text, nullable=False)
    observed_user_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_actor: Mapped[str | None] = mapped_column(String(16), nullable=True)
    source_message_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    vanta_interpretation: Mapped[str | None] = mapped_column(Text, nullable=True)
    interpretation_confidence: Mapped[str] = mapped_column(String(16), default="unknown")
    unresolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)



class EpisodicMemoryRecord(Base):
    """A durable, evidence-linked event or commitment owned by one user."""

    __tablename__ = "episodic_memories"
    __table_args__ = (
        Index(
            "ix_episodic_memories_owner_kind_status",
            "telegram_user_id",
            "memory_kind",
            "status",
        ),
        Index(
            "ix_episodic_memories_owner_created",
            "telegram_user_id",
            "created_at",
        ),
    )

    memory_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    )
    source_message_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    memory_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    actor: Mapped[str] = mapped_column(String(16), nullable=False)
    event_summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_text: Mapped[str] = mapped_column(Text, nullable=False)
    interpretation: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[str] = mapped_column(String(16), default="unknown")
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_recalled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    supersedes_memory_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("episodic_memories.memory_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class MemoryEmbeddingRecord(Base):
    """Portable JSON-stored vector index for owner-scoped episodic memories."""

    __tablename__ = "memory_embeddings"
    __table_args__ = (
        Index("ix_memory_embeddings_owner", "telegram_user_id"),
    )

    memory_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("episodic_memories.memory_id", ondelete="CASCADE"),
        primary_key=True,
    )
    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(96), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    vector: Mapped[list] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class MessageEmbeddingRecord(Base):
    """Portable vector index for individual messages in the private archive."""

    __tablename__ = "message_embeddings"
    __table_args__ = (
        Index("ix_message_embeddings_owner", "telegram_user_id"),
    )

    message_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("messages.id", ondelete="CASCADE"),
        primary_key=True,
    )
    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(96), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    vector: Mapped[list] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class MemoryEventRecord(Base):
    """Append-only audit event for an episodic memory's lifecycle."""

    __tablename__ = "memory_events"
    __table_args__ = (
        Index("ix_memory_events_owner_created", "telegram_user_id", "created_at"),
        Index("ix_memory_events_memory_created", "memory_id", "created_at"),
    )

    event_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    memory_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("episodic_memories.memory_id", ondelete="CASCADE"),
        nullable=False,
    )
    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    actor: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_message_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CharacterStateRecord(Base):
    __tablename__ = "character_state"

    state_key: Mapped[str] = mapped_column(String(64), primary_key=True, default="global")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )



class CharacterContributionRecord(Base):
    """Per-user opt-in for contributing anonymized ideas to VANTA's shared growth."""

    __tablename__ = "character_contributions"

    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class CharacterDevelopmentEventRecord(Base):
    """Append-only record of VANTA's own generalized development decisions."""

    __tablename__ = "character_development_events"
    __table_args__ = (Index("ix_character_development_events_created", "created_at"),)

    event_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    state_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


def _upgrade_sqlite_schema(connection) -> None:
    """Apply small, idempotent column additions for databases created by earlier builds."""
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    migrations = {
        "messages": {
            "telegram_message_id": "BIGINT",
            "encryption_context_id": "VARCHAR(36)",
            "reply_to_message_id": (
                "INTEGER REFERENCES messages(id) ON DELETE SET NULL"
            ),
        },
        "relationship_episodes": {
            "evidence_text": "TEXT",
            "evidence_actor": "VARCHAR(16)",
            "source_message_id": (
                "INTEGER REFERENCES messages(id) ON DELETE SET NULL"
            ),
        },
    }
    for table_name, columns in migrations.items():
        if table_name not in tables:
            continue
        existing = {column["name"] for column in inspector.get_columns(table_name)}
        for column_name, definition in columns.items():
            if column_name not in existing:
                connection.exec_driver_sql(
                    f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}"
                )
    if "messages" in tables:
        connection.exec_driver_sql(
            "UPDATE messages SET encryption_context_id = 'legacy-' || id WHERE encryption_context_id IS NULL"
        )
        connection.exec_driver_sql(
            """
            UPDATE messages AS assistant
            SET reply_to_message_id = (
                SELECT incoming.id
                FROM messages AS incoming
                WHERE incoming.conversation_id = assistant.conversation_id
                  AND incoming.role = 'user'
                  AND incoming.id < assistant.id
                ORDER BY incoming.id DESC
                LIMIT 1
            )
            WHERE assistant.role = 'assistant'
              AND assistant.reply_to_message_id IS NULL
            """
        )

    if "character_development_events" in tables:
        connection.exec_driver_sql(
            """
            CREATE TRIGGER IF NOT EXISTS character_development_events_no_update
            BEFORE UPDATE ON character_development_events
            BEGIN
                SELECT RAISE(ABORT, 'VANTA development history is append-only');
            END
            """
        )
        connection.exec_driver_sql(
            """
            CREATE TRIGGER IF NOT EXISTS character_development_events_no_delete
            BEFORE DELETE ON character_development_events
            BEGIN
                SELECT RAISE(ABORT, 'VANTA development history is append-only');
            END
            """
        )


class Database:
    """Own the async engine and session factory for one application process."""

    def __init__(self, engine: AsyncEngine, field_cipher: FieldCipher | None = None) -> None:
        self.engine = engine
        self.sessions = async_sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False,
            info={"field_cipher": field_cipher},
        )

    async def initialize(self) -> None:
        """Create the initial schema if it does not exist yet."""
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
            if connection.dialect.name == "sqlite":
                await connection.run_sync(_upgrade_sqlite_schema)

    async def close(self) -> None:
        await self.engine.dispose()


def create_database(
    database_url: str, *, field_cipher: FieldCipher | None = None
) -> Database:
    """Create a database adapter and prepare a local SQLite parent directory."""
    if database_url.startswith("sqlite+aiosqlite:///"):
        raw_path = database_url.removeprefix("sqlite+aiosqlite:///")
        if raw_path and raw_path != ":memory:" and not raw_path.startswith("file:"):
            path = Path(raw_path)
            if not path.is_absolute():
                path = Path.cwd() / path
            path.parent.mkdir(parents=True, exist_ok=True)

    engine = create_async_engine(database_url, pool_pre_ping=True)

    if database_url.startswith("sqlite"):
        @event.listens_for(engine.sync_engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return Database(engine, field_cipher=field_cipher)
