"""Stage 1 Story Planner, Adaptive Clarifier, and Reject-to-Rulebook Failure Synthesizer."""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import MAX_OMNI_REFERENCE_IMAGES, MODEL_PLANNER, get_settings
from app.db import db
from app.seed_rules import PACING_TEMPLATES
from app.services.gemini_client import gemini_service
from app.services.mock_provider import mock_blueprint, mock_intake_questions
from app.services.prompt_compiler import compile_scene_prompt, compute_recommended_duration


# ---------- Structured Output Schemas for Gemini 4 Hydrogen ----------

class IntakeQuestionItem(BaseModel):
    id: str = Field(description="Short snake_case key (e.g., visual_style, color_palette, narrator_tone).")
    question: str = Field(description="Concise creative question for the director.")
    suggestions: list[str] = Field(description="3-4 evocative quick-select option chips.")
    default: str = Field(description="Recommended default option.")


class IntakeQuestionsResponse(BaseModel):
    suggested_title: str = Field(description="Short punchy film title.")
    questions: list[IntakeQuestionItem] = Field(description="Exactly 3 focused creative questions.")


class BlueprintStyleBible(BaseModel):
    visual_style: str = Field(description="Concise 1-sentence visual look, medium, and color mood.")
    color_palette: str = Field(description="Short color palette summary (3-5 colors).")
    lighting: str = Field(description="Concise lighting mood.")
    camera_language: str = Field(description="Concise camera motion style.")
    temporal_style: str = Field(
        default="",
        description="Concise 1-sentence temporal motion, camera movement, and pacing style.",
    )
    narrator_tone: str = Field(description="Short narrator delivery style.")
    style_key_prompt: str = Field(
        description="Concise, clear 1-2 sentence prompt to generate the Visual Style anchor image."
    )


class BlueprintAssetItem(BaseModel):
    name: str
    description: str = Field(description="Concrete physical/material description avoiding generic archetypes.")
    visual_prompt: str = Field(description="Clean isolated asset reference prompt with zero unwanted people.")


class BlueprintSceneItem(BaseModel):
    title: str
    beat_summary: str
    narration_text: str = Field(description="Exact spoken voiceover line paced for ~15-24 words.")
    on_screen_text: str = Field(default="", description="Optional 1-5 word date/title card or empty string.")
    action_prompt: str = Field(
        description="Time-coded kinetic motion prompt ([0-3s], [3-7s], [7-10s]) showing physical action, never static posing."
    )
    audio_prompt: str = Field(description="Diegetic SFX and ambient score description (no speech).")
    asset_names: list[str] = Field(
        description="Up to 5 exact names from characters/props/locations appearing in this scene."
    )


class StoryBlueprintResponse(BaseModel):
    title: str
    style_bible: BlueprintStyleBible
    characters: list[BlueprintAssetItem]
    props: list[BlueprintAssetItem]
    locations: list[BlueprintAssetItem]
    scenes: list[BlueprintSceneItem]


