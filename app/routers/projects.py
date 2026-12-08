"""Stage 1 & Project Lifecycle API routes."""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from starlette.background import BackgroundTask

from app.config import BASE_DIR, MAX_BACKUP_UPLOAD_BYTES
from app.db import db
from app.models import (
    AnalyzeScriptRequest,
    CreateProjectRequest,
    GenerateBlueprintRequest,
    PreviewVoiceRequest,
    SaveFilmBackupRequest,
    UpdateProjectScriptRequest,
    UpdateProjectSettingsRequest,
)
from app.security import (
    SessionRecord,
    annotate_project_for_session,
    can_write_project,
    normalize_user_email,
    rate_limiter,
    require_authenticated_session,
    require_project_access,
    validate_uuid,
)
from app.services.asset_foundry import (
    build_style_conditioned_asset_prompt,
    ensure_character_profile,
    preview_tts_voice,
)
from app.services.autosave import autosave_manager
from app.services.backup_service import (
    build_film_backup_zip,
    build_film_backup_zip_file,
    compute_project_save_status,
    duplicate_project_for_user,
    list_recoverable_backups,
    restore_film_from_saved_backup,
    restore_film_from_zip_bytes,
    safe_backup_download_filename,
    save_film_backup,
)
from app.services.jobs import job_manager
from app.services.planner import build_and_persist_blueprint, create_intake_questions
from app.services.scene_studio import attach_scene_audio_fit, recompile_scene
from app.services.script_parser import (
    MAX_SCRIPT_UPLOAD_BYTES,
    analyze_script_intelligence,
    normalize_edited_script,
    parse_uploaded_script,
    sanitize_script_filename,
)
from app.services.storage import get_media_storage, validate_backup_id
from app.services.style_studio import get_normalized_style_config

router = APIRouter(prefix="/api/projects", tags=["projects"])


# ---------- Film Save & Recovery Routes (placed BEFORE /{project_id}) ----------


def _sanitize_backup_record(rec: dict) -> dict:
    out = dict(rec)
    out.pop("owner_email", None)
    return out


