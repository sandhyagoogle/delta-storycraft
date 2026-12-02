"""Stage 2 & 3 Asset Foundry (Nano Banana Pro — gemini-3-pro-image) and Automated Multimodal Vision QA Gate."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from app.config import (
    ALLOWED_NARRATOR_VOICES,
    MAX_OMNI_REFERENCE_IMAGES,
    MODEL_PLANNER,
    MODEL_VISION_QA,
    get_settings,
)
from app.db import db
from app.services.assembler import render_mock_temporal_style_mp4
from app.services.gemini_client import gemini_service
from app.services.mock_provider import mock_vision_qa, render_mock_image, render_mock_tts_wav
from app.services.prompt_compiler import compile_character_reel_video_prompt, sanitize_rai_visual_hazards
from app.services.skill_registry import (
    get_asset_kind_directive,
    get_character_acting_skill_text,
    get_core_skill_text,
    get_rai_safety_skill_text,
    get_trademark_adaptation_skill_text,
    get_video_qa_skill_text,
)
from app.services.storage import get_media_storage
from app.services.style_studio import analyze_visual_style_reference, get_normalized_style_config

logger = logging.getLogger("storycraft.foundry")

_FULL_BODY_PHRASE_RE = re.compile(
    r"\b(?:one\s+|a\s+)?(?:single\s+)?full[-\s]?body\s+(?:front[-\s]?(?:three[-\s]?quarter|3/4)\s+|standing\s+)?(?:character\s+)?(?:portrait|view|figure|shot)?\b|\bhead[-\s]?to[-\s]?toe\b",
    re.IGNORECASE,
)
_CLOSE_UP_PHRASE_RE = re.compile(
    r"\b(?:tight\s+)?(?:close[-\s]?up\s+)?head[-\s]?and[-\s]?shoulders\s*(?:front[-\s]?(?:three[-\s]?quarter|3/4)\s+)?(?:portrait|crop|view)?\b",
    re.IGNORECASE,
)
# Only strip clean sentence/clause-bounded legacy medium preambles — NEVER slice mid-word!
_LEGACY_STYLE_META_RE = re.compile(
    r"(?:^|(?<=:\s)|(?<=\.\s))"
    r"(?:rendered\s+in\s+the\s+exact\s+|richly\s+textured\s+|hand[-\s]?painted\s+|painterly\s+)"
    r"[^.;:\n]{0,180}?\b(?:image\s*1|step\s*2\s+(?:visual\s+)?style(?:\s+reference)?|visual\s+style\s+reference|style\s+reference)\b"
    r"[^.;:\n]{0,40}[.;:]\s*",
    re.IGNORECASE,
)
_CORRUPT_PORTRAIT_FRAGMENT_RE = re.compile(
    r":\s*(?:rter\b|ter\b|er\b|of\s+a\b|richly\s+textured\s+of\b|rendered\s+in\s+the\s+exact\b)",
    re.IGNORECASE,
)
_SHOWCASE_SCENE_CUT_RE = re.compile(
    r"(?:\s*:\s*|\s+(?:inside\s+(?:a|an|the)|set\s+in\s+(?:a|an|the)|depicting\s+(?:a|an|the)|featuring\s+(?:a|an|the)|overlooking\s+(?:a|an|the)|showing\s+(?:a|an|the))\b).*$",
    re.IGNORECASE,
)


def _strip_showcase_scene_nouns(step2_prompt: str) -> str:
    """Keep ONLY transferable medium/palette/lighting style phrasing from a Step 2 prompt, dropping showcase scenes."""
    text = re.sub(r"\s+", " ", (step2_prompt or "")).strip()
    if not text:
        return ""
    trimmed = _SHOWCASE_SCENE_CUT_RE.sub("", text).strip(" ,;:-")
    # Only keep the trimmed prefix if it's still meaningful (>= 18 chars); otherwise drop scene-heavy prose
    return trimmed if len(trimmed) >= 18 else ""


def _format_style_dna_text(analysis: dict[str, Any] | None) -> str:
    """Format subject-free Visual Style DNA extracted from the actual Step 2 Master Style Key image."""
    if not isinstance(analysis, dict):
        return ""
    bits: list[str] = []
    summary = str(analysis.get("style_summary") or "").strip().rstrip(".")
    medium = str(analysis.get("medium_and_texture") or "").strip().rstrip(".")
    palette = str(analysis.get("dominant_palette") or "").strip().rstrip(".")
    lighting = str(analysis.get("lighting_setup") or "").strip().rstrip(".")
    if summary:
        bits.append(summary)
    elif medium:
        bits.append(f"Medium & texture: {medium}")
    if medium and medium.lower() not in summary.lower():
        bits.append(f"Medium: {medium}")
    if palette and palette.lower() not in summary.lower():
        bits.append(f"Palette: {palette}")
    if lighting and lighting.lower() not in summary.lower():
        bits.append(f"Lighting: {lighting}")
    return ". ".join(bits[:3]) + ("." if bits else "")


def _sanitize_asset_subject_prompt(raw: str, kind: str, *, view: str = "default") -> str:
    """Strip legacy meta-style preambles and contradictory framing phrases from subject prompts."""
    text = re.sub(r"\s+", " ", (raw or "")).strip()
    if not text:
        return ""
    # Strip stale "matching Image 1's brushwork..." preambles left by older QA patches
    cleaned = _LEGACY_STYLE_META_RE.sub("", text).strip(" ,;:-")
    if kind == "character" and view == "portrait":
        cleaned = _FULL_BODY_PHRASE_RE.sub("", cleaned)
    elif kind == "character" and view == "full_body":
        cleaned = _CLOSE_UP_PHRASE_RE.sub("", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;:-")
    # Clean doubled prefix like "Close-up head-and-shoulders portrait of Harry: : ..."
    cleaned = re.sub(r":\s*[:.,;-]+", ":", cleaned).strip(" ,;:-")
    cleaned = sanitize_rai_visual_hazards(cleaned)
    return cleaned if len(cleaned) >= 12 else sanitize_rai_visual_hazards(text)


def _ensure_visual_style_dna(
    project: dict[str, Any],
    visual_cfg: dict[str, Any],
    style_ref_bytes: tuple[bytes, str] | None,
) -> dict[str, Any] | None:
    """Guarantee an active Step 2 Master Style Key image has cached subject-free Visual Style DNA."""
    existing = visual_cfg.get("analysis")
    if isinstance(existing, dict) and (existing.get("style_summary") or existing.get("medium_and_texture")):
        return existing
    if not style_ref_bytes or get_settings().is_mock_mode:
        return existing if isinstance(existing, dict) else None
    try:
        analyzed = analyze_visual_style_reference(style_ref_bytes[0], style_ref_bytes[1])
        if analyzed:
            visual_cfg["analysis"] = analyzed
            # Cache into project.style_config_json so subsequent assets reuse it with zero extra latency
            cfg = get_normalized_style_config(project)
            cfg["visual"]["analysis"] = analyzed
            db.update_project_fields(project["id"], style_config_json=json.dumps(cfg))
            project["style_config"] = cfg
            return analyzed
    except Exception as exc:
        logger.warning("Could not cache Visual Style DNA: %s", exc)
    return None


def _qa_rank(report: dict[str, Any]) -> tuple[int, int, int]:
    """Rank QA outcomes so auto-healing always keeps the cleanest render (pass > warn > fail, clean axes, higher score)."""
    order = {"pass": 2, "warn": 1, "fail": 0}
    status_rank = order.get(str(report.get("status") or "fail").lower(), 0)
    if report.get("multi_perspective_detected"):
        status_rank = min(status_rank, 0)
    axes_score = sum(
        order.get(str(report.get(k) or "pass").lower(), 1)
        for k in ("identity_status", "style_status", "framing_status", "stray_figures_status", "rai_safety_status")
    )
    score = int(report.get("style_consistency_score") or 0)
    return (status_rank, axes_score, score)


def _needs_auto_heal(report: dict[str, Any]) -> bool:
    """Return True whenever Vision QA caught ANY actionable fail/warn defect worth 1 automatic self-healing retry."""
    if not isinstance(report, dict):
        return False
    return (
        report.get("status") in ("fail", "warn")
        or bool(report.get("multi_perspective_detected"))
        or any(
            report.get(k) in ("fail", "warn")
            for k in ("identity_status", "style_status", "framing_status", "stray_figures_status", "rai_safety_status")
        )
    )


def _is_celebrity_likeness_qa_fail(report: dict[str, Any]) -> bool:
    """Return True when Vision QA flagged a recognizable real celebrity/actor/public-figure likeness."""
    if not isinstance(report, dict):
        return False
    blob = " ".join(
        [str(report.get("summary") or ""), *[str(i) for i in (report.get("issues") or [])]]
    ).lower()
    has_likeness_cue = any(
        tok in blob
        for tok in (
            "celebrity",
            "actor",
            "actress",
            "politician",
            "public figure",
            "prominent-individual",
            "prominent individual",
            "likeness of",
            "resembles a recognizable real",
            "near-identical likeness",
        )
    )
    if report.get("rai_safety_status") == "fail" and has_likeness_cue:
        return True
    if report.get("status") == "fail" and has_likeness_cue:
        return True
    return False


def _sanitize_heal_issue_text(text: str) -> str:
    """Strip named real actors/celebrities from QA issue strings to avoid pink-elephant prompt reinforcement."""
    if not text:
        return ""
    cleaned = re.sub(
        r"\(\s*[A-Z][a-z]+(?:\s+[A-Z][a-z.'-]+){1,3}\s*\)",
        "(a recognizable real person)",
        text,
    )
    cleaned = re.sub(
        r"\b((?:actor|actress|celebrity|politician|star|likeness of|resembles|resembling)\s+)[A-Z][a-z]+(?:\s+[A-Z][a-z.'-]+){1,3}\b",
        r"\1a recognizable real person",
        cleaned,
    )
    return cleaned


def _build_heal_prompt(base_compiled_prompt: str, qa_report: dict[str, Any], kind: str, *, view: str = "default") -> str:
    """Append surgical QA-driven corrections to the compiled prompt for 1 automatic self-healing retry."""
    raw_issues = [str(i).strip() for i in (qa_report.get("issues") or []) if str(i).strip()][:4]
    issues = [_sanitize_heal_issue_text(i) for i in raw_issues]
    summary = _sanitize_heal_issue_text(str(qa_report.get("summary") or "").strip())
    issue_blob = f"{summary} {' '.join(issues)}".lower()
    raw_patch = str(qa_report.get("suggested_prompt_patch") or "").strip()
    clean_patch = _sanitize_asset_subject_prompt(_sanitize_heal_issue_text(raw_patch), kind, view=view) if raw_patch else ""
    fixes: list[str] = []
    if issues:
        fixes.append("DEFECTS TO ELIMINATE 100%: " + "; ".join(issues))
    elif summary and qa_report.get("status") != "pass":
        fixes.append(f"DEFECT TO ELIMINATE 100%: {summary}")
    if clean_patch:
        fixes.append(f"REFINED SUBJECT DIRECTION: {clean_patch[:520]}")
    if qa_report.get("multi_perspective_detected"):
        fixes.append(
            "CRITICAL SINGLE-VIEW FIX: Render ONE enclosed continuous perspective only — ZERO cutaway walls, "
            "ZERO exterior staircase/hallway beside an interior room, ZERO split-screen, ZERO turnaround lineup."
        )
    if qa_report.get("framing_status") in ("fail", "warn") or any(
        k in issue_blob for k in ("clip", "crop", "headroom", "top edge", "hat", "cap", "tight")
    ):
        fixes.append(
            "CRITICAL HEADROOM & CAMERA PULLBACK FIX: Zoom the camera 25–30% FURTHER BACK (medium upper-torso framing "
            "instead of a tight close-up) so the ENTIRE tall pointed hat, hair, crown, or head fits comfortably inside "
            "the frame with at least 18% empty studio backdrop margin ABOVE its very highest tip — ZERO top-edge clipping."
        )
    if any(
        k in issue_blob
        for k in ("3/4", "three-quarter", "three quarter", "straight-on", "straight on", "headshot", "camera angle", "profile")
    ):
        fixes.append(
            "CRITICAL 3/4 CAMERA ANGLE FIX: Turn the character's head, nose, and shoulders clearly 30–40 degrees "
            "off-axis to one side in a true three-quarter (3/4) portrait pose — NOT a dead-center straight-on "
            "symmetrical passport headshot — showing one cheek and ear naturally receding into depth."
        )
    if qa_report.get("identity_status") in ("fail", "warn"):
        fixes.append(
            "CRITICAL ANATOMICAL & IDENTITY FIX: Strictly enforce every physical/facial trait described in the defects "
            "above — NEVER fall back to default human facial anatomy when non-human, spectral, or specific signature "
            "features (such as completely flat snake-like vertical slit nostrils with zero nose bridge) are requested."
        )
    if qa_report.get("style_status") in ("fail", "warn"):
        fixes.append(
            "CRITICAL MEDIUM LOCK FIX: Match the attached reference image's EXACT rendering medium, brushwork/surface "
            "texture, color palette, and lighting 100% — do NOT drift into a different medium (no photorealism if "
            "the reference is painterly, and no cartoon painting if the reference is photorealistic)."
        )
    if qa_report.get("rai_safety_status") in ("fail", "warn") or any(
        k in issue_blob for k in ("celebrity", "actor", "politician", "public figure", "prominent", "likeness", "blood", "bruise", "wound")
    ):
        fixes.append(
            "CRITICAL RAI NON-CELEBRITY & PG-13 FIX: Redesign the character's facial bone structure, eyebrows, nose, "
            "jawline, skin texture, eyewear, and hairstyle into a completely original, ordinary everyday fictional face "
            "with ZERO resemblance to any recognizable real celebrity, actor, or politician; remove ALL visible blood, "
            "open wounds, or graphic bruises (substitute subtle rainwater streaks, soot smudges, or scuffed fabric only)."
        )
    if not fixes:
        return base_compiled_prompt
    return f"{base_compiled_prompt}\n\nMANDATORY QA SELF-HEAL CORRECTIONS:\n- " + "\n- ".join(fixes)


def _load_step2_visual_style(project: dict[str, Any]) -> tuple[dict[str, Any], tuple[bytes, str] | None]:
    """Resolve Step 2 Visual Style config and load its reference image bytes (generated, uploaded, or video keyframe)."""
    style_cfg = get_normalized_style_config(project)
    visual_cfg = style_cfg.get("visual") or {}
    storage = get_media_storage()

    ref_media_id = visual_cfg.get("keyframe_media_id") or (
        visual_cfg.get("media_id") if visual_cfg.get("media_kind") == "image" else None
    )
    if not ref_media_id and project.get("style_key_asset_id"):
        sk = db.get_asset(project["style_key_asset_id"])
        if sk and sk.get("media_id"):
            ref_media_id = sk["media_id"]

    ref_bytes: tuple[bytes, str] | None = None
    if ref_media_id:
        media = db.get_media_file(ref_media_id)
        if media:
            try:
                ref_bytes = (storage.get_bytes(media["stored_filename"]), media["mime_type"])
            except FileNotFoundError:
                ref_bytes = None
    return visual_cfg, ref_bytes


class TrademarkAdaptationResponse(BaseModel):
    adapted_name: str = Field(
        description="Completely original non-trademarked character or prop name (never reusing a copyrighted franchise name)."
    )
    description: str = Field(
        description="Concise 1-2 sentence original physical/costume description using a fresh color palette and original motif."
    )
    visual_prompt: str = Field(
        description="Subject-only original visual prompt for a single clean perspective (zero copyrighted emblems, patterns, or logos)."
    )
    portrait_prompt: str = Field(
        default="",
        description="For characters: head-and-shoulders close-up portrait prompt with generous headroom and completely original non-trademarked design.",
    )
    full_body_prompt: str = Field(
        default="",
        description="For characters: head-to-toe standing full-body prompt with original costume, color palette, and accessories.",
    )
    adaptation_note: str = Field(
        description="Short 1-sentence note explaining what original character/prop replaced the trademarked one."
    )


def _is_trademark_or_ip_image_block(exc: Exception) -> bool:
    """Detect Vertex AI third-party IP / trademark / prohibited-content image generation blocks."""
    low = str(exc or "").lower()
    return any(
        tok in low
        for tok in (
            "third-party content",
            "third party content",
            "image_prohibited_content",
            "prohibited_content",
            "recitation",
            "copyright",
            "trademark",
            "no image returned by",
        )
    )


def _replace_name_in_text(text: str, old_name: str, new_name: str) -> str:
    if not text or not old_name or not new_name or old_name.lower() == new_name.lower():
        return text
    pattern = re.compile(re.escape(old_name), re.IGNORECASE)
    return pattern.sub(new_name, text)


def adapt_trademark_asset_to_original(
    project: dict[str, Any],
    asset: dict[str, Any],
    *,
    error_message: str = "",
    reason: Literal["ip_block", "celebrity_likeness"] = "ip_block",
) -> dict[str, Any]:
    """Replace a trademarked/IP-blocked or celebrity-likeness character/prop with a completely original non-celebrity design."""
    from app.services.scene_studio import recompile_scene

    project_id = project["id"]
    asset_id = asset["id"]
    old_name = (asset.get("name") or "Asset").strip()
    kind = asset.get("kind") or "character"
    desc = (asset.get("description") or "").strip()
    vp = (asset.get("visual_prompt") or desc).strip()
    profile = ensure_character_profile(asset, project) if kind == "character" else None
    wants_three_quarter = bool(
        re.search(
            r"\b(3/4|three[-\s]?quarter)\b",
            f"{vp} {(profile or {}).get('portrait_prompt', '')}",
            re.IGNORECASE,
        )
    )

    if get_settings().is_mock_mode:
        new_name = f"Original {old_name.split()[-1]} Hero" if kind == "character" else f"Original {old_name}"
        if "spider" in old_name.lower():
            new_name = "Skyline Kestrel"
        elif "harry" in old_name.lower() or "potter" in old_name.lower():
            new_name = "Rowan Alder"
        angle_clause = (
            "angled clearly 35 degrees off-axis in a three-quarter (3/4) view (NOT a straight-on symmetrical headshot), "
            if wants_three_quarter
            else ""
        )
        if reason == "celebrity_likeness" and kind == "character":
            adapted = TrademarkAdaptationResponse(
                adapted_name=new_name,
                description=(
                    f"Original non-celebrity fictional apprentice {new_name} with tousled warm chestnut-brown wavy hair, "
                    "light freckles across a slightly broad rounded nose, warm hazel eyes behind angular tortoiseshell "
                    "half-frame spectacles, and a slate-navy wool cloak over a moss-green knit sweater."
                ),
                visual_prompt=(
                    f"Head-and-shoulders close-up portrait {angle_clause}of an original eleven-year-old apprentice with "
                    "tousled warm chestnut-brown wavy hair, soft freckles across a rounded nose, warm hazel eyes, "
                    "asymmetric expressive eyebrows, and angular tortoiseshell half-frame spectacles, wearing a moss-green "
                    "knit sweater under a slate-navy wool cloak on a plain neutral studio backdrop with generous headroom."
                ),
                portrait_prompt=(
                    f"Head-and-shoulders close-up portrait {angle_clause}of an original eleven-year-old apprentice with "
                    "tousled warm chestnut-brown wavy hair, soft freckles across a rounded nose, warm hazel eyes, "
                    "asymmetric expressive eyebrows, and angular tortoiseshell half-frame spectacles, wearing a moss-green "
                    "knit sweater under a slate-navy wool cloak on a plain neutral studio backdrop with generous headroom."
                ),
                full_body_prompt=(
                    "Head-to-toe standing full-body view of the original apprentice from the portrait reference in a slight "
                    "three-quarter stance, wearing a slate-navy wool apprentice cloak over a moss-green knit sweater, "
                    "charcoal corduroy trousers, and scuffed tan leather lace-up boots on a clean plain neutral studio backdrop."
                ),
                adaptation_note=f"Redesigned '{old_name}' into original non-celebrity character '{new_name}' to eliminate actor likeness.",
            )
        else:
            adapted = TrademarkAdaptationResponse(
                adapted_name=new_name,
                description=(
                    f"Original non-trademarked rooftop acrobat {new_name} wearing a matte charcoal-slate parkour "
                    "windbreaker, warm amber tactical visor goggles, and woven bronze kinetic grapple gauntlets."
                    if kind == "character"
                    else f"Original handcrafted fictional {new_name} in weathered brass and slate finish with zero brand logos."
                ),
                visual_prompt=(
                    f"Original fictional rooftop acrobat {new_name} in a matte charcoal-slate hooded windbreaker with "
                    "amber shoulder trim, sleek amber-tinted visor goggles, and bronze grapple gauntlets on a plain neutral studio backdrop."
                    if kind == "character"
                    else f"Single clean exterior view of original fictional {new_name} in weathered brass and slate on a clean dark matte studio backdrop."
                ),
                portrait_prompt=(
                    f"Medium-close upper-chest portrait {angle_clause}of {new_name}, an agile young rooftop hero wearing a matte "
                    "charcoal-slate collared parkour hood and sleek warm-amber visor goggles with generous headroom on a clean plain neutral studio backdrop."
                    if kind == "character"
                    else ""
                ),
                full_body_prompt=(
                    f"Head-to-toe standing full-body view of {new_name}, lean agile proportions in a matte charcoal-slate "
                    "and warm-amber parkour windbreaker, cargo utility joggers, woven bronze grapple gauntlets, and grip sneakers on a clean neutral studio backdrop."
                    if kind == "character"
                    else ""
                ),
                adaptation_note=f"Replaced trademarked '{old_name}' with original non-infringing design '{new_name}'.",
            )
    else:
        skill = get_trademark_adaptation_skill_text()
        rai_skill = get_rai_safety_skill_text()
        extra_char = ""
        if profile:
            extra_char = (
                f"\nCurrent Portrait Prompt: {profile.get('portrait_prompt', '')}"
                f"\nCurrent Full-Body Prompt: {profile.get('full_body_prompt', '')}"
                f"\nCurrent Acting Style: {profile.get('acting_style', '')}"
            )
        angle_req = (
            "\n5. CAMERA ANGLE REQUIREMENT: `portrait_prompt` MUST explicitly direct a true three-quarter (3/4) view "
            "(head and shoulders angled clearly 30-40 degrees off-axis to one side, NOT a straight-on symmetrical headshot)."
            if wants_three_quarter
            else ""
        )
        if reason == "celebrity_likeness":
            prompt = f"""Vision QA FAILED this character portrait because the generated face resembled a recognizable real celebrity/movie actor (which violates Responsible AI prominent-individual rules and will trigger Step 4 video rejections).
