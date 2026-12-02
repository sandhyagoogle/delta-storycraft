"""Deterministic Failure-Rule Prompt Compiler & Audio-First Duration Sizing for Gemini Omni 1.2 Flash."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from app.config import (
    GEMINI_TTS_VOICE_CATALOG,
    MAX_CLIP_DURATION_SEC,
    MAX_OMNI_REFERENCE_IMAGES,
    MAX_OMNI_REFERENCE_VIDEOS_LONG,
    MAX_OMNI_REFERENCE_VIDEOS_SHORT,
    MIN_CLIP_DURATION_SEC,
)
from app.services.skill_registry import get_playbook_compiler_directive

_VOICE_CATALOG_BY_NAME: dict[str, dict[str, str]] = {
    v["name"]: v for v in GEMINI_TTS_VOICE_CATALOG
}
_CHAR_DIALOGUE_RE = re.compile(
    r"(?:using\s+@\S+|"
    r"\b(?:speaks?|says?|said|replies?|replied|whispers?|whispered|asks?|asked|murmurs?|murmured|"
    r"shouts?|shouted|answers?|answered|exclaims?|exclaimed|calls?|called|tells?|told)\b[^.\n]{0,90}[\"“][^\"”]{2,}[\"”])",
    re.IGNORECASE,
)


def _describe_voice_acoustics(base_voice: str, performance_style: str = "") -> str:
    """Expand a Gemini 30-voice name + custom performance style into a concise acoustic lock for Omni."""
    info = _VOICE_CATALOG_BY_NAME.get((base_voice or "").strip())
    bits: list[str] = []
    if info:
        bits.append(f"{info['gender']}, {info['trait']}, {info['pitch']}")
    perf = sanitize_prompt_text(performance_style or "").rstrip(".")
    if perf:
        bits.append(perf)
    return "; ".join(bits) if bits else "clear natural studio voice"


def _scene_has_character_dialogue(raw_action: str, voice_tags: list[str]) -> bool:
    """Detect whether a scene's shot plan contains on-screen character dialogue or @Voice references."""
    if not raw_action:
        return False
    low = raw_action.lower()
    for tag in voice_tags:
        if tag and f"@{tag.lower()}" in low:
            return True
    return bool(_CHAR_DIALOGUE_RE.search(raw_action))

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


def sanitize_multiline_prompt_text(text: str) -> str:
    """Strip deprecated media tags while preserving intentional line structure for shot plans."""
    cleaned = DEPRECATED_TAG_RE.sub("", text or "")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in cleaned.splitlines()]
    return "\n".join(ln for ln in lines if ln).strip()


_TIMECODE_SPLIT_RE = re.compile(r"(\[\s*\d+\s*[-–]\s*\d+\s*s\s*\])", re.IGNORECASE)
_SHOT_HEADER_RE = re.compile(
    r"^(?:[-*]\s*)?(?:Shot\s+\d+\s*(?:\[\s*\d+\s*[-–]\s*\d+\s*s\s*\])?|(?:\[\s*\d+\s*[-–]\s*\d+\s*s\s*\]))\s*[:—-]?\s*",
    re.IGNORECASE,
)


