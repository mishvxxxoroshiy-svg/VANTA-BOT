"""One-shot, resumable backfill for semantic indexing of the message archive."""

import asyncio
import logging

from vanta.config import get_settings
from vanta.infrastructure.database import create_database
from vanta.memory.repository import load_unindexed_messages, save_message_embedding
from vanta.models.factory import create_model_provider

logger = logging.getLogger(__name__)
BATCH_SIZE = 20


async def index_archive() -> int:
    """Index existing text messages in bounded pages without loading the whole archive."""
    settings = get_settings()
    database = create_database(settings.database_url)
    provider = create_model_provider(settings)
    embed = getattr(provider, "embed", None)
    if embed is None:
        raise RuntimeError("The configured model provider does not support embeddings.")

    indexed = 0
    after_message_id = 0
    try:
        await database.initialize()
        while True:
            async with database.sessions() as session:
                messages = await load_unindexed_messages(
                    session,
                    after_message_id=after_message_id,
                    limit=BATCH_SIZE,
                )
            if not messages:
                break

            for message in messages:
                after_message_id = message.id
                document = f"Роль: {message.role}. Сообщение: {message.content[:4000]}"
                try:
                    vector = await embed(document, task_type="RETRIEVAL_DOCUMENT")
                    async with database.sessions() as session:
                        await save_message_embedding(
                            session,
                            authenticated_telegram_user_id=(
                                await session.scalar(
                                    __import__("sqlalchemy").select(
                                        __import__(
                                            "vanta.infrastructure.database",
                                            fromlist=["ConversationRecord"],
                                        ).ConversationRecord.telegram_user_id
                                    ).join(
                                        __import__(
                                            "vanta.infrastructure.database",
                                            fromlist=["MessageRecord"],
                                        ).MessageRecord,
                                        __import__(
                                            "vanta.infrastructure.database",
                                            fromlist=["MessageRecord"],
                                        ).MessageRecord.conversation_id
                                        == __import__(
                                            "vanta.infrastructure.database",
                                            fromlist=["ConversationRecord"],
                                        ).ConversationRecord.id,
                                    ).where(
                                        __import__(
                                            "vanta.infrastructure.database",
                                            fromlist=["MessageRecord"],
                                        ).MessageRecord.id == message.id
                                    )
                                )
                            ),
                            message_id=message.id,
                            vector=vector,
                            provider=getattr(provider, "name", "unknown"),
                            model=settings.gemini_embedding_model,
                        )
                        await session.commit()
                    indexed += 1
                except Exception:
                    logger.exception(
                        "Archive indexing failed for message_id=%s; continuing",
                        message.id,
                    )
            logger.info("Indexed %s archive messages so far", indexed)
    finally:
        close = getattr(provider, "close", None)
        if close is not None:
            await close()
        await database.close()

    return indexed


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    count = asyncio.run(index_archive())
    logger.info("Archive backfill finished; indexed %s messages", count)


if __name__ == "__main__":
    main()
