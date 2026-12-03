"""Authenticated private media delivery (Local Vault or GCS with stable HTTP Range streaming) and SSE event streaming."""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from email.utils import formatdate
from pathlib import Path
from typing import Iterator, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from app.security import (
    SAFE_MEDIA_FILENAME_RE,
    SessionRecord,
    rate_limiter,
    require_authenticated_session,
    require_media_access,
    require_project_access,
    resolve_safe_media_path,
)
from app.services.jobs import job_manager
from app.services.storage import LocalMediaStorage, get_media_storage

router = APIRouter(tags=["media"])

MEDIA_RANGE_CHUNK_BYTES = 8 * 1024 * 1024  # 8 MB open-ended chunk for instant clip playback & safe Cloud Run sizing
MEDIA_MAX_RANGE_BYTES = 16 * 1024 * 1024  # 16 MB safety cap per single HTTP 206 slice (<32 MiB Cloud Run limit)
MEDIA_STREAM_IO_CHUNK_BYTES = 64 * 1024  # 64 KB disk streaming block size
_DEFAULT_IMMUTABLE_TS = 1704067200.0  # 2024-01-01T00:00:00Z fallback when media.created_at is absent
_SINGLE_BYTE_RANGE_RE = re.compile(r"^\s*bytes=(\d*)-(\d*)\s*$", re.IGNORECASE)


class UnsatisfiableRangeError(ValueError):
    """Raised when an HTTP Range header requests bytes outside [0, total_size - 1]."""


def _format_media_last_modified(created_at: object) -> str:
    """Return a deterministic RFC 9110 Last-Modified date for an immutable media record."""
    ts = _DEFAULT_IMMUTABLE_TS
    if isinstance(created_at, (int, float)) and created_at > 0:
        ts = float(created_at)
    elif isinstance(created_at, str) and created_at.strip():
        raw = created_at.strip()
        try:
            ts = float(raw)
        except ValueError:
            try:
                dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                ts = dt.timestamp()
            except ValueError:
                ts = _DEFAULT_IMMUTABLE_TS
    return formatdate(ts, usegmt=True)


def _if_range_matches(if_range_header: str, *, etag: str, last_modified: str) -> bool:
    """Evaluate RFC 9110 If-Range against immutable ETag and Last-Modified validators."""
    clean = (if_range_header or "").strip()
    if not clean:
        return True
    if clean.startswith("W/"):
        return False
    return clean == etag or clean == last_modified