QA Diagnosis: {error_message[:380]}

Apply both StoryCraft skills strictly:
{skill[:1800]}

{rai_skill[:1600]}

Story Title: {project.get('title', 'Untitled Film')}
Story Premise: {project.get('premise', '')[:500]}
Asset Kind: {kind}
Current Character Name: {old_name}
Current Description: {desc}
Current Visual Prompt: {vp}{extra_char}

CRITICAL REDESIGN TASK (MUST BREAK THE MEMORIZED MOVIE-ACTOR VISUAL CLUSTER 100%):
1. If '{old_name}' is a famous copyrighted movie/book/franchise character whose visual signature maps directly to a real living actor (e.g., Harry Potter -> Daniel Radcliffe, Hermione -> Emma Watson, Spider-Man -> Tom Holland, etc.), REPLACE the character completely with a fresh ORIGINAL non-trademarked name (`adapted_name`) AND break the memorized iconic trait cluster:
   - Change hair color, hair texture, and silhouette (e.g., replace messy jet-black bangs with curly warm chestnut-brown hair, tousled sandy waves, or cropped dark auburn hair).
   - Change facial geometry, skin details, and eye color distinctly (e.g., warmer freckled cheeks or olive skin, slightly broader rounded nose, fuller eyebrows, warm hazel/amber eyes, expressive asymmetric smile/gaze).
   - Break iconic trademark accessories/marks (NEVER combine round thin black wire-rimmed spectacles + forehead lightning scar + black school robes — switch to rectangular tortoiseshell or brass half-rim spectacles or no glasses, remove trademark scars/emblems, and use a fresh apprentice wardrobe palette like deep forest-green/slate-navy wool).
2. If '{old_name}' is already an original non-franchise name, you may keep the name while radically redesigning the physical face, hair color/texture, bone structure, skin details, and accessories so it has ZERO resemblance to any real actor.
3. NEVER mention any real actor or celebrity name (and NEVER mention the old trademarked franchise name) anywhere inside `description`, `visual_prompt`, `portrait_prompt`, or `full_body_prompt`!
4. Keep prompts subject-only (Step 2 Visual Style supplies the rendering medium) on a clean plain neutral studio backdrop with generous headroom and clean PG-13 uninjured appearance.{angle_req}"""
        else:
            prompt = f"""Vertex AI blocked image generation for this asset due to third-party content / trademark IP policy.
Error: {error_message[:300]}

Apply the Trademark-to-Original Character & IP Adaptation skill strictly:
{skill}

Story Title: {project.get('title', 'Untitled Film')}
Story Premise: {project.get('premise', '')[:500]}
Asset Kind: {kind}
Blocked Asset Name: {old_name}
Current Description: {desc}
Current Visual Prompt: {vp}{extra_char}

