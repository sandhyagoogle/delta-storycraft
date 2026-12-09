"""Stage 4 Scene Studio: Audio-First Gemini 3.8 TTS + Guardrail Prompt Compiler + Gemini Omni 1.2 Flash R2V."""

from __future__ import annotations

import io
import json
import logging
import re
import time
import wave
from typing import Any, Literal, Optional

import av
from PIL import Image, ImageFilter, ImageStat
from pydantic import BaseModel, Field

from app.config import MAX_CLIP_DURATION_SEC, MAX_OMNI_REFERENCE_IMAGES, MODEL_PLANNER, MODEL_VISION_QA, get_settings
from app.db import db
from app.security import validate_and_store_music_upload
from app.services.assembler import render_mock_scene_mp4
from app.services.gemini_client import gemini_service
from app.services.mock_provider import render_mock_image, render_mock_music_wav, render_mock_tts_wav
from app.services.prompt_compiler import (
    NARRATION_EST_WPS,
    compile_scene_prompt,
    compute_recommended_duration,
    evaluate_narration_fit,
    evaluate_scene_dialogue,
    resolve_scene_audio_mode,
    resolve_shot_continuity,
    sanitize_rai_visual_hazards,
)
from app.services.skill_registry import (
    get_character_acting_skill_text,
    get_rai_safety_skill_text,
    get_video_qa_skill_text,
    get_voice_dialogue_skill_text,
)
from app.services.storage import get_media_storage
from app.services.style_studio import (
    extract_video_sample_frames,
    get_normalized_style_config,
    measure_audio_bytes_duration,
)

logger = logging.getLogger("storycraft.scene_studio")


class SceneVideoQAReport(BaseModel):
    status: Literal["pass", "warn", "fail"]
    identity_status: Literal["pass", "warn", "fail"] = "pass"
    style_status: Literal["pass", "warn", "fail"] = "pass"
    physics_status: Literal["pass", "warn", "fail"] = "pass"
    staging_status: Literal["pass", "warn", "fail"] = "pass"
    summary: str = Field(description="Concise 1-2 sentence director clip audit verdict.")
    issues: list[str] = Field(default_factory=list, description="Concrete defects observed in sampled frames.")
    observed_end_state: str = Field(
        default="",
        description="Observed visual end state of the clip's final frame (character placement, held props, lighting) for Scene N+1 continuity.",
    )
    fix_block: Literal["none", "references", "sequence", "each_shot", "sound"] = "none"
    suggested_fix: str = Field(default="", description="Single targeted prompt adjustment if warn/fail.")


class ContinuityJunctionItem(BaseModel):
    from_scene: int
    to_scene: int
    status: Literal["pass", "warn", "fail"]
    issue_category: Literal["none", "wardrobe", "prop", "lighting", "spatial", "style", "pacing"] = "none"
    target_scene: Literal["to_scene", "from_scene", "both"] = "to_scene"
    from_observed_end_state: str = Field(
        default="",
        description="Observed visual end state of from_scene's final frame (wardrobe, held props, lighting, spatial side) so to_scene bridges seamlessly.",
    )
    summary: str
    bridge_suggestion: str = ""
    recommended_rule: str = Field(
        default="",
        description="Optional concise project-scoped continuity rule if warn/fail (e.g. locked lighting, wardrobe, or prop state).",
    )


class ContinuityAuditResponse(BaseModel):
    overall_status: Literal["pass", "warn", "fail"]
    summary: str
    junctions: list[ContinuityJunctionItem] = Field(default_factory=list)


class ContinuityPatchResponse(BaseModel):
    applied_summary: str = Field(
        description="Concise 1-sentence description of what was updated in the scene prompt to fix the continuity/QA issue."
    )
    patched_action_prompt: str = Field(
        description=(
            "Improved structured shot plan starting with 'SEQUENCE: ...' followed by numbered "
            "'Shot N [a-bs]: Start frame: ... Action: ... Ends on: ...' beats covering 0s to duration_sec "
            "that resolves the continuity/QA issue while preserving story intent and spoken on-screen dialogue."
        )
    )
    patched_audio_prompt: str = Field(
        default="",
        description="Optional updated chronological SOUND timeline (e.g. smoothing an audio bridge), or empty string to keep existing.",
    )
    project_rule_symptom: str = Field(
        default="",
        description="Optional short symptom label (<=120 chars) for a project-scoped continuity guardrail rule.",
    )
    project_rule_instruction: str = Field(
        default="",
        description="Optional concise project-scoped continuity guardrail rule instruction (<=300 chars).",
    )


def extract_clip_start_frame_png(video_bytes: bytes) -> Optional[bytes]:
    """Extract the opening rendered frame of an MP4 clip as PNG bytes for cross-scene continuity."""
    try:
        first_img = None
        with av.open(io.BytesIO(video_bytes)) as container:
            vstream = container.streams.video[0]
            for frame in container.decode(vstream):
                first_img = frame
                break
        if first_img is None:
            return None
        pil_img = first_img.to_image().convert("RGB")
        pil_img.thumbnail((640, 640))
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG", optimize=True)
        return buf.getvalue()
    except Exception as exc:
        logger.warning("Could not extract continuity start frame: %s", exc)
        return None


def _encode_pil_png(pil_img: Any, max_dim: int = 2048) -> bytes:
    img = pil_img.convert("RGB")
    if max_dim and max(img.size) > max_dim:
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _lanczos_crisp_upscale_png(
    raw_png_bytes: bytes,
    *,
    min_long_edge: int = 2048,
    max_long_edge: int = 2880,
) -> tuple[bytes, tuple[int, int], tuple[int, int]]:
    """Deterministically upscale and optically sharpen a captured video frame via PIL Lanczos + UnsharpMask."""
    with Image.open(io.BytesIO(raw_png_bytes)) as opened:
        img = opened.convert("RGB")
    src_w, src_h = img.size
    long_edge = max(src_w, src_h, 1)
    if long_edge < min_long_edge:
        scale = min(max_long_edge / float(long_edge), min_long_edge / float(long_edge))
        dst_w = max(2, int(round(src_w * scale)))
        dst_h = max(2, int(round(src_h * scale)))
        img = img.resize((dst_w, dst_h), Image.Resampling.LANCZOS)
    else:
        dst_w, dst_h = src_w, src_h
    img = img.filter(ImageFilter.UnsharpMask(radius=1.3, percent=120, threshold=3))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), (src_w, src_h), (dst_w, dst_h)


def upscale_captured_frame_image(
    raw_png_bytes: bytes,
    *,
    aspect_ratio: str = "16:9",
    visual_style: str = "",
    force_local: bool = False,
) -> tuple[bytes, str, dict[str, Any]]:
    """Upscale a captured shot frame into a crisp 2K reference / Master Plate image.

    - Live mode (default): Uses Nano Banana Pro (`gemini-3-pro-image`, `image_size="2K"`, ~2752x1536)
      with a strict pixel-faithful super-resolution prompt so character positions, faces, costumes,
      lighting, and set architecture stay locked while video compression softness is removed.
    - Mock mode or live fallback: Uses PIL Lanczos 2K + optical UnsharpMask (~2048px long edge) so
      captured frames are always crisp and never fail.
    """
    with Image.open(io.BytesIO(raw_png_bytes)) as opened:
        src_w, src_h = opened.size

    if force_local or get_settings().is_mock_mode:
        out_bytes, (sw, sh), (dw, dh) = _lanczos_crisp_upscale_png(raw_png_bytes, min_long_edge=2048)
        return (
            out_bytes,
            "image/png",
            {
                "upscaled": True,
                "method": "lanczos_2k",
                "source_width": sw,
                "source_height": sh,
                "width": dw,
                "height": dh,
            },
        )

    style_clause = f"Preserve the film's exact visual texture and grading ({visual_style[:240]}). " if visual_style else ""
    restore_prompt = (
        "Faithfully upscale and super-resolve this exact captured film frame into a razor-sharp 2K Master Plate reference still. "
        "STRICT PIXEL-FAITHFUL PRESERVATION LOCK: Keep the EXACT same camera angle, lens framing, composition, character faces, "
        "expressions, poses, costumes, screen-left/screen-right positions, props, set architecture, color palette, and lighting direction "
        "as the input image. Do NOT add, remove, reposition, re-pose, or restyle any person or object. "
        + style_clause
        + "Only eliminate video compression softness/blocking and restore crisp 2K film-still micro-detail: sharp eyes, clean architectural edges, "
        "natural fabric weave, and fine surface texture. ZERO text overlays, ZERO borders, ZERO watermarks."
    )
    try:
        ai_bytes, ai_mime = gemini_service.generate_image(
            restore_prompt,
            aspect_ratio=aspect_ratio if aspect_ratio in ("16:9", "9:16") else "16:9",
            image_size="2K",
            reference_images=[(raw_png_bytes, "image/png")],
            fast_image=False,
        )
        with Image.open(io.BytesIO(ai_bytes)) as ai_im:
            aw, ah = ai_im.size
        if max(aw, ah) >= max(src_w, src_h):
            clean_mime = "image/jpeg" if "jpeg" in (ai_mime or "").lower() else "image/png"
            return (
                ai_bytes,
                clean_mime,
                {
                    "upscaled": True,
                    "method": "nano_banana_pro_2k",
                    "source_width": src_w,
                    "source_height": src_h,
                    "width": aw,
                    "height": ah,
                },
            )
        logger.warning("AI 2K upscale returned smaller image (%dx%d < %dx%d); using crisp Lanczos 2K.", aw, ah, src_w, src_h)
    except Exception as exc:
        logger.warning("Nano Banana Pro 2K frame upscale failed (%s); falling back to crisp Lanczos 2K.", exc)

    out_bytes, (sw, sh), (dw, dh) = _lanczos_crisp_upscale_png(raw_png_bytes, min_long_edge=2048)
    return (
        out_bytes,
        "image/png",
        {
            "upscaled": True,
            "method": "lanczos_2k_fallback",
            "source_width": sw,
            "source_height": sh,
            "width": dw,
            "height": dh,
        },
    )


def _frame_luma_and_sharpness(pil_img: Any) -> tuple[float, float]:
    """Compute mean luminance and edge-gradient sharpness score using pure PIL (zero extra dependencies)."""
    thumb = pil_img.convert("L")
    thumb.thumbnail((320, 320))
    luma = float(ImageStat.Stat(thumb).mean[0])
    edges = thumb.filter(ImageFilter.FIND_EDGES)
    sharpness = float(ImageStat.Stat(edges).rms[0])
    return luma, sharpness


