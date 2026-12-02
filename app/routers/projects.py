"""Stage 1 & Project Lifecycle API routes."""

from __future__ import annotations

import asyncio
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response

from app.config import MAX_BACKUP_UPLOAD_BYTES
from app.db import db
from app.models import (
    CreateProjectRequest,
    GenerateBlueprintRequest,
    PreviewVoiceRequest,
    SaveFilmBackupRequest,
    UpdateProjectSettingsRequest,
)
from app.security import (
    SessionRecord,
    rate_limiter,
    require_authenticated_session,
    validate_uuid,
)
from app.services.asset_foundry import (
    build_style_conditioned_asset_prompt,
    ensure_character_profile,
    preview_tts_voice,
)
from app.services.backup_service import (
    build_film_backup_zip,
    list_recoverable_backups,
    restore_film_from_saved_backup,
    restore_film_from_zip_bytes,
    safe_backup_download_filename,
    save_film_backup,
)
from app.services.planner import build_and_persist_blueprint, create_intake_questions
from app.services.scene_studio import recompile_scene
from app.services.script_parser import (
    MAX_SCRIPT_UPLOAD_BYTES,
    parse_uploaded_script,
    sanitize_script_filename,
)
from app.services.storage import get_media_storage, validate_backup_id
from app.services.style_studio import get_normalized_style_config

router = APIRouter(prefix="/api/projects", tags=["projects"])


# ---------- Film Save & Recovery Routes (placed BEFORE /{project_id}) ----------


@router.get("/backups")
async def list_saved_film_backups(
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "read", 60)
    backups = await asyncio.to_thread(list_recoverable_backups)
    return {"backups": backups}