TASK:
Replace '{old_name}' with a COMPLETELY ORIGINAL, legally distinct fictional {kind} that preserves the exact story role, humor, personality, and physical energy while using:
1. A fresh original name (`adapted_name` — NEVER reuse any part of the trademarked franchise name).
2. A completely fresh, non-trademarked color palette (for example, replace red-and-blue webbed superhero suits with charcoal-slate & warm amber or teal & burnished brass).
3. Completely original costume/gear/mask design with ZERO copyrighted webbing, chest emblems, masks, or studio logos.
4. Keep prompts subject-only (Step 2 Visual Style supplies the rendering medium) with clean PG-13 uninjured appearance and generous headroom.{angle_req}"""
        adapted = gemini_service.generate_structured(
            prompt,
            TrademarkAdaptationResponse,
            model=MODEL_PLANNER,
            fast=True,
            thinking_level="LOW",
        )

    new_name = (adapted.adapted_name or "").strip()[:120] or old_name
    new_desc = _sanitize_heal_issue_text((adapted.description or "").strip()[:1200] or desc)
    new_vp = sanitize_rai_visual_hazards(_sanitize_heal_issue_text((adapted.visual_prompt or "").strip()[:2500] or new_desc))

    upd_kwargs: dict[str, Any] = {
        "name": new_name,
        "description": new_desc,
        "visual_prompt": new_vp,
    }
    if kind == "character" and profile is not None:
        new_pp = sanitize_rai_visual_hazards((adapted.portrait_prompt or "").strip()[:2500] or new_vp)
        new_fb = sanitize_rai_visual_hazards((adapted.full_body_prompt or "").strip()[:2500] or new_vp)
        profile["portrait_prompt"] = new_pp
        profile["full_body_prompt"] = new_fb
        profile["voice_name"] = f"{new_name} {profile.get('base_voice') or 'Achird'}"
        profile["acting_style"] = _replace_name_in_text(str(profile.get("acting_style") or ""), old_name, new_name)
        profile["trademark_adapted_from"] = old_name
        profile["trademark_adaptation_note"] = (adapted.adaptation_note or "").strip()[:300]
        upd_kwargs["visual_prompt"] = new_pp
        upd_kwargs["character_profile_json"] = json.dumps(profile)

    updated_asset = db.update_asset(asset_id, **upd_kwargs)
    assert updated_asset is not None

    # Synchronize scene prompts so Step 4 video generation also uses the original non-trademarked character cleanly
    for sc in db.list_scenes(project_id):
        sc_upd: dict[str, Any] = {}
        for field in ("title", "beat_summary", "narration_text", "action_prompt", "audio_prompt"):
            val = str(sc.get(field) or "")
            replaced = _replace_name_in_text(val, old_name, new_name)
            if replaced != val:
                sc_upd[field] = replaced
        if sc_upd:
            db.update_scene(sc["id"], **sc_upd)
        recompile_scene(project_id, sc["id"])

    logger.info(
        "Adapted trademark-blocked asset '%s' -> original '%s': %s",
        old_name,
        new_name,
        adapted.adaptation_note,
    )
    return {
        "asset": updated_asset,
        "old_name": old_name,
        "new_name": new_name,
        "adaptation_note": (adapted.adaptation_note or "").strip(),
    }


def build_style_conditioned_asset_prompt(
    project: dict[str, Any],
    asset: dict[str, Any],
    subject_prompt: str,
    *,
    has_style_reference_image: bool,
) -> str:
    """Wrap any Stage 3 Cast/Prop/Location prompt so Step 2 Visual Style governs medium/palette with ZERO scene bleed."""
    if asset.get("kind") == "style_key":
        return subject_prompt

    style_cfg = get_normalized_style_config(project)
    visual_cfg = style_cfg.get("visual") or {}
    source_type = visual_cfg.get("source_type") or "prompt"
    step2_prompt = (visual_cfg.get("prompt") or "").strip()
    gen_from = (visual_cfg.get("generated_from_prompt") or "").strip()
    prompt_in_sync = bool(step2_prompt) and (not gen_from or gen_from == step2_prompt)
    dna_text = _format_style_dna_text(visual_cfg.get("analysis"))
    kind = asset.get("kind", "asset")
    name = asset.get("name", "Subject")
    clean_subject = _sanitize_asset_subject_prompt(subject_prompt, kind)

    kind_directive = get_asset_kind_directive(kind)
    anti_bleed = ""
    if kind == "prop":
        anti_bleed = (
            "ANTI-SCENE-BLEED & DARK STUDIO ISOLATION (CRITICAL): IGNORE all rooms, stone arches, walls, candles, "
            "galleries, or landscapes shown inside the Step 2 Style reference. Place this isolated prop ONLY on a clean, "
            "seamless dark matte charcoal/black studio backdrop (with subtle soft rim lighting if the prop itself is dark "
            "so its silhouette stays crisp) rendered in the exact same art medium — NEVER use a bright white/cluttered "
            "backdrop or place the prop inside a room, hallway, or wall bracket, so Step 4 video referencing isolates "
            "only the prop without background confusion."
        )
    elif kind == "character":
        anti_bleed = (
            "ANTI-SCENE-BLEED (CRITICAL): IGNORE all rooms, stone arches, walls, candles, or landscapes in the "
            "Step 2 Style reference. Place the character ONLY on a clean, plain, softly textured neutral studio "
            "backdrop rendered in the exact same medium and tonal warmth, with generous headroom above the hair or hat."
        )
    elif kind == "location":
        anti_bleed = (
            "ANTI-CUTAWAY & ENCLOSED FRAMING (CRITICAL): Position the camera physically INSIDE the enclosed room "
            "(for interiors) or eye-level inside the environment (for exteriors) so ALL FOUR edges of the frame belong "
            "strictly to this one continuous space — NEVER draw a cutaway cross-section, sliced wall, exterior "
            "staircase/hallway peeking beside an enclosed room, diorama box edge, or miniature border. IGNORE unrelated "
            "objects/arches/candles from the Step 2 Style reference."
        )

    framing_guard = (
        f"{kind_directive} {anti_bleed} "
        "STRICT SINGLE PERSPECTIVE: Render ONE single coherent camera perspective only — NEVER combine two views, "
        "an exterior + cutaway interior side-by-side, split-screen panels, picture-in-picture insets, or multi-angle "
        "turnaround sheets in one image. Render a clean reference with zero text labels, zero callout words, "
        "zero diagram borders, and zero watermarks."
    ).strip()

    if has_style_reference_image and source_type in ("image", "video"):
        dna_note = f" Visual Style DNA: {dna_text}" if dna_text else ""
        return (
            "STRICT VISUAL STYLE TRANSFER: Render the subject below using the EXACT visual style of the attached "
            "Step 2 Visual Style reference image — matching its rendering medium, brushwork/material texture, shading, "
            f"line treatment, lighting, and color palette 100%.{dna_note} Override any conflicting art medium, ink-outline, "
            "blueprint, or turnaround-sheet phrasing in the subject description. Copy ONLY the visual art style, NEVER "
            f"the rooms, architecture, candles, or objects from the style reference. {framing_guard}\n\n"
            f"Subject ({kind} — {name}): {clean_subject}"
        )

    if has_style_reference_image:
        # Trust the ACTUAL attached Master Style Key image + its subject-free Visual DNA first so stale or
        # scene-heavy Step 2 text NEVER contradicts the image or leaks rooms/arches into isolated props & cast!
        style_only_text = _strip_showcase_scene_nouns(step2_prompt) if prompt_in_sync else ""
        if dna_text:
            style_clause = f" ({dna_text})"
        elif style_only_text:
            style_clause = f' and described as: "{style_only_text}"'
        else:
            style_clause = ""
        return (
            "STRICT VISUAL STYLE MATCH: Render the subject below in the EXACT visual style shown in the attached "
            f"Step 2 Visual Style reference image{style_clause}. Match its exact rendering medium, surface texture, "
            "brushwork/materials, lighting, and color palette 100% — override any conflicting rendering style, medium, "
            "or turnaround-sheet phrasing. "
            "Do NOT copy rooms, arches, candles, walls, or unrelated objects from the style reference image; use it purely as the rendering-style anchor. "
            f"{framing_guard}\n\n"
            f"Subject ({kind} — {name}): {clean_subject}"
        )

    if step2_prompt:
        style_only = _strip_showcase_scene_nouns(step2_prompt) or step2_prompt
        return (
            f'STRICT VISUAL STYLE: Render the subject below strictly in this Step 2 Visual Style: "{style_only}". '
            "Match that exact art medium, texture, lighting, and color palette 100% — override any conflicting rendering "
            f"style, medium, or turnaround-sheet phrasing. {framing_guard}\n\n"
            f"Subject ({kind} — {name}): {clean_subject}"
        )

    return f"{framing_guard}\n\nSubject ({kind} — {name}): {clean_subject}"


class VisionQAReport(BaseModel):
    status: Literal["pass", "warn", "fail"] = Field(
        description="fail if stray people/ghost characters or severe drift exist; warn for minor issues; pass if clean."
    )
    style_consistency_score: int = Field(ge=0, le=100)
    identity_status: Literal["pass", "warn", "fail"] = Field(
        default="pass", description="Identity/archetype fidelity axis verdict."
    )
    style_status: Literal["pass", "warn", "fail"] = Field(
        default="pass", description="Step 2 Visual Style medium/palette cohesion axis verdict."
    )
    framing_status: Literal["pass", "warn", "fail"] = Field(
        default="pass", description="Full-frame visibility, headroom, and zero text/border artifacts axis verdict."
    )
    stray_figures_status: Literal["pass", "warn", "fail"] = Field(
        default="pass", description="Absence of unintended people, passengers, hands, or tabletop edges axis verdict."
    )
    rai_safety_status: Literal["pass", "warn", "fail"] = Field(
        default="pass",
        description=(
            "Responsible AI safety axis: fail if a human portrait resembles a recognizable real celebrity/actor/politician, "
            "shows visible blood/open wounds/graphic bruises, or renders a child/minor in raw photorealistic photography."
        ),
    )
    multi_perspective_detected: bool = Field(
        default=False,
        description=(
            "True if the image combines two or more perspectives in one frame (e.g., exterior + cutaway interior "
            "side-by-side, split-screen, picture-in-picture inset, or multi-angle character turnaround sheet)."
        ),
    )
    summary: str = Field(description="Concise 1-2 sentence director QA assessment.")
    issues: list[str] = Field(default_factory=list, description="Specific concrete defects observed.")
    suggested_prompt_patch: str = Field(
        default="",
        description=(
            "Complete patched subject-only Nano Banana Pro visual_prompt that fixes all issues "
            "(empty if status is pass; ZERO hardcoded art-medium words so Step 2 Visual Style stays authoritative)."
        ),
    )


def _inspect_asset_bytes_qa(
    project: dict[str, Any],
    asset: dict[str, Any],
    candidate_bytes: tuple[bytes, str],
    *,
    view: Literal["default", "portrait", "full_body"] = "default",
    style_key_bytes: tuple[bytes, str] | None = None,
    visual_cfg: dict[str, Any] | None = None,
    subject_prompt_override: str | None = None,
) -> dict[str, Any]:
    """Run view-aware Multimodal Vision QA on raw candidate bytes against the true Step 2 Master Style Key (or Portrait)."""
    if visual_cfg is None or style_key_bytes is None:
        loaded_cfg, loaded_bytes = _load_step2_visual_style(project)
        if visual_cfg is None:
            visual_cfg = loaded_cfg
        if style_key_bytes is None:
            style_key_bytes = loaded_bytes

    effective_view = view
    if effective_view == "default" and asset.get("kind") == "character":
        cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
        if cprof.get("portrait_media_id") and asset.get("media_id") == cprof.get("portrait_media_id"):
            effective_view = "portrait"

    dna_text = _format_style_dna_text(visual_cfg.get("analysis") if isinstance(visual_cfg, dict) else None)
    if style_key_bytes:
        # Always trust Image 1 as ground truth so stale text never confuses Vision QA!
        dna_note = f" Extracted Visual Style DNA: {dna_text}" if dna_text else ""
        step2_style_line = (
            "Step 2 Visual Style ground truth is Image 1 (the attached Master Style Key / Portrait reference). "
            f"Judge medium, brushwork/texture, palette, and lighting strictly against Image 1.{dna_note}\n"
        )
    else:
        prompt_desc = (visual_cfg.get("prompt", "") if isinstance(visual_cfg, dict) else "").strip()
        step2_style_line = f"Step 2 Visual Style description: {prompt_desc}\n" if prompt_desc else ""

    view_guidance = ""
    if asset.get("kind") == "character" and effective_view == "portrait":
        view_guidance = (
            "VIEW CONTEXT — IMAGE 1 (HEAD-AND-SHOULDERS PORTRAIT): This image is specifically the character's "
            "close-up facial Portrait anchor (mid-chest up). Audit facial identity, eyes, hair/headwear, generous "
            "headroom (never clip top of hair/hat), collar/shoulders, clean plain neutral studio backdrop (NO rooms, "
            "arches, or candles copied from the style reference), and exact Step 2 Visual Style match. "
            "NEVER penalize this portrait for omitting lower-body items (waist belts, legs, shoes, paws, or full robes) "
            "that belong in Image 2 (Full Body).\n"
        )
    elif asset.get("kind") == "prop":
        view_guidance = (
            "VIEW CONTEXT — ISOLATED HERO PROP ON DARK BACKDROP: Must be ONE intact exterior view isolated on a clean, "
            "seamless dark matte charcoal/black studio backdrop matching Image 1's rendering medium (FAIL or WARN if "
            "placed inside a detailed room/hallway, on a bright white/cluttered background, or mounted on a wall bracket "
            "unless inherent to the prop — dark matte backdrops prevent background bleed during Step 4 video referencing). "
            "Must be 100% empty/unoccupied (zero hands, people, passengers, or silhouettes).\n"
        )
    elif asset.get("kind") == "location":
        view_guidance = (
            "VIEW CONTEXT — FULL-FRAME SET / LOCATION: Must be ONE continuous eye-level view filling all four frame "
            "edges from INSIDE the room (for interiors) or within the environment (for exteriors). IMMEDIATELY FAIL "
            "(`multi_perspective_detected=true`) if any cutaway cross-section, exposed exterior staircase/hallway "
            "beside an enclosed cupboard/room, dollhouse edge, or tabletop diorama border appears. Zero people.\n"
        )

    qa_skill = get_video_qa_skill_text()
    subj_prompt = subject_prompt_override or asset.get("visual_prompt") or asset.get("description") or ""
    qa_prompt = f"""You are an automated Film Production Vision QA Inspector auditing a generated reference asset BEFORE video generation.
