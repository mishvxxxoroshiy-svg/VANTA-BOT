"""Tests for consistent SQLite backup and restore."""

import sqlite3
import stat

import pytest

from vanta.infrastructure.backup import (
    backup_sqlite_database,
    restore_sqlite_database,
    sqlite_path_from_url,
)


def test_sqlite_path_from_url_rejects_non_sqlite_and_memory_databases():
    with pytest.raises(ValueError):
        sqlite_path_from_url("postgresql+asyncpg://user:pass@localhost/vanta")
    with pytest.raises(ValueError):
        sqlite_path_from_url("sqlite+aiosqlite:///:memory:")


def test_backup_and_restore_preserve_a_verified_database(tmp_path):
    database = tmp_path / "vanta.db"
    backup = tmp_path / "backups" / "vanta-backup.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE notes (value TEXT NOT NULL)")
        connection.execute("INSERT INTO notes(value) VALUES ('before backup')")

    saved = backup_sqlite_database(database, backup)
    assert saved == backup.resolve()

    with sqlite3.connect(database) as connection:
        connection.execute("INSERT INTO notes(value) VALUES ('after backup')")

    safety_copy = restore_sqlite_database(saved, database)

    with sqlite3.connect(database) as connection:
        values = connection.execute("SELECT value FROM notes ORDER BY rowid").fetchall()

    assert values == [("before backup",)]
    assert safety_copy is not None
    assert safety_copy.is_file()


def test_backup_fails_for_missing_source_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        backup_sqlite_database(tmp_path / "missing.db", tmp_path / "backup.db")


def test_backup_rejects_same_file_as_source_and_destination(tmp_path):
    database = tmp_path / "vanta.db"
    database.write_bytes(b"not an empty path")
    with pytest.raises(ValueError):
        backup_sqlite_database(database, database)


def test_restore_rejects_same_file_as_backup_and_target(tmp_path):
    backup = tmp_path / "backup.db"
    backup.write_bytes(b"not an empty path")
    with pytest.raises(ValueError):
        restore_sqlite_database(backup, backup)



def test_backup_file_permissions_are_owner_only(tmp_path):
    database = tmp_path / "vanta.db"
    backup = tmp_path / "backup.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE notes (value TEXT NOT NULL)")
        connection.execute("INSERT INTO notes(value) VALUES ('private data')")

    saved = backup_sqlite_database(database, backup)

    assert stat.S_IMODE(saved.stat().st_mode) == 0o600



def test_restore_rejects_corrupt_backup_without_replacing_live_database(tmp_path):
    database = tmp_path / "vanta.db"
    corrupt_backup = tmp_path / "corrupt.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE notes (value TEXT NOT NULL)")
        connection.execute("INSERT INTO notes(value) VALUES ('keep me')")
    corrupt_backup.write_bytes(b"this is not a sqlite database")

    with pytest.raises(sqlite3.DatabaseError):
        restore_sqlite_database(corrupt_backup, database)

    with sqlite3.connect(database) as connection:
        values = connection.execute("SELECT value FROM notes").fetchall()

    assert values == [("keep me",)]
    assert list(tmp_path.glob("vanta.db.pre-restore-*"))



def test_restore_rejects_using_live_database_as_its_own_backup(tmp_path):
    database = tmp_path / "vanta.db"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE notes (value TEXT NOT NULL)")

    with pytest.raises(ValueError, match="must differ"):
        restore_sqlite_database(database, database)