@router.get("/backups/{backup_id}/download")
async def download_saved_film_backup(
    backup_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "read", 30)
    try:
        clean_id = validate_backup_id(backup_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid backup identifier.")
    storage = get_media_storage()
    try:
        raw = await asyncio.to_thread(storage.get_backup_bytes, clean_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Saved backup not found.")
    rec = db.get_backup_record(clean_id)
    fname = safe_backup_download_filename((rec or {}).get("project_title") or "film")
    return Response(
        content=raw,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/backups/{backup_id}/restore")
async def restore_saved_film_backup(
    backup_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "write", 20)
    try:
        clean_id = validate_backup_id(backup_id)
        restored = await asyncio.to_thread(restore_film_from_saved_backup, clean_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Saved backup not found.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return restored


@router.post("/import-backup")
async def import_film_backup_upload(
    request: Request,
    file: UploadFile = File(...),
    _session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "write", 15)
    raw = await file.read(MAX_BACKUP_UPLOAD_BYTES + 1)
    if len(raw) > MAX_BACKUP_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Backup file exceeds {MAX_BACKUP_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
        )
    try:
        restored = await asyncio.to_thread(restore_film_from_zip_bytes, raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return restored


@router.post("/parse-script")
async def parse_script_upload(
    request: Request,
    file: UploadFile = File(...),
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Parse an uploaded script (.txt, .md, .fountain, .docx, .fdx) safely in memory without writing to disk."""
    rate_limiter.check(request.client.host if request.client else "local", "write", 25)
    raw = await file.read(MAX_SCRIPT_UPLOAD_BYTES + 1)
    if len(raw) > MAX_SCRIPT_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Script file exceeds the {MAX_SCRIPT_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.",
        )
    try:
        parsed = await asyncio.to_thread(parse_uploaded_script, raw, file.filename or "script.txt")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "filename": parsed.filename,
        "format": parsed.format,
        "text": parsed.text,
        "suggested_title": parsed.suggested_title,
        "suggested_premise": parsed.suggested_premise,
        "word_count": parsed.word_count,
        "estimated_scenes": parsed.estimated_scenes,
        "truncated": parsed.truncated,
    }


@router.get("")
async def list_projects(
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "read", 120)
    return {"projects": db.list_projects()}


@router.post("")
async def create_project(
    body: CreateProjectRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    rate_limiter.check(request.client.host if request.client else "local", "gen", 30)
    clean_script = (body.source_script or "").strip()
    clean_script_name = sanitize_script_filename(body.script_filename) if body.script_filename else ""
    if body.skip_intake_questions:
        suggested_title = body.premise.strip()[:52].rstrip(".") or "Untitled Film"
        questions: list[dict] = []
    else:
        suggested_title, questions = await asyncio.to_thread(
            create_intake_questions,
            body.premise,
            body.audience,
            body.target_duration_sec,
            body.pacing_template,
        )
    title = (body.title or "").strip() or suggested_title
    voice_user_locked = body.narrator_voice is not None
    initial_voice = body.narrator_voice or "Charon"
    project = db.create_project(
        title=title,
        premise=body.premise.strip(),
        audience=body.audience.strip(),
        target_duration_sec=body.target_duration_sec,
        aspect_ratio=body.aspect_ratio,
        resolution=body.resolution,
        pacing_template=body.pacing_template,
        narrator_voice=initial_voice,
        narrator_style=body.narrator_style.strip(),
        intake_questions=questions,
        source_script=clean_script,
        script_filename=clean_script_name,
    )
    if voice_user_locked:
        project = db.update_project_fields(
            project["id"],
            style_guide_json='{"voice_user_locked": true}',
        ) or project
    return {"project": project}


@router.get("/{project_id}")
async def get_project_workspace(
    project_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "read", 120)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    assets_list = db.list_assets(project_id)
    style_asset = next((a for a in assets_list if a["kind"] == "style_key"), None)
    style_config = get_normalized_style_config(project, style_asset=style_asset)
    project["style_config"] = style_config
    visual_cfg = style_config.get("visual") or {}
    has_step2_ref = bool(
        visual_cfg.get("keyframe_media_id")
        or (visual_cfg.get("media_kind") == "image" and visual_cfg.get("media_id"))
        or (style_asset and style_asset.get("media_id"))
    )
    for asset in assets_list:
        if asset["kind"] == "character":
            asset["character_profile"] = ensure_character_profile(asset, project)
        asset["compiled_image_prompt"] = build_style_conditioned_asset_prompt(
            project,
            asset,
            asset.get("visual_prompt", ""),
            has_style_reference_image=has_step2_ref,
        )
    return {
        "project": project,
        "style_config": style_config,
        "assets": assets_list,
        "scenes": db.list_scenes(project_id),
        "rules": db.list_rules(project_id=project_id),
        "jobs": db.list_jobs(project_id, limit=25),
        "backups": db.list_backup_records(project_id=project_id),
    }


@router.post("/{project_id}/upload-script")
async def upload_project_script(
    project_id: str,
    request: Request,
    file: UploadFile = File(...),
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Upload a script file onto an existing project and adapt its Storyboard faithfully from the script."""
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    raw = await file.read(MAX_SCRIPT_UPLOAD_BYTES + 1)
    if len(raw) > MAX_SCRIPT_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Script file exceeds the {MAX_SCRIPT_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.",
        )
    try:
        parsed = await asyncio.to_thread(parse_uploaded_script, raw, file.filename or "script.txt")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    update_fields: dict = {
        "source_script": parsed.text,
        "script_filename": parsed.filename,
    }
    if not (project.get("premise") or "").strip():
        update_fields["premise"] = parsed.suggested_premise
    db.update_project_fields(project_id, **update_fields)

    blueprint = await asyncio.to_thread(
        build_and_persist_blueprint,
        project_id,
        project.get("intake_answers") or {},
    )
    return {
        "script": {
            "filename": parsed.filename,
            "format": parsed.format,
            "word_count": parsed.word_count,
            "estimated_scenes": parsed.estimated_scenes,
            "truncated": parsed.truncated,
        },
        **blueprint,
    }


@router.post("/{project_id}/voices/preview")
async def preview_project_voice(
    project_id: str,
    body: PreviewVoiceRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Synthesize a live audition WAV clip for any of the 30 Gemini 3.8 Flash TTS voices."""
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 40)
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")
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
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Save a complete recoverable backup snapshot of the entire film (metadata + all media)."""
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 20)
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")
    label = (body.label if body else "").strip()
    try:
        backup = await asyncio.to_thread(save_film_backup, project_id, label)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "backup": backup,
        "backups": db.list_backup_records(project_id=project_id),
    }


@router.get("/{project_id}/export-backup")
async def export_project_film_backup_download(
    project_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Export and download a complete self-contained .zip backup of the active film."""
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "read", 20)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    zip_bytes, _ = await asyncio.to_thread(build_film_backup_zip, project_id)
    fname = safe_backup_download_filename(project.get("title") or "film")
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/{project_id}/blueprint")
async def generate_blueprint(
    project_id: str,
    body: GenerateBlueprintRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")
    result = await asyncio.to_thread(build_and_persist_blueprint, project_id, body.answers)
    return result


@router.post("/{project_id}/settings")
async def update_project_settings(
    project_id: str,
    body: UpdateProjectSettingsRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")

    fields = body.model_dump(exclude_none=True)
    updated = db.update_project_fields(project_id, **fields)
    # Recompile scenes if narrative/visual settings changed
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])
    return {"project": updated}


@router.post("/{project_id}/delete")
async def delete_project(
    project_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 30)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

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
