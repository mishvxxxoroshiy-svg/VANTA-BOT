"""CLI for the staged legacy conversation encryption backfill."""

import argparse
import asyncio

from vanta.config import get_settings
from vanta.infrastructure.database import create_database
from vanta.security.backfill import encrypt_legacy_messages
from vanta.security.encryption import FieldCipher


async def _run(batch_size: int) -> int:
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
    total = 0
    try:
        await database.initialize()
        while True:
            async with database.sessions() as session:
                changed = await encrypt_legacy_messages(
                    session,
                    batch_size=batch_size,
                )
            total += changed
            if changed == 0:
                break
    finally:
        await database.close()
    return total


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
    changed = asyncio.run(_run(args.batch_size))
    print(f"Encrypted {changed} legacy message rows.")


if __name__ == "__main__":
    main()
