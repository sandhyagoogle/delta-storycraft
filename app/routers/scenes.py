"""Stage 4 Scene Production, Locked TTS, Omni 1.2 Flash R2V, and Reject-to-Learn routes."""

from __future__ import annotations

import asyncio
import json

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile

from app.config import MAX_MUSIC_UPLOAD_BYTES
from app.db import db
from app.models import (
    ApplySceneQAFeedbackRequest,
    CaptureAnchorFrameRequest,
    CaptureMasterPlateFromShotRequest,
    FixRenderErrorRequest,
    GenerateSceneMusicRequest,
    ReportSceneIssueRequest,
    StageMasterPlateRequest,
    TightenNarrationRequest,
    UpdateSceneRequest,
    UpdateStorySceneRequest,
)
from app.security import (
    SessionRecord,
    rate_limiter,
    require_authenticated_session,
    require_project_write,
    validate_uuid,
)
from app.services.jobs import job_manager
from app.services.planner import diagnose_and_patch_scene_failure
from app.services.prompt_compiler import (
    compute_recommended_duration,
    evaluate_narration_fit,
    resolve_scene_audio_mode,
)
from app.services.scene_studio import (
    _invalidate_stale_final_cut,
    apply_scene_qa_feedback,
    attach_scene_audio_fit,
    capture_shot_anchor_frame,
    capture_story_scene_master_plate_from_shot,
    fix_scene_from_render_error,
    generate_scene_music,
    generate_scene_tts,
    generate_scene_video,
    recompile_scene,
    run_scene_video_qa,
    stage_story_scene_master_plate,
    tighten_scene_narration,
    upload_scene_music,
)
from app.services.style_studio import get_normalized_style_config

router = APIRouter(
    prefix="/api/projects/{project_id}/scenes",
    tags=["scenes"],
    dependencies=[Depends(require_project_write)],
)


@router.post("/story-scenes/{story_scene_id}/update")
async def update_story_scene_route(
    project_id: str,
    story_scene_id: str,
    body: UpdateStorySceneRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Update a dramatic Story Scene's title, set asset, blocking notes, or lighting state and recompile child shots."""
    validate_uuid(project_id, "project_id")
    validate_uuid(story_scene_id, "story_scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    ss = db.get_story_scene(story_scene_id)
    if not ss or ss["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Story Scene not found.")

    fields = body.model_dump(exclude_none=True)
    if fields.pop("clear_master_plate", False):
        fields["master_plate_media_id"] = None
    if "location_asset_id" in fields:
        loc_id = str(fields["location_asset_id"] or "").strip()
        if not loc_id:
            fields["location_asset_id"] = None
        else:
            validate_uuid(loc_id, "location_asset_id")
            loc_asset = db.get_asset(loc_id)
            if not loc_asset or loc_asset["project_id"] != project_id or loc_asset.get("kind") != "location":
                raise HTTPException(status_code=400, detail="Location asset not found in this project.")
            fields["location_asset_id"] = loc_id

    updated_ss = db.update_story_scene(story_scene_id, **fields)
    for sh in db.list_scenes(project_id):
        if sh.get("story_scene_id") == story_scene_id:
            recompile_scene(project_id, sh["id"])
    raw_scenes = db.list_scenes(project_id)
    scenes_enriched = [
        attach_scene_audio_fit(sc, previous_scene=(raw_scenes[i - 1] if i > 0 else None))
        for i, sc in enumerate(raw_scenes)
    ]
    await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})
    return {
        "story_scene": updated_ss,
        "scenes": scenes_enriched,
    }


