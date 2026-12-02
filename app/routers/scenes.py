"""Stage 4 Scene Production, Locked TTS, Omni 1.2 Flash R2V, and Reject-to-Learn routes."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request

from app.db import db
from app.models import ReportSceneIssueRequest, UpdateSceneRequest
from app.security import SessionRecord, rate_limiter, require_authenticated_session, validate_uuid
from app.services.jobs import job_manager
from app.services.planner import diagnose_and_patch_scene_failure
from app.services.scene_studio import (
    generate_scene_tts,
    generate_scene_video,
    recompile_scene,
    run_scene_video_qa,
)

router = APIRouter(prefix="/api/projects/{project_id}/scenes", tags=["scenes"])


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
    if "asset_ids" in fields:
        # Validate every supplied asset ID belongs to this project
        valid_ids = {a["id"] for a in db.list_assets(project_id) if a["kind"] != "style_key"}
        clean_ids = [aid for aid in fields.pop("asset_ids") if aid in valid_ids][:5]
        fields["asset_ids_json"] = json.dumps(clean_ids)

    db.update_scene(scene_id, **fields)
    bundle = recompile_scene(project_id, scene_id)
    return {
        "scene": bundle["scene"],
        "warnings": bundle["compiled"].warnings,
    }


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

    scenes = db.list_scenes(project_id)

    async def _run(job_id: str):
        total = len(scenes)
        for idx, sc in enumerate(scenes, start=1):
            if not (sc.get("narration_text") or "").strip():
                continue
            pct = int(((idx - 1) / max(1, total)) * 90) + 5
            u = db.update_job(job_id, progress_pct=pct, message=f"Voicing Scene {sc['scene_index']} ({idx}/{total})...")
            if u:
                await job_manager.publish(project_id, "job_update", u)
            await asyncio.to_thread(generate_scene_tts, project_id, sc["id"])
            await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})
        return {"message": f"All {total} narrator voiceovers generated with locked voice '{project['narrator_voice']}'"}

    job = job_manager.spawn(
        project_id=project_id,
        job_type="tts_batch",
        target_id=None,
        initial_message=f"Voicing {len(scenes)} scenes with {project['narrator_voice']}...",
        coro_factory=_run,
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

    scenes = [s for s in db.list_scenes(project_id) if s["status"] != "approved"]
    if not scenes:
        return {"message": "All scenes are already approved.", "job": None}

    async def _run(job_id: str):
        total = len(scenes)
        sem = asyncio.Semaphore(2)
        completed = 0

        async def _one(sc: dict):
            nonlocal completed
            async with sem:
                await asyncio.to_thread(generate_scene_video, project_id, sc["id"])
                completed += 1
                pct = int((completed / max(1, total)) * 95)
                u = db.update_job(
                    job_id,
                    progress_pct=pct,
                    message=f"Rendered {completed}/{total} scene clips...",
                )
                if u:
                    await job_manager.publish(project_id, "job_update", u)
                await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

        await asyncio.gather(*[_one(sc) for sc in scenes])
        return {"message": f"Rendered {total} scenes — ready for review"}

    job = job_manager.spawn(
        project_id=project_id,
        job_type="scene_batch",
        target_id=None,
        initial_message=f"Rendering {len(scenes)} scenes (max 2 concurrent)...",
        coro_factory=_run,
    )
    return {"job": job}


@router.post("/{scene_id}/report-issue")
async def report_scene_issue(
    project_id: str,
    scene_id: str,
    body: ReportSceneIssueRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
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
            db.update_job(job_id, progress_pct=30, message=f"Re-rendering Scene {scene['scene_index']} with new guardrail...")
            return await asyncio.to_thread(generate_scene_video, project_id, scene_id)

        job = job_manager.spawn(
            project_id=project_id,
            job_type="scene_video",
            target_id=scene_id,
            initial_message=f"Regenerating Scene {scene['scene_index']} with patched prompt",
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
