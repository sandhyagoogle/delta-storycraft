"""Stage 2 & 3 Asset Foundry (Nano Banana 2.1) and Automated Multimodal Vision QA Gate (Gemini 4 Hydrogen)."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import MODEL_VISION_QA, get_settings
from app.db import db
from app.services.gemini_client import gemini_service
from app.services.mock_provider import mock_vision_qa, render_mock_image
from app.services.storage import get_media_storage

logger = logging.getLogger("storycraft.foundry")


class VisionQAReport(BaseModel):
    status: Literal["pass", "warn", "fail"] = Field(
        description="fail if stray people/ghost characters or severe drift exist; warn for minor issues; pass if clean."
    )
    style_consistency_score: int = Field(ge=0, le=100)
    summary: str = Field(description="Concise 1-2 sentence director QA assessment.")
    issues: list[str] = Field(default_factory=list, description="Specific concrete defects observed.")
    suggested_prompt_patch: str = Field(
        default="",
        description="Complete patched Nano Banana 2.1 visual_prompt that fixes all issues (empty if status is pass).",
    )


def run_asset_vision_qa(project: dict[str, Any], asset: dict[str, Any]) -> dict[str, Any]:
    """Automatically audit a generated asset image against the locked Master Style Key."""
    if not asset.get("media_id"):
        raise ValueError("Cannot run Vision QA before an asset image exists.")

    if asset["kind"] == "style_key":
        report = {
            "status": "pass",
            "style_consistency_score": 100,
            "summary": "Master Style Key generated. Inspect texture, lighting, and palette, then lock to anchor all assets.",
            "issues": [],
            "suggested_prompt_patch": "",
        }
        db.update_asset(asset["id"], qa_status="pass", qa_report_json=json.dumps(report))
        return report

    if get_settings().is_mock_mode:
        report = mock_vision_qa(asset)
    else:
        storage = get_media_storage()
        candidate_media = db.get_media_file(asset["media_id"])
        if not candidate_media:
            raise ValueError("Candidate asset media file not found.")
        candidate_bytes = (storage.get_bytes(candidate_media["stored_filename"]), candidate_media["mime_type"])

        style_key_bytes = None
        style_key_id = project.get("style_key_asset_id")
        if style_key_id:
            style_asset = db.get_asset(style_key_id)
            if style_asset and style_asset.get("media_id"):
                sm = db.get_media_file(style_asset["media_id"])
                if sm and storage.exists(sm["stored_filename"]):
                    style_key_bytes = (storage.get_bytes(sm["stored_filename"]), sm["mime_type"])

        qa_prompt = f"""You are an automated Film Production Vision QA Inspector auditing a generated reference asset BEFORE video generation.
Image 1 (if 2 images supplied): Master Style Key defining the film's exact material texture, lighting, and palette.
Last image: Candidate generated asset to inspect.

Asset type: {asset['kind']}
Asset name: {asset['name']}
Intended description: {asset['description']}
Original generation prompt: {asset['visual_prompt']}

Audit strictly for these critical failure modes:
1. UNINTENDED SUBJECTS / GHOST PEOPLE (CRITICAL FAIL): For props (e.g., balloon baskets, vehicles, artifacts) and locations, are there ANY tiny stray people, passengers, silhouettes, or hands that shouldn't be there? For characters, are there extra unintended background figures?
2. ARCHETYPE DRIFT (FAIL): Did a historical/story character collapse into a cliché (e.g., Santa Claus)?
3. STYLE & PALETTE COHESION (WARN/FAIL): Does the tactile texture, color palette, and lighting match the Master Style Key?
4. FRAMING & ARTIFACTS (WARN/FAIL): Is the full subject cleanly visible without text, watermarks, or cropped heads/limbs?