@router.post("/story-scenes/{story_scene_id}/stage-master-plate")
async def trigger_stage_master_plate(
    project_id: str,
    story_scene_id: str,
    request: Request,
    body: Optional[StageMasterPlateRequest] = None,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Generate a Nano Banana Pro Scene Master Blocking Plate anchoring constant set & character staging."""
    validate_uuid(project_id, "project_id")
    validate_uuid(story_scene_id, "story_scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    ss = db.get_story_scene(story_scene_id)
    if not ss or ss["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Story Scene not found.")

    req = body or StageMasterPlateRequest()

    async def _run(job_id: str):
        u = db.update_job(
            job_id,
            progress_pct=25,
            message=f"Staging Master Blocking Plate for Scene {ss['scene_number']} ({ss['title']})...",
        )
        if u:
            await job_manager.publish(project_id, "job_update", u)
        return await asyncio.to_thread(
            stage_story_scene_master_plate,
            project_id,
            story_scene_id,
            blocking_notes=req.blocking_notes,
            lighting_state=req.lighting_state,
            image_quality=req.image_quality,
        )

    job = job_manager.spawn(
        project_id=project_id,
        job_type="stage_master_plate",
        target_id=story_scene_id,
        initial_message=f"Queued Master Blocking Plate for Scene {ss['scene_number']}: {ss['title']}",
        coro_factory=_run,
    )
    return {"job": job}


@router.post("/story-scenes/{story_scene_id}/capture-master-plate")
async def capture_story_scene_master_plate_route(
    project_id: str,
    story_scene_id: str,
    body: CaptureMasterPlateFromShotRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Capture a paused (or sharpest) frame from a rendered shot, upscale crisp to 2K, and lock as the Scene Master Plate."""
    validate_uuid(project_id, "project_id")
    validate_uuid(story_scene_id, "story_scene_id")
    validate_uuid(body.source_scene_id, "source_scene_id")
    if body.also_bind_scene_id:
        validate_uuid(body.also_bind_scene_id, "also_bind_scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    ss = db.get_story_scene(story_scene_id)
    if not ss or ss["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Story Scene not found.")

    try:
        res = await asyncio.to_thread(
            capture_story_scene_master_plate_from_shot,
            project_id,
            story_scene_id,
            source_scene_id=body.source_scene_id,
            timestamp_sec=body.timestamp_sec,
            auto_pick=body.auto_pick,
            upscale=body.upscale,
            also_bind_scene_id=body.also_bind_scene_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})
    return res


@router.post("/{scene_id}/capture-anchor-frame")
async def capture_scene_anchor_frame_route(
    project_id: str,
    scene_id: str,
    request: Request,
    body: Optional[CaptureAnchorFrameRequest] = None,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Extract a specific timestamp (or auto-picked sharp) frame from a rendered shot, upscale crisp to 2K, and bind it as the anchor frame."""
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 40)
    scene = db.get_scene(scene_id)
    if not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")

    req = body or CaptureAnchorFrameRequest()
    if req.source_scene_id:
        validate_uuid(req.source_scene_id, "source_scene_id")
        src = db.get_scene(req.source_scene_id)
        if not src or src["project_id"] != project_id:
            raise HTTPException(status_code=404, detail="Source shot not found in this project.")

    try:
        res = await asyncio.to_thread(
            capture_shot_anchor_frame,
            project_id,
            scene_id,
            source_scene_id=req.source_scene_id,
            timestamp_sec=req.timestamp_sec,
            auto_pick=req.auto_pick,
            clear=req.clear,
            upscale=req.upscale,
            set_as_master_plate=req.set_as_master_plate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})
    return res


@router.post("/{scene_id}/update")
async def update_scene(
    project_id: str,
    scene_id: str,
    body: UpdateSceneRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 80)
    scene = db.get_scene(scene_id)
    if not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")

    fields = body.model_dump(exclude_none=True)
    clear_music = bool(fields.pop("clear_music_media", False))
    clear_anchor = bool(fields.pop("clear_anchor_frame", False))
    if clear_anchor:
        fields["anchor_frame_media_id"] = None
        fields["anchor_timestamp_sec"] = None
    if "story_scene_id" in fields:
        raw_ssid = str(fields["story_scene_id"] or "").strip()
        if not raw_ssid:
            fields["story_scene_id"] = None
        else:
            validate_uuid(raw_ssid, "story_scene_id")
            ss_target = db.get_story_scene(raw_ssid)
            if not ss_target or ss_target["project_id"] != project_id:
                raise HTTPException(status_code=400, detail="Story Scene not found in this project.")
            fields["story_scene_id"] = raw_ssid

    mix_changed = clear_music or any(
        k in fields
        for k in (
            "audio_mode",
            "music_source",
            "music_offset_sec",
            "music_gain_db",
            "video_audio_gain_db",
        )
    )
    if clear_music:
        fields["music_media_id"] = None
        fields["music_duration_sec"] = None
        if fields.get("music_source") is None and scene.get("music_source") == "scene_cue":
            fields["music_source"] = "film_score"

    if "music_offset_sec" in fields and (fields["music_offset_sec"] is None or float(fields["music_offset_sec"]) < 0.0):
        fields["music_offset_sec"] = -1.0

    if "asset_ids" in fields:
        # Validate every supplied asset ID belongs to this project
        valid_ids = {a["id"] for a in db.list_assets(project_id) if a["kind"] != "style_key"}
        clean_ids = [aid for aid in fields.pop("asset_ids") if aid in valid_ids][:5]
        fields["asset_ids_json"] = json.dumps(clean_ids)

    # If switching to non-narration audio mode, clear stale TTS audio so it never overlaps
    if fields.get("audio_mode") in ("music_action", "ambient_only", "dialogue"):
        fields["tts_media_id"] = None
        fields["tts_duration_sec"] = None

    # If narration text changed, clear stale TTS audio so old duration/speech never lingers
    effective_action = fields.get("action_prompt", scene.get("action_prompt") or "")
    effective_narr = fields.get("narration_text", scene.get("narration_text") or "").strip()
    if "narration_text" in fields:
        new_narr = fields["narration_text"].strip()
        old_narr = (scene.get("narration_text") or "").strip()
        if new_narr != old_narr:
            fields["tts_media_id"] = None
            fields["tts_duration_sec"] = None
            if not scene.get("video_media_id") and "duration_sec" not in fields:
                fields["duration_sec"] = compute_recommended_duration(new_narr, action_prompt=effective_action)
    elif "action_prompt" in fields and not effective_narr and not scene.get("video_media_id") and "duration_sec" not in fields:
        fields["duration_sec"] = compute_recommended_duration("", action_prompt=effective_action)

    db.update_scene(scene_id, **fields)
    if mix_changed:
        _invalidate_stale_final_cut(project_id)
    bundle = recompile_scene(project_id, scene_id)
    all_shots = db.list_scenes(project_id)
    prev_sc = next(
        (sc for sc in all_shots if int(sc.get("scene_index") or 0) == int(bundle["scene"]["scene_index"]) - 1),
        None,
    )
    return {
        "scene": attach_scene_audio_fit(bundle["scene"], previous_scene=prev_sc),
        "warnings": bundle["compiled"].warnings,
    }


@router.post("/tighten-all")
async def trigger_tighten_all_overflowing_scenes(
    project_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Batch-tighten and re-voice every scene whose narration exceeds its video clip limit (or Omni's 15s cap)."""
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    style_cfg = get_normalized_style_config(project)
    narration_mode = ((style_cfg.get("audio") or {}).get("narration_mode") or "separate_tts").strip()
    revoice = narration_mode == "separate_tts"

    overflowing: list[dict] = []
    for sc in db.list_scenes(project_id):
        if resolve_scene_audio_mode(sc) != "narration":
            continue
        fit = evaluate_narration_fit(
            sc.get("narration_text") or "",
            duration_sec=int(sc.get("duration_sec") or 10),
            tts_duration_sec=sc.get("tts_duration_sec"),
            has_video=bool(sc.get("video_media_id")),
        )
        if fit["status"] == "overflow":
            overflowing.append(sc)

    if not overflowing:
        return {"message": "All scenes already fit comfortably within their video duration.", "job": None}

    queued_ids = [sc["id"] for sc in overflowing]
    running_ids: list[str] = []
    completed_ids: list[str] = []
    failed_ids: list[str] = []
    initial_meta = {
        "queued_ids": list(queued_ids),
        "running_ids": [],
        "completed_ids": [],
        "failed_ids": [],
        "total": len(overflowing),
    }

    async def _run(job_id: str):
        total = len(overflowing)
        sem = asyncio.Semaphore(3)
        done_count = 0

        def _snap() -> dict:
            return {
                "queued_ids": list(queued_ids),
                "running_ids": list(running_ids),
                "completed_ids": list(completed_ids),
                "failed_ids": list(failed_ids),
                "total": total,
            }

        async def _one(sc: dict):
            nonlocal done_count
            sid = sc["id"]
            async with sem:
                if sid in queued_ids:
                    queued_ids.remove(sid)
                if sid not in running_ids:
                    running_ids.append(sid)
                u0 = db.update_job(
                    job_id,
                    progress_pct=max(10, int((done_count / max(1, total)) * 90)),
                    message=f"Tightening Scene {sc['scene_index']} narration ({done_count + 1}/{total})...",
                    meta=_snap(),
                )
                if u0:
                    await job_manager.publish(project_id, "job_update", u0)
                try:
                    await asyncio.to_thread(tighten_scene_narration, project_id, sid, revoice=revoice)
                    if sid in running_ids:
                        running_ids.remove(sid)
                    completed_ids.append(sid)
                except Exception:
                    if sid in running_ids:
                        running_ids.remove(sid)
                    failed_ids.append(sid)
                done_count += 1
                u1 = db.update_job(
                    job_id,
                    progress_pct=int((done_count / max(1, total)) * 95),
                    message=f"Tightened {len(completed_ids)}/{total} overflowing scenes...",
                    meta=_snap(),
                )
                if u1:
                    await job_manager.publish(project_id, "job_update", u1)
                await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

        await asyncio.gather(*[_one(sc) for sc in overflowing])
        summary = (
            f"Tightened {len(completed_ids)}/{total} scenes ({len(failed_ids)} failed)"
            if failed_ids
            else f"Tightened all {total} scenes — ready to render cleanly within 15s"
        )
        return {"message": summary, "meta": _snap()}

    job = job_manager.spawn(
        project_id=project_id,
        job_type="tighten_batch",
        target_id=None,
        initial_message=f"Tightening {len(overflowing)} overflowing scene narrations to fit <= 15s...",
        coro_factory=_run,
        initial_meta=initial_meta,
    )
    return {"job": job}


@router.post("/{scene_id}/fix-render-error")
async def trigger_fix_scene_render_error(
    project_id: str,
    scene_id: str,
    request: Request,
    body: Optional[FixRenderErrorRequest] = None,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Diagnose a failed video render error, fix the scene prompt/references, and optionally re-render immediately."""
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    scene = db.get_scene(scene_id)
    if not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")
    req = body or FixRenderErrorRequest()
    try:
        fix_res = await asyncio.to_thread(
            fix_scene_from_render_error,
            project_id,
            scene_id,
            error_message=req.error_message,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    job = None
    if req.regenerate_immediately:
        async def _regen(job_id: str):
            u = db.update_job(
                job_id,
                progress_pct=25,
                message=f"Rendering Scene {scene['scene_index']} with fixed prompt...",
            )
            if u:
                await job_manager.publish(project_id, "job_update", u)
            return await asyncio.to_thread(generate_scene_video, project_id, scene_id)

        job = job_manager.spawn(
            project_id=project_id,
            job_type="scene_video",
            target_id=scene_id,
            initial_message=f"Queued Scene {scene['scene_index']} render with error-fixed prompt",
            coro_factory=_regen,
        )
    return {**fix_res, "job": job}


@router.post("/{scene_id}/tighten-narration")
async def trigger_tighten_scene_narration(
    project_id: str,
    scene_id: str,
    request: Request,
    body: Optional[TightenNarrationRequest] = None,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Condense an overflowing scene narration so voiceover fits comfortably inside the clip duration."""
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 25)
    scene = db.get_scene(scene_id)
    if not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")
    req = body or TightenNarrationRequest()
    try:
        return await asyncio.to_thread(
            tighten_scene_narration,
            project_id,
            scene_id,
            target_duration_sec=req.target_duration_sec,
            revoice=req.revoice,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{scene_id}/tts")
async def trigger_scene_tts(
    project_id: str,
    scene_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 30)
    scene = db.get_scene(scene_id)
    if not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")

    result = await asyncio.to_thread(generate_scene_tts, project_id, scene_id)
    return result


@router.post("/{scene_id}/music")
async def trigger_scene_music(
    project_id: str,
    scene_id: str,
    request: Request,
    body: Optional[GenerateSceneMusicRequest] = None,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Generate a custom per-scene Lyria 3 music cue as a separate audio stem."""
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    scene = db.get_scene(scene_id)
    if not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")

    req = body or GenerateSceneMusicRequest()

    async def _run(job_id: str):
        u = db.update_job(
            job_id,
            progress_pct=25,
            message=f"Composing Lyria music cue for Scene {scene['scene_index']}...",
        )
        if u:
            await job_manager.publish(project_id, "job_update", u)
        return await asyncio.to_thread(
            generate_scene_music,
            project_id,
            scene_id,
            prompt=req.prompt,
            instrumental=req.instrumental,
            model_tier=req.model_tier,
            use_scene_visual_ref=req.use_scene_visual_ref,
        )

    job = job_manager.spawn(
        project_id=project_id,
        job_type="scene_music",
        target_id=scene_id,
        initial_message=f"Queued Lyria music cue for Scene {scene['scene_index']}",
        coro_factory=_run,
    )
    return {"job": job}


@router.post("/{scene_id}/music/upload")
async def upload_scene_music_route(
    project_id: str,
    scene_id: str,
    request: Request,
    file: UploadFile = File(...),
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Upload a custom MP3/WAV/M4A/OGG music cue for a specific scene without re-rendering video."""
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "upload", 20)
    scene = db.get_scene(scene_id)
    if not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")

    raw = await file.read(MAX_MUSIC_UPLOAD_BYTES + 1)
    if len(raw) > MAX_MUSIC_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Music file exceeds 25 MB limit.")
    result = await asyncio.to_thread(upload_scene_music, project_id, scene_id, raw, file.filename or "cue.mp3")
    await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})
    return result


@router.post("/tts-all")
async def trigger_all_tts(
    project_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    scenes = [
        sc
        for sc in db.list_scenes(project_id)
        if (sc.get("narration_text") or "").strip() and resolve_scene_audio_mode(sc) == "narration"
    ]
    if not scenes:
        return {"message": "No scenes in Narrator mode have voiceover text to voice.", "job": None}

    tts_queued = [sc["id"] for sc in scenes]
    tts_running: list[str] = []
    tts_completed: list[str] = []
    tts_failed: list[str] = []
    tts_initial_meta = {
        "queued_ids": list(tts_queued),
        "running_ids": [],
        "completed_ids": [],
        "failed_ids": [],
        "total": len(scenes),
    }

    async def _run(job_id: str):
        total = len(scenes)
        sem = asyncio.Semaphore(6)
        done_count = 0

        def _snap() -> dict:
            return {
                "queued_ids": list(tts_queued),
                "running_ids": list(tts_running),
                "completed_ids": list(tts_completed),
                "failed_ids": list(tts_failed),
                "total": total,
            }

        async def _voice_one(sc: dict):
            nonlocal done_count
            sid = sc["id"]
            async with sem:
                if sid in tts_queued:
                    tts_queued.remove(sid)
                if sid not in tts_running:
                    tts_running.append(sid)
                pct = max(5, int((done_count / max(1, total)) * 90))
                u = db.update_job(
                    job_id,
                    progress_pct=pct,
                    message=f"Voicing Scene {sc['scene_index']} ({done_count + 1}/{total})...",
                    meta=_snap(),
                )
                if u:
                    await job_manager.publish(project_id, "job_update", u)
                try:
                    await asyncio.to_thread(generate_scene_tts, project_id, sid)
                    if sid in tts_running:
                        tts_running.remove(sid)
                    tts_completed.append(sid)
                except Exception:
                    if sid in tts_running:
                        tts_running.remove(sid)
                    tts_failed.append(sid)
                done_count += 1
                u_done = db.update_job(
                    job_id,
                    progress_pct=int((done_count / max(1, total)) * 95),
                    message=f"Voiced {len(tts_completed)}/{total} scenes...",
                    meta=_snap(),
                )
                if u_done:
                    await job_manager.publish(project_id, "job_update", u_done)
                await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

        await asyncio.gather(*[_voice_one(sc) for sc in scenes])
        return {
            "message": f"Voiced {len(tts_completed)}/{total} scenes with locked voice '{project['narrator_voice']}'",
            "meta": _snap(),
        }

    job = job_manager.spawn(
        project_id=project_id,
        job_type="tts_batch",
        target_id=None,
        initial_message=f"Queued voiceovers for {len(scenes)} scenes with {project['narrator_voice']}...",
        coro_factory=_run,
        initial_meta=tts_initial_meta,
    )
    return {"job": job}


@router.post("/{scene_id}/generate")
async def trigger_scene_video(
    project_id: str,
    scene_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    scene = db.get_scene(scene_id)
    if not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")

    async def _run(job_id: str):
        u = db.update_job(
            job_id,
            progress_pct=25,
            message=f"Rendering Scene {scene['scene_index']} with Gemini Omni 1.2 Flash...",
        )
        if u:
            await job_manager.publish(project_id, "job_update", u)
        return await asyncio.to_thread(generate_scene_video, project_id, scene_id)

    job = job_manager.spawn(
        project_id=project_id,
        job_type="scene_video",
        target_id=scene_id,
        initial_message=f"Queued Scene {scene['scene_index']} video render",
        coro_factory=_run,
    )
    return {"job": job}


@router.post("/generate-all")
async def trigger_generate_all_scenes(
    project_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 10)
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")

    story_scenes_by_id = {ss["id"]: ss for ss in db.ensure_project_story_scenes(project_id)}
    scenes = [s for s in db.list_scenes(project_id) if s["status"] != "approved"]
    if not scenes:
        return {"message": "All scenes are already approved.", "job": None}

    # Group shots by parent story_scene_id so distinct Scenes render concurrently (max 4 active)
    # while shots inside the SAME Scene execute strictly sequentially (Shot X.1 -> anchor frame -> Shot X.2).
    scene_groups: list[list[dict]] = []
    group_map: dict[str, list[dict]] = {}
    for sc in scenes:
        ssid = sc.get("story_scene_id")
        if ssid:
            if ssid not in group_map:
                grp: list[dict] = []
                group_map[ssid] = grp
                scene_groups.append(grp)
            group_map[ssid].append(sc)
        else:
            scene_groups.append([sc])

    queued_ids = [sc["id"] for sc in scenes]
    running_ids: list[str] = []
    completed_ids: list[str] = []
    failed_ids: list[str] = []
    initial_meta = {
        "queued_ids": list(queued_ids),
        "running_ids": [],
        "completed_ids": [],
        "failed_ids": [],
        "total": len(scenes),
        "scene_group_count": len(scene_groups),
        "execution_mode": "scene_parallel_shot_sequential",
    }

    async def _run(job_id: str):
        total = len(scenes)
        sem = asyncio.Semaphore(4)
        completed = 0

        def _snap() -> dict:
            return {
                "queued_ids": list(queued_ids),
                "running_ids": list(running_ids),
                "completed_ids": list(completed_ids),
                "failed_ids": list(failed_ids),
                "total": total,
                "scene_group_count": len(scene_groups),
                "execution_mode": "scene_parallel_shot_sequential",
            }

        def _shot_tag(sc: dict) -> str:
            ss = story_scenes_by_id.get(sc.get("story_scene_id") or "")
            if ss and sc.get("shot_index_in_scene"):
                return f"Scene {ss['scene_number']} Shot {sc['shot_index_in_scene']}"
            return f"Shot {sc['scene_index']}"

        async def _one(sc: dict):
            nonlocal completed
            sid = sc["id"]
            async with sem:
                if sid in queued_ids:
                    queued_ids.remove(sid)
                if sid not in running_ids:
                    running_ids.append(sid)
                start_pct = max(10, int((completed / max(1, total)) * 90))
                u_start = db.update_job(
                    job_id,
                    progress_pct=start_pct,
                    message=f"Rendering {_shot_tag(sc)} ({completed + 1}/{total})...",
                    meta=_snap(),
                )
                if u_start:
                    await job_manager.publish(project_id, "job_update", u_start)
                try:
                    await asyncio.to_thread(generate_scene_video, project_id, sid)
                    if sid in running_ids:
                        running_ids.remove(sid)
                    completed_ids.append(sid)
                except Exception:
                    if sid in running_ids:
                        running_ids.remove(sid)
                    failed_ids.append(sid)
                completed += 1
                pct = int((completed / max(1, total)) * 95)
                u = db.update_job(
                    job_id,
                    progress_pct=pct,
                    message=f"Rendered {len(completed_ids)}/{total} shots (chained within each Scene)...",
                    meta=_snap(),
                )
                if u:
                    await job_manager.publish(project_id, "job_update", u)
                await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

        async def _run_scene_chain(group_shots: list[dict]):
            for sc in group_shots:
                await _one(sc)

        await asyncio.gather(*[_run_scene_chain(grp) for grp in scene_groups])
        summary = (
            f"Rendered {len(completed_ids)}/{total} shots ({len(failed_ids)} failed — retry below)"
            if failed_ids
            else f"Rendered {total} shots across {len(scene_groups)} scenes — ready for review"
        )
        return {"message": summary, "meta": _snap()}

    job = job_manager.spawn(
        project_id=project_id,
        job_type="scene_batch",
        target_id=None,
        initial_message=(
            f"Queued {len(scenes)} shots across {len(scene_groups)} scenes "
            "(Scenes parallel, Shots chained sequentially for anchor continuity)..."
        ),
        coro_factory=_run,
        initial_meta=initial_meta,
    )
    return {"job": job}


@router.post("/{scene_id}/report-issue")
async def report_scene_issue(
    project_id: str,
    scene_id: str,
    body: ReportSceneIssueRequest,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Reject-and-Learn loop: patches this scene AND optionally logs a permanent Failure Rule."""
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")

    diagnosis = await asyncio.to_thread(
        diagnose_and_patch_scene_failure, project, scene, body.issue_description
    )

    saved_rule = None
    if body.save_global_rule:
        saved_rule = db.create_rule(
            category=diagnosis["rule_category"],
            symptom=diagnosis["rule_symptom"],
            rule_instruction=diagnosis["rule_instruction"],
            scope="global",
            owner_email=session.user_email,
        )

    db.update_scene(
        scene_id,
        action_prompt=diagnosis["patched_action_prompt"],
        qa_notes=body.issue_description.strip(),
        status="draft",
    )
    bundle = recompile_scene(project_id, scene_id)

    job = None
    if body.regenerate_immediately:
        async def _regen(job_id: str):
            u = db.update_job(job_id, progress_pct=30, message=f"Re-rendering Scene {scene['scene_index']} with new guardrail...")
            if u:
                await job_manager.publish(project_id, "job_update", u)
            return await asyncio.to_thread(generate_scene_video, project_id, scene_id)

        job = job_manager.spawn(
            project_id=project_id,
            job_type="scene_video",
            target_id=scene_id,
            initial_message=f"Queued re-render for Scene {scene['scene_index']} with patched prompt",
            coro_factory=_regen,
        )

    return {
        "scene": bundle["scene"],
        "diagnosis": diagnosis,
        "saved_rule": saved_rule,
        "job": job,
    }


@router.post("/{scene_id}/qa")
async def trigger_scene_video_qa(
    project_id: str,
    scene_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Run offline axis-by-axis Clip QA (Identity / Style / Physics / Staging) on a rendered scene video."""
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    scene = db.get_scene(scene_id)
    if not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")
    if not scene.get("video_media_id"):
        raise HTTPException(status_code=400, detail="Render this scene clip before running Clip QA.")

    result = await asyncio.to_thread(run_scene_video_qa, project_id, scene_id)
    return result


@router.post("/{scene_id}/qa/apply")
async def trigger_apply_scene_qa_feedback(
    project_id: str,
    scene_id: str,
    request: Request,
    body: Optional[ApplySceneQAFeedbackRequest] = None,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Apply Step 4 Clip QA suggested_fix directly to the scene prompt, recompile, and optionally re-render."""
    validate_uuid(project_id, "project_id")
    validate_uuid(scene_id, "scene_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    scene = db.get_scene(scene_id)
    if not scene or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found.")

    req = body or ApplySceneQAFeedbackRequest()
    try:
        res = await asyncio.to_thread(
            apply_scene_qa_feedback,
            project_id,
            scene_id,
            save_project_rule=req.save_project_rule,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    job = None
    if req.regenerate:
        async def _regen(job_id: str):
            u = db.update_job(
                job_id,
                progress_pct=25,
                message=f"Re-rendering Scene {scene['scene_index']} with applied Clip QA fix...",
            )
            if u:
                await job_manager.publish(project_id, "job_update", u)
            return await asyncio.to_thread(generate_scene_video, project_id, scene_id)

        job = job_manager.spawn(
            project_id=project_id,
            job_type="scene_video",
            target_id=scene_id,
            initial_message=f"Queued Scene {scene['scene_index']} re-render with Clip QA fix",
            coro_factory=_regen,
        )
    return {**res, "job": job}
