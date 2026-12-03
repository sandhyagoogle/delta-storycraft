"""Stage 2 Styles Setup Service: Visual Style (Prompt / Image / Ref Video) & Temporal Style (Prompt / Ref Video)."""

from __future__ import annotations

import io
import json
import logging
import os
import threading
from typing import Any, Callable, Literal, Optional

import av
from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.config import (
    ALLOWED_NARRATOR_VOICES,
    MODEL_PLANNER,
    MODEL_VISION_QA,
    VoiceName,
    get_settings,
)
from app.db import db
from app.seed_rules import PACING_TEMPLATES
from app.security import (
    validate_and_store_audio_upload,
    validate_and_store_image_upload,
    validate_and_store_music_upload,
    validate_and_store_video_upload,
)
from app.services.assembler import render_mock_temporal_style_mp4
from app.services.gemini_client import gemini_service
from app.services.mock_provider import (
    infer_story_style_variation,
    render_mock_image,
    render_mock_music_wav,
    render_mock_tts_wav,
)
from app.services.prompt_compiler import (
    compile_temporal_style_video_prompt,
    sanitize_continuous_temporal_style,
)
from app.services.skill_registry import (
    get_reference_analyzer_skill_text,
    get_style_suggestion_skill_context,
    get_style_suggestion_skill_ids,
)
from app.services.storage import get_media_storage

logger = logging.getLogger("storycraft.style_studio")

_STYLE_CONFIG_LOCKS_GUARD = threading.Lock()
_STYLE_CONFIG_LOCKS: dict[str, threading.Lock] = {}


def _project_style_lock(project_id: str) -> threading.Lock:
    """Return a per-project re-entrant lock protecting style_config_json read-modify-write commits."""
    with _STYLE_CONFIG_LOCKS_GUARD:
        lock = _STYLE_CONFIG_LOCKS.get(project_id)
        if lock is None:
            lock = threading.Lock()
            _STYLE_CONFIG_LOCKS[project_id] = lock
        return lock

DEFAULT_VISUAL_PROMPT = (
    "Handcrafted storybook visual style with rich tactile materials, warm key lighting, "
    "cohesive color palette, and balanced cinema composition."
)
DEFAULT_TEMPORAL_PROMPT = (
    "Smooth unhurried 35mm macro dolly push-ins, steady deliberate camera motion, "
    "gentle storytelling cadence, and clean unbroken shots."
)
DEFAULT_AUDIO_PROMPT = (
    "Warm, clear storytelling narrator over gentle acoustic ambience and subtle natural sound effects."
)