def _extract_sequence_and_shots(
    raw_action: str,
    duration: int,
) -> tuple[str, list[str]]:
    """Parse structured or time-coded scene direction into SEQUENCE summary + EACH SHOT lines."""
    clean_multi = sanitize_multiline_prompt_text(raw_action)
    if not clean_multi:
        return (
            f"{duration}s clip organized as a single continuous take in continuous real time with no unintended cuts.",
            [
                f"Shot 1 [0-{duration}s]:\n"
                "  - Start frame: Establish the primary set and subjects cleanly in place before movement begins.\n"
                "  - Action: Execute smooth continuous physical motion from start to completion rather than static posing.\n"
                "  - Ends on: A clean visual settling beat holding the final composition."
            ],
        )

    explicit_sequence = ""
    body_lines: list[str] = []
    for ln in clean_multi.splitlines():
        if re.match(r"^(?:SEQUENCE|SHOT PLAN)\s*:\s*", ln, re.IGNORECASE):
            val = re.sub(r"^(?:SEQUENCE|SHOT PLAN)\s*:\s*", "", ln, flags=re.IGNORECASE).strip()
            if val:
                explicit_sequence = val
            continue
        if re.match(r"^(?:EACH SHOT|SHOTS)\s*:?\s*$", ln, re.IGNORECASE):
            continue
        body_lines.append(ln)

    body = "\n".join(body_lines).strip()
    has_structured_fields = bool(
        re.search(r"\bstart\s+frame\s*:", body, re.IGNORECASE)
        and re.search(r"\bends?\s+on\s*:", body, re.IGNORECASE)
    )

    shot_blocks: list[str] = []
    if has_structured_fields:
        # Preserve explicit Shot N / Start frame / Action / Ends on lines cleanly formatted
        current_lines: list[str] = []
        for ln in body.splitlines():
            if re.match(r"^(?:[-*]\s*)?Shot\s+\d+", ln, re.IGNORECASE):
                if current_lines:
                    shot_blocks.append("\n".join(current_lines))
                    current_lines = []
                # Split inline "Shot 1 [0-4s] — Start frame: ... Action: ... Ends on: ..." into neat sub-bullets
                inline_match = re.match(
                    r"^(?:[-*]\s*)?(Shot\s+\d+(?:\s*\[\s*\d+\s*[-–]\s*\d+\s*s\s*\])?)\s*[:—-]?\s*(.*)$",
                    ln,
                    re.IGNORECASE,
                )
                if inline_match and inline_match.group(2):
                    hdr = inline_match.group(1).strip()
                    rest = inline_match.group(2).strip()
                    parts = re.split(r"(?=(?:Start\s+frame|Action|Ends?\s+on)\s*:)", rest, flags=re.IGNORECASE)
                    current_lines.append(f"{hdr}:")
                    for p in parts:
                        p_clean = p.strip(" ;—-")
                        if p_clean:
                            current_lines.append(f"  - {p_clean}")
                else:
                    current_lines.append(ln.lstrip("-* ").rstrip(":") + ":")
            elif re.match(r"^(?:[-*]\s*)?(?:Start\s+frame|Action|Ends?\s+on)\s*:", ln, re.IGNORECASE):
                clean_sub = re.sub(r"^(?:[-*]\s*)", "", ln).strip()
                if not current_lines:
                    current_lines.append(f"Shot 1 [0-{duration}s]:")
                current_lines.append(f"  - {clean_sub}")
            else:
                if current_lines:
                    current_lines.append(f"  {ln}")
                else:
                    current_lines.append(f"Shot 1 [0-{duration}s]: {ln}")
        if current_lines:
            shot_blocks.append("\n".join(current_lines))
    else:
        flat = sanitize_prompt_text(body)
        tokens = _TIMECODE_SPLIT_RE.split(flat)
        if len(tokens) >= 3:
            beat_idx = 0
            i = 0
            while i < len(tokens):
                tok = tokens[i].strip()
                if _TIMECODE_SPLIT_RE.fullmatch(tok):
                    beat_idx += 1
                    beat_desc = tokens[i + 1].strip() if i + 1 < len(tokens) else ""
                    if beat_desc:
                        shot_blocks.append(f"Shot {beat_idx} {tok}: {beat_desc}")
                    i += 2
                else:
                    # Skip redundant leading reference/continuity preamble already placed in REFERENCES / SEQUENCE
                    is_ref_preamble = bool(
                        re.match(r"^(?:Image\s+1|Reference\s+binding|Single\s+continuous)", tok, re.IGNORECASE)
                    )
                    if tok and beat_idx == 0 and not is_ref_preamble:
                        beat_idx += 1
                        shot_blocks.append(f"Shot {beat_idx}: {tok}")
                    i += 1
        if not shot_blocks:
            shot_blocks.append(
                f"Shot 1 [0-{duration}s]:\n"
                f"  - Start frame: Establish the scene framing cleanly before physical action starts.\n"
                f"  - Action: {flat}\n"
                f"  - Ends on: Complete the physical motion cleanly on a clear closing visual beat."
            )

    if explicit_sequence:
        seq_summary = explicit_sequence if explicit_sequence.endswith(".") else f"{explicit_sequence}."
    else:
        has_explicit_cut = bool(
            re.search(r"\b(cut\s+to|one\s+cut|two\s+setups|setup\s+2|reverse\s+shot|cut\s+trigger)\b", body, re.IGNORECASE)
        )
        if has_explicit_cut and len(shot_blocks) > 1:
            seq_summary = (
                f"{duration}s clip organized into {len(shot_blocks)} setups in continuous real time; "
                "execute cuts only on the exact visual cues specified at the end of each shot."
            )
        elif len(shot_blocks) > 1:
            seq_summary = (
                f"{duration}s clip organized as a single continuous take across {len(shot_blocks)} sequential beats "
                "in continuous real time with no unintended cuts."
            )
        else:
            seq_summary = (
                f"{duration}s clip organized as a single continuous take in continuous real time with no unintended cuts."
            )

    return seq_summary, shot_blocks


_VOICE_STYLE_HINT_RE = re.compile(
    r"\b(narrator|storyteller|storytelling|voiceover|voice-over|vocal|spoken|cadence|speaking|accent|delivery|announcer|explainer|pauses)\b",
    re.IGNORECASE,
)


