"""Stage 1 Story Planner, Adaptive Clarifier, and Reject-to-Rulebook Failure Synthesizer."""

from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.config import MAX_OMNI_REFERENCE_IMAGES, MODEL_PLANNER, VoiceName, get_settings
from app.db import db
from app.seed_rules import PACING_TEMPLATES
from app.services.gemini_client import gemini_service
from app.services.mock_provider import mock_blueprint, mock_intake_questions
from app.services.prompt_compiler import (
    compile_scene_prompt,
    compile_temporal_style_video_prompt,
    compute_recommended_duration,
    normalize_tts_markup_tags,
    sanitize_continuous_temporal_style,
    strip_vocal_markup_tags,
)
from app.services.script_parser import (
    MAX_SCRIPT_SCENES,
    extract_script_scene_blocks,
    infer_script_metadata_heuristic,
)

logger = logging.getLogger(__name__)
from app.services.skill_registry import (
    get_character_acting_skill_text,
    get_planner_skill_context,
    get_planner_skill_digest,
    get_rai_safety_skill_text,
    get_style_suggestion_skill_ids,
    get_voice_dialogue_skill_text,
)


# ---------- Structured Output Schemas for Gemini 4 Hydrogen ----------

class IntakeQuestionItem(BaseModel):
    id: str = Field(description="Short snake_case key (e.g., visual_style, color_palette, narrator_tone).")
    question: str = Field(description="Concise creative question for the director.")
    suggestions: list[str] = Field(description="3-4 evocative quick-select option chips.")
    default: str = Field(description="Recommended default option.")


class IntakeQuestionsResponse(BaseModel):
    suggested_title: str = Field(description="Short punchy film title.")
    questions: list[IntakeQuestionItem] = Field(description="Exactly 3 focused creative questions.")


class BlueprintStyleGuide(BaseModel):
    visual_style: str = Field(description="Concise 1-sentence visual look, medium, and color mood tailored to this story.")
    color_palette: str = Field(description="Short color palette summary (3-5 colors).")
    lighting: str = Field(description="Concise lighting mood.")
    camera_language: str = Field(description="Concise camera motion style.")
    temporal_style: str = Field(
        default="",
        description="Concise 1-2 sentence temporal motion, camera movement, and pacing style tailored to this story's cinema lineage.",
    )
    suggested_narrator_voice: VoiceName = Field(
        default="Charon",
        description="Best matching Gemini 3.8 Flash TTS narrator voice (from all 30 official studio voices) cast specifically for this story's world, tone, and audience.",
    )
    narrator_tone: str = Field(
        description="Story-specific narrator vocal delivery direction for Step 2 Audio (passed via SpeechMetadata, never spoken aloud)."
    )
    audio_style: str = Field(
        default="",
        description="Non-vocal musical score and ambient soundscape direction tailored to this story (for Gemini Omni SOUND blocks & Step 2 hint).",
    )
    music_score_prompt: str = Field(
        default="",
        description=(
            "Cohesive film-wide Lyria 3 music score prompt specifying genre, instrumentation, BPM/tempo, "
            "and dynamic emotional arc (instrumental-first unless a vocal music-video playbook)."
        ),
    )
    style_key_prompt: str = Field(
        description="Vivid 1-2 sentence Nano Banana Pro (gemini-3-pro-image) Visual Style anchor prompt inspired authentically by this story's world or cinematic lineage."
    )
    visual_rationale: str = Field(
        default="",
        description="Short 1-sentence explanation of why this visual style fits this specific story.",
    )
    temporal_rationale: str = Field(
        default="",
        description="Short 1-sentence explanation of why this temporal/camera rhythm fits this specific story.",
    )
    audio_rationale: str = Field(
        default="",
        description="Short 1-sentence explanation of why this narrator voice and audio direction fit this specific story.",
    )
    music_rationale: str = Field(
        default="",
        description="Short 1-sentence explanation of why this Lyria musical score palette fits this story's emotional arc.",
    )


class BlueprintAssetItem(BaseModel):
    name: str
    description: str = Field(description="Concrete physical/material description for ONE single camera perspective, avoiding generic archetypes.")
    visual_prompt: str = Field(
        description=(
            "Clean subject-only visual description for ONE single coherent camera perspective (NEVER combine exterior + "
            "interior cutaways, split-screens, picture-in-picture insets, or multi-angle turnarounds in one asset; split "
            "dual-view needs into two separate assets instead). For props & sets: one clean isolated view with zero people "
            "and zero text labels. Do NOT hardcode an art style/medium; Step 2 supplies the visual style."
        )
    )
    portrait_prompt: str = Field(
        default="",
        description=(
            "For characters ONLY: dedicated head-and-shoulders close-up portrait prompt locking exact face, eyes, hair, "
            "age, expression, and neckline/headwear on an uncluttered neutral backdrop (Step 2 supplies the rendering style)."
        ),
    )
    full_body_prompt: str = Field(
        default="",
        description=(
            "For characters ONLY: dedicated head-to-toe standing full-body prompt describing posture, body proportions, "
            "complete outfit fabrics/colors, footwear, and signature accessories — generated using the Portrait as facial reference."
        ),
    )
    suggested_voice: Optional[VoiceName] = Field(
        default=None,
        description="For characters ONLY: best matching Gemini 3.8 Flash TTS base voice from the 30 studio voices.",
    )
    voice_performance: str = Field(
        default="",
        description="For characters ONLY: concise 1-line vocal performance direction (tone, age, pacing, warmth).",
    )
    sample_dialogue: str = Field(
        default="",
        description="For characters ONLY: 1 short characteristic audition line (<=120 chars) for voice preview.",
    )
    acting_style: str = Field(
        default="",
        description=(
            "For characters ONLY: 1-2 concrete physical sentences describing posture, gait/tempo, signature hand/eye "
            "mannerisms, and emotional reaction rhythm (observable body mechanics only — shapes every Step 4 video clip)."
        ),
    )


class BlueprintSceneItem(BaseModel):
    title: str
    beat_summary: str
    narration_text: str = Field(
        description=(
            "Spoken-for-the-ear off-screen narrator voiceover line (10-19 spoken words; STRICT MAX 20 spoken words "
            "excluding inline tags). Write in natural breath units with contractions, staccato/legato contrast, ellipses (...), "
            "em-dashes (—), and 1-3 optional verified angle-bracket vocal cues (<short pause>, <long pause>, <breath>, <sigh>, "
            "<gasp>, <chuckle>, <whispering>) — NEVER square brackets [like this], NEVER flat literary prose. "
            "Leave EMPTY ('') on dialogue or music_action scenes."
        )
    )
    narration_delivery: str = Field(
        default="",
        description=(
            "Per-scene physical vocal delivery & emotion cue for Gemini 3.8 Flash TTS SpeechMetadata.style "
            "(e.g. 'Hushed close-mic wonder with a faint weary quiver, unhurried breathy cadence' or "
            "'Voice trembling softly, tight throat, fragile slow pace'). Leave empty if narration_text is empty."
        ),
    )
    on_screen_text: str = Field(default="", description="Optional 1-5 word date/title card or empty string.")
    action_prompt: str = Field(
        description=(
            "Structured shot plan starting with 'SEQUENCE: <single continuous take OR N setups with cut triggers in continuous real time; what moves vs stays still>' "
            "followed by numbered beats ('Shot 1 [0-4s]: Start frame: ... Action: ... Ends on: ...'). "
            "Every shot MUST state what is already in frame at the start, step-by-step physical actions in order "
            "(hands/eyes/body, cue -> reaction, camera stopping cue), and the exact visual moment it ends. "
            "Whenever a character or on-camera Host speaks in a shot, write their exact quoted spoken line right beside "
            'their physical acting cue (e.g., Storyteller Host smiles at the camera and says warmly: "Did you know owls are nocturnal?").'
        )
    )
    audio_prompt: str = Field(
        description=(
            "Chronological SOUND timeline in the exact order heard (e.g., opening ambient cue, on-screen character "
            "spoken dialogue cues synced to shots when characters speak, ordered foley tied to physical actions, "
            "quiet pause for emotional landing, subtle musical swell ducked cleanly beneath speech)."
        )
    )
    audio_mode: Literal["dialogue", "narration", "music_action", "ambient_only"] = Field(
        default="narration",
        description=(
            "Intentional audio role for this scene: 'dialogue' (characters speak on screen; narration_text empty), "
            "'narration' (off-screen narrator overlay), 'music_action' (zero talking — pure visual action/montage/reveal "
            "driven by Lyria music overlay + crisp diegetic foley), or 'ambient_only' (quiet atmospheric soundscape)."
        ),
    )
    music_cue_hint: str = Field(
        default="",
        description="Optional short per-scene Lyria musical cue direction (mood/tempo shift) especially for 'music_action' scenes.",
    )
    story_scene_number: int = Field(
        default=0,
        description=(
            "1-based dramatic Scene container number uniting consecutive shots filmed inside the SAME constant set/location "
            "(e.g., Shots 1-3 in Ballroom -> 1; Shots 4-6 in Courtyard -> 2). Leave 0 to auto-group by shared location."
        ),
    )
    story_scene_title: str = Field(
        default="",
        description="Short dramatic Scene name for the shared set container (e.g., 'Capulet Masquerade Ballroom', 'Balcony Courtyard').",
    )
    story_scene_blocking: str = Field(
        default="",
        description=(
            "Constant spatial layout, geography, and character blocking map shared across EVERY shot in this Scene "
            "(e.g., 'Candles along stone walls; balcony railing upper-left; Juliet above, Romeo in moonlit cypress shadows below')."
        ),
    )
    story_scene_lighting: str = Field(
        default="",
        description="Constant lighting & time-of-day state locked across every shot in this Scene (e.g., 'Warm amber candlelight glow').",
    )
    continuity_mode: Literal["auto", "establish", "cut_anchor", "continuous_start_frame", "independent"] = Field(
        default="auto",
        description=(
            "Within-scene continuity role: 'establish' for Shot 1 of a new Scene, 'cut_anchor' for Shot 2+ in the SAME Scene "
            "filmed from a new angle/reverse/close-up using the previous shot's frame as a spatial blocking anchor, "
            "'continuous_start_frame' for Shot 2+ continuing unbroken camera motion directly from the previous shot's ending frame, "
            "or 'independent' for a standalone cut."
        ),
    )
    asset_names: list[str] = Field(
        description="Up to 5 exact names from locations/characters/props appearing in this scene, ordered Locations first, then Characters, then Props."
    )


