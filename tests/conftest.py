"""Global pytest isolation so tests never touch the live workspace data/storycraft.db."""

from __future__ import annotations

from pathlib import Path

import pytest

from app import db as db_module


@pytest.fixture(autouse=True)
def _isolate_default_sqlite_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(db_module.db, "db_path", tmp_path / "pytest_default.db")
    monkeypatch.setenv("SYNC_DB_TO_GCS", "false")
