"""Unified private Media Vault storage adapter: Local filesystem or Google Cloud Storage (GCS)."""

from __future__ import annotations

import logging
import os
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from app.config import MEDIA_DIR, get_settings
from app.security import SAFE_MEDIA_FILENAME_RE, resolve_safe_media_path

logger = logging.getLogger("storycraft.storage")

ALLOWED_EXTS = (".png", ".jpg", ".webp", ".wav", ".mp4", ".srt")


def _generate_uuid_filename(ext: str) -> str:
    clean_ext = ext.lower()
    if clean_ext not in ALLOWED_EXTS:
        raise ValueError(f"Unsupported media extension: {ext}")
    return f"{uuid.uuid4().hex}{clean_ext}"


def _validate_stored_filename(stored_filename: str) -> str:
    base = os.path.basename(stored_filename or "")
    if base != stored_filename or not SAFE_MEDIA_FILENAME_RE.match(base):
        raise ValueError("Invalid media file identifier.")
    return base


class LocalMediaStorage:
    """Stores private media under DATA_DIR/media/<uuid>.<ext> with strict boundary checks."""

    def __init__(self, root: Optional[Path] = None) -> None:
        self.root = (root or MEDIA_DIR).resolve()

    def put_bytes(self, raw_bytes: bytes, ext: str, mime_type: str = "application/octet-stream") -> str:
        filename = _generate_uuid_filename(ext)
        self.root.mkdir(parents=True, exist_ok=True)
        target = resolve_safe_media_path(filename, media_root=self.root)
        target.write_bytes(raw_bytes)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        return filename

    def get_bytes(self, stored_filename: str) -> bytes:
        path = resolve_safe_media_path(stored_filename, media_root=self.root)
        if not path.exists():
            raise FileNotFoundError("Media file missing from local storage.")
        return path.read_bytes()

    def exists(self, stored_filename: str) -> bool:
        path = resolve_safe_media_path(stored_filename, media_root=self.root)
        return path.exists()

    def delete(self, stored_filename: str) -> None:
        path = resolve_safe_media_path(stored_filename, media_root=self.root)
        if path.exists():
            path.unlink()

    @contextmanager
    def local_copy(self, stored_filename: str) -> Iterator[Path]:
        path = resolve_safe_media_path(stored_filename, media_root=self.root)
        if not path.exists():
            raise FileNotFoundError("Media file missing from local storage.")
        yield path


class GCSMediaStorage:
    """Stores private media in Google Cloud Storage (gs://<bucket>/media/<uuid>.<ext>)."""

    def __init__(self, bucket_name: str, project_id: Optional[str] = None, client=None) -> None:
        self.bucket_name = bucket_name
        self.project_id = project_id
        self._client = client

    def _get_bucket(self):
        if self._client is None:
            from google.cloud import storage  # type: ignore[import-untyped]

            self._client = storage.Client(project=self.project_id)
        return self._client.bucket(self.bucket_name)

    def _blob_name(self, stored_filename: str) -> str:
        clean = _validate_stored_filename(stored_filename)
        return f"media/{clean}"

    def put_bytes(self, raw_bytes: bytes, ext: str, mime_type: str = "application/octet-stream") -> str:
        filename = _generate_uuid_filename(ext)
        blob = self._get_bucket().blob(self._blob_name(filename))
        blob.upload_from_string(raw_bytes, content_type=mime_type)
        return filename

    def get_bytes(self, stored_filename: str) -> bytes:
        blob = self._get_bucket().blob(self._blob_name(stored_filename))
        if not blob.exists():
            raise FileNotFoundError("Media object missing from GCS bucket.")
        return blob.download_as_bytes()

    def exists(self, stored_filename: str) -> bool:
        blob = self._get_bucket().blob(self._blob_name(stored_filename))
        return bool(blob.exists())

    def delete(self, stored_filename: str) -> None:
        blob = self._get_bucket().blob(self._blob_name(stored_filename))
        if blob.exists():
            blob.delete()

    @contextmanager
    def local_copy(self, stored_filename: str) -> Iterator[Path]:
        clean = _validate_stored_filename(stored_filename)
        raw = self.get_bytes(clean)
        tmp_dir = Path(tempfile.mkdtemp(prefix="storycraft_gcs_"))
        tmp_path = tmp_dir / clean
        try:
            tmp_path.write_bytes(raw)
            try:
                os.chmod(tmp_path, 0o600)
            except OSError:
                pass
            yield tmp_path
        finally:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
                if tmp_dir.exists():
                    tmp_dir.rmdir()
            except OSError:
                pass


def get_media_storage() -> LocalMediaStorage | GCSMediaStorage:
    settings = get_settings()
    if settings.storage_backend == "gcs" and settings.gcs_bucket_name:
        return GCSMediaStorage(
            bucket_name=settings.gcs_bucket_name,
            project_id=settings.gcp_project_id,
        )
    return LocalMediaStorage(root=settings.media_dir)
