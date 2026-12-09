"""Stage 5 Final Film Assembly routes."""

from __future__ import annotations

import asyncio

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.db import db
from app.models import ApplyContinuityFeedbackRequest, AssembleFilmRequest
from app.security import (
    SessionRecord,
    rate_limiter,
    require_authenticated_session,
    require_project_access,
    validate_uuid,
)
from app.services.assembler import assemble_project_film, build_project_audio_stems_zip_bytes
from app.services.jobs import job_manager
from app.services.scene_studio import (
    apply_continuity_feedback,
    generate_scene_video,
    run_project_continuity_audit,
    run_scene_video_qa,
)

router = APIRouter(prefix="/api/projects/{project_id}", tags=["assembly"])


@router.post("/continuity-audit")
async def trigger_continuity_audit(
    project_id: str,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Audit cross-scene continuity (Scene N end frame -> Scene N+1 opening) before final film stitching."""
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    require_project_access(project_id, session, write=True)
    report = await asyncio.to_thread(run_project_continuity_audit, project_id)
    return {"continuity_report": report}


@router.post("/continuity-audit/apply")
async def trigger_apply_continuity_feedback(
    project_id: str,
    request: Request,
    body: Optional[ApplyContinuityFeedbackRequest] = None,
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Apply Continuity Audit feedback to affected scenes, optionally re-render in timeline order, and auto re-audit."""
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    require_project_access(project_id, session, write=True)

    req = body or ApplyContinuityFeedbackRequest()
    try:
        apply_res = await asyncio.to_thread(
            apply_continuity_feedback,
            project_id,
            junction_indices=req.junction_indices,
            from_scene=req.from_scene,
            to_scene=req.to_scene,
            save_project_rule=req.save_project_rule,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    patched_scenes = apply_res.get("patched_scenes") or []
    job = None
    if req.regenerate and patched_scenes:
        queued_ids = [p["scene_id"] for p in patched_scenes]
        running_ids: list[str] = []
        completed_ids: list[str] = []
        failed_ids: list[str] = []
        initial_meta = {
            "queued_ids": list(queued_ids),
            "running_ids": [],
            "completed_ids": [],
            "failed_ids": [],
            "total": len(patched_scenes),
            "patched_scene_indices": [p["scene_index"] for p in patched_scenes],
        }

        async def _run(job_id: str):
            total = len(patched_scenes)

            def _snap() -> dict:
                return {
                    "queued_ids": list(queued_ids),
                    "running_ids": list(running_ids),
                    "completed_ids": list(completed_ids),
                    "failed_ids": list(failed_ids),
                    "total": total,
                    "patched_scene_indices": [p["scene_index"] for p in patched_scenes],
                }

            # Re-render strictly in ascending timeline order so Scene N's updated end state cascades into Scene N+1
            patched_index_set = {int(p["scene_index"]) for p in patched_scenes}
            for i, p in enumerate(patched_scenes):
                sid = p["scene_id"]
                s_idx = int(p["scene_index"])
                if sid in queued_ids:
                    queued_ids.remove(sid)
                if sid not in running_ids:
                    running_ids.append(sid)
                start_pct = max(10, int((i / max(1, total)) * 80))
                u0 = db.update_job(
                    job_id,
                    progress_pct=start_pct,
                    message=f"Re-rendering Scene {s_idx} with continuity fix ({i + 1}/{total})...",
                    meta=_snap(),
                )
                if u0:
                    await job_manager.publish(project_id, "job_update", u0)
                try:
                    await asyncio.to_thread(generate_scene_video, project_id, sid)
                    # If the immediately following scene is also queued, refresh observed_end_state before it renders
                    if (s_idx + 1) in patched_index_set:
                        try:
                            await asyncio.to_thread(run_scene_video_qa, project_id, sid)
                        except Exception:
                            pass
                    if sid in running_ids:
                        running_ids.remove(sid)
                    completed_ids.append(sid)
                except Exception:
                    if sid in running_ids:
                        running_ids.remove(sid)
                    failed_ids.append(sid)

                done_pct = int(((i + 1) / max(1, total)) * 85)
                u1 = db.update_job(
                    job_id,
                    progress_pct=done_pct,
                    message=f"Re-rendered {len(completed_ids)}/{total} continuity-patched scene(s)...",
                    meta=_snap(),
                )
                if u1:
                    await job_manager.publish(project_id, "job_update", u1)
                await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

            re_audit_report = None
            if req.re_audit_after_render and completed_ids:
                u2 = db.update_job(
                    job_id,
                    progress_pct=92,
                    message="Re-running Cross-Scene Continuity Audit to verify improvements...",
                    meta=_snap(),
                )
                if u2:
                    await job_manager.publish(project_id, "job_update", u2)
                try:
                    re_audit_report = await asyncio.to_thread(run_project_continuity_audit, project_id)
                except Exception:
                    re_audit_report = None
                await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

            if failed_ids:
                summary = f"Re-rendered {len(completed_ids)}/{total} continuity-fixed scene(s) ({len(failed_ids)} failed)"
            elif re_audit_report:
                new_status = str(re_audit_report.get("overall_status") or "pass").upper()
                rem = int(re_audit_report.get("flagged_count") or 0)
                summary = (
                    f"Improved {len(completed_ids)} scene(s) — Continuity Audit now {new_status}!"
                    if rem == 0
                    else f"Improved {len(completed_ids)} scene(s) — Continuity Audit re-checked ({rem} remaining flag{'s' if rem != 1 else ''})"
                )
            else:
                summary = f"Re-rendered {len(completed_ids)} continuity-fixed scene(s) — ready to re-assemble"
            return {"message": summary, "meta": _snap(), "continuity_report": re_audit_report}

        scene_nums = ", ".join(f"Scene {p['scene_index']}" for p in patched_scenes)
        job = job_manager.spawn(
            project_id=project_id,
            job_type="continuity_fix",
            target_id=project_id,
            initial_message=f"Applying continuity fixes & re-rendering {scene_nums}...",
            coro_factory=_run,
            initial_meta=initial_meta,
        )

    return {**apply_res, "job": job}


@router.post("/assemble")
async def trigger_assemble_film(
    project_id: str,
    body: AssembleFilmRequest,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    require_project_access(project_id, session, write=True)

    scenes = [s for s in db.list_scenes(project_id) if s.get("video_media_id")]
    if not scenes:
        raise HTTPException(status_code=400, detail="Generate at least one scene video before assembling the film.")

    async def _run(job_id: str):
        loop = asyncio.get_running_loop()
        stitch_label = (
            "AI Smart Stitch + 3-bus audio mix"
            if (body.smart_stitch and body.smart_stitch_use_ai)
            else ("Smart Stitch DSP + 3-bus audio mix" if body.smart_stitch else "3-bus audio mix")
        )
        u = db.update_job(job_id, progress_pct=12, message=f"Stitching {len(scenes)} scenes ({stitch_label})...")
        if u:
            await job_manager.publish(project_id, "job_update", u)

        def _on_progress(pct: int, msg: str) -> None:
            upd = db.update_job(job_id, progress_pct=max(10, min(98, int(pct))), message=msg)
            if upd:
                try:
                    asyncio.run_coroutine_threadsafe(
                        job_manager.publish(project_id, "job_update", upd),
                        loop,
                    )
                except RuntimeError:
                    pass

        return await asyncio.to_thread(
            assemble_project_film,
            project_id,
            ambient_duck_db=body.ambient_duck_db,
            music_gain_db=body.music_gain_db,
            music_duck_db=body.music_duck_db,
            crossfade_sec=body.crossfade_sec,
            include_subtitles=body.include_subtitles,
            smart_stitch=body.smart_stitch,
            smart_stitch_use_ai=body.smart_stitch_use_ai,
            progress_cb=_on_progress,
        )

    job = job_manager.spawn(
        project_id=project_id,
        job_type="assemble_film",
        target_id=project_id,
        initial_message=(
            "Running AI Smart Stitch & mastering 3-bus final MP4..."
            if body.smart_stitch
            else "Assembling final MP4 film, 3-bus mix & subtitles..."
        ),
        coro_factory=_run,
    )
    return {"job": job}


@router.get("/export-stems")
async def export_project_audio_stems(
    project_id: str,
    request: Request,
    ambient_duck_db: float = Query(default=-14.0, ge=-30.0, le=0.0),
    music_gain_db: float = Query(default=0.0, ge=-24.0, le=6.0),
    music_duck_db: float = Query(default=-17.0, ge=-32.0, le=0.0),
    crossfade_sec: float = Query(default=0.25, ge=0.0, le=1.0),
    smart_stitch: bool = Query(default=True),
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Download time-aligned 48 kHz WAV audio stems (.zip) for Premiere / DaVinci Resolve / CapCut."""
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    require_project_access(project_id, session, write=False)

    try:
        zip_bytes, filename = await asyncio.to_thread(
            build_project_audio_stems_zip_bytes,
            project_id,
            ambient_duck_db=ambient_duck_db,
            music_gain_db=music_gain_db,
            music_duck_db=music_duck_db,
            crossfade_sec=crossfade_sec,
            smart_stitch=smart_stitch,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
