"""Stage 2 & 3 Style Key, Asset Foundry, Safe Upload, and Automated Vision QA routes."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile

from app.config import MAX_UPLOAD_BYTES
from app.db import db
from app.models import (
    ApproveAssetsRequest,
    CreateAssetRequest,
    GenerateAllAssetsRequest,
    GenerateAssetGroupRequest,
    GenerateAssetRequest,
    GenerateCharacterRequest,
    SuggestCharacterActingRequest,
    UpdateAssetRequest,
    UpdateCharacterVoiceRequest,
)
from app.security import (
    SessionRecord,
    annotate_project_for_session,
    rate_limiter,
    require_authenticated_session,
    require_project_write,
    validate_and_store_image_upload,
    validate_uuid,
)
from app.services.asset_foundry import (
    analyze_and_presplit_multiview_assets,
    ensure_character_profile,
    generate_asset_image,
    generate_character_persona,
    run_asset_vision_qa,
    save_character_voice,
    split_asset_into_two_views,
    suggest_character_acting_style,
)
from app.services.jobs import job_manager
from app.services.scene_studio import recompile_scene
from app.services.style_studio import sync_style_key_asset_to_config

router = APIRouter(
    prefix="/api/projects/{project_id}/assets",
    tags=["assets"],
    dependencies=[Depends(require_project_write)],
)


@router.post("")
async def add_asset(
    project_id: str,
    body: CreateAssetRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    char_profile = None
    if body.kind == "character":
        char_profile = ensure_character_profile(
            {
                "name": body.name.strip(),
                "description": body.description.strip(),
                "visual_prompt": (body.portrait_prompt or body.visual_prompt).strip(),
                "character_profile": {
                    "portrait_prompt": (body.portrait_prompt or "").strip(),
                    "full_body_prompt": (body.full_body_prompt or "").strip(),
                    "acting_style": (body.acting_style or "").strip(),
                },
            },
            project,
        )
    asset = db.create_asset(
        project_id=project_id,
        kind=body.kind,
        name=body.name.strip(),
        description=body.description.strip(),
        visual_prompt=(char_profile["portrait_prompt"] if char_profile else body.visual_prompt.strip()),
        character_profile=char_profile,
    )
    return {"asset": asset}


@router.post("/approve")
async def approve_generated_assets(
    project_id: str,
    request: Request,
    body: Optional[ApproveAssetsRequest] = None,
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Approve existing generated Cast & Sets assets as-is (without regenerating) and optionally advance to Scenes."""
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "write", 60)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    req = body or ApproveAssetsRequest()
    candidates: list[dict[str, Any]] = []
    if req.asset_ids is not None:
        seen: set[str] = set()
        for raw_id in req.asset_ids:
            validate_uuid(raw_id, "asset_id")
            if raw_id in seen:
                continue
            seen.add(raw_id)
            row = db.get_asset(raw_id)
            if not row or row["project_id"] != project_id or row["kind"] == "style_key":
                raise HTTPException(status_code=404, detail="Asset not found in project.")
            candidates.append(row)
    else:
        candidates = [a for a in db.list_assets(project_id) if a["kind"] != "style_key"]

    approved_ids: list[str] = []
    for asset in candidates:
        profile: Optional[dict[str, Any]] = None
        if asset["kind"] == "character":
            profile = ensure_character_profile(asset, project)
            has_media = bool(profile.get("portrait_media_id") or asset.get("media_id"))
        else:
            has_media = bool(asset.get("media_id"))
        if not has_media:
            continue

        fb_needs_pass = bool(
            profile is not None
            and profile.get("full_body_media_id")
            and profile.get("full_body_qa_status") != "pass"
        )
        needs_update = (
            not bool(asset.get("approved"))
            or asset.get("qa_status") != "pass"
            or fb_needs_pass
        )
        if not needs_update:
            continue

        upd_kwargs: dict[str, Any] = {
            "approved": 1,
            "qa_status": "pass",
        }
        if profile is not None:
            if profile.get("full_body_media_id"):
                profile["full_body_qa_status"] = "pass"
            upd_kwargs["character_profile_json"] = json.dumps(profile)
        db.update_asset(asset["id"], **upd_kwargs)
        approved_ids.append(asset["id"])

    if req.advance_to_scenes and project.get("status") in ("intake", "blueprint", "style_key", "assets"):
        project = db.update_project_fields(project_id, status="scenes") or project

    if approved_ids:
        for sc in db.list_scenes(project_id):
            recompile_scene(project_id, sc["id"])

    return {
        "approved_count": len(approved_ids),
        "approved_ids": approved_ids,
        "project": annotate_project_for_session(project, session),
    }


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
    project = db.get_project(project_id)
    existing = db.get_asset(asset_id)
    if not project or not existing or existing["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Asset not found.")

    fields = body.model_dump(exclude_none=True)
    portrait_prompt_upd = fields.pop("portrait_prompt", None)
    full_body_prompt_upd = fields.pop("full_body_prompt", None)
    acting_style_upd = fields.pop("acting_style", None)
    if existing["kind"] == "style_key":
        fields.pop("kind", None)
    if "approved" in fields:
        fields["approved"] = int(bool(fields["approved"]))
        # Manual director approval ("✓ Keep Anyway") overrides prior QA warnings cleanly
        if fields["approved"] == 1:
            fields["qa_status"] = "pass"
            if existing["kind"] == "character":
                profile = ensure_character_profile(existing, project)
                if profile.get("full_body_media_id"):
                    profile["full_body_qa_status"] = "pass"
                fields["character_profile_json"] = json.dumps(profile)

    effective_kind = fields.get("kind") or existing["kind"]
    if effective_kind == "character" and (
        portrait_prompt_upd is not None
        or full_body_prompt_upd is not None
        or acting_style_upd is not None
    ):
        profile = ensure_character_profile(existing, project)
        if portrait_prompt_upd is not None and portrait_prompt_upd.strip():
            profile["portrait_prompt"] = portrait_prompt_upd.strip()
            fields.setdefault("visual_prompt", portrait_prompt_upd.strip())
        if full_body_prompt_upd is not None and full_body_prompt_upd.strip():
            profile["full_body_prompt"] = full_body_prompt_upd.strip()
        if acting_style_upd is not None:
            profile["acting_style"] = acting_style_upd.strip()[:600]
        fields["character_profile_json"] = json.dumps(profile)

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
    project = db.get_project(project_id)
    asset = db.get_asset(asset_id)
    if not project or not asset or asset["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Asset not found.")

    fast_img = body.image_quality == "fast"
    engine_label = "Fast Flash Image" if fast_img else "Nano Banana Pro"
    should_check_multiview = (
        asset["kind"] in ("prop", "location")
        and not asset.get("media_id")
        and not (asset.get("view_group") or {}).get("group_id")
        and not body.use_qa_patch
        and not body.skip_multiview_check
    )

    async def _run(job_id: str):
        if should_check_multiview:
            if body.prompt_override and body.prompt_override.strip():
                db.update_asset(asset_id, visual_prompt=body.prompt_override.strip())
            u0 = db.update_job(
                job_id,
                progress_pct=15,
                message=f"Analyzing if {asset['name']} needs multiple single-perspective views...",
            )
            if u0:
                await job_manager.publish(project_id, "job_update", u0)
            presplit = await asyncio.to_thread(analyze_and_presplit_multiview_assets, project_id, [asset_id])
            if presplit.get("split_groups"):
                grp = presplit["split_groups"][0]
                v_ids = grp["asset_ids"]
                labels_str = " + ".join(grp["view_labels"])
                u1 = db.update_job(
                    job_id,
                    progress_pct=30,
                    message=f"Pre-split {grp['group_name']} ({labels_str}) — generating {len(v_ids)} clean views...",
                    meta={"running_ids": list(v_ids), "queued_ids": []},
                )
                if u1:
                    await job_manager.publish(project_id, "job_update", u1)
                await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

                from app.services.asset_foundry import _ensure_visual_style_dna, _load_step2_visual_style

                preloaded_style = await asyncio.to_thread(_load_step2_visual_style, project)
                await asyncio.to_thread(_ensure_visual_style_dna, project, preloaded_style[0], preloaded_style[1])

                async def _gen_view(vid: str):
                    res_v = await asyncio.to_thread(
                        generate_asset_image,
                        project_id,
                        vid,
                        fast_image=fast_img,
                        preloaded_style=preloaded_style,
                    )
                    await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})
                    return res_v

                results = await asyncio.gather(*[_gen_view(vid) for vid in v_ids])
                return {
                    "split_group": grp,
                    "results": results,
                    "message": f"Pre-split {grp['group_name']} into {labels_str} & generated all {len(v_ids)} views",
                }

        u = db.update_job(job_id, progress_pct=35, message=f"Generating {asset['name']} with {engine_label}...")
        if u:
            await job_manager.publish(project_id, "job_update", u)
        res = await asyncio.to_thread(
            generate_asset_image,
            project_id,
            asset_id,
            prompt_override=body.prompt_override,
            use_qa_patch=body.use_qa_patch,
            fast_image=fast_img,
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


@router.post("/generate-group")
async def trigger_generate_asset_group(
    project_id: str,
    body: GenerateAssetGroupRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Generate or regenerate all views of a grouped multi-view Prop or Set in parallel."""
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    valid_assets: list[dict] = []
    seen: set[str] = set()
    for raw_id in body.asset_ids:
        validate_uuid(raw_id, "asset_id")
        if raw_id in seen:
            continue
        seen.add(raw_id)
        row = db.get_asset(raw_id)
        if not row or row["project_id"] != project_id or row["kind"] == "style_key":
            raise HTTPException(status_code=404, detail="Asset not found in project.")
        valid_assets.append(row)

    if not valid_assets:
        raise HTTPException(status_code=400, detail="No valid views specified.")

    fast_img = body.image_quality == "fast"
    vg0 = valid_assets[0].get("view_group") if isinstance(valid_assets[0].get("view_group"), dict) else {}
    group_name = str(vg0.get("group_name") or valid_assets[0]["name"])
    v_ids = [a["id"] for a in valid_assets]

    async def _run(job_id: str):
        from app.services.asset_foundry import _ensure_visual_style_dna, _load_step2_visual_style

        preloaded_style = await asyncio.to_thread(_load_step2_visual_style, project)
        await asyncio.to_thread(_ensure_visual_style_dna, project, preloaded_style[0], preloaded_style[1])

        u = db.update_job(
            job_id,
            progress_pct=25,
            message=f"Generating {len(valid_assets)} views for {group_name}...",
            meta={"running_ids": list(v_ids), "queued_ids": []},
        )
        if u:
            await job_manager.publish(project_id, "job_update", u)

        running = list(v_ids)
        done: list[str] = []

        async def _one(a_row: dict):
            res_v = await asyncio.to_thread(
                generate_asset_image,
                project_id,
                a_row["id"],
                fast_image=fast_img,
                preloaded_style=preloaded_style,
            )
            if a_row["id"] in running:
                running.remove(a_row["id"])
            done.append(a_row["id"])
            pct = min(95, 25 + int((len(done) / max(1, len(valid_assets))) * 70))
            uj = db.update_job(
                job_id,
                progress_pct=pct,
                message=f"Generated {len(done)}/{len(valid_assets)} views for {group_name}...",
                meta={"running_ids": list(running), "queued_ids": [], "completed_ids": list(done)},
            )
            if uj:
                await job_manager.publish(project_id, "job_update", uj)
            await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})
            return res_v

        results = await asyncio.gather(*[_one(a) for a in valid_assets])
        return {
            "results": results,
            "message": f"Generated all {len(valid_assets)} views for {group_name}",
        }

    job = job_manager.spawn(
        project_id=project_id,
        job_type="asset_split_generate",
        target_id=valid_assets[0]["id"],
        initial_message=f"Queued {len(valid_assets)} views for {group_name}...",
        coro_factory=_run,
        initial_meta={"running_ids": list(v_ids), "queued_ids": []},
    )
    return {"job": job}


@router.post("/generate-all")
async def trigger_generate_all_assets(
    project_id: str,
    request: Request,
    body: Optional[GenerateAllAssetsRequest] = None,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    validate_uuid(project_id, "project_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 15)
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    force_all = bool(body and body.force)
    fast_img = bool(body and body.image_quality == "fast")

    def _needs_generation(a: dict) -> bool:
        if a["kind"] == "style_key":
            return False
        if force_all or not a["approved"] or not a.get("media_id"):
            return True
        if a["kind"] == "character":
            cp = a.get("character_profile") if isinstance(a.get("character_profile"), dict) else {}
            if not cp.get("full_body_media_id") or cp.get("full_body_qa_status") != "pass":
                return True
        return False

    assets = [a for a in db.list_assets(project_id) if _needs_generation(a)]
    if not assets:
        return {"message": "All assets are already approved.", "job": None}

    item_modes: dict[str, str] = {}
    for a in assets:
        if a["kind"] == "character":
            cp = a.get("character_profile") if isinstance(a.get("character_profile"), dict) else {}
            portrait_ok = (
                not force_all
                and bool(cp.get("portrait_media_id") or a.get("media_id"))
                and a.get("qa_status") == "pass"
            )
            item_modes[a["id"]] = "full_body" if portrait_ok else "both"
        else:
            item_modes[a["id"]] = "single"

    queued_ids = [a["id"] for a in assets]
    running_ids: list[str] = []
    completed_ids: list[str] = []
    failed_ids: list[str] = []
    initial_meta = {
        "queued_ids": list(queued_ids),
        "running_ids": [],
        "completed_ids": [],
        "failed_ids": [],
        "total": len(assets),
        "item_modes": item_modes,
    }

    async def _run(job_id: str):
        from app.services.asset_foundry import _ensure_visual_style_dna, _load_step2_visual_style

        total = len(assets)
        fails = 0
        completed = 0
        sem = asyncio.Semaphore(6)
        loop = asyncio.get_running_loop()

        def _snapshot_meta() -> dict:
            return {
                "queued_ids": list(queued_ids),
                "running_ids": list(running_ids),
                "completed_ids": list(completed_ids),
                "failed_ids": list(failed_ids),
                "total": total,
                "item_modes": item_modes,
            }

        # Step 0: Proactively analyze Props & Sets for multi-view needs BEFORE generating images!
        prop_loc_ids = [a["id"] for a in assets if a["kind"] in ("prop", "location")]
        presplit_note = ""
        if prop_loc_ids:
            u_pre = db.update_job(
                job_id,
                progress_pct=5,
                message="Analyzing props & sets for multi-view needs before generating...",
                meta=_snapshot_meta(),
            )
            if u_pre:
                await job_manager.publish(project_id, "job_update", u_pre)
            presplit_res = await asyncio.to_thread(
                analyze_and_presplit_multiview_assets,
                project_id,
                prop_loc_ids,
            )
            if presplit_res.get("split_groups"):
                # Refresh existing assets (View 1 prompts/names updated) and append new sibling views to batch
                refreshed_by_id = {a["id"]: a for a in db.list_assets(project_id)}
                assets[:] = [refreshed_by_id.get(a["id"], a) for a in assets]
                for new_aid in presplit_res.get("new_asset_ids") or []:
                    new_row = refreshed_by_id.get(new_aid)
                    if new_row and new_aid not in queued_ids:
                        assets.append(new_row)
                        queued_ids.append(new_aid)
                        item_modes[new_aid] = "single"
                total = len(assets)
                split_names = ", ".join(
                    f"{g['group_name']} ({'+'.join(g['view_labels'])})" for g in presplit_res["split_groups"][:3]
                )
                presplit_note = f" (pre-split {split_names})"
                u_split = db.update_job(
                    job_id,
                    progress_pct=8,
                    message=f"Pre-split multi-view assets: {split_names} — generating {total} references...",
                    meta=_snapshot_meta(),
                )
                if u_split:
                    await job_manager.publish(project_id, "job_update", u_split)
                await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

        # Preload Step 2 style reference image & DNA ONCE for the entire batch (avoids redundant GCS RPCs)
        preloaded_style = await asyncio.to_thread(_load_step2_visual_style, project)
        await asyncio.to_thread(_ensure_visual_style_dna, project, preloaded_style[0], preloaded_style[1])

        def _push_progressive_refresh() -> None:
            try:
                asyncio.run_coroutine_threadsafe(
                    job_manager.publish(project_id, "project_refresh", {"project_id": project_id}),
                    loop,
                )
            except RuntimeError:
                pass

        async def _one(asset: dict):
            nonlocal fails, completed
            aid = asset["id"]
            async with sem:
                if aid in queued_ids:
                    queued_ids.remove(aid)
                if aid not in running_ids:
                    running_ids.append(aid)
                start_pct = max(10, int((completed / max(1, total)) * 90))
                started_j = db.update_job(
                    job_id,
                    progress_pct=start_pct,
                    message=f"Generating {asset['name']} ({completed + 1}/{total})...",
                    meta=_snapshot_meta(),
                )
                if started_j:
                    await job_manager.publish(project_id, "job_update", started_j)
                try:
                    if asset["kind"] == "character":
                        char_mode = item_modes.get(aid, "both")
                        res = await asyncio.to_thread(
                            generate_character_persona,
                            project_id,
                            aid,
                            mode=char_mode,
                            include_video=False,
                            include_voice_preview=False,
                            fast_image=fast_img,
                            preloaded_style=preloaded_style,
                            on_step_ready=_push_progressive_refresh,
                        )
                    else:
                        res = await asyncio.to_thread(
                            generate_asset_image,
                            project_id,
                            aid,
                            fast_image=fast_img,
                            preloaded_style=preloaded_style,
                        )
                    if res["qa_report"]["status"] != "pass":
                        fails += 1
                    if aid in running_ids:
                        running_ids.remove(aid)
                    completed_ids.append(aid)
                except Exception:
                    fails += 1
                    if aid in running_ids:
                        running_ids.remove(aid)
                    failed_ids.append(aid)
                completed += 1
                pct = int((completed / max(1, total)) * 95)
                updated_j = db.update_job(
                    job_id,
                    progress_pct=pct,
                    message=f"Generated {completed}/{total} assets in Step 2 Visual Style...",
                    meta=_snapshot_meta(),
                )
                if updated_j:
                    await job_manager.publish(project_id, "job_update", updated_j)
                await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

        await asyncio.gather(*[_one(a) for a in assets])

        summary = (
            f"Generated {total} assets{presplit_note} ({fails} flagged or failed — review below)"
            if fails
            else f"Generated {total} assets{presplit_note} — all matched Step 2 Visual Style"
        )
        return {"message": summary, "meta": _snapshot_meta()}

    job = job_manager.spawn(
        project_id=project_id,
        job_type="asset_batch",
        target_id=None,
        initial_message=f"Queued {len(assets)} assets in your Step 2 Visual Style...",
        coro_factory=_run,
        initial_meta=initial_meta,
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
    view: Literal["default", "portrait", "full_body"] = Query(default="default"),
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

    if asset["kind"] == "character" and view == "full_body":
        profile = ensure_character_profile(asset, project)
        profile["full_body_media_id"] = media["id"]
        profile["full_body_version"] = int(profile.get("full_body_version") or 0) + 1
        profile["full_body_qa_status"] = "pass"
        profile["full_body_qa_report"] = {"status": "pass", "summary": "Custom full-body image uploaded."}
        updated = db.update_asset(asset_id, character_profile_json=json.dumps(profile))
        for sc in db.list_scenes(project_id):
            recompile_scene(project_id, sc["id"])
        return {"asset": updated, "qa_report": profile["full_body_qa_report"]}

    next_version = int(asset.get("version") or 0) + 1
    update_kwargs = {
        "media_id": media["id"],
        "version": next_version,
        "qa_status": "pending",
        "approved": 0,
    }
    if asset["kind"] == "character":
        profile = ensure_character_profile(asset, project)
        profile["portrait_media_id"] = media["id"]
        profile["portrait_version"] = next_version
        update_kwargs["character_profile_json"] = json.dumps(profile)
    updated = db.update_asset(asset_id, **update_kwargs)
    assert updated is not None
    report = await asyncio.to_thread(run_asset_vision_qa, project, updated)
    refreshed = db.get_asset(asset_id)
    if asset["kind"] == "style_key" and refreshed:
        sync_style_key_asset_to_config(project_id, refreshed, source_type="image")
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])
    return {"asset": refreshed, "qa_report": report}


@router.post("/{asset_id}/split-views")
async def trigger_split_asset_views(
    project_id: str,
    asset_id: str,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Split a multi-perspective asset into 2 separate single-view assets and generate both images."""
    validate_uuid(project_id, "project_id")
    validate_uuid(asset_id, "asset_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Asset not found.")
    if asset["kind"] == "style_key":
        raise HTTPException(status_code=400, detail="Cannot split Master Style Key.")

    split_res = await asyncio.to_thread(split_asset_into_two_views, project_id, asset_id)
    primary = split_res["primary_asset"]
    secondary = split_res["secondary_asset"]
    await job_manager.publish(project_id, "project_refresh", {"project_id": project_id})

    async def _run(job_id: str):
        u = db.update_job(
            job_id,
            progress_pct=25,
            message=f"Generating {primary['name']} & {secondary['name']} as separate single-view images...",
        )
        if u:
            await job_manager.publish(project_id, "job_update", u)
        res1, res2 = await asyncio.gather(
            asyncio.to_thread(generate_asset_image, project_id, primary["id"]),
            asyncio.to_thread(generate_asset_image, project_id, secondary["id"]),
        )
        return {
            "primary": res1,
            "secondary": res2,
            "message": f"Split into {primary['name']} and {secondary['name']}",
        }

    job = job_manager.spawn(
        project_id=project_id,
        job_type="asset_split_generate",
        target_id=asset_id,
        initial_message=f"Splitting {asset['name']} into 2 single-view references...",
        coro_factory=_run,
        initial_meta={"running_ids": [primary["id"], secondary["id"]], "queued_ids": []},
    )
    return {
        "primary_asset": primary,
        "secondary_asset": secondary,
        "job": job,
    }


@router.post("/{asset_id}/voice")
async def update_character_voice_profile(
    project_id: str,
    asset_id: str,
    body: UpdateCharacterVoiceRequest,
    request: Request,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Attach or customize a Voice Profile (from all 30 Gemini TTS voices) on a Character asset."""
    validate_uuid(project_id, "project_id")
    validate_uuid(asset_id, "asset_id")
    if body.voice_preview_media_id:
        validate_uuid(body.voice_preview_media_id, "voice_preview_media_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 40)
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Asset not found.")
    if asset["kind"] != "character":
        raise HTTPException(status_code=400, detail="Voice profiles can only be assigned to Character assets.")
    try:
        return await asyncio.to_thread(
            save_character_voice,
            project_id,
            asset_id,
            base_voice=body.base_voice,
            voice_name=body.voice_name,
            performance_style=body.performance_style,
            sample_dialogue=body.sample_dialogue,
            voice_preview_media_id=body.voice_preview_media_id,
            use_video_reference=body.use_video_reference,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{asset_id}/generate-character")
async def trigger_generate_character_persona(
    project_id: str,
    asset_id: str,
    request: Request,
    body: Optional[GenerateCharacterRequest] = None,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Generate a Living Character Persona: Portrait + 3s Omni Character Reference Video + Voice Preview."""
    validate_uuid(project_id, "project_id")
    validate_uuid(asset_id, "asset_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 20)
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Asset not found.")
    if asset["kind"] != "character":
        raise HTTPException(status_code=400, detail="Character Persona generation is only available for Character assets.")

    req = body or GenerateCharacterRequest()
    mode_labels = {
        "portrait": f"Generating Portrait for {asset['name']}...",
        "full_body": f"Generating Full Body for {asset['name']} using Portrait as reference...",
        "reel": f"Generating {req.duration_sec}s Living Character Reel for {asset['name']}...",
        "both": f"Generating Portrait → Full Body for {asset['name']} (2 reference images)...",
    }

    async def _run(job_id: str):
        loop = asyncio.get_running_loop()

        def _push_progressive_refresh() -> None:
            try:
                asyncio.run_coroutine_threadsafe(
                    job_manager.publish(project_id, "project_refresh", {"project_id": project_id}),
                    loop,
                )
            except RuntimeError:
                pass

        u = db.update_job(
            job_id,
            progress_pct=25,
            message=mode_labels.get(req.mode, mode_labels["both"]),
        )
        if u:
            await job_manager.publish(project_id, "job_update", u)
        return await asyncio.to_thread(
            generate_character_persona,
            project_id,
            asset_id,
            mode=req.mode,
            portrait_prompt=req.portrait_prompt,
            full_body_prompt=req.full_body_prompt,
            prompt_override=req.prompt_override,
            include_video=req.include_video,
            include_voice_preview=req.include_voice_preview,
            duration_sec=req.duration_sec,
            fast_image=(req.image_quality == "fast"),
            on_step_ready=_push_progressive_refresh,
        )

    job = job_manager.spawn(
        project_id=project_id,
        job_type="character_persona_generate",
        target_id=asset_id,
        initial_message=mode_labels.get(req.mode, mode_labels["both"]),
        coro_factory=_run,
        initial_meta={"mode": req.mode, "include_video": bool(req.include_video)},
    )
    return {"job": job}


@router.post("/{asset_id}/suggest-acting")
async def trigger_suggest_character_acting(
    project_id: str,
    asset_id: str,
    request: Request,
    body: Optional[SuggestCharacterActingRequest] = None,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    """Generate or refine a character's physical acting_style using character-acting-physicality skill and recompile scenes."""
    validate_uuid(project_id, "project_id")
    validate_uuid(asset_id, "asset_id")
    rate_limiter.check(request.client.host if request.client else "local", "gen", 30)
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Asset not found.")
    if asset["kind"] != "character":
        raise HTTPException(status_code=400, detail="Acting style profiles are only available for Character assets.")
    try:
        return await asyncio.to_thread(
            suggest_character_acting_style,
            project_id,
            asset_id,
            feedback=(body.feedback if body else ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