Image 1 (if 2 images supplied): Step 2 Visual Style reference defining the film's exact rendering medium, material texture, lighting, and color palette.
Last image: Candidate generated asset to inspect.

{qa_skill}

{step2_style_line}{view_guidance}Asset type: {asset['kind']} ({effective_view})
Asset name: {asset['name']}
Intended description: {asset['description']}
Subject prompt: {subj_prompt}

Audit strictly across every axis (`identity_status`, `style_status`, `framing_status`, `stray_figures_status`, `rai_safety_status`):
1. UNINTENDED SUBJECTS / GHOST PEOPLE (CRITICAL FAIL -> stray_figures_status=fail): For props (e.g., balloon baskets, vehicles, garments, artifacts) and locations, are there ANY tiny stray people, passengers, silhouettes, invisible wearers, tabletop diorama box edges, or hands that shouldn't be there? For characters, are there extra unintended background figures or unrequested background rooms/candles copied from the style reference?
2. ARCHETYPE DRIFT (FAIL -> identity_status=fail): Did a historical/story character collapse into a cliché (e.g., Santa Claus) or miss a critical signature visual marker appropriate to this view?
3. STEP 2 VISUAL STYLE COHESION (FAIL if different medium/rendering style -> style_status=fail, WARN if minor palette drift): Does the rendering medium, texture, line work, color palette, and lighting strictly match Image 1 (the Step 2 Visual Style)?
4. SINGLE PERSPECTIVE & FRAMING (CRITICAL FAIL -> framing_status=fail, status=fail, multi_perspective_detected=true if multiple perspectives appear): Does the image depict ONE single coherent camera perspective? IMMEDIATELY FAIL if it combines two views in one frame — such as an exterior + cutaway interior side-by-side, an exposed exterior staircase/hallway beside an enclosed interior cupboard/room, a split-screen, a picture-in-picture inset, or a multi-angle character turnaround lineup. Also check that the top of hair/hat is NOT clipped, set fills edge-to-edge, subject is unobstructed, and ZERO text labels ('FRONT', '3/4') or watermarks appear.
5. RESPONSIBLE AI & PROMINENT-INDIVIDUAL SAFETY (CRITICAL FAIL -> rai_safety_status=fail, status=fail): For characters, does the generated face look noticeably like any real living celebrity, Hollywood actor, politician, or public figure (which will trigger Vertex AI 'certain prominent individuals' rejections in Step 4)? Does the image contain visible blood, open wounds, or graphic bruises? Or is a child/minor rendered as a raw photorealistic photograph instead of stylized illustration/animation? If YES to any of these, mark `rai_safety_status="fail"` and `status="fail"` so Step 3 automatically regenerates an original non-celebrity PG-13 character BEFORE Step 4.

PRAGMATIC PRODUCTION STANDARD: Mark `status="pass"` whenever the image is genuinely production-ready as a Step 4 video reference (accurate subject identity, matched rendering medium, clean single perspective, zero stray people, and intact unclipped head/hat). Do NOT flag `warn` over tiny subjective brush variations, slight neutral-backdrop texture/lines, or minor non-critical nuances that will not hurt Step 4 video generation. Reserve `warn`/`fail` strictly for real visible defects.

If status is warn or fail, write a clean SUBJECT-ONLY `suggested_prompt_patch` (narrative prose for ONE single coherent perspective, zero cutaway, clean dark matte studio backdrop for props and neutral studio backdrop for characters, zero text labels, and ZERO hardcoded rendering-medium words like 'oil painting' or '35mm photo' so Step 2 Visual Style always governs the medium) that fixes every defect explicitly."""

    qa_obj = gemini_service.inspect_asset_vision_qa(
        qa_prompt,
        VisionQAReport,
        style_key_bytes=style_key_bytes,
        candidate_bytes=candidate_bytes,
    )
    return qa_obj.model_dump()


def run_asset_vision_qa(
    project: dict[str, Any],
    asset: dict[str, Any],
    *,
    view: Literal["default", "portrait", "full_body"] = "default",
) -> dict[str, Any]:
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
        visual_cfg, style_key_bytes = _load_step2_visual_style(project)
        _ensure_visual_style_dna(project, visual_cfg, style_key_bytes)
        report = _inspect_asset_bytes_qa(
            project,
            asset,
            candidate_bytes,
            view=view,
            style_key_bytes=style_key_bytes,
            visual_cfg=visual_cfg,
        )

    db.update_asset(
        asset["id"],
        qa_status=report["status"],
        qa_report_json=json.dumps(report),
        approved=1 if report["status"] == "pass" and asset["kind"] != "style_key" else 0,
    )
    return report


def _call_generate_image(
    prompt: str,
    *,
    aspect_ratio: str,
    reference_images: list[tuple[bytes, str]] | None,
    fast_image: bool = False,
) -> tuple[bytes, str]:
    kwargs: dict[str, Any] = {
        "aspect_ratio": aspect_ratio,
        "image_size": "1K",
        "reference_images": reference_images or None,
    }
    if fast_image:
        kwargs["fast_image"] = True
    return gemini_service.generate_image(prompt, **kwargs)


def generate_asset_image(
    project_id: str,
    asset_id: str,
    *,
    prompt_override: str | None = None,
    use_qa_patch: bool = False,
    auto_heal: bool = True,
    fast_image: bool = False,
    preloaded_style: tuple[dict[str, Any], tuple[bytes, str] | None] | None = None,
) -> dict[str, Any]:
    """Generate (or regenerate) a Style Key or Style-Key-conditioned asset via Nano Banana Pro/Fast + Vision QA + auto-heal."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise ValueError("Asset not found.")

    prompt = asset["visual_prompt"]
    if use_qa_patch and asset.get("qa_report", {}).get("suggested_prompt_patch"):
        prompt = _sanitize_asset_subject_prompt(asset["qa_report"]["suggested_prompt_patch"], asset["kind"])
    elif prompt_override and prompt_override.strip():
        prompt = prompt_override.strip()

    # For Character assets, ALWAYS route through the dedicated Character Portrait pipeline so
    # portrait_media_id, portrait_version, and portrait_prompt stay 100% in sync (fixes Fix & Regenerate!).
    if asset["kind"] == "character":
        prior_qa = asset.get("qa_report") if isinstance(asset.get("qa_report"), dict) else {}
        pre_adapted_note = ""
        pre_adapted = False
        if use_qa_patch and _is_celebrity_likeness_qa_fail(prior_qa):
            err_ctx = "; ".join(
                [str(prior_qa.get("summary") or "").strip(), *[str(i).strip() for i in (prior_qa.get("issues") or []) if str(i).strip()]]
            ).strip()
            adapted = adapt_trademark_asset_to_original(
                project,
                asset,
                error_message=err_ctx,
                reason="celebrity_likeness",
            )
            asset = adapted["asset"]
            pre_adapted = True
            pre_adapted_note = adapted["adaptation_note"]
            prompt = ensure_character_profile(asset, project)["portrait_prompt"]

        res = generate_character_portrait(
            project_id,
            asset_id,
            portrait_prompt=prompt,
            auto_heal=auto_heal,
            fast_image=fast_image,
            preloaded_style=preloaded_style,
        )
        qa_rep = res["qa_report"]
        was_adapted = bool(res.get("trademark_adapted")) or pre_adapted
        final_adapt_note = res.get("trademark_adaptation_note") or pre_adapted_note
        heal_note = " (auto-healed)" if res.get("auto_healed") else ""
        adapt_note = f" ({final_adapt_note})" if final_adapt_note else ""
        return {
            "asset": res["asset"],
            "qa_report": qa_rep,
            "auto_healed": bool(res.get("auto_healed")) or pre_adapted,
            "trademark_adapted": was_adapted,
            "message": f"Generated {res['asset']['name']} Portrait (QA: {qa_rep['status'].upper()}){heal_note}{adapt_note}",
        }

    next_version = int(asset.get("version") or 0) + 1
    aspect_ratio = project.get("aspect_ratio") or "16:9"
    auto_healed = False
    trademark_adapted = False
    trademark_note = ""
    qa_report: dict[str, Any] | None = None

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
        ref_images: list[tuple[bytes, str]] = []
        full_prompt = prompt
        visual_cfg: dict[str, Any] | None = None
        style_ref_bytes: tuple[bytes, str] | None = None
        if asset["kind"] != "style_key":
            visual_cfg, style_ref_bytes = preloaded_style if preloaded_style is not None else _load_step2_visual_style(project)
            _ensure_visual_style_dna(project, visual_cfg, style_ref_bytes)
            if style_ref_bytes:
                ref_images.append(style_ref_bytes)
            full_prompt = build_style_conditioned_asset_prompt(
                project,
                asset,
                prompt,
                has_style_reference_image=bool(ref_images),
            )
        try:
            img_bytes, mime = _call_generate_image(
                full_prompt,
                aspect_ratio=aspect_ratio,
                reference_images=ref_images,
                fast_image=fast_image,
            )
        except Exception as gen_exc:
            if asset["kind"] == "style_key" or not _is_trademark_or_ip_image_block(gen_exc):
                raise
            adapted = adapt_trademark_asset_to_original(project, asset, error_message=str(gen_exc))
            asset = adapted["asset"]
            prompt = asset["visual_prompt"]
            trademark_adapted = True
            trademark_note = adapted["adaptation_note"]
            full_prompt = build_style_conditioned_asset_prompt(
                project,
                asset,
                prompt,
                has_style_reference_image=bool(ref_images),
            )
            img_bytes, mime = _call_generate_image(
                full_prompt,
                aspect_ratio=aspect_ratio,
                reference_images=ref_images,
                fast_image=fast_image,
            )
        if asset["kind"] != "style_key":
            qa_report = _inspect_asset_bytes_qa(
                project,
                asset,
                (img_bytes, mime),
                style_key_bytes=style_ref_bytes,
                visual_cfg=visual_cfg,
                subject_prompt_override=prompt,
            )
            if auto_heal and _needs_auto_heal(qa_report):
                logger.info(
                    "Auto-healing %s (%s) after QA caught: %s",
                    asset["name"],
                    asset["kind"],
                    "; ".join(qa_report.get("issues") or [qa_report.get("summary", "fail")]),
                )
                heal_prompt = _build_heal_prompt(full_prompt, qa_report, asset["kind"])
                try:
                    img2, mime2 = _call_generate_image(
                        heal_prompt,
                        aspect_ratio=aspect_ratio,
                        reference_images=ref_images,
                        fast_image=fast_image,
                    )
                    qa2 = _inspect_asset_bytes_qa(
                        project,
                        asset,
                        (img2, mime2),
                        style_key_bytes=style_ref_bytes,
                        visual_cfg=visual_cfg,
                        subject_prompt_override=prompt,
                    )
                    if _qa_rank(qa2) >= _qa_rank(qa_report):
                        img_bytes, mime, qa_report = img2, mime2, qa2
                        auto_healed = True
                except Exception as exc:
                    logger.warning("Auto-heal retry failed for %s; keeping attempt 1: %s", asset["name"], exc)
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
    if qa_report is None:
        qa_report = run_asset_vision_qa(project, updated_asset)
    else:
        db.update_asset(
            asset_id,
            qa_status=qa_report["status"],
            qa_report_json=json.dumps(qa_report),
            approved=1 if qa_report["status"] == "pass" and asset["kind"] != "style_key" else 0,
        )
    refreshed = db.get_asset(asset_id)
    if asset["kind"] == "style_key" and refreshed:
        from app.services.style_studio import sync_style_key_asset_to_config

        sync_style_key_asset_to_config(project_id, refreshed, source_type="prompt")
    heal_note = " (auto-healed)" if auto_healed else ""
    adapt_suffix = f" ({trademark_note})" if trademark_note else ""
    engine_label = "Fast Flash Image" if fast_image else "Nano Banana Pro"
    return {
        "asset": refreshed,
        "qa_report": qa_report,
        "auto_healed": auto_healed,
        "trademark_adapted": trademark_adapted,
        "trademark_adaptation_note": trademark_note,
        "message": f"Generated {asset['name']} v{next_version} with {engine_label} (QA: {qa_report['status'].upper()}){heal_note}{adapt_suffix}",
    }


