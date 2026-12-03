"""Unified private Media Vault storage adapter: Local filesystem or Google Cloud Storage (GCS)."""

from __future__ import annotations

import logging
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from app.config import BACKUPS_DIR, MEDIA_DIR, get_settings
from app.security import SAFE_MEDIA_FILENAME_RE, resolve_safe_media_path

logger = logging.getLogger("storycraft.storage")

ALLOWED_EXTS = (".png", ".jpg", ".webp", ".wav", ".mp3", ".mp4", ".srt")
SAFE_BACKUP_ID_RE = re.compile(r"^[a-f0-9]{32}$")
GCS_MEDIA_TIMEOUT_SEC = 120
GCS_BACKUP_TIMEOUT_SEC = 300
GCS_BACKUP_CHUNK_SIZE = 8 * 1024 * 1024  # 8 MB resumable upload chunks for large film archives
GCS_LOCAL_CACHE_MAX_BYTES = 512 * 1024 * 1024  # 512 MB bounded LRU disk cache for instant video/audio scrubbing
GCS_LOCAL_CACHE_MAX_FILE_BYTES = 80 * 1024 * 1024  # Only cache individual media objects up to 80 MB


class GCSMediaCache:
    """Bounded, thread-safe local SSD LRU cache for GCS media objects (enables <1ms HTTP Range video scrubbing)."""

    def __init__(
        self,
        root: Path,
        *,
        max_bytes: int = GCS_LOCAL_CACHE_MAX_BYTES,
        max_file_bytes: int = GCS_LOCAL_CACHE_MAX_FILE_BYTES,
    ) -> None:
        self.root = root.resolve()
        self.max_bytes = max_bytes
        self.max_file_bytes = max_file_bytes
        self._lock = threading.Lock()
        self._inflight: set[str] = set()
        self._access_ts: dict[str, float] = {}

    def _ensure_dir(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.root, 0o700)
        except OSError:
            pass

    def _safe_path(self, stored_filename: str) -> Path:
        clean = _validate_stored_filename(stored_filename)
        candidate = (self.root / clean).resolve()
        if not candidate.is_relative_to(self.root):
            raise ValueError("Invalid media cache path.")
        return candidate

    def get_path(self, stored_filename: str) -> Optional[Path]:
        try:
            clean = _validate_stored_filename(stored_filename)
            p = self._safe_path(clean)
            if p.is_file() and p.stat().st_size > 0:
                # Track LRU recency purely in memory — NEVER call os.utime() on cached media files,
                # because mutating st_mtime changes HTTP ETag/Last-Modified and breaks If-Range video scrubbing!
                with self._lock:
                    self._access_ts[clean] = time.time()
                return p
        except Exception:
            return None
        return None

    def put_bytes(self, stored_filename: str, raw_bytes: bytes) -> Optional[Path]:
        if not raw_bytes or len(raw_bytes) > self.max_file_bytes:
            return None
        try:
            clean = _validate_stored_filename(stored_filename)
            self._ensure_dir()
            target = self._safe_path(clean)
            tmp_path = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
            tmp_path.write_bytes(raw_bytes)
            try:
                os.chmod(tmp_path, 0o600)
            except OSError:
                pass
            os.replace(tmp_path, target)
            with self._lock:
                self._access_ts[clean] = time.time()
            self._evict_if_needed()
            return target
        except Exception as exc:
            logger.debug("Media cache write skipped for %s: %s", stored_filename, exc)
            return None

    def delete(self, stored_filename: str) -> None:
        try:
            clean = _validate_stored_filename(stored_filename)
            p = self._safe_path(clean)
            if p.exists():
                p.unlink()
            with self._lock:
                self._access_ts.pop(clean, None)
        except Exception:
            pass

    def warm_async(self, stored_filename: str, fetch_fn) -> None:
        clean = _validate_stored_filename(stored_filename)
        if self.get_path(clean) is not None:
            return
        with self._lock:
            if clean in self._inflight:
                return
            self._inflight.add(clean)

        def _worker() -> None:
            try:
                raw = fetch_fn()
                if raw:
                    self.put_bytes(clean, raw)
            except Exception as exc:
                logger.debug("Background media cache warm failed for %s: %s", clean, exc)
            finally:
                with self._lock:
                    self._inflight.discard(clean)

        threading.Thread(target=_worker, name=f"gcs-cache-{clean[:8]}", daemon=True).start()

    def _evict_if_needed(self) -> None:
        with self._lock:
            try:
                entries: list[tuple[float, int, Path]] = []
                total = 0
                for p in self.root.iterdir():
                    if not p.is_file() or p.name.startswith("."):
                        continue
                    try:
                        st = p.stat()
                        last_used = self._access_ts.get(p.name, st.st_mtime)
                        entries.append((last_used, st.st_size, p))
                        total += st.st_size
                    except OSError:
                        continue
                if total <= self.max_bytes:
                    return
                entries.sort(key=lambda item: item[0])  # Oldest first (LRU)
                for _last_used, sz, p in entries:
                    if total <= int(self.max_bytes * 0.85):
                        break
                    try:
                        p.unlink()
                        self._access_ts.pop(p.name, None)
                        total -= sz
                    except OSError:
                        pass
            except OSError:
                pass