class FailureDiagnosisResponse(BaseModel):
    patched_action_prompt: str = Field(
        description="Rewritten time-coded kinetic action prompt fixing the reported issue."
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

    res = gemini_service.generate_structured(prompt, IntakeQuestionsResponse, model=MODEL_PLANNER)
    return res.suggested_title, [q.model_dump() for q in res.questions]


def build_and_persist_blueprint(project_id: str, answers: dict[str, str]) -> dict[str, Any]:
    """Generate the complete editable StoryBlueprint (Style Bible, Asset Bible, Scenes) and save to SQLite."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    active_rules = db.list_rules(project_id=project_id, only_enabled=True)
    template = PACING_TEMPLATES.get(project["pacing_template"], PACING_TEMPLATES["historical_mini_doc"])
    target_scenes = max(3, min(10, round(project["target_duration_sec"] / template["scene_duration_target_sec"])))

    if get_settings().is_mock_mode:
        bp = mock_blueprint(project, answers)
    else:
        rules_block = "\n".join(f"- [{r['category']}] {r['rule_instruction']}" for r in active_rules)
        prompt = f"""You are the StoryCraft Director creating a production-ready Story Blueprint before any image or video credits are spent.

Premise: {project['premise']}
Audience: {project['audience']}
Target total length: {project['target_duration_sec']}s (~{target_scenes} scenes, ~{template['scene_duration_target_sec']}s per scene, ~{template['words_per_10s']} spoken words per scene)
Aspect ratio: {project['aspect_ratio']}
Pacing template: {template['name']} — {template['rhythm']}
Creator creative choices: {json.dumps(answers)}

Mandatory Failure-Prevention Guardrails to enforce in every asset and scene description:
{rules_block}

Rules for the Asset Bible:
- Characters must have concrete period silhouettes, clothing colors, and proportions (never generic tropes like 'wise old king').
- Props (vehicles, balloons, thrones, artifacts) MUST specify 'completely empty / unoccupied, zero people, zero silhouettes' so ghost characters never bleed into scenes.
- Locations MUST specify unoccupied clean architectural sets.
- Each scene may reference AT MOST {MAX_OMNI_REFERENCE_IMAGES - 1} asset names (since the Master Style Key takes slot #1 of 6).
- Every scene action_prompt MUST use explicit time-coded physical motion ([0-3s], [3-7s], [7-10s]) showing the verb in motion, never a static final pose.
- Every scene audio_prompt MUST describe diegetic SFX and music only (no speech)."""

        bp_model = gemini_service.generate_structured(prompt, StoryBlueprintResponse, model=MODEL_PLANNER)
        bp = bp_model.model_dump()

    # Replace previous blueprint entities cleanly if re-generating Stage 1
    db.clear_project_blueprint_entities(project_id)

    style_bible = bp["style_bible"]
    narrator_tone = style_bible.get("narrator_tone") or answers.get("narrator_tone") or project["narrator_style"]

    # Create Master Style Key asset record first
    style_asset = db.create_asset(
        project_id=project_id,
        kind="style_key",
        name="Master Style Key",
        description=f"{style_bible.get('visual_style', '')} | Palette: {style_bible.get('color_palette', '')}",
        visual_prompt=style_bible.get("style_key_prompt", ""),
    )

    name_to_asset: dict[str, dict[str, Any]] = {}
    for kind, key in (("character", "characters"), ("prop", "props"), ("location", "locations")):
        for item in bp.get(key, []):
            created = db.create_asset(
                project_id=project_id,
                kind=kind,
                name=item["name"],
                description=item["description"],
                visual_prompt=item["visual_prompt"],
            )
            name_to_asset[item["name"].strip().lower()] = created

    initial_temporal_prompt = (
        style_bible.get("temporal_style")
        or answers.get("temporal_style")
        or style_bible.get("camera_language")
        or "Smooth unhurried 35mm macro dolly push-ins with steady continuous shots."
    )
    style_bible["temporal_style"] = initial_temporal_prompt

    initial_style_config = {
        "visual": {
            "source_type": "prompt",
            "prompt": style_bible.get("style_key_prompt") or style_bible.get("visual_style") or "",
            "media_id": None,
            "media_kind": None,
            "keyframe_media_id": None,
            "version": 0,
            "approved": False,
        },
        "temporal": {
            "source_type": "prompt",
            "prompt": initial_temporal_prompt,
            "media_id": None,
            "media_kind": None,
            "use_video_reference": False,
            "shared_with_visual": False,
            "duration_sec": None,
            "version": 0,
            "approved": False,
        },
        "audio": {
            "source_type": "prompt",
            "voice": project.get("narrator_voice") or "Charon",
            "prompt": narrator_tone,
            "media_id": None,
            "duration_sec": None,
            "version": 0,
            "approved": False,
        },
        "locked": False,
    }

    updated_project = db.update_project_fields(
        project_id,
        title=bp.get("title") or project["title"],
        intake_answers_json=json.dumps(answers),
        style_bible_json=json.dumps(style_bible),
        style_config_json=json.dumps(initial_style_config),
        narrator_style=narrator_tone[:240],
        style_key_asset_id=style_asset["id"],
        status="blueprint",
    )

    # Create Scene records with validated <= 5 asset IDs and initial compiled prompts
    max_scene_assets = MAX_OMNI_REFERENCE_IMAGES - 1
    for idx, sc in enumerate(bp.get("scenes", []), start=1):
        linked_assets: list[dict[str, Any]] = []
        for raw_name in sc.get("asset_names", []):
            match = name_to_asset.get(str(raw_name).strip().lower())
            if match and match["id"] not in [a["id"] for a in linked_assets]:
                linked_assets.append(match)
            if len(linked_assets) >= max_scene_assets:
                break

        est_dur = compute_recommended_duration(sc.get("narration_text", ""))
        created_scene = db.create_scene(
            project_id=project_id,
            scene_index=idx,
            title=sc.get("title") or f"Scene {idx}",
            beat_summary=sc.get("beat_summary", ""),
            narration_text=sc.get("narration_text", ""),
            on_screen_text=sc.get("on_screen_text", ""),
            action_prompt=sc.get("action_prompt", ""),
            audio_prompt=sc.get("audio_prompt", ""),
            asset_ids=[a["id"] for a in linked_assets],
            duration_sec=est_dur,
        )
        compiled = compile_scene_prompt(
            updated_project or project,
            created_scene,
            style_asset,
            linked_assets,
            active_rules,
        )
        db.update_scene(created_scene["id"], compiled_prompt=compiled.compiled_prompt)

    return {
        "project": db.get_project(project_id),
        "assets": db.list_assets(project_id),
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
            f"[0-{mid}s] Clear deliberate physical onset addressing '{clean_issue[:90]}' with visible tension, "
            f"weight transfer, and unambiguous camera framing. [{mid}-{dur}s] Continuous active motion completing "
            f"the action cleanly before settling; original beat: {scene.get('action_prompt', '')[:220]}"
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

    prompt = f"""A creator rejected a generated Gemini Omni 1.2 Flash scene clip and reported this visual failure:
Reported failure: {issue_description}

Scene title: {scene['title']}
Scene duration: {scene['duration_sec']}s
Current action prompt: {scene['action_prompt']}
Style Bible: {json.dumps(project.get('style_bible') or {})}

1. Rewrite `patched_action_prompt` using concrete time-coded physical motion ([0-3s], [3-7s], [7-{scene['duration_sec']}s]) that directly eliminates this failure.
2. Synthesize a generalized, concise Failure Rule (`rule_category`, `rule_symptom`, `rule_instruction`) that can be saved to the global Failure Rulebook to prevent this mistake in future films."""

    res = gemini_service.generate_structured(prompt, FailureDiagnosisResponse, model=MODEL_PLANNER)
    return res.model_dump()