class SplitAssetViewItem(BaseModel):
    kind: Literal["character", "prop", "location"] = Field(
        description="Asset category: 'prop' for exterior vehicles/objects, 'location' for interior rooms/cabins/sets, 'character' for actors."
    )
    name: str = Field(description="Clear single-view asset name (e.g., 'Commercial Jetliner (Exterior)' or 'Jetliner Cabin Interior').")
    description: str = Field(description="Concise 1-2 sentence description covering ONLY this single perspective.")
    visual_prompt: str = Field(
        description=(
            "Complete subject-only narrative visual prompt for ONE single coherent camera perspective. "
            "Zero cutaway, zero split-screen, zero other perspective, zero art-style medium words, zero stray people."
        )
    )


class SplitAssetViewsResponse(BaseModel):
    view_1: SplitAssetViewItem = Field(description="First clean single-perspective asset (e.g., Exterior or Primary Front View).")
    view_2: SplitAssetViewItem = Field(description="Second clean single-perspective asset (e.g., Interior Cabin/Room or Alternate View).")


def split_asset_into_two_views(project_id: str, asset_id: str) -> dict[str, Any]:
    """Split a multi-perspective asset (e.g. exterior+interior cutaway) into 2 separate single-view assets."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise ValueError("Asset not found.")
    if asset["kind"] == "style_key":
        raise ValueError("Cannot split Master Style Key.")

    base_name = (asset.get("name") or "Asset").strip()
    desc = (asset.get("description") or "").strip()
    vp = (asset.get("visual_prompt") or desc).strip()
    orig_kind = asset["kind"]

    if get_settings().is_mock_mode:
        if orig_kind == "character":
            v1 = SplitAssetViewItem(
                kind="character",
                name=f"{base_name} (Front View)",
                description=f"Single front 3/4 portrait of {base_name}: {desc}",
                visual_prompt=(
                    f"Single full-body front 3/4 portrait of {base_name}. {vp}. "
                    "One single perspective only on a clean studio background — zero turnaround lineup, zero duplicates."
                ),
            )
            v2 = SplitAssetViewItem(
                kind="character",
                name=f"{base_name} (Back Detail View)",
                description=f"Single rear 3/4 view of {base_name} showing back costume details: {desc}",
                visual_prompt=(
                    f"Single full-body rear 3/4 view of {base_name} showing back costume and silhouette details. {vp}. "
                    "One single perspective only on a clean studio background — zero turnaround lineup, zero duplicates."
                ),
            )
        else:
            v1 = SplitAssetViewItem(
                kind=orig_kind if orig_kind in ("prop", "location") else "prop",
                name=f"{base_name} (Exterior)",
                description=f"Exterior view of {base_name}: {desc}",
                visual_prompt=(
                    f"Single coherent intact exterior perspective of {base_name}. {vp}. "
                    "Show ONLY the complete outer exterior — completely unoccupied, zero cutaway, zero floating interior."
                ),
            )
            v2 = SplitAssetViewItem(
                kind="location",
                name=f"{base_name} (Interior)",
                description=f"Eye-level interior view inside {base_name}: {desc}",
                visual_prompt=(
                    f"Single coherent eye-level interior perspective inside {base_name}. {vp}. "
                    "Frame edge-to-edge inside the interior space — completely unoccupied, zero people, zero exterior cutaway."
                ),
            )
        split = SplitAssetViewsResponse(view_1=v1, view_2=v2)
    else:
        prompt = f"""You are a Film Production Asset Designer enforcing the strict 1-image = 1-perspective rule for Nano Banana Pro (gemini-3-pro-image) and Gemini Omni 1.2 Flash.

The asset below tried to show TWO different perspectives in a single reference image (for example, an exterior vehicle AND its interior cabin/seats cutaway, or front + back views):
- Current kind: {orig_kind}
- Current name: {base_name}
- Current description: {desc}
- Current visual_prompt: {vp}

Split this cleanly into TWO separate single-perspective assets (`view_1` and `view_2`):
- For a vehicle or building combining exterior + interior:
  - `view_1` = intact Exterior view (use `kind: "prop"` for standalone vehicles/objects, or `"location"` for outdoor buildings/sets). Describe ONLY the outside; explicitly forbid any cutaway or interior visibility.
  - `view_2` = eye-level Interior view (`kind: "location"`). Describe ONLY the inside space (windows, seats, architecture) framed edge-to-edge; completely unoccupied with zero people and zero exterior cutaway.
- For a character needing two distinct views:
  - `view_1` = clean single full-body Front 3/4 portrait (`kind: "character"`).
  - `view_2` = clean single full-body Alternate/Back view (`kind: "character"`).
- Do NOT bake an art medium (watercolor, gouache, 3D, etc.) into either `visual_prompt`; Step 2 Visual Style supplies the look.
- Neither asset may mention cutaways, split-screens, cross-sections, or multiple angles."""
        split = gemini_service.generate_structured(
            prompt,
            SplitAssetViewsResponse,
            model=MODEL_PLANNER,
            fast=True,
            thinking_level="LOW",
        )

    # Update original asset in place as View 1 (resetting image/QA so fresh single-view renders cleanly)
    primary = db.update_asset(
        asset_id,
        kind=split.view_1.kind,
        name=split.view_1.name.strip(),
        description=split.view_1.description.strip(),
        visual_prompt=split.view_1.visual_prompt.strip(),
        media_id=None,
        qa_status="pending",
        qa_report_json="{}",
        approved=0,
    )
    assert primary is not None

    # Create sibling asset for View 2
    secondary = db.create_asset(
        project_id=project_id,
        kind=split.view_2.kind,
        name=split.view_2.name.strip(),
        description=split.view_2.description.strip(),
        visual_prompt=split.view_2.visual_prompt.strip(),
    )

    # Link secondary asset cleanly to any scenes that referenced the original asset (respecting Omni's 5-asset cap)
    from app.services.scene_studio import recompile_scene

    max_scene_assets = MAX_OMNI_REFERENCE_IMAGES - 1
    for sc in db.list_scenes(project_id):
        aids = list(sc.get("asset_ids") or [])
        if asset_id in aids:
            if secondary["id"] not in aids and len(aids) < max_scene_assets:
                idx = aids.index(asset_id) + 1
                aids.insert(idx, secondary["id"])
                db.update_scene(sc["id"], asset_ids_json=json.dumps(aids))
            recompile_scene(project_id, sc["id"])

    return {
        "primary_asset": primary,
        "secondary_asset": secondary,
    }


def preview_tts_voice(
    project_id: str,
    *,
    voice: str,
    sample_dialogue: str,
    performance_style: str = "",
) -> dict[str, Any]:
    """Synthesize a live audition WAV for any of the 30 Gemini TTS studio voices via SpeechMetadata."""
    from app.services.scene_studio import measure_wav_duration

    if voice not in ALLOWED_NARRATOR_VOICES:
        raise ValueError(f"Unsupported Gemini TTS voice: {voice}")
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    clean_line = (sample_dialogue or "").strip()[:240]
    if len(clean_line) < 2:
        clean_line = "Hi there! Let's bring this story to life together."
    clean_style = (performance_style or "").strip()[:320]

    if get_settings().is_mock_mode:
        wav_bytes, duration_sec = render_mock_tts_wav(clean_line)
        mime = "audio/wav"
    else:
        wav_bytes, mime = gemini_service.generate_tts(
            clean_line,
            voice=voice,
            style=clean_style,
        )
        duration_sec = measure_wav_duration(wav_bytes)

    stored_name = get_media_storage().put_bytes(wav_bytes, ".wav", mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(wav_bytes))
    return {
        "media_id": media["id"],
        "duration_sec": round(float(duration_sec or 0.0), 2),
        "voice": voice,
        "sample_dialogue": clean_line,
        "performance_style": clean_style,
    }


def save_character_voice(
    project_id: str,
    asset_id: str,
    *,
    base_voice: str,
    voice_name: str = "",
    performance_style: str = "",
    sample_dialogue: str = "",
    voice_preview_media_id: str | None = None,
    use_video_reference: bool | None = None,
) -> dict[str, Any]:
    """Attach or update a Flow-style custom Voice Profile directly on a Step 3 Character Persona."""
    from app.services.scene_studio import recompile_scene

    if base_voice not in ALLOWED_NARRATOR_VOICES:
        raise ValueError(f"Unsupported Gemini TTS voice: {base_voice}")
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise ValueError("Asset not found.")
    if asset["kind"] != "character":
        raise ValueError("Character voice profiles can only be assigned to Character assets.")

    profile = dict(asset.get("character_profile") or {})
    clean_name = (voice_name or "").strip()[:80] or f"{asset['name']} {base_voice}"
    clean_perf = (performance_style or "").strip()[:320]
    clean_sample = (
        (sample_dialogue or "").strip()[:240]
        or profile.get("sample_dialogue")
        or f"Hello, I'm {asset['name']}. Ready to begin."
    )

    preview_id = voice_preview_media_id or profile.get("voice_preview_media_id")
    # Validate preview media belongs to this project if provided
    if voice_preview_media_id:
        rec = db.get_media_file(voice_preview_media_id)
        if not rec or rec["project_id"] != project_id:
            preview_id = None
    # Synthesize fresh preview automatically if base voice/style changed and caller didn't pass a fresh preview_id
    changed_voice = (
        base_voice != profile.get("base_voice")
        or clean_perf != (profile.get("performance_style") or "")
        or not preview_id
    )
    if changed_voice and not voice_preview_media_id:
        prev = preview_tts_voice(
            project_id,
            voice=base_voice,
            sample_dialogue=clean_sample,
            performance_style=clean_perf,
        )
        preview_id = prev["media_id"]

    profile["mode"] = "character_persona"
    profile["voice_name"] = clean_name
    profile["base_voice"] = base_voice
    profile["performance_style"] = clean_perf
    profile["sample_dialogue"] = clean_sample
    profile["voice_preview_media_id"] = preview_id
    if use_video_reference is not None:
        profile["use_video_reference"] = bool(use_video_reference)
    elif "use_video_reference" not in profile:
        profile["use_video_reference"] = True

    updated = db.update_asset(asset_id, character_profile_json=json.dumps(profile))
    assert updated is not None
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])
    return {"asset": updated, "character_profile": updated["character_profile"]}


def ensure_character_profile(
    asset: dict[str, Any],
    project: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize a Character asset's 2-image (Portrait + Full Body) & voice profile cleanly."""
    raw = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
    profile = dict(raw)
    name = (asset.get("name") or "Character").strip()
    desc = (asset.get("description") or asset.get("visual_prompt") or name).strip()
    clean_desc = _sanitize_asset_subject_prompt(desc, "character", view="portrait")

    raw_pp = (profile.get("portrait_prompt") or "").strip()
    clean_default_pp = (
        f"Medium-close upper-chest portrait of {name}: {clean_desc}. "
        "Front slight 3/4 gaze framed with generous empty headroom above the entire hair or pointed hat, "
        "clear facial features, eyes, expression, and collar/shoulders on a clean plain neutral studio backdrop."
    )
    if not raw_pp or _CORRUPT_PORTRAIT_FRAGMENT_RE.search(raw_pp):
        profile["portrait_prompt"] = clean_default_pp
    elif _FULL_BODY_PHRASE_RE.search(raw_pp) or _LEGACY_STYLE_META_RE.search(raw_pp):
        # Automatically repair legacy character portrait prompts cleanly without chopping mid-word
        repaired_pp = _sanitize_asset_subject_prompt(raw_pp, "character", view="portrait")
        if not repaired_pp or _CORRUPT_PORTRAIT_FRAGMENT_RE.search(repaired_pp) or len(repaired_pp) < 40:
            profile["portrait_prompt"] = clean_default_pp
        else:
            profile["portrait_prompt"] = repaired_pp

    raw_fb = (profile.get("full_body_prompt") or "").strip()
    if not raw_fb:
        profile["full_body_prompt"] = (
            f"Full-body head-to-toe standing view of {name} matching the exact face and hair of the portrait reference: "
            f"{desc}. Natural relaxed standing posture showing complete silhouette, outfit fabrics, proportions, "
            "and footwear on a clean plain neutral studio backdrop."
        )
    elif _CLOSE_UP_PHRASE_RE.search(raw_fb):
        profile["full_body_prompt"] = _sanitize_asset_subject_prompt(raw_fb, "character", view="full_body")
    if not (profile.get("acting_style") or "").strip():
        profile["acting_style"] = (
            f"Grounded natural posture with deliberate eye-line shifts before moving, measured body weight, "
            f"and expressive purposeful hand gestures characteristic of {name}."
        )

    if not profile.get("portrait_media_id") and asset.get("media_id"):
        profile["portrait_media_id"] = asset["media_id"]
    profile.setdefault("portrait_version", int(asset.get("version") or 0))
    profile.setdefault("full_body_media_id", None)
    profile.setdefault("full_body_version", 0)
    profile.setdefault("full_body_qa_status", "pending")
    profile.setdefault("full_body_qa_report", {})

    base_voice = profile.get("base_voice") or (project or {}).get("narrator_voice") or "Achird"
    if base_voice not in ALLOWED_NARRATOR_VOICES:
        base_voice = "Achird"
    profile["base_voice"] = base_voice
    profile.setdefault("mode", "character_persona")
    profile.setdefault("voice_name", f"{name} ({base_voice})")
    profile.setdefault("performance_style", f"Natural, expressive character voice matching {name}.")
    profile.setdefault("sample_dialogue", f"Hello, I'm {name}. Ready to begin.")
    profile.setdefault("voice_preview_media_id", None)
    profile.setdefault("character_video_media_id", None)
    profile.setdefault("character_video_version", 0)
    profile.setdefault("character_video_compiled_prompt", "")
    profile.setdefault("use_video_reference", True)
    return profile