class StoryBlueprintResponse(BaseModel):
    title: str
    style_guide: BlueprintStyleGuide
    characters: list[BlueprintAssetItem]
    props: list[BlueprintAssetItem]
    locations: list[BlueprintAssetItem]
    scenes: list[BlueprintSceneItem]


class ScriptScenesExpansionResponse(BaseModel):
    scenes: list[BlueprintSceneItem]


class FailureDiagnosisResponse(BaseModel):
    patched_action_prompt: str = Field(
        description=(
            "Rewritten structured shot plan ('SEQUENCE: ...' + 'Shot 1 [0-Xs]: Start frame: ... Action: ... Ends on: ...') "
            "that fixes the reported issue with concrete step-by-step physical action and clear ending cues."
        )
    )
    rule_category: Literal["character", "prop", "action", "composition", "audio", "text"]
    rule_symptom: str = Field(description="Concise description of the failure mode.")
    rule_instruction: str = Field(
        description="Reusable general prompt-engineering guardrail preventing this issue in future scenes."
    )


# ---------- Planner Operations ----------

def create_intake_questions(premise: str, audience: str, target_duration_sec: int, pacing_template: str) -> tuple[str, list[dict[str, Any]]]:
    """Generate 3 minimal adaptive questions missing from the creator's 1-liner premise."""
    if get_settings().is_mock_mode:
        title = premise.strip()[:52].rstrip(".") or "Untitled Film"
        if "balloon" in premise.lower() or "montgolfier" in premise.lower():
            title = "Skyward: The First Hot Air Balloon"
        elif "arthur" in premise.lower() or "sword" in premise.lower():
            title = "The Sword in the Stone"
        return title, mock_intake_questions(premise, pacing_template)

    template = PACING_TEMPLATES.get(pacing_template, PACING_TEMPLATES["historical_mini_doc"])
    prompt = f"""You are an AI film director running Stage 1 intake for a short stylized story film.
Creator's premise: {premise}
Target audience: {audience}
Target film duration: {target_duration_sec} seconds
Pacing template: {template['name']} ({template['description']})

Ask ONLY the 3 essential creative questions still needed (visual style & color mood, temporal/motion pacing style, and narrator tone) so we can generate a full production roadmap without overwhelming the creator. Provide 3-4 vivid, tactile quick-pick suggestions per question."""

    res = gemini_service.generate_structured(
        prompt,
        IntakeQuestionsResponse,
        model=MODEL_PLANNER,
        fast=True,
        thinking_level="MINIMAL",
    )
    return res.suggested_title, [q.model_dump() for q in res.questions]


# ---------- Single-Perspective Enforcement & Automatic Dual-View Splitter ----------

_NEGATED_MULTI_VIEW_RE = re.compile(
    r"\b(?:no|zero|never|without|avoid)\s+(?:a\s+|an\s+|any\s+)?"
    r"(?:cutaway|cross[\s-]?section|split[\s-]?screen|multi[\s-]?angle|turnaround|dual[\s-]?view|two[\s-]?view)s?\b",
    re.IGNORECASE,
)

_EXPLICIT_DUAL_VIEW_RE = re.compile(
    r"\b(?:cutaway|cross[\s-]?section|split[\s-]?screen|two\s+(?:views|perspectives)|dual[\s-]?view|"
    r"exterior\s+and\s+interior|interior\s+and\s+exterior|inside\s+and\s+outside|outside\s+and\s+inside|"
    r"side[\s-]?by[\s-]?side\s+views?|front\s+and\s+back\s+views?)\b",
    re.IGNORECASE,
)

_EXTERIOR_VESSEL_OR_BUILDING_RE = re.compile(
    r"\b(?:airplane|jetliner|aircraft|airliner|plane|train|locomotive|ship|starship|shuttle|freighter|cruiser|"
    r"space\s+station|orbital\s+station|capsule|rover|airship|boat|submarine|spaceship|rocket|"
    r"bus|coach|carriage|car|van|house|castle|palace|cottage|mansion|lighthouse|workshop|tower|tent|"
    r"temple|observatory|laboratory|greenhouse|tavern|library|hangar|cathedral|vault)\b",
    re.IGNORECASE,
)

_INTERIOR_SPACE_OR_SEATING_RE = re.compile(
    r"\b(?:passenger\s+seats?|cabin\s+seats?|cabin\s+interior|cockpit\s+interior|interior\s+cabin|"
    r"inside\s+(?:the\s+)?cabin|fabric\s+passenger\s+seats?|leather\s+seats?|aisle\s+and\s+seats?|"
    r"seating\s+area|dining\s+room|throne\s+room|living\s+room|control\s+room|bridge\s+interior|"
    r"command\s+bridge|helm\s+console|sleeping\s+quarters|cabin\s+windows?\s+and\s+[^.;]*seats?)\b",
    re.IGNORECASE,
)

_ALREADY_SINGLE_VIEW_NAME_RE = re.compile(
    r"\b(?:exterior|interior|cabin|inside|outside|cockpit|room|hall|deck|front|back|close-?up|closed|open)\b",
    re.IGNORECASE,
)

_SCENE_INTERIOR_CUE_RE = re.compile(
    r"\b(?:inside|interior|cabin|seat|seated|window\s+seat|cockpit|aisle|aboard|room|hall|indoors|"
    r"buckle|tray\s+table|bridge|control\s+console|corridor|helm|airlock\s+interior|chamber)\b",
    re.IGNORECASE,
)

_SCENE_EXTERIOR_CUE_RE = re.compile(
    r"\b(?:outside|exterior|flying|flies|soaring|sky|clouds|runway|takeoff|taking\s+off|landing|"
    r"wing|fuselage|approach|facade|aerial|orbit|orbital|hull|thrusters|silhouette|approaching)\b",
    re.IGNORECASE,
)


def asset_demands_dual_perspectives(name: str, description: str, visual_prompt: str) -> bool:
    """Return True when a single prop/location asset tries to describe two distinct perspectives at once."""
    if _ALREADY_SINGLE_VIEW_NAME_RE.search(name or ""):
        return False
    combined = f"{description or ''} {visual_prompt or ''}"
    scrubbed = _NEGATED_MULTI_VIEW_RE.sub("", combined)
    if _EXPLICIT_DUAL_VIEW_RE.search(scrubbed):
        return True
    return bool(
        _EXTERIOR_VESSEL_OR_BUILDING_RE.search(scrubbed)
        and _INTERIOR_SPACE_OR_SEATING_RE.search(scrubbed)
    )


def scenes_demand_dual_perspectives(
    name: str,
    description: str,
    visual_prompt: str,
    linked_scenes: list[dict[str, Any]],
) -> bool:
    """Return True when a vessel/building/space asset is used in BOTH exterior AND interior scenes."""
    if not linked_scenes or _ALREADY_SINGLE_VIEW_NAME_RE.search(name or ""):
        return False
    combined = f"{name or ''} {description or ''} {visual_prompt or ''}"
    if not _EXTERIOR_VESSEL_OR_BUILDING_RE.search(combined):
        return False
    has_ext_scene = False
    has_int_scene = False
    for sc in linked_scenes:
        stext = f"{sc.get('title', '')} {sc.get('beat_summary', '')} {sc.get('action_prompt', '')}"
        ext_hit = bool(_SCENE_EXTERIOR_CUE_RE.search(stext))
        int_hit = bool(_SCENE_INTERIOR_CUE_RE.search(stext))
        if ext_hit:
            has_ext_scene = True
        if int_hit:
            has_int_scene = True
    return has_ext_scene and has_int_scene