If status is warn or fail, write a complete ready-to-run `suggested_prompt_patch` that fixes every defect explicitly."""

        qa_obj = gemini_service.inspect_asset_vision_qa(
            qa_prompt,
            VisionQAReport,
            style_key_bytes=style_key_bytes,
            candidate_bytes=candidate_bytes,
        )
        report = qa_obj.model_dump()

    db.update_asset(
        asset["id"],
        qa_status=report["status"],
        qa_report_json=json.dumps(report),
        approved=1 if report["status"] == "pass" and asset["kind"] != "style_key" else 0,
    )
    return report


def generate_asset_image(
    project_id: str,
    asset_id: str,
    *,
    prompt_override: str | None = None,
    use_qa_patch: bool = False,
) -> dict[str, Any]:
    """Generate (or regenerate) a Style Key or Style-Key-conditioned asset via Nano Banana 2.1 + auto Vision QA."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise ValueError("Asset not found.")

    prompt = asset["visual_prompt"]
    if use_qa_patch and asset.get("qa_report", {}).get("suggested_prompt_patch"):
        prompt = asset["qa_report"]["suggested_prompt_patch"]
    elif prompt_override and prompt_override.strip():
        prompt = prompt_override.strip()

    next_version = int(asset.get("version") or 0) + 1
    aspect_ratio = project.get("aspect_ratio") or "16:9"

    if get_settings().is_mock_mode:
        # Simulate the transcript's stray-passengers-in-basket defect on prop v1 so users can test QA auto-patch!
        simulate_defect = (
            asset["kind"] == "prop"
            and next_version == 1
            and "verified empty" not in prompt.lower()
        )
        img_bytes = render_mock_image(
            kind=asset["kind"],
            title=asset["name"],
            subtitle=asset["description"],
            aspect_ratio=aspect_ratio,
            version=next_version,
            has_defect_badge=simulate_defect,
        )
        ext = ".png"
        mime = "image/png"
    else:
        storage = get_media_storage()
        ref_images: list[tuple[bytes, str]] = []
        full_prompt = prompt
        if asset["kind"] != "style_key" and project.get("style_key_asset_id"):
            sk = db.get_asset(project["style_key_asset_id"])
            if sk and sk.get("media_id"):
                sk_media = db.get_media_file(sk["media_id"])
                if sk_media and storage.exists(sk_media["stored_filename"]):
                    ref_images.append((storage.get_bytes(sk_media["stored_filename"]), sk_media["mime_type"]))
                    full_prompt = (
                        "Match the exact visual medium, tactile texture, lighting, and color palette of the "
                        f"attached Visual Style reference image. Generate this isolated {asset['kind']} "
                        f"reference shot: {prompt}"
                    )
            if not ref_images:
                vis_hint = ((project.get("style_bible") or {}).get("style_key_prompt")
                            or (project.get("style_bible") or {}).get("visual_style") or "").strip()
                if vis_hint:
                    full_prompt = f"Visual style: {vis_hint}. Generate this isolated {asset['kind']} reference shot: {prompt}"
        img_bytes, mime = gemini_service.generate_image(
            full_prompt,
            aspect_ratio=aspect_ratio,
            image_size="1K",
            reference_images=ref_images or None,
        )
        ext = ".jpg" if "jpeg" in mime else (".webp" if "webp" in mime else ".png")

    stored_name = get_media_storage().put_bytes(img_bytes, ext, mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(img_bytes))
    updated_asset = db.update_asset(
        asset_id,
        visual_prompt=prompt,
        media_id=media["id"],
        version=next_version,
        qa_status="pending",
        approved=0,
    )
    assert updated_asset is not None
    qa_report = run_asset_vision_qa(project, updated_asset)
    refreshed = db.get_asset(asset_id)
    if asset["kind"] == "style_key" and refreshed:
        from app.services.style_studio import sync_style_key_asset_to_config

        sync_style_key_asset_to_config(project_id, refreshed, source_type="prompt")
    return {
        "asset": refreshed,
        "qa_report": qa_report,
        "message": f"Generated {asset['name']} v{next_version} (QA: {qa_report['status'].upper()})",
    }
