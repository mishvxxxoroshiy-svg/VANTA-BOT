"""Release checks for the SQLite URL forms used by Docker Compose."""

from pathlib import Path

from vanta.infrastructure.backup import sqlite_path_from_url


def test_absolute_sqlite_url_resolves_for_container_data_volume(tmp_path):
    path = sqlite_path_from_url("sqlite+aiosqlite:////app/data/vanta.db")

    assert path == Path("/app/data/vanta.db")


def test_relative_sqlite_url_resolves_from_current_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    path = sqlite_path_from_url("sqlite+aiosqlite:///data/vanta.db")

    assert path == tmp_path / "data" / "vanta.db"