def _strip_cutaway_words(text: str) -> str:
    cleaned = re.sub(
        r"\b(?:with\s+(?:an?\s+)?)?(?:cutaway|cross[\s-]?section|split[\s-]?screen|exterior\s+and\s+interior|"
        r"interior\s+and\s+exterior|inside\s+and\s+outside|two\s+views?)\b",
        "",
        text or "",
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s{2,}", " ", cleaned).strip(" ,;:-")


def split_dual_perspective_blueprint_assets(bp: dict[str, Any]) -> dict[str, Any]:
    """Deterministically split any prop/location demanding two perspectives (e.g. exterior + interior) into grouped single-view assets."""
    props = list(bp.get("props") or [])
    locations = list(bp.get("locations") or [])
    scenes = [dict(sc) for sc in (bp.get("scenes") or [])]

    new_props: list[dict[str, Any]] = []
    new_locations: list[dict[str, Any]] = []
    split_map: dict[str, tuple[str, str]] = {}  # old_lower_name -> (ext_name, int_name)

    def _linked_scenes_for(asset_name: str) -> list[dict[str, Any]]:
        key = (asset_name or "").strip().lower()
        return [
            sc for sc in scenes
            if any(str(n).strip().lower() == key for n in (sc.get("asset_names") or []))
        ]

    def _make_pair(item: dict[str, Any], orig_kind: str, rationale: str) -> tuple[dict[str, Any], dict[str, Any]]:
        base_name = (item.get("name") or "Subject").strip()
        clean_desc = _strip_cutaway_words(item.get("description") or "")
        clean_vp = _strip_cutaway_words(item.get("visual_prompt") or clean_desc)
        ext_name = f"{base_name} (Exterior)"
        int_name = f"{base_name} (Interior)"
        group_id = f"vg_{uuid.uuid4().hex[:12]}"
        ext_item = {
            "name": ext_name,
            "description": f"Exterior view of {base_name}: {clean_desc}" if clean_desc else f"Clean single exterior view of {base_name}.",
            "visual_prompt": (
                f"Single coherent intact exterior perspective of {base_name} ({clean_vp}). "
                "Show ONLY the complete outer exterior on an uncluttered backdrop — completely unoccupied, "
                "zero cutaway, zero cross-section, zero floating interior view, zero people."
            ),
            "view_group": {
                "group_id": group_id,
                "group_name": base_name,
                "group_kind": orig_kind,
                "view_label": "Exterior",
                "view_order": 1,
                "total_views": 2,
                "rationale": rationale,
            },
        }
        int_item = {
            "name": int_name,
            "description": f"Interior view inside {base_name}: {clean_desc}" if clean_desc else f"Clean single eye-level interior view inside {base_name}.",
            "visual_prompt": (
                f"Single coherent eye-level interior perspective inside {base_name} ({clean_vp}). "
                "Frame edge-to-edge from inside the space showing interior architecture, windows, and seating/details — "
                "completely unoccupied with zero people, zero exterior hull cutaway, zero split-screen."
            ),
            "view_group": {
                "group_id": group_id,
                "group_name": base_name,
                "group_kind": orig_kind,
                "view_label": "Interior",
                "view_order": 2,
                "total_views": 2,
                "rationale": rationale,
            },
        }
        return ext_item, int_item

    for item in props:
        a_name = item.get("name", "")
        linked = _linked_scenes_for(a_name)
        prompt_dual = asset_demands_dual_perspectives(a_name, item.get("description", ""), item.get("visual_prompt", ""))
        scene_dual = scenes_demand_dual_perspectives(a_name, item.get("description", ""), item.get("visual_prompt", ""), linked)
        if prompt_dual or scene_dual:
            reason = (
                "Pre-split before generation because linked scenes require both exterior and interior views."
                if scene_dual and not prompt_dual
                else "Pre-split before generation to prevent cutaway/split-screen defects across exterior and interior views."
            )
            ext_item, int_item = _make_pair(item, "prop", reason)
            new_props.append(ext_item)
            new_locations.append(int_item)
            split_map[a_name.strip().lower()] = (ext_item["name"], int_item["name"])
        else:
            new_props.append(item)

    for item in locations:
        a_name = item.get("name", "")
        linked = _linked_scenes_for(a_name)
        prompt_dual = asset_demands_dual_perspectives(a_name, item.get("description", ""), item.get("visual_prompt", ""))
        scene_dual = scenes_demand_dual_perspectives(a_name, item.get("description", ""), item.get("visual_prompt", ""), linked)
        if prompt_dual or scene_dual:
            reason = (
                "Pre-split before generation because linked scenes require both exterior and interior views."
                if scene_dual and not prompt_dual
                else "Pre-split before generation to prevent cutaway/split-screen defects across exterior and interior views."
            )
            ext_item, int_item = _make_pair(item, "location", reason)
            new_locations.append(ext_item)
            new_locations.append(int_item)
            split_map[a_name.strip().lower()] = (ext_item["name"], int_item["name"])
        else:
            new_locations.append(item)

    if not split_map:
        return bp

    max_scene_assets = MAX_OMNI_REFERENCE_IMAGES - 1
    for sc in scenes:
        scene_text = f"{sc.get('title', '')} {sc.get('beat_summary', '')} {sc.get('action_prompt', '')}"
        wants_int = bool(_SCENE_INTERIOR_CUE_RE.search(scene_text))
        wants_ext = bool(_SCENE_EXTERIOR_CUE_RE.search(scene_text))
        updated_names: list[str] = []
        for raw_name in sc.get("asset_names") or []:
            key = str(raw_name).strip().lower()
            if key in split_map:
                ext_name, int_name = split_map[key]
                if wants_int and not wants_ext:
                    candidates = [int_name]
                elif wants_ext and not wants_int:
                    candidates = [ext_name]
                else:
                    candidates = [ext_name, int_name]
                for c in candidates:
                    if c not in updated_names and len(updated_names) < max_scene_assets:
                        updated_names.append(c)
            else:
                if raw_name not in updated_names and len(updated_names) < max_scene_assets:
                    updated_names.append(raw_name)
        sc["asset_names"] = updated_names

    updated_bp = dict(bp)
    updated_bp["props"] = new_props
    updated_bp["locations"] = new_locations
    updated_bp["scenes"] = scenes
    return updated_bp


class BatchTightenedNarrationItem(BaseModel):
    scene_index: int
    narration_text: str = Field(
        description="Tightened, vivid off-screen narration strictly 12-20 words preserving key meaning and emotional cadence."
    )


class BatchTightenedNarrationsResponse(BaseModel):
    scenes: list[BatchTightenedNarrationItem] = Field(default_factory=list)


MAX_BLUEPRINT_NARRATION_WORDS = 21


def _enforce_blueprint_narration_budgets(bp: dict[str, Any]) -> dict[str, Any]:
    """Ensure every freshly planned scene's narration_text fits comfortably within Omni's 15s clip ceiling (<= 21 spoken words)."""
    scenes = [dict(sc) for sc in (bp.get("scenes") or [])]
    over_budget: list[tuple[int, dict[str, Any], int]] = []
    for idx, sc in enumerate(scenes):
        txt = normalize_tts_markup_tags((sc.get("narration_text") or "").strip())
        scenes[idx]["narration_text"] = txt
        wc = len(strip_vocal_markup_tags(txt).split())
        if wc > MAX_BLUEPRINT_NARRATION_WORDS:
            over_budget.append((idx, sc, wc))

    if not over_budget:
        return {**bp, "scenes": scenes}

    def _safe_trim_spoken(raw_text: str, limit: int) -> str:
        spoken_only = strip_vocal_markup_tags(raw_text)
        words = spoken_only.split()[:limit]
        tight = " ".join(words).rstrip(",;:-")
        if tight and tight[-1] not in ".!?":
            tight += "."
        return tight

    if get_settings().is_mock_mode:
        for idx, sc, _wc in over_budget:
            scenes[idx]["narration_text"] = _safe_trim_spoken(sc.get("narration_text") or "", MAX_BLUEPRINT_NARRATION_WORDS - 1)
        return {**bp, "scenes": scenes}

    try:
        items_block = "\n".join(
            f"- Scene {idx + 1} ({sc.get('title', '')}, currently {wc} spoken words): \"{(sc.get('narration_text') or '').strip()}\""
            for idx, sc, wc in over_budget
        )
        prompt = f"""You are a film script editor tightening overly long scene voiceovers so every scene fits comfortably inside a 10-14 second video clip on the first try.

Rewrite ONLY the scenes listed below into 10-18 crisp, emotionally spoken words each (STRICT MAXIMUM 20 spoken words per scene, excluding inline angle-bracket tags).
Preserve spoken-for-the-ear breath units, ellipses (...), em-dashes (—), and up to 1-2 verified angle-bracket vocal cues (<short pause>, <breath>, <sigh>, <gasp>, <whispering>) — NEVER use square brackets [like this], NEVER revert to flat literary prose.

Scenes to tighten:
{items_block}"""
        res = gemini_service.generate_structured(
            prompt,
            BatchTightenedNarrationsResponse,
            model=MODEL_PLANNER,
            fast=True,
            thinking_level="MINIMAL",
        )
        by_idx = {
            int(item.scene_index): normalize_tts_markup_tags((item.narration_text or "").strip().strip('"').strip())
            for item in res.scenes
        }
        for idx, sc, _wc in over_budget:
            rewritten = by_idx.get(idx + 1, "")
            if rewritten:
                if len(strip_vocal_markup_tags(rewritten).split()) > MAX_BLUEPRINT_NARRATION_WORDS:
                    rewritten = _safe_trim_spoken(rewritten, MAX_BLUEPRINT_NARRATION_WORDS - 1)
                scenes[idx]["narration_text"] = rewritten
            else:
                scenes[idx]["narration_text"] = _safe_trim_spoken(sc.get("narration_text") or "", MAX_BLUEPRINT_NARRATION_WORDS - 1)
    except Exception as exc:
        logger.warning("Post-blueprint narration budget pass fell back to local trim: %s", exc)
        for idx, sc, _wc in over_budget:
            scenes[idx]["narration_text"] = _safe_trim_spoken(sc.get("narration_text") or "", MAX_BLUEPRINT_NARRATION_WORDS - 1)

    return {**bp, "scenes": scenes}


def _extract_block_field(body: str, labels: tuple[str, ...]) -> str:
    """Extract a single labeled section value (e.g. VISUAL:, NARRATION:, DIALOGUE:, SOUND:) from a script block."""
    if not body:
        return ""
    lines = body.splitlines()
    label_set = {lb.upper() for lb in labels}
    any_label_re = re.compile(
        r"^\s*(?:VISUAL|NARRATION|DELIVERY|DIALOGUE|SOUND|AUDIO(?:\s*/\s*MUSIC)?|AUDIO\s+MODE|ON[\s\-]*SCREEN|MUSIC(?:\s+CUE)?|SET|ASSETS?|BLOCKING|LIGHTING|CONTINUITY|CAMERA|ACTION)\s*:\s*(.*)$",
        re.IGNORECASE,
    )
    capturing = False
    collected: list[str] = []
    for ln in lines:
        m = any_label_re.match(ln)
        if m:
            key = re.sub(r"\s+", " ", ln.split(":", 1)[0].strip()).upper()
            if key in label_set:
                capturing = True
                first_val = (m.group(1) or "").strip()
                if first_val:
                    collected.append(first_val)
            elif capturing:
                break
        elif capturing:
            s = ln.strip()
            if not s or (len(s) >= 3 and set(s) <= {"-", "=", "*"}):
                if collected:
                    break
                continue
            collected.append(s)
    return re.sub(r"\s+", " ", " ".join(collected)).strip()


def _clean_block_title(heading: str, idx: int) -> str:
    """Strip SCENE/SHOT/timestamp prefixes from a script heading to produce a clean scene title."""
    t = (heading or "").strip()
    t = re.sub(r"^\[\s*\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\s*\]\s*(?:\(\s*\d+\s*sec\s*\))?\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"^(?:SCENE|SHOT|BEAT|SEGMENT|CLIP)\s+\d+(?:\.\d+)?[A-Z]?\s*[:\-–—\|]?\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"^\d{1,2}:\d{2}\s*[-–—]\s*\d{1,2}:\d{2}\s*\|\s*", "", t)
    t = t.strip(" *#|-–—:")
    return (t[:90] or f"Scene {idx}")


def _match_assets_for_block(
    search_text: str,
    bp: dict[str, Any],
    max_assets: int,
) -> list[str]:
    """Select up to max_assets exact asset names (Locations first, Characters second, Props third) mentioned in search_text."""
    low = (search_text or "").lower()
    matched: list[str] = []
    for key in ("locations", "characters", "props"):
        for item in bp.get(key) or []:
            name = (item.get("name") or "").strip()
            if not name or name in matched:
                continue
            nlow = name.lower()
            tokens = [tok for tok in re.findall(r"[a-z0-9]+", nlow) if len(tok) >= 4]
            if nlow in low or (tokens and any(re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", low) for tok in tokens)):
                matched.append(name)
            if len(matched) >= max_assets:
                return matched
    if not matched:
        for key in ("locations", "characters"):
            items = bp.get(key) or []
            if items and items[0].get("name"):
                matched.append(str(items[0]["name"]).strip())
                if len(matched) >= max_assets:
                    break
    return matched[:max_assets]


def _synthesize_scene_from_script_block(
    blk: dict[str, Any],
    idx: int,
    bp: dict[str, Any],
    scene_duration_sec: int = 10,
) -> dict[str, Any]:
    """Deterministically build a valid BlueprintSceneItem dict directly from one parsed script scene/shot block."""
    heading = blk.get("heading") or f"Scene {idx}"
    body = blk.get("body") or ""
    title = _clean_block_title(heading, idx)
    visual = _extract_block_field(body, ("VISUAL", "ACTION", "CAMERA"))
    narration = _extract_block_field(body, ("NARRATION",))
    delivery = _extract_block_field(body, ("DELIVERY",))
    dialogue = _extract_block_field(body, ("DIALOGUE",))
    sound = _extract_block_field(body, ("SOUND", "AUDIO", "AUDIO / MUSIC"))
    on_screen = _extract_block_field(body, ("ON-SCREEN", "ON SCREEN"))
    raw_mode = _extract_block_field(body, ("AUDIO MODE",)).lower()
    music_cue = _extract_block_field(body, ("MUSIC", "MUSIC CUE"))

    body_flat = re.sub(r"\s+", " ", body).strip()
    if not visual:
        visual = body_flat[:420] or f"Cinematic beat depicting {title}."

    if raw_mode in ("dialogue", "narration", "music_action", "ambient_only"):
        audio_mode = raw_mode
    elif dialogue or (not narration and '"' in body and not re.search(r"NO\s+DIALOGUE|MUSIC\s+SOLO", body, re.IGNORECASE)):
        audio_mode = "dialogue"
    elif narration:
        audio_mode = "narration"
    elif re.search(r"MUSIC\s+SOLO|MUSIC\s+BREAK|NO\s+DIALOGUE|SILENT|MONTAGE", f"{heading} {body}", re.IGNORECASE):
        audio_mode = "music_action"
    else:
        audio_mode = "ambient_only"

    clean_narr = ""
    if audio_mode == "narration" and narration:
        clean_narr = narration.strip().strip('"').strip()
        words = strip_vocal_markup_tags(clean_narr).split()
        if len(words) > MAX_BLUEPRINT_NARRATION_WORDS - 1:
            clean_narr = " ".join(words[: MAX_BLUEPRINT_NARRATION_WORDS - 1]).rstrip(",;:-") + "."

    mid = max(3, scene_duration_sec // 2)
    dialogue_clause = f" Spoken dialogue in shot: {dialogue[:220]}." if dialogue else ""
    action_prompt = (
        f"SEQUENCE: {scene_duration_sec}s single continuous take in real time depicting '{title}'; primary subjects move deliberately while the physical set remains locked.\n"
        f"Shot 1 [0-{mid}s]: Start frame: Establish the environment and characters in position ({visual[:220]}). "
        f"Action: Execute the scripted physical onset with grounded body weight and clear sightlines.{dialogue_clause} "
        f"Ends on: Visual focus locks onto the turning moment.\n"
        f"Shot 2 [{mid}-{scene_duration_sec}s]: Start frame: Continue seamlessly from the turning moment. "
        f"Action: Complete the beat cleanly while the camera glides to a deliberate resting hold. "
        f"Ends on: Camera holds steady on the resolved visual image of '{title}'."
    )
    diegetic_sound = (
        re.sub(r"\b(?:music\s+solo|musical\s+score|orchestral|synthesizer|synth\s+pad|cello|violin|lute|melody|arpeggio)\b", "ambient room tone", sound, flags=re.IGNORECASE)[:280]
        if sound
        else f"Grounded diegetic room ambience and crisp physical foley synchronized to the action in '{title}'."
    )
    search_blob = f"{heading} {blk.get('parent_set', '')} {blk.get('parent_scene_title', '')} {body}"
    asset_names = _match_assets_for_block(search_blob, bp, MAX_OMNI_REFERENCE_IMAGES - 1)

    p_num = int(blk.get("parent_scene_number") or 0)
    raw_cont = str(blk.get("continuity_mode") or "").strip().lower()
    if raw_cont not in ("auto", "establish", "cut_anchor", "continuous_start_frame", "independent"):
        raw_cont = "auto"

    return {
        "title": title,
        "beat_summary": (visual[:220] or f"Scripted beat: {title}."),
        "narration_text": clean_narr,
        "narration_delivery": (delivery[:200] if clean_narr else ""),
        "on_screen_text": on_screen.strip('"')[:80] if on_screen else "",
        "action_prompt": action_prompt,
        "audio_prompt": diegetic_sound,
        "audio_mode": audio_mode,
        "music_cue_hint": music_cue[:200],
        "story_scene_number": p_num,
        "story_scene_title": (blk.get("parent_scene_title") or "")[:140],
        "story_scene_blocking": (blk.get("parent_blocking") or "")[:600],
        "story_scene_lighting": (blk.get("parent_lighting") or "")[:240],
        "continuity_mode": raw_cont,
        "asset_names": asset_names,
    }


def _enforce_script_scene_count(
    bp: dict[str, Any],
    script_scene_blocks: list[dict[str, Any]],
    target_scenes: int,
    project: dict[str, Any],
    explicit_script_scenes: int,
    effective_target_duration: int,
    scene_duration_sec: int = 10,
) -> dict[str, Any]:
    """Guarantee that uploaded/pasted scripts are NEVER silently compressed (e.g. 13 scenes -> 6 scenes)."""
    source_script = (project.get("source_script") or "").strip()
    if not source_script:
        return bp

    scenes = [dict(sc) for sc in (bp.get("scenes") or [])]

    roster_lines: list[str] = []
    for label, key in (("Locations", "locations"), ("Characters", "characters"), ("Props", "props")):
        names = [str(a.get("name", "")).strip() for a in (bp.get(key) or []) if a.get("name")]
        if names:
            roster_lines.append(f"- {label}: {', '.join(names)}")
    roster_text = "\n".join(roster_lines) or "- (Use assets matching the script)"

    # Case A: Script explicitly defines N >= 2 scenes/shots -> enforce EXACTLY target_scenes (1-to-1)
    if explicit_script_scenes >= 2:
        if len(scenes) == target_scenes:
            return bp

        logger.warning(
            "Blueprint emitted %d scenes for script with %d explicit scenes (project=%s); running 1-to-1 expansion.",
            len(scenes),
            target_scenes,
            project.get("id", ""),
        )

        if not get_settings().is_mock_mode:
            try:
                block_listing: list[str] = []
                for idx, blk in enumerate(script_scene_blocks[:target_scenes], start=1):
                    p_info = ""
                    if blk.get("parent_scene_number"):
                        p_info = f" [Parent Scene {blk['parent_scene_number']}: {blk.get('parent_scene_title', '')} | Set: {blk.get('parent_set', '')} | Continuity: {blk.get('continuity_mode', 'auto')}]"
                    body_excerpt = re.sub(r"\s+", " ", (blk.get("body") or "")).strip()[:750]
                    block_listing.append(f"{idx}. {blk.get('heading', f'Scene {idx}')}{p_info}\n   Content: {body_excerpt}")
                blocks_str = "\n".join(block_listing)
                expand_prompt = f"""You are the StoryCraft Director fixing a compressed storyboard.
The creator's script explicitly defines EXACTLY {target_scenes} scenes/shots, but the first pass only returned {len(scenes)}.

Emit a JSON object with `scenes` containing EXACTLY {target_scenes} `BlueprintSceneItem` entries — strictly 1-to-1 with items 1 through {target_scenes} below in exact order. NEVER merge, skip, or compress any item!

Available exact asset names (link up to {MAX_OMNI_REFERENCE_IMAGES - 1} per scene — Locations first, then Characters, then Props):
{roster_text}

Mandatory rules:
- Preserve each block's exact story beat, dialogue (inside `action_prompt` with `narration_text: ""` when a character speaks on screen), or concise off-screen narration (<=19 spoken words).
- Keep `action_prompt` in `SEQUENCE:` + `Shot 1 [0-Xs]: Start frame: ... Action: ... Ends on: ...` format (~50-75 words).
- Keep `audio_prompt` strictly diegetic foley and room ambience (ZERO musical instruments/score — Lyria overlays music in Step 5).
- Preserve parent Scene grouping (`story_scene_number`, `story_scene_title`, `story_scene_blocking`, `story_scene_lighting`) and `continuity_mode` across consecutive shots in the same set.

Required {target_scenes} script blocks (emit EXACTLY {target_scenes} scenes):
{blocks_str}"""
                exp_res = gemini_service.generate_structured(
                    expand_prompt,
                    ScriptScenesExpansionResponse,
                    model=MODEL_PLANNER,
                    fast=True,
                    thinking_level="MEDIUM",
                )
                exp_scenes = [s.model_dump() for s in exp_res.scenes]
                if len(exp_scenes) == target_scenes or abs(len(exp_scenes) - target_scenes) < abs(len(scenes) - target_scenes):
                    scenes = exp_scenes
            except Exception as exc:
                logger.warning("Live 1-to-1 scene expansion retry failed (%s); applying deterministic 1-to-1 fallback.", exc)

        # Deterministic guarantee: len(scenes) MUST ALWAYS equal target_scenes
        if len(scenes) > target_scenes:
            scenes = scenes[:target_scenes]
        elif len(scenes) < target_scenes:
            if len(scenes) >= max(2, target_scenes - 2):
                for idx in range(len(scenes) + 1, target_scenes + 1):
                    blk = script_scene_blocks[idx - 1]
                    scenes.append(_synthesize_scene_from_script_block(blk, idx, bp, scene_duration_sec=scene_duration_sec))
            else:
                used_existing: set[int] = set()
                rebuilt: list[dict[str, Any]] = []
                for idx, blk in enumerate(script_scene_blocks[:target_scenes], start=1):
                    clean_t = _clean_block_title(blk.get("heading", ""), idx).lower()
                    t_words = {w for w in re.findall(r"[a-z0-9]+", clean_t) if len(w) >= 4}
                    best_match_i: Optional[int] = None
                    best_overlap = 0
                    for ex_i, ex_sc in enumerate(scenes):
                        if ex_i in used_existing:
                            continue
                        ex_t = (ex_sc.get("title") or "").lower()
                        if clean_t and (clean_t in ex_t or ex_t in clean_t):
                            best_match_i = ex_i
                            best_overlap = 99
                            break
                        ex_words = {w for w in re.findall(r"[a-z0-9]+", ex_t) if len(w) >= 4}
                        overlap = len(t_words & ex_words)
                        if overlap >= 2 and overlap > best_overlap:
                            best_overlap = overlap
                            best_match_i = ex_i
                    if best_match_i is not None:
                        used_existing.add(best_match_i)
                        rebuilt.append(dict(scenes[best_match_i]))
                    else:
                        rebuilt.append(_synthesize_scene_from_script_block(blk, idx, bp, scene_duration_sec=scene_duration_sec))
                scenes = rebuilt

        return {**bp, "scenes": scenes}

    # Case B: Unstructured continuous script with long runtime target (e.g. 2-minute script -> 12 beats) compressed into <= 6 scenes
    if target_scenes >= 8 and len(scenes) < max(6, int(target_scenes * 0.7)) and not get_settings().is_mock_mode:
        try:
            expand_prompt = f"""You are the StoryCraft Director expanding a compressed storyboard for a {effective_target_duration}-second continuous script.
The first pass compressed this {effective_target_duration}s script into only {len(scenes)} scenes. Break the full script cleanly into EXACTLY {target_scenes} sequential shots (~{scene_duration_sec}s each) covering the entire beginning, middle, and ending without skipping dialogue or action.

Available exact asset names (link up to {MAX_OMNI_REFERENCE_IMAGES - 1} per scene — Locations first, then Characters, then Props):
{roster_text}

Full script:
\"\"\"
{source_script[:20000]}
\"\"\"

Emit EXACTLY {target_scenes} `BlueprintSceneItem` entries in chronological order. Keep consecutive shots in the same physical set grouped under the same `story_scene_number` with `continuity_mode` set to `establish` (Shot 1) or `cut_anchor` (Shot 2+). Keep `audio_prompt` strictly diegetic foley/ambience (no music)."""
            exp_res = gemini_service.generate_structured(
                expand_prompt,
                ScriptScenesExpansionResponse,
                model=MODEL_PLANNER,
                fast=True,
                thinking_level="MEDIUM",
            )
            exp_scenes = [s.model_dump() for s in exp_res.scenes]
            if len(exp_scenes) > len(scenes):
                scenes = exp_scenes[:MAX_SCRIPT_SCENES]
        except Exception as exc:
            logger.warning("Continuous script scene expansion retry failed (%s); keeping initial %d scenes.", exc, len(scenes))

    return {**bp, "scenes": scenes}


def build_and_persist_blueprint(project_id: str, answers: dict[str, str]) -> dict[str, Any]:
    """Generate the complete editable StoryBlueprint (Style Guide, Asset Guide, Scenes) and save to SQLite."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    active_rules = db.list_rules(
        project_id=project_id,
        only_enabled=True,
        owner_email=project.get("owner_email") or "",
    )
    template = PACING_TEMPLATES.get(project["pacing_template"], PACING_TEMPLATES["historical_mini_doc"])
    source_script = (project.get("source_script") or "").strip()
    script_scene_blocks = extract_script_scene_blocks(source_script) if source_script else []
    script_meta = (
        infer_script_metadata_heuristic(source_script, project.get("script_filename") or "Uploaded Script")
        if source_script
        else {}
    )
    explicit_script_scenes = len(script_scene_blocks)
    effective_target_duration = int(project["target_duration_sec"] or 60)
    per_scene_target_sec = int(template.get("scene_duration_target_sec") or 10)

    if explicit_script_scenes >= 2:
        # Honor the creator's exact script scene count (e.g. 13 scenes -> 13 scenes, NEVER compress into 6!)
        target_scenes = min(MAX_SCRIPT_SCENES, explicit_script_scenes)
        min_needed_dur = min(600, target_scenes * per_scene_target_sec)
        if script_meta.get("detected_runtime_sec"):
            min_needed_dur = max(min_needed_dur, min(600, int(script_meta["detected_runtime_sec"])))
        if effective_target_duration < min_needed_dur:
            effective_target_duration = min_needed_dur
            db.update_project_fields(project_id, target_duration_sec=effective_target_duration)
            project["target_duration_sec"] = effective_target_duration
    else:
        if script_meta.get("detected_runtime_sec") and effective_target_duration < int(script_meta["detected_runtime_sec"]):
            effective_target_duration = min(600, int(script_meta["detected_runtime_sec"]))
            db.update_project_fields(project_id, target_duration_sec=effective_target_duration)
            project["target_duration_sec"] = effective_target_duration
        target_scenes = max(
            3,
            min(
                MAX_SCRIPT_SCENES if source_script else 10,
                round(effective_target_duration / per_scene_target_sec),
            ),
        )

    if get_settings().is_mock_mode:
        bp = mock_blueprint(project, answers)
    else:
        rules_block = "\n".join(f"- [{r['category']}] {r['rule_instruction']}" for r in active_rules)
        skills_context = get_planner_skill_digest(project["pacing_template"])
        script_block = ""
        if source_script:
            script_label = project.get("script_filename") or "Uploaded Script"
            scene_count_mandate = ""
            if explicit_script_scenes >= 2:
                has_nested_hierarchy = any(int(blk.get("parent_scene_number") or 0) > 0 for blk in script_scene_blocks[:target_scenes])
                outline_rows: list[str] = []
                for i, blk in enumerate(script_scene_blocks[:target_scenes]):
                    if has_nested_hierarchy and blk.get("parent_scene_number"):
                        p_meta = f"Scene {blk['parent_scene_number']}"
                        if blk.get("parent_scene_title"):
                            p_meta += f": {blk['parent_scene_title']}"
                        if blk.get("parent_set"):
                            p_meta += f" | Set: {blk['parent_set']}"
                        if blk.get("continuity_mode"):
                            p_meta += f" | Continuity: {blk['continuity_mode']}"
                        outline_rows.append(f"  {i + 1}. [{p_meta}] {blk['heading']}")
                    else:
                        outline_rows.append(f"  {i + 1}. {blk['heading']}")
                outline_lines = "\n".join(outline_rows)
                hierarchy_note = (
                    " Preserve the exact parent Scene grouping (`story_scene_number`, `story_scene_title`, `story_scene_blocking`, `story_scene_lighting`) and Shot `continuity_mode` for every shot below!"
                    if has_nested_hierarchy
                    else ""
                )
                scene_count_mandate = (
                    f"- EXACT 1-TO-1 SCENE/SHOT COUNT (CRITICAL — DO NOT COMPRESS OR MERGE): The creator's script explicitly defines "
                    f"{target_scenes} renderable shots/scenes listed below. You MUST emit EXACTLY {target_scenes} entries in `scenes` "
                    f"(1 through {target_scenes} in order). NEVER merge, combine, skip, or compress {target_scenes} "
                    f"scripted beats into fewer entries!{hierarchy_note}\n"
                    f"  Required {target_scenes}-shot map:\n{outline_lines}\n"
                )
            script_style_cues: list[str] = []
            if script_meta.get("detected_tone"):
                script_style_cues.append(f"  - Script Tone & Genre Feel: {script_meta['detected_tone']}")
            if script_meta.get("detected_visual_style"):
                script_style_cues.append(f"  - Author Visual Style Direction: {script_meta['detected_visual_style']}")
            if script_meta.get("detected_temporal_style"):
                script_style_cues.append(f"  - Author Camera/Temporal Style: {script_meta['detected_temporal_style']}")
            if script_meta.get("detected_music_style"):
                script_style_cues.append(f"  - Author Music Score Style: {script_meta['detected_music_style']}")
            style_cues_block = (
                "- HONOR AUTHOR STYLE HEADERS (incorporate these directly into `style_guide` visual, temporal, audio, and `music_score_prompt`):\n"
                + "\n".join(script_style_cues)
                + "\n"
                if script_style_cues
                else ""
            )
            script_block = f"""
UPLOADED CREATOR SCRIPT ({script_label}) — ADAPT FAITHFULLY:
\"\"\"
{source_script[:28000]}
\"\"\"
Script Adaptation Rules (MANDATORY when a creator script is provided):
{scene_count_mandate}{style_cues_block}- Treat the uploaded script above as the authoritative story, character roster, locations, props, and sequence of events. Do NOT discard the creator's plot or invent contradictory characters.
- Preserve off-screen `[NARRATOR]` lines in `narration_text` (keeping each scene's narration to <=20 spoken words for clean `3s–15s` pacing across all {target_scenes} scenes).
- Whenever a named character OR an on-camera `[HOST]` speaks directly in the uploaded script, put their EXACT spoken line inside `action_prompt` (`EACH SHOT`) beside their lip-synced physical acting cue (e.g., `Host smiles warmly at the camera and says: "..."` or `Mara whispers: "..."`), and leave `narration_text` EMPTY (`""`) on that speaking scene so the off-screen narrator never talks over the speaking character!
- Extract every named character, hero prop, and location from the uploaded script into clean single-perspective assets (still splitting dual exterior+interior views when needed).
- Translate the script's visual beats into rigorous 4-part filmmaking craft (`SEQUENCE` + `EACH SHOT` + `SOUND`) obeying all Gemini skills below (including Rigid World-Lock & Causal Motion Physics).
"""
        scene_count_header = (
            f"EXACTLY {target_scenes} scenes (1-to-1 with the uploaded script, ~{template['scene_duration_target_sec']}s per scene)"
            if explicit_script_scenes >= 2
            else f"~{target_scenes} scenes, ~{template['scene_duration_target_sec']}s per scene"
        )
        prompt = f"""You are the StoryCraft Director creating a production-ready Story Blueprint before any image or video credits are spent.

Premise: {project['premise']}
Audience: {project['audience']}
Target total length: {effective_target_duration}s ({scene_count_header}, ~{template['words_per_10s']} spoken words per scene)
Aspect ratio: {project['aspect_ratio']}
Pacing playbook: {template['name']} — {template['rhythm']}
Creator creative choices: {json.dumps(answers)}
{script_block}
Gemini Production Skills & Craft Guidelines (apply strictly across Cast, Sets, and Scenes):
{skills_context}

Mandatory Failure-Prevention Guardrails to enforce in every asset and scene description:
{rules_block}

Rules for Story-Matched Style & Narrator Voice Casting (apply `story-style-inspiration` & `narrator-voice-casting` skills strictly):
- STUDY THE STORY FIRST before choosing `style_guide`: identify genre, historical era, cultural setting, emotional stakes, and — if the story is a popular franchise, classic book/film, or recognizable genre lineage (e.g. Harry Potter / wizarding fantasy, Star Wars space opera, Studio Ghibli pastoral anime, Pixar/Laika family animation, noir detective, Google Cloud / modern software explainer) — craft `visual_style`, `style_key_prompt`, `color_palette`, `lighting`, and `temporal_style` directly inspired by the authentic cinematic/visual craft of that world (never default to generic clay/felt unless the story genuinely belongs to a handcrafted storybook/mini-doc world, and always respect any explicit override in `Creator creative choices`).
- Match `temporal_style` to the story's true IN-SHOT camera movement, motion cadence, rigid world-lock, and deliberate camera stopping cues (e.g., sweeping crane glides and smooth 24fps candlelit tracking for wizarding fantasy; crisp modular vector motion along flowchart paths for cloud architecture explainers; slow unhurried macro dollies for miniature documentaries). STRICT ZERO JUMP-CUT RULE: NEVER write edit-cut or transition words (`cut transitions`, `clean cuts`, `hard cuts`, `eyeline cuts`, `rhythmic cuts`, `montage`, `transitions`) inside `temporal_style`, because `temporal_style` is rendered as a 4-second single continuous take reference video where cut wording triggers abrupt mid-clip jump cuts.
- Cast `suggested_narrator_voice` strictly from all 30 official Gemini studio voices (`Achernar`, `Achird`, `Algenib`, `Algieba`, `Alnilam`, `Aoede`, `Autonoe`, `Callirrhoe`, `Charon`, `Despina`, `Enceladus`, `Erinome`, `Fenrir`, `Gacrux`, `Iapetus`, `Kore`, `Laomedeia`, `Leda`, `Orus`, `Puck`, `Pulcherrima`, `Rasalgethi`, `Sadachbia`, `Sadaltager`, `Schedar`, `Sulafat`, `Umbriel`, `Vindemiatrix`, `Zephyr`, `Zubenelgenubi`) based on the story's world, audience, and register. Also cast a fitting `suggested_voice`, `voice_performance`, and short `sample_dialogue` (`<=120` chars) for each character in `characters`.
- Write `narrator_tone` as a story-specific vocal delivery direction for Step 2 Audio (`SpeechMetadata.style` — pacing, warmth, cadence, emotion, never read aloud) and write `audio_style` strictly as non-vocal musical score and environmental soundscape mood (zero narrator/voice words).
- Fill `visual_rationale`, `temporal_rationale`, and `audio_rationale` with concise 1-sentence explanations telling the creator WHY each style and voice fits this exact story.

Rules for the Asset Guide & 4-Part Video Prompt Structure (REFERENCES / SEQUENCE / EACH SHOT / SOUND):
- STRICT ONE PERSPECTIVE PER ASSET (SPLIT MULTI-VIEW NEEDS): NEVER combine two perspectives into one asset (e.g., NO airplane exterior + cutaway cabin interior in the same asset, NO split-screen, NO picture-in-picture inset, NO 4-angle character turnaround sheet). Whenever scenes require two perspectives of the same subject (such as a vehicle's exterior AND its passenger cabin interior, or a building's facade AND an interior room), you MUST create TWO separate single-view assets (e.g., 'Commercial Jetliner (Exterior)' in `props` AND 'Commercial Jetliner (Cabin Interior)' in `locations`) and link each scene only to the specific perspective it shoots.
- Characters MUST follow the Two-Image Flow Character Standard AND Physical Acting Profile (`character-acting-physicality`): write BOTH a dedicated `portrait_prompt` (medium-close upper-chest portrait with generous headroom above hair/hat locking exact facial features, eyes, hair, age, and expression), a dedicated `full_body_prompt` (head-to-toe standing full-body view locking body proportions, posture, full outfit fabrics/colors, footwear, and exclusive visual marker — generated later using the Portrait as a facial identity reference), AND a concrete physical `acting_style` (posture, gait/tempo, signature hand/eye mannerisms, emotional reaction rhythm — observable physical verbs only). Actively weave each character's `acting_style` into how they move, glance, pause, and gesture inside every scene's `action_prompt`. Never use generic tropes like 'wise old king'.
- NEVER INVENT AN UNREQUESTED VISIBLE NARRATOR: Do NOT create a `"Narrator"` or `"Storyteller Host"` asset in `characters` unless the creator's premise or uploaded script explicitly includes an on-camera Host/presenter (e.g. `[HOST]` lines). Off-screen narration (`narration_text`) is spoken strictly off-screen — never shown visually.
- STRICT NARRATION WORD BUDGET & SPOKEN-FOR-THE-EAR CRAFT (`spoken-dialogue-performance` — CRITICAL): NEVER write flat literary textbook prose like `"Deep in the Kepler system, Listening Station Helios-9 drifts in silent vigil above a pale, forgotten world."` Instead write **living spoken performance** in short breath units (3–9 words per phrase) with contractions, staccato/legato contrast, ellipses (`...`), em-dashes (`—`), and **1–3 empirically verified angle-bracket vocal cues** (`<short pause>`, `<long pause>`, `<breath>`, `<sigh>`, `<gasp>`, `<chuckle>`, `<whispering>`) — e.g. `"Out past Kepler... <short pause> Helios-Nine drifts alone. <sigh> Silent. Forgotten."` NEVER use square brackets `[like this]` or parentheses `(sigh)` inside `narration_text`. Pair EVERY narrated scene with a bespoke physical `narration_delivery` cue (e.g. `"Hushed close-mic awe with a faint weary quiver, unhurried breath"` or `"Voice trembling softly, tight throat, fragile slow cadence"`). Keep EVERY scene's `narration_text` to **10–19 spoken words (STRICT MAXIMUM 20 spoken words excluding `<...>` tags)** so pauses and breaths fit comfortably inside a 10–14s video clip.
- ON-SCREEN CHARACTER DIALOGUE (`voice-dialogue-and-narration` + `spoken-dialogue-performance`): Let characters speak on screen with real lip-sync, subtext, and vocal micro-expressions whenever the story or script calls for dialogue! Embed each speaking character's exact quoted dialogue directly inside `action_prompt` (`EACH SHOT`) wrapped in physical-vocal acting direction (breath catch, vocal quiver, swallowing hard, voice cracking, lowering to a whisper) — NEVER put `<short pause>` tags inside Omni quoted dialogue; instead encode pauses and breaks with `...`, `—`, contractions, and fragments: e.g., `Maya freezes over the receiver, swallows hard, and whispers with a slight quiver in her voice: "Wait... that's not static." She catches a shallow breath and murmurs: "Tell me you hear it too."` Keep turn-taking clean (one speaker at a time, silent reactive listener, <=22 spoken words total per clip) and **leave `narration_text` EMPTY (`""`) on pure character-speaking scenes** so the character's lip-synced voice shines cleanly with zero off-screen narrator overlap.
- BALANCED PACING WITH MUSIC + ACTION BEATS (`lyria-music-scoring`): Not every scene needs someone talking! Set `audio_mode` intentionally per scene (`dialogue` | `narration` | `music_action` | `ambient_only`). Unless an uploaded script explicitly has dialogue/narration on every beat, include **at least 1–2 pure visual `music_action` scenes** (such as an atmospheric opening reveal, kinetic action/montage beat, or emotional finale) with `narration_text: ""`, zero spoken dialogue, rich physical choreography + crisp diegetic foley, and a fitting `music_cue_hint`. Also write a cohesive film-wide `music_score_prompt` (genre, instruments, BPM, dynamic arc) and `music_rationale` in `style_guide` for the Vertex AI Lyria 3 Pro score generator. **CRITICAL**: Because the Lyria film score is overlaid continuously across the stitched film in Step 5, keep every scene's `audio_prompt` strictly **diegetic physical foley and natural room ambience ONLY** — NEVER put musical instruments, melodies, cello/lute notes, or orchestral score inside a scene's `audio_prompt`.
- RESPONSIBLE AI & REJECTION-PROOF PROMPT CRAFT (`rai-safe-prompt-craft` — MANDATORY): Prevent `400 prohibited_content` / `certain prominent individuals` rejections BEFORE generation! Give every human character ordinary, completely original, non-celebrity facial features (never resembling living actors, politicians, or public figures; never use real celebrity likenesses or trademarked logos). Keep all scenes PG-13 and clean (substitute rainwater streaks, soot smudges, scuffed fabric, or tense posture for any injury aftermath). Whenever a story features children/minors or superhero/fantasy archetypes, strongly favor stylized graphic-novel, painterly, or animated craft over raw photorealistic 35mm photography.
- TRADEMARKED CHARACTER REPLACEMENT (`trademark-original-adaptation` — MANDATORY): Whenever the creator's premise or uploaded script names a copyrighted or trademarked character or mascot (such as Spider-Man, Batman, Superman, Iron Man, Mickey Mouse, Pikachu, Mario, Darth Vader, etc.), **replace them upfront with a completely original, legally distinct fictional character** that preserves the exact story role, personality, humor, and plot beats — give them a fresh original name, fresh non-trademarked color palette, and original costume/gear silhouette with ZERO copyrighted emblems, webbed suits, or studio logos so Step 3 images and Step 4 videos succeed cleanly on the first try!
- CONCISE PRODUCTION PROMPTS (FAST GENERATION): Keep every asset `description`, `visual_prompt`, `portrait_prompt`, `full_body_prompt`, and `acting_style` crisp and focused (1–2 concrete sentences each, no filler). Keep each scene's `action_prompt` tight (`SEQUENCE:` + 1–2 crisp `Shot` beats, ~50–75 words total) and `audio_prompt` to 1 chronological sentence (~20–30 words).
- Props (vehicles, balloons, thrones, artifacts) MUST depict ONE intact exterior perspective isolated on a clean dark matte studio backdrop (reduces background confusion during Step 4 video referencing) and specify 'completely empty / unoccupied, zero people, zero silhouettes' so ghost characters never bleed into scenes.
- Locations MUST depict ONE unoccupied eye-level architectural set with consistent spatial sightlines when rooms/exteriors connect (never cutaways or dual exterior+interior composites).
- Asset `visual_prompt` must describe ONLY the subject and clean isolated composition — NEVER bake in a rendering medium (like watercolor, ink sketch, blueprint sheet) or text-labeled 'turnaround sheet' wording, because the Step 2 Visual Style governs all rendering.
- SCENE VS. SHOT CONTINUITY (CONSTANT SET & BLOCKING): Distinguish **Scenes** (where the physical set, lighting, and character spatial geography remain constant across multiple camera setups) from **Shots** (individual 3–15s rendered clips inside that Scene). Assign consecutive shots filmed in the SAME location the SAME 1-based `story_scene_number`, `story_scene_title`, `story_scene_blocking` (fixed spatial layout & character positions relative to the set), and `story_scene_lighting`. Set `continuity_mode` to `"establish"` on Shot 1 of every new Scene, `"cut_anchor"` on Shot 2+ in the same Scene filmed from a new angle/reverse/close-up (so the renderer pulls a sharp anchor frame from the previous shot to lock character positions in the set), or `"continuous_start_frame"` when Shot 2+ continues unbroken camera motion directly from the previous shot's ending frame.
- Each scene's `asset_names` may reference AT MOST {MAX_OMNI_REFERENCE_IMAGES - 1} assets (since Step 2 Visual Style takes slot #1 of 6). List Locations first (where the camera stands), then Characters, then Hero Props so every reference has an explicit job.
- Every scene `action_prompt` MUST strictly follow the SEQUENCE + EACH SHOT filmmaking format:
  1. Start with `SEQUENCE:` specifying whether the clip is a single continuous take or multi-shot setups with explicit cut triggers in continuous real time, plus what moves versus what stays still.
  2. Follow with numbered beats (`Shot 1 [0-4s]:`, `Shot 2 [4-10s]:`, etc.), where EVERY shot explicitly includes:
     - `Start frame:` what is already in frame at the start, camera height/position, and what stays still.
     - `Action:` concrete step-by-step physical movement in chronological order (who moves, what hands/eyes/body do, cue -> reaction, emotional beats, camera tracking + explicit stopping cue).
     - `Ends on:` the exact visual cue or physical moment that ends the shot or triggers a cut.
- Every scene `audio_prompt` MUST describe the chronological SOUND timeline in the exact order heard (ambient cues, ordered foley synced to actions, intentional silence/quiet moments for emotional beats, subtle music ducked cleanly beneath any spoken dialogue or off-screen narration)."""

        bp_model = gemini_service.generate_structured(
            prompt,
            StoryBlueprintResponse,
            model=MODEL_PLANNER,
            fast=True,
            thinking_level="MEDIUM" if target_scenes >= 8 else "LOW",
        )
        bp = bp_model.model_dump()

    # Enforce hard 1-to-1 script scene fidelity BEFORE asset splitting & narration tightening (never compress 13 scenes into 6!)
    bp = _enforce_script_scene_count(
        bp,
        script_scene_blocks,
        target_scenes,
        project,
        explicit_script_scenes=explicit_script_scenes,
        effective_target_duration=effective_target_duration,
        scene_duration_sec=per_scene_target_sec,
    )
    # Enforce 1-image = 1-perspective: split any dual-view (e.g. exterior+interior) asset into 2 single-view assets
    bp = split_dual_perspective_blueprint_assets(bp)
    # Enforce hard narration word ceiling (<= 21 words/scene) so voiceovers always fit inside Omni's 15s clip cap
    bp = _enforce_blueprint_narration_budgets(bp)

    # Preserve whether user explicitly picked a specific voice at Step 1
    prior_guide = project.get("style_guide") or {}
    voice_user_locked = bool(prior_guide.get("voice_user_locked"))

    # Replace previous blueprint entities cleanly if re-generating Stage 1
    db.clear_project_blueprint_entities(project_id)

    style_guide = bp["style_guide"]
    if voice_user_locked:
        style_guide["voice_user_locked"] = True
    narrator_tone = style_guide.get("narrator_tone") or answers.get("narrator_tone") or project["narrator_style"]
    suggested_voice = style_guide.get("suggested_narrator_voice") or project.get("narrator_voice") or "Charon"
    selected_voice = (project.get("narrator_voice") or suggested_voice) if voice_user_locked else suggested_voice

    # Create Master Style Key asset record first
    style_asset = db.create_asset(
        project_id=project_id,
        kind="style_key",
        name="Master Style Key",
        description=f"{style_guide.get('visual_style', '')} | Palette: {style_guide.get('color_palette', '')}",
        visual_prompt=style_guide.get("style_key_prompt", ""),
    )

    name_to_asset: dict[str, dict[str, Any]] = {}
    for kind, key in (("character", "characters"), ("prop", "props"), ("location", "locations")):
        for item in bp.get(key, []):
            char_profile = None
            if kind == "character":
                base_v = item.get("suggested_voice") or suggested_voice
                perf = (item.get("voice_performance") or "").strip() or f"Distinctive, natural character voice matching {item['name']}."
                sample = (item.get("sample_dialogue") or "").strip() or f"Hello, I'm {item['name']}. Ready to begin this journey."
                p_prompt = (item.get("portrait_prompt") or "").strip() or (
                    f"Close-up head-and-shoulders portrait of {item['name']}: {item['description']}. "
                    "Front slight 3/4 gaze, clear facial features, eyes, hair, and neckline on a clean uncluttered studio backdrop."
                )
                fb_prompt = (item.get("full_body_prompt") or "").strip() or (
                    f"Full-body head-to-toe standing view of {item['name']} matching the exact face and hair from the portrait reference: "
                    f"{item['description']}. Natural relaxed standing posture showing complete outfit, proportions, and footwear on a clean studio backdrop."
                )
                acting_str = (item.get("acting_style") or "").strip() or (
                    f"Moves with grounded deliberate steps, expressive eye-line pauses before acting, and natural purposeful hand gestures suited to {item['name']}."
                )
                char_profile = {
                    "mode": "character_persona",
                    "portrait_prompt": p_prompt,
                    "full_body_prompt": fb_prompt,
                    "acting_style": acting_str[:600],
                    "portrait_media_id": None,
                    "portrait_version": 0,
                    "full_body_media_id": None,
                    "full_body_version": 0,
                    "full_body_qa_status": "pending",
                    "full_body_qa_report": {},
                    "voice_name": f"{item['name']} {base_v}",
                    "base_voice": base_v,
                    "performance_style": perf[:300],
                    "sample_dialogue": sample[:220],
                    "voice_preview_media_id": None,
                    "character_video_media_id": None,
                    "character_video_version": 0,
                    "character_video_compiled_prompt": "",
                    "use_video_reference": True,
                }
            created = db.create_asset(
                project_id=project_id,
                kind=kind,
                name=item["name"],
                description=item["description"],
                visual_prompt=(char_profile["portrait_prompt"] if char_profile else item["visual_prompt"]),
                character_profile=char_profile,
                view_group=item.get("view_group") if isinstance(item.get("view_group"), dict) else None,
            )
            name_to_asset[item["name"].strip().lower()] = created

    raw_temporal_prompt = (
        style_guide.get("temporal_style")
        or answers.get("temporal_style")
        or style_guide.get("camera_language")
        or "Smooth unhurried 35mm macro dolly push-ins with steady continuous shots."
    )
    initial_temporal_prompt = sanitize_continuous_temporal_style(raw_temporal_prompt)
    style_guide["temporal_style"] = initial_temporal_prompt
    style_guide["camera_language"] = initial_temporal_prompt

    initial_visual_prompt = style_guide.get("style_key_prompt") or style_guide.get("visual_style") or ""
    initial_temporal_compiled = compile_temporal_style_video_prompt(
        initial_temporal_prompt,
        duration_sec=4,
        has_visual_reference_image=False,
        visual_prompt=initial_visual_prompt,
        audio_prompt=(style_guide.get("audio_style") or "").strip(),
    )
    tpl_id = project.get("pacing_template") or "historical_mini_doc"

    initial_style_config = {
        "visual": {
            "source_type": "prompt",
            "prompt": initial_visual_prompt,
            "media_id": None,
            "media_kind": None,
            "keyframe_media_id": None,
            "suggestion_note": (style_guide.get("visual_rationale") or "").strip(),
            "prompt_meta": {
                "model": MODEL_PLANNER,
                "skills_applied": get_style_suggestion_skill_ids("visual"),
                "playbook": tpl_id,
                "source": "blueprint",
            },
            "version": 0,
            "approved": False,
        },
        "temporal": {
            "source_type": "prompt",
            "prompt": initial_temporal_prompt,
            "compiled_prompt": initial_temporal_compiled,
            "media_id": None,
            "media_kind": None,
            "use_video_reference": False,
            "shared_with_visual": False,
            "duration_sec": None,
            "suggestion_note": (style_guide.get("temporal_rationale") or "").strip(),
            "prompt_meta": {
                "model": MODEL_PLANNER,
                "skills_applied": get_style_suggestion_skill_ids("temporal"),
                "playbook": tpl_id,
                "source": "blueprint",
                "zero_cut_guard": True,
            },
            "version": 0,
            "approved": False,
        },
        "audio": {
            "source_type": "prompt",
            "voice": selected_voice,
            "narration_mode": "separate_tts",
            "suggested_voice": suggested_voice,
            "prompt": narrator_tone,
            "soundscape_hint": (style_guide.get("audio_style") or "").strip(),
            "suggestion_note": (style_guide.get("audio_rationale") or "").strip(),
            "prompt_meta": {
                "model": MODEL_PLANNER,
                "skills_applied": get_style_suggestion_skill_ids("audio"),
                "playbook": tpl_id,
                "source": "blueprint",
            },
            "media_id": None,
            "duration_sec": None,
            "version": 0,
            "approved": False,
        },
        "music": {
            "enabled": True,
            "source_type": "prompt",
            "prompt": (
                style_guide.get("music_score_prompt")
                or style_guide.get("audio_style")
                or "Warm cinematic instrumental film score with expressive strings, subtle tactile percussion, and an uplifting dynamic arc."
            ).strip(),
            "instrumental": tpl_id not in ("beat_synced_brand_ad", "app_promo_remix"),
            "model_tier": "pro",
            "use_style_key_ref": True,
            "suggestion_note": (style_guide.get("music_rationale") or "").strip(),
            "prompt_meta": {
                "model": MODEL_PLANNER,
                "skills_applied": get_style_suggestion_skill_ids("music"),
                "playbook": tpl_id,
                "source": "blueprint",
            },
            "media_id": None,
            "duration_sec": None,
            "lyrics_or_structure": "",
            "version": 0,
        },
        "locked": False,
    }

    updated_project = db.update_project_fields(
        project_id,
        title=bp.get("title") or project["title"],
        intake_answers_json=json.dumps(answers),
        style_guide_json=json.dumps(style_guide),
        style_config_json=json.dumps(initial_style_config),
        narrator_voice=selected_voice,
        narrator_style=narrator_tone[:240],
        style_key_asset_id=style_asset["id"],
        status="blueprint",
    )

    # Create Shot records (`scenes`) grouped into dramatic parent Scenes (`story_scenes`)
    max_scene_assets = MAX_OMNI_REFERENCE_IMAGES - 1
    raw_bp_scenes = bp.get("scenes", [])
    created_shots: list[tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]] = []
    story_scene_by_num: dict[int, dict[str, Any]] = {}
    shot_count_per_story_scene: dict[str, int] = {}
    has_explicit_story_scenes = False

    # Pre-check if either the LLM blueprint or the uploaded script defines explicit parent Scenes
    for idx, sc in enumerate(raw_bp_scenes, start=1):
        blk = script_scene_blocks[idx - 1] if (idx - 1) < len(script_scene_blocks) else {}
        if int(sc.get("story_scene_number") or 0) > 0 or int(blk.get("parent_scene_number") or 0) > 0:
            has_explicit_story_scenes = True
            break

    for idx, sc in enumerate(raw_bp_scenes, start=1):
        blk = script_scene_blocks[idx - 1] if (idx - 1) < len(script_scene_blocks) else {}
        linked_assets: list[dict[str, Any]] = []
        for raw_name in sc.get("asset_names", []):
            match = name_to_asset.get(str(raw_name).strip().lower())
            if match and match["id"] not in [a["id"] for a in linked_assets]:
                linked_assets.append(match)
            if len(linked_assets) >= max_scene_assets:
                break

        raw_audio_mode = str(sc.get("audio_mode") or "auto").strip().lower()
        if raw_audio_mode not in ("auto", "dialogue", "narration", "music_action", "ambient_only"):
            raw_audio_mode = "auto"
        sc_narr = "" if raw_audio_mode in ("music_action", "ambient_only", "dialogue") else sc.get("narration_text", "")
        est_dur = compute_recommended_duration(
            sc_narr,
            action_prompt=sc.get("action_prompt", ""),
        )
        created_scene = db.create_scene(
            project_id=project_id,
            scene_index=idx,
            title=sc.get("title") or f"Scene {idx}",
            beat_summary=sc.get("beat_summary", ""),
            narration_text=sc_narr,
            on_screen_text=sc.get("on_screen_text", ""),
            action_prompt=sc.get("action_prompt", ""),
            audio_prompt=sc.get("audio_prompt", ""),
            asset_ids=[a["id"] for a in linked_assets],
            duration_sec=est_dur,
        )
        scene_music_source = "none" if raw_audio_mode == "ambient_only" else "film_score"
        scene_music_prompt = (sc.get("music_cue_hint") or "").strip()
        scene_narr_delivery = (sc.get("narration_delivery") or "").strip()[:240] if sc_narr else ""

        update_kwargs: dict[str, Any] = {
            "audio_mode": raw_audio_mode,
            "narration_delivery": scene_narr_delivery,
            "music_source": scene_music_source,
            "music_prompt": scene_music_prompt[:1200],
        }

        if has_explicit_story_scenes:
            p_num = int(sc.get("story_scene_number") or 0) or int(blk.get("parent_scene_number") or 0) or 1
            if p_num not in story_scene_by_num:
                primary_loc = next((a for a in linked_assets if a.get("kind") == "location"), None)
                p_title = (
                    (sc.get("story_scene_title") or "").strip()
                    or (blk.get("parent_scene_title") or "").strip()
                    or (primary_loc["name"] if primary_loc else f"Scene {p_num}")
                )
                p_blocking = (sc.get("story_scene_blocking") or "").strip() or (blk.get("parent_blocking") or "").strip()
                p_lighting = (sc.get("story_scene_lighting") or "").strip() or (blk.get("parent_lighting") or "").strip()
                story_scene_by_num[p_num] = db.create_story_scene(
                    project_id=project_id,
                    scene_number=p_num,
                    title=p_title,
                    location_asset_id=primary_loc["id"] if primary_loc else None,
                    blocking_notes=p_blocking,
                    lighting_state=p_lighting,
                )
            ss_obj = story_scene_by_num[p_num]
            shot_in_sc = shot_count_per_story_scene.get(ss_obj["id"], 0) + 1
            shot_count_per_story_scene[ss_obj["id"]] = shot_in_sc

            raw_cont = str(sc.get("continuity_mode") or "").strip().lower()
            if raw_cont not in ("establish", "cut_anchor", "continuous_start_frame", "independent"):
                raw_cont = str(blk.get("continuity_mode") or "").strip().lower()
            if raw_cont not in ("establish", "cut_anchor", "continuous_start_frame", "independent"):
                raw_cont = "establish" if shot_in_sc == 1 else "cut_anchor"
            elif shot_in_sc == 1 and raw_cont in ("cut_anchor", "continuous_start_frame"):
                raw_cont = "establish"

            update_kwargs["story_scene_id"] = ss_obj["id"]
            update_kwargs["shot_index_in_scene"] = shot_in_sc
            update_kwargs["continuity_mode"] = raw_cont

        created_scene = db.update_scene(created_scene["id"], **update_kwargs) or created_scene
        created_shots.append((created_scene, linked_assets, sc))

    # If the blueprint did not emit explicit story_scene numbers, auto-group consecutive shots by shared location set
    story_scenes_list = db.ensure_project_story_scenes(project_id)
    story_scenes_by_id = {ss["id"]: ss for ss in story_scenes_list}

    # Compile all shots now that parent story_scenes and shot_index_in_scene are finalized
    prev_compiled_shot: Optional[dict[str, Any]] = None
    for created_scene, linked_assets, _raw_sc in created_shots:
        fresh_shot = db.get_scene(created_scene["id"]) or created_scene
        parent_ss = story_scenes_by_id.get(fresh_shot.get("story_scene_id") or "")
        compiled = compile_scene_prompt(
            updated_project or project,
            fresh_shot,
            style_asset,
            linked_assets,
            active_rules,
            previous_scene=prev_compiled_shot,
            story_scene=parent_ss,
        )
        fresh_shot = db.update_scene(fresh_shot["id"], compiled_prompt=compiled.compiled_prompt) or fresh_shot
        prev_compiled_shot = fresh_shot

    return {
        "project": db.get_project(project_id),
        "assets": db.list_assets(project_id),
        "story_scenes": db.list_story_scenes(project_id),
        "scenes": db.list_scenes(project_id),
    }


def diagnose_and_patch_scene_failure(
    project: dict[str, Any],
    scene: dict[str, Any],
    issue_description: str,
) -> dict[str, Any]:
    """Turn a creator's scene failure feedback into an improved action prompt + generalized Failure Rule."""
    if get_settings().is_mock_mode:
        clean_issue = re.sub(r"\s+", " ", issue_description).strip()
        dur = int(scene.get("duration_sec") or 10)
        mid = max(3, dur // 2)
        patched_action = (
            f"SEQUENCE: {dur}s single continuous take in real time addressing '{clean_issue[:90]}'; subject moves deliberately while background stays grounded.\n"
            f"Shot 1 [0-{mid}s]: Start frame: Open clearly framed with the key subject in place and zero stray figures. "
            f"Action: Execute deliberate physical onset with visible weight transfer, clear hand/body action, and unambiguous framing fixing '{clean_issue[:90]}'. "
            f"Ends on: Subject completes the onset beat and turns gaze cleanly toward the focal point.\n"
            f"Shot 2 [{mid}-{dur}s]: Start frame: Continue seamlessly from the focal turn without unintended cuts. "
            f"Action: Complete the active motion smoothly while the camera follows to its stopping cue ({scene.get('action_prompt', '')[:160]}). "
            f"Ends on: Camera settles cleanly on the resolved visual beat."
        )
        cat = "action"
        low = clean_issue.lower()
        if any(k in low for k in ("santa", "face", "clothes", "king", "costume", "beard")):
            cat = "character"
        elif any(k in low for k in ("basket", "people", "passenger", "prop", "object")):
            cat = "prop"
        elif any(k in low for k in ("text", "spelling", "title", "date")):
            cat = "text"
        elif any(k in low for k in ("sound", "music", "voice", "audio")):
            cat = "audio"
        elif any(k in low for k in ("cut", "camera", "angle", "style")):
            cat = "composition"

        return {
            "patched_action_prompt": patched_action,
            "rule_category": cat,
            "rule_symptom": clean_issue[:180],
            "rule_instruction": (
                f"Prevent '{clean_issue[:110]}': specify explicit physical motion stages, exact silhouette/material "
                "details, and clear framing constraints so the model executes the intended beat on the first attempt."
            ),
        }

    skills_context = get_planner_skill_context(project.get("pacing_template", ""))
    acting_skill = get_character_acting_skill_text()
    voice_skill = get_voice_dialogue_skill_text()
    rai_skill = get_rai_safety_skill_text()
    scene_asset_ids = set(scene.get("asset_ids") or [])
    char_acting_lines: list[str] = []
    char_voice_lines: list[str] = []
    for a in db.list_assets(project["id"]):
        if a.get("kind") == "character" and (not scene_asset_ids or a["id"] in scene_asset_ids):
            cprof = a.get("character_profile") if isinstance(a.get("character_profile"), dict) else {}
            acting = str(cprof.get("acting_style") or "").strip()
            if acting:
                char_acting_lines.append(f"- {a['name']}: {acting}")
            vperf = str(cprof.get("performance_style") or "").strip()
            vbase = str(cprof.get("base_voice") or "").strip()
            char_voice_lines.append(f"- {a['name']}: {vperf or vbase or 'natural studio voice'}")
    char_acting_block = (
        "\nLinked character physical acting profiles (MUST shape each character's movements in the rewritten shots):\n"
        + "\n".join(char_acting_lines)
        if char_acting_lines
        else ""
    )
    char_voice_block = (
        "\nLinked character voice profiles (write natural spoken dialogue cues like `<Name> says softly: \"...\"` — never `@` tags):\n"
        + "\n".join(char_voice_lines)
        if char_voice_lines
        else ""
    )

    prompt = f"""A creator rejected a generated Gemini Omni 1.2 Flash scene clip and reported this visual failure:
Reported failure: {issue_description}

Scene title: {scene['title']}
Scene duration: {scene['duration_sec']}s
Current action prompt: {scene['action_prompt']}
Off-screen narration overlay (VOICE ONLY — never render a narrator on screen): {scene.get('narration_text') or '(none)'}
Style Guide: {json.dumps(project.get('style_guide') or {})}{char_acting_block}{char_voice_block}

Apply these Gemini Omni direction, AI Actor, Character Acting & Physicality, Voice/Dialogue & Narration, and Camera Direction rules when diagnosing by block and fixing one clear variable:
{skills_context[:2600]}

{acting_skill[:1200]}

{voice_skill[:1200]}

{rai_skill[:1200]}

1. Rewrite `patched_action_prompt` strictly following the SEQUENCE + EACH SHOT structure:
   - Start with `SEQUENCE:` (single continuous take vs. explicit setups/cuts in continuous real time, what moves vs. what stays still).
   - Follow with `Shot 1 [0-Xs]: Start frame: ... Action: ... Ends on: ...` beats covering 0s to {scene['duration_sec']}s with step-by-step physical actions shaped by each linked character's acting style, preserving any spoken character dialogue in clean natural language (never `@` tags), keeping narration strictly off-screen (never putting a narrator visually in frame), camera stopping cues, and exact ending moments that directly eliminate this failure.
2. Synthesize a generalized, concise Failure Rule (`rule_category`, `rule_symptom`, `rule_instruction`) that can be saved to the global Failure Rulebook to prevent this mistake in future films."""

    res = gemini_service.generate_structured(
        prompt,
        FailureDiagnosisResponse,
        model=MODEL_PLANNER,
        fast=True,
        thinking_level="LOW",
    )
    return res.model_dump()