def _extract_non_vocal_audio_style(*candidates: str) -> str:
    """Return musical/ambient audio style for Omni video SOUND blocks, skipping narrator voice-delivery prompts."""
    for raw in candidates:
        cleaned = sanitize_prompt_text(raw or "").rstrip(".")
        if not cleaned:
            continue
        if _VOICE_STYLE_HINT_RE.search(cleaned):
            continue
        return cleaned
    return ""


_TEMPORAL_CUT_TERM_RE = re.compile(
    r"\b(?:cut\s+transitions?|jump\s+cuts?|eyeline\s+cuts?|eye-line\s+cuts?|hard\s+cuts?|quick\s+cuts?|"
    r"rhythmic\s+cuts?|clean\s+cuts?|snap\s+cuts?|scene\s+cuts?|editorial\s+cuts?|cuts|transitions?|dissolves?|montages?)\b",
    re.IGNORECASE,
)
_EXPLICIT_NO_CUT_RE = re.compile(r"\b(?:zero|no|without)\s+(?:unintended\s+)?(?:jump\s+)?(?:cuts?|transitions?)\b", re.IGNORECASE)


def sanitize_continuous_temporal_style(text: str) -> str:
    """Strip edit-cut/transition phrases from a Temporal Style prompt so single-take Omni clips never jump-cut."""
    cleaned = sanitize_prompt_text(text or "").rstrip(".")
    if not cleaned:
        return ""
    if not _TEMPORAL_CUT_TERM_RE.search(cleaned):
        return cleaned

    # Split into comma/semicolon clauses and drop clauses that ask for cuts or transitions
    # (while preserving explicit negative guards like "zero cuts" or "no jump cuts").
    raw_clauses = [c.strip() for c in re.split(r"[,;]+", cleaned) if c.strip()]
    kept: list[str] = []
    removed_any = False
    for clause in raw_clauses:
        if _TEMPORAL_CUT_TERM_RE.search(clause) and not _EXPLICIT_NO_CUT_RE.search(clause):
            # If the clause combines valid motion with "and ... cut transitions", preserve the valid prefix before "and/with"
            sub = re.split(r"\s+(?:and|with)\s+(?=[^,]*\b(?:cut|cuts|transitions?|dissolves?|montages?)\b)", clause, maxsplit=1, flags=re.IGNORECASE)
            if len(sub) == 2 and sub[0].strip() and not _TEMPORAL_CUT_TERM_RE.search(sub[0]):
                kept.append(sub[0].strip())
            removed_any = True
        else:
            kept.append(clause)

    result = ", ".join(kept).strip(" ,;-")
    result = re.sub(r"\s+(?:and|with)\s*$", "", result, flags=re.IGNORECASE).strip(" ,;-")
    if not result:
        return "Smooth unhurried continuous camera motion with rigid world-lock and a deliberate camera stopping cue"
    if removed_any and "continuous" not in result.lower() and "unbroken" not in result.lower():
        result = f"{result}, unfolding in one smooth unbroken continuous take"
    return result


def compile_temporal_style_video_prompt(
    temporal_prompt: str,
    *,
    duration_sec: int = 4,
    has_visual_reference_image: bool = False,
    visual_prompt: str = "",
    audio_prompt: str = "",
) -> str:
    """Compile a Step 2 Temporal Style preview video prompt using the strict 4-part structure."""
    clean_temporal = sanitize_continuous_temporal_style(temporal_prompt)
    clean_visual = sanitize_prompt_text(visual_prompt)
    clean_audio = _extract_non_vocal_audio_style(audio_prompt)

    ref_lines: list[str] = ["REFERENCES"]
    if has_visual_reference_image:
        ref_lines.append(
            "- Use the first image as the Master Style Key locking visual medium, texture, lighting, lens depth, "
            "and color palette without copying unrelated foreground objects."
        )
    elif clean_visual:
        ref_lines.append(f"- Visual style anchor (text-defined): {clean_visual}.")
    else:
        ref_lines.append("- Visual style anchor: Clean atmospheric cinematic showcase.")

    seq_lines = [
        "SEQUENCE",
        f"- {duration_sec}s single continuous unbroken take in real time with ZERO cuts, ZERO jump cuts, ZERO scene switches, and ZERO transitions, designed strictly as an in-shot temporal motion study.",
        f"- Temporal style (in-shot camera trajectory, cadence & pacing): {clean_temporal}.",
        "- Motion discipline & rigid world-lock: Separate camera movement from world stability so all architecture, furniture, and untouched resting props stay rigidly anchored in world space with natural parallax (zero sliding, warping, morphing, or abrupt cuts), ending on a deliberate camera stopping cue.",
    ]

    shot_lines = [
        "EACH SHOT",
        f"- Shot 1 [0-{duration_sec}s]:",
        "  - Start frame: Open on a single coherent atmospheric composition matching the visual style with steady baseline framing and all scenery and resting props firmly grounded in place.",
        f"  - Action: Execute one unbroken continuous camera move demonstrating this motion cadence and pacing rhythm: {clean_temporal}. Keep every stationary object rigidly anchored in world space with zero mid-clip cuts or camera resets.",
        "  - Ends on: The camera glides cleanly to its deliberate stopping cue and holds smoothly on the final settled composition.",
    ]

    sound_lines = [
        "SOUND",
        f"- Audio timeline (in the exact order heard): {clean_audio or 'Subtle atmospheric room tone and gentle environmental ambience synced to the camera motion, fading softly as the shot settles.'}",
        "- No spoken dialogue. No voiceover narration.",
    ]

    return "\n\n".join(
        [
            "\n".join(ref_lines),
            "\n".join(seq_lines),
            "\n".join(shot_lines),
            "\n".join(sound_lines),
        ]
    )