def extract_smart_anchor_frame_png(
    video_bytes: bytes,
    *,
    mode: str = "cut_anchor",
    timestamp_sec: Optional[float] = None,
) -> tuple[Optional[bytes], float]:
    """Extract an optimal continuity anchor PNG frame from an MP4 clip.

    - If `timestamp_sec` is provided: extracts the exact nearest frame at that timestamp.
    - If `mode == "continuous_start_frame"`: extracts the final non-black frame (or final frame).
    - Otherwise (`cut_anchor`): scores frames across the final 1.2s for luminance (>= 14) and edge
      sharpness to avoid motion blur, blinks, or fade-to-black endings.
    Returns `(png_bytes, timestamp_sec)`.
    """
    try:
        decoded: list[tuple[float, Any]] = []
        with av.open(io.BytesIO(video_bytes)) as container:
            vstream = container.streams.video[0]
            fps = float(vstream.average_rate) if vstream.average_rate else 24.0
            if fps <= 0:
                fps = 24.0
            tb = float(vstream.time_base) if vstream.time_base else (1.0 / fps)

            if timestamp_sec is not None:
                target_ts = max(0.0, float(timestamp_sec))
                best_frame = None
                best_ts = 0.0
                best_diff = float("inf")
                for idx, frame in enumerate(container.decode(vstream)):
                    ts = float(frame.pts * tb) if frame.pts is not None else (idx / fps)
                    diff = abs(ts - target_ts)
                    if diff <= best_diff:
                        best_diff = diff
                        best_frame = frame.to_image()
                        best_ts = ts
                    elif ts > target_ts + 0.15 and best_frame is not None:
                        break
                if best_frame is None:
                    return None, 0.0
                return _encode_pil_png(best_frame, max_dim=2048), round(best_ts, 2)

            # Decode all frames (clips are 3-15s) keeping lightweight PIL references for tail scoring
            # To bound RAM on high-fps clips, keep every 2nd frame for body and all frames in tail
            all_frames: list[tuple[float, Any]] = []
            for idx, frame in enumerate(container.decode(vstream)):
                ts = float(frame.pts * tb) if frame.pts is not None else (idx / fps)
                all_frames.append((ts, frame.to_image()))
            decoded = all_frames

        if not decoded:
            return None, 0.0

        total_dur = decoded[-1][0]
        if mode == "continuous_start_frame":
            # Prefer the very last non-dark frame so continuous camera handoff has zero black-frame glitch
            for ts, img in reversed(decoded[-24:]):
                luma, _ = _frame_luma_and_sharpness(img)
                if luma >= 14.0:
                    return _encode_pil_png(img, max_dim=2048), round(ts, 2)
            last_ts, last_img = decoded[-1]
            return _encode_pil_png(last_img, max_dim=2048), round(last_ts, 2)

        # Smart `cut_anchor`: sample up to 12 frames across the final 1.2s
        tail_start = max(0.0, total_dur - 1.2)
        tail = [(ts, img) for ts, img in decoded if ts >= tail_start] or decoded[-8:]
        if len(tail) > 12:
            step = len(tail) / 12.0
            tail = [tail[min(len(tail) - 1, int(i * step))] for i in range(12)]

        scored_non_dark: list[tuple[float, float, Any]] = []
        best_any: tuple[float, float, Any] = (-1.0, decoded[-1][0], decoded[-1][1])
        tail_span = max(0.01, tail[-1][0] - tail[0][0])
        for ts, img in tail:
            luma, sharp = _frame_luma_and_sharpness(img)
            recency = (ts - tail[0][0]) / tail_span
            composite = sharp * (1.0 + 0.08 * recency)
            if composite > best_any[0]:
                best_any = (composite, ts, img)
            if luma >= 14.0:
                scored_non_dark.append((composite, ts, img))

        if scored_non_dark:
            scored_non_dark.sort(key=lambda item: item[0], reverse=True)
            _, chosen_ts, chosen_img = scored_non_dark[0]
            return _encode_pil_png(chosen_img, max_dim=2048), round(chosen_ts, 2)

        # If the final 1.2s faded to black, scan backward across the earlier clip for the latest bright sharp frame
        step_back = max(1, len(decoded) // 24)
        for ts, img in reversed(decoded[::step_back]):
            luma, _ = _frame_luma_and_sharpness(img)
            if luma >= 14.0:
                return _encode_pil_png(img, max_dim=2048), round(ts, 2)

        return _encode_pil_png(best_any[2], max_dim=2048), round(best_any[1], 2)
    except Exception as exc:
        logger.warning("Smart anchor frame extraction failed: %s", exc)
        return None, 0.0


def extract_clip_end_frame_png(video_bytes: bytes) -> Optional[bytes]:
    """Extract the final rendered frame of an MP4 clip as PNG bytes for cross-scene continuity."""
    try:
        last_img = None
        with av.open(io.BytesIO(video_bytes)) as container:
            vstream = container.streams.video[0]
            for frame in container.decode(vstream):
                last_img = frame
        if last_img is None:
            return None
        return _encode_pil_png(last_img.to_image(), max_dim=2048)
    except Exception as exc:
        logger.warning("Could not extract continuity end frame: %s", exc)
        return None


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
    active_rules = db.list_rules(
        project_id=project_id,
        only_enabled=True,
        owner_email=project.get("owner_email") or "",
    )

    story_scene = (
        db.get_story_scene(scene["story_scene_id"])
        if scene.get("story_scene_id")
        else None
    )
    if story_scene and story_scene.get("project_id") != project_id:
        story_scene = None

    previous_scene = None
    if int(scene.get("scene_index") or 1) > 1:
        for sc in db.list_scenes(project_id):
            if int(sc.get("scene_index") or 0) == int(scene["scene_index"]) - 1:
                previous_scene = sc
                break

    compiled = compile_scene_prompt(
        project,
        scene,
        style_asset,
        scene_assets,
        active_rules,
        previous_scene=previous_scene,
        story_scene=story_scene,
    )
    updated = db.update_scene(scene_id, compiled_prompt=compiled.compiled_prompt)
    return {
        "scene": updated,
        "compiled": compiled,
    }


def capture_shot_anchor_frame(
    project_id: str,
    target_scene_id: str,
    *,
    source_scene_id: Optional[str] = None,
    timestamp_sec: Optional[float] = None,
    auto_pick: bool = False,
    clear: bool = False,
    upscale: bool = True,
    set_as_master_plate: bool = False,
) -> dict[str, Any]:
    """Pull a sharp or exact-timestamp anchor frame from a rendered shot, upscale crisp to 2K, and bind it."""
    project = db.get_project(project_id)
    target_scene = db.get_scene(target_scene_id)
    if not project or not target_scene or target_scene["project_id"] != project_id:
        raise ValueError("Project or target shot not found.")

    if clear:
        db.update_scene(
            target_scene_id,
            anchor_frame_media_id=None,
            anchor_timestamp_sec=None,
        )
        bundle = recompile_scene(project_id, target_scene_id)
        updated = attach_scene_audio_fit(bundle["scene"])
        return {
            "scene": updated,
            "anchor_media_id": None,
            "anchor_timestamp_sec": None,
            "warnings": bundle["compiled"].warnings,
            "message": f"Cleared custom anchor frame on Shot {target_scene['scene_index']}.",
        }

    all_shots = db.list_scenes(project_id)
    if source_scene_id:
        source_scene = db.get_scene(source_scene_id)
        if not source_scene or source_scene["project_id"] != project_id:
            raise ValueError("Source shot not found in this project.")
    else:
        source_scene = next(
            (sc for sc in all_shots if int(sc.get("scene_index") or 0) == int(target_scene["scene_index"]) - 1),
            None,
        )
        if not source_scene:
            raise ValueError("No preceding shot found to capture an anchor frame from.")

    if not source_scene.get("video_media_id"):
        raise ValueError(f"Render Shot {source_scene['scene_index']} first before pulling an anchor frame.")

    storage = get_media_storage()
    vid_media = db.get_media_file(source_scene["video_media_id"])
    if not vid_media or not storage.exists(vid_media["stored_filename"]):
        raise ValueError("Rendered source video file not found in media vault.")
    video_bytes = storage.get_bytes(vid_media["stored_filename"])

    target_mode = str(target_scene.get("continuity_mode") or "cut_anchor").strip().lower()
    extract_mode = "continuous_start_frame" if target_mode == "continuous_start_frame" else "cut_anchor"
    use_ts = None if auto_pick else timestamp_sec
    png_bytes, actual_ts = extract_smart_anchor_frame_png(
        video_bytes,
        mode=extract_mode,
        timestamp_sec=use_ts,
    )
    if not png_bytes:
        raise ValueError("Could not decode an anchor frame from the source clip.")

    out_bytes = png_bytes
    out_mime = "image/png"
    with Image.open(io.BytesIO(png_bytes)) as raw_im:
        src_w, src_h = raw_im.size
    upscale_meta: dict[str, Any] = {
        "upscaled": False,
        "method": "native",
        "source_width": src_w,
        "source_height": src_h,
        "width": src_w,
        "height": src_h,
    }
    if upscale:
        style_cfg = get_normalized_style_config(project)
        vis_style = str((style_cfg.get("visual") or {}).get("prompt") or (project.get("style_guide") or {}).get("visual_style") or "")
        out_bytes, out_mime, upscale_meta = upscale_captured_frame_image(
            png_bytes,
            aspect_ratio=project.get("aspect_ratio") or "16:9",
            visual_style=vis_style,
        )

    out_ext = ".jpg" if "jpeg" in out_mime.lower() else ".png"
    stored_name = storage.put_bytes(out_bytes, out_ext, mime_type=out_mime)
    media = db.create_media_file(project_id, stored_name, out_mime, len(out_bytes))

    next_mode = target_mode if target_mode in ("cut_anchor", "continuous_start_frame") else "cut_anchor"
    db.update_scene(
        target_scene_id,
        anchor_frame_media_id=media["id"],
        anchor_timestamp_sec=actual_ts,
        continuity_mode=next_mode,
    )

    updated_ss = None
    if set_as_master_plate:
        ss_id = target_scene.get("story_scene_id") or source_scene.get("story_scene_id")
        if ss_id:
            updated_ss = db.update_story_scene(ss_id, master_plate_media_id=media["id"])
            for sh in all_shots:
                if sh.get("story_scene_id") == ss_id and sh["id"] != target_scene_id:
                    recompile_scene(project_id, sh["id"])

    bundle = recompile_scene(project_id, target_scene_id)
    prev_sc = next(
        (sc for sc in all_shots if int(sc.get("scene_index") or 0) == int(target_scene["scene_index"]) - 1),
        None,
    )
    updated = attach_scene_audio_fit(bundle["scene"], previous_scene=prev_sc)
    dim_note = (
        f" ({upscale_meta['source_width']}×{upscale_meta['source_height']} → {upscale_meta['width']}×{upscale_meta['height']} crisp 2K)"
        if upscale_meta.get("upscaled")
        else f" ({upscale_meta['width']}×{upscale_meta['height']})"
    )
    plate_note = " and locked as Scene Master Plate" if updated_ss else ""
    return {
        "scene": updated,
        "story_scene": updated_ss,
        "anchor_media_id": media["id"],
        "master_plate_media_id": media["id"] if updated_ss else None,
        "anchor_timestamp_sec": actual_ts,
        "upscale_meta": upscale_meta,
        "warnings": bundle["compiled"].warnings,
        "message": (
            f"Captured{' & upscaled' if upscale_meta.get('upscaled') else ''} frame @ {actual_ts:.1f}s{dim_note} "
            f"from Shot {source_scene['scene_index']} for Shot {target_scene['scene_index']}{plate_note}."
        ),
    }


def capture_story_scene_master_plate_from_shot(
    project_id: str,
    story_scene_id: str,
    *,
    source_scene_id: str,
    timestamp_sec: Optional[float] = None,
    auto_pick: bool = False,
    upscale: bool = True,
    also_bind_scene_id: Optional[str] = None,
) -> dict[str, Any]:
    """Capture a paused (or sharpest) frame from a rendered shot, upscale crisp to 2K, and set it as the Scene Master Plate."""
    project = db.get_project(project_id)
    story_scene = db.get_story_scene(story_scene_id)
    if not project or not story_scene or story_scene["project_id"] != project_id:
        raise ValueError("Project or Story Scene not found.")

    source_scene = db.get_scene(source_scene_id)
    if not source_scene or source_scene["project_id"] != project_id:
        raise ValueError("Source shot not found in this project.")
    if not source_scene.get("video_media_id"):
        raise ValueError(f"Render Shot {source_scene['scene_index']} first before capturing a Master Plate frame.")

    storage = get_media_storage()
    vid_media = db.get_media_file(source_scene["video_media_id"])
    if not vid_media or not storage.exists(vid_media["stored_filename"]):
        raise ValueError("Rendered source video file not found in media vault.")
    video_bytes = storage.get_bytes(vid_media["stored_filename"])

    use_ts = None if auto_pick else timestamp_sec
    png_bytes, actual_ts = extract_smart_anchor_frame_png(
        video_bytes,
        mode="cut_anchor",
        timestamp_sec=use_ts,
    )
    if not png_bytes:
        raise ValueError("Could not decode a frame from the source clip.")

    out_bytes = png_bytes
    out_mime = "image/png"
    with Image.open(io.BytesIO(png_bytes)) as raw_im:
        src_w, src_h = raw_im.size
    upscale_meta: dict[str, Any] = {
        "upscaled": False,
        "method": "native",
        "source_width": src_w,
        "source_height": src_h,
        "width": src_w,
        "height": src_h,
    }
    if upscale:
        style_cfg = get_normalized_style_config(project)
        vis_style = str((style_cfg.get("visual") or {}).get("prompt") or (project.get("style_guide") or {}).get("visual_style") or "")
        out_bytes, out_mime, upscale_meta = upscale_captured_frame_image(
            png_bytes,
            aspect_ratio=project.get("aspect_ratio") or "16:9",
            visual_style=vis_style,
        )

    out_ext = ".jpg" if "jpeg" in out_mime.lower() else ".png"
    stored_name = storage.put_bytes(out_bytes, out_ext, mime_type=out_mime)
    media = db.create_media_file(project_id, stored_name, out_mime, len(out_bytes))

    updated_ss = db.update_story_scene(story_scene_id, master_plate_media_id=media["id"])

    if also_bind_scene_id:
        bind_target = db.get_scene(also_bind_scene_id)
        if bind_target and bind_target["project_id"] == project_id:
            cur_mode = str(bind_target.get("continuity_mode") or "cut_anchor").strip().lower()
            next_mode = cur_mode if cur_mode in ("cut_anchor", "continuous_start_frame") else "cut_anchor"
            db.update_scene(
                also_bind_scene_id,
                anchor_frame_media_id=media["id"],
                anchor_timestamp_sec=actual_ts,
                continuity_mode=next_mode,
            )

    all_shots = db.list_scenes(project_id)
    for sh in all_shots:
        if sh.get("story_scene_id") == story_scene_id or sh["id"] == also_bind_scene_id:
            recompile_scene(project_id, sh["id"])

    refreshed_shots = db.list_scenes(project_id)
    enriched_shots = [
        attach_scene_audio_fit(sc, previous_scene=(refreshed_shots[i - 1] if i > 0 else None))
        for i, sc in enumerate(refreshed_shots)
    ]
    dim_note = (
        f" ({upscale_meta['source_width']}×{upscale_meta['source_height']} → {upscale_meta['width']}×{upscale_meta['height']} crisp 2K)"
        if upscale_meta.get("upscaled")
        else f" ({upscale_meta['width']}×{upscale_meta['height']})"
    )
    return {
        "story_scene": updated_ss,
        "master_plate_media_id": media["id"],
        "timestamp_sec": actual_ts,
        "upscale_meta": upscale_meta,
        "scenes": enriched_shots,
        "message": (
            f"Captured{' & upscaled' if upscale_meta.get('upscaled') else ''} frame @ {actual_ts:.1f}s{dim_note} "
            f"as Scene {story_scene['scene_number']} Master Plate."
        ),
    }


def stage_story_scene_master_plate(
    project_id: str,
    story_scene_id: str,
    *,
    blocking_notes: Optional[str] = None,
    lighting_state: Optional[str] = None,
    image_quality: Literal["pro", "fast"] = "pro",
) -> dict[str, Any]:
    """Generate a Nano Banana Pro Master Blocking Plate anchoring constant set + character spatial positions for a Scene."""
    project = db.get_project(project_id)
    story_scene = db.get_story_scene(story_scene_id)
    if not project or not story_scene or story_scene["project_id"] != project_id:
        raise ValueError("Project or Story Scene not found.")

    update_ss: dict[str, Any] = {}
    if blocking_notes is not None:
        update_ss["blocking_notes"] = blocking_notes.strip()[:1200]
    if lighting_state is not None:
        update_ss["lighting_state"] = lighting_state.strip()[:400]
    if update_ss:
        story_scene = db.update_story_scene(story_scene_id, **update_ss) or story_scene

    all_assets = {a["id"]: a for a in db.list_assets(project_id)}
    child_shots = [sc for sc in db.list_scenes(project_id) if sc.get("story_scene_id") == story_scene_id]
    loc_asset = all_assets.get(story_scene.get("location_asset_id") or "")

    # Collect unique characters & hero props appearing inside this Scene's shots
    scene_chars: list[dict[str, Any]] = []
    scene_props: list[dict[str, Any]] = []
    seen_aids: set[str] = set()
    for sh in child_shots:
        for aid in sh.get("asset_ids") or []:
            if aid in seen_aids or aid not in all_assets:
                continue
            seen_aids.add(aid)
            a = all_assets[aid]
            if a.get("kind") == "location" and not loc_asset:
                loc_asset = a
            elif a.get("kind") == "character":
                scene_chars.append(a)
            elif a.get("kind") == "prop":
                scene_props.append(a)

    storage = get_media_storage()
    aspect = project.get("aspect_ratio") or "16:9"
    effective_blocking = (story_scene.get("blocking_notes") or "").strip()
    if not effective_blocking and child_shots:
        effective_blocking = "; ".join(
            f"Shot {sh.get('shot_index_in_scene') or idx}: {(sh.get('beat_summary') or sh.get('title') or '')[:120]}"
            for idx, sh in enumerate(child_shots[:3], start=1)
        )
    effective_lighting = (story_scene.get("lighting_state") or "").strip() or (
        (project.get("style_guide") or {}).get("lighting") or "Consistent cinematic key lighting"
    )

    if get_settings().is_mock_mode:
        img_bytes = render_mock_image(
            kind="location",
            title=f"Master Plate — Scene {story_scene['scene_number']}: {story_scene['title']}",
            subtitle=effective_blocking[:120] or effective_lighting[:120],
            aspect_ratio=aspect,
            version=1,
        )
        mime = "image/png"
        ext = ".png"
    else:
        from app.services.asset_foundry import _load_step2_visual_style

        visual_cfg, style_ref_bytes = _load_step2_visual_style(project)
        ref_images: list[tuple[bytes, str]] = []
        ref_clauses: list[str] = []

        if style_ref_bytes:
            ref_images.append(style_ref_bytes)
            ref_clauses.append(f"Image {len(ref_images)}: Master Style Key (lock exact rendering medium, texture, color palette, and lens craft)")

        def _append_media_ref(mid: Optional[str], label: str) -> None:
            if not mid or len(ref_images) >= 6:
                return
            mrow = db.get_media_file(mid)
            if mrow and storage.exists(mrow["stored_filename"]):
                try:
                    raw = storage.get_bytes(mrow["stored_filename"])
                    if raw:
                        ref_images.append((raw, mrow.get("mime_type") or "image/png"))
                        ref_clauses.append(f"Image {len(ref_images)}: {label}")
                except Exception:
                    pass

        if loc_asset and loc_asset.get("media_id"):
            _append_media_ref(
                loc_asset["media_id"],
                f"Location Set '{loc_asset['name']}' (preserve exact architecture, walls, doors, furnishings, and sightlines)",
            )
        for ch in scene_chars[:3]:
            cprof = ch.get("character_profile") if isinstance(ch.get("character_profile"), dict) else {}
            ch_mid = cprof.get("full_body_media_id") or cprof.get("portrait_media_id") or ch.get("media_id")
            _append_media_ref(
                ch_mid,
                f"Character '{ch['name']}' (match exact face, hair, costume, and body proportions)",
            )
        for pr in scene_props[:1]:
            _append_media_ref(pr.get("media_id"), f"Hero Prop '{pr['name']}'")

        style_text = (visual_cfg.get("prompt") or (project.get("style_guide") or {}).get("visual_style") or "").strip()
        cast_names = ", ".join(c["name"] for c in scene_chars) or "the characters in this scene"
        set_name = loc_asset["name"] if loc_asset else story_scene["title"]
        plate_prompt = (
            f"Create ONE single wide eye-level cinematic Master Blocking Plate staging Scene {story_scene['scene_number']}: '{story_scene['title']}' "
            f"inside '{set_name}'.\n"
            + ("Reference bindings:\n- " + "\n- ".join(ref_clauses) + "\n" if ref_clauses else "")
            + f"Visual style: {style_text}\n"
            + f"Locked lighting & atmosphere: {effective_lighting}\n"
            + f"Characters staged in frame ({cast_names}) and spatial blocking layout: {sanitize_rai_visual_hazards(effective_blocking)}\n"
            + "Requirements: ONE coherent uncropped wide architectural camera angle clearly establishing where every character and hero prop stands "
            + "relative to the set walls, doorways, and key light source so subsequent close-ups and reverse angles match exact spatial geography. "
            + "ZERO split-screen, ZERO inset panels, ZERO text labels or watermarks, PG-13 safe."
        )
        img_bytes, mime = gemini_service.generate_image(
            plate_prompt,
            aspect_ratio=aspect,
            image_size="2K" if image_quality == "pro" else "1K",
            reference_images=ref_images or None,
            fast_image=(image_quality == "fast"),
        )
        ext = ".jpg" if "jpeg" in (mime or "").lower() else ".png"
        mime = "image/jpeg" if ext == ".jpg" else "image/png"

    stored_name = storage.put_bytes(img_bytes, ext, mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(img_bytes))
    updated_ss = db.update_story_scene(story_scene_id, master_plate_media_id=media["id"])

    # Recompile every child shot in this Scene so they all bind the fresh Master Blocking Plate
    for sh in child_shots:
        recompile_scene(project_id, sh["id"])

    return {
        "story_scene": updated_ss,
        "master_plate_media_id": media["id"],
        "message": f"Master Blocking Plate staged for Scene {story_scene['scene_number']}: {story_scene['title']}.",
    }


def _invalidate_stale_final_cut(project_id: str) -> None:
    """Clear an existing assembled Final Cut whenever upstream scene audio or video changes.

    Prevents Step 5 from silently replaying a stale pre-edit MP4 after re-voicing or re-rendering scenes.
    """
    project = db.get_project(project_id)
    if not project:
        return
    if project.get("final_video_media_id") or project.get("final_srt_media_id"):
        updates: dict[str, Any] = {
            "final_video_media_id": None,
            "final_srt_media_id": None,
            "stitch_report_json": "{}",
        }
        if project.get("status") == "assembled":
            updates["status"] = "scenes"
        db.update_project_fields(project_id, **updates)


class TightenedNarrationResponse(BaseModel):
    narration_text: str = Field(
        description="Tightened, vivid off-screen narration strictly within the requested word ceiling while preserving story facts and emotional cadence."
    )


class RenderErrorFixResponse(BaseModel):
    diagnosis: str = Field(
        description="Concise 1-2 sentence explanation of why the render error occurred and what was adjusted."
    )
    patched_action_prompt: str = Field(
        description=(
            "Fixed structured shot plan starting with 'SEQUENCE: ...' followed by numbered 'Shot N [a-bs]: Start frame: ... "
            "Action: ... Ends on: ...' beats that resolve the error while preserving the scene's story intent."
        )
    )
    patched_audio_prompt: str = Field(
        default="",
        description="Optional refined chronological SOUND timeline (or empty string to keep existing).",
    )
    detach_asset_names: list[str] = Field(
        default_factory=list,
        description=(
            "Optional exact names of linked reference assets that likely triggered a visual face/prominent-individual "
            "filter and should be detached from this scene's reference slots (described visually in text instead)."
        ),
    )


def attach_scene_audio_fit(
    scene: Optional[dict[str, Any]],
    *,
    previous_scene: Optional[dict[str, Any]] = None,
) -> Optional[dict[str, Any]]:
    """Attach deterministic `effective_audio_mode`, `audio_fit`, `dialogue_info`, and `continuity_info` onto a scene dict."""
    if not scene:
        return scene
    eff_mode = resolve_scene_audio_mode(scene)
    scene["effective_audio_mode"] = eff_mode
    fit_narration = (scene.get("narration_text") or "") if eff_mode == "narration" else ""
    scene["audio_fit"] = evaluate_narration_fit(
        fit_narration,
        duration_sec=int(scene.get("duration_sec") or 10),
        tts_duration_sec=scene.get("tts_duration_sec") if eff_mode == "narration" else None,
        has_video=bool(scene.get("video_media_id")),
    )
    scene["dialogue_info"] = evaluate_scene_dialogue(
        scene.get("action_prompt") or "",
        fit_narration,
    )
    scene["continuity_info"] = resolve_shot_continuity(scene, previous_scene)
    return scene


def _resolve_scene_narrator_style(project: dict[str, Any], scene: dict[str, Any]) -> str:
    """Resolve effective vocal delivery / emotion style for TTS (per-scene override > Step 2 Audio style > project default)."""
    scene_deliv = (scene.get("narration_delivery") or "").strip()
    if scene_deliv:
        return scene_deliv[:240]
    style_cfg = get_normalized_style_config(project)
    audio_prompt = ((style_cfg.get("audio") or {}).get("prompt") or "").strip()
    return (audio_prompt or project.get("narrator_style") or "Warm, clear, unhurried documentary storyteller")[:240]


def generate_scene_tts(
    project_id: str,
    scene_id: str,
    *,
    auto_fit: bool = True,
) -> dict[str, Any]:
    """Generate locked single-voice narrator WAV (honoring per-scene emotion direction) and auto-fit to <= 15s clips."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    narration = (scene.get("narration_text") or "").strip()
    if not narration:
        raise ValueError("Scene narration text is empty.")

    effective_style = _resolve_scene_narrator_style(project, scene)
    style_cfg = get_normalized_style_config(project)
    voice = ((style_cfg.get("audio") or {}).get("voice") or project.get("narrator_voice") or "Charon").strip()

    if get_settings().is_mock_mode:
        wav_bytes, duration_sec = render_mock_tts_wav(narration)
        mime = "audio/wav"
    else:
        wav_bytes, mime = gemini_service.generate_tts(
            narration,
            voice=voice,
            style=effective_style,
        )
        duration_sec = measure_wav_duration(wav_bytes)

    stored_name = get_media_storage().put_bytes(wav_bytes, ".wav", mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(wav_bytes))
    recommended_clip_sec = compute_recommended_duration(narration, tts_duration_sec=duration_sec)
    existing_dur = int(scene.get("duration_sec") or 0)
    # Only auto-size clip duration BEFORE a video is rendered so an existing video is never artificially stretched;
    # if a video already exists and the new voiceover is longer, audio_fit flags the overflow cleanly.
    target_dur = (
        existing_dur
        if scene.get("video_media_id") and existing_dur > 0
        else recommended_clip_sec
    )

    db.update_scene(
        scene_id,
        tts_media_id=media["id"],
        tts_duration_sec=duration_sec,
        duration_sec=target_dur,
    )
    _invalidate_stale_final_cut(project_id)
    recompile_scene(project_id, scene_id)
    updated_scene = attach_scene_audio_fit(db.get_scene(scene_id))
    assert updated_scene is not None
    fit = updated_scene["audio_fit"]

    # Self-healing auto-fit: if this unrendered scene's real TTS exceeded Omni's 15s max ceiling,
    # automatically condense narration calibrated to this voice's observed words/sec and re-voice cleanly!
    if auto_fit and not updated_scene.get("video_media_id") and fit.get("exceeds_max_clip"):
        tight_res = tighten_scene_narration(project_id, scene_id, revoice=True)
        tight_scene = tight_res["scene"]
        tight_fit = tight_res["audio_fit"]
        return {
            "scene": tight_scene,
            "tts_duration_sec": tight_scene.get("tts_duration_sec") or tight_fit.get("effective_audio_sec"),
            "recommended_video_sec": tight_fit.get("recommended_clip_sec") or tight_scene.get("duration_sec"),
            "audio_fit": tight_fit,
            "effective_delivery": effective_style,
            "auto_tightened": True,
            "message": (
                f"Auto-fitted narration ({tight_res['old_word_count']} -> {tight_res['new_word_count']} words, "
                f"{tight_fit['effective_audio_sec']}s -> {tight_scene['duration_sec']}s video slot)"
            ),
        }

    if fit["status"] == "overflow":
        msg = (
            f"Voiceover is {duration_sec:.1f}s — {fit['overflow_sec']:.1f}s longer than "
            f"{'rendered ' if fit['exceeds_rendered_clip'] else 'max '}{fit['effective_limit_sec']}s clip. "
            "Click 'Tighten to Fit' so it never cuts off."
        )
    else:
        msg = f"Narrator audio ready ({duration_sec:.1f}s -> {target_dur}s video slot)"
    return {
        "scene": updated_scene,
        "tts_duration_sec": duration_sec,
        "recommended_video_sec": recommended_clip_sec,
        "audio_fit": fit,
        "effective_delivery": effective_style,
        "auto_tightened": False,
        "message": msg,
    }


def tighten_scene_narration(
    project_id: str,
    scene_id: str,
    *,
    target_duration_sec: Optional[int] = None,
    revoice: bool = True,
) -> dict[str, Any]:
    """Condense an overly long scene narration so spoken audio fits comfortably inside the clip duration (<= 15s)."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    from app.services.prompt_compiler import normalize_tts_markup_tags, strip_vocal_markup_tags

    orig_text = normalize_tts_markup_tags((scene.get("narration_text") or "").strip())
    if not orig_text:
        raise ValueError("This scene has no narration text to tighten.")

    old_words = len(strip_vocal_markup_tags(orig_text).split())
    if target_duration_sec is not None:
        clip_cap = max(3, min(MAX_CLIP_DURATION_SEC, int(target_duration_sec)))
    elif scene.get("video_media_id") and int(scene.get("duration_sec") or 0) > 0:
        clip_cap = max(3, min(MAX_CLIP_DURATION_SEC, int(scene["duration_sec"])))
    else:
        clip_cap = MAX_CLIP_DURATION_SEC

    # Leave generous lead-in (0.25s) + closing breath (~1.25s) so expressive TTS never overflows.
    # When real measured TTS duration exists, calibrate directly from this scene's observed words/sec!
    safe_spoken_sec = max(2.2, clip_cap - 1.5)
    measured_tts = float(scene.get("tts_duration_sec") or 0.0)
    if measured_tts > 1.0 and old_words >= 4:
        observed_wps = max(1.2, min(2.4, old_words / measured_tts))
        max_words = max(5, min(20, int(safe_spoken_sec * observed_wps * 0.92)))
    else:
        max_words = max(5, min(20, int(safe_spoken_sec * 1.65)))
    if old_words > max_words:
        target_words = max_words
    else:
        # Even if word count looked borderline, slow expressive TTS ran long — trim by ~24%
        target_words = max(5, int(round(old_words * 0.76)))

    if get_settings().is_mock_mode:
        words = strip_vocal_markup_tags(orig_text).split()
        tightened = " ".join(words[:target_words]).rstrip(",;:-")
        if tightened and tightened[-1] not in ".!?":
            tightened += "."
    else:
        delivery_hint = _resolve_scene_narrator_style(project, scene)
        prompt = f"""You are a film script editor tightening an off-screen narrator voiceover line so it fits comfortably inside a {clip_cap}-second video clip without rushing or getting clipped.

Film Title: {project.get('title', 'Untitled Film')}
Scene {scene.get('scene_index', 1)}: {scene.get('title', '')}
Visual Beat: {scene.get('beat_summary', '')}
Narrator Vocal Delivery / Emotion: {delivery_hint}
Original Narration ({old_words} spoken words, currently too long for a {clip_cap}s clip):
"{orig_text}"

STRICT RULES:
1. Rewrite into AT MOST {target_words} crisp, emotionally spoken words (aim for {max(5, target_words - 3)}–{target_words} spoken words, excluding inline tags).
2. Write for the ear & lungs (short breath units, contractions, ellipses `...`, em-dashes `—`, and at most 1–2 verified angle-bracket vocal cues like `<short pause>`, `<breath>`, or `<sigh>`) — NEVER use square brackets `[...]` or speaker prefixes.
3. Preserve the core story meaning, subtext, and emotional cadence — do NOT revert to flat textbook prose or truncate mid-thought."""
        res = gemini_service.generate_structured(
            prompt,
            TightenedNarrationResponse,
            model=MODEL_PLANNER,
            fast=True,
            thinking_level="MINIMAL",
        )
        tightened = normalize_tts_markup_tags((res.narration_text or "").strip().strip('"').strip())
        # Safety word cap if the model slightly overshot
        t_spoken = strip_vocal_markup_tags(tightened).split()
        if len(t_spoken) > target_words + 2:
            tightened = " ".join(t_spoken[:target_words]).rstrip(",;:-")
            if tightened and tightened[-1] not in ".!?":
                tightened += "."

    new_words = len(strip_vocal_markup_tags(tightened).split())
    db.update_scene(
        scene_id,
        narration_text=tightened,
        tts_media_id=None,
        tts_duration_sec=None,
    )
    _invalidate_stale_final_cut(project_id)

    if revoice:
        tts_res = generate_scene_tts(project_id, scene_id, auto_fit=False)
        updated_scene = tts_res["scene"]
        fit = tts_res["audio_fit"]
        # Safety pass: if slow expressive TTS still slightly exceeds max clip cap, tighten once more cleanly
        if fit.get("exceeds_max_clip") and not get_settings().is_mock_mode:
            shorter_words = max(5, int(round(new_words * 0.72)))
            retry_prompt = f"""Condense this off-screen narration into AT MOST {shorter_words} crisp spoken words (target {max(5, shorter_words - 2)}–{shorter_words} words) so an unhurried narrator reads it in under 12 seconds.
Keep the exact meaning and emotional impact; zero stage directions or brackets.
Current text ({fit['effective_audio_sec']}s): "{tightened}" """
            res2 = gemini_service.generate_structured(
                retry_prompt,
                TightenedNarrationResponse,
                model=MODEL_PLANNER,
                fast=True,
                thinking_level="MINIMAL",
            )
            t2 = (res2.narration_text or "").strip().strip('"').strip()
            if t2 and len(t2.split()) < new_words:
                tightened = t2
                new_words = len(tightened.split())
                db.update_scene(scene_id, narration_text=tightened, tts_media_id=None, tts_duration_sec=None)
                tts_res = generate_scene_tts(project_id, scene_id, auto_fit=False)
                updated_scene = tts_res["scene"]
                fit = tts_res["audio_fit"]
    else:
        recompile_scene(project_id, scene_id)
        updated_scene = attach_scene_audio_fit(db.get_scene(scene_id))
        assert updated_scene is not None
        fit = updated_scene["audio_fit"]

    return {
        "scene": updated_scene,
        "old_word_count": old_words,
        "new_word_count": new_words,
        "audio_fit": fit,
        "message": (
            f"Tightened narration ({old_words} -> {new_words} words, "
            f"{fit['effective_audio_sec']}s for {updated_scene['duration_sec']}s clip)"
        ),
    }


def fix_scene_from_render_error(
    project_id: str,
    scene_id: str,
    *,
    error_message: str = "",
) -> dict[str, Any]:
    """Diagnose a video generation error (e.g., prominent-individual false positive or prompt issue), patch the scene prompt/refs, and recompile."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    clean_err = (error_message or "").strip()
    if not clean_err:
        for job in db.list_jobs(project_id, limit=25):
            if (
                job.get("job_type") == "scene_video"
                and job.get("target_id") == scene_id
                and job.get("status") == "failed"
                and (job.get("error_public") or "").strip()
            ):
                clean_err = str(job["error_public"]).strip()
                break
    if not clean_err:
        clean_err = "Video render failed — simplify shot prompt and ensure all characters are described as original stylized fictional figures."

    all_assets = {a["id"]: a for a in db.list_assets(project_id)}
    linked_assets = [all_assets[aid] for aid in (scene.get("asset_ids") or []) if aid in all_assets]

    # Identify assets that have ALREADY succeeded in other rendered scenes vs. assets unique to this failed scene
    succeeded_asset_ids: set[str] = set()
    for other in db.list_scenes(project_id):
        if other["id"] != scene_id and other.get("video_media_id"):
            succeeded_asset_ids.update(other.get("asset_ids") or [])

    unique_unverified_chars = [
        a for a in linked_assets if a.get("kind") == "character" and a["id"] not in succeeded_asset_ids
    ]

    is_prominent_err = any(
        tok in clean_err.lower()
        for tok in ("prominent individual", "prohibited_content", "celebrity", "responsible ai", "public figure")
    )

    if get_settings().is_mock_mode:
        dur = int(scene.get("duration_sec") or 10)
        mid = max(3, dur // 2)
        detached_names = [a["name"] for a in unique_unverified_chars] if is_prominent_err else []
        patched_action = (
            f"SEQUENCE: {dur}s single continuous stylized storybook shot inside the set; architecture stays rigidly anchored while light and motion unfold cleanly.\n"
            f"Shot 1 [0-{mid}s]: Start frame: Medium wide locked-off shot establishing the stylized illustrated characters and glowing focal prop cleanly.\n"
            f"Action: Gentle dramatic lighting swell and clear physical movement resolving the beat safely with original non-photorealistic storybook figures.\n"
            f"Ends on: Calm, unbroken visual hold on the protagonist.\n"
            f"Shot 2 [{mid}-{dur}s]: Start frame: Smooth settling beat as warm light dims softly.\n"
            f"Action: Protagonist exhales steadily and holds the glowing focal artifact with quiet resolve.\n"
            f"Ends on: Clean closing composition."
        )
        diagnosis = (
            f"Adjusted prompt to emphasize original stylized fantasy figures and detached unverified face reference(s): {', '.join(detached_names)}."
            if detached_names
            else "Simplified shot prompt and enforced clean stylized storybook framing to resolve the render error."
        )
        patched_audio = ""
    else:
        asset_summary = "\n".join(
            f"- {a['name']} ({a['kind']}, {'ALREADY SUCCEEDED in other rendered scenes' if a['id'] in succeeded_asset_ids else 'UNVERIFIED / FAILED'}): {a.get('description', '')[:160]}"
            for a in linked_assets
        )
        rai_skill = get_rai_safety_skill_text()
        dur = int(scene.get("duration_sec") or 10)
        prompt = f"""You are a senior AI Video Director fixing a failed Gemini Omni 1.2 Flash video render based on the exact API error returned.

API Error:
{clean_err}

Scene {scene.get('scene_index', 1)}: {scene.get('title', '')} (Duration: {dur}s)
Beat Summary: {scene.get('beat_summary', '')}
Current Action Prompt:
{scene.get('action_prompt', '')}

Current Audio Prompt:
{scene.get('audio_prompt', '')}

Linked Reference Assets:
{asset_summary or '(none)'}

StoryCraft Responsible AI & Rejection-Prevention Skill (apply strictly):
{rai_skill[:2200]}

CRITICAL DIAGNOSTIC RULES:
1. If the error mentions "prominent individuals" or "prohibited_content":
   - Vertex AI's visual classifier checks attached character reference portraits AND prompt text for resemblance to real actors, politicians, or public figures, as well as blood/injury/violence or photorealistic minors.
   - Check ALL linked character assets marked 'UNVERIFIED / FAILED' — if photorealistic human portrait reference images are attached and likely tripping the prominent-individual face detector (such as live-action superhero faces, dark-suit portraits sharing surnames with public figures, or spectral/villain faces), include their EXACT names in `detach_asset_names` so we detach those portrait images from this clip and depict the characters visually via original stylized/graphic-novel/illustrated appearance, costume, silhouette, and lighting cues in `patched_action_prompt`.
   - Remove any blood, dried blood, fresh bruises, open wounds, celebrity likenesses, or graphic violence from `patched_action_prompt`, substituting PG-13 soot smudges, scuffed armor, rainwater, and tense posture.
   - Preserve any spoken character dialogue lines verbatim so lip-sync stays intact!
2. Always format `patched_action_prompt` cleanly across MULTIPLE LINES:
   Line 1: `SEQUENCE: ...`
   Line 2+: `Shot 1 [0-Xs]: Start frame: ... Action: ... Ends on: ...` (and optional `Shot 2 [X-{dur}s]: ...`)
   Keep total timecodes aligned with `{dur}s` and preserve rigid world-lock and clear visual storytelling."""

        res = gemini_service.generate_structured(
            prompt,
            RenderErrorFixResponse,
            model=MODEL_PLANNER,
            fast=True,
            thinking_level="LOW",
        )
        diagnosis = (res.diagnosis or "").strip() or "Updated scene prompt based on render error."
        patched_action = sanitize_rai_visual_hazards((res.patched_action_prompt or "").strip() or (scene.get("action_prompt") or ""))
        patched_audio = (res.patched_audio_prompt or "").strip()
        detached_names = [n.strip() for n in (res.detach_asset_names or []) if n and n.strip()]

    # Deterministic safety net: if Vertex AI reported prominent_individuals/prohibited_content and the LLM
    # forgot to detach any unverified character face references, detach them automatically so retry succeeds.
    if is_prominent_err and not detached_names and unique_unverified_chars:
        detached_names = [a["name"] for a in unique_unverified_chars]

    # Detach any diagnosed problematic reference assets (case-insensitive exact match)
    detach_lower = {n.lower() for n in detached_names}
    kept_ids: list[str] = []
    actually_detached: list[str] = []
    for aid in scene.get("asset_ids") or []:
        asset = all_assets.get(aid)
        if asset and asset["name"].strip().lower() in detach_lower:
            actually_detached.append(asset["name"])
        else:
            kept_ids.append(aid)

    update_kwargs: dict[str, Any] = {
        "action_prompt": patched_action,
        "asset_ids_json": json.dumps(kept_ids),
        "qa_notes": f"Auto-fixed render error: {diagnosis[:300]}",
        "status": "draft",
    }
    if patched_audio:
        update_kwargs["audio_prompt"] = patched_audio

    db.update_scene(scene_id, **update_kwargs)
    _invalidate_stale_final_cut(project_id)
    bundle = recompile_scene(project_id, scene_id)
    updated_scene = attach_scene_audio_fit(bundle["scene"])

    detach_suffix = f" (detached ref: {', '.join(actually_detached)})" if actually_detached else ""
    return {
        "scene": updated_scene,
        "diagnosis": diagnosis,
        "detached_assets": actually_detached,
        "warnings": bundle["compiled"].warnings,
        "message": f"Fixed Scene {scene['scene_index']} prompt{detach_suffix} — ready to render.",
    }


def _is_rai_rejection_error(exc: Exception) -> bool:
    low = str(exc or "").lower()
    return any(
        tok in low
        for tok in ("prohibited_content", "prominent individual", "responsible ai", "celebrity", "public figure")
    )


def generate_scene_music(
    project_id: str,
    scene_id: str,
    *,
    prompt: Optional[str] = None,
    instrumental: bool = True,
    model_tier: Literal["pro", "clip"] = "pro",
    use_scene_visual_ref: bool = True,
) -> dict[str, Any]:
    """Generate a custom per-scene Lyria 3 music cue stored as a separate audio stem."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    style_cfg = get_normalized_style_config(project)
    film_score_prompt = ((style_cfg.get("music") or {}).get("prompt") or "").strip()
    clean_prompt = (prompt or "").strip() or (scene.get("music_prompt") or "").strip()
    if not clean_prompt:
        beat = (scene.get("beat_summary") or scene.get("title") or "").strip()
        if film_score_prompt:
            clean_prompt = f"{film_score_prompt} — tailored scene cue for '{scene.get('title', '')}': {beat}"[:1100]
        else:
            clean_prompt = (
                f"Cinematic instrumental scene cue for '{scene.get('title', '')}': {beat}. "
                "Expressive strings, subtle percussion, clean dynamic arc."
            )[:1100]

    dur_hint = max(15, min(90, int(scene.get("duration_sec") or 10) + 6))
    storage = get_media_storage()
    lyrics_text = ""

    if get_settings().is_mock_mode:
        audio_bytes, duration_sec, lyrics_text = render_mock_music_wav(clean_prompt, duration_sec=float(dur_hint))
        mime = "audio/wav"
        ext = ".wav"
    else:
        ref_image: Optional[tuple[bytes, str]] = None
        if use_scene_visual_ref:
            candidate_mids: list[str] = []
            if scene.get("continuity_frame_media_id"):
                candidate_mids.append(str(scene["continuity_frame_media_id"]))
            all_assets = {a["id"]: a for a in db.list_assets(project_id)}
            for aid in scene.get("asset_ids") or []:
                asset = all_assets.get(aid)
                if asset and asset.get("kind") == "location" and asset.get("media_id"):
                    candidate_mids.append(str(asset["media_id"]))
            vis_kf = (style_cfg.get("visual") or {}).get("keyframe_media_id")
            if vis_kf:
                candidate_mids.append(str(vis_kf))
            for mid in candidate_mids:
                m_row = db.get_media_file(mid)
                if m_row and storage.exists(m_row["stored_filename"]):
                    try:
                        img_bytes = storage.get_bytes(m_row["stored_filename"])
                        if img_bytes:
                            ref_image = (img_bytes, m_row.get("mime_type") or "image/png")
                            break
                    except Exception:
                        continue

        audio_bytes, mime, lyrics_text = gemini_service.generate_music(
            clean_prompt,
            model_tier=model_tier,
            instrumental=instrumental,
            reference_image=ref_image,
            duration_hint_sec=dur_hint,
        )
        low_mime = (mime or "").lower()
        ext = ".wav" if "wav" in low_mime else ".mp3"
        mime = "audio/wav" if ext == ".wav" else "audio/mpeg"
        duration_sec = measure_audio_bytes_duration(audio_bytes)

    stored_name = storage.put_bytes(audio_bytes, ext, mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(audio_bytes))

    db.update_scene(
        scene_id,
        music_source="scene_cue",
        music_prompt=clean_prompt,
        music_media_id=media["id"],
        music_duration_sec=duration_sec,
    )
    _invalidate_stale_final_cut(project_id)
    recompile_scene(project_id, scene_id)
    updated_scene = attach_scene_audio_fit(db.get_scene(scene_id))
    assert updated_scene is not None

    return {
        "scene": updated_scene,
        "music_media_id": media["id"],
        "music_duration_sec": duration_sec,
        "lyrics_or_structure": lyrics_text,
        "message": f"Scene {scene['scene_index']} Lyria cue ready ({duration_sec:.1f}s)",
    }


def upload_scene_music(
    project_id: str,
    scene_id: str,
    raw_bytes: bytes,
    filename: str,
) -> dict[str, Any]:
    """Validate, re-encode, and attach a custom uploaded music cue to a scene without re-rendering video."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    stored_name, mime, size_bytes, duration_sec = validate_and_store_music_upload(raw_bytes, filename)
    media = db.create_media_file(project_id, stored_name, mime, size_bytes)
    db.update_scene(
        scene_id,
        music_source="scene_cue",
        music_media_id=media["id"],
        music_duration_sec=duration_sec,
    )
    _invalidate_stale_final_cut(project_id)
    recompile_scene(project_id, scene_id)
    updated_scene = attach_scene_audio_fit(db.get_scene(scene_id))
    assert updated_scene is not None

    return {
        "scene": updated_scene,
        "music_media_id": media["id"],
        "music_duration_sec": duration_sec,
        "message": f"Uploaded custom cue for Scene {scene['scene_index']} ({duration_sec:.1f}s)",
    }


def generate_scene_video(project_id: str, scene_id: str) -> dict[str, Any]:
    """Compile scene prompt with active Failure Rules and generate R2V clip via Gemini Omni 1.2 Flash."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    style_cfg = get_normalized_style_config(project)
    narration_mode = ((style_cfg.get("audio") or {}).get("narration_mode") or "separate_tts").strip()
    narration = (scene.get("narration_text") or "").strip()
    eff_mode = resolve_scene_audio_mode(scene)

    # Audio-first sizing in Separate Studio TTS mode: only voice narrator when this scene is in narration mode!
    # Music + Action, Ambient Only, and On-Screen Character Dialogue scenes skip TTS cleanly.
    if eff_mode == "narration" and narration and narration_mode == "separate_tts":
        if not scene.get("tts_media_id"):
            generate_scene_tts(project_id, scene_id, auto_fit=True)
            scene = db.get_scene(scene_id)
            assert scene is not None
            narration = (scene.get("narration_text") or "").strip()
        fit = evaluate_narration_fit(
            narration,
            duration_sec=int(scene.get("duration_sec") or 10),
            tts_duration_sec=scene.get("tts_duration_sec"),
            has_video=False,
        )
        if fit["exceeds_max_clip"]:
            logger.info(
                "Auto-fitting Scene %s narration (%ss > %ss cap) before video render.",
                scene.get("scene_index"),
                fit["effective_audio_sec"],
                MAX_CLIP_DURATION_SEC,
            )
            tighten_scene_narration(project_id, scene_id, revoice=True)
            scene = db.get_scene(scene_id)
            assert scene is not None
            narration = (scene.get("narration_text") or "").strip()
            fit = evaluate_narration_fit(
                narration,
                duration_sec=int(scene.get("duration_sec") or 10),
                tts_duration_sec=scene.get("tts_duration_sec"),
                has_video=False,
            )
        if fit["recommended_clip_sec"] != int(scene.get("duration_sec") or 0):
            db.update_scene(scene_id, duration_sec=fit["recommended_clip_sec"])
            scene = db.get_scene(scene_id)
            assert scene is not None
    elif eff_mode == "narration" and narration and narration_mode == "native_omni":
        fit = evaluate_narration_fit(
            narration,
            duration_sec=int(scene.get("duration_sec") or 10),
            tts_duration_sec=None,
            has_video=False,
        )
        if fit["exceeds_max_clip"]:
            tighten_scene_narration(project_id, scene_id, revoice=False)
            scene = db.get_scene(scene_id)
            assert scene is not None
            narration = (scene.get("narration_text") or "").strip()
            fit = evaluate_narration_fit(
                narration,
                duration_sec=int(scene.get("duration_sec") or 10),
                tts_duration_sec=None,
                has_video=False,
            )
        if fit["recommended_clip_sec"] != int(scene.get("duration_sec") or 0):
            db.update_scene(scene_id, duration_sec=fit["recommended_clip_sec"])
            scene = db.get_scene(scene_id)
            assert scene is not None
    else:
        # Dialogue, Music + Action, Ambient Only, or empty narration: clear leftover TTS so it never overlaps!
        clear_fields: dict[str, Any] = {}
        if scene.get("tts_media_id") or scene.get("tts_duration_sec"):
            clear_fields["tts_media_id"] = None
            clear_fields["tts_duration_sec"] = None
        if eff_mode == "dialogue":
            dial_dur = compute_recommended_duration("", action_prompt=scene.get("action_prompt") or "")
            if dial_dur > int(scene.get("duration_sec") or 0):
                clear_fields["duration_sec"] = dial_dur
        if clear_fields:
            db.update_scene(scene_id, **clear_fields)
            scene = db.get_scene(scene_id)
            assert scene is not None

    bundle = recompile_scene(project_id, scene_id)
    compiled = bundle["compiled"]
    scene = bundle["scene"]

    db.update_scene(scene_id, status="generating")

    auto_healed_note = ""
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
            if not ref_media_ids and not ref_video_ids and not (project.get("style_guide") or {}).get("visual_style"):
                raise ValueError(
                    "Set up your Visual & Temporal Style in Step 2 (or generate assets in Step 3) before rendering scenes."
                )
            try:
                video_bytes, interaction_id = gemini_service.generate_scene_video(
                    compiled_prompt=compiled.compiled_prompt,
                    reference_media_ids=ref_media_ids,
                    reference_video_media_ids=ref_video_ids,
                    aspect_ratio=project.get("aspect_ratio") or "16:9",
                    duration_sec=int(scene.get("duration_sec") or 10),
                    resolution=project.get("resolution") or "720p",
                )
            except Exception as first_exc:
                if not _is_rai_rejection_error(first_exc):
                    raise
                logger.warning(
                    "Scene %s hit Responsible AI rejection (%s); auto-applying rai-safe-prompt-craft repair and retrying once.",
                    scene.get("scene_index"),
                    type(first_exc).__name__,
                )
                heal_res = fix_scene_from_render_error(project_id, scene_id, error_message=str(first_exc))
                db.update_scene(scene_id, status="generating")
                bundle = recompile_scene(project_id, scene_id)
                compiled = bundle["compiled"]
                scene = bundle["scene"]
                detached_list = heal_res.get("detached_assets") or []
                auto_healed_note = (
                    f" (auto-resolved RAI block; detached {', '.join(detached_list)})"
                    if detached_list
                    else " (auto-resolved RAI block)"
                )
                video_bytes, interaction_id = gemini_service.generate_scene_video(
                    compiled_prompt=compiled.compiled_prompt,
                    reference_media_ids=compiled.ordered_media_ids[:MAX_OMNI_REFERENCE_IMAGES],
                    reference_video_media_ids=compiled.ordered_video_media_ids,
                    aspect_ratio=project.get("aspect_ratio") or "16:9",
                    duration_sec=int(scene.get("duration_sec") or 10),
                    resolution=project.get("resolution") or "720p",
                )
            mime = "video/mp4"
            ext = ".mp4"

        storage = get_media_storage()
        stored_name = storage.put_bytes(video_bytes, ext, mime_type=mime)
        media = db.create_media_file(project_id, stored_name, mime, len(video_bytes))

        # Capture smart sharpness-scored anchor frame from the final 1.2s for within-scene continuity & offline clip QA
        all_project_shots = db.list_scenes(project_id)
        next_same_scene_shot = next(
            (
                sc
                for sc in all_project_shots
                if int(sc.get("scene_index") or 0) == int(scene["scene_index"]) + 1
                and scene.get("story_scene_id")
                and sc.get("story_scene_id") == scene.get("story_scene_id")
            ),
            None,
        )
        extract_mode = (
            "continuous_start_frame"
            if next_same_scene_shot and str(next_same_scene_shot.get("continuity_mode") or "") == "continuous_start_frame"
            else "cut_anchor"
        )
        end_frame_media_id = None
        end_png, _anchor_ts = extract_smart_anchor_frame_png(video_bytes, mode=extract_mode)
        if not end_png:
            end_png = extract_clip_end_frame_png(video_bytes)
        if end_png:
            # Keep auto-chained anchor frames sharp at >=1920px long edge via fast local Lanczos+UnsharpMask
            try:
                with Image.open(io.BytesIO(end_png)) as ef_im:
                    if max(ef_im.size) < 1600:
                        end_png, _, _ = _lanczos_crisp_upscale_png(end_png, min_long_edge=1920)
            except Exception:
                pass
            ef_name = storage.put_bytes(end_png, ".png", mime_type="image/png")
            ef_media = db.create_media_file(project_id, ef_name, "image/png", len(end_png))
            end_frame_media_id = ef_media["id"]

        updated = db.update_scene(
            scene_id,
            video_media_id=media["id"],
            omni_interaction_id=interaction_id,
            continuity_frame_media_id=end_frame_media_id,
            qa_report_json="{}",
            status="review",
        )
        # Recompile the next shot inside the SAME Story Scene so it immediately binds this fresh anchor frame!
        if next_same_scene_shot:
            try:
                recompile_scene(project_id, next_same_scene_shot["id"])
            except Exception as exc:
                logger.warning(
                    "Could not recompile next within-scene shot %s after rendering shot %s: %s",
                    next_same_scene_shot.get("scene_index"),
                    scene.get("scene_index"),
                    exc,
                )
        _invalidate_stale_final_cut(project_id)
        return {
            "scene": updated,
            "warnings": compiled.warnings,
            "auto_healed_rai": bool(auto_healed_note),
            "message": f"Scene {scene['scene_index']} rendered ({scene['duration_sec']}s){auto_healed_note} — ready for review",
        }
    except Exception:
        db.update_scene(scene_id, status="failed")
        raise


def run_scene_video_qa(project_id: str, scene_id: str) -> dict[str, Any]:
    """Run offline axis-by-axis QA on sampled frames from a rendered scene clip and record observed end state."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")
    if not scene.get("video_media_id"):
        raise ValueError("Render this scene clip before running Clip QA.")

    storage = get_media_storage()
    vid_media = db.get_media_file(scene["video_media_id"])
    if not vid_media or not storage.exists(vid_media["stored_filename"]):
        raise ValueError("Rendered scene video file not found.")
    video_bytes = storage.get_bytes(vid_media["stored_filename"])

    # Ensure continuity end frame exists
    end_frame_media_id = scene.get("continuity_frame_media_id")
    if not end_frame_media_id:
        end_png = extract_clip_end_frame_png(video_bytes)
        if end_png:
            ef_name = storage.put_bytes(end_png, ".png", mime_type="image/png")
            ef_media = db.create_media_file(project_id, ef_name, "image/png", len(end_png))
            end_frame_media_id = ef_media["id"]

    if get_settings().is_mock_mode:
        report = SceneVideoQAReport(
            status="pass",
            identity_status="pass",
            style_status="pass",
            physics_status="pass",
            staging_status="pass",
            summary=f"Scene {scene['scene_index']} passed Identity, Style, Physics, and Staging audits.",
            issues=[],
            observed_end_state=f"Scene {scene['scene_index']} concludes cleanly on '{scene['title']}' with grounded subjects and steady Step 2 lighting.",
            fix_block="none",
            suggested_fix="",
        ).model_dump()
    else:
        frames = extract_video_sample_frames(video_bytes, max_frames=4)
        if not frames:
            raise ValueError("Could not decode frames from the rendered clip for QA.")
        imgs: list[tuple[bytes, str]] = []
        from app.services.asset_foundry import _load_step2_visual_style

        _, style_ref_bytes = _load_step2_visual_style(project)
        if style_ref_bytes:
            imgs.append(style_ref_bytes)
        imgs.extend(frames)

        qa_skill = get_video_qa_skill_text()
        prompt = f"""You are StoryCraft's Post-Render Video QA Inspector auditing sampled frames from a rendered Gemini Omni 1.2 Flash scene clip.
{"Image 1 is the locked Step 2 Visual Style reference; the remaining images are sequential frames sampled across the rendered clip (ending with the final frame)." if style_ref_bytes else "The attached images are sequential frames sampled across the rendered clip (ending with the final frame)."}

{qa_skill}

Scene {scene['scene_index']}: {scene['title']} ({scene['duration_sec']}s)
Intended beat summary: {scene.get('beat_summary', '')}
Compiled video prompt:
{scene.get('compiled_prompt', '')[:2200]}

Audit strictly by axis (`identity_status`, `style_status`, `physics_status`, `staging_status`), diagnose any failure to one block (`references`, `sequence`, `each_shot`, `sound`), and write `observed_end_state` describing the ACTUAL rendered final frame so Scene {int(scene['scene_index']) + 1} maintains continuity."""

        res = gemini_service.generate_structured(
            prompt,
            SceneVideoQAReport,
            model=MODEL_VISION_QA,
            images=imgs,
            fast=True,
            thinking_level="LOW",
        )
        report = res.model_dump()

    updated = db.update_scene(
        scene_id,
        qa_report_json=json.dumps(report),
        continuity_frame_media_id=end_frame_media_id,
    )
    # Recompile the next scene so it inherits observed_end_state automatically
    for sc in db.list_scenes(project_id):
        if int(sc.get("scene_index") or 0) == int(scene["scene_index"]) + 1:
            recompile_scene(project_id, sc["id"])
            break
    return {
        "scene": updated,
        "qa_report": report,
    }


def _map_continuity_category_to_rule_category(cat: str) -> str:
    low = (cat or "").strip().lower()
    if low == "wardrobe":
        return "character"
    if low == "prop":
        return "prop"
    if low in ("lighting", "spatial", "style"):
        return "composition"
    if low == "audio":
        return "audio"
    return "action"


def _create_project_rule_if_new(
    project_id: str,
    *,
    category: str,
    symptom: str,
    instruction: str,
) -> Optional[dict[str, Any]]:
    """Save a project-scoped guardrail rule unless an equivalent project rule already exists."""
    clean_symptom = re.sub(r"\s+", " ", (symptom or "")).strip()[:240]
    clean_instruction = re.sub(r"\s+", " ", (instruction or "")).strip()[:1000]
    if len(clean_symptom) < 3 or len(clean_instruction) < 8:
        return None
    valid_cat = category if category in ("character", "prop", "action", "composition", "audio", "text") else "composition"
    existing = [r for r in db.list_rules(project_id=project_id) if r.get("scope") == "project"]
    sym_low = clean_symptom.lower()
    inst_low = clean_instruction.lower()
    for r in existing:
        if (r.get("symptom") or "").strip().lower() == sym_low or (r.get("rule_instruction") or "").strip().lower() == inst_low:
            return None
    owner_email = (db.get_project(project_id) or {}).get("owner_email") or ""
    return db.create_rule(
        category=valid_cat,
        symptom=clean_symptom,
        rule_instruction=clean_instruction,
        scope="project",
        project_id=project_id,
        owner_email=owner_email,
    )


def _build_character_direction_context(project_id: str, scene: dict[str, Any]) -> str:
    scene_asset_ids = set(scene.get("asset_ids") or [])
    char_acting_lines: list[str] = []
    char_voice_lines: list[str] = []
    for a in db.list_assets(project_id):
        if a.get("kind") == "character" and (not scene_asset_ids or a["id"] in scene_asset_ids):
            cprof = a.get("character_profile") if isinstance(a.get("character_profile"), dict) else {}
            acting = str(cprof.get("acting_style") or "").strip()
            if acting:
                char_acting_lines.append(f"- {a['name']}: {acting}")
            vperf = str(cprof.get("performance_style") or "").strip()
            vbase = str(cprof.get("base_voice") or "").strip()
            char_voice_lines.append(f"- {a['name']}: {vperf or vbase or 'natural studio voice'}")
    parts: list[str] = []
    if char_acting_lines:
        parts.append("Linked character acting styles (preserve physical characterization):\n" + "\n".join(char_acting_lines))
    if char_voice_lines:
        parts.append("Linked character voice profiles (preserve any spoken dialogue verbatim in natural language, never `@` tags):\n" + "\n".join(char_voice_lines))
    return ("\n\n" + "\n\n".join(parts)) if parts else ""


def _ensure_scene_end_frame_bytes(project_id: str, scene: dict[str, Any]) -> Optional[tuple[bytes, str]]:
    """Load (or extract and store) a rendered scene's final PNG frame for visual continuity inspection."""
    storage = get_media_storage()
    if scene.get("continuity_frame_media_id"):
        ef = db.get_media_file(scene["continuity_frame_media_id"])
        if ef:
            try:
                return (storage.get_bytes(ef["stored_filename"]), ef.get("mime_type") or "image/png")
            except FileNotFoundError:
                pass
    if scene.get("video_media_id"):
        vm = db.get_media_file(scene["video_media_id"])
        if vm and storage.exists(vm["stored_filename"]):
            try:
                end_png = extract_clip_end_frame_png(storage.get_bytes(vm["stored_filename"]))
                if end_png:
                    ef_name = storage.put_bytes(end_png, ".png", mime_type="image/png")
                    ef_media = db.create_media_file(project_id, ef_name, "image/png", len(end_png))
                    db.update_scene(scene["id"], continuity_frame_media_id=ef_media["id"])
                    return (end_png, "image/png")
            except Exception as exc:
                logger.warning("Could not load/extract end frame for scene %s: %s", scene.get("scene_index"), exc)
    return None


def _load_scene_start_frame_bytes(scene: dict[str, Any]) -> Optional[tuple[bytes, str]]:
    """Decode the opening frame of a rendered scene clip as PNG bytes for junction comparison."""
    if not scene.get("video_media_id"):
        return None
    storage = get_media_storage()
    vm = db.get_media_file(scene["video_media_id"])
    if not vm or not storage.exists(vm["stored_filename"]):
        return None
    try:
        start_png = extract_clip_start_frame_png(storage.get_bytes(vm["stored_filename"]))
        if start_png:
            return (start_png, "image/png")
    except Exception as exc:
        logger.warning("Could not extract start frame for scene %s: %s", scene.get("scene_index"), exc)
    return None


def _backfill_scene_observed_end_state(project_id: str, from_scene: dict[str, Any], observed_end_state: str, to_scene: Optional[dict[str, Any]] = None) -> None:
    """Persist an observed end state onto from_scene's QA report if missing, and refresh to_scene's compiled handoff."""
    clean_obs = re.sub(r"\s+", " ", (observed_end_state or "")).strip()[:400]
    if not clean_obs:
        return
    qa = dict(from_scene.get("qa_report") or {})
    if (qa.get("observed_end_state") or "").strip():
        return
    qa["observed_end_state"] = clean_obs
    db.update_scene(from_scene["id"], qa_report_json=json.dumps(qa))
    if to_scene:
        try:
            recompile_scene(project_id, to_scene["id"])
        except Exception as exc:
            logger.warning("Failed recompiling next scene %s after continuity end-state backfill: %s", to_scene.get("scene_index"), exc)


def run_project_continuity_audit(project_id: str) -> dict[str, Any]:
    """Pre-assembly continuity audit checking Scene N's rendered end frame against Scene N+1's opening frame, persisted on the project."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    rendered = sorted(
        [s for s in db.list_scenes(project_id) if s.get("video_media_id")],
        key=lambda s: int(s.get("scene_index") or 0),
    )
    if len(rendered) < 2:
        report = ContinuityAuditResponse(
            overall_status="pass",
            summary="Need at least 2 rendered scenes to audit cross-scene junctions.",
            junctions=[],
        ).model_dump()
        report["audited_at"] = time.time()
        report["audited_video_ids"] = {sc["id"]: sc.get("video_media_id") for sc in rendered}
        report["flagged_count"] = 0
        db.update_project_fields(project_id, continuity_report_json=json.dumps(report))
        return report

    by_index = {int(sc["scene_index"]): sc for sc in rendered}
    story_scenes_by_id = {ss["id"]: ss for ss in db.list_story_scenes(project_id)}

    def _shot_meta(sc: Optional[dict[str, Any]]) -> tuple[Optional[int], str, str]:
        if not sc:
            return None, "", ""
        ss = story_scenes_by_id.get(sc.get("story_scene_id") or "")
        if ss:
            s_num = int(ss.get("scene_number") or 0)
            sh_idx = int(sc.get("shot_index_in_scene") or sc.get("scene_index") or 1)
            return s_num, ss.get("title") or f"Scene {s_num}", f"Scene {s_num} • Shot {sh_idx}"
        return None, "", f"Shot {sc.get('scene_index', '?')}"

    if get_settings().is_mock_mode:
        junctions = []
        for i in range(len(rendered) - 1):
            sc_a = rendered[i]
            sc_b = rendered[i + 1]
            same_ss = bool(sc_a.get("story_scene_id") and sc_a.get("story_scene_id") == sc_b.get("story_scene_id"))
            _, _, lbl_a = _shot_meta(sc_a)
            _, _, lbl_b = _shot_meta(sc_b)
            junctions.append(
                ContinuityJunctionItem(
                    from_scene=sc_a["scene_index"],
                    to_scene=sc_b["scene_index"],
                    status="pass",
                    issue_category="none",
                    target_scene="to_scene",
                    from_observed_end_state=(
                        f"Shot {sc_a['scene_index']} concludes on '{sc_a['title']}' with grounded lighting and wardrobe."
                    ),
                    summary=(
                        f"{lbl_a} -> {lbl_b} ({'Same Scene' if same_ss else 'New Scene'}): "
                        + (
                            "Constant set layout, character blocking, lighting, and wardrobe align cleanly."
                            if same_ss
                            else "Clean narrative scene cut with consistent visual style and character identity."
                        )
                    ),
                    bridge_suggestion="",
                    recommended_rule="",
                )
            )
        raw_report = ContinuityAuditResponse(
            overall_status="pass",
            summary=f"All {len(junctions)} shot junction(s) passed scene-aware continuity review.",
            junctions=junctions,
        ).model_dump()
    else:
        junction_summaries: list[str] = []
        for sc in rendered:
            qa = sc.get("qa_report") or {}
            end_obs = qa.get("observed_end_state") or sc.get("beat_summary") or sc.get("title")
            s_num, s_title, shot_lbl = _shot_meta(sc)
            ss_tag = f" [Parent Scene {s_num}: '{s_title}']" if s_num else ""
            junction_summaries.append(
                f"Clip #{sc['scene_index']} ({shot_lbl}{ss_tag} — '{sc['title']}', {sc.get('duration_sec', 10)}s): "
                f"beat='{sc.get('beat_summary', '')[:160]}' | "
                f"action='{(sc.get('action_prompt') or '')[:220]}' | "
                f"end_state='{end_obs[:160]}'"
            )

        # Attach actual rendered (Shot N END frame, Shot N+1 START frame) pairs for up to 6 junctions (12 images max)
        attached_frames: list[tuple[bytes, str]] = []
        frame_labels: list[str] = []
        boundary_notes: list[str] = []
        for i in range(len(rendered) - 1):
            sc_a = rendered[i]
            sc_b = rendered[i + 1]
            same_ss = bool(sc_a.get("story_scene_id") and sc_a.get("story_scene_id") == sc_b.get("story_scene_id"))
            _, _, lbl_a = _shot_meta(sc_a)
            _, _, lbl_b = _shot_meta(sc_b)
            boundary_notes.append(
                f"- Clip #{sc_a['scene_index']} ({lbl_a}) -> Clip #{sc_b['scene_index']} ({lbl_b}): "
                + (
                    "SAME SCENE (STRICT spatial blocking, set architecture, eyeline, lighting & wardrobe continuity REQUIRED)"
                    if same_ss
                    else "NEW SCENE BOUNDARY (clean location/time-of-day cut EXPECTED — do NOT flag intentional set/lighting changes as errors; only check visual style & recurring character identity)"
                )
            )
            if len(attached_frames) >= 12:
                continue
            end_a = _ensure_scene_end_frame_bytes(project_id, sc_a)
            start_b = _load_scene_start_frame_bytes(sc_b)
            if end_a:
                attached_frames.append(end_a)
                frame_labels.append(f"Image {len(attached_frames)}: Clip #{sc_a['scene_index']} ({lbl_a}) END frame")
            if start_b and len(attached_frames) < 12:
                attached_frames.append(start_b)
                frame_labels.append(f"Image {len(attached_frames)}: Clip #{sc_b['scene_index']} ({lbl_b}) START frame")

        frame_guide = (
            "Attached rendered keyframe pairs in exact image order:\n" + "\n".join(f"- {lbl}" for lbl in frame_labels)
            if frame_labels
            else "(No frames decoded — inspect text beat & end-state continuity.)"
        )
        qa_skill = get_video_qa_skill_text()
        prompt = f"""You are StoryCraft's Scene-Aware Pre-Assembly Continuity Supervisor checking every adjacent shot junction before final film stitching.
{qa_skill}

Rendered shots in timeline order:
{chr(10).join(junction_summaries)}

Scene Boundary Map (CRITICAL — obey SAME SCENE vs NEW SCENE rules):
{chr(10).join(boundary_notes)}

{frame_guide}

Inspect the attached END frames against START frames (and descriptions).
For EVERY adjacent pair (from_scene = Clip #N, to_scene = Clip #N+1):
1. Record `from_observed_end_state`: what Clip #N's final rendered frame ACTUALLY shows (character costume/wardrobe, held props, lighting/time-of-day, spatial position in the set).
2. On SAME SCENE pairs: strictly verify constant set architecture, character spatial position relative to the set, eyeline/180-degree geography, wardrobe, held/resting props, and lighting direction.
3. On NEW SCENE BOUNDARY pairs: expect a clean location/lighting/time-of-day transition — NEVER flag intentional set or lighting changes as errors; only audit film-wide rendering style and recurring character identity.
4. Set `status` to `pass`, `warn`, or `fail`, choose the dominant `issue_category` (`wardrobe`, `prop`, `lighting`, `spatial`, `style`, `pacing`, or `none`), and identify `target_scene` (`to_scene`, `from_scene`, or `both`).
5. For any `warn` or `fail`, write a concrete, actionable `bridge_suggestion` specifying EXACT visual adjustments for the target shot's prompt, plus an optional concise `recommended_rule`."""

        res = gemini_service.generate_structured(
            prompt,
            ContinuityAuditResponse,
            model=MODEL_VISION_QA,
            images=attached_frames or None,
            fast=True,
            thinking_level="LOW",
        )
        raw_report = res.model_dump()

    # Enrich each junction with scene IDs, Same-Scene vs New-Scene metadata, & application tracking
    enriched_junctions: list[dict[str, Any]] = []
    flagged_count = 0
    for j in raw_report.get("junctions") or []:
        f_idx = int(j.get("from_scene") or 0)
        t_idx = int(j.get("to_scene") or 0)
        from_sc = by_index.get(f_idx)
        to_sc = by_index.get(t_idx)
        tgt = j.get("target_scene") or "to_scene"
        target_sc = from_sc if tgt == "from_scene" else to_sc
        same_ss = bool(
            from_sc
            and to_sc
            and from_sc.get("story_scene_id")
            and from_sc.get("story_scene_id") == to_sc.get("story_scene_id")
        )
        from_ss_num, _, from_lbl = _shot_meta(from_sc)
        to_ss_num, _, to_lbl = _shot_meta(to_sc)
        item = {
            **j,
            "from_scene_id": from_sc["id"] if from_sc else None,
            "to_scene_id": to_sc["id"] if to_sc else None,
            "target_scene_id": target_sc["id"] if target_sc else None,
            "same_story_scene": same_ss,
            "scene_boundary_type": "same_scene" if same_ss else "new_scene",
            "from_story_scene_number": from_ss_num,
            "to_story_scene_number": to_ss_num,
            "from_shot_label": from_lbl,
            "to_shot_label": to_lbl,
            "applied": False,
            "applied_summary": "",
        }
        if item.get("status") in ("warn", "fail"):
            flagged_count += 1
        enriched_junctions.append(item)
        if from_sc and item.get("from_observed_end_state"):
            _backfill_scene_observed_end_state(project_id, from_sc, item["from_observed_end_state"], to_sc)

    raw_report["junctions"] = enriched_junctions
    raw_report["audited_at"] = time.time()
    raw_report["audited_video_ids"] = {sc["id"]: sc.get("video_media_id") for sc in rendered}
    raw_report["flagged_count"] = flagged_count

    db.update_project_fields(project_id, continuity_report_json=json.dumps(raw_report))
    return raw_report


def _patch_scene_with_continuity_feedback(
    project: dict[str, Any],
    scene: dict[str, Any],
    junction_directives: list[dict[str, Any]],
    *,
    prev_scene: Optional[dict[str, Any]] = None,
    next_scene: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Rewrite a single scene's action_prompt (and optional audio_prompt) to apply continuity audit feedback."""
    dur = int(scene.get("duration_sec") or 10)
    mid = max(3, dur // 2)
    project_id = project["id"]

    if get_settings().is_mock_mode:
        tips = [
            (d.get("bridge_suggestion") or d.get("summary") or "Match adjacent scene lighting and wardrobe").strip()
            for d in junction_directives
        ]
        combined_tip = "; ".join(tips)[:220]
        prev_obs = ""
        for d in junction_directives:
            if d.get("role") == "incoming" and d.get("from_observed_end_state"):
                prev_obs = str(d["from_observed_end_state"]).strip()[:160]
                break
        handoff_clause = f" Matching prior scene end state ({prev_obs})." if prev_obs else ""
        patched_action = (
            f"SEQUENCE: {dur}s continuous cinematic take maintaining strict cross-scene continuity ({combined_tip[:120]}); "
            f"camera stays grounded while background world stays locked.\n"
            f"Shot 1 [0-{mid}s]: Start frame: Open seamlessly bridged from the previous scene — {combined_tip}.{handoff_clause} "
            f"Action: Execute the opening beat smoothly while preserving exact wardrobe, held props, and lighting continuity. "
            f"Ends on: Subject completes the bridged transition cleanly.\n"
            f"Shot 2 [{mid}-{dur}s]: Start frame: Continue directly without unintended cuts. "
            f"Action: Complete the scene's core beat cleanly ({(scene.get('beat_summary') or scene.get('title') or '')[:140]}). "
            f"Ends on: Camera settles on the resolved closing beat ready for the next scene."
        )
        first_dir = junction_directives[0]
        rec_rule = (first_dir.get("recommended_rule") or "").strip() or (
            f"Maintain cross-scene continuity across Scene {first_dir['from_scene']} -> Scene {first_dir['to_scene']}: {combined_tip[:180]}"
        )
        return {
            "applied_summary": f"Bridged Scene {scene['scene_index']} opening & lighting/prop state ({combined_tip[:110]}).",
            "patched_action_prompt": patched_action,
            "patched_audio_prompt": "",
            "project_rule_symptom": f"Continuity jump at Scene {first_dir['from_scene']} -> Scene {first_dir['to_scene']} ({first_dir.get('issue_category', 'continuity')})",
            "project_rule_instruction": rec_rule[:280],
        }

    # Live Gemini structured patching with Scene N's actual rendered end frame attached!
    ref_images: list[tuple[bytes, str]] = []
    img_notes: list[str] = []
    has_incoming = any(d.get("role") == "incoming" for d in junction_directives)
    if has_incoming and prev_scene:
        end_prev = _ensure_scene_end_frame_bytes(project_id, prev_scene)
        if end_prev:
            ref_images.append(end_prev)
            img_notes.append(
                f"Image {len(ref_images)}: ACTUAL rendered final frame of Scene {prev_scene['scene_index']} "
                f"(treat this rendered frame as ground truth for Scene {scene['scene_index']}'s opening Start frame)."
            )
    if next_scene and any(d.get("role") == "outgoing" for d in junction_directives):
        start_next = _load_scene_start_frame_bytes(next_scene)
        if start_next:
            ref_images.append(start_next)
            img_notes.append(
                f"Image {len(ref_images)}: ACTUAL rendered opening frame of Scene {next_scene['scene_index']} "
                f"(Scene {scene['scene_index']}'s closing beat should lead cleanly into this state)."
            )

    directives_lines: list[str] = []
    for d in junction_directives:
        role_lbl = "INCOMING junction (adjust this scene's OPENING Start frame & visual state)" if d.get("role") == "incoming" else "OUTGOING junction (adjust this scene's CLOSING beat & exit state)"
        directives_lines.append(
            f"- {role_lbl} — Scene {d['from_scene']} -> Scene {d['to_scene']} [{str(d.get('status', 'warn')).upper()} | {d.get('issue_category', 'continuity')}]:\n"
            f"  Audit finding: {d.get('summary', '')}\n"
            f"  Bridge suggestion to apply: {d.get('bridge_suggestion', '')}\n"
            + (f"  Observed prior end state: {d.get('from_observed_end_state', '')}\n" if d.get("from_observed_end_state") else "")
            + (f"  Suggested project rule: {d.get('recommended_rule', '')}" if d.get("recommended_rule") else "")
        )

    char_ctx = _build_character_direction_context(project_id, scene)
    qa_skill = get_video_qa_skill_text()
    acting_skill = get_character_acting_skill_text()
    voice_skill = get_voice_dialogue_skill_text()
    rai_skill = get_rai_safety_skill_text()
    image_block = ("\nAttached visual continuity reference frames:\n" + "\n".join(f"- {n}" for n in img_notes)) if img_notes else ""

    prompt = f"""You are StoryCraft's Continuity Director applying verified Cross-Scene Continuity Audit feedback to improve Scene {scene['scene_index']} ('{scene['title']}').

Scene duration: {dur}s
Beat summary (MUST preserve the story beat): {scene.get('beat_summary', '')}
Off-screen narration overlay (VOICE ONLY — never put a narrator visually in frame): {scene.get('narration_text') or '(none)'}

Current Action Prompt:
{scene.get('action_prompt', '')}

Current Audio Prompt:
{scene.get('audio_prompt', '')}
{char_ctx}
{image_block}

Continuity Audit Feedback to Apply (APPLY EVERY ITEM CONCRETELLY):
{chr(10).join(directives_lines)}

Style Guide: {json.dumps(project.get('style_guide') or {})}

Apply these StoryCraft standards strictly:
{qa_skill[:1600]}

{acting_skill[:900]}

{voice_skill[:900]}

{rai_skill[:900]}

REQUIREMENTS:
1. Rewrite `patched_action_prompt` strictly in StoryCraft's multiline structure:
   Line 1: `SEQUENCE: ...` (continuous real time, what moves vs. rigid world-lock).
   Line 2+: `Shot 1 [0-Xs]: Start frame: ... Action: ... Ends on: ...` (and `Shot 2 [X-{dur}s]: ...` if appropriate) covering 0s to {dur}s.
2. Embed the exact continuity fixes into the relevant `Start frame:` (for incoming junctions) and/or closing `Ends on:` (for outgoing junctions) — explicitly locking lighting/time-of-day, wardrobe, held/resting prop positions, spatial side/eyeline, and motivated transitions so Gemini Omni renders a seamless match.
3. Preserve all story beats and ANY spoken on-screen character dialogue verbatim in clean natural language (never `@` tags).
4. Keep the rewrite PG-13 Responsible AI safe (zero blood, wounds, celebrity lookalikes).
5. Write a concise 1-sentence `applied_summary`, plus optional `project_rule_symptom` and `project_rule_instruction` if a project-wide continuity constraint should stay locked."""

    res = gemini_service.generate_structured(
        prompt,
        ContinuityPatchResponse,
        model=MODEL_PLANNER,
        images=ref_images or None,
        fast=True,
        thinking_level="LOW",
    )
    return res.model_dump()


def apply_continuity_feedback(
    project_id: str,
    *,
    junction_indices: Optional[list[int]] = None,
    from_scene: Optional[int] = None,
    to_scene: Optional[int] = None,
    save_project_rule: bool = True,
) -> dict[str, Any]:
    """Apply persisted Cross-Scene Continuity Audit feedback to affected scenes, recompile them, and optionally save project rules."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    report = dict(project.get("continuity_report") or {})
    junctions = list(report.get("junctions") or [])
    if not junctions:
        raise ValueError("Run Check Continuity first before applying continuity feedback.")

    scenes = db.list_scenes(project_id)
    scene_by_index = {int(s["scene_index"]): s for s in scenes}

    # Select junctions to apply
    selected_indices: list[int] = []
    if from_scene is not None and to_scene is not None:
        for idx, j in enumerate(junctions):
            if int(j.get("from_scene") or 0) == int(from_scene) and int(j.get("to_scene") or 0) == int(to_scene):
                selected_indices.append(idx)
        if not selected_indices:
            raise ValueError(f"Junction Scene {from_scene} -> Scene {to_scene} not found in the latest Continuity Audit.")
    elif junction_indices is not None:
        for idx in junction_indices:
            if 0 <= int(idx) < len(junctions) and int(idx) not in selected_indices:
                selected_indices.append(int(idx))
    else:
        unapplied_flagged = [
            idx for idx, j in enumerate(junctions)
            if j.get("status") in ("warn", "fail") and not j.get("applied")
        ]
        selected_indices = unapplied_flagged or [
            idx for idx, j in enumerate(junctions) if j.get("status") in ("warn", "fail")
        ]

    if not selected_indices:
        return {
            "patched_scenes": [],
            "saved_rules": [],
            "continuity_report": report,
            "message": "All audited junctions already passed — no continuity patches needed.",
        }

    # Group directives by target scene ID so a scene with both incoming & outgoing feedback is patched once cleanly
    target_map: dict[str, dict[str, Any]] = {}
    for j_idx in selected_indices:
        j = junctions[j_idx]
        f_idx = int(j.get("from_scene") or 0)
        t_idx = int(j.get("to_scene") or 0)
        from_sc = scene_by_index.get(f_idx)
        to_sc = scene_by_index.get(t_idx)
        if from_sc and j.get("from_observed_end_state"):
            _backfill_scene_observed_end_state(project_id, from_sc, j["from_observed_end_state"], to_sc)
            from_sc = db.get_scene(from_sc["id"]) or from_sc

        tgt_mode = j.get("target_scene") or "to_scene"
        targets: list[tuple[Optional[dict[str, Any]], str]] = []
        if tgt_mode == "from_scene":
            targets.append((from_sc, "outgoing"))
        elif tgt_mode == "both":
            targets.append((from_sc, "outgoing"))
            targets.append((to_sc, "incoming"))
        else:
            targets.append((to_sc, "incoming"))

        for sc_obj, role in targets:
            if not sc_obj:
                continue
            sid = sc_obj["id"]
            if sid not in target_map:
                target_map[sid] = {
                    "scene": sc_obj,
                    "directives": [],
                    "junction_indices": [],
                }
            target_map[sid]["directives"].append({**j, "role": role})
            if j_idx not in target_map[sid]["junction_indices"]:
                target_map[sid]["junction_indices"].append(j_idx)

    ordered_targets = sorted(target_map.values(), key=lambda item: int(item["scene"]["scene_index"]))
    patched_scenes: list[dict[str, Any]] = []
    saved_rules: list[dict[str, Any]] = []
    junction_summaries: dict[int, list[str]] = {}
    junction_patched_indices: dict[int, list[int]] = {}

    for entry in ordered_targets:
        sc = db.get_scene(entry["scene"]["id"]) or entry["scene"]
        sc_idx = int(sc["scene_index"])
        prev_sc = scene_by_index.get(sc_idx - 1)
        next_sc = scene_by_index.get(sc_idx + 1)

        patch = _patch_scene_with_continuity_feedback(
            project,
            sc,
            entry["directives"],
            prev_scene=prev_sc,
            next_scene=next_sc,
        )
        patched_action = sanitize_rai_visual_hazards((patch.get("patched_action_prompt") or "").strip() or (sc.get("action_prompt") or ""))
        patched_audio = (patch.get("patched_audio_prompt") or "").strip()
        applied_summary = (patch.get("applied_summary") or "").strip() or f"Applied continuity feedback to Scene {sc_idx}."

        # Save optional project-scoped continuity guardrail rule BEFORE recompiling so compiled_prompt includes it!
        if save_project_rule:
            rule_inst = (patch.get("project_rule_instruction") or "").strip() or (
                entry["directives"][0].get("recommended_rule") or ""
            ).strip()
            rule_sym = (patch.get("project_rule_symptom") or "").strip() or (
                f"Continuity seam at Scene {entry['directives'][0]['from_scene']} -> Scene {entry['directives'][0]['to_scene']}"
            )
            rule_cat = _map_continuity_category_to_rule_category(entry["directives"][0].get("issue_category") or "")
            if rule_inst:
                created_rule = _create_project_rule_if_new(
                    project_id,
                    category=rule_cat,
                    symptom=rule_sym,
                    instruction=rule_inst,
                )
                if created_rule:
                    saved_rules.append(created_rule)

        update_kwargs: dict[str, Any] = {
            "action_prompt": patched_action,
            "qa_notes": f"Applied continuity audit fix: {applied_summary[:280]}",
            "status": "draft",
        }
        if patched_audio:
            update_kwargs["audio_prompt"] = patched_audio

        db.update_scene(sc["id"], **update_kwargs)
        _invalidate_stale_final_cut(project_id)
        bundle = recompile_scene(project_id, sc["id"])
        updated_sc = attach_scene_audio_fit(bundle["scene"])
        scene_by_index[sc_idx] = updated_sc

        patched_scenes.append(
            {
                "scene_id": updated_sc["id"],
                "scene_index": sc_idx,
                "title": updated_sc.get("title", f"Scene {sc_idx}"),
                "applied_summary": applied_summary,
                "action_prompt": updated_sc.get("action_prompt", ""),
                "warnings": bundle["compiled"].warnings,
            }
        )
        for j_idx in entry["junction_indices"]:
            junction_summaries.setdefault(j_idx, []).append(f"Scene {sc_idx}: {applied_summary}")
            junction_patched_indices.setdefault(j_idx, []).append(sc_idx)

    # Mark applied junctions on the persisted project continuity_report
    now = time.time()
    for j_idx in selected_indices:
        if 0 <= j_idx < len(junctions):
            j_copy = dict(junctions[j_idx])
            j_copy["applied"] = True
            j_copy["applied_at"] = now
            j_copy["applied_summary"] = " ".join(junction_summaries.get(j_idx, []))[:400]
            j_copy["patched_scene_indices"] = sorted(set(junction_patched_indices.get(j_idx, [])))
            junctions[j_idx] = j_copy

    report["junctions"] = junctions
    report["last_applied_at"] = now
    db.update_project_fields(project_id, continuity_report_json=json.dumps(report))

    scene_nums = ", ".join(f"Scene {p['scene_index']}" for p in patched_scenes)
    rule_suffix = f" (+{len(saved_rules)} project rule)" if len(saved_rules) == 1 else (f" (+{len(saved_rules)} project rules)" if saved_rules else "")
    return {
        "patched_scenes": patched_scenes,
        "saved_rules": saved_rules,
        "continuity_report": report,
        "message": f"Applied continuity feedback to {scene_nums}{rule_suffix}.",
    }


def apply_scene_qa_feedback(
    project_id: str,
    scene_id: str,
    *,
    save_project_rule: bool = False,
) -> dict[str, Any]:
    """Apply Step 4 4-axis Clip QA suggested_fix & issues directly to the scene prompt and recompile."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    qa = dict(scene.get("qa_report") or {})
    suggested_fix = (qa.get("suggested_fix") or "").strip()
    issues = [str(i).strip() for i in (qa.get("issues") or []) if str(i).strip()]
    fix_block = (qa.get("fix_block") or "each_shot").strip()
    if not suggested_fix and not issues:
        raise ValueError("Run Audit Clip first — no actionable QA fix is recorded on this scene.")

    dur = int(scene.get("duration_sec") or 10)
    mid = max(3, dur // 2)
    issue_text = "; ".join(issues) if issues else (qa.get("summary") or suggested_fix)

    if get_settings().is_mock_mode:
        fix_snippet = (suggested_fix or issue_text)[:160]
        patched_action = (
            f"SEQUENCE: {dur}s continuous take applying Clip QA fix ({fix_block}: {fix_snippet[:100]}); background stays locked.\n"
            f"Shot 1 [0-{mid}s]: Start frame: Open clearly framed fixing {fix_snippet}. "
            f"Action: Execute grounded physical action with consistent character identity, style, and stable props. "
            f"Ends on: Subject completes the corrected onset cleanly.\n"
            f"Shot 2 [{mid}-{dur}s]: Start frame: Continue directly with no unintended cuts. "
            f"Action: Finish the beat smoothly ({(scene.get('beat_summary') or scene.get('title') or '')[:140]}). "
            f"Ends on: Camera settles cleanly on the closing beat."
        )
        patch = {
            "applied_summary": f"Applied Clip QA fix ({fix_block}): {fix_snippet[:120]}.",
            "patched_action_prompt": patched_action,
            "patched_audio_prompt": "",
            "project_rule_symptom": f"Clip QA ({fix_block}): {issue_text[:110]}",
            "project_rule_instruction": f"Prevent {issue_text[:100]}: {fix_snippet[:180]}",
        }
    else:
        char_ctx = _build_character_direction_context(project_id, scene)
        qa_skill = get_video_qa_skill_text()
        rai_skill = get_rai_safety_skill_text()
        prompt = f"""You are StoryCraft's Clip QA Director applying a verified 4-axis Clip QA diagnosis to Scene {scene['scene_index']} ('{scene['title']}').

Scene duration: {dur}s
Beat summary: {scene.get('beat_summary', '')}
Off-screen narration overlay (VOICE ONLY — never put a narrator on screen): {scene.get('narration_text') or '(none)'}

Current Action Prompt:
{scene.get('action_prompt', '')}

Current Audio Prompt:
{scene.get('audio_prompt', '')}
{char_ctx}

Clip QA Findings to Fix:
- Overall verdict: {qa.get('status', 'warn')} (Identity: {qa.get('identity_status')}, Style: {qa.get('style_status')}, Physics: {qa.get('physics_status')}, Staging: {qa.get('staging_status')})
- Summary: {qa.get('summary', '')}
- Observed defects: {issue_text}
- Target prompt block: {fix_block}
- Suggested fix: {suggested_fix}

{qa_skill[:1400]}
{rai_skill[:900]}

Rewrite `patched_action_prompt` strictly as `SEQUENCE: ...` followed by `Shot 1 [0-Xs]: Start frame: ... Action: ... Ends on: ...` covering 0s to {dur}s, applying the targeted fix cleanly while preserving all story beats, spoken on-screen dialogue in natural language (never `@` tags), and PG-13 safety. If `fix_block == "sound"`, also update `patched_audio_prompt`."""

        res = gemini_service.generate_structured(
            prompt,
            ContinuityPatchResponse,
            model=MODEL_PLANNER,
            fast=True,
            thinking_level="LOW",
        )
        patch = res.model_dump()

    patched_action = sanitize_rai_visual_hazards((patch.get("patched_action_prompt") or "").strip() or (scene.get("action_prompt") or ""))
    patched_audio = (patch.get("patched_audio_prompt") or "").strip()
    applied_summary = (patch.get("applied_summary") or "").strip() or f"Applied Clip QA fix ({fix_block})."

    saved_rule = None
    if save_project_rule and (patch.get("project_rule_instruction") or "").strip():
        cat = "audio" if fix_block == "sound" else ("character" if qa.get("identity_status") != "pass" else "action")
        saved_rule = _create_project_rule_if_new(
            project_id,
            category=cat,
            symptom=(patch.get("project_rule_symptom") or f"Clip QA fix ({fix_block})"),
            instruction=patch["project_rule_instruction"],
        )

    qa["applied"] = True
    qa["applied_at"] = time.time()
    qa["applied_summary"] = applied_summary

    update_kwargs: dict[str, Any] = {
        "action_prompt": patched_action,
        "qa_notes": f"Applied Clip QA fix: {applied_summary[:280]}",
        "qa_report_json": json.dumps(qa),
        "status": "draft",
    }
    if patched_audio:
        update_kwargs["audio_prompt"] = patched_audio

    db.update_scene(scene_id, **update_kwargs)
    _invalidate_stale_final_cut(project_id)
    bundle = recompile_scene(project_id, scene_id)
    updated_scene = attach_scene_audio_fit(bundle["scene"])
    return {
        "scene": updated_scene,
        "applied_summary": applied_summary,
        "saved_rule": saved_rule,
        "warnings": bundle["compiled"].warnings,
        "message": f"Applied Clip QA fix to Scene {scene['scene_index']}.",
    }