def validate_backup_id(backup_id: str) -> str:
    clean = (backup_id or "").strip()
    if not SAFE_BACKUP_ID_RE.match(clean):
        raise ValueError("Invalid backup identifier.")
    return clean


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

    def __init__(self, root: Optional[Path] = None, backups_root: Optional[Path] = None) -> None:
        self.root = (root or MEDIA_DIR).resolve()
        self.backups_root = (backups_root or (self.root.parent / "backups" if root else BACKUPS_DIR)).resolve()

    def _safe_backup_path(self, backup_id: str) -> Path:
        clean = validate_backup_id(backup_id)
        candidate = (self.backups_root / f"{clean}.zip").resolve()
        root_str = str(self.backups_root)
        if not str(candidate).startswith(root_str + os.sep):
            raise ValueError("Invalid backup path.")
        return candidate

    def put_backup_bytes(self, raw_bytes: bytes, backup_id: Optional[str] = None) -> str:
        bid = validate_backup_id(backup_id) if backup_id else uuid.uuid4().hex
        self.backups_root.mkdir(parents=True, exist_ok=True)
        target = self._safe_backup_path(bid)
        target.write_bytes(raw_bytes)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        return bid

    def put_backup_file(self, src_path: Path, backup_id: Optional[str] = None) -> str:
        bid = validate_backup_id(backup_id) if backup_id else uuid.uuid4().hex
        self.backups_root.mkdir(parents=True, exist_ok=True)
        target = self._safe_backup_path(bid)
        tmp_target = target.with_suffix(".zip.tmp")
        try:
            shutil.copyfile(src_path, tmp_target)
            os.replace(tmp_target, target)
        finally:
            if tmp_target.exists():
                try:
                    tmp_target.unlink()
                except OSError:
                    pass
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        return bid

    def get_backup_bytes(self, backup_id: str) -> bytes:
        target = self._safe_backup_path(backup_id)
        if not target.exists():
            raise FileNotFoundError("Backup archive missing from local storage.")
        return target.read_bytes()

    @contextmanager
    def backup_local_copy(self, backup_id: str) -> Iterator[Path]:
        target = self._safe_backup_path(backup_id)
        if not target.exists():
            raise FileNotFoundError("Backup archive missing from local storage.")
        yield target

    def list_backup_ids(self) -> list[str]:
        if not self.backups_root.exists():
            return []
        ids: list[tuple[float, str]] = []
        for p in self.backups_root.iterdir():
            if p.is_file() and p.suffix == ".zip" and SAFE_BACKUP_ID_RE.match(p.stem):
                ids.append((p.stat().st_mtime, p.stem))
        ids.sort(reverse=True)
        return [bid for _, bid in ids]

    def delete_backup(self, backup_id: str) -> None:
        target = self._safe_backup_path(backup_id)
        if target.exists():
            target.unlink()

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

    def get_size(self, stored_filename: str) -> int:
        path = resolve_safe_media_path(stored_filename, media_root=self.root)
        if not path.exists():
            raise FileNotFoundError("Media file missing from local storage.")
        return int(path.stat().st_size)

    def get_byte_range(self, stored_filename: str, start: int, end: int) -> bytes:
        if start < 0 or end < start:
            raise ValueError("Invalid byte range.")
        path = resolve_safe_media_path(stored_filename, media_root=self.root)
        if not path.exists():
            raise FileNotFoundError("Media file missing from local storage.")
        with path.open("rb") as fh:
            fh.seek(start)
            return fh.read(end - start + 1)

    def exists(self, stored_filename: str) -> bool:
        path = resolve_safe_media_path(stored_filename, media_root=self.root)
        return path.exists()

    def delete(self, stored_filename: str) -> None:
        path = resolve_safe_media_path(stored_filename, media_root=self.root)
        if path.exists():
            path.unlink()

    def copy_object(self, stored_filename: str, ext: str, mime_type: str = "application/octet-stream") -> tuple[str, int]:
        src = resolve_safe_media_path(stored_filename, media_root=self.root)
        if not src.exists():
            raise FileNotFoundError("Media file missing from local storage.")
        new_name = _generate_uuid_filename(ext)
        self.root.mkdir(parents=True, exist_ok=True)
        dst = resolve_safe_media_path(new_name, media_root=self.root)
        shutil.copyfile(src, dst)
        try:
            os.chmod(dst, 0o600)
        except OSError:
            pass
        return new_name, int(dst.stat().st_size)

    @contextmanager
    def local_copy(self, stored_filename: str) -> Iterator[Path]:
        path = resolve_safe_media_path(stored_filename, media_root=self.root)
        if not path.exists():
            raise FileNotFoundError("Media file missing from local storage.")
        yield path


