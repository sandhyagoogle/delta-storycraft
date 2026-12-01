"""Deterministic Failure-Rule Prompt Compiler & Audio-First Duration Sizing for Gemini Omni 1.2 Flash."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from app.config import (
    MAX_CLIP_DURATION_SEC,
    MAX_OMNI_REFERENCE_IMAGES,
    MAX_OMNI_REFERENCE_VIDEOS_LONG,
    MAX_OMNI_REFERENCE_VIDEOS_SHORT,
    MIN_CLIP_DURATION_SEC,
)

# Deprecated tags from older video models that must never reach Gemini Omni 1.2 Flash
DEPRECATED_TAG_RE = re.compile(
    r"<\s*(?:FIRST_FRAME|LAST_FRAME|IMAGE_REF_\d+|VIDEO_REF_\d+)\s*>|\[#\s*Sources[^\]]*\]",
    re.IGNORECASE,
)

ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth")


@dataclass
class CompiledScenePrompt:
    compiled_prompt: str
    ordered_asset_ids: list[str]
    ordered_media_ids: list[str]
    applied_rule_count: int
    warnings: list[str]
    ordered_video_media_ids: list[str] = field(default_factory=list)


def compute_recommended_duration(
    narration_text: str,
    tts_duration_sec: Optional[float] = None,
    buffer_sec: float = 1.0,
) -> int:
    """Audio-first duration sizing: clamp measured TTS (or word-count estimate) to Gemini Omni's 3s-15s range."""
    if tts_duration_sec is not None and tts_duration_sec > 0:
        raw = math.ceil(tts_duration_sec + buffer_sec)
    else:
        words = len(re.findall(r"\S+", narration_text or ""))
        est_audio = words / 2.2 if words > 0 else 6.0
        raw = math.ceil(est_audio + buffer_sec)
    return max(MIN_CLIP_DURATION_SEC, min(MAX_CLIP_DURATION_SEC, int(raw)))