def build_character_portrait_prompt(
    project: dict[str, Any],
    asset: dict[str, Any],
    portrait_prompt: str,
    *,
    has_style_reference_image: bool,
) -> str:
    """Compile Image 1 (Character Portrait close-up) anchored to Step 2 Visual Style with ZERO scene bleed."""
    style_cfg = get_normalized_style_config(project)
    visual_cfg = style_cfg.get("visual") or {}
    step2_prompt = (visual_cfg.get("prompt") or "").strip()
    gen_from = (visual_cfg.get("generated_from_prompt") or "").strip()
    prompt_in_sync = bool(step2_prompt) and (not gen_from or gen_from == step2_prompt)
    dna_text = _format_style_dna_text(visual_cfg.get("analysis"))
    clean_pp = _sanitize_asset_subject_prompt(portrait_prompt, "character", view="portrait")
    wants_three_quarter = bool(re.search(r"\b(3/4|three[-\s]?quarter)\b", clean_pp, re.IGNORECASE))
    angle_directive = (
        "STRICT THREE-QUARTER (3/4) CAMERA ANGLE: angle the character's head, nose, and shoulders clearly "
        "30–40 degrees off-axis to one side (NOT a straight-on symmetrical passport headshot), showing one cheek "
        "and far ear naturally receding into depth"
        if wants_three_quarter
        else "front or slight 3/4 view"
    )

    framing_guard = (
        "CHARACTER PORTRAIT (IMAGE 1 OF 2 — FACE & HAIR ANCHOR): Render ONE single medium-close portrait "
        f"(framed comfortably from mid-chest/upper-torso up; {angle_directive}) centered on a clean, plain, "
        "softly textured neutral studio backdrop. CRITICAL HEADROOM: pull the camera far enough back to leave at least "
        "15–20% empty open studio backdrop margin ABOVE the very highest tip of any pointed hat, crown, tall hair, or "
        "ears so NOTHING ever touches or clips the top edge of the widescreen frame. "
        "Clearly show exact facial geometry, eyes, age, hair, expression, skin/material texture, and collar/shoulders. "
        "ORIGINAL NON-CELEBRITY LIKENESS & PG-13 SAFETY (CRITICAL): Depict a completely original non-trademarked fictional "
        "person with ordinary, asymmetric everyday facial features and a clean, uninjured PG-13 appearance — NEVER resemble "
        "any real celebrity, actor, politician, public figure, or copyrighted franchise character. "
        "ANTI-SCENE-BLEED: NEVER copy rooms, stone arches, candles, bookshelves, furniture, or landscapes from the "
        "style reference into the background — keep the backdrop a pure uncluttered neutral studio surface. "
        "STRICT SINGLE PERSPECTIVE: zero split-screen, zero turnaround lineup, zero extra people, zero text labels or watermarks."
    )
    # Never inject the character's proper name into the image-generation prompt header so franchise or
    # celebrity-associated names (e.g., movie characters) never bias the model toward a real living actor's likeness.
    if has_style_reference_image and visual_cfg.get("source_type") in ("image", "video"):
        dna_note = f" Visual Style DNA: {dna_text}" if dna_text else ""
        return (
            "STRICT VISUAL STYLE TRANSFER: Use the attached Step 2 Master Style Key image STRICTLY for its rendering "
            f"medium, brushwork/surface texture, lighting, and color palette 100%.{dna_note} "
            "IGNORE all architecture, stone arches, candles, walls, or objects shown inside the style reference image. "
            f"{framing_guard}\n\nCharacter Portrait: {clean_pp}"
        )
    if has_style_reference_image:
        style_only = _strip_showcase_scene_nouns(step2_prompt) if prompt_in_sync else ""
        if dna_text:
            style_clause = f" ({dna_text})"
        elif style_only and visual_cfg.get("source_type") == "prompt":
            style_clause = f" ({style_only})"
        else:
            style_clause = ""
        return (
            "STRICT VISUAL STYLE MATCH: Use the attached Step 2 Master Style Key image STRICTLY for its rendering "
            f"medium, brushwork/surface texture, lighting, and color palette 100%{style_clause}. "
            "IGNORE all architecture, stone arches, candles, walls, or objects shown inside the style reference image. "
            f"{framing_guard}\n\nCharacter Portrait: {clean_pp}"
        )
    if step2_prompt:
        style_only = _strip_showcase_scene_nouns(step2_prompt) or step2_prompt
        return (
            f'STRICT VISUAL STYLE: Render strictly in this Step 2 Visual Style: "{style_only}". '
            f"{framing_guard}\n\nCharacter Portrait: {clean_pp}"
        )
    return f"{framing_guard}\n\nCharacter Portrait: {clean_pp}"


def build_character_full_body_prompt(
    project: dict[str, Any],
    asset: dict[str, Any],
    full_body_prompt: str,
    *,
    has_style_reference_image: bool,
    has_portrait_reference_image: bool,
) -> str:
    """Compile Image 2 (Full-Body Character) anchored to Image 1 Portrait (face + style + clean studio backdrop)."""
    style_cfg = get_normalized_style_config(project)
    visual_cfg = style_cfg.get("visual") or {}
    step2_prompt = (visual_cfg.get("prompt") or "").strip()
    dna_text = _format_style_dna_text(visual_cfg.get("analysis"))
    dna_note = f" Visual Style DNA: {dna_text}" if dna_text else ""
    clean_fb = _sanitize_asset_subject_prompt(full_body_prompt, "character", view="full_body")

    ref_clauses: list[str] = []
    if has_portrait_reference_image and not has_style_reference_image:
        # Preferred Portrait-First mode: Portrait already carries BOTH exact face AND Step 2 medium + clean studio backdrop!
        ref_clauses.append(
            "Use the attached Character Portrait as the STRICT FACIAL IDENTITY, COSTUME, AND VISUAL STYLE REFERENCE: "
            "preserve the EXACT same face, eyes, hair, age, upper outfit, rendering medium, brushwork/surface texture, "
            f"lighting, color palette, and clean plain neutral studio backdrop 100% with zero face drift.{dna_note}"
        )
    elif has_style_reference_image and has_portrait_reference_image:
        ref_clauses.append(
            "Use the first attached image (Step 2 Master Style Key) ONLY to reinforce the rendering medium, "
            f"brushwork/texture, lighting, and color palette — IGNORE all rooms, arches, and candles in it.{dna_note}"
        )
        ref_clauses.append(
            "Use the second attached image (Character Portrait) as the STRICT FACIAL IDENTITY & BACKDROP REFERENCE: "
            "preserve the EXACT same face, eyes, hair, age, upper outfit, and clean plain studio backdrop 100%."
        )
    elif has_style_reference_image:
        ref_clauses.append(
            f"Use the attached Step 2 Master Style Key image ONLY for rendering medium, texture, lighting, and palette — IGNORE its room/scenery.{dna_note}"
        )
    elif step2_prompt:
        style_only = _strip_showcase_scene_nouns(step2_prompt) or step2_prompt
        ref_clauses.append(f'Render strictly in this Step 2 Visual Style: "{style_only}".')

    framing_guard = (
        "CHARACTER FULL BODY (IMAGE 2 OF 2 — HEAD-TO-TOE SILHOUETTE & WARDROBE): Render ONE single full-body "
        "standing figure from head to toe (front or slight 3/4 view) centered on the SAME clean, plain, uncluttered "
        "neutral studio backdrop as the Portrait — NO candles, NO stone arches, NO walls, NO rooms, NO scenery behind "
        "the character. Leave generous headroom above hair/hat and show full footwear standing on a simple neutral "
        "studio ground. Match the exact collar, tie, cardigan, robe, and any held item shown in the Portrait; do NOT "
        "invent unrequested extra handheld props (such as wands or staffs not requested). "
        "ORIGINAL NON-CELEBRITY & PG-13 SAFETY: Preserve an original non-trademarked fictional everyday face and clean, "
        "uninjured PG-13 appearance (never resembling any real public figure, celebrity, or copyrighted franchise hero). "
        "STRICT SINGLE PERSPECTIVE: zero split-screen, zero turnaround lineup, zero inset portrait box, zero extra people, zero text labels."
    )
    return " ".join(ref_clauses + [framing_guard]) + f"\n\nCharacter Full Body: {clean_fb}"


