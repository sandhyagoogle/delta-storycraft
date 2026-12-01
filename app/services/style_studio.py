"""Stage 2 Styles Setup Service: Visual Style (Prompt / Image / Ref Video) & Temporal Style (Prompt / Ref Video)."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Literal, Optional

from fastapi import HTTPException

from app.config import get_settings
from app.db import db
from app.security import (
    validate_and_store_audio_upload,
    validate_and_store_image_upload,
    validate_and_store_video_upload,
)
from app.services.assembler import render_mock_temporal_style_mp4
from app.services.gemini_client import gemini_service
from app.services.mock_provider import render_mock_image, render_mock_tts_wav
from app.services.storage import get_media_storage

logger = logging.getLogger("storycraft.style_studio")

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
    bible = project.get("style_bible") if isinstance(project.get("style_bible"), dict) else {}

    if style_asset is None and project.get("style_key_asset_id"):
        style_asset = db.get_asset(project["style_key_asset_id"])

    raw_visual = raw_cfg.get("visual") if isinstance(raw_cfg.get("visual"), dict) else {}
    raw_temporal = raw_cfg.get("temporal") if isinstance(raw_cfg.get("temporal"), dict) else {}
    raw_audio = raw_cfg.get("audio") if isinstance(raw_cfg.get("audio"), dict) else {}

    fallback_visual_prompt = (
        (style_asset or {}).get("visual_prompt")
        or bible.get("style_key_prompt")
        or bible.get("visual_style")
        or DEFAULT_VISUAL_PROMPT
    )
    fallback_temporal_prompt = (
        bible.get("temporal_style")
        or bible.get("camera_language")
        or DEFAULT_TEMPORAL_PROMPT
    )
    fallback_audio_prompt = (
        bible.get("audio_style")
        or bible.get("narrator_tone")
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

    return {
        "visual": {
            "source_type": visual_source,
            "prompt": (raw_visual.get("prompt") or fallback_visual_prompt).strip(),
            "media_id": visual_media_id,
            "media_kind": "video" if (visual_source == "video" and visual_media_id) else ("image" if visual_media_id else None),
            "keyframe_media_id": visual_keyframe_id,
            "version": visual_version,
            "approved": visual_approved,
        },
        "temporal": {
            "source_type": temporal_source,
            "prompt": (raw_temporal.get("prompt") or fallback_temporal_prompt).strip(),
            "media_id": temporal_media_id,
            "media_kind": "video" if temporal_media_id else None,
            "use_video_reference": temporal_use_video_ref,
            "shared_with_visual": temporal_shared,
            "duration_sec": raw_temporal.get("duration_sec"),
            "version": int(raw_temporal.get("version") or 0),
            "approved": bool(raw_temporal.get("approved") or locked),
        },
        "audio": {
            "source_type": audio_source,
            "voice": audio_voice,
            "prompt": (raw_audio.get("prompt") or fallback_audio_prompt).strip(),
            "media_id": audio_media_id,
            "duration_sec": raw_audio.get("duration_sec"),
            "version": int(raw_audio.get("version") or 0),
            "approved": bool(raw_audio.get("approved") or locked),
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

    bible = project.get("style_bible") or {}
    created = db.create_asset(
        project_id=project_id,
        kind="style_key",
        name="Master Style Key",
        description=bible.get("visual_style") or "Visual style reference for this film",
        visual_prompt=bible.get("style_key_prompt") or bible.get("visual_style") or DEFAULT_VISUAL_PROMPT,
    )
    db.update_project_fields(project_id, style_key_asset_id=created["id"])
    return created


def _persist_style_config(
    project_id: str,
    cfg: dict[str, Any],
    *,
    advance_to_assets: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Persist style_config onto projects, sync style_bible fields, and keep style_key asset synchronized."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    style_asset = ensure_style_key_asset(project_id)

    visual = cfg["visual"]
    temporal = cfg["temporal"]
    audio = cfg.get("audio") or {}
    locked = bool(cfg.get("locked", False))

    bible = dict(project.get("style_bible") or {})
    if visual.get("prompt"):
        bible["style_key_prompt"] = visual["prompt"]
        if not bible.get("visual_style"):
            bible["visual_style"] = visual["prompt"][:240]
    if temporal.get("prompt"):
        bible["temporal_style"] = temporal["prompt"]
        bible["camera_language"] = temporal["prompt"]
    if audio.get("prompt"):
        bible["audio_style"] = audio["prompt"]
        bible["narrator_tone"] = audio["prompt"][:240]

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
        "style_bible_json": json.dumps(bible),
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


def sync_style_key_asset_to_config(
    project_id: str,
    style_asset: dict[str, Any],
    *,
    source_type: Optional[Literal["prompt", "image", "video"]] = None,
) -> dict[str, Any]:
    """Keep project.style_config synced whenever legacy /assets/{style_key_id}/* routes modify style_key."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    cfg = get_normalized_style_config(project, style_asset=style_asset)
    visual = cfg["visual"]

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

    _, normalized = _persist_style_config(project_id, cfg)
    return normalized


def update_project_styles(
    project_id: str,
    *,
    visual_prompt: Optional[str] = None,
    temporal_prompt: Optional[str] = None,
    audio_prompt: Optional[str] = None,
    narrator_voice: Optional[str] = None,
    temporal_use_visual_video: Optional[bool] = None,
    clear_visual_media: bool = False,
    clear_temporal_media: bool = False,
    clear_audio_media: bool = False,
    lock_styles: Optional[bool] = None,
) -> dict[str, Any]:
    """Update Visual, Temporal, and/or Audio style prompts, voice, references, or lock styles."""
    from app.services.scene_studio import recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    cfg = get_normalized_style_config(project)

    if visual_prompt is not None and visual_prompt.strip():
        cfg["visual"]["prompt"] = visual_prompt.strip()
    if temporal_prompt is not None and temporal_prompt.strip():
        cfg["temporal"]["prompt"] = temporal_prompt.strip()
    if audio_prompt is not None and audio_prompt.strip():
        cfg["audio"]["prompt"] = audio_prompt.strip()
    if narrator_voice is not None and narrator_voice.strip():
        cfg["audio"]["voice"] = narrator_voice.strip()

    if clear_visual_media:
        cfg["visual"]["source_type"] = "prompt"
        cfg["visual"]["media_id"] = None
        cfg["visual"]["media_kind"] = None
        cfg["visual"]["keyframe_media_id"] = None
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

    if clear_audio_media:
        cfg["audio"]["source_type"] = "prompt"
        cfg["audio"]["media_id"] = None
        cfg["audio"]["duration_sec"] = None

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

    advance = False
    if lock_styles is True:
        cfg["locked"] = True
        cfg["visual"]["approved"] = True
        cfg["temporal"]["approved"] = True
        cfg["audio"]["approved"] = True
        advance = True
    elif lock_styles is False:
        cfg["locked"] = False
        cfg["visual"]["approved"] = False
        cfg["temporal"]["approved"] = False
        cfg["audio"]["approved"] = False

    updated_project, normalized = _persist_style_config(project_id, cfg, advance_to_assets=advance)

    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    return {
        "project": updated_project,
        "style_config": normalized,
    }


def generate_visual_style_from_prompt(project_id: str, prompt: str) -> dict[str, Any]:
    """Generate (or regenerate) a Visual Style reference image from a text prompt until satisfied."""
    from app.services.scene_studio import recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    clean_prompt = prompt.strip()
    cfg = get_normalized_style_config(project)
    next_version = int(cfg["visual"].get("version") or 0) + 1
    aspect_ratio = project.get("aspect_ratio") or "16:9"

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
        )
        ext = ".jpg" if "jpeg" in mime else (".webp" if "webp" in mime else ".png")

    stored_name = get_media_storage().put_bytes(img_bytes, ext, mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(img_bytes))

    cfg["visual"]["source_type"] = "prompt"
    cfg["visual"]["prompt"] = clean_prompt
    cfg["visual"]["media_id"] = media["id"]
    cfg["visual"]["media_kind"] = "image"
    cfg["visual"]["keyframe_media_id"] = media["id"]
    cfg["visual"]["version"] = next_version
    cfg["visual"]["approved"] = False
    cfg["locked"] = False
    if cfg["temporal"].get("shared_with_visual"):
        cfg["temporal"]["shared_with_visual"] = False

    updated_project, normalized = _persist_style_config(project_id, cfg)
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    return {
        "project": updated_project,
        "style_config": normalized,
        "message": f"Visual style generated (v{next_version}) — tweak prompt & regenerate anytime",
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
        if kf_media and storage.exists(kf_media["stored_filename"]):
            visual_keyframe_bytes = storage.get_bytes(kf_media["stored_filename"])

    if get_settings().is_mock_mode:
        video_bytes, mime, ext = render_mock_temporal_style_mp4(
            clean_prompt,
            aspect_ratio=aspect_ratio,
            duration_sec=dur,
            version=next_version,
            base_image_bytes=visual_keyframe_bytes,
        )
    else:
        visual_prompt_txt = cfg["visual"].get("prompt") or ""
        ref_images = [visual_keyframe_id] if visual_keyframe_id else []
        motion_study_prompt = (
            f"Create a {dur}s atmospheric temporal style study showcasing exact camera movement, "
            f"motion cadence, and pacing: {clean_prompt}. "
        )
        if ref_images:
            motion_study_prompt += (
                "Match the visual aesthetic, texture, lighting, and color palette of the reference image. "
            )
        elif visual_prompt_txt:
            motion_study_prompt += f"Visual aesthetic: {visual_prompt_txt}. "
        motion_study_prompt += "Single continuous motion showcase with subtle ambient sound only. No spoken dialogue."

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

    cfg["temporal"]["source_type"] = "prompt"
    cfg["temporal"]["prompt"] = clean_prompt
    cfg["temporal"]["media_id"] = media["id"]
    cfg["temporal"]["media_kind"] = "video"
    cfg["temporal"]["use_video_reference"] = True
    cfg["temporal"]["shared_with_visual"] = False
    cfg["temporal"]["duration_sec"] = dur
    cfg["temporal"]["version"] = next_version
    cfg["temporal"]["approved"] = False
    cfg["locked"] = False

    updated_project, normalized = _persist_style_config(project_id, cfg)
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    return {
        "project": updated_project,
        "style_config": normalized,
        "message": f"Temporal motion preview ready (v{next_version}) — tweak prompt & regenerate anytime",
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

    cfg["audio"]["source_type"] = "prompt"
    cfg["audio"]["voice"] = voice
    cfg["audio"]["prompt"] = clean_prompt
    cfg["audio"]["media_id"] = media["id"]
    cfg["audio"]["duration_sec"] = duration_sec
    cfg["audio"]["version"] = next_version
    cfg["audio"]["approved"] = False
    cfg["locked"] = False

    updated_project, normalized = _persist_style_config(project_id, cfg)
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    return {
        "project": updated_project,
        "style_config": normalized,
        "message": f"Audio style preview ready ({voice}, v{next_version})",
    }


def upload_style_reference(
    project_id: str,
    target: Literal["visual", "temporal", "audio", "both"],
    raw_bytes: bytes,
    filename: str,
) -> dict[str, Any]:
    """Upload an image (visual), reference video (visual/temporal/both), or reference audio (audio)."""
    from app.services.scene_studio import recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    safe_name = os.path.basename(filename or "")
    _, ext = os.path.splitext(safe_name.lower())
    is_image_ext = ext in (".png", ".jpg", ".jpeg", ".webp")
    is_video_ext = ext in (".mp4", ".mov", ".webm")
    is_audio_ext = ext in (".wav", ".mp3", ".m4a", ".ogg")

    if target == "audio":
        if not is_audio_ext:
            raise HTTPException(
                status_code=400,
                detail="Audio Style uploads must be WAV, MP3, M4A, or OGG audio files.",
            )
        cfg = get_normalized_style_config(project)
        stored_name, mime, byte_size, duration_sec = validate_and_store_audio_upload(raw_bytes, safe_name)
        media = db.create_media_file(project_id, stored_name, mime, byte_size)
        cfg["audio"]["source_type"] = "audio"
        cfg["audio"]["media_id"] = media["id"]
        cfg["audio"]["duration_sec"] = duration_sec
        cfg["audio"]["version"] = int(cfg["audio"].get("version") or 0) + 1
        cfg["audio"]["approved"] = False
        cfg["locked"] = False
        updated_project, normalized = _persist_style_config(project_id, cfg)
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

    cfg = get_normalized_style_config(project)

    if is_image_ext:
        stored_name, mime, byte_size, _ = validate_and_store_image_upload(raw_bytes, safe_name)
        media = db.create_media_file(project_id, stored_name, mime, byte_size)
        cfg["visual"]["source_type"] = "image"
        cfg["visual"]["media_id"] = media["id"]
        cfg["visual"]["media_kind"] = "image"
        cfg["visual"]["keyframe_media_id"] = media["id"]
        cfg["visual"]["version"] = int(cfg["visual"].get("version") or 0) + 1
        cfg["visual"]["approved"] = False
        cfg["locked"] = False
        if cfg["temporal"].get("shared_with_visual"):
            cfg["temporal"]["shared_with_visual"] = False
        message = "Uploaded Visual Style reference image."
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
        kf_media = None
        if target in ("visual", "both"):
            kf_media = db.create_media_file(project_id, kf_name, kf_mime, kf_size)
        else:
            try:
                get_media_storage().delete(kf_name)
            except Exception:
                pass

        if target in ("visual", "both"):
            cfg["visual"]["source_type"] = "video"
            cfg["visual"]["media_id"] = vid_media["id"]
            cfg["visual"]["media_kind"] = "video"
            cfg["visual"]["keyframe_media_id"] = kf_media["id"] if kf_media else None
            cfg["visual"]["version"] = int(cfg["visual"].get("version") or 0) + 1
            cfg["visual"]["approved"] = False

        if target in ("temporal", "both"):
            cfg["temporal"]["source_type"] = "video"
            cfg["temporal"]["media_id"] = vid_media["id"]
            cfg["temporal"]["media_kind"] = "video"
            cfg["temporal"]["use_video_reference"] = True
            cfg["temporal"]["shared_with_visual"] = target == "both"
            cfg["temporal"]["duration_sec"] = duration_sec
            cfg["temporal"]["version"] = int(cfg["temporal"].get("version") or 0) + 1
            cfg["temporal"]["approved"] = False
        elif target == "visual" and cfg["temporal"].get("shared_with_visual"):
            cfg["temporal"]["shared_with_visual"] = False

        cfg["locked"] = False
        if target == "both":
            message = f"Uploaded shared reference video ({duration_sec:.1f}s) for both Visual & Temporal styles."
        elif target == "visual":
            message = f"Uploaded Visual Style reference video ({duration_sec:.1f}s)."
        else:
            message = f"Uploaded Temporal Style reference video ({duration_sec:.1f}s)."

    updated_project, normalized = _persist_style_config(project_id, cfg)
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    return {
        "project": updated_project,
        "style_config": normalized,
        "message": message,
    }