def sanitize_prompt_text(text: str) -> str:
    """Strip deprecated media tags and collapse extra whitespace."""
    cleaned = DEPRECATED_TAG_RE.sub("", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def compile_scene_prompt(
    project: dict[str, Any],
    scene: dict[str, Any],
    style_key_asset: Optional[dict[str, Any]],
    scene_assets: list[dict[str, Any]],
    active_rules: list[dict[str, Any]],
) -> CompiledScenePrompt:
    """Compile an Omni 1.2 Flash prompt with natural-language image binding and Failure Rulebook guardrails."""
    warnings: list[str] = []
    ordered_assets: list[dict[str, Any]] = []

    if style_key_asset:
        ordered_assets.append(style_key_asset)
    else:
        warnings.append("Master Style Key is missing; visual cohesion may drift.")

    max_scene_assets = MAX_OMNI_REFERENCE_IMAGES - len(ordered_assets)
    unique_scene_assets: list[dict[str, Any]] = []
    seen_ids = {style_key_asset["id"]} if style_key_asset else set()
    for asset in scene_assets:
        if asset["id"] in seen_ids:
            continue
        seen_ids.add(asset["id"])
        unique_scene_assets.append(asset)

    if len(unique_scene_assets) > max_scene_assets:
        warnings.append(
            f"Scene referenced {len(unique_scene_assets)} assets; capped to {max_scene_assets} "
            f"to respect Gemini Omni 1.2 Flash's {MAX_OMNI_REFERENCE_IMAGES}-image limit."
        )
        unique_scene_assets = unique_scene_assets[:max_scene_assets]

    ordered_assets.extend(unique_scene_assets)

    ordered_asset_ids: list[str] = []
    ordered_media_ids: list[str] = []
    binding_clauses: list[str] = []

    for idx, asset in enumerate(ordered_assets):
        ordered_asset_ids.append(asset["id"])
        if asset.get("media_id"):
            ordered_media_ids.append(asset["media_id"])
        else:
            warnings.append(f"Asset '{asset['name']}' has no generated image yet.")

        ordinal = ORDINALS[idx] if idx < len(ORDINALS) else f"#{idx + 1}"
        kind = asset.get("kind", "asset")
        if kind == "style_key":
            binding_clauses.append(
                f"the {ordinal} image as the Master Style Key locking texture, lighting, lens depth, and color palette"
            )
        elif kind == "character":
            binding_clauses.append(
                f"the {ordinal} image for character {asset['name']} ({sanitize_prompt_text(asset['description'])[:120]})"
            )
        elif kind == "prop":
            binding_clauses.append(
                f"the {ordinal} image for hero prop {asset['name']} ({sanitize_prompt_text(asset['description'])[:120]})"
            )
        else:
            binding_clauses.append(
                f"the {ordinal} image for location {asset['name']} ({sanitize_prompt_text(asset['description'])[:120]})"
            )

    parts: list[str] = []
    duration = int(scene.get("duration_sec") or 10)
    style_bible = project.get("style_bible") or {}
    raw_cfg = project.get("style_config")
    style_setup = (
        raw_cfg
        if isinstance(raw_cfg, dict) and raw_cfg
        else (style_bible.get("style_setup") if isinstance(style_bible.get("style_setup"), dict) else {})
    )
    vis_setup = style_setup.get("visual") if isinstance(style_setup.get("visual"), dict) else {}
    tmp_setup = style_setup.get("temporal") if isinstance(style_setup.get("temporal"), dict) else {}

    # 1. Natural-language image reference binding
    if binding_clauses:
        parts.append(
            "Reference binding (ordered inputs): Use "
            + "; ".join(binding_clauses)
            + ". Use all provided images strictly as style, character, prop, and environment references rather than literal starting frames."
        )

    # 1B. Natural-language video reference binding (Visual Style and/or Temporal Style reference videos)
    ordered_video_media_ids: list[str] = []
    video_binding_clauses: list[str] = []
    vis_is_video = vis_setup.get("media_kind") == "video" or vis_setup.get("source_type") == "video"
    vis_video_id = vis_setup.get("media_id") if vis_is_video else None
    tmp_use_vid = tmp_setup.get("use_video_reference", True)
    tmp_is_video = tmp_setup.get("media_kind") == "video" or (tmp_use_vid and bool(tmp_setup.get("media_id")))
    tmp_video_id = tmp_setup.get("media_id") if (tmp_is_video and tmp_use_vid) else None

    if vis_video_id and tmp_video_id and (tmp_setup.get("shared_with_visual") or vis_video_id == tmp_video_id):
        ordered_video_media_ids.append(vis_video_id)
        video_binding_clauses.append(
            "the reference video to lock both visual style (texture, color palette, lighting) and temporal style (camera motion, animation cadence, pacing) without copying its specific subjects"
        )
    elif vis_video_id and tmp_video_id:
        max_ref_vids = MAX_OMNI_REFERENCE_VIDEOS_LONG if duration > 10 else MAX_OMNI_REFERENCE_VIDEOS_SHORT
        if max_ref_vids >= 2:
            ordered_video_media_ids.extend([vis_video_id, tmp_video_id])
            video_binding_clauses.append(
                "the first reference video for visual style (texture, color palette, lighting) without copying its subjects"
            )
            video_binding_clauses.append(
                "the second reference video strictly for temporal style (camera movement, motion cadence, pacing, and rhythm) without copying its subjects"
            )
        else:
            ordered_video_media_ids.append(tmp_video_id)
            video_binding_clauses.append(
                "the reference video strictly for temporal style (camera movement, motion cadence, pacing, and rhythm) without copying its subjects"
            )
            warnings.append(
                f"Clip duration is {duration}s (Gemini Omni 1.2 Flash supports at most 1 reference video for 11s-15s clips); "
                "using Visual Style keyframe image alongside the Temporal Style reference video."
            )
    elif vis_video_id:
        ordered_video_media_ids.append(vis_video_id)
        video_binding_clauses.append(
            "the reference video for visual style (texture, color palette, lighting) without copying its subjects"
        )
    elif tmp_video_id:
        ordered_video_media_ids.append(tmp_video_id)
        video_binding_clauses.append(
            "the reference video strictly for temporal style (camera movement, motion cadence, pacing, and rhythm) without copying its subjects"
        )

    if video_binding_clauses:
        parts.append("Video reference binding: Use " + "; ".join(video_binding_clauses) + ".")

    # 2. Visual & Temporal style direction
    medium = sanitize_prompt_text(style_bible.get("visual_style", "") or vis_setup.get("prompt", ""))
    palette = sanitize_prompt_text(style_bible.get("color_palette", ""))
    camera = sanitize_prompt_text(style_bible.get("camera_language", ""))
    if medium or palette or camera:
        bible_bits = [b for b in (medium, palette, camera) if b]
        parts.append("Visual direction: " + ". ".join(bible_bits) + ".")

    temporal_dir = sanitize_prompt_text(tmp_setup.get("prompt", "") or style_bible.get("temporal_style", ""))
    if temporal_dir:
        parts.append(f"Temporal style (motion, camera & pacing): {temporal_dir}.")

    # 3. Core kinetic action choreography
    action_text = sanitize_prompt_text(scene.get("action_prompt") or scene.get("beat_summary") or "")
    if action_text:
        # Check if time-coded beats exist; if not, wrap gently with kinetic guidance
        has_timecodes = bool(re.search(r"\[\s*\d+\s*-\s*\d+\s*s\s*\]", action_text))
        if not has_timecodes:
            parts.append(
                f"Action choreography ({duration}s continuous shot, show active physical motion from start to completion rather than static posing): {action_text}."
            )
        else:
            parts.append(f"Action choreography ({duration}s): {action_text}.")

    # 4. On-screen title text (exact verbatim quoting)
    on_screen = sanitize_prompt_text(scene.get("on_screen_text") or "")
    if on_screen:
        parts.append(
            f'On-screen title text: Render crisp, legible tactile lettering matching the Style Key that reads verbatim: "{on_screen}".'
        )

    # 5. Soundscape + clean narration bed guardrail
    audio_setup = style_setup.get("audio") if isinstance(style_setup.get("audio"), dict) else {}
    global_audio_style = sanitize_prompt_text(audio_setup.get("prompt", "") or style_bible.get("audio_style", ""))
    audio_text = sanitize_prompt_text(scene.get("audio_prompt") or "Subtle period-appropriate ambient sound design and gentle musical score.")
    audio_prefix = f"Overall audio & music style: {global_audio_style}. " if global_audio_style else ""
    parts.append(
        f"Sound design: {audio_prefix}{audio_text}. Single continuous unbroken shot with no unintended scene cuts. No spoken dialogue. No voiceover narration."
    )

    # 6. Active Failure-Rulebook guardrails (compact, high-signal bullets)
    enabled_rules = [r for r in active_rules if r.get("enabled", True)]
    if enabled_rules:
        guardrail_lines = [sanitize_prompt_text(r["rule_instruction"]) for r in enabled_rules[:8]]
        parts.append("Production guardrails: " + " | ".join(guardrail_lines))

    compiled = "\n".join(parts)
    return CompiledScenePrompt(
        compiled_prompt=compiled,
        ordered_asset_ids=ordered_asset_ids,
        ordered_media_ids=ordered_media_ids,
        applied_rule_count=len(enabled_rules),
        warnings=warnings,
        ordered_video_media_ids=ordered_video_media_ids,
    )