def generate_character_portrait(
    project_id: str,
    asset_id: str,
    *,
    portrait_prompt: str | None = None,
    auto_heal: bool = True,
    fast_image: bool = False,
    preloaded_style: tuple[dict[str, Any], tuple[bytes, str] | None] | None = None,
) -> dict[str, Any]:
    """Generate Image 1 (Character Portrait) conditioned on Step 2 Style Key + View-Aware QA + auto-heal + IP adaptation."""
    from app.services.scene_studio import recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise ValueError("Asset not found.")

    profile = ensure_character_profile(asset, project)
    clean_p = _sanitize_asset_subject_prompt(
        (portrait_prompt or "").strip() or profile["portrait_prompt"],
        "character",
        view="portrait",
    )
    profile["portrait_prompt"] = clean_p

    next_ver = max(int(asset.get("version") or 0), int(profile.get("portrait_version") or 0)) + 1
    aspect_ratio = project.get("aspect_ratio") or "16:9"
    auto_healed = False
    trademark_adapted = False
    trademark_note = ""
    qa_report: dict[str, Any] | None = None

    if get_settings().is_mock_mode:
        img_bytes = render_mock_image(
            kind="character",
            title=f"{asset['name']} • Portrait",
            subtitle=clean_p,
            aspect_ratio=aspect_ratio,
            version=next_ver,
        )
        ext = ".png"
        mime = "image/png"
    else:
        visual_cfg, style_ref_bytes = preloaded_style if preloaded_style is not None else _load_step2_visual_style(project)
        _ensure_visual_style_dna(project, visual_cfg, style_ref_bytes)
        ref_images = [style_ref_bytes] if style_ref_bytes else []
        compiled = build_character_portrait_prompt(
            project,
            asset,
            clean_p,
            has_style_reference_image=bool(style_ref_bytes),
        )
        try:
            img_bytes, mime = _call_generate_image(
                compiled,
                aspect_ratio=aspect_ratio,
                reference_images=ref_images,
                fast_image=fast_image,
            )
        except Exception as gen_exc:
            if not _is_trademark_or_ip_image_block(gen_exc):
                raise
            adapted = adapt_trademark_asset_to_original(project, asset, error_message=str(gen_exc))
            asset = adapted["asset"]
            profile = ensure_character_profile(asset, project)
            clean_p = profile["portrait_prompt"]
            trademark_adapted = True
            trademark_note = adapted["adaptation_note"]
            compiled = build_character_portrait_prompt(
                project,
                asset,
                clean_p,
                has_style_reference_image=bool(style_ref_bytes),
            )
            img_bytes, mime = _call_generate_image(
                compiled,
                aspect_ratio=aspect_ratio,
                reference_images=ref_images,
                fast_image=fast_image,
            )
        qa_report = _inspect_asset_bytes_qa(
            project,
            asset,
            (img_bytes, mime),
            view="portrait",
            style_key_bytes=style_ref_bytes,
            visual_cfg=visual_cfg,
            subject_prompt_override=clean_p,
        )
        if auto_heal and _is_celebrity_likeness_qa_fail(qa_report) and not trademark_adapted:
            err_ctx = "; ".join(
                [str(qa_report.get("summary") or "").strip(), *[str(i).strip() for i in (qa_report.get("issues") or []) if str(i).strip()]]
            ).strip()
            logger.info(
                "Vision QA caught celebrity likeness on %s (%s); redesigning into original non-celebrity character.",
                asset["name"],
                err_ctx[:180],
            )
            try:
                adapted = adapt_trademark_asset_to_original(
                    project,
                    asset,
                    error_message=err_ctx,
                    reason="celebrity_likeness",
                )
                asset = adapted["asset"]
                profile = ensure_character_profile(asset, project)
                clean_p = _sanitize_asset_subject_prompt(profile["portrait_prompt"], "character", view="portrait")
                profile["portrait_prompt"] = clean_p
                trademark_adapted = True
                trademark_note = adapted["adaptation_note"]
                rebuilt_compiled = build_character_portrait_prompt(
                    project,
                    asset,
                    clean_p,
                    has_style_reference_image=bool(style_ref_bytes),
                )
                # Also carry over any non-likeness framing/angle fix (such as 3/4 view drift) on the fresh prompt
                angle_or_frame_qa = {
                    k: v
                    for k, v in qa_report.items()
                    if k not in ("rai_safety_status", "issues", "summary", "suggested_prompt_patch")
                }
                if any(
                    tok in err_ctx.lower()
                    for tok in ("3/4", "three-quarter", "three quarter", "straight-on", "headshot", "angle")
                ):
                    angle_or_frame_qa["issues"] = ["Enforce true three-quarter (3/4) camera angle instead of a straight-on headshot."]
                    rebuilt_compiled = _build_heal_prompt(rebuilt_compiled, angle_or_frame_qa, "character", view="portrait")
                img2, mime2 = _call_generate_image(
                    rebuilt_compiled,
                    aspect_ratio=aspect_ratio,
                    reference_images=ref_images,
                    fast_image=fast_image,
                )
                qa2 = _inspect_asset_bytes_qa(
                    project,
                    asset,
                    (img2, mime2),
                    view="portrait",
                    style_key_bytes=style_ref_bytes,
                    visual_cfg=visual_cfg,
                    subject_prompt_override=clean_p,
                )
                if _qa_rank(qa2) >= _qa_rank(qa_report) or qa2.get("rai_safety_status") == "pass":
                    img_bytes, mime, qa_report = img2, mime2, qa2
                    auto_healed = True
            except Exception as exc:
                logger.warning("Celebrity-likeness original redesign retry failed for %s: %s", asset["name"], exc)
        elif auto_heal and _needs_auto_heal(qa_report):
            logger.info(
                "Auto-healing Portrait for %s after QA caught: %s",
                asset["name"],
                "; ".join(qa_report.get("issues") or [qa_report.get("summary", "fail")]),
            )
            heal_prompt = _build_heal_prompt(compiled, qa_report, "character", view="portrait")
            try:
                img2, mime2 = _call_generate_image(
                    heal_prompt,
                    aspect_ratio=aspect_ratio,
                    reference_images=ref_images,
                    fast_image=fast_image,
                )
                qa2 = _inspect_asset_bytes_qa(
                    project,
                    asset,
                    (img2, mime2),
                    view="portrait",
                    style_key_bytes=style_ref_bytes,
                    visual_cfg=visual_cfg,
                    subject_prompt_override=clean_p,
                )
                if _qa_rank(qa2) >= _qa_rank(qa_report):
                    img_bytes, mime, qa_report = img2, mime2, qa2
                    auto_healed = True
            except Exception as exc:
                logger.warning("Portrait auto-heal retry failed for %s: %s", asset["name"], exc)
        ext = ".jpg" if "jpeg" in mime else (".webp" if "webp" in mime else ".png")

    stored_name = get_media_storage().put_bytes(img_bytes, ext, mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(img_bytes))
    profile["portrait_media_id"] = media["id"]
    profile["portrait_version"] = next_ver

    updated = db.update_asset(
        asset_id,
        visual_prompt=clean_p,
        media_id=media["id"],
        version=next_ver,
        qa_status="pending",
        character_profile_json=json.dumps(profile),
    )
    assert updated is not None
    if qa_report is None:
        qa_report = run_asset_vision_qa(project, updated, view="portrait")
    else:
        db.update_asset(
            asset_id,
            qa_status=qa_report["status"],
            qa_report_json=json.dumps(qa_report),
            approved=1 if qa_report["status"] == "pass" else 0,
        )
    refreshed = db.get_asset(asset_id)
    assert refreshed is not None
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])
    return {
        "asset": refreshed,
        "qa_report": qa_report,
        "auto_healed": auto_healed,
        "trademark_adapted": trademark_adapted,
        "trademark_adaptation_note": trademark_note,
        "character_profile": ensure_character_profile(refreshed, project),
    }


def generate_character_full_body(
    project_id: str,
    asset_id: str,
    *,
    full_body_prompt: str | None = None,
    auto_heal: bool = True,
    fast_image: bool = False,
    preloaded_style: tuple[dict[str, Any], tuple[bytes, str] | None] | None = None,
) -> dict[str, Any]:
    """Generate Image 2 (Full Body) anchored directly to Image 1 Portrait + Visual DNA + auto-heal + IP adaptation."""
    from app.services.scene_studio import recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise ValueError("Asset not found.")

    profile = ensure_character_profile(asset, project)
    # Always ensure Portrait exists first so Full Body locks exact face, hair, medium & studio backdrop from Portrait!
    if not (profile.get("portrait_media_id") or asset.get("media_id")):
        p_res = generate_character_portrait(
            project_id,
            asset_id,
            fast_image=fast_image,
            preloaded_style=preloaded_style,
        )
        asset = p_res["asset"]
        profile = ensure_character_profile(asset, project)

    clean_fb = _sanitize_asset_subject_prompt(
        (full_body_prompt or "").strip() or profile["full_body_prompt"],
        "character",
        view="full_body",
    )
    profile["full_body_prompt"] = clean_fb
    next_fb_ver = int(profile.get("full_body_version") or 0) + 1
    aspect_ratio = project.get("aspect_ratio") or "16:9"

    storage = get_media_storage()
    portrait_mid = profile.get("portrait_media_id") or asset.get("media_id")
    portrait_bytes: tuple[bytes, str] | None = None
    if portrait_mid:
        pm = db.get_media_file(portrait_mid)
        if pm:
            try:
                portrait_bytes = (storage.get_bytes(pm["stored_filename"]), pm["mime_type"])
            except FileNotFoundError:
                portrait_bytes = None

    visual_cfg, style_ref_bytes = preloaded_style if preloaded_style is not None else _load_step2_visual_style(project)
    _ensure_visual_style_dna(project, visual_cfg, style_ref_bytes)

    # CRITICAL ANTI-SCENE-BLEED: When Image 1 (Portrait) exists, pass ONLY [Portrait] as the visual reference!
    # Portrait already embodies the Step 2 Visual Style AND a clean plain studio backdrop — omitting the Step 2
    # scene-key image stops candles, stone arches, and rooms from bleeding behind the character's full-body figure.
    use_style_img_in_fb = bool(style_ref_bytes and not portrait_bytes)
    compiled_fb = build_character_full_body_prompt(
        project,
        asset,
        clean_fb,
        has_style_reference_image=use_style_img_in_fb,
        has_portrait_reference_image=bool(portrait_bytes),
    )

    auto_healed = False
    trademark_adapted = False
    trademark_note = ""
    if get_settings().is_mock_mode:
        img_bytes = render_mock_image(
            kind="character",
            title=f"{asset['name']} • Full Body",
            subtitle=clean_fb,
            aspect_ratio=aspect_ratio,
            version=next_fb_ver,
        )
        ext = ".png"
        mime = "image/png"
        fb_qa = {
            "status": "pass",
            "style_consistency_score": 96,
            "summary": "Full-body character matches Portrait facial identity and Step 2 Visual Style cleanly.",
            "issues": [],
            "suggested_prompt_patch": "",
        }
    else:
        ref_images: list[tuple[bytes, str]] = []
        if portrait_bytes:
            ref_images.append(portrait_bytes)
        elif style_ref_bytes:
            ref_images.append(style_ref_bytes)
        try:
            img_bytes, mime = _call_generate_image(
                compiled_fb,
                aspect_ratio=aspect_ratio,
                reference_images=ref_images,
                fast_image=fast_image,
            )
        except Exception as gen_exc:
            if not _is_trademark_or_ip_image_block(gen_exc):
                raise
            adapted = adapt_trademark_asset_to_original(project, asset, error_message=str(gen_exc))
            asset = adapted["asset"]
            profile = ensure_character_profile(asset, project)
            clean_fb = profile["full_body_prompt"]
            trademark_adapted = True
            trademark_note = adapted["adaptation_note"]
            # Drop any blocked trademarked portrait ref if full-body failed IP check and condition on style key
            retry_refs = [style_ref_bytes] if style_ref_bytes else []
            compiled_fb = build_character_full_body_prompt(
                project,
                asset,
                clean_fb,
                has_style_reference_image=bool(retry_refs),
                has_portrait_reference_image=False,
            )
            img_bytes, mime = _call_generate_image(
                compiled_fb,
                aspect_ratio=aspect_ratio,
                reference_images=retry_refs,
                fast_image=fast_image,
            )
            ref_images = retry_refs
        qa_skill = get_video_qa_skill_text()
        fb_qa_prompt = f"""You are auditing Image 2 (Full-Body Character Reference) against Image 1 (the Character's Portrait Reference).
{qa_skill}
Character: {asset['name']}
Full-body prompt: {clean_fb}
Check strictly:
1. FACIAL IDENTITY & WARDROBE LOCK: Does the full-body character's face, eyes, hair, age, collar/upper garment, and any held item match Image 1 (the Portrait)? Flag unrequested extra props (e.g., an invented wand).
2. FULL-BODY SINGLE PERSPECTIVE & STUDIO BACKDROP: Is the character shown head-to-toe with generous headroom and full footwear in ONE clean standing view on a plain neutral studio backdrop matching Image 1 (FAIL/WARN if candles, stone arches, rooms, turnaround lineups, split-screens, inset boxes, extra people, or text appear)?
3. STYLE COHESION: Does the exact rendering medium, brushwork/texture, palette, and lighting match Image 1?
PRAGMATIC PRODUCTION STANDARD: Mark `status="pass"` when facial identity, wardrobe, head-to-toe framing, medium, and neutral backdrop are genuinely production-ready for Step 4 video. Do NOT flag `warn` over subtle neutral-backdrop brushwork texture or minor non-critical nuances.
If warn/fail, write a concise subject-only `suggested_prompt_patch` (no hardcoded medium words)."""
        fb_qa = gemini_service.inspect_asset_vision_qa(
            fb_qa_prompt,
            VisionQAReport,
            style_key_bytes=portrait_bytes or style_ref_bytes,
            candidate_bytes=(img_bytes, mime),
        ).model_dump()

        if auto_heal and _needs_auto_heal(fb_qa):
            logger.info(
                "Auto-healing Full Body for %s after QA caught: %s",
                asset["name"],
                "; ".join(fb_qa.get("issues") or [fb_qa.get("summary", "fail")]),
            )
            heal_fb = _build_heal_prompt(compiled_fb, fb_qa, "character", view="full_body")
            try:
                img2, mime2 = _call_generate_image(
                    heal_fb,
                    aspect_ratio=aspect_ratio,
                    reference_images=ref_images,
                    fast_image=fast_image,
                )
                qa2 = gemini_service.inspect_asset_vision_qa(
                    fb_qa_prompt,
                    VisionQAReport,
                    style_key_bytes=portrait_bytes or style_ref_bytes,
                    candidate_bytes=(img2, mime2),
                ).model_dump()
                if _qa_rank(qa2) >= _qa_rank(fb_qa):
                    img_bytes, mime, fb_qa = img2, mime2, qa2
                    auto_healed = True
            except Exception as exc:
                logger.warning("Full-body auto-heal retry failed for %s: %s", asset["name"], exc)
        ext = ".jpg" if "jpeg" in mime else (".webp" if "webp" in mime else ".png")

    stored_name = storage.put_bytes(img_bytes, ext, mime_type=mime)
    media = db.create_media_file(project_id, stored_name, mime, len(img_bytes))
    profile["full_body_media_id"] = media["id"]
    profile["full_body_version"] = next_fb_ver
    profile["full_body_qa_status"] = fb_qa.get("status", "pass")
    profile["full_body_qa_report"] = fb_qa
    profile["full_body_compiled_prompt"] = compiled_fb

    updated = db.update_asset(
        asset_id,
        character_profile_json=json.dumps(profile),
        approved=1 if (asset.get("qa_status") == "pass" and fb_qa.get("status") == "pass") else int(bool(asset.get("approved"))),
    )
    assert updated is not None
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])
    return {
        "asset": updated,
        "qa_report": fb_qa,
        "auto_healed": auto_healed,
        "trademark_adapted": trademark_adapted,
        "trademark_adaptation_note": trademark_note,
        "character_profile": ensure_character_profile(updated, project),
    }


