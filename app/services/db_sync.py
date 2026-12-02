"""Atomic SQLite <-> GCS state persistence for single-instance Cloud Run deployments."""

from __future__ import annotations

import logging
import os
import sqlite3
import tempfile
import threading
from pathlib import Path
from typing import Optional

from app.config import get_settings

logger = logging.getLogger("storycraft.db_sync")

GCS_DB_BLOB_NAME = "db/storycraft.db"
_SQLITE_MAGIC = b"SQLite format 3\x00"

_SYNC_LOCK = threading.Lock()
_DEBOUNCE_TIMER: Optional[threading.Timer] = None
_UPLOAD_LOCK = threading.Lock()
_DB_DIRTY = False


def _get_gcs_db_blob(bucket_name: str, project_id: Optional[str] = None, client=None):
    if client is None:
        from google.cloud import storage  # type: ignore[import-untyped]

        client = storage.Client(project=project_id)
    return client.bucket(bucket_name).blob(GCS_DB_BLOB_NAME)


def restore_db_from_gcs_if_missing(
    db_path: Path,
    *,
    force: bool = False,
    client=None,
) -> bool:
    """Download the persisted SQLite DB from GCS on cold Cloud Run startup if missing locally."""
    settings = get_settings()
    if not force and not settings.sync_db_to_gcs:
        return False
    if not settings.gcs_bucket_name:
        return False
    if not force and db_path.exists() and db_path.stat().st_size > 0:
        return False

    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix=".storycraft_db_pull_", dir=str(db_path.parent)))
    tmp_file = tmp_dir / "storycraft.db"
    try:
        blob = _get_gcs_db_blob(settings.gcs_bucket_name, settings.gcp_project_id, client=client)
        try:
            blob.download_to_filename(str(tmp_file), timeout=60)
        except Exception as exc:
            if getattr(exc, "code", None) == 404 or exc.__class__.__name__ == "NotFound":
                logger.info("No existing GCS SQLite snapshot at gs://%s/%s; starting fresh.", settings.gcs_bucket_name, GCS_DB_BLOB_NAME)
                return False
            raise

        header = tmp_file.read_bytes()[:16]
        if header != _SQLITE_MAGIC:
            logger.warning("Ignoring invalid non-SQLite snapshot at gs://%s/%s.", settings.gcs_bucket_name, GCS_DB_BLOB_NAME)
            return False

        db_path.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp_file, db_path)
        try:
            os.chmod(db_path, 0o600)
        except OSError:
            pass
        logger.info("Restored SQLite studio database from gs://%s/%s (%d bytes).", settings.gcs_bucket_name, GCS_DB_BLOB_NAME, db_path.stat().st_size)
        return True
    except Exception as exc:
        logger.warning("Could not restore SQLite DB from GCS (%s: %s); continuing with local DB.", type(exc).__name__, exc)
        return False
    finally:
        try:
            if tmp_file.exists():
                tmp_file.unlink()
            if tmp_dir.exists():
                tmp_dir.rmdir()
        except OSError:
            pass


def upload_db_snapshot_to_gcs(
    db_path: Path,
    *,
    force: bool = False,
    only_if_dirty: bool = False,
    client=None,
) -> bool:
    """Take an online-safe SQLite backup snapshot and upload atomically to GCS."""
    global _DB_DIRTY
    settings = get_settings()
    if not force and not settings.sync_db_to_gcs:
        return False
    if only_if_dirty and not _DB_DIRTY:
        return False
    if not settings.gcs_bucket_name or not db_path.exists():
        return False

    with _UPLOAD_LOCK:
        tmp_dir = Path(tempfile.mkdtemp(prefix="storycraft_db_push_"))
        tmp_file = tmp_dir / "storycraft.db"
        try:
            src_conn = sqlite3.connect(str(db_path), timeout=30.0)
            dst_conn = sqlite3.connect(str(tmp_file), timeout=30.0)
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
                src_conn.close()

            try:
                os.chmod(tmp_file, 0o600)
            except OSError:
                pass

            blob = _get_gcs_db_blob(settings.gcs_bucket_name, settings.gcp_project_id, client=client)
            blob.upload_from_filename(
                str(tmp_file),
                content_type="application/vnd.sqlite3",
                timeout=60,
            )
            logger.info("Synced SQLite snapshot to gs://%s/%s (%d bytes).", settings.gcs_bucket_name, GCS_DB_BLOB_NAME, tmp_file.stat().st_size)
            _DB_DIRTY = False
            return True
        except Exception as exc:
            logger.warning("Failed to sync SQLite snapshot to GCS (%s).", type(exc).__name__)
            return False
        finally:
            try:
                if tmp_file.exists():
                    tmp_file.unlink()
                if tmp_dir.exists():
                    tmp_dir.rmdir()
            except OSError:
                pass


def schedule_db_sync(db_path: Path, debounce_sec: float = 4.0) -> None:
    """Debounce SQLite -> GCS uploads so bursty writes collapse into one clean snapshot."""
    if not get_settings().sync_db_to_gcs:
        return
    global _DEBOUNCE_TIMER, _DB_DIRTY
    with _SYNC_LOCK:
        _DB_DIRTY = True
        if _DEBOUNCE_TIMER is not None:
            _DEBOUNCE_TIMER.cancel()
        timer = threading.Timer(debounce_sec, upload_db_snapshot_to_gcs, args=(db_path,))
        timer.daemon = True
        _DEBOUNCE_TIMER = timer
        timer.start()


def cancel_pending_db_sync() -> None:
    global _DEBOUNCE_TIMER
    with _SYNC_LOCK:
        if _DEBOUNCE_TIMER is not None:
            _DEBOUNCE_TIMER.cancel()
            _DEBOUNCE_TIMER = None