def compile_character_reel_video_prompt(
    project: dict[str, Any],
    asset: dict[str, Any],
    *,
    duration_sec: int = 3,
    has_style_reference_image: bool = False,
    has_portrait_image: bool = False,
) -> str:
    """Compile a strict 4-part, zero-jump-cut 3s-5s Flow-style Living Character Reference Video prompt for Gemini Omni."""
    dur = max(3, min(5, int(duration_sec or 3)))
    name = sanitize_prompt_text(asset.get("name") or "Character")
    desc = sanitize_prompt_text(asset.get("description") or asset.get("visual_prompt") or "")[:300]
    cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
    acting_style = sanitize_prompt_text(cprof.get("acting_style") or "").rstrip(".")
    style_cfg = project.get("style_config") if isinstance(project.get("style_config"), dict) else {}
    vis_cfg = style_cfg.get("visual") if isinstance(style_cfg.get("visual"), dict) else {}
    vis_prompt = sanitize_prompt_text(
        vis_cfg.get("prompt") or (project.get("style_guide") or {}).get("visual_style") or ""
    )[:260]

    ref_lines: list[str] = ["REFERENCES"]
    bindings: list[str] = []
    if has_style_reference_image and has_portrait_image:
        bindings.append("the first image as the Master Style Key locking rendering medium, lighting, texture, and palette")
        bindings.append(
            f"the second image for character {name} — locks exact face, hair, proportions, and costume ({desc})"
        )
    elif has_portrait_image:
        bindings.append(
            f"the first image for character {name} — locks exact face, hair, proportions, and costume ({desc})"
        )
    elif has_style_reference_image:
        bindings.append("the first image as the Master Style Key locking rendering medium, lighting, and palette")

    if bindings:
        ref_lines.append("- Image reference binding: Use " + "; ".join(bindings) + ".")
    if vis_prompt and not has_style_reference_image:
        ref_lines.append(f"- Visual style direction: {vis_prompt}.")

    seq_lines = [
        "SEQUENCE",
        f"- {dur}s single continuous unbroken character showcase take in real time with ZERO cuts, ZERO jump cuts, and ZERO camera resets.",
        "- Locked-off static medium close-up studio camera at eye level so all motion belongs purely to the character's subtle head turn, gaze, blinking, and calm breathing.",
        "- Rigid world-lock: the clean studio backdrop, lighting, and costume geometry remain 100% stable with zero morphing, zero extra people, and zero on-screen text.",
    ]

    shot_lines = [
        "EACH SHOT",
    ]
    if acting_style:
        shot_lines.append(
            f"- Character acting & physicality ({name}): {acting_style} — express this posture, gaze rhythm, and micro-mannerism naturally inside the showcase turn."
        )
    shot_lines.extend(
        [
            f"- Shot 1 [0-{dur}s]:",
            f"  - Start frame: Centered medium close-up of {name} standing calmly against an uncluttered neutral backdrop matching the Master Style Key, facing gently forward with authentic posture.",
            (
                f"  - Action: {name} blinks naturally, turns their head smoothly from a slight left 3/4 angle across center to a slight right 3/4 angle showing authentic facial features, hair movement, and subtle physicality matching how {name} acts ({acting_style}) while keeping studio background steady."
                if acting_style
                else f"  - Action: {name} blinks naturally, turns their head smoothly from a slight left 3/4 angle across center to a slight right 3/4 angle showing authentic facial features, hair movement, and subtle warmth in expression while keeping torso and studio background steady."
            ),
            f"  - Ends on: {name} settles smoothly back toward center eye-level gaze holding calmly on the final frame.",
        ]
    )

    sound_lines = [
        "SOUND",
        "- Audio timeline (in the exact order heard): Quiet studio room tone and subtle fabric rustle only.",
        "- No spoken dialogue. No voiceover narration.",
    ]

    return "\n\n".join(
        [
            "\n".join(ref_lines),
            "\n".join(seq_lines),
            "\n".join(shot_lines),
            "\n".join(sound_lines),
        ]
    )