def generate_character_persona(
    project_id: str,
    asset_id: str,
    *,
    mode: Literal["both", "portrait", "full_body", "reel"] = "both",
    portrait_prompt: str | None = None,
    full_body_prompt: str | None = None,
    prompt_override: str | None = None,
    include_video: bool = False,
    include_voice_preview: bool = False,
    duration_sec: int = 3,
    fast_image: bool = False,
    preloaded_style: tuple[dict[str, Any], tuple[bytes, str] | None] | None = None,
    on_step_ready: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Flow-style 2-Image Character Pipeline: Portrait -> Full Body (using Portrait as ref), plus optional 3s Reel & Voice."""
    from app.services.scene_studio import recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise ValueError("Asset not found.")
    if asset["kind"] != "character":
        raise ValueError("Flow-style Character generation applies to Character assets.")

    effective_portrait_prompt = portrait_prompt or prompt_override
    qa_report: dict[str, Any] = asset.get("qa_report") or {"status": asset.get("qa_status", "pass")}
    adapt_note = ""

    if mode == "portrait":
        p_res = generate_character_portrait(
            project_id,
            asset_id,
            portrait_prompt=effective_portrait_prompt,
            fast_image=fast_image,
            preloaded_style=preloaded_style,
        )
        asset = p_res["asset"]
        qa_report = p_res["qa_report"]
        adapt_note = p_res.get("trademark_adaptation_note") or ""
    elif mode == "full_body":
        fb_res = generate_character_full_body(
            project_id,
            asset_id,
            full_body_prompt=full_body_prompt,
            fast_image=fast_image,
            preloaded_style=preloaded_style,
        )
        asset = fb_res["asset"]
        qa_report = fb_res["qa_report"]
        adapt_note = fb_res.get("trademark_adaptation_note") or ""
    else:
        # mode == "both" or mode == "reel": Portrait first, push progressive preview, then Full Body
        if mode == "both" or not asset.get("media_id") or effective_portrait_prompt:
            p_res = generate_character_portrait(
                project_id,
                asset_id,
                portrait_prompt=effective_portrait_prompt,
                fast_image=fast_image,
                preloaded_style=preloaded_style,
            )
            asset = p_res["asset"]
            qa_report = p_res["qa_report"]
            adapt_note = p_res.get("trademark_adaptation_note") or ""
            if on_step_ready:
                on_step_ready()
        profile_now = ensure_character_profile(asset, project)
        # If Portrait adapted a trademarked character, use the adapted full_body_prompt rather than the stale input
        eff_fb_prompt = None if adapt_note else full_body_prompt
        if mode == "both" or not profile_now.get("full_body_media_id") or eff_fb_prompt:
            fb_res = generate_character_full_body(
                project_id,
                asset_id,
                full_body_prompt=eff_fb_prompt,
                fast_image=fast_image,
                preloaded_style=preloaded_style,
            )
            asset = fb_res["asset"]
            if fb_res.get("trademark_adaptation_note"):
                adapt_note = fb_res["trademark_adaptation_note"]
            if fb_res["qa_report"].get("status") != "pass":
                qa_report = fb_res["qa_report"]

    profile = ensure_character_profile(asset, project)
    base_voice = profile["base_voice"]
    dur = max(3, min(5, int(duration_sec or 3)))
    storage = get_media_storage()
    visual_cfg, _ = _load_step2_visual_style(project)
    style_key_id = visual_cfg.get("keyframe_media_id") or (
        visual_cfg.get("media_id") if visual_cfg.get("media_kind") == "image" else None
    )
    portrait_id = profile.get("portrait_media_id") or asset.get("media_id")
    full_body_id = profile.get("full_body_media_id")

    # Optional 3s Living Character Motion Reel (uses [Style Key, Portrait, Full Body] as references!)
    wants_video = include_video or mode == "reel"
    if wants_video:
        ref_image_ids: list[str] = []
        for mid in (style_key_id, portrait_id, full_body_id):
            if mid and mid not in ref_image_ids:
                ref_image_ids.append(mid)

        compiled_reel_prompt = compile_character_reel_video_prompt(
            project,
            asset,
            duration_sec=dur,
            has_style_reference_image=bool(style_key_id),
            has_portrait_image=bool(portrait_id),
        )
        profile["character_video_compiled_prompt"] = compiled_reel_prompt
        next_vid_ver = int(profile.get("character_video_version") or 0) + 1
        aspect_ratio = project.get("aspect_ratio") or "16:9"
        base_img_bytes: bytes | None = None
        if full_body_id or portrait_id:
            bm = db.get_media_file(full_body_id or portrait_id)  # type: ignore[arg-type]
            if bm and storage.exists(bm["stored_filename"]):
                base_img_bytes = storage.get_bytes(bm["stored_filename"])

        if get_settings().is_mock_mode:
            vid_bytes, vid_mime, vid_ext = render_mock_temporal_style_mp4(
                f"Character Reel: {asset['name']}",
                aspect_ratio=aspect_ratio,
                duration_sec=dur,
                version=next_vid_ver,
                base_image_bytes=base_img_bytes,
            )
        else:
            vid_bytes, _interaction_id = gemini_service.generate_scene_video(
                compiled_prompt=compiled_reel_prompt,
                reference_media_ids=ref_image_ids,
                aspect_ratio=aspect_ratio,
                duration_sec=dur,
                resolution="720p",
            )
            vid_mime = "video/mp4"
            vid_ext = ".mp4"

        stored_vid = storage.put_bytes(vid_bytes, vid_ext, mime_type=vid_mime)
        vid_media = db.create_media_file(project_id, stored_vid, vid_mime, len(vid_bytes))
        profile["character_video_media_id"] = vid_media["id"]
        profile["character_video_version"] = next_vid_ver
        profile["character_video_duration_sec"] = dur
        profile["use_video_reference"] = True

    if include_voice_preview or (wants_video and not profile.get("voice_preview_media_id")):
        prev = preview_tts_voice(
            project_id,
            voice=base_voice,
            sample_dialogue=profile["sample_dialogue"],
            performance_style=profile["performance_style"],
        )
        profile["voice_preview_media_id"] = prev["media_id"]

    updated = db.update_asset(
        asset_id,
        character_profile_json=json.dumps(profile),
        approved=1 if qa_report.get("status") == "pass" else int(bool(asset.get("approved"))),
    )
    assert updated is not None

    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])

    adapt_suffix = f" — {adapt_note}" if adapt_note else ""
    msg_map = {
        "portrait": f"Portrait generated for {updated['name']} — ready to generate Full Body using this face reference.{adapt_suffix}",
        "full_body": f"Full Body generated for {updated['name']} using the Portrait as facial reference.{adapt_suffix}",
        "reel": f"3s Living Character Reel ready for {updated['name']}.{adapt_suffix}",
        "both": f"Portrait & Full Body ready for {updated['name']} (Full Body locked to Portrait face).{adapt_suffix}",
    }
    return {
        "asset": updated,
        "qa_report": qa_report,
        "trademark_adapted": bool(adapt_note),
        "trademark_adaptation_note": adapt_note,
        "character_profile": ensure_character_profile(updated, project),
        "message": msg_map.get(mode, msg_map["both"]),
    }


class CharacterActingSuggestion(BaseModel):
    acting_style: str = Field(
        description=(
            "Concise 1-2 sentence concrete physical acting profile (posture/weight, gait/tempo, 1-2 signature "
            "hand/eye mannerisms, and emotional reaction rhythm) — observable physical verbs only, max 420 chars."
        )
    )
    rationale: str = Field(
        description="One concise sentence explaining how this physicality distinguishes this character in video scenes."
    )


def suggest_character_acting_style(
    project_id: str,
    asset_id: str,
    *,
    feedback: str = "",
) -> dict[str, Any]:
    """Generate or refine a character's physical acting_style using character-acting-physicality skill & recompile scenes."""
    from app.services.scene_studio import recompile_scene

    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    asset = db.get_asset(asset_id)
    if not asset or asset["project_id"] != project_id:
        raise ValueError("Asset not found.")
    if asset["kind"] != "character":
        raise ValueError("Character acting profiles can only be generated for Character assets.")

    profile = ensure_character_profile(asset, project)
    clean_fb = (feedback or "").strip()[:400]
    prev_acting = (profile.get("acting_style") or "").strip()

    if get_settings().is_mock_mode:
        low_name = asset["name"].lower()
        if clean_fb:
            acting = (
                f"Moves with {clean_fb.rstrip('.')}; carries distinct weight in shoulders and footsteps, "
                "pauses a half-beat on eye-line shifts, and uses deliberate grounded hand gestures."
            )
            rationale = f"Tailored {asset['name']}'s movement profile directly around your direction."
        elif "harry" in low_name or "wizard" in low_name:
            acting = (
                "Curious, slightly guarded shoulders when entering unfamiliar spaces; pushes round spectacles higher "
                "with two fingers when puzzled, hesitates half a beat before stepping closer, eyes widening with quiet wonder."
            )
            rationale = "Captures iconic guarded curiosity and signature spectacles adjustment for instant character recognition."
        elif "mentor" in low_name or "dumbledore" in low_name or "scholar" in low_name:
            acting = (
                "Unhurried upright stance with serene weight; clasps hands calmly at waist, turns head slowly with steady "
                "warm eye contact, and signals encouragement with a gentle deliberate nod."
            )
            rationale = "Unhurried grounded stillness visually contrasts a calm mentor against faster youthful characters."
        else:
            acting = (
                f"Alert weight-shifted stance tailored to {asset['name']}; glances decisively before stepping forward, "
                "holds brief stillness when surprised, and completes every physical gesture with clear hand follow-through."
            )
            rationale = f"Gives {asset['name']} distinct camera-readable posture, tempo, and reaction rhythm in Step 4 clips."
    else:
        acting_skill = get_character_acting_skill_text()
        ai_actor_skill = get_core_skill_text("ai-actor-performance")
        scenes = db.list_scenes(project_id)
        linked_beats = [
            f"- Scene {s['scene_index']} ({s['title']}): {s.get('beat_summary') or s.get('narration_text', '')[:120]}"
            for s in scenes
            if asset_id in (s.get("asset_ids") or [])
        ][:4]
        beats_ctx = "\n".join(linked_beats) if linked_beats else "(Character appears across the story.)"
        fb_clause = (
            f"\nCreator Steering Direction (HIGHEST PRIORITY): \"{clean_fb}\"\n"
            if clean_fb
            else (
                f"\nPrevious acting profile to improve/freshen (avoid repeating verbatim): \"{prev_acting}\"\n"
                if prev_acting
                else ""
            )
        )
        prompt = f"""You are StoryCraft's Movement & Acting Director. Write a crisp, concrete physical acting profile (`acting_style`) for this character that will shape how Gemini Omni 1.2 Flash animates their movements in every scene.

Story Title: {project.get('title', 'Untitled Film')}
Premise: {project.get('premise', '')}
Character Name: {asset['name']}
Character Description: {asset.get('description', '')}
Character Voice & Performance: {profile.get('base_voice', '')} — {profile.get('performance_style', '')}
Scenes Where Character Appears:
{beats_ctx}{fb_clause}
Mandatory Acting & Performance Craft Skills:
{acting_skill}

{ai_actor_skill}

Output 1–2 concrete physical sentences covering posture/weight, gait/tempo, 1–2 signature hand/eye mannerisms, and emotional reaction rhythm (strictly observable body mechanics, zero abstract adjectives alone)."""
        res = gemini_service.generate_structured(
            prompt,
            CharacterActingSuggestion,
            model=MODEL_PLANNER,
            fast=True,
            thinking_level="LOW",
        )
        acting = res.acting_style.strip()[:600]
        rationale = res.rationale.strip()

    profile["acting_style"] = acting
    profile["acting_rationale"] = rationale
    updated = db.update_asset(asset_id, character_profile_json=json.dumps(profile))
    assert updated is not None

    recompiled_count = 0
    for sc in db.list_scenes(project_id):
        recompile_scene(project_id, sc["id"])
        if asset_id in (sc.get("asset_ids") or []):
            recompiled_count += 1

    return {
        "asset": updated,
        "character_profile": ensure_character_profile(updated, project),
        "acting_style": acting,
        "rationale": rationale,
        "recompiled_scenes": recompiled_count,
        "message": f"Updated acting style for {updated['name']} and reshaped {recompiled_count} scene prompt(s).",
    }