class GCSMediaStorage:
    """Stores private media in Google Cloud Storage (gs://<bucket>/media/<uuid>.<ext>)."""

    def __init__(
        self,
        bucket_name: str,
        project_id: Optional[str] = None,
        client=None,
        cache_dir: Optional[Path] = None,
    ) -> None:
        self.bucket_name = bucket_name
        self.project_id = project_id
        self._client = client
        self._client_lock = threading.Lock()
        if cache_dir is not None:
            self._cache: Optional[GCSMediaCache] = GCSMediaCache(cache_dir)
        elif client is None:
            self._cache = GCSMediaCache(MEDIA_DIR.parent / "media_cache")
        else:
            self._cache = None

    def get_cached_local_path(self, stored_filename: str) -> Optional[Path]:
        return self._cache.get_path(stored_filename) if self._cache is not None else None

    def warm_cache_async(self, stored_filename: str, expected_size: int = 0) -> None:
        if self._cache is None:
            return
        if expected_size > self._cache.max_file_bytes:
            return
        self._cache.warm_async(stored_filename, lambda: self.get_bytes(stored_filename))

    def _get_bucket(self):
        if self._client is None:
            with self._client_lock:
                if self._client is None:
                    from google.cloud import storage  # type: ignore[import-untyped]

                    self._client = storage.Client(project=self.project_id)
        return self._client.bucket(self.bucket_name)

    @staticmethod
    def _is_not_found(exc: Exception) -> bool:
        if isinstance(exc, FileNotFoundError):
            return True
        if getattr(exc, "code", None) == 404:
            return True
        return exc.__class__.__name__ == "NotFound"

    def _blob_name(self, stored_filename: str) -> str:
        clean = _validate_stored_filename(stored_filename)
        return f"media/{clean}"

    def put_bytes(self, raw_bytes: bytes, ext: str, mime_type: str = "application/octet-stream") -> str:
        filename = _generate_uuid_filename(ext)
        blob = self._get_bucket().blob(self._blob_name(filename))
        if len(raw_bytes) >= GCS_BACKUP_CHUNK_SIZE:
            blob.chunk_size = GCS_BACKUP_CHUNK_SIZE
        blob.upload_from_string(raw_bytes, content_type=mime_type, timeout=GCS_MEDIA_TIMEOUT_SEC)
        if self._cache is not None:
            self._cache.put_bytes(filename, raw_bytes)
        return filename

    def get_bytes(self, stored_filename: str) -> bytes:
        cached = self.get_cached_local_path(stored_filename)
        if cached is not None:
            try:
                return cached.read_bytes()
            except OSError:
                pass
        blob = self._get_bucket().blob(self._blob_name(stored_filename))
        try:
            data = blob.download_as_bytes(timeout=GCS_MEDIA_TIMEOUT_SEC)
        except Exception as exc:
            if self._is_not_found(exc):
                raise FileNotFoundError("Media object missing from GCS bucket.") from exc
            raise
        if self._cache is not None and data:
            self._cache.put_bytes(stored_filename, data)
        return data

    def get_size(self, stored_filename: str) -> int:
        cached = self.get_cached_local_path(stored_filename)
        if cached is not None:
            try:
                return int(cached.stat().st_size)
            except OSError:
                pass
        blob = self._get_bucket().blob(self._blob_name(stored_filename))
        try:
            blob.reload(timeout=GCS_MEDIA_TIMEOUT_SEC)
        except Exception as exc:
            if self._is_not_found(exc):
                raise FileNotFoundError("Media object missing from GCS bucket.") from exc
            raise
        return int(blob.size or 0)

    def get_byte_range(self, stored_filename: str, start: int, end: int) -> bytes:
        if start < 0 or end < start:
            raise ValueError("Invalid byte range.")
        cached = self.get_cached_local_path(stored_filename)
        if cached is not None:
            try:
                with cached.open("rb") as fh:
                    fh.seek(start)
                    return fh.read(end - start + 1)
            except OSError:
                pass
        blob = self._get_bucket().blob(self._blob_name(stored_filename))
        try:
            # GCS download_as_bytes uses inclusive start & end offsets, matching RFC 9110 Range headers.
            return blob.download_as_bytes(start=start, end=end, timeout=GCS_MEDIA_TIMEOUT_SEC)
        except Exception as exc:
            if self._is_not_found(exc):
                raise FileNotFoundError("Media object missing from GCS bucket.") from exc
            raise

    def exists(self, stored_filename: str) -> bool:
        if self.get_cached_local_path(stored_filename) is not None:
            return True
        blob = self._get_bucket().blob(self._blob_name(stored_filename))
        return bool(blob.exists())

    def delete(self, stored_filename: str) -> None:
        if self._cache is not None:
            self._cache.delete(stored_filename)
        blob = self._get_bucket().blob(self._blob_name(stored_filename))
        try:
            blob.delete()
        except Exception as exc:
            if not self._is_not_found(exc):
                raise

    def copy_object(self, stored_filename: str, ext: str, mime_type: str = "application/octet-stream") -> tuple[str, int]:
        """Server-side copy inside GCS bucket (avoids downloading/re-uploading multi-MB MP4s)."""
        clean_src = _validate_stored_filename(stored_filename)
        new_name = _generate_uuid_filename(ext)
        bucket = self._get_bucket()
        src_blob = bucket.blob(self._blob_name(clean_src))
        dst_blob_name = self._blob_name(new_name)
        try:
            copied = bucket.copy_blob(src_blob, bucket, new_name=dst_blob_name, timeout=GCS_BACKUP_TIMEOUT_SEC)
            size = int(getattr(copied, "size", 0) or 0)
            if size <= 0:
                copied.reload(timeout=30)
                size = int(copied.size or 0)
            return new_name, size
        except Exception as exc:
            if self._is_not_found(exc):
                raise FileNotFoundError("Media object missing from GCS bucket.") from exc
            raise

    def _backup_blob_name(self, backup_id: str) -> str:
        clean = validate_backup_id(backup_id)
        return f"backups/{clean}.zip"

    def put_backup_bytes(self, raw_bytes: bytes, backup_id: Optional[str] = None) -> str:
        bid = validate_backup_id(backup_id) if backup_id else uuid.uuid4().hex
        blob = self._get_bucket().blob(self._backup_blob_name(bid))
        blob.chunk_size = GCS_BACKUP_CHUNK_SIZE
        blob.upload_from_string(
            raw_bytes,
            content_type="application/zip",
            timeout=GCS_BACKUP_TIMEOUT_SEC,
        )
        return bid

    def put_backup_file(self, src_path: Path, backup_id: Optional[str] = None) -> str:
        bid = validate_backup_id(backup_id) if backup_id else uuid.uuid4().hex
        blob = self._get_bucket().blob(self._backup_blob_name(bid))
        blob.chunk_size = GCS_BACKUP_CHUNK_SIZE
        blob.upload_from_filename(
            str(src_path),
            content_type="application/zip",
            timeout=GCS_BACKUP_TIMEOUT_SEC,
        )
        return bid

    def get_backup_bytes(self, backup_id: str) -> bytes:
        blob = self._get_bucket().blob(self._backup_blob_name(backup_id))
        try:
            return blob.download_as_bytes(timeout=GCS_BACKUP_TIMEOUT_SEC)
        except Exception as exc:
            if self._is_not_found(exc):
                raise FileNotFoundError("Backup archive missing from GCS bucket.") from exc
            raise

    @contextmanager
    def backup_local_copy(self, backup_id: str) -> Iterator[Path]:
        clean = validate_backup_id(backup_id)
        blob = self._get_bucket().blob(self._backup_blob_name(clean))
        tmp_dir = Path(tempfile.mkdtemp(prefix="storycraft_gcs_bak_"))
        tmp_path = tmp_dir / f"{clean}.zip"
        try:
            try:
                blob.download_to_filename(str(tmp_path), timeout=GCS_BACKUP_TIMEOUT_SEC)
            except Exception as exc:
                if self._is_not_found(exc):
                    raise FileNotFoundError("Backup archive missing from GCS bucket.") from exc
                raise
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

    def list_backup_ids(self) -> list[str]:
        bucket = self._get_bucket()
        found: list[tuple[float, str]] = []
        for blob in bucket.list_blobs(prefix="backups/"):
            name = os.path.basename(blob.name or "")
            if name.endswith(".zip"):
                stem = name[:-4]
                if SAFE_BACKUP_ID_RE.match(stem):
                    ts = blob.updated.timestamp() if getattr(blob, "updated", None) else 0.0
                    found.append((ts, stem))
        found.sort(reverse=True)
        return [bid for _, bid in found]

    def delete_backup(self, backup_id: str) -> None:
        blob = self._get_bucket().blob(self._backup_blob_name(backup_id))
        try:
            blob.delete()
        except Exception as exc:
            if not self._is_not_found(exc):
                raise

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
