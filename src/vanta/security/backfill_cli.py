"""CLI for the staged legacy private-data encryption backfill."""

import argparse
import asyncio

from vanta.config import get_settings
from vanta.infrastructure.database import create_database
from vanta.security.backfill import (
    encrypt_legacy_memories_page,
    encrypt_legacy_memory_embeddings_page,
    encrypt_legacy_memory_events_page,
    encrypt_legacy_message_embeddings_page,
    encrypt_legacy_messages,
    encrypt_legacy_relationship_episodes_page,
    encrypt_legacy_relationship_profiles_page,
    encrypt_legacy_user_profiles_page,
)
from vanta.security.encryption import FieldCipher


async def _run(batch_size: int) -> dict[str, int]:
    settings = get_settings()
    if not settings.vanta_encryption_keys or not settings.vanta_active_encryption_key_id:
        raise RuntimeError(
            "VANTA_ENCRYPTION_KEYS and VANTA_ACTIVE_ENCRYPTION_KEY_ID are required."
        )
    cipher = FieldCipher.from_environment_values(
        settings.vanta_encryption_keys.get_secret_value(),
        settings.vanta_active_encryption_key_id,
    )
    database = create_database(settings.database_url, field_cipher=cipher)
    totals = {
        "messages": 0,
        "memories": 0,
        "memory_events": 0,
        "relationship_profiles": 0,
        "relationship_episodes": 0,
        "message_embeddings": 0,
        "memory_embeddings": 0,
        "user_profiles": 0,
    }

    async def drain(page_function, cursor_name: str, initial_cursor):
        cursor = initial_cursor
        total = 0
        while True:
            async with database.sessions() as session:
                changed, next_cursor, has_more = await page_function(
                    session,
                    **{cursor_name: cursor},
                    batch_size=batch_size,
                )
            total += changed
            if not has_more:
                break
            cursor = next_cursor
        return total

    try:
        await database.initialize()
        while True:
            async with database.sessions() as session:
                changed = await encrypt_legacy_messages(
                    session,
                    batch_size=batch_size,
                )
            totals["messages"] += changed
            if changed == 0:
                break

        totals["user_profiles"] = await drain(
            encrypt_legacy_user_profiles_page, "after_owner_id", 0
        )
        totals["memories"] = await drain(
            encrypt_legacy_memories_page, "after_memory_id", ""
        )
        totals["memory_events"] = await drain(
            encrypt_legacy_memory_events_page, "after_event_id", ""
        )
        totals["relationship_profiles"] = await drain(
            encrypt_legacy_relationship_profiles_page, "after_owner_id", 0
        )
        totals["relationship_episodes"] = await drain(
            encrypt_legacy_relationship_episodes_page, "after_episode_id", ""
        )
        totals["message_embeddings"] = await drain(
            encrypt_legacy_message_embeddings_page, "after_message_id", 0
        )
        totals["memory_embeddings"] = await drain(
            encrypt_legacy_memory_embeddings_page, "after_memory_id", ""
        )
    finally:
        await database.close()
    return totals


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Encrypt legacy VANTA conversation messages in bounded batches."
    )
    parser.add_argument("--batch-size", type=int, default=250)
    parser.add_argument(
        "--backup-confirmed",
        action="store_true",
        help="Confirm a verified database backup and separately backed-up keyring exist.",
    )
    args = parser.parse_args()
    if not args.backup_confirmed:
        parser.error("Create and verify a database backup and keyring backup first.")
    totals = asyncio.run(_run(args.batch_size))
    print("Encrypted legacy private records: " + ", ".join(
        f"{name}={count}" for name, count in totals.items()
    ))


if __name__ == "__main__":
    main()
