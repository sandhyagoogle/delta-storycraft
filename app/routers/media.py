"""Authenticated private media delivery (Local Vault or GCS) and SSE event streaming."""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from app.db import db
from app.security import (
    SAFE_MEDIA_FILENAME_RE,
    SessionRecord,
    rate_limiter,
    require_authenticated_session,
    resolve_safe_media_path,
    validate_uuid,
)
from app.services.jobs import job_manager
from app.services.storage import LocalMediaStorage, get_media_storage

router = APIRouter(tags=["media"])


@router.get("/api/media/{media_id}")
async def serve_private_media(
    media_id: str,
    request: Request,
    download: bool = Query(default=False),
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(media_id, "media_id")
    rate_limiter.check(request.client.host if request.client else "local", "media", 240)
    media = db.get_media_file(media_id)
    if not media:
        raise HTTPException(status_code=404, detail="Media asset not found.")

    stored_name = os.path.basename(media["stored_filename"] or "")
    if stored_name != media["stored_filename"] or not SAFE_MEDIA_FILENAME_RE.match(stored_name):
        raise HTTPException(status_code=400, detail="Invalid media identifier.")

    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=300",
    }
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{stored_name}"'

    storage = get_media_storage()
    if isinstance(storage, LocalMediaStorage):
        safe_path = resolve_safe_media_path(stored_name, media_root=storage.root)
        if not safe_path.exists():
            raise HTTPException(status_code=404, detail="Media file missing from storage.")
        return FileResponse(
            path=str(safe_path),
            media_type=media["mime_type"],
            headers=headers,
        )

    try:
        blob_bytes = storage.get_bytes(stored_name)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Media object missing from cloud storage.")

    return Response(content=blob_bytes, media_type=media["mime_type"], headers=headers)


@router.get("/api/projects/{project_id}/events")
async def stream_project_events(
    project_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")
    return StreamingResponse(
        job_manager.stream_events(project_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
