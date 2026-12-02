"""Stage 4 Scene Studio: Audio-First Gemini 3.8 TTS + Guardrail Prompt Compiler + Gemini Omni 1.2 Flash R2V."""

from __future__ import annotations

import io
import json
import logging
import wave
from typing import Any, Literal, Optional

import av
from pydantic import BaseModel, Field

from app.config import MAX_CLIP_DURATION_SEC, MAX_OMNI_REFERENCE_IMAGES, MODEL_PLANNER, MODEL_VISION_QA, get_settings
from app.db import db
from app.services.assembler import render_mock_scene_mp4
from app.services.gemini_client import gemini_service
from app.services.mock_provider import render_mock_image, render_mock_tts_wav
from app.services.prompt_compiler import (
    NARRATION_EST_WPS,
    compile_scene_prompt,
    compute_recommended_duration,
    evaluate_narration_fit,
    evaluate_scene_dialogue,
    sanitize_rai_visual_hazards,
)
from app.services.skill_registry import get_rai_safety_skill_text, get_video_qa_skill_text
from app.services.storage import get_media_storage
from app.services.style_studio import extract_video_sample_frames, get_normalized_style_config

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
    summary: str
    bridge_suggestion: str = ""


class ContinuityAuditResponse(BaseModel):
    overall_status: Literal["pass", "warn", "fail"]
    summary: str
    junctions: list[ContinuityJunctionItem] = Field(default_factory=list)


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
        pil_img = last_img.to_image().convert("RGB")
        pil_img.thumbnail((960, 960))
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG", optimize=True)
        return buf.getvalue()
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
    active_rules = db.list_rules(project_id=project_id, only_enabled=True)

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
    )
    updated = db.update_scene(scene_id, compiled_prompt=compiled.compiled_prompt)
    return {
        "scene": updated,
        "compiled": compiled,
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


def attach_scene_audio_fit(scene: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Attach deterministic `audio_fit` & `dialogue_info` diagnostics onto a scene dict for UI & API consumers."""
    if not scene:
        return scene
    scene["audio_fit"] = evaluate_narration_fit(
        scene.get("narration_text") or "",
        duration_sec=int(scene.get("duration_sec") or 10),
        tts_duration_sec=scene.get("tts_duration_sec"),
        has_video=bool(scene.get("video_media_id")),
    )
    scene["dialogue_info"] = evaluate_scene_dialogue(
        scene.get("action_prompt") or "",
        scene.get("narration_text") or "",
    )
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

    orig_text = (scene.get("narration_text") or "").strip()
    if not orig_text:
        raise ValueError("This scene has no narration text to tighten.")

    old_words = len(orig_text.split())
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
        max_words = max(5, min(21, int(safe_spoken_sec * observed_wps * 0.92)))
    else:
        max_words = max(5, min(21, int(safe_spoken_sec * 1.65)))
    if old_words > max_words:
        target_words = max_words
    else:
        # Even if word count looked borderline, slow expressive TTS ran long — trim by ~24%
        target_words = max(5, int(round(old_words * 0.76)))

    if get_settings().is_mock_mode:
        words = orig_text.split()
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
Original Narration ({old_words} words, currently too long for a {clip_cap}s clip):
"{orig_text}"

STRICT RULES:
1. Rewrite into AT MOST {target_words} crisp, evocative spoken words (aim for {max(5, target_words - 3)}–{target_words} words).
2. Preserve the core story meaning, emotional resonance, and rhythm — do NOT truncate awkwardly mid-thought.
3. Write clean, natural spoken prose (zero stage directions, zero brackets, zero speaker prefixes)."""
        res = gemini_service.generate_structured(
            prompt,
            TightenedNarrationResponse,
            model=MODEL_PLANNER,
            fast=True,
            thinking_level="MINIMAL",
        )
        tightened = (res.narration_text or "").strip().strip('"').strip()
        # Safety word cap if the model slightly overshot
        t_words = tightened.split()
        if len(t_words) > target_words + 2:
            tightened = " ".join(t_words[:target_words]).rstrip(",;:-")
            if tightened and tightened[-1] not in ".!?":
                tightened += "."

    new_words = len(tightened.split())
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


def generate_scene_video(project_id: str, scene_id: str) -> dict[str, Any]:
    """Compile scene prompt with active Failure Rules and generate R2V clip via Gemini Omni 1.2 Flash."""
    project = db.get_project(project_id)
    scene = db.get_scene(scene_id)
    if not project or not scene or scene["project_id"] != project_id:
        raise ValueError("Project or scene not found.")

    style_cfg = get_normalized_style_config(project)
    narration_mode = ((style_cfg.get("audio") or {}).get("narration_mode") or "separate_tts").strip()
    narration = (scene.get("narration_text") or "").strip()

    # Audio-first sizing in Separate Studio TTS mode: measure exact WAV length BEFORE rendering video,
    # and automatically fit narration if an existing/slow voiceover exceeds Gemini Omni's 15s max ceiling!
    if narration and narration_mode == "separate_tts":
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
    elif narration and narration_mode == "native_omni":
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
    elif not narration:
        # Pure on-screen character dialogue or silent beat: clear any leftover TTS so it never plays over characters,
        # and ensure clip duration accommodates any quoted character dialogue comfortably.
        clear_fields: dict[str, Any] = {}
        if scene.get("tts_media_id") or scene.get("tts_duration_sec"):
            clear_fields["tts_media_id"] = None
            clear_fields["tts_duration_sec"] = None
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

        # Capture the rendered end frame for cross-scene continuity & offline clip QA
        end_frame_media_id = None
        end_png = extract_clip_end_frame_png(video_bytes)
        if end_png:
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


def run_project_continuity_audit(project_id: str) -> dict[str, Any]:
    """Pre-assembly continuity audit checking Scene N's end state against Scene N+1's opening across the film."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")
    rendered = [s for s in db.list_scenes(project_id) if s.get("video_media_id")]
    if len(rendered) < 2:
        return ContinuityAuditResponse(
            overall_status="pass",
            summary="Need at least 2 rendered scenes to audit cross-scene junctions.",
            junctions=[],
        ).model_dump()

    if get_settings().is_mock_mode:
        junctions = [
            ContinuityJunctionItem(
                from_scene=rendered[i]["scene_index"],
                to_scene=rendered[i + 1]["scene_index"],
                status="pass",
                summary=(
                    f"Scene {rendered[i]['scene_index']} -> Scene {rendered[i + 1]['scene_index']}: "
                    "Lighting, wardrobe, and spatial flow align cleanly."
                ),
                bridge_suggestion="",
            )
            for i in range(len(rendered) - 1)
        ]
        return ContinuityAuditResponse(
            overall_status="pass",
            summary=f"All {len(junctions)} scene junction(s) passed continuity review.",
            junctions=junctions,
        ).model_dump()

    storage = get_media_storage()
    junction_summaries: list[str] = []
    attached_frames: list[tuple[bytes, str]] = []
    for idx, sc in enumerate(rendered):
        qa = sc.get("qa_report") or {}
        end_obs = qa.get("observed_end_state") or sc.get("beat_summary") or sc.get("title")
        junction_summaries.append(
            f"Scene {sc['scene_index']} ('{sc['title']}'): beat='{sc.get('beat_summary', '')[:160]}' | end_state='{end_obs[:160]}'"
        )
        # Attach up to 6 continuity end-frames for direct visual comparison
        if len(attached_frames) < 6 and sc.get("continuity_frame_media_id"):
            ef = db.get_media_file(sc["continuity_frame_media_id"])
            if ef:
                try:
                    attached_frames.append((storage.get_bytes(ef["stored_filename"]), ef["mime_type"]))
                except FileNotFoundError:
                    pass

    qa_skill = get_video_qa_skill_text()
    prompt = f"""You are StoryCraft's Pre-Assembly Continuity Supervisor checking every adjacent scene junction before final film stitching.
{qa_skill}

Rendered scenes in timeline order:
{chr(10).join(junction_summaries)}

Inspect the attached scene ending frames (in scene order) and scene descriptions. For each adjacent pair (Scene N -> Scene N+1), verify wardrobe/prop state, lighting/time-of-day progression, and spatial geography. Flag any jarring unmotivated jump with a concise `bridge_suggestion`."""

    res = gemini_service.generate_structured(
        prompt,
        ContinuityAuditResponse,
        model=MODEL_VISION_QA,
        images=attached_frames or None,
        fast=True,
        thinking_level="LOW",
    )
    return res.model_dump()