def compile_scene_prompt(
    project: dict[str, Any],
    scene: dict[str, Any],
    style_key_asset: Optional[dict[str, Any]],
    scene_assets: list[dict[str, Any]],
    active_rules: list[dict[str, Any]],
    *,
    previous_scene: Optional[dict[str, Any]] = None,
) -> CompiledScenePrompt:
    """Compile an Omni 1.2 Flash video prompt strictly in the 4-part REFERENCES / SEQUENCE / EACH SHOT / SOUND structure."""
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

    # Build ordered image slots (respecting Omni's 6-image limit).
    # Characters with BOTH Portrait + Full Body bind both images whenever spare slots remain!
    spare_slots = max(0, MAX_OMNI_REFERENCE_IMAGES - len(ordered_assets))
    slot_entries: list[tuple[Optional[str], str]] = []

    for asset in ordered_assets:
        ordered_asset_ids.append(asset["id"])
        kind = asset.get("kind", "asset")
        desc = sanitize_prompt_text(asset.get("description", ""))[:140]

        if kind == "character":
            cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
            portrait_mid = cprof.get("portrait_media_id") or asset.get("media_id")
            full_body_mid = cprof.get("full_body_media_id")
            has_both = bool(portrait_mid and full_body_mid and full_body_mid != portrait_mid)

            if has_both and spare_slots > 0:
                spare_slots -= 1
                slot_entries.append(
                    (
                        portrait_mid,
                        f"for character {asset['name']} (Portrait) — locks exact face, eyes, hair, and facial expression ({desc})",
                    )
                )
                slot_entries.append(
                    (
                        full_body_mid,
                        f"for character {asset['name']} (Full Body) — locks head-to-toe silhouette, proportions, complete wardrobe, and footwear",
                    )
                )
            elif full_body_mid:
                slot_entries.append(
                    (
                        full_body_mid,
                        f"for character {asset['name']} (Full Body) — locks face, proportions, and complete wardrobe ({desc})",
                    )
                )
            else:
                if not portrait_mid:
                    warnings.append(f"Asset '{asset['name']}' has no generated image yet.")
                slot_entries.append(
                    (
                        portrait_mid,
                        f"for character {asset['name']} — locks face, proportions, and costume ({desc})",
                    )
                )
        elif kind == "style_key":
            mid = asset.get("media_id")
            if not mid:
                warnings.append(f"Asset '{asset['name']}' has no generated image yet.")
            slot_entries.append(
                (
                    mid,
                    "as the Master Style Key locking texture, lighting, lens depth, and color palette",
                )
            )
        elif kind == "location":
            mid = asset.get("media_id")
            if not mid:
                warnings.append(f"Asset '{asset['name']}' has no generated image yet.")
            slot_entries.append(
                (
                    mid,
                    f"for location {asset['name']} — establishes where the camera stands and what is visible in the set ({desc})",
                )
            )
        else:
            mid = asset.get("media_id")
            if not mid:
                warnings.append(f"Asset '{asset['name']}' has no generated image yet.")
            slot_entries.append(
                (
                    mid,
                    f"for hero prop {asset['name']} — locks exact object design, scale, and material ({desc})",
                )
            )

    for idx, (mid, clause_body) in enumerate(slot_entries[:MAX_OMNI_REFERENCE_IMAGES]):
        if mid:
            ordered_media_ids.append(mid)
        ordinal = ORDINALS[idx] if idx < len(ORDINALS) else f"#{idx + 1}"
        binding_clauses.append(f"the {ordinal} image {clause_body}")

    duration = int(scene.get("duration_sec") or 10)
    style_guide = project.get("style_guide") or {}
    raw_cfg = project.get("style_config")
    style_setup = (
        raw_cfg
        if isinstance(raw_cfg, dict) and raw_cfg
        else (style_guide.get("style_setup") if isinstance(style_guide.get("style_setup"), dict) else {})
    )
    vis_setup = style_setup.get("visual") if isinstance(style_setup.get("visual"), dict) else {}
    tmp_setup = style_setup.get("temporal") if isinstance(style_setup.get("temporal"), dict) else {}

    # ==================== 1. REFERENCES ====================
    ref_section: list[str] = ["REFERENCES"]
    if binding_clauses:
        ref_section.append(
            "- Image reference binding (every reference has one explicit job): Use "
            + "; ".join(binding_clauses)
            + ". Use all provided images strictly as style, spatial, character, and prop references rather than literal starting frames."
        )

    # Natural-language video reference binding (Visual Style, Temporal Style, and Flow-style Character Reference Videos)
    max_ref_vids = MAX_OMNI_REFERENCE_VIDEOS_LONG if duration > 10 else MAX_OMNI_REFERENCE_VIDEOS_SHORT
    video_ref_entries: list[tuple[str, str]] = []
    vis_is_video = vis_setup.get("media_kind") == "video" or vis_setup.get("source_type") == "video"
    vis_video_id = vis_setup.get("media_id") if vis_is_video else None
    tmp_use_vid = tmp_setup.get("use_video_reference", True)
    tmp_is_video = tmp_setup.get("media_kind") == "video" or (tmp_use_vid and bool(tmp_setup.get("media_id")))
    tmp_video_id = tmp_setup.get("media_id") if (tmp_is_video and tmp_use_vid) else None

    if vis_video_id and tmp_video_id and (tmp_setup.get("shared_with_visual") or vis_video_id == tmp_video_id):
        video_ref_entries.append(
            (
                vis_video_id,
                "to lock both visual style (texture, color palette, lighting) and temporal style (camera motion, animation cadence, pacing) without copying its specific subjects",
            )
        )
    elif vis_video_id and tmp_video_id:
        if max_ref_vids >= 2:
            video_ref_entries.append(
                (
                    vis_video_id,
                    "for visual style (texture, color palette, lighting) without copying its subjects",
                )
            )
            video_ref_entries.append(
                (
                    tmp_video_id,
                    "strictly for temporal style (camera movement, motion cadence, pacing, and rhythm) without copying its subjects",
                )
            )
        else:
            video_ref_entries.append(
                (
                    tmp_video_id,
                    "strictly for temporal style (camera movement, motion cadence, pacing, and rhythm) without copying its subjects",
                )
            )
            warnings.append(
                f"Clip duration is {duration}s (Gemini Omni 1.2 Flash supports at most 1 reference video for 11s-15s clips); "
                "using Visual Style keyframe image alongside the Temporal Style reference video."
            )
    elif vis_video_id:
        video_ref_entries.append(
            (
                vis_video_id,
                "for visual style (texture, color palette, lighting) without copying its subjects",
            )
        )
    elif tmp_video_id:
        video_ref_entries.append(
            (
                tmp_video_id,
                "strictly for temporal style (camera movement, motion cadence, pacing, and rhythm) without copying its subjects",
            )
        )

    # Attach Flow-style Character Reference Videos (3s living character personas) within Omni's ref-video slot cap
    seen_vid_ids = {vid for vid, _ in video_ref_entries}
    for asset in unique_scene_assets:
        if asset.get("kind") != "character":
            continue
        cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
        char_vid_id = cprof.get("character_video_media_id")
        if not char_vid_id or not cprof.get("use_video_reference", True) or char_vid_id in seen_vid_ids:
            continue
        if len(video_ref_entries) >= max_ref_vids:
            warnings.append(
                f"Character '{asset['name']}' 3s video reference deferred on {duration}s clip "
                f"(Omni limit: {max_ref_vids} ref video(s)); portrait image reference remains active."
            )
            continue
        seen_vid_ids.add(char_vid_id)
        video_ref_entries.append(
            (
                char_vid_id,
                f"for character {asset['name']} — locks 3D facial likeness, hair, expression, and natural movement across angles without copying its studio backdrop",
            )
        )

    ordered_video_media_ids = [vid for vid, _ in video_ref_entries]
    video_binding_clauses: list[str] = []
    for v_idx, (_vid, job_desc) in enumerate(video_ref_entries):
        if len(video_ref_entries) == 1:
            video_binding_clauses.append(f"the reference video {job_desc}")
        else:
            ord_lbl = ORDINALS[v_idx] if v_idx < len(ORDINALS) else f"#{v_idx + 1}"
            video_binding_clauses.append(f"the {ord_lbl} reference video {job_desc}")

    if video_binding_clauses:
        ref_section.append("- Video reference binding: Use " + "; ".join(video_binding_clauses) + ".")

    # Voice reference locks for speaking characters (@<Voice Name>) & off-screen narrator voiceover overlay
    raw_action = scene.get("action_prompt") or scene.get("beat_summary") or ""
    narration_text = sanitize_prompt_text(scene.get("narration_text") or "")
    audio_setup = style_setup.get("audio") if isinstance(style_setup.get("audio"), dict) else {}

    char_voice_entries: list[tuple[str, str, str]] = []
    for asset in unique_scene_assets:
        if asset.get("kind") != "character":
            continue
        cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
        base_v = str(cprof.get("base_voice") or "").strip()
        v_name = sanitize_prompt_text(cprof.get("voice_name") or "")
        if not v_name and base_v:
            v_name = f"{sanitize_prompt_text(asset.get('name') or 'Character')} {base_v}"
        if v_name:
            v_desc = _describe_voice_acoustics(base_v, str(cprof.get("performance_style") or ""))
            char_voice_entries.append((sanitize_prompt_text(asset.get("name") or "Character"), v_name, v_desc))

    has_char_dialogue = _scene_has_character_dialogue(raw_action, [vn for _, vn, _ in char_voice_entries])
    has_narration_overlay = bool(narration_text)

    if has_char_dialogue and char_voice_entries:
        v_clauses = [f"@{v_name} for {c_name} ({v_desc})" for c_name, v_name, v_desc in char_voice_entries]
        ref_section.append("- Character voice references: Use " + "; ".join(v_clauses) + ".")

    narrator_voice = (
        str(audio_setup.get("voice") or project.get("narrator_voice") or style_guide.get("suggested_narrator_voice") or "Charon").strip()
    )
    narrator_delivery = sanitize_prompt_text(
        str(audio_setup.get("prompt") or project.get("narrator_style") or style_guide.get("narrator_tone") or "")
    ).rstrip(".")
    narrator_acoustics = _describe_voice_acoustics(narrator_voice, narrator_delivery)
    if has_narration_overlay:
        ref_section.append(
            f"- Off-screen narrator voice reference (VOICE ONLY — NEVER ON SCREEN): Use @Narrator {narrator_voice} "
            f"({narrator_acoustics}) strictly as a disembodied voiceover overlay layered over the visuals; "
            "NEVER depict a narrator, storyteller host, talking head, or extra figure in the video frame."
        )

    vis_is_uploaded_media = vis_setup.get("source_type") in ("image", "video") and bool(vis_setup.get("media_id"))
    vis_analysis = vis_setup.get("analysis") if isinstance(vis_setup.get("analysis"), dict) else {}
    vis_dna = sanitize_prompt_text(vis_analysis.get("style_summary", "")).rstrip(".")
    medium = sanitize_prompt_text(vis_setup.get("prompt", "") or style_guide.get("visual_style", ""))
    palette = sanitize_prompt_text(style_guide.get("color_palette", ""))
    camera = sanitize_continuous_temporal_style(style_guide.get("camera_language", ""))
    if vis_is_uploaded_media and vis_dna:
        ref_section.append(f"- Extracted visual style DNA: {vis_dna}.")
    elif not vis_is_uploaded_media and (medium or palette or camera):
        guide_bits = [b.rstrip(".") for b in (medium, palette, camera) if b]
        ref_section.append("- Visual direction: " + ". ".join(guide_bits) + ".")

    # ==================== 2. SEQUENCE ====================
    seq_summary, shot_blocks = _extract_sequence_and_shots(raw_action, duration)
    raw_temporal_dir = tmp_setup.get("prompt", "") or style_guide.get("temporal_style", "")
    is_single_take = "no unintended cuts" in seq_summary.lower() or "single continuous" in seq_summary.lower()
    temporal_dir = (
        sanitize_continuous_temporal_style(raw_temporal_dir)
        if is_single_take
        else sanitize_prompt_text(raw_temporal_dir)
    ).rstrip(".")
    tmp_analysis = tmp_setup.get("analysis") if isinstance(tmp_setup.get("analysis"), dict) else {}
    tmp_dna = sanitize_prompt_text(tmp_analysis.get("motion_summary", "")).rstrip(".")
    playbook_dir = sanitize_prompt_text(get_playbook_compiler_directive(project.get("pacing_template", ""))).rstrip(".")

    seq_section: list[str] = [
        "SEQUENCE",
        f"- Shot plan: {seq_summary}",
    ]
    if temporal_dir:
        seq_section.append(f"- Temporal style (motion, camera & pacing): {temporal_dir}.")
    if tmp_dna:
        seq_section.append(f"- Extracted temporal motion DNA: {tmp_dna}.")
    if playbook_dir:
        seq_section.append(f"- Playbook direction: {playbook_dir}.")
    if previous_scene:
        prev_qa = previous_scene.get("qa_report") if isinstance(previous_scene.get("qa_report"), dict) else {}
        prev_end = sanitize_prompt_text(prev_qa.get("observed_end_state", "")).rstrip(".")
        if prev_end:
            seq_section.append(f"- Continuity handoff from Scene {previous_scene.get('scene_index', '?')}: {prev_end}.")
    seq_section.append(
        "- Motion discipline & rigid world-lock: One dominant physical action per shot; separate camera movement from "
        "world stability so all architecture, furniture, and untouched resting props stay rigidly anchored in world space "
        "with natural parallax (zero sliding, floating, or unmotivated prop drift when a character approaches or the camera moves). "
        "Every object movement must have a visible physical cause (character hand/foot contact or named force like wind), "
        "keep camera simpler than complex body/hand motion, and obey each camera stopping cue."
    )

    # ==================== 3. EACH SHOT ====================
    shot_section: list[str] = ["EACH SHOT"]
    acting_entries: list[tuple[str, str]] = []
    for asset in unique_scene_assets:
        if asset.get("kind") != "character":
            continue
        cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
        acting_text = sanitize_prompt_text(cprof.get("acting_style") or "").rstrip(".")
        if acting_text:
            acting_entries.append((sanitize_prompt_text(asset.get("name") or "Character"), acting_text))
    for char_name, acting_text in acting_entries:
        shot_section.append(
            f"- Character acting & physicality ({char_name}): {acting_text} — shape {char_name}'s posture, footsteps, gestures, and reactions in the shots below accordingly."
        )
    if len(acting_entries) >= 2:
        names_str = ", ".join(n for n, _ in acting_entries)
        shot_section.append(
            f"- Multi-character physical contrast: Keep {names_str} physically distinct in posture, movement tempo, and gesture scale so they never animate as synchronized clones."
        )
    if not any("Start frame:" in b for b in shot_blocks):
        shot_section.append(
            "- For every beat below: establish what is already in frame at the start, animate concrete step-by-step "
            "physical actions in order (never static posing), and end cleanly on the exact closing visual cue."
        )
    for blk in shot_blocks:
        shot_section.append(blk)

    if has_narration_overlay:
        shot_section.append(
            "- Off-screen narrator voiceover overlay (VOICE ONLY — narrator NEVER appears on screen; keep on-screen "
            f'characters\' mouths closed unless speaking their own explicit dialogue): Spoken over the visuals using '
            f'@Narrator {narrator_voice} ({narrator_acoustics}): "{narration_text}"'
        )

    on_screen = sanitize_prompt_text(scene.get("on_screen_text") or "")
    if on_screen:
        shot_section.append(
            f'- On-screen title text: Render crisp, legible tactile lettering matching the Style Key that reads verbatim: "{on_screen}".'
        )

    # ==================== 4. SOUND ====================
    # Keep non-vocal score/ambience separate from narrator vocal-delivery direction.
    global_audio_style = _extract_non_vocal_audio_style(
        audio_setup.get("prompt", ""),
        audio_setup.get("soundscape_hint", ""),
        style_guide.get("audio_style", ""),
    )
    audio_text = sanitize_prompt_text(
        scene.get("audio_prompt") or "Subtle environment ambience and tactile foley cues ordered with the visual beats."
    ).rstrip(".")

    sound_section: list[str] = [
        "SOUND",
        f"- Audio timeline (in the exact order heard): {audio_text}.",
    ]
    if global_audio_style:
        sound_section.append(f"- Overall audio & music style: {global_audio_style}.")

    if has_char_dialogue or has_narration_overlay:
        voice_mix_parts: list[str] = []
        if has_char_dialogue:
            voice_mix_parts.append(
                "On-screen character dialogue uses each speaker's locked @<Voice Name> acoustic profile with crisp lip-sync, "
                "clean turn-taking (brief pause between speakers, silent reactive listener), and zero voice swapping."
            )
        if has_narration_overlay:
            voice_mix_parts.append(
                f"Off-screen narration overlay speaks cleanly in @Narrator {narrator_voice} ({narrator_acoustics}) "
                "strictly as disembodied voiceover (never showing a narrator visually)."
            )
        voice_mix_parts.append(
            "Gently duck diegetic foley and non-vocal music beneath spoken lines; zero unintended background chatter or gibberish."
        )
        sound_section.append("- Voice & dialogue mix: " + " ".join(voice_mix_parts))
    else:
        sound_section.append(
            "- Sound timing & clean voice bed: Place each foley or ambient cue next to the matching visual beat and leave quiet pauses where emotional reactions land. No spoken dialogue. No voiceover narration."
        )

    enabled_rules = [r for r in active_rules if r.get("enabled", True)]
    if has_char_dialogue or has_narration_overlay:
        # Filter out legacy speech-prohibiting guardrails so they never contradict explicit character dialogue or narration overlays
        enabled_rules = [
            r
            for r in enabled_rules
            if "no spoken dialogue" not in str(r.get("rule_instruction") or "").lower()
            and "no voiceover narration" not in str(r.get("rule_instruction") or "").lower()
        ]
    if enabled_rules:
        guardrail_lines = [sanitize_prompt_text(r["rule_instruction"]) for r in enabled_rules[:14]]
        sound_section.append("- Production guardrails: " + " | ".join(guardrail_lines))

    compiled = "\n\n".join(
        [
            "\n".join(ref_section),
            "\n".join(seq_section),
            "\n".join(shot_section),
            "\n".join(sound_section),
        ]
    )
    return CompiledScenePrompt(
        compiled_prompt=compiled,
        ordered_asset_ids=ordered_asset_ids,
        ordered_media_ids=ordered_media_ids,
        applied_rule_count=len(enabled_rules),
        warnings=warnings,
        ordered_video_media_ids=ordered_video_media_ids,
    )