def _require_user_backup_record(backup_id: str, session: SessionRecord) -> tuple[str, dict]:
    try:
        clean_id = validate_backup_id(backup_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid backup identifier.")
    rec = db.get_backup_record(clean_id)
    if not rec:
        # Attempt single rediscovery for this user if backup exists in vault but not yet in SQLite
        list_recoverable_backups(owner_email=session.user_email)
        rec = db.get_backup_record(clean_id)
    if not rec or normalize_user_email(rec.get("owner_email")) != normalize_user_email(session.user_email):
        raise HTTPException(status_code=404, detail="Saved backup not found.")
    return clean_id, rec


@router.get("/backups")
async def list_saved_film_backups(
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "read", 60)
    backups = await asyncio.to_thread(list_recoverable_backups, None, owner_email=session.user_email)
    return {"backups": [_sanitize_backup_record(b) for b in backups]}


def _cleanup_temp_zip(tmp_zip: Path, tmp_dir: Path) -> None:
    try:
        if tmp_zip.exists():
            tmp_zip.unlink()
        if tmp_dir.exists():
            tmp_dir.rmdir()
    except OSError:
        pass


def _format_backup_size(byte_size: int) -> str:
    if byte_size >= 1024 * 1024:
        return f"{byte_size / (1024 * 1024):.1f} MB"
    if byte_size >= 1024:
        return f"{byte_size / 1024:.0f} KB"
    return f"{byte_size} B"


@router.get("/backups/{backup_id}/download")
async def download_saved_film_backup(
    backup_id: str,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "read", 30)
    clean_id, rec = _require_user_backup_record(backup_id, session)
    storage = get_media_storage()
    fname = safe_backup_download_filename((rec or {}).get("project_title") or "film")
    headers = {
        "Content-Disposition": f'attachment; filename="{fname}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
    }

    # Stream directly from local vault when possible, or stream from a temp file downloaded from GCS
    if hasattr(storage, "_safe_backup_path"):
        target = storage._safe_backup_path(clean_id)
        if not target.exists():
            raise HTTPException(status_code=404, detail="Saved backup not found.")
        return FileResponse(
            path=target,
            media_type="application/zip",
            headers=headers,
        )

    tmp_dir = Path(tempfile.mkdtemp(prefix="storycraft_dl_bak_"))
    tmp_zip = tmp_dir / f"{clean_id}.zip"
    try:
        if hasattr(storage, "_get_bucket") and hasattr(storage, "_backup_blob_name"):
            def _dl_gcs() -> None:
                blob = storage._get_bucket().blob(storage._backup_blob_name(clean_id))
                try:
                    blob.download_to_filename(str(tmp_zip), timeout=300)
                except Exception as exc:
                    if hasattr(storage, "_is_not_found") and storage._is_not_found(exc):
                        raise FileNotFoundError("Backup archive missing from GCS bucket.") from exc
                    raise

            await asyncio.to_thread(_dl_gcs)
        else:
            raw = await asyncio.to_thread(storage.get_backup_bytes, clean_id)
            await asyncio.to_thread(tmp_zip.write_bytes, raw)
        try:
            os.chmod(tmp_zip, 0o600)
        except OSError:
            pass
    except FileNotFoundError:
        _cleanup_temp_zip(tmp_zip, tmp_dir)
        raise HTTPException(status_code=404, detail="Saved backup not found.")
    except Exception:
        _cleanup_temp_zip(tmp_zip, tmp_dir)
        raise

    return FileResponse(
        path=tmp_zip,
        media_type="application/zip",
        headers=headers,
        background=BackgroundTask(_cleanup_temp_zip, tmp_zip, tmp_dir),
    )


@router.post("/backups/{backup_id}/restore")
async def restore_saved_film_backup(
    backup_id: str,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "write", 20)
    clean_id, _rec = _require_user_backup_record(backup_id, session)
    try:
        restored = await asyncio.to_thread(
            restore_film_from_saved_backup,
            clean_id,
            owner_email=session.user_email,
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Saved backup not found.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if restored.get("project"):
        restored["project"] = annotate_project_for_session(restored["project"], session)
    return restored


@router.post("/import-backup")
async def import_film_backup_upload(
    request: Request,
    file: UploadFile = File(...),
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "write", 15)
    raw = await file.read(MAX_BACKUP_UPLOAD_BYTES + 1)
    if len(raw) > MAX_BACKUP_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Backup file exceeds {MAX_BACKUP_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
        )
    try:
        restored = await asyncio.to_thread(
            restore_film_from_zip_bytes,
            raw,
            owner_email=session.user_email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if restored.get("project"):
        restored["project"] = annotate_project_for_session(restored["project"], session)
    return restored


@router.post("/parse-script")
async def parse_script_upload(
    request: Request,
    file: UploadFile = File(...),
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Parse an uploaded script (.txt, .md, .fountain, .docx, .fdx) and intelligently detect genre/playbook, true scene count, duration, audience, and cast."""
    rate_limiter.check(request.client.host if request.client else "local", "write", 25)
    raw = await file.read(MAX_SCRIPT_UPLOAD_BYTES + 1)
    if len(raw) > MAX_SCRIPT_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Script file exceeds the {MAX_SCRIPT_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.",
        )
    try:
        parsed = await asyncio.to_thread(parse_uploaded_script, raw, file.filename or "script.txt")
        intel = await asyncio.to_thread(analyze_script_intelligence, parsed.text, parsed.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "filename": parsed.filename,
        "format": parsed.format,
        "text": parsed.text,
        "suggested_title": intel["suggested_title"],
        "suggested_premise": intel["suggested_premise"],
        "word_count": parsed.word_count,
        "estimated_scenes": intel["estimated_scenes"],
        "explicit_scene_count": intel["explicit_scene_count"],
        "suggested_pacing_template": intel["suggested_pacing_template"],
        "suggested_pacing_template_name": intel["suggested_pacing_template_name"],
        "suggested_audience": intel["suggested_audience"],
        "suggested_aspect_ratio": intel["suggested_aspect_ratio"],
        "suggested_narrator_voice": intel["suggested_narrator_voice"],
        "suggested_duration_sec": intel["suggested_duration_sec"],
        "detected_runtime_sec": intel.get("detected_runtime_sec"),
        "detected_tone": intel["detected_tone"],
        "detected_visual_style": intel.get("detected_visual_style", ""),
        "detected_temporal_style": intel.get("detected_temporal_style", ""),
        "detected_music_style": intel.get("detected_music_style", ""),
        "detected_characters": intel["detected_characters"],
        "explicit_playbook_locked": intel.get("explicit_playbook_locked", False),
        "scene_outline": intel["scene_outline"],
        "detection_summary": intel["detection_summary"],
        "truncated": parsed.truncated,
    }


@router.post("/analyze-script")
async def analyze_pasted_script(
    body: AnalyzeScriptRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Analyze a pasted script to intelligently detect genre/playbook, true scene count, duration, audience, aspect ratio, and title."""
    rate_limiter.check(request.client.host if request.client else "local", "write", 30)
    clean_name = sanitize_script_filename(body.filename) if body.filename else "Pasted Script"
    intel = await asyncio.to_thread(analyze_script_intelligence, body.text, clean_name)
    return intel


SEASON1_SCRIPTS_DIR = (BASE_DIR / "examples" / "scripts" / "season1").resolve()
SEASON1_SCRIPT_FILES: dict[str, str] = {
    "s1-e01": "s1_e01_idea_to_video_pipeline.txt",
    "s1-e02": "s1_e02_story_blueprints_and_playbooks.txt",
    "s1-e03": "s1_e03_visual_style_dna.txt",
    "s1-e04": "s1_e04_consistent_cast_lock.txt",
    "s1-e05": "s1_e05_single_perspective_sets.txt",
    "s1-e06": "s1_e06_audio_first_narration.txt",
    "s1-e07": "s1_e07_three_bus_sound_and_music.txt",
    "s1-e08": "s1_e08_start_frames_continuity.txt",
    "s1-e09": "s1_e09_vision_qa_guardrail_rulebooks.txt",
    "s1-e10": "s1_e10_shipping_genmedia_cloud_run.txt",
}


@router.get("/season1-scripts/{episode_id}")
async def get_season1_example_script(
    episode_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Return a bundled Season 1 educational explainer example script by strict allow-listed episode ID."""
    rate_limiter.check(request.client.host if request.client else "local", "read", 60)
    filename = SEASON1_SCRIPT_FILES.get(episode_id.strip().lower())
    if not filename:
        raise HTTPException(status_code=404, detail="Season 1 episode script not found.")
    target = (SEASON1_SCRIPTS_DIR / filename).resolve()
    if not target.is_relative_to(SEASON1_SCRIPTS_DIR) or not target.is_file():
        raise HTTPException(status_code=404, detail="Season 1 episode script file unavailable.")
    text = await asyncio.to_thread(target.read_text, "utf-8")
    word_count = len(re.findall(r"\b[\w']+\b", text))
    scene_count = len(re.findall(r"^SCENE\s+\d+:", text, re.MULTILINE))
    return {
        "episode_id": episode_id.strip().lower(),
        "filename": filename,
        "format": "txt",
        "text": text,
        "word_count": word_count,
        "estimated_scenes": scene_count or 30,
        "explicit_scene_count": scene_count or 30,
        "truncated": False,
    }


@router.get("")
async def list_projects(
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "read", 120)
    visible = db.list_projects(owner_email=session.user_email, include_examples=True)
    return {"projects": [annotate_project_for_session(p, session) for p in visible]}


@router.post("")
async def create_project(
    body: CreateProjectRequest,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "gen", 30)
    clean_script = (body.source_script or "").strip()
    clean_script_name = sanitize_script_filename(body.script_filename) if body.script_filename else ""

    resolved_template = body.pacing_template
    resolved_duration = body.target_duration_sec
    resolved_audience = body.audience.strip()
    resolved_aspect = body.aspect_ratio
    resolved_title = (body.title or "").strip()
    resolved_premise = body.premise.strip()
    resolved_voice = body.narrator_voice

    script_intel: Optional[dict] = None
    if clean_script:
        script_intel = await asyncio.to_thread(
            analyze_script_intelligence,
            clean_script,
            clean_script_name or "Pasted Script",
        )
        # Auto-select genre/playbook whenever user did not explicitly override the playbook dropdown
        if not body.pacing_template_user_set:
            resolved_template = script_intel["suggested_pacing_template"]
        # Honor the script's true scene count & explicit runtime (never compress 13 scenes into 60s/6 scenes!)
        if not body.duration_user_set:
            if script_intel["explicit_scene_count"] >= 2 or script_intel["suggested_duration_sec"] > resolved_duration:
                resolved_duration = script_intel["suggested_duration_sec"]
        elif script_intel["explicit_scene_count"] >= 2 and resolved_duration < script_intel["suggested_duration_sec"] and resolved_duration == 60:
            resolved_duration = script_intel["suggested_duration_sec"]
        if not body.audience_user_set and resolved_audience.lower() in ("", "all ages"):
            resolved_audience = script_intel["suggested_audience"] or resolved_audience
        if not body.aspect_ratio_user_set and resolved_aspect == "16:9":
            resolved_aspect = script_intel["suggested_aspect_ratio"] or resolved_aspect
        if not resolved_title:
            resolved_title = script_intel["suggested_title"]
        if not resolved_premise or len(resolved_premise) < 15 or body._premise_auto_promoted:
            resolved_premise = script_intel["suggested_premise"]

    if body.skip_intake_questions:
        suggested_title = resolved_title or resolved_premise[:52].rstrip(".") or "Untitled Film"
        questions: list[dict] = []
    else:
        suggested_title, questions = await asyncio.to_thread(
            create_intake_questions,
            resolved_premise,
            resolved_audience,
            resolved_duration,
            resolved_template,
        )
    title = resolved_title or suggested_title
    voice_user_locked = (resolved_voice is not None and body.narrator_voice_user_set) or (
        resolved_voice is not None and not clean_script
    )
    initial_voice = (
        resolved_voice
        or (script_intel["suggested_narrator_voice"] if script_intel else None)
        or "Charon"
    )
    project = db.create_project(
        title=title,
        premise=resolved_premise,
        audience=resolved_audience,
        target_duration_sec=resolved_duration,
        aspect_ratio=resolved_aspect,
        resolution=body.resolution,
        pacing_template=resolved_template,
        narrator_voice=initial_voice,
        narrator_style=body.narrator_style.strip(),
        intake_questions=questions,
        source_script=clean_script,
        script_filename=clean_script_name,
        owner_email=session.user_email,
        is_example=False,
    )
    if voice_user_locked:
        project = db.update_project_fields(
            project["id"],
            style_guide_json='{"voice_user_locked": true}',
        ) or project
    return {"project": annotate_project_for_session(project, session)}


@router.get("/{project_id}")
async def get_project_workspace(
    project_id: str,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "read", 120)
    raw_project = require_project_access(project_id, session, write=False)
    is_owner = can_write_project(raw_project, session)
    project = annotate_project_for_session(raw_project, session)
    assets_list = db.list_assets(project_id)
    style_asset = next((a for a in assets_list if a["kind"] == "style_key"), None)
    style_config = get_normalized_style_config(raw_project, style_asset=style_asset)
    project["style_config"] = style_config
    visual_cfg = style_config.get("visual") or {}
    has_step2_ref = bool(
        visual_cfg.get("keyframe_media_id")
        or (visual_cfg.get("media_kind") == "image" and visual_cfg.get("media_id"))
        or (style_asset and style_asset.get("media_id"))
    )
    for asset in assets_list:
        if asset["kind"] == "character":
            asset["character_profile"] = ensure_character_profile(asset, raw_project)
        asset["compiled_image_prompt"] = build_style_conditioned_asset_prompt(
            raw_project,
            asset,
            asset.get("visual_prompt", ""),
            has_style_reference_image=has_step2_ref,
        )
    story_scenes_list = db.ensure_project_story_scenes(project_id)
    raw_scenes = db.list_scenes(project_id)
    scenes_list = [
        attach_scene_audio_fit(sc, previous_scene=(raw_scenes[i - 1] if i > 0 else None))
        for i, sc in enumerate(raw_scenes)
    ]
    rules_list = db.list_rules(project_id=project_id, owner_email=session.user_email)
    for r in rules_list:
        r.pop("owner_email", None)
    backups_list = (
        [_sanitize_backup_record(b) for b in db.list_backup_records(project_id=project_id, owner_email=session.user_email)]
        if is_owner
        else []
    )
    return {
        "project": project,
        "style_config": style_config,
        "assets": assets_list,
        "story_scenes": story_scenes_list,
        "scenes": scenes_list,
        "rules": rules_list,
        "jobs": db.list_jobs(project_id, limit=25) if is_owner else [],
        "backups": backups_list,
        "save_status": compute_project_save_status(raw_project, assets_list, scenes_list, rules_list, backups_list)
        if is_owner
        else {"is_saved_current": True, "has_unsaved_changes": False},
    }


@router.post("/{project_id}/duplicate")
async def duplicate_project_route(
    project_id: str,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Clone a shared Example Film (or your own film) into a private editable copy owned by the active user."""
    rate_limiter.check(request.client.host if request.client else "local", "duplicate", 15)
    require_project_access(project_id, session, write=False)
    try:
        res = await asyncio.to_thread(duplicate_project_for_user, project_id, session.user_email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if res.get("project"):
        res["project"] = annotate_project_for_session(res["project"], session)
    return res


def _build_script_project_updates(project: dict, text: str, filename: str, intel: dict) -> dict:
    """Compute safe project metadata updates when adapting a script into a Storyboard."""
    update_fields: dict = {
        "source_script": text,
        "script_filename": filename,
    }
    if not (project.get("premise") or "").strip():
        update_fields["premise"] = intel["suggested_premise"]
    if (project.get("pacing_template") or "historical_mini_doc") == "historical_mini_doc" and intel["suggested_pacing_template"] != "historical_mini_doc":
        update_fields["pacing_template"] = intel["suggested_pacing_template"]
    if intel["explicit_scene_count"] >= 2 or intel["suggested_duration_sec"] > int(project.get("target_duration_sec") or 60):
        update_fields["target_duration_sec"] = intel["suggested_duration_sec"]
    if (project.get("audience") or "").strip().lower() in ("", "all ages") and intel["suggested_audience"]:
        update_fields["audience"] = intel["suggested_audience"]
    if (project.get("aspect_ratio") or "16:9") == "16:9" and intel.get("suggested_aspect_ratio") == "9:16":
        update_fields["aspect_ratio"] = "9:16"
    prior_guide = project.get("style_guide") or {}
    if not prior_guide.get("voice_user_locked") and intel.get("suggested_narrator_voice"):
        update_fields["narrator_voice"] = intel["suggested_narrator_voice"]
    return update_fields


@router.post("/{project_id}/upload-script")
async def upload_project_script(
    project_id: str,
    request: Request,
    file: UploadFile = File(...),
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Upload a script file onto an existing project and adapt its Storyboard faithfully from the script."""
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    project = require_project_access(project_id, session, write=True)

    raw = await file.read(MAX_SCRIPT_UPLOAD_BYTES + 1)
    if len(raw) > MAX_SCRIPT_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Script file exceeds the {MAX_SCRIPT_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.",
        )
    try:
        parsed = await asyncio.to_thread(parse_uploaded_script, raw, file.filename or "script.txt")
        intel = await asyncio.to_thread(analyze_script_intelligence, parsed.text, parsed.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    update_fields = _build_script_project_updates(project, parsed.text, parsed.filename, intel)
    db.update_project_fields(project_id, **update_fields)

    blueprint = await asyncio.to_thread(
        build_and_persist_blueprint,
        project_id,
        project.get("intake_answers") or {},
    )
    autosave_manager.mark_generation_dirty(project_id, reason="upload_script", sync_db=False)
    if blueprint.get("project"):
        blueprint["project"] = annotate_project_for_session(blueprint["project"], session)
    return {
        "script": {
            "filename": parsed.filename,
            "format": parsed.format,
            "word_count": parsed.word_count,
            "estimated_scenes": intel["estimated_scenes"],
            "explicit_scene_count": intel["explicit_scene_count"],
            "suggested_pacing_template": intel["suggested_pacing_template"],
            "suggested_pacing_template_name": intel["suggested_pacing_template_name"],
            "suggested_audience": intel["suggested_audience"],
            "suggested_narrator_voice": intel["suggested_narrator_voice"],
            "suggested_duration_sec": intel["suggested_duration_sec"],
            "detected_tone": intel["detected_tone"],
            "detected_characters": intel["detected_characters"],
            "detection_summary": intel["detection_summary"],
            "truncated": parsed.truncated,
        },
        **blueprint,
    }


@router.post("/{project_id}/script")
async def update_project_script(
    project_id: str,
    body: UpdateProjectScriptRequest,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Modify the project's source script inline at Step 1, optionally re-adapting the Storyboard."""
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    project = require_project_access(project_id, session, write=True)

    fallback_name = (project.get("script_filename") or "").strip() or "Edited Script"
    try:
        clean_text, clean_name, word_count, truncated = normalize_edited_script(
            body.source_script,
            body.script_filename if (body.script_filename or "").strip() else fallback_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not body.rebuild_storyboard:
        updated = db.update_project_fields(
            project_id,
            source_script=clean_text,
            script_filename=clean_name,
        )
        return {
            "rebuilt": False,
            "script": {
                "filename": clean_name,
                "word_count": word_count,
                "truncated": truncated,
            },
            "project": annotate_project_for_session(updated, session) if updated else None,
        }

    intel = await asyncio.to_thread(analyze_script_intelligence, clean_text, clean_name)
    update_fields = _build_script_project_updates(project, clean_text, clean_name, intel)
    db.update_project_fields(project_id, **update_fields)

    blueprint = await asyncio.to_thread(
        build_and_persist_blueprint,
        project_id,
        project.get("intake_answers") or {},
    )
    autosave_manager.mark_generation_dirty(project_id, reason="edit_script", sync_db=False)
    if blueprint.get("project"):
        blueprint["project"] = annotate_project_for_session(blueprint["project"], session)
    return {
        "rebuilt": True,
        "script": {
            "filename": clean_name,
            "word_count": word_count,
            "estimated_scenes": intel["estimated_scenes"],
            "explicit_scene_count": intel["explicit_scene_count"],
            "suggested_pacing_template": intel["suggested_pacing_template"],
            "suggested_pacing_template_name": intel["suggested_pacing_template_name"],
            "suggested_audience": intel["suggested_audience"],
            "suggested_narrator_voice": intel["suggested_narrator_voice"],
            "suggested_duration_sec": intel["suggested_duration_sec"],
            "detected_tone": intel["detected_tone"],
            "detected_characters": intel["detected_characters"],
            "detection_summary": intel["detection_summary"],
            "truncated": truncated,
        },
        **blueprint,
    }


@router.post("/{project_id}/voices/preview")
async def preview_project_voice(
    project_id: str,
    body: PreviewVoiceRequest,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Synthesize a live audition WAV clip for any of the 30 Gemini 3.8 Flash TTS voices."""
    rate_limiter.check(request.client.host if request.client else "local", "gen", 40)
    require_project_access(project_id, session, write=True)
    try:
        return await asyncio.to_thread(
            preview_tts_voice,
            project_id,
            voice=body.voice,
            sample_dialogue=body.sample_dialogue,
            performance_style=body.performance_style,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{project_id}/save")
async def save_project_film_backup(
    project_id: str,
    request: Request,
    body: Optional[SaveFilmBackupRequest] = None,
    background: bool = Query(default=False),
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Save a complete recoverable backup snapshot of the entire film (metadata + all media).

    Pass ?background=true (used by the web UI) to run asynchronously with live SSE progress so
    large multi-scene archives never hit browser or proxy HTTP timeouts.
    """
    rate_limiter.check(request.client.host if request.client else "local", "write", 20)
    project = require_project_access(project_id, session, write=True)
    label = (body.label if body else "").strip()

    if background:
        active_save = next(
            (
                j
                for j in db.list_jobs(project_id, limit=15)
                if j.get("job_type") == "save_backup" and j.get("status") in ("queued", "running")
            ),
            None,
        )
        if active_save:
            return {"job": active_save, "already_running": True}

        loop = asyncio.get_running_loop()

        async def _run_save(job_id: str):
            def _on_progress(pct: int, msg: str) -> None:
                u = db.update_job(job_id, progress_pct=max(5, min(99, pct)), message=msg)
                if u:
                    try:
                        asyncio.run_coroutine_threadsafe(
                            job_manager.publish(project_id, "job_update", u),
                            loop,
                        )
                    except RuntimeError:
                        pass

            backup = await asyncio.to_thread(save_film_backup, project_id, label, _on_progress)
            where = "Cloud Vault (GCS)" if backup.get("storage_backend") == "gcs" else "Local Vault"
            size_label = _format_backup_size(int(backup.get("byte_size") or 0))
            fresh_project = db.get_project(project_id) or project
            fresh_save_status = compute_project_save_status(
                fresh_project,
                db.list_assets(project_id),
                db.list_scenes(project_id),
                db.list_rules(project_id=project_id),
                list_recoverable_backups(project_id=project_id),
            )
            return {
                "message": f"Film saved to {where} ({size_label})",
                "meta": {
                    "backup_id": backup.get("id"),
                    "byte_size": backup.get("byte_size"),
                    "storage_backend": backup.get("storage_backend"),
                    "save_status": fresh_save_status,
                },
            }

        job = job_manager.spawn(
            project_id=project_id,
            job_type="save_backup",
            target_id=project_id,
            initial_message="Preparing full-film backup snapshot…",
            coro_factory=_run_save,
        )
        return {"job": job}

    try:
        backup = await asyncio.to_thread(save_film_backup, project_id, label)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    proj_now = db.get_project(project_id) or {}
    backups_now = db.list_backup_records(project_id=project_id, owner_email=session.user_email)
    return {
        "backup": _sanitize_backup_record(backup),
        "backups": [_sanitize_backup_record(b) for b in backups_now],
        "save_status": compute_project_save_status(
            proj_now,
            db.list_assets(project_id),
            db.list_scenes(project_id),
            db.list_rules(project_id=project_id, owner_email=session.user_email),
            backups_now,
        ),
    }


@router.get("/{project_id}/export-backup")
async def export_project_film_backup_download(
    project_id: str,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Export and stream a complete self-contained .zip backup of the active film."""
    rate_limiter.check(request.client.host if request.client else "local", "read", 20)
    project = require_project_access(project_id, session, write=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="storycraft_exp_bak_"))
    tmp_zip = tmp_dir / "export.zip"
    try:
        await asyncio.to_thread(build_film_backup_zip_file, project_id, tmp_zip)
    except Exception:
        _cleanup_temp_zip(tmp_zip, tmp_dir)
        raise
    fname = safe_backup_download_filename(project.get("title") or "film")
    return FileResponse(
        path=tmp_zip,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
        background=BackgroundTask(_cleanup_temp_zip, tmp_zip, tmp_dir),
    )


@router.post("/{project_id}/blueprint")
async def generate_blueprint(
    project_id: str,
    body: GenerateBlueprintRequest,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    require_project_access(project_id, session, write=True)
    result = await asyncio.to_thread(build_and_persist_blueprint, project_id, body.answers)
    autosave_manager.mark_generation_dirty(project_id, reason="blueprint", sync_db=False)
    if result.get("project"):
        result["project"] = annotate_project_for_session(result["project"], session)
    return result


@router.post("/{project_id}/settings")
async def update_project_settings(
    project_id: str,
    body: UpdateProjectSettingsRequest,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    require_project_access(project_id, session, write=True)

    fields = body.model_dump(exclude_none=True)
    updated = db.update_project_fields(project_id, **fields)
    # Recompile scenes if narrative/visual settings changed
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])
    return {"project": annotate_project_for_session(updated, session) if updated else updated}


@router.post("/{project_id}/delete")
async def delete_project(
    project_id: str,
    request: Request,
    session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "write", 30)
    require_project_access(project_id, session, write=True)
    autosave_manager.clear_dirty(project_id)

    # Clean up private vault files (local or GCS) belonging to this project
    storage = get_media_storage()
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT stored_filename FROM media_files WHERE project_id = ?", (project_id,)
        ).fetchall()
    for row in rows:
        try:
            storage.delete(row["stored_filename"])
        except Exception:
            pass

    db.delete_project(project_id)
    return {"deleted": True}
