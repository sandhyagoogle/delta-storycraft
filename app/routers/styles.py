"""Stage 2 Styles Setup routes: Visual Style (Prompt / Image / Video) & Temporal Style (Prompt / Video)."""

from __future__ import annotations

import asyncio
from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Request, UploadFile

from app.config import MAX_VIDEO_UPLOAD_BYTES
from app.db import db
from app.models import GenerateStyleRequest, SuggestStylesRequest, UpdateStylesRequest
from app.security import (
    SessionRecord,
    rate_limiter,
    require_authenticated_session,
    require_project_write,
    validate_uuid,
)
from app.services.jobs import job_manager
from app.services.style_studio import (
    generate_audio_style_from_prompt,
    generate_music_style_from_prompt,
    generate_temporal_style_from_prompt,
    generate_visual_style_from_prompt,
    suggest_styles_from_story,
    update_project_styles,
    upload_style_reference,
)

router = APIRouter(
    prefix="/api/projects/{project_id}/styles",
    tags=["styles"],
    dependencies=[Depends(require_project_write)],
)


@router.post("/suggest")
async def suggest_story_styles(
    project_id: str,
    request: Request,
    body: Optional[SuggestStylesRequest] = Body(default=None),
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")

    req = body or SuggestStylesRequest()
    return await asyncio.to_thread(
        suggest_styles_from_story,
        project_id,
        target=req.target,
        feedback=req.feedback,
        different_angle=req.different_angle,
    )


@router.post("/update")
async def update_styles(
    project_id: str,
    body: UpdateStylesRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")

    result = await asyncio.to_thread(
        update_project_styles,
        project_id,
        visual_prompt=body.visual_prompt,
        temporal_prompt=body.temporal_prompt,
        audio_prompt=body.audio_prompt,
        narrator_voice=body.narrator_voice,
        narration_mode=body.narration_mode,
        temporal_use_visual_video=body.temporal_use_visual_video,
        music_enabled=body.music_enabled,
        music_prompt=body.music_prompt,
        music_instrumental=body.music_instrumental,
        music_model_tier=body.music_model_tier,
        music_use_style_key_ref=body.music_use_style_key_ref,
        clear_visual_media=body.clear_visual_media,
        clear_temporal_media=body.clear_temporal_media,
        clear_audio_media=body.clear_audio_media,
        clear_music_media=body.clear_music_media,
        lock_styles=body.lock_styles,
    )
    return result


@router.post("/generate")
async def trigger_generate_style(
    project_id: str,
    body: GenerateStyleRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 30)
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")

    if body.target == "visual":
        fast_img = body.image_quality == "fast"

        async def _run_visual(job_id: str):
            u = db.update_job(job_id, progress_pct=35, message="Generating Visual Style preview...")
            if u:
                await job_manager.publish(project_id, "job_update", u)
            return await asyncio.to_thread(
                generate_visual_style_from_prompt,
                project_id,
                body.prompt,
                fast_image=fast_img,
            )

        job = job_manager.spawn(
            project_id=project_id,
            job_type="style_visual_generate",
            target_id=None,
            initial_message="Generating Visual Style preview...",
            coro_factory=_run_visual,
        )
        return {"job": job}

    if body.target == "audio":
        async def _run_audio(job_id: str):
            u = db.update_job(job_id, progress_pct=35, message="Generating Audio Style preview...")
            if u:
                await job_manager.publish(project_id, "job_update", u)
            return await asyncio.to_thread(
                generate_audio_style_from_prompt,
                project_id,
                body.prompt,
                narrator_voice=body.narrator_voice,
            )

        job = job_manager.spawn(
            project_id=project_id,
            job_type="style_audio_generate",
            target_id=None,
            initial_message="Generating Audio Style preview...",
            coro_factory=_run_audio,
        )
        return {"job": job}

    if body.target == "music":
        async def _run_music(job_id: str):
            u = db.update_job(
                job_id,
                progress_pct=25,
                message="Composing Film Music Score with Lyria 3...",
            )
            if u:
                await job_manager.publish(project_id, "job_update", u)
            return await asyncio.to_thread(
                generate_music_style_from_prompt,
                project_id,
                body.prompt,
                instrumental=body.music_instrumental,
                model_tier=body.music_model_tier,
                use_style_key_ref=body.music_use_style_key_ref,
            )

        job = job_manager.spawn(
            project_id=project_id,
            job_type="style_music_generate",
            target_id=None,
            initial_message="Composing Film Music Score with Lyria...",
            coro_factory=_run_music,
        )
        return {"job": job}

    async def _run_temporal(job_id: str):
        u = db.update_job(
            job_id,
            progress_pct=30,
            message=f"Generating {body.duration_sec}s Temporal Style motion preview...",
        )
        if u:
            await job_manager.publish(project_id, "job_update", u)
        return await asyncio.to_thread(
            generate_temporal_style_from_prompt,
            project_id,
            body.prompt,
            duration_sec=body.duration_sec,
        )

    job = job_manager.spawn(
        project_id=project_id,
        job_type="style_temporal_generate",
        target_id=None,
        initial_message="Generating Temporal Style motion preview...",
        coro_factory=_run_temporal,
    )
    return {"job": job}


@router.post("/upload")
async def upload_style_media(
    project_id: str,
    request: Request,
    target: Literal["visual", "temporal", "audio", "music", "both"] = Query(...),
    file: UploadFile = File(...),
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 20)
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")

    raw = await file.read(MAX_VIDEO_UPLOAD_BYTES + 1)
    result = await asyncio.to_thread(
        upload_style_reference,
        project_id,
        target,
        raw,
        file.filename or "style_reference.mp4",
    )
    return result
