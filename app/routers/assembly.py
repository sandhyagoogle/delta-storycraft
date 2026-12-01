"""Stage 5 Final Film Assembly routes."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request

from app.db import db
from app.models import AssembleFilmRequest
from app.security import SessionRecord, rate_limiter, require_authenticated_session, validate_uuid
from app.services.assembler import assemble_project_film
from app.services.jobs import job_manager

router = APIRouter(prefix="/api/projects/{project_id}", tags=["assembly"])


@router.post("/assemble")
async def trigger_assemble_film(
    project_id: str,
    body: AssembleFilmRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    scenes = [s for s in db.list_scenes(project_id) if s.get("video_media_id")]
    if not scenes:
        raise HTTPException(status_code=400, detail="Generate at least one scene video before assembling the film.")

    async def _run(job_id: str):
        u = db.update_job(job_id, progress_pct=20, message=f"Stitching {len(scenes)} scenes + mixing locked narrator audio...")
        if u:
            await job_manager.publish(project_id, "job_update", u)
        return await asyncio.to_thread(
            assemble_project_film,
            project_id,
            ambient_duck_db=body.ambient_duck_db,
            crossfade_sec=body.crossfade_sec,
            include_subtitles=body.include_subtitles,
        )

    job = job_manager.spawn(
        project_id=project_id,
        job_type="assemble_film",
        target_id=project_id,
        initial_message="Assembling final MP4 film & subtitles...",
        coro_factory=_run,
    )
    return {"job": job}