def get_normalized_style_config(
    project: dict[str, Any],
    style_asset: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Return a canonical Visual + Temporal style_config dictionary, seamlessly upgrading older projects."""
    raw_cfg = project.get("style_config") if isinstance(project.get("style_config"), dict) else {}
    guide = project.get("style_guide") if isinstance(project.get("style_guide"), dict) else {}

    if style_asset is None and project.get("style_key_asset_id"):
        style_asset = db.get_asset(project["style_key_asset_id"])

    raw_visual = raw_cfg.get("visual") if isinstance(raw_cfg.get("visual"), dict) else {}
    raw_temporal = raw_cfg.get("temporal") if isinstance(raw_cfg.get("temporal"), dict) else {}
    raw_audio = raw_cfg.get("audio") if isinstance(raw_cfg.get("audio"), dict) else {}
    raw_music = raw_cfg.get("music") if isinstance(raw_cfg.get("music"), dict) else {}

    fallback_visual_prompt = (
        (style_asset or {}).get("visual_prompt")
        or guide.get("style_key_prompt")
        or guide.get("visual_style")
        or DEFAULT_VISUAL_PROMPT
    )
    fallback_temporal_prompt = (
        guide.get("temporal_style")
        or guide.get("camera_language")
        or DEFAULT_TEMPORAL_PROMPT
    )
    fallback_audio_prompt = (
        guide.get("narrator_tone")
        or project.get("narrator_style")
        or DEFAULT_AUDIO_PROMPT
    )

    visual_source = raw_visual.get("source_type")
    if visual_source not in ("prompt", "image", "video"):
        visual_source = "prompt"

    visual_media_id = raw_visual.get("media_id")
    visual_keyframe_id = raw_visual.get("keyframe_media_id")
    if not visual_media_id and style_asset and style_asset.get("media_id"):
        visual_media_id = style_asset["media_id"]
        visual_keyframe_id = style_asset["media_id"]
    elif visual_source != "video" and visual_media_id and not visual_keyframe_id:
        visual_keyframe_id = visual_media_id

    visual_version = int(raw_visual.get("version") or (style_asset or {}).get("version") or 0)
    visual_approved = bool(raw_visual.get("approved") or (style_asset or {}).get("approved"))

    temporal_source = raw_temporal.get("source_type")
    if temporal_source not in ("prompt", "video"):
        temporal_source = "prompt"

    temporal_media_id = raw_temporal.get("media_id")
    temporal_shared = bool(raw_temporal.get("shared_with_visual", False))
    if temporal_shared and visual_source == "video" and visual_media_id:
        temporal_media_id = visual_media_id
        temporal_source = "video"
    elif temporal_shared and visual_source != "video":
        temporal_shared = False

    temporal_use_video_ref = bool(
        raw_temporal.get("use_video_reference", bool(temporal_media_id))
    )
    if not temporal_media_id:
        temporal_use_video_ref = False

    locked = bool(raw_cfg.get("locked") or visual_approved)

    audio_source = raw_audio.get("source_type")
    if audio_source not in ("prompt", "audio"):
        audio_source = "prompt"
    audio_voice = raw_audio.get("voice") or project.get("narrator_voice") or "Charon"
    audio_media_id = raw_audio.get("media_id")
    narration_mode = raw_audio.get("narration_mode")
    if narration_mode not in ("separate_tts", "native_omni"):
        narration_mode = "separate_tts"

    template_id = project.get("pacing_template") or "historical_mini_doc"

    def _default_prompt_meta(kind: str, raw_meta: Any) -> dict[str, Any]:
        if isinstance(raw_meta, dict) and raw_meta.get("skills_applied"):
            return raw_meta
        return {
            "model": MODEL_PLANNER,
            "skills_applied": get_style_suggestion_skill_ids(kind),
            "playbook": template_id,
            "source": "blueprint",
        }

    resolved_visual_prompt = (raw_visual.get("prompt") or fallback_visual_prompt).strip()
    resolved_temporal_prompt = (raw_temporal.get("prompt") or fallback_temporal_prompt).strip()
    resolved_soundscape = (raw_audio.get("soundscape_hint") or guide.get("audio_style") or "").strip()
    resolved_temporal_compiled = (raw_temporal.get("compiled_prompt") or "").strip() or compile_temporal_style_video_prompt(
        resolved_temporal_prompt,
        duration_sec=int(raw_temporal.get("duration_sec") or 4),
        has_visual_reference_image=bool(visual_keyframe_id),
        visual_prompt=resolved_visual_prompt if visual_source == "prompt" else "",
        audio_prompt=resolved_soundscape,
    )

    return {
        "visual": {
            "source_type": visual_source,
            "prompt": resolved_visual_prompt,
            "generated_from_prompt": (raw_visual.get("generated_from_prompt") or "").strip(),
            "media_id": visual_media_id,
            "media_kind": "video" if (visual_source == "video" and visual_media_id) else ("image" if visual_media_id else None),
            "keyframe_media_id": visual_keyframe_id,
            "analysis": raw_visual.get("analysis") if isinstance(raw_visual.get("analysis"), dict) else None,
            "suggestion_note": (raw_visual.get("suggestion_note") or guide.get("visual_rationale") or "").strip(),
            "prompt_meta": _default_prompt_meta("visual", raw_visual.get("prompt_meta")),
            "version": visual_version,
            "approved": visual_approved,
        },
        "temporal": {
            "source_type": temporal_source,
            "prompt": resolved_temporal_prompt,
            "compiled_prompt": resolved_temporal_compiled,
            "media_id": temporal_media_id,
            "media_kind": "video" if temporal_media_id else None,
            "use_video_reference": temporal_use_video_ref,
            "shared_with_visual": temporal_shared,
            "duration_sec": raw_temporal.get("duration_sec"),
            "analysis": raw_temporal.get("analysis") if isinstance(raw_temporal.get("analysis"), dict) else None,
            "suggestion_note": (raw_temporal.get("suggestion_note") or guide.get("temporal_rationale") or "").strip(),
            "prompt_meta": _default_prompt_meta("temporal", raw_temporal.get("prompt_meta")),
            "version": int(raw_temporal.get("version") or 0),
            "approved": bool(raw_temporal.get("approved") or locked),
        },
        "audio": {
            "source_type": audio_source,
            "voice": audio_voice,
            "narration_mode": narration_mode,
            "suggested_voice": (raw_audio.get("suggested_voice") or guide.get("suggested_narrator_voice") or "").strip(),
            "prompt": (raw_audio.get("prompt") or fallback_audio_prompt).strip(),
            "soundscape_hint": resolved_soundscape,
            "suggestion_note": (raw_audio.get("suggestion_note") or guide.get("audio_rationale") or "").strip(),
            "prompt_meta": _default_prompt_meta("audio", raw_audio.get("prompt_meta")),
            "media_id": audio_media_id,
            "duration_sec": raw_audio.get("duration_sec"),
            "version": int(raw_audio.get("version") or 0),
            "approved": bool(raw_audio.get("approved") or locked),
        },
        "music": {
            "enabled": bool(raw_music.get("enabled", True)),
            "source_type": raw_music.get("source_type") if raw_music.get("source_type") in ("prompt", "upload") else "prompt",
            "prompt": (
                raw_music.get("prompt")
                or guide.get("music_score_prompt")
                or resolved_soundscape
                or "Warm cinematic instrumental film score with expressive strings, subtle percussion, and a clear emotional arc."
            ).strip(),
            "instrumental": bool(raw_music.get("instrumental", template_id not in ("beat_synced_brand_ad", "app_promo_remix"))),
            "model_tier": raw_music.get("model_tier") if raw_music.get("model_tier") in ("pro", "clip") else "pro",
            "use_style_key_ref": bool(raw_music.get("use_style_key_ref", True)),
            "suggestion_note": (raw_music.get("suggestion_note") or guide.get("music_rationale") or "").strip(),
            "prompt_meta": _default_prompt_meta("music", raw_music.get("prompt_meta")),
            "media_id": raw_music.get("media_id"),
            "duration_sec": raw_music.get("duration_sec"),
            "lyrics_or_structure": (raw_music.get("lyrics_or_structure") or "").strip(),
            "version": int(raw_music.get("version") or 0),
        },
        "locked": locked,
    }


def ensure_style_key_asset(project_id: str) -> dict[str, Any]:
    """Guarantee a project has a `style_key` asset row even if Stage 2 is opened before Stage 1B."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    if project.get("style_key_asset_id"):
        existing = db.get_asset(project["style_key_asset_id"])
        if existing:
            return existing

    for a in db.list_assets(project_id):
        if a["kind"] == "style_key":
            db.update_project_fields(project_id, style_key_asset_id=a["id"])
            return a

    guide = project.get("style_guide") or {}
    created = db.create_asset(
        project_id=project_id,
        kind="style_key",
        name="Master Style Key",
        description=guide.get("visual_style") or "Visual style reference for this film",
        visual_prompt=guide.get("style_key_prompt") or guide.get("visual_style") or DEFAULT_VISUAL_PROMPT,
    )
    db.update_project_fields(project_id, style_key_asset_id=created["id"])
    return created


def _persist_style_config(
    project_id: str,
    cfg: dict[str, Any],
    *,
    advance_to_assets: bool = False,
    guide_updates: Optional[dict[str, Any]] = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Persist style_config onto projects, sync style_guide fields, and keep style_key asset synchronized."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    style_asset = ensure_style_key_asset(project_id)

    visual = cfg["visual"]
    temporal = cfg["temporal"]
    audio = cfg.get("audio") or {}
    music = cfg.get("music") or {}
    locked = bool(cfg.get("locked", False))

    guide = dict(project.get("style_guide") or {})
    if guide_updates:
        guide.update(guide_updates)
    if visual.get("prompt"):
        guide["style_key_prompt"] = visual["prompt"]
        if visual.get("source_type") == "prompt" or not guide.get("visual_style"):
            guide["visual_style"] = visual["prompt"][:240]
    if visual.get("suggestion_note"):
        guide["visual_rationale"] = visual["suggestion_note"]
    if temporal.get("prompt"):
        guide["temporal_style"] = temporal["prompt"]
        guide["camera_language"] = temporal["prompt"]
    if temporal.get("suggestion_note"):
        guide["temporal_rationale"] = temporal["suggestion_note"]
    if audio.get("prompt"):
        guide["narrator_tone"] = audio["prompt"][:240]
    if audio.get("soundscape_hint"):
        guide["audio_style"] = audio["soundscape_hint"]
    if audio.get("suggested_voice"):
        guide["suggested_narrator_voice"] = audio["suggested_voice"]
    if audio.get("suggestion_note"):
        guide["audio_rationale"] = audio["suggestion_note"]
    if music.get("prompt"):
        guide["music_score_prompt"] = music["prompt"]
    if music.get("suggestion_note"):
        guide["music_rationale"] = music["suggestion_note"]

    # Keep style_key asset synced with visual keyframe (so Stage 3 Cast & Sets and Vision QA always work)
    keyframe_id = visual.get("keyframe_media_id") or (
        visual.get("media_id") if visual.get("media_kind") == "image" else None
    )
    db.update_asset(
        style_asset["id"],
        visual_prompt=visual.get("prompt") or style_asset["visual_prompt"],
        media_id=keyframe_id,
        version=int(visual.get("version") or 0),
        qa_status="pass" if keyframe_id else "pending",
        approved=1 if (locked or visual.get("approved")) else 0,
    )

    update_kwargs: dict[str, Any] = {
        "style_guide_json": json.dumps(guide),
        "style_config_json": json.dumps(cfg),
        "style_key_asset_id": style_asset["id"],
    }
    if audio.get("voice"):
        update_kwargs["narrator_voice"] = audio["voice"]
    if audio.get("prompt"):
        update_kwargs["narrator_style"] = audio["prompt"][:240]
    if advance_to_assets and project.get("status") in ("intake", "blueprint", "style_key"):
        update_kwargs["status"] = "assets"

    updated_project = db.update_project_fields(project_id, **update_kwargs)
    assert updated_project is not None
    return updated_project, get_normalized_style_config(updated_project)


def _update_style_config_atomic(
    project_id: str,
    mutator: Callable[[dict[str, Any], dict[str, Any]], Optional[dict[str, Any]]],
    *,
    advance_to_assets: bool = False,
    style_asset: Optional[dict[str, Any]] = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Re-read the latest project & style_config under a per-project lock, apply a pillar-scoped
    mutation, and persist atomically so concurrent Visual/Motion/Audio/Music jobs never clobber
    each other's media or prompts."""
    with _project_style_lock(project_id):
        fresh_project = db.get_project(project_id)
        if not fresh_project:
            raise ValueError("Project not found.")
        fresh_cfg = get_normalized_style_config(fresh_project, style_asset=style_asset)
        guide_updates = mutator(fresh_cfg, fresh_project)
        return _persist_style_config(
            project_id,
            fresh_cfg,
            advance_to_assets=advance_to_assets,
            guide_updates=guide_updates if isinstance(guide_updates, dict) else None,
        )


def sync_style_key_asset_to_config(
    project_id: str,
    style_asset: dict[str, Any],
    *,
    source_type: Optional[Literal["prompt", "image", "video"]] = None,
) -> dict[str, Any]:
    """Keep project.style_config synced whenever legacy /assets/{style_key_id}/* routes modify style_key."""
    prev_kf_box: list[Optional[str]] = [None]

    def _apply(cfg: dict[str, Any], _project: dict[str, Any]) -> None:
        visual = cfg["visual"]
        prev_kf_box[0] = visual.get("keyframe_media_id")
        if source_type in ("prompt", "image", "video"):
            visual["source_type"] = source_type
        if style_asset.get("visual_prompt"):
            visual["prompt"] = style_asset["visual_prompt"].strip()
        if style_asset.get("media_id"):
            visual["media_id"] = style_asset["media_id"]
            visual["media_kind"] = "image"
            visual["keyframe_media_id"] = style_asset["media_id"]
        visual["version"] = int(style_asset.get("version") or visual.get("version") or 0)
        visual["approved"] = bool(style_asset.get("approved"))
        if visual["approved"]:
            cfg["locked"] = True
            cfg["temporal"]["approved"] = True

    _, normalized = _update_style_config_atomic(project_id, _apply, style_asset=style_asset)
    if style_asset.get("media_id") and style_asset["media_id"] != prev_kf_box[0]:
        _mark_cast_assets_for_restyle(project_id)
    return normalized


def update_project_styles(
    project_id: str,
    *,
    visual_prompt: Optional[str] = None,
    temporal_prompt: Optional[str] = None,
    audio_prompt: Optional[str] = None,
    narrator_voice: Optional[str] = None,
    narration_mode: Optional[Literal["separate_tts", "native_omni"]] = None,
    temporal_use_visual_video: Optional[bool] = None,
    music_enabled: Optional[bool] = None,
    music_prompt: Optional[str] = None,
    music_instrumental: Optional[bool] = None,
    music_model_tier: Optional[Literal["pro", "clip"]] = None,
    music_use_style_key_ref: Optional[bool] = None,
    clear_visual_media: bool = False,
    clear_temporal_media: bool = False,
    clear_audio_media: bool = False,
    clear_music_media: bool = False,
    lock_styles: Optional[bool] = None,
) -> dict[str, Any]:
    """Update Visual, Temporal, Audio, and/or Music style prompts, voice, references, or lock styles."""
    from app.services.scene_studio import _invalidate_stale_final_cut, recompile_scene

    state_flags = {"visual_changed": False, "music_mix_changed": False}
    advance = lock_styles is True

    def _apply(cfg: dict[str, Any], project: dict[str, Any]) -> None:
        prev_visual_prompt = (cfg["visual"].get("prompt") or "").strip()
        state_flags["visual_changed"] = clear_visual_media or (
            visual_prompt is not None
            and bool(visual_prompt.strip())
            and visual_prompt.strip() != prev_visual_prompt
        )

        if visual_prompt is not None and visual_prompt.strip():
            cfg["visual"]["prompt"] = visual_prompt.strip()
        if temporal_prompt is not None and temporal_prompt.strip():
            cfg["temporal"]["prompt"] = temporal_prompt.strip()
            cfg["temporal"]["compiled_prompt"] = compile_temporal_style_video_prompt(
                cfg["temporal"]["prompt"],
                duration_sec=int(cfg["temporal"].get("duration_sec") or 4),
                has_visual_reference_image=bool(cfg["visual"].get("keyframe_media_id")),
                visual_prompt=(cfg["visual"].get("prompt") or "") if cfg["visual"].get("source_type") == "prompt" else "",
                audio_prompt=(cfg.get("audio") or {}).get("soundscape_hint") or (project.get("style_guide") or {}).get("audio_style") or "",
            )
        if audio_prompt is not None and audio_prompt.strip():
            cfg["audio"]["prompt"] = audio_prompt.strip()
        if narrator_voice is not None and narrator_voice.strip():
            cfg["audio"]["voice"] = narrator_voice.strip()
        if narration_mode in ("separate_tts", "native_omni"):
            cfg["audio"]["narration_mode"] = narration_mode

        if clear_visual_media:
            cfg["visual"]["source_type"] = "prompt"
            cfg["visual"]["media_id"] = None
            cfg["visual"]["media_kind"] = None
            cfg["visual"]["keyframe_media_id"] = None
            cfg["visual"]["analysis"] = None
            if cfg["temporal"].get("shared_with_visual"):
                cfg["temporal"]["shared_with_visual"] = False
            cfg["locked"] = False
            cfg["visual"]["approved"] = False

        if clear_temporal_media:
            cfg["temporal"]["source_type"] = "prompt"
            cfg["temporal"]["media_id"] = None
            cfg["temporal"]["media_kind"] = None
            cfg["temporal"]["use_video_reference"] = False
            cfg["temporal"]["shared_with_visual"] = False
            cfg["temporal"]["duration_sec"] = None
            cfg["temporal"]["analysis"] = None

        if clear_audio_media:
            cfg["audio"]["source_type"] = "prompt"
            cfg["audio"]["media_id"] = None
            cfg["audio"]["duration_sec"] = None

        music_mix_changed = False
        if music_enabled is not None:
            if bool(music_enabled) != bool(cfg["music"].get("enabled", True)):
                music_mix_changed = True
            cfg["music"]["enabled"] = bool(music_enabled)
        if music_prompt is not None and music_prompt.strip():
            cfg["music"]["prompt"] = music_prompt.strip()
        if music_instrumental is not None:
            cfg["music"]["instrumental"] = bool(music_instrumental)
        if music_model_tier in ("pro", "clip"):
            cfg["music"]["model_tier"] = music_model_tier
        if music_use_style_key_ref is not None:
            cfg["music"]["use_style_key_ref"] = bool(music_use_style_key_ref)
        if clear_music_media:
            cfg["music"]["source_type"] = "prompt"
            cfg["music"]["media_id"] = None
            cfg["music"]["duration_sec"] = None
            cfg["music"]["lyrics_or_structure"] = ""
            music_mix_changed = True
        state_flags["music_mix_changed"] = music_mix_changed

        if temporal_use_visual_video is True:
            if cfg["visual"].get("source_type") != "video" or not cfg["visual"].get("media_id"):
                raise HTTPException(
                    status_code=400,
                    detail="Upload a Visual Style reference video first before sharing it with Temporal Style.",
                )
            cfg["temporal"]["source_type"] = "video"
            cfg["temporal"]["media_id"] = cfg["visual"]["media_id"]
            cfg["temporal"]["media_kind"] = "video"
            cfg["temporal"]["use_video_reference"] = True
            cfg["temporal"]["shared_with_visual"] = True
            cfg["temporal"]["version"] = int(cfg["temporal"].get("version") or 0) + 1

        if lock_styles is True:
            cfg["locked"] = True
            cfg["visual"]["approved"] = True
            cfg["temporal"]["approved"] = True
            cfg["audio"]["approved"] = True
        elif lock_styles is False:
            cfg["locked"] = False
            cfg["visual"]["approved"] = False
            cfg["temporal"]["approved"] = False
            cfg["audio"]["approved"] = False

    updated_project, normalized = _update_style_config_atomic(
        project_id,
        _apply,
        advance_to_assets=advance,
    )
    if state_flags["music_mix_changed"]:
        _invalidate_stale_final_cut(project_id)
    if state_flags["visual_changed"]:
        _mark_cast_assets_for_restyle(project_id)

    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    return {
        "project": updated_project,
        "style_config": normalized,
    }


class VisualStyleAnalysis(BaseModel):
    medium_and_texture: str = Field(description="Exact rendering medium, surface texture, grain, and line treatment.")
    dominant_palette: str = Field(description="3-5 concrete color names and warmth/saturation register.")
    lighting_setup: str = Field(description="Light source type, direction, shadow quality, and atmosphere.")
    camera_and_depth: str = Field(description="Lens feel, framing, and depth of field.")
    style_summary: str = Field(description="Concise 1-2 sentence transferable visual style DNA (no subject copying).")


class TemporalStyleAnalysis(BaseModel):
    camera_movement: str = Field(description="Camera motion type (static, dolly, tracking, handheld, crane, etc.).")
    pacing_cadence: str = Field(description="Motion cadence and rhythm (smooth 24fps vs snappy 12fps, shot energy).")
    transition_style: str = Field(description="Continuity/cut grammar (unbroken take, hard cuts, dissolves, craft transitions).")
    motion_summary: str = Field(description="Concise 1-2 sentence transferable temporal style DNA for video prompts.")


def extract_video_sample_frames(video_bytes: bytes, max_frames: int = 4) -> list[tuple[bytes, str]]:
    """Decode up to `max_frames` evenly spaced JPEG frames from an MP4/MOV/WebM clip via PyAV."""
    frames_pil = []
    try:
        with av.open(io.BytesIO(video_bytes)) as container:
            vstream = container.streams.video[0]
            total = int(vstream.frames or 0)
            decoded = []
            for idx, frame in enumerate(container.decode(vstream)):
                if idx > 450:
                    break
                if total > max_frames:
                    step = max(1, total // max_frames)
                    if idx % step == 0 or len(decoded) == 0:
                        decoded.append(frame.to_image().convert("RGB"))
                else:
                    decoded.append(frame.to_image().convert("RGB"))
            if decoded:
                if len(decoded) <= max_frames:
                    frames_pil = decoded
                else:
                    idxs = [round(i * (len(decoded) - 1) / (max_frames - 1)) for i in range(max_frames)]
                    frames_pil = [decoded[i] for i in idxs]
    except Exception as exc:
        logger.warning("Could not extract sample frames for temporal analysis: %s", exc)
        return []

    out: list[tuple[bytes, str]] = []
    for img in frames_pil:
        img.thumbnail((720, 720))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82)
        out.append((buf.getvalue(), "image/jpeg"))
    return out


def analyze_visual_style_reference(image_bytes: bytes, mime_type: str = "image/png") -> dict[str, Any]:
    """Extract transferable Visual Style DNA from an uploaded reference image or video keyframe."""
    if get_settings().is_mock_mode:
        return VisualStyleAnalysis(
            medium_and_texture="Tactile painterly storybook texture with soft dry-brush edges",
            dominant_palette="Deep coastal slate, warm ochre amber, soft cream highlights",
            lighting_setup="Soft diffused directional key light with gentle warm rim glow",
            camera_and_depth="35mm cinematic framing with gentle shallow depth of field",
            style_summary="Extracted Visual DNA: tactile painterly brushwork in slate and warm amber under soft directional lighting.",
        ).model_dump()

    try:
        skill = get_reference_analyzer_skill_text()
        prompt = (
            f"{skill}\n\n"
            "Analyze the attached reference image strictly for transferable Visual Style DNA "
            "(medium/texture, palette, lighting, camera/depth). Never copy its foreground objects or characters."
        )
        res = gemini_service.generate_structured(
            prompt,
            VisualStyleAnalysis,
            model=MODEL_VISION_QA,
            images=[(image_bytes, mime_type)],
            fast=True,
            thinking_level="MINIMAL",
        )
        return res.model_dump()
    except Exception as exc:
        logger.warning("Visual style analysis skipped: %s", exc)
        return {}


def analyze_temporal_style_reference(video_bytes: bytes) -> dict[str, Any]:
    """Extract transferable Temporal/Motion Style DNA from evenly spaced frames of an uploaded video."""
    if get_settings().is_mock_mode:
        return TemporalStyleAnalysis(
            camera_movement="Steady slow dolly push-in with grounded subject framing",
            pacing_cadence="Unhurried 24fps cinematic rhythm with deliberate visual holds",
            transition_style="Continuous unbroken take with clean stopping cues",
            motion_summary="Extracted Temporal DNA: steady unhurried dolly motion in continuous real time with crisp stopping cues.",
        ).model_dump()

    frames = extract_video_sample_frames(video_bytes, max_frames=4)
    if not frames:
        return {}
    try:
        skill = get_reference_analyzer_skill_text()
        prompt = (
            f"{skill}\n\n"
            f"These {len(frames)} sequential frames come from an uploaded Temporal Style reference video. "
            "Analyze strictly the transferable camera movement, motion cadence, pacing, and transition grammar — "
            "do not copy its story or subjects."
        )
        res = gemini_service.generate_structured(
            prompt,
            TemporalStyleAnalysis,
            model=MODEL_VISION_QA,
            images=frames,
            fast=True,
            thinking_level="MINIMAL",
        )
        return res.model_dump()
    except Exception as exc:
        logger.warning("Temporal style analysis skipped: %s", exc)
        return {}


def _mark_cast_assets_for_restyle(project_id: str) -> None:
    """When Step 2 Visual Style changes, mark existing Cast & Sets unapproved so they restyle cleanly."""
    for asset in db.list_assets(project_id):
        if asset["kind"] == "style_key":
            continue
        if asset.get("approved") or asset.get("media_id"):
            upd_kwargs: dict[str, Any] = {
                "approved": 0,
                "qa_status": "pending",
                "qa_report_json": "{}",
            }
            if asset["kind"] == "character" and isinstance(asset.get("character_profile"), dict):
                cp = dict(asset["character_profile"])
                if cp.get("full_body_media_id") or cp.get("full_body_qa_status") != "pending":
                    cp["full_body_qa_status"] = "pending"
                    cp["full_body_qa_report"] = {}
                    upd_kwargs["character_profile_json"] = json.dumps(cp)
            db.update_asset(asset["id"], **upd_kwargs)


def generate_visual_style_from_prompt(
    project_id: str,
    prompt: str,
    *,
    fast_image: bool = False,
) -> dict[str, Any]:
    """Generate (or regenerate) a Visual Style reference image from a text prompt until satisfied."""
    from app.services.scene_studio import recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    clean_prompt = prompt.strip()
    cfg = get_normalized_style_config(project)
    next_version = int(cfg["visual"].get("version") or 0) + 1
    aspect_ratio = project.get("aspect_ratio") or "16:9"

    visual_analysis: dict[str, Any] | None = None
    if get_settings().is_mock_mode:
        img_bytes = render_mock_image(
            kind="style_key",
            title=f"Visual Style • {project['title']}",
            subtitle=clean_prompt,
            aspect_ratio=aspect_ratio,
            version=next_version,
        )
        ext = ".png"
        mime = "image/png"
    else:
        img_bytes, mime = gemini_service.generate_image(
            clean_prompt,
            aspect_ratio=aspect_ratio,
            image_size="1K",
            fast_image=fast_image,
        )
        ext = ".jpg" if "jpeg" in mime else (".webp" if "webp" in mime else ".png")
        # Fast (~1.8s) Flash Visual Style DNA extraction so Step 3 Cast/Props/Sets inherit exact medium & palette
        visual_analysis = analyze_visual_style_reference(img_bytes, mime) or None

    stored_name = get_media_storage().put_bytes(img_bytes, ext, mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(img_bytes))

    final_version_box = [next_version]

    def _apply_visual(fresh_cfg: dict[str, Any], _project: dict[str, Any]) -> None:
        v = max(next_version, int(fresh_cfg["visual"].get("version") or 0) + 1)
        final_version_box[0] = v
        fresh_cfg["visual"]["source_type"] = "prompt"
        fresh_cfg["visual"]["prompt"] = clean_prompt
        fresh_cfg["visual"]["generated_from_prompt"] = clean_prompt
        fresh_cfg["visual"]["media_id"] = media["id"]
        fresh_cfg["visual"]["media_kind"] = "image"
        fresh_cfg["visual"]["keyframe_media_id"] = media["id"]
        fresh_cfg["visual"]["analysis"] = visual_analysis
        fresh_cfg["visual"]["version"] = v
        fresh_cfg["visual"]["approved"] = False
        fresh_cfg["locked"] = False
        if fresh_cfg["temporal"].get("shared_with_visual"):
            fresh_cfg["temporal"]["shared_with_visual"] = False

    updated_project, normalized = _update_style_config_atomic(project_id, _apply_visual)
    _mark_cast_assets_for_restyle(project_id)
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    return {
        "project": updated_project,
        "style_config": normalized,
        "message": f"Visual style generated (v{final_version_box[0]}) — tweak prompt & regenerate anytime",
    }


def generate_temporal_style_from_prompt(
    project_id: str,
    prompt: str,
    *,
    duration_sec: int = 4,
) -> dict[str, Any]:
    """Generate (or regenerate) a short Temporal Style motion preview video from a prompt until satisfied."""
    from app.services.scene_studio import recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    clean_prompt = prompt.strip()
    dur = max(3, min(6, int(duration_sec or 4)))
    cfg = get_normalized_style_config(project)
    next_version = int(cfg["temporal"].get("version") or 0) + 1
    aspect_ratio = project.get("aspect_ratio") or "16:9"

    storage = get_media_storage()
    visual_keyframe_id = cfg["visual"].get("keyframe_media_id")
    visual_keyframe_bytes: Optional[bytes] = None
    if visual_keyframe_id:
        kf_media = db.get_media_file(visual_keyframe_id)
        if kf_media:
            try:
                visual_keyframe_bytes = storage.get_bytes(kf_media["stored_filename"])
            except FileNotFoundError:
                visual_keyframe_bytes = None

    visual_prompt_txt = cfg["visual"].get("prompt") or ""
    audio_prompt_txt = (
        (cfg.get("audio") or {}).get("soundscape_hint")
        or (project.get("style_guide") or {}).get("audio_style")
        or ""
    )
    ref_images = [visual_keyframe_id] if visual_keyframe_id else []
    motion_study_prompt = compile_temporal_style_video_prompt(
        clean_prompt,
        duration_sec=dur,
        has_visual_reference_image=bool(ref_images),
        visual_prompt=visual_prompt_txt if cfg["visual"].get("source_type") == "prompt" else "",
        audio_prompt=audio_prompt_txt,
    )

    if get_settings().is_mock_mode:
        video_bytes, mime, ext = render_mock_temporal_style_mp4(
            clean_prompt,
            aspect_ratio=aspect_ratio,
            duration_sec=dur,
            version=next_version,
            base_image_bytes=visual_keyframe_bytes,
        )
    else:
        video_bytes, _interaction_id = gemini_service.generate_scene_video(
            compiled_prompt=motion_study_prompt,
            reference_media_ids=ref_images,
            aspect_ratio=aspect_ratio,
            duration_sec=dur,
            resolution="720p",
        )
        mime = "video/mp4"
        ext = ".mp4"

    stored_name = storage.put_bytes(video_bytes, ext, mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(video_bytes))

    final_version_box = [next_version]

    def _apply_temporal(fresh_cfg: dict[str, Any], _project: dict[str, Any]) -> None:
        v = max(next_version, int(fresh_cfg["temporal"].get("version") or 0) + 1)
        final_version_box[0] = v
        fresh_cfg["temporal"]["source_type"] = "prompt"
        fresh_cfg["temporal"]["prompt"] = clean_prompt
        fresh_cfg["temporal"]["compiled_prompt"] = motion_study_prompt
        fresh_cfg["temporal"]["media_id"] = media["id"]
        fresh_cfg["temporal"]["media_kind"] = "video"
        fresh_cfg["temporal"]["use_video_reference"] = True
        fresh_cfg["temporal"]["shared_with_visual"] = False
        fresh_cfg["temporal"]["duration_sec"] = dur
        fresh_cfg["temporal"]["analysis"] = None
        fresh_cfg["temporal"]["version"] = v
        fresh_cfg["temporal"]["approved"] = False
        fresh_cfg["locked"] = False

    updated_project, normalized = _update_style_config_atomic(project_id, _apply_temporal)
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    return {
        "project": updated_project,
        "style_config": normalized,
        "message": f"Temporal motion preview ready (v{final_version_box[0]}) — tweak prompt & regenerate anytime",
    }


def generate_audio_style_from_prompt(
    project_id: str,
    prompt: str,
    *,
    narrator_voice: Optional[str] = None,
) -> dict[str, Any]:
    """Generate (or regenerate) a playable Audio Style voice preview clip via Gemini 3.8 Flash TTS."""
    from app.services.scene_studio import measure_wav_duration, recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    clean_prompt = prompt.strip()
    cfg = get_normalized_style_config(project)
    voice = (narrator_voice or cfg["audio"].get("voice") or project.get("narrator_voice") or "Charon").strip()
    next_version = int(cfg["audio"].get("version") or 0) + 1

    scenes = db.list_scenes(project_id)
    sample_line = ""
    if scenes and (scenes[0].get("narration_text") or "").strip():
        sample_line = scenes[0]["narration_text"].strip()
    else:
        premise = (project.get("premise") or project.get("title") or "Every great journey begins with a single step.").strip()
        sample_line = premise[:180].rstrip(".") + "."

    if get_settings().is_mock_mode:
        wav_bytes, duration_sec = render_mock_tts_wav(sample_line)
        mime = "audio/wav"
    else:
        wav_bytes, mime = gemini_service.generate_tts(
            sample_line,
            voice=voice,
            style=clean_prompt[:240],
        )
        duration_sec = measure_wav_duration(wav_bytes)

    stored_name = get_media_storage().put_bytes(wav_bytes, ".wav", mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(wav_bytes))

    final_version_box = [next_version]

    def _apply_audio(fresh_cfg: dict[str, Any], _project: dict[str, Any]) -> None:
        v = max(next_version, int(fresh_cfg["audio"].get("version") or 0) + 1)
        final_version_box[0] = v
        fresh_cfg["audio"]["source_type"] = "prompt"
        fresh_cfg["audio"]["voice"] = voice
        fresh_cfg["audio"]["prompt"] = clean_prompt
        fresh_cfg["audio"]["media_id"] = media["id"]
        fresh_cfg["audio"]["duration_sec"] = duration_sec
        fresh_cfg["audio"]["version"] = v
        fresh_cfg["audio"]["approved"] = False
        fresh_cfg["locked"] = False

    updated_project, normalized = _update_style_config_atomic(project_id, _apply_audio)
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    return {
        "project": updated_project,
        "style_config": normalized,
        "message": f"Audio style preview ready ({voice}, v{final_version_box[0]})",
    }


def measure_audio_bytes_duration(audio_bytes: bytes) -> float:
    """Measure exact duration in seconds of any MP3/WAV/M4A/OGG audio buffer via PyAV."""
    try:
        with av.open(io.BytesIO(audio_bytes)) as container:
            if container.duration and container.duration > 0:
                return round(float(container.duration) / 1_000_000.0, 2)
            if container.streams.audio:
                stream = container.streams.audio[0]
                total_samples = 0
                sr = stream.rate or 44100
                for frame in container.decode(audio=0):
                    total_samples += frame.samples
                if total_samples > 0 and sr > 0:
                    return round(total_samples / float(sr), 2)
    except Exception as exc:
        logger.warning("Could not measure music duration via PyAV: %s", exc)
    return 30.0


def generate_music_style_from_prompt(
    project_id: str,
    prompt: str,
    *,
    instrumental: bool = True,
    model_tier: Literal["pro", "clip"] = "pro",
    use_style_key_ref: bool = True,
    duration_hint_sec: Optional[int] = None,
) -> dict[str, Any]:
    """Generate (or regenerate) the project's film-wide Lyria music score, optionally conditioned on the Step 2 Visual Style Key."""
    from app.services.scene_studio import _invalidate_stale_final_cut, recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    clean_prompt = prompt.strip()
    cfg = get_normalized_style_config(project)
    next_version = int(cfg["music"].get("version") or 0) + 1
    target_dur = duration_hint_sec or int(project.get("target_duration_sec") or 60)

    # Optionally attach Step 2 Master Style Key image so Lyria 3 Pro aligns musical color & mood to visuals
    style_img_ref: tuple[bytes, str] | None = None
    if use_style_key_ref:
        ref_mid = cfg["visual"].get("keyframe_media_id") or (
            cfg["visual"].get("media_id") if cfg["visual"].get("media_kind") == "image" else None
        )
        if ref_mid:
            mf = db.get_media_file(ref_mid)
            if mf:
                try:
                    style_img_ref = (get_media_storage().get_bytes(mf["stored_filename"]), mf["mime_type"])
                except FileNotFoundError:
                    style_img_ref = None

    if get_settings().is_mock_mode:
        raw_bytes, duration_sec, structure_note = render_mock_music_wav(
            clean_prompt,
            duration_sec=min(45.0, max(16.0, float(target_dur))),
        )
        mime = "audio/wav"
        ext = ".wav"
    else:
        raw_bytes, mime, structure_note = gemini_service.generate_music(
            clean_prompt,
            model_tier=model_tier,
            instrumental=instrumental,
            reference_image=style_img_ref,
            duration_hint_sec=target_dur,
        )
        low_mime = (mime or "").lower()
        ext = ".wav" if "wav" in low_mime else ".mp3"
        mime = "audio/wav" if ext == ".wav" else "audio/mpeg"
        duration_sec = measure_audio_bytes_duration(raw_bytes)

    stored_name = get_media_storage().put_bytes(raw_bytes, ext, mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(raw_bytes))

    final_version_box = [next_version]

    def _apply_music(fresh_cfg: dict[str, Any], _project: dict[str, Any]) -> None:
        v = max(next_version, int(fresh_cfg["music"].get("version") or 0) + 1)
        final_version_box[0] = v
        fresh_cfg["music"]["enabled"] = True
        fresh_cfg["music"]["source_type"] = "prompt"
        fresh_cfg["music"]["prompt"] = clean_prompt
        fresh_cfg["music"]["instrumental"] = bool(instrumental)
        fresh_cfg["music"]["model_tier"] = model_tier
        fresh_cfg["music"]["use_style_key_ref"] = bool(use_style_key_ref)
        fresh_cfg["music"]["media_id"] = media["id"]
        fresh_cfg["music"]["duration_sec"] = duration_sec
        fresh_cfg["music"]["lyrics_or_structure"] = (structure_note or "")[:1200]
        fresh_cfg["music"]["version"] = v

    updated_project, normalized = _update_style_config_atomic(project_id, _apply_music)
    _invalidate_stale_final_cut(project_id)
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    mode_lbl = "Instrumental" if instrumental else "Vocal"
    return {
        "project": updated_project,
        "style_config": normalized,
        "message": f"Lyria Film Score ready ({mode_lbl}, {duration_sec:.1f}s, v{final_version_box[0]})",
    }


def upload_style_reference(
    project_id: str,
    target: Literal["visual", "temporal", "audio", "music", "both"],
    raw_bytes: bytes,
    filename: str,
) -> dict[str, Any]:
    """Upload an image (visual), reference video (visual/temporal/both), reference audio (audio), or music track (music)."""
    from app.services.scene_studio import _invalidate_stale_final_cut, recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    safe_name = os.path.basename(filename or "")
    _, ext = os.path.splitext(safe_name.lower())
    is_image_ext = ext in (".png", ".jpg", ".jpeg", ".webp")
    is_video_ext = ext in (".mp4", ".mov", ".webm")
    is_audio_ext = ext in (".wav", ".mp3", ".m4a", ".ogg")

    if target == "music":
        if not is_audio_ext:
            raise HTTPException(
                status_code=400,
                detail="Music track uploads must be MP3, WAV, M4A, or OGG audio files.",
            )
        stored_name, mime, byte_size, duration_sec = validate_and_store_music_upload(raw_bytes, safe_name)
        media = db.create_media_file(project_id, stored_name, mime, byte_size)

        def _apply_music_upload(fresh_cfg: dict[str, Any], _project: dict[str, Any]) -> None:
            fresh_cfg["music"]["enabled"] = True
            fresh_cfg["music"]["source_type"] = "upload"
            fresh_cfg["music"]["media_id"] = media["id"]
            fresh_cfg["music"]["duration_sec"] = duration_sec
            fresh_cfg["music"]["version"] = int(fresh_cfg["music"].get("version") or 0) + 1

        updated_project, normalized = _update_style_config_atomic(project_id, _apply_music_upload)
        _invalidate_stale_final_cut(project_id)
        for sc in db.list_scenes(project_id):
            recompile_scene(project_id, sc["id"])
        return {
            "project": updated_project,
            "style_config": normalized,
            "message": f"Uploaded Film Music Score ({duration_sec:.1f}s).",
        }

    if target == "audio":
        if not is_audio_ext:
            raise HTTPException(
                status_code=400,
                detail="Audio Style uploads must be WAV, MP3, M4A, or OGG audio files.",
            )
        stored_name, mime, byte_size, duration_sec = validate_and_store_audio_upload(raw_bytes, safe_name)
        media = db.create_media_file(project_id, stored_name, mime, byte_size)

        def _apply_audio_upload(fresh_cfg: dict[str, Any], _project: dict[str, Any]) -> None:
            fresh_cfg["audio"]["source_type"] = "audio"
            fresh_cfg["audio"]["media_id"] = media["id"]
            fresh_cfg["audio"]["duration_sec"] = duration_sec
            fresh_cfg["audio"]["version"] = int(fresh_cfg["audio"].get("version") or 0) + 1
            fresh_cfg["audio"]["approved"] = False
            fresh_cfg["locked"] = False

        updated_project, normalized = _update_style_config_atomic(project_id, _apply_audio_upload)
        for sc in db.list_scenes(project_id):
            recompile_scene(project_id, sc["id"])
        return {
            "project": updated_project,
            "style_config": normalized,
            "message": f"Uploaded Audio Style reference ({duration_sec:.1f}s).",
        }

    if not (is_image_ext or is_video_ext):
        raise HTTPException(
            status_code=400,
            detail=(
                "Unsupported file type. Upload PNG/JPEG/WebP for Visual Style, "
                "MP4/MOV/WebM for Visual/Temporal/Both, or WAV/MP3/M4A/OGG for Audio Style."
            ),
        )

    if is_image_ext and target != "visual":
        raise HTTPException(
            status_code=400,
            detail="Static images can only be used for Visual Style. Use a reference video (MP4/MOV/WebM) or prompt for Temporal Style.",
        )

    if is_image_ext:
        stored_name, mime, byte_size, _ = validate_and_store_image_upload(raw_bytes, safe_name)
        media = db.create_media_file(project_id, stored_name, mime, byte_size)
        clean_img_bytes = get_media_storage().get_bytes(stored_name)
        vis_analysis = analyze_visual_style_reference(clean_img_bytes, mime)

        def _apply_img_upload(fresh_cfg: dict[str, Any], _project: dict[str, Any]) -> None:
            fresh_cfg["visual"]["source_type"] = "image"
            fresh_cfg["visual"]["media_id"] = media["id"]
            fresh_cfg["visual"]["media_kind"] = "image"
            fresh_cfg["visual"]["keyframe_media_id"] = media["id"]
            fresh_cfg["visual"]["analysis"] = vis_analysis or None
            fresh_cfg["visual"]["version"] = int(fresh_cfg["visual"].get("version") or 0) + 1
            fresh_cfg["visual"]["approved"] = False
            fresh_cfg["locked"] = False
            if fresh_cfg["temporal"].get("shared_with_visual"):
                fresh_cfg["temporal"]["shared_with_visual"] = False

        updated_project, normalized = _update_style_config_atomic(project_id, _apply_img_upload)
        message = "Uploaded & analyzed Visual Style reference image."
    else:
        (
            vid_name,
            vid_mime,
            vid_size,
            kf_name,
            kf_mime,
            kf_size,
            duration_sec,
        ) = validate_and_store_video_upload(raw_bytes, safe_name)
        vid_media = db.create_media_file(project_id, vid_name, vid_mime, vid_size)
        storage = get_media_storage()
        kf_media = None
        vis_analysis = None
        if target in ("visual", "both"):
            kf_media = db.create_media_file(project_id, kf_name, kf_mime, kf_size)
            kf_bytes = storage.get_bytes(kf_name)
            vis_analysis = analyze_visual_style_reference(kf_bytes, kf_mime) or None
        else:
            try:
                storage.delete(kf_name)
            except Exception:
                pass

        tmp_analysis = None
        if target in ("temporal", "both"):
            vid_bytes = storage.get_bytes(vid_name)
            tmp_analysis = analyze_temporal_style_reference(vid_bytes) or None

        def _apply_vid_upload(fresh_cfg: dict[str, Any], _project: dict[str, Any]) -> None:
            if target in ("visual", "both"):
                fresh_cfg["visual"]["source_type"] = "video"
                fresh_cfg["visual"]["media_id"] = vid_media["id"]
                fresh_cfg["visual"]["media_kind"] = "video"
                fresh_cfg["visual"]["keyframe_media_id"] = kf_media["id"] if kf_media else None
                fresh_cfg["visual"]["analysis"] = vis_analysis
                fresh_cfg["visual"]["version"] = int(fresh_cfg["visual"].get("version") or 0) + 1
                fresh_cfg["visual"]["approved"] = False

            if target in ("temporal", "both"):
                fresh_cfg["temporal"]["source_type"] = "video"
                fresh_cfg["temporal"]["media_id"] = vid_media["id"]
                fresh_cfg["temporal"]["media_kind"] = "video"
                fresh_cfg["temporal"]["use_video_reference"] = True
                fresh_cfg["temporal"]["shared_with_visual"] = target == "both"
                fresh_cfg["temporal"]["duration_sec"] = duration_sec
                fresh_cfg["temporal"]["analysis"] = tmp_analysis
                fresh_cfg["temporal"]["version"] = int(fresh_cfg["temporal"].get("version") or 0) + 1
                fresh_cfg["temporal"]["approved"] = False
            elif target == "visual" and fresh_cfg["temporal"].get("shared_with_visual"):
                fresh_cfg["temporal"]["shared_with_visual"] = False

            fresh_cfg["locked"] = False

        updated_project, normalized = _update_style_config_atomic(project_id, _apply_vid_upload)
        if target == "both":
            message = f"Uploaded shared reference video ({duration_sec:.1f}s) for both Visual & Temporal styles."
        elif target == "visual":
            message = f"Uploaded Visual Style reference video ({duration_sec:.1f}s)."
        else:
            message = f"Uploaded Temporal Style reference video ({duration_sec:.1f}s)."

    if target in ("visual", "both"):
        _mark_cast_assets_for_restyle(project_id)
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    return {
        "project": updated_project,
        "style_config": normalized,
        "message": message,
    }


class StoryStyleSuggestionsResponse(BaseModel):
    visual_style: str = Field(
        description="Story-matched rendering medium, atmosphere, and production design (authentic or inspired by popular franchise/genre craft when applicable)."
    )
    color_palette: str = Field(
        description="3-5 concrete named colors with warmth/saturation register tailored to this story."
    )
    lighting: str = Field(
        description="Key light, fill/rim lighting, shadow character, and atmospheric light cues for this world."
    )
    style_key_prompt: str = Field(
        description="Complete text-to-image prompt for the Step 2 Visual Style keyframe (zero text or watermarks, authentic to the story world)."
    )
    temporal_style: str = Field(
        description="Story-matched camera movement grammar, pacing cadence, shot rhythm, and motion feel for Step 2 Temporal Style."
    )
    suggested_narrator_voice: VoiceName = Field(
        description="Best-fit Gemini 3.8 Flash TTS studio narrator voice (from all 30 official voices) for this exact story and audience."
    )
    narrator_tone: str = Field(
        description="Story-specific vocal delivery direction for Step 2 Audio (pacing, warmth, cadence, emotion — passed via SpeechMetadata, never read aloud)."
    )
    audio_style: str = Field(
        description="Non-vocal musical instrumentation, score mood, and environmental soundscape ambience tailored to this story (zero narrator/voice words)."
    )
    visual_rationale: str = Field(
        description="One concise sentence explaining why this visual style fits this exact story (referencing iconic craft lineage if popular)."
    )
    temporal_rationale: str = Field(
        description="One concise sentence explaining why this camera/motion cadence matches this story's tempo."
    )
    audio_rationale: str = Field(
        description="One concise sentence explaining why the recommended narrator voice, vocal delivery, and score fit this story."
    )


class VisualStylePromptSuggestion(BaseModel):
    visual_style: str = Field(
        description="Story-matched rendering medium, atmosphere, and production design."
    )
    color_palette: str = Field(
        description="3-5 concrete named colors with warmth/saturation register tailored to this story."
    )
    lighting: str = Field(
        description="Key light, fill/rim lighting, shadow character, and atmospheric light cues."
    )
    style_key_prompt: str = Field(
        description="Complete text-to-image prompt for the Step 2 Visual Style keyframe (zero text or watermarks)."
    )
    visual_rationale: str = Field(
        description="One concise sentence explaining why this visual style fits the story and creator direction."
    )


class TemporalStylePromptSuggestion(BaseModel):
    temporal_style: str = Field(
        description="Story-matched camera movement grammar, pacing cadence, shot rhythm, and motion feel."
    )
    temporal_rationale: str = Field(
        description="One concise sentence explaining why this motion cadence fits the story and creator direction."
    )


class AudioStylePromptSuggestion(BaseModel):
    suggested_narrator_voice: VoiceName = Field(
        description="Best-fit Gemini 3.8 Flash TTS studio narrator voice (from all 30 official voices) for this exact story and direction."
    )
    narrator_tone: str = Field(
        description="Story-specific vocal delivery direction for Step 2 Audio (pacing, warmth, cadence — sent via SpeechMetadata, never read aloud)."
    )
    audio_style: str = Field(
        description="Non-vocal musical instrumentation, score mood, and environmental soundscape ambience (zero narrator/voice words)."
    )
    audio_rationale: str = Field(
        description="One concise sentence explaining why this narrator voice, delivery, and score fit the story and direction."
    )


class MusicStylePromptSuggestion(BaseModel):
    music_score_prompt: str = Field(
        description="Concrete Google Flow Lyria music score prompt naming genre, instrumentation, tempo/BPM, and emotional arc."
    )
    music_rationale: str = Field(
        description="One concise sentence explaining why this musical palette elevates this story's talking and action scenes."
    )


def suggest_styles_from_story(
    project_id: str,
    *,
    target: Literal["all", "visual", "temporal", "audio", "music"] = "all",
    feedback: str = "",
    different_angle: bool = False,
) -> dict[str, Any]:
    """Study the story (plus optional creator steering) to generate or regenerate Visual, Temporal, and/or Audio prompts."""
    from app.services.scene_studio import recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    cfg = get_normalized_style_config(project)
    scenes = db.list_scenes(project_id)
    template_id = project.get("pacing_template") or "historical_mini_doc"
    template = PACING_TEMPLATES.get(template_id, PACING_TEMPLATES["historical_mini_doc"])
    source_script = (project.get("source_script") or "").strip()
    clean_feedback = (feedback or "").strip()[:600]

    if get_settings().is_mock_mode:
        suggestion = infer_story_style_variation(
            project,
            target=target,
            current_cfg=cfg,
            feedback=clean_feedback,
            different_angle=different_angle,
        )
    else:
        skills_context = get_style_suggestion_skill_context(template_id, target=target)
        scene_lines = []
        for sc in scenes[:6]:
            scene_lines.append(
                f"- Scene {sc['scene_index']} ({sc['title']}): {sc.get('beat_summary') or sc.get('narration_text', '')[:140]}"
            )
        scenes_summary = "\n".join(scene_lines) if scene_lines else "(No scenes generated yet.)"
        script_excerpt = (
            f"\nUploaded Script Excerpt:\n\"\"\"\n{source_script[:10000]}\n\"\"\"\n"
            if source_script
            else ""
        )

        steering_lines: list[str] = []
        if clean_feedback:
            steering_lines.append(
                f"CREATOR STEERING DIRECTION (HIGHEST PRIORITY): \"{clean_feedback}\". "
                "Honor this creative adjustment directly while keeping the result cohesive, vivid, and authentic to the story."
            )
        if different_angle:
            steering_lines.append(
                "FRESH ALTERNATIVE REQUIRED: The creator was not satisfied with the previous auto-generated prompt below "
                "and wants a genuinely NEW, noticeably distinct creative direction that still fits this story world. "
                "Do NOT repeat or slightly rephrase the rejected prompt — pick a fresh artistic lens, lighting/medium feel, "
                "camera cadence, or narrator casting angle."
            )
            if target in ("all", "visual") and cfg["visual"].get("prompt"):
                steering_lines.append(f"- Rejected Visual prompt to move away from: {cfg['visual']['prompt']}")
            if target in ("all", "temporal") and cfg["temporal"].get("prompt"):
                steering_lines.append(f"- Rejected Temporal prompt to move away from: {cfg['temporal']['prompt']}")
            if target in ("all", "audio"):
                if cfg["audio"].get("voice"):
                    steering_lines.append(
                        f"- Previous narrator voice: {cfg['audio']['voice']} (consider an alternative fitting voice from the 8 studio voices unless the story strictly demands this one)"
                    )
                if cfg["audio"].get("prompt"):
                    steering_lines.append(f"- Rejected Audio delivery prompt to move away from: {cfg['audio']['prompt']}")
        steering_block = ("\n\n" + "\n".join(steering_lines) + "\n") if steering_lines else ""

        base_context = f"""Project Title: {project.get('title', 'Untitled Film')}
Premise: {project.get('premise', '')}
Target Audience: {project.get('audience', 'All ages')}
Aspect Ratio: {project.get('aspect_ratio', '16:9')}
Pacing Playbook: {template['name']} — {template['rhythm']}
Existing Story Beats:
{scenes_summary}
{script_excerpt}{steering_block}
Mandatory Skills & Casting Rules (apply strictly when writing the prompt):
{skills_context}"""

        zero_cut_temporal_rule = (
            "STRICT ZERO JUMP-CUT TEMPORAL RULE: The Temporal Style prompt is rendered as a 4-second single continuous "
            "unbroken take in Gemini Omni 1.2 Flash and compiled into every scene. Describe ONLY continuous IN-SHOT camera "
            "movement, motion cadence, rigid world-lock for stationary scenery/props, and a deliberate camera stopping cue. "
            "NEVER mention 'cut transitions', 'clean cuts', 'hard cuts', 'eyeline cuts', 'rhythmic cuts', 'quick cuts', "
            "'montage', or 'transitions' — edit-cut wording causes abrupt mid-clip jump cuts."
        )

        if target == "visual":
            prompt = f"""You are StoryCraft's Visual Style Director. Regenerate ONLY the Step 2 Visual Style prompt for this story.

{base_context}

Keep your output cohesive with the story world (or iconic franchise/genre craft when applicable), concrete in medium, materials, palette, lighting, and lens depth, single coherent framing, with zero text or watermarks."""
            res = gemini_service.generate_structured(
                prompt,
                VisualStylePromptSuggestion,
                model=MODEL_PLANNER,
                fast=True,
                thinking_level="LOW",
            )
            suggestion = res.model_dump()
        elif target == "temporal":
            prompt = f"""You are StoryCraft's Cinematography & Motion Director. Regenerate ONLY the Step 2 Temporal Style (in-shot camera movement, motion cadence, pacing rhythm) for this story.

Current Visual Style context (stay visually compatible): {cfg['visual'].get('prompt', '')}

{base_context}

{zero_cut_temporal_rule}"""
            res = gemini_service.generate_structured(
                prompt,
                TemporalStylePromptSuggestion,
                model=MODEL_PLANNER,
                fast=True,
                thinking_level="LOW",
            )
            suggestion = res.model_dump()
        elif target == "audio":
            prompt = f"""You are StoryCraft's Voice Casting & Soundscape Director. Regenerate ONLY the Step 2 Narrator Voice, vocal delivery direction (`narrator_tone`), and non-vocal musical/soundscape cue (`audio_style`) for this story.

{base_context}

Cast strictly from all 30 official Gemini studio voices in the skill roster above. Keep `narrator_tone` purely vocal delivery guidance (sent via `SpeechMetadata`, never spoken aloud) and `audio_style` strictly non-vocal score & ambience."""
            res = gemini_service.generate_structured(
                prompt,
                AudioStylePromptSuggestion,
                model=MODEL_PLANNER,
                fast=True,
                thinking_level="LOW",
            )
            suggestion = res.model_dump()
        elif target == "music":
            prompt = f"""You are StoryCraft's Film Composer crafting a Google Flow Lyria 3 Pro musical score direction for this film.

Current visual style: {cfg['visual'].get('prompt', '')}
Current rejected/prior music prompt (move away if requesting a fresh angle): {cfg['music'].get('prompt', '')}

{base_context}

Write a vivid, concrete `music_score_prompt` naming genre, exact instruments, tempo/BPM, and dynamic emotional arc (starting subtle under opening/dialogue and swelling cleanly for Music + Action beats), plus a 1-sentence `music_rationale`."""
            res = gemini_service.generate_structured(
                prompt,
                MusicStylePromptSuggestion,
                model=MODEL_PLANNER,
                fast=True,
                thinking_level="LOW",
            )
            suggestion = res.model_dump()
        else:
            prompt = f"""You are StoryCraft's Style & Voice Casting Director. Study the creator's story deeply and design a cohesive, authentic Step 2 Style Trio (Visual Style, Temporal Style, and Narrator Voice + Audio Direction).

{base_context}

Execution Checklist:
1. Identify the story's world, genre, historical era, cultural mood, and emotional stakes.
2. If the story belongs to or references a popular story, franchise, classic book/film, or distinctive genre (such as Harry Potter / wizarding cinema, Star Wars, Studio Ghibli, classic detective noir, Pixar/Laika, or Google Cloud / developer explainer), craft `visual_style`, `style_key_prompt`, and `temporal_style` directly authentic to or inspired by that world's signature look and camera/motion language (do NOT fall back to generic felt/clay unless it truly fits).
3. {zero_cut_temporal_rule}
4. Cast `suggested_narrator_voice` strictly from all 30 official Gemini studio voices listed in the voice-casting skill above.
5. Write `narrator_tone` as story-tailored vocal delivery guidance for Step 2 Audio (sent via `SpeechMetadata`, never spoken aloud), and write `audio_style` strictly as non-vocal musical instrumentation and environmental soundscape cues.
6. Keep `visual_rationale`, `temporal_rationale`, and `audio_rationale` to one crisp, helpful sentence each so the creator immediately understands why each choice matches their story."""
            res = gemini_service.generate_structured(
                prompt,
                StoryStyleSuggestionsResponse,
                model=MODEL_PLANNER,
                fast=True,
                thinking_level="LOW",
            )
            suggestion = res.model_dump()

    apply_state = {
        "visual_changed": False,
        "voice": cfg["audio"].get("voice") or project.get("narrator_voice") or "Charon",
    }

    def _apply_suggestions(fresh_cfg: dict[str, Any], fresh_project: dict[str, Any]) -> dict[str, Any]:
        guide_updates: dict[str, Any] = {}
        fresh_guide = dict(fresh_project.get("style_guide") or {})

        if target in ("all", "visual"):
            new_visual_prompt = (suggestion.get("style_key_prompt") or suggestion.get("visual_style") or "").strip()
            prev_visual_prompt = (fresh_cfg["visual"].get("prompt") or "").strip()
            apply_state["visual_changed"] = bool(new_visual_prompt) and new_visual_prompt != prev_visual_prompt
            if new_visual_prompt:
                fresh_cfg["visual"]["prompt"] = new_visual_prompt
            if suggestion.get("visual_rationale"):
                fresh_cfg["visual"]["suggestion_note"] = suggestion["visual_rationale"].strip()
            fresh_cfg["visual"]["prompt_meta"] = {
                "model": MODEL_PLANNER,
                "skills_applied": get_style_suggestion_skill_ids("visual"),
                "playbook": template_id,
                "source": "steered" if clean_feedback else ("regenerated" if different_angle else "story_suggestion"),
                "feedback": clean_feedback,
            }
            fresh_cfg["visual"]["approved"] = False
            for key in ("visual_style", "color_palette", "lighting"):
                if suggestion.get(key):
                    guide_updates[key] = suggestion[key]

        if target in ("all", "temporal"):
            if suggestion.get("temporal_style"):
                clean_tmp = sanitize_continuous_temporal_style(suggestion["temporal_style"])
                fresh_cfg["temporal"]["prompt"] = clean_tmp
                suggestion["temporal_style"] = clean_tmp
                fresh_cfg["temporal"]["compiled_prompt"] = compile_temporal_style_video_prompt(
                    clean_tmp,
                    duration_sec=int(fresh_cfg["temporal"].get("duration_sec") or 4),
                    has_visual_reference_image=bool(fresh_cfg["visual"].get("keyframe_media_id")),
                    visual_prompt=(fresh_cfg["visual"].get("prompt") or "") if fresh_cfg["visual"].get("source_type") == "prompt" else "",
                    audio_prompt=(fresh_cfg.get("audio") or {}).get("soundscape_hint") or fresh_guide.get("audio_style") or "",
                )
            if suggestion.get("temporal_rationale"):
                fresh_cfg["temporal"]["suggestion_note"] = suggestion["temporal_rationale"].strip()
            fresh_cfg["temporal"]["prompt_meta"] = {
                "model": MODEL_PLANNER,
                "skills_applied": get_style_suggestion_skill_ids("temporal"),
                "playbook": template_id,
                "source": "steered" if clean_feedback else ("regenerated" if different_angle else "story_suggestion"),
                "feedback": clean_feedback,
                "zero_cut_guard": True,
            }
            fresh_cfg["temporal"]["approved"] = False

        voice_val = fresh_cfg["audio"].get("voice") or fresh_project.get("narrator_voice") or "Charon"
        if target in ("all", "audio"):
            cand_voice = suggestion.get("suggested_narrator_voice") or voice_val
            voice_val = cand_voice if cand_voice in ALLOWED_NARRATOR_VOICES else "Charon"
            fresh_cfg["audio"]["voice"] = voice_val
            fresh_cfg["audio"]["suggested_voice"] = voice_val
            if suggestion.get("narrator_tone"):
                fresh_cfg["audio"]["prompt"] = suggestion["narrator_tone"].strip()
            if suggestion.get("audio_style"):
                fresh_cfg["audio"]["soundscape_hint"] = suggestion["audio_style"].strip()
                guide_updates["audio_style"] = suggestion["audio_style"].strip()
            if suggestion.get("audio_rationale"):
                fresh_cfg["audio"]["suggestion_note"] = suggestion["audio_rationale"].strip()
            fresh_cfg["audio"]["prompt_meta"] = {
                "model": MODEL_PLANNER,
                "skills_applied": get_style_suggestion_skill_ids("audio"),
                "playbook": template_id,
                "source": "steered" if clean_feedback else ("regenerated" if different_angle else "story_suggestion"),
                "feedback": clean_feedback,
            }
            fresh_cfg["audio"]["approved"] = False
            guide_updates["voice_user_locked"] = False
        apply_state["voice"] = voice_val

        if target in ("all", "music"):
            music_p = (suggestion.get("music_score_prompt") or suggestion.get("audio_style") or "").strip()
            if music_p:
                fresh_cfg["music"]["prompt"] = music_p
                guide_updates["music_score_prompt"] = music_p
            if suggestion.get("music_rationale"):
                fresh_cfg["music"]["suggestion_note"] = suggestion["music_rationale"].strip()
                guide_updates["music_rationale"] = suggestion["music_rationale"].strip()
            fresh_cfg["music"]["prompt_meta"] = {
                "model": MODEL_PLANNER,
                "skills_applied": get_style_suggestion_skill_ids("music"),
                "playbook": template_id,
                "source": "steered" if clean_feedback else ("regenerated" if different_angle else "story_suggestion"),
                "feedback": clean_feedback,
            }

        fresh_cfg["locked"] = False
        return guide_updates

    updated_project, normalized = _update_style_config_atomic(project_id, _apply_suggestions)
    voice = apply_state["voice"]
    if apply_state["visual_changed"]:
        _mark_cast_assets_for_restyle(project_id)
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    if target == "visual":
        msg = "Refreshed Visual style prompt — click Generate/Regenerate to preview."
    elif target == "temporal":
        msg = "Refreshed Temporal motion prompt — click Generate/Regenerate to preview."
    elif target == "audio":
        msg = f"Refreshed Audio direction • Suggested narrator voice: {voice}"
    elif target == "music":
        msg = "Refreshed Lyria Music Score prompt — click Generate Score to audition."
    else:
        msg = f"Story-matched Visual, Temporal, Audio & Music styles suggested • Recommended voice: {voice}"

    return {
        "project": updated_project,
        "style_config": normalized,
        "suggestions": suggestion,
        "target": target,
        "message": msg,
    }
