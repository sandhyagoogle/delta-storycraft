"""Stage 2 & 3 Style Key, Asset Foundry, Safe Upload, and Automated Vision QA routes."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile

from app.config import MAX_UPLOAD_BYTES
from app.db import db
from app.models import CreateAssetRequest, GenerateAssetRequest, UpdateAssetRequest
from app.security import (
    SessionRecord,
    rate_limiter,
    require_authenticated_session,
    validate_and_store_image_upload,
    validate_uuid,
)
from app.services.asset_foundry import generate_asset_image, run_asset_vision_qa
from app.services.jobs import job_manager
from app.services.scene_studio import recompile_scene
from app.services.style_studio import sync_style_key_asset_to_config

router = APIRouter(prefix="/api/projects/{project_id}/assets", tags=["assets"])


@router.post("")
async def add_asset(
    project_id: str,
    body: CreateAssetRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    if not db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found.")
    asset = db.create_asset(
        project_id=project_id,
        kind=body.kind,
        name=body.name.strip(),
        description=body.description.strip(),
        visual_prompt=body.visual_prompt.strip(),
    )
    return {"asset": asset}


@router.post("/{asset_id}/update")
async def update_asset(
    project_id: str,
    asset_id: str,
    body: UpdateAssetRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    validate_uuid(asset_id, "asset_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    existing = db.get_asset(asset_id)
    if not existing or existing["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Asset not found.")

    fields = body.model_dump(exclude_none=True)
    if "approved" in fields:
        fields["approved"] = int(bool(fields["approved"]))
    updated = db.update_asset(asset_id, **fields)

    # Locking the Master Style Key advances project stage to assets and syncs style_config
    if existing["kind"] == "style_key":
        if updated:
            sync_style_key_asset_to_config(project_id, updated)
        if fields.get("approved") == 1:
            db.update_project_fields(project_id, status="assets")

    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])
    return {"asset": updated}


@router.post("/{asset_id}/generate")
async def trigger_generate_asset(
    project_id: str,
    asset_id: str,
    body: GenerateAssetRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    validate_uuid(asset_id, "asset_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 30)
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Asset not found.")

    async def _run(job_id: str):
        db.update_job(job_id, progress_pct=35, message=f"Generating {asset['name']} with Nano Banana 2.1...")
        res = await asyncio.to_thread(
            generate_asset_image,
            project_id,
            asset_id,
            prompt_override=body.prompt_override,
            use_qa_patch=body.use_qa_patch,
        )
        return res

    job = job_manager.spawn(
        project_id=project_id,
        job_type="asset_generate",
        target_id=asset_id,
        initial_message=f"Queued image generation for {asset['name']}",
        coro_factory=_run,
    )
    return {"job": job}


@router.post("/generate-all")
async def trigger_generate_all_assets(
    project_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    assets = [a for a in db.list_assets(project_id) if a["kind"] != "style_key" and not a["approved"]]
    if not assets:
        return {"message": "All assets are already approved.", "job": None}

    async def _run(job_id: str):
        total = len(assets)
        fails = 0
        for idx, asset in enumerate(assets, start=1):
            pct = int(((idx - 1) / max(1, total)) * 90) + 5
            updated_j = db.update_job(
                job_id,
                progress_pct=pct,
                message=f"Generating & Vision-QA checking {asset['name']} ({idx}/{total})...",
            )
            if updated_j:
                await job_manager.publish(project_id, "job_update", updated_j)
            res = await asyncio.to_thread(generate_asset_image, project_id, asset["id"])
            if res["qa_report"]["status"] != "pass":
                fails += 1
            await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

        summary = (
            f"Generated {total} assets ({fails} flagged by Vision QA for 1-click patch)"
            if fails
            else f"Generated {total} assets — all passed Vision QA"
        )
        return {"message": summary}

    job = job_manager.spawn(
        project_id=project_id,
        job_type="asset_batch",
        target_id=None,
        initial_message=f"Generating {len(assets)} style-locked assets...",
        coro_factory=_run,
    )
    return {"job": job}


@router.post("/{asset_id}/qa")
async def trigger_asset_qa(
    project_id: str,
    asset_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    validate_uuid(asset_id, "asset_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 30)
    project = db.get_project(project_id)
    asset = db.get_asset(asset_id)
    if not project or not asset or asset["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Asset not found.")
    if not asset.get("media_id"):
        raise HTTPException(status_code=400, detail="Generate or upload an image before running Vision QA.")

    report = await asyncio.to_thread(run_asset_vision_qa, project, asset)
    return {"asset": db.get_asset(asset_id), "qa_report": report}


@router.post("/{asset_id}/upload")
async def upload_custom_asset_image(
    project_id: str,
    asset_id: str,
    request: Request,
    file: UploadFile = File(...),
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    validate_uuid(asset_id, "asset_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 30)
    project = db.get_project(project_id)
    asset = db.get_asset(asset_id)
    if not project or not asset or asset["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Asset not found.")

    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    stored_name, mime, byte_size, _ = validate_and_store_image_upload(raw, file.filename or "upload.png")
    media = db.create_media_file(project_id, stored_name, mime, byte_size)
    next_version = int(asset.get("version") or 0) + 1
    updated = db.update_asset(
        asset_id,
        media_id=media["id"],
        version=next_version,
        qa_status="pending",
        approved=0,
    )
    assert updated is not None
    report = await asyncio.to_thread(run_asset_vision_qa, project, updated)
    refreshed = db.get_asset(asset_id)
    if asset["kind"] == "style_key" and refreshed:
        sync_style_key_asset_to_config(project_id, refreshed, source_type="image")
    return {"asset": refreshed, "qa_report": report}
