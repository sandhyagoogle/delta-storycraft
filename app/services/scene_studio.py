"""Stage 4 Scene Studio: Audio-First Gemini 3.8 TTS + Guardrail Prompt Compiler + Gemini Omni 1.2 Flash R2V."""

from __future__ import annotations

import io
import logging
import wave
from typing import Any

from app.config import MAX_OMNI_REFERENCE_IMAGES, get_settings
from app.db import db
from app.services.assembler import render_mock_scene_mp4
from app.services.gemini_client import gemini_service
from app.services.mock_provider import render_mock_image, render_mock_tts_wav
from app.services.prompt_compiler import compile_scene_prompt, compute_recommended_duration
from app.services.storage import get_media_storage

logger = logging.getLogger("storycraft.scene_studio")


def measure_wav_duration(wav_bytes: bytes) -> float:
    """Measure exact spoken duration from RIFF WAV bytes."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return round(frames / float(rate), 2)
    except Exception:
        pass
    return 6.0


def recompile_scene(project_id: str, scene_id: str) -> dict[str, Any]:
    """Recompute compiled_prompt and reference binding diagnostics for a scene."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    style_asset = db.get_asset(project["style_key_asset_id"]) if project.get("style_key_asset_id") else None
    all_assets = {a["id"]: a for a in db.list_assets(project_id)}
    scene_assets = [all_assets[aid] for aid in scene.get("asset_ids", []) if aid in all_assets]
    active_rules = db.list_rules(project_id=project_id, only_enabled=True)

    compiled = compile_scene_prompt(project, scene, style_asset, scene_assets, active_rules)
    updated = db.update_scene(scene_id, compiled_prompt=compiled.compiled_prompt)
    return {
        "scene": updated,
        "compiled": compiled,
    }


def generate_scene_tts(project_id: str, scene_id: str) -> dict[str, Any]:
    """Generate locked single-voice narrator WAV and auto-size the scene video duration."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    narration = (scene.get("narration_text") or "").strip()
    if not narration:
        raise ValueError("Scene narration text is empty.")

    if get_settings().is_mock_mode:
        wav_bytes, duration_sec = render_mock_tts_wav(narration)
        mime = "audio/wav"
    else:
        wav_bytes, mime = gemini_service.generate_tts(
            narration,
            voice=project.get("narrator_voice") or "Charon",
            style=project.get("narrator_style") or "Warm, clear, unhurried documentary storyteller",
        )
        duration_sec = measure_wav_duration(wav_bytes)

    stored_name = get_media_storage().put_bytes(wav_bytes, ".wav", mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(wav_bytes))
    recommended_clip_sec = compute_recommended_duration(narration, tts_duration_sec=duration_sec)

    db.update_scene(
        scene_id,
        tts_media_id=media["id"],
        tts_duration_sec=duration_sec,
        duration_sec=recommended_clip_sec,
    )
    recompile_scene(project_id, scene_id)
    return {
        "scene": db.get_scene(scene_id),
        "tts_duration_sec": duration_sec,
        "recommended_video_sec": recommended_clip_sec,
        "message": f"Narrator audio ready ({duration_sec:.1f}s -> {recommended_clip_sec}s video slot)",
    }


def generate_scene_video(project_id: str, scene_id: str) -> dict[str, Any]:
    """Compile scene prompt with active Failure Rules and generate R2V clip via Gemini Omni 1.2 Flash."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    # Audio-first: if TTS hasn't been generated yet and narration exists, generate TTS first!
    if not scene.get("tts_media_id") and (scene.get("narration_text") or "").strip():
        generate_scene_tts(project_id, scene_id)
        scene = db.get_scene(scene_id)
        assert scene is not None

    bundle = recompile_scene(project_id, scene_id)
    compiled = bundle["compiled"]
    scene = bundle["scene"]

    db.update_scene(scene_id, status="generating")

    try:
        if get_settings().is_mock_mode:
            aspect = project.get("aspect_ratio") or "16:9"
            still_bytes = render_mock_image(
                kind="location",
                title=f"Scene {scene['scene_index']}: {scene['title']}",
                subtitle=scene.get("narration_text") or scene.get("beat_summary") or "",
                aspect_ratio=aspect,
                version=1,
            )
            storage = get_media_storage()
            tts_media = db.get_media_file(scene["tts_media_id"]) if scene.get("tts_media_id") else None
            if tts_media and storage.exists(tts_media["stored_filename"]):
                with storage.local_copy(tts_media["stored_filename"]) as tts_path:
                    video_bytes, mime, ext = render_mock_scene_mp4(
                        still_png_bytes=still_bytes,
                        duration_sec=int(scene.get("duration_sec") or 8),
                        tts_wav_path=tts_path,
                        on_screen_text=scene.get("on_screen_text") or "",
                    )
            else:
                video_bytes, mime, ext = render_mock_scene_mp4(
                    still_png_bytes=still_bytes,
                    duration_sec=int(scene.get("duration_sec") or 8),
                    tts_wav_path=None,
                    on_screen_text=scene.get("on_screen_text") or "",
                )
            interaction_id = f"mock_omni_{scene_id[:8]}"
        else:
            ref_media_ids = compiled.ordered_media_ids[:MAX_OMNI_REFERENCE_IMAGES]
            ref_video_ids = compiled.ordered_video_media_ids
            if not ref_media_ids and not ref_video_ids and not (project.get("style_bible") or {}).get("visual_style"):
                raise ValueError(
                    "Set up your Visual & Temporal Style in Step 2 (or generate assets in Step 3) before rendering scenes."
                )
            video_bytes, interaction_id = gemini_service.generate_scene_video(
                compiled_prompt=compiled.compiled_prompt,
                reference_media_ids=ref_media_ids,
                reference_video_media_ids=ref_video_ids,
                aspect_ratio=project.get("aspect_ratio") or "16:9",
                duration_sec=int(scene.get("duration_sec") or 10),
                resolution=project.get("resolution") or "720p",
            )
            mime = "video/mp4"
            ext = ".mp4"

        stored_name = get_media_storage().put_bytes(video_bytes, ext, mime_type=mime)
        media = db.create_media_file(project_id, stored_name, mime, len(video_bytes))
        updated = db.update_scene(
            scene_id,
            video_media_id=media["id"],
            omni_interaction_id=interaction_id,
            status="review",
        )
        return {
            "scene": updated,
            "warnings": compiled.warnings,
            "message": f"Scene {scene['scene_index']} rendered ({scene['duration_sec']}s) — ready for review",
        }
    except Exception:
        db.update_scene(scene_id, status="failed")
        raise