def _iter_file_slice(path: Path, start: int, length: int) -> Iterator[bytes]:
    """Stream an exact `[start, start + length)` byte slice from disk in bounded chunks."""
    remaining = length
    with path.open("rb") as fh:
        fh.seek(start)
        while remaining > 0:
            chunk = fh.read(min(MEDIA_STREAM_IO_CHUNK_BYTES, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _parse_http_range(
    range_header: str,
    total_size: int,
    *,
    default_open_chunk: Optional[int] = None,
    max_chunk: Optional[int] = None,
) -> Optional[tuple[int, int]]:
    """Parse a single RFC 9110 `Range: bytes=...` header into an inclusive `(start, end)` pair.

    Returns `None` when the header does not use a single `bytes=` specifier (so the server falls back to 200 OK).
    Raises `UnsatisfiableRangeError` when the byte bounds cannot be satisfied for `total_size`.
    """
    eff_open_chunk = MEDIA_RANGE_CHUNK_BYTES if default_open_chunk is None else default_open_chunk
    eff_max_chunk = MEDIA_MAX_RANGE_BYTES if max_chunk is None else max_chunk
    raw = (range_header or "").strip()
    if not raw:
        return None
    match = _SINGLE_BYTE_RANGE_RE.match(raw)
    if not match:
        return None
    start_str, end_str = match.group(1), match.group(2)
    if not start_str and not end_str:
        return None
    if total_size <= 0:
        raise UnsatisfiableRangeError("Empty resource has no satisfiable byte range.")

    if not start_str:
        # Suffix range: bytes=-N (last N bytes)
        suffix = int(end_str)
        if suffix <= 0:
            raise UnsatisfiableRangeError("Suffix range length must be positive.")
        start = max(0, total_size - suffix)
        end = total_size - 1
    else:
        start = int(start_str)
        if start >= total_size:
            raise UnsatisfiableRangeError("Requested start offset exceeds media length.")
        if end_str:
            end = min(int(end_str), total_size - 1)
            if end < start:
                raise UnsatisfiableRangeError("Requested end offset precedes start offset.")
        else:
            # Open-ended range (e.g. browser initial `bytes=0-` or seek `bytes=4194304-`)
            end = min(total_size - 1, start + max(1, eff_open_chunk) - 1)

    if (end - start + 1) > eff_max_chunk:
        end = start + eff_max_chunk - 1
    return start, end


def _serve_disk_media(
    file_path: Path,
    *,
    media_id: str,
    mime_type: str,
    created_at: object,
    request: Request,
    base_headers: dict[str, str],
) -> Response:
    """Serve a local or SSD-cached media file with stable ETag/Last-Modified and bounded HTTP 206 ranges."""
    total_size = file_path.stat().st_size
    etag_val = f'"{media_id}-{total_size}"'
    last_modified = _format_media_last_modified(created_at)
    headers = {
        **base_headers,
        "ETag": etag_val,
        "Last-Modified": last_modified,
    }

    is_head = request.method.upper() == "HEAD"
    if is_head:
        return Response(
            content=b"",
            status_code=200,
            media_type=mime_type,
            headers={**headers, "Content-Length": str(total_size)},
        )

    range_header = (request.headers.get("range") or "").strip()
    if_range_header = (request.headers.get("if-range") or "").strip()
    if range_header and _if_range_matches(if_range_header, etag=etag_val, last_modified=last_modified):
        try:
            parsed_range = _parse_http_range(range_header, total_size)
        except UnsatisfiableRangeError:
            return Response(
                status_code=416,
                headers={**headers, "Content-Range": f"bytes */{total_size}"},
            )
        if parsed_range is not None:
            start, end = parsed_range
            length = end - start + 1
            return StreamingResponse(
                _iter_file_slice(file_path, start, length),
                status_code=206,
                media_type=mime_type,
                headers={
                    **headers,
                    "Content-Range": f"bytes {start}-{end}/{total_size}",
                    "Content-Length": str(length),
                },
            )

    return FileResponse(
        path=str(file_path),
        media_type=mime_type,
        headers=headers,
    )


@router.api_route("/api/media/{media_id}", methods=["GET", "HEAD"])
def serve_private_media(
    media_id: str,
    request: Request,
    download: bool = Query(default=False),
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "media", 600)
    media = require_media_access(media_id, session)

    stored_name = os.path.basename(media["stored_filename"] or "")
    if stored_name != media["stored_filename"] or not SAFE_MEDIA_FILENAME_RE.match(stored_name):
        raise HTTPException(status_code=400, detail="Invalid media identifier.")

    mime_type = str(media.get("mime_type") or "application/octet-stream")
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=300",
        "Accept-Ranges": "bytes",
    }
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{stored_name}"'

    storage = get_media_storage()
    if isinstance(storage, LocalMediaStorage):
        safe_path = resolve_safe_media_path(stored_name, media_root=storage.root)
        if not safe_path.exists():
            raise HTTPException(status_code=404, detail="Media file missing from storage.")
        return _serve_disk_media(
            safe_path,
            media_id=media_id,
            mime_type=mime_type,
            created_at=media.get("created_at"),
            request=request,
            base_headers=headers,
        )

    # Fast local SSD cache hit for GCS-backed media: stable ETag/Last-Modified + <1ms HTTP 206 streaming!
    if hasattr(storage, "get_cached_local_path"):
        cached_path = storage.get_cached_local_path(stored_name)
        if cached_path is not None and cached_path.exists():
            return _serve_disk_media(
                cached_path,
                media_id=media_id,
                mime_type=mime_type,
                created_at=media.get("created_at"),
                request=request,
                base_headers=headers,
            )

    is_head = request.method.upper() == "HEAD"
    range_header = (request.headers.get("range") or "").strip()
    if_range_header = (request.headers.get("if-range") or "").strip()
    is_streamable_media = mime_type.startswith("video/") or mime_type.startswith("audio/")
    last_modified = _format_media_last_modified(media.get("created_at"))
    headers["Last-Modified"] = last_modified

    if is_head or range_header:
        total_size = int(media.get("byte_size") or 0)
        size_from_gcs = False
        if total_size <= 0:
            try:
                total_size = storage.get_size(stored_name)
                size_from_gcs = True
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail="Media object missing from cloud storage.")

        etag_val = f'"{media_id}-{total_size}"'
        headers["ETag"] = etag_val

        if is_head:
            return Response(
                content=b"",
                status_code=200,
                media_type=mime_type,
                headers={**headers, "Content-Length": str(total_size)},
            )

        # Warm the bounded local SSD cache in the background on first video/audio Range request so subsequent scrubs hit <1ms disk streaming!
        if is_streamable_media and hasattr(storage, "warm_cache_async"):
            storage.warm_cache_async(stored_name, expected_size=total_size)

        if _if_range_matches(if_range_header, etag=etag_val, last_modified=last_modified):
            try:
                parsed_range = _parse_http_range(range_header, total_size)
            except UnsatisfiableRangeError:
                if not size_from_gcs:
                    try:
                        total_size = storage.get_size(stored_name)
                        size_from_gcs = True
                        etag_val = f'"{media_id}-{total_size}"'
                        headers["ETag"] = etag_val
                    except FileNotFoundError:
                        raise HTTPException(status_code=404, detail="Media object missing from cloud storage.")
                    try:
                        parsed_range = _parse_http_range(range_header, total_size)
                    except UnsatisfiableRangeError:
                        return Response(
                            status_code=416,
                            headers={**headers, "Content-Range": f"bytes */{total_size}"},
                        )
                else:
                    return Response(
                        status_code=416,
                        headers={**headers, "Content-Range": f"bytes */{total_size}"},
                    )

            if parsed_range is not None:
                start, end = parsed_range
                try:
                    chunk = storage.get_byte_range(stored_name, start, end)
                except FileNotFoundError:
                    raise HTTPException(status_code=404, detail="Media object missing from cloud storage.")
                except Exception as exc:
                    if getattr(exc, "code", None) == 416:
                        try:
                            total_size = storage.get_size(stored_name)
                        except FileNotFoundError:
                            raise HTTPException(status_code=404, detail="Media object missing from cloud storage.")
                        return Response(
                            status_code=416,
                            headers={**headers, "Content-Range": f"bytes */{total_size}"},
                        )
                    raise
                if not chunk:
                    return Response(
                        status_code=416,
                        headers={**headers, "Content-Range": f"bytes */{total_size}"},
                    )
                actual_end = start + len(chunk) - 1
                return Response(
                    content=chunk,
                    status_code=206,
                    media_type=mime_type,
                    headers={
                        **headers,
                        "Content-Range": f"bytes {start}-{actual_end}/{total_size}",
                        "Content-Length": str(len(chunk)),
                    },
                )

    try:
        blob_bytes = storage.get_bytes(stored_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Media object missing from cloud storage.")

    headers["ETag"] = f'"{media_id}-{len(blob_bytes)}"'
    return Response(
        content=blob_bytes,
        status_code=200,
        media_type=mime_type,
        headers={**headers, "Content-Length": str(len(blob_bytes))},
    )


@router.get("/api/projects/{project_id}/events")
async def stream_project_events(
    project_id: str,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    require_project_access(project_id, session, write=False)
    return StreamingResponse(
        job_manager.stream_events(project_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
