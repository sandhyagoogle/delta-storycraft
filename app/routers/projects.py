"""Stage 1 & Project Lifecycle API routes."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request

from app.db import db
from app.models import (
    CreateProjectRequest,
    GenerateBlueprintRequest,
    UpdateProjectSettingsRequest,
)
from app.security import (
    SessionRecord,
    rate_limiter,
    require_authenticated_session,
    validate_uuid,
)
from app.services.planner import build_and_persist_blueprint, create_intake_questions
from app.services.scene_studio import recompile_scene
from app.services.storage import get_media_storage
from app.services.style_studio import get_normalized_style_config

router = APIRouter(prefix="/api/projects", tags=["projects"])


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
    project = db.create_project(
        title=title,
        premise=body.premise.strip(),
        audience=body.audience.strip(),
        target_duration_sec=body.target_duration_sec,
        aspect_ratio=body.aspect_ratio,
        resolution=body.resolution,
        pacing_template=body.pacing_template,
        narrator_voice=body.narrator_voice,
        narrator_style=body.narrator_style.strip(),
        intake_questions=questions,
    )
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
    return {
        "project": project,
        "style_config": style_config,
        "assets": assets_list,
        "scenes": db.list_scenes(project_id),
        "rules": db.list_rules(project_id=project_id),
        "jobs": db.list_jobs(project_id, limit=25),
    }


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
