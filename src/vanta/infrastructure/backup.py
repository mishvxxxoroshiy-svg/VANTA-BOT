"""Consistent SQLite backup and restore helpers using SQLite's online backup API."""

import argparse
from contextlib import closing
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url


def sqlite_path_from_url(database_url: str) -> Path:
    """Resolve a SQLAlchemy SQLite URL to its local database file."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite" or not url.database:
        raise ValueError("VANTA backup currently supports file-backed SQLite databases only.")
    if url.database == ":memory:":
        raise ValueError("In-memory SQLite databases cannot be backed up as a persistent file.")
    return Path(url.database).expanduser().resolve()


def _check_integrity(connection: sqlite3.Connection) -> None:
    result = connection.execute("PRAGMA integrity_check").fetchone()
    if result is None or result[0] != "ok":
        raise RuntimeError(f"SQLite integrity check failed: {result[0] if result else 'no result'}")


def backup_sqlite_database(source_path: Path, destination_path: Path) -> Path:
    """Create an atomic, consistent SQLite backup and verify its integrity."""
    source_path = source_path.expanduser().resolve()
    destination_path = destination_path.expanduser().resolve()
    if source_path == destination_path:
        raise ValueError("Backup destination must differ from the live database file.")
    if not source_path.is_file():
        raise FileNotFoundError(f"Database file not found: {source_path}")
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = destination_path.with_name(destination_path.name + ".tmp")
    if temporary_path.exists():
        temporary_path.unlink()

    try:
        with closing(sqlite3.connect(source_path)) as source, closing(
            sqlite3.connect(temporary_path)
        ) as target:
            source.backup(target)
            target.commit()
            _check_integrity(target)
        os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, destination_path)
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise
    return destination_path


def restore_sqlite_database(backup_path: Path, target_path: Path) -> Path | None:
    """Restore a verified backup, preserving a safety copy of any existing target."""
    backup_path = backup_path.expanduser().resolve()
    target_path = target_path.expanduser().resolve()
    if backup_path == target_path:
        raise ValueError("Restore source must differ from the live database file.")
    if not backup_path.is_file():
        raise FileNotFoundError(f"Backup file not found: {backup_path}")
    target_path.parent.mkdir(parents=True, exist_ok=True)

    safety_copy = None
    if target_path.exists():
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        safety_copy = target_path.with_name(f"{target_path.name}.pre-restore-{stamp}")
        backup_sqlite_database(target_path, safety_copy)

    temporary_path = target_path.with_name(target_path.name + ".restore.tmp")
    if temporary_path.exists():
        temporary_path.unlink()
    try:
        with closing(sqlite3.connect(backup_path)) as source, closing(
            sqlite3.connect(temporary_path)
        ) as target:
            _check_integrity(source)
            source.backup(target)
            target.commit()
            _check_integrity(target)
        os.chmod(temporary_path, 0o600)
        os.replace(temporary_path, target_path)
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise
    return safety_copy


def main() -> None:
    parser = argparse.ArgumentParser(description="Back up or restore the VANTA SQLite database.")
    parser.add_argument(
        "--database-url",
        default=os.environ.get("DATABASE_URL"),
        help="SQLAlchemy SQLite URL; defaults to DATABASE_URL.",
    )
    parser.add_argument(
        "--destination",
        type=Path,
        default=Path("backups"),
        help="Directory for a new timestamped backup.",
    )
    parser.add_argument(
        "--restore",
        type=Path,
        help="Restore from this backup instead of creating a new one.",
    )
    args = parser.parse_args()
    if not args.database_url:
        parser.error("Pass --database-url or set DATABASE_URL.")

    database_path = sqlite_path_from_url(args.database_url)
    if args.restore:
        safety_copy = restore_sqlite_database(args.restore, database_path)
        print(f"Restored database from: {args.restore.resolve()}")
        if safety_copy:
            print(f"Previous database preserved at: {safety_copy}")
    else:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        destination = args.destination / f"vanta-{stamp}.sqlite3"
        backup = backup_sqlite_database(database_path, destination)
        print(f"Backup saved: {backup}")


if __name__ == "__main__":
    main()
