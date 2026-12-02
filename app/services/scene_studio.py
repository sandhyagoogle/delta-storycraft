"""Stage 4 Scene Studio: Audio-First Gemini 3.8 TTS + Guardrail Prompt Compiler + Gemini Omni 1.2 Flash R2V."""

from __future__ import annotations

import io
import json
import logging
import wave
from typing import Any, Literal, Optional

import av
from pydantic import BaseModel, Field

from app.config import MAX_OMNI_REFERENCE_IMAGES, MODEL_VISION_QA, get_settings
from app.db import db
from app.services.assembler import render_mock_scene_mp4
from app.services.gemini_client import gemini_service
from app.services.mock_provider import render_mock_image, render_mock_tts_wav
from app.services.prompt_compiler import compile_scene_prompt, compute_recommended_duration
from app.services.skill_registry import get_video_qa_skill_text
from app.services.storage import get_media_storage
from app.services.style_studio import extract_video_sample_frames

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
    existing_dur = int(scene.get("duration_sec") or 0)
    # Preserve existing clip length if a video is already rendered and long enough so re-voicing never speeds up playback
    target_dur = (
        max(existing_dur, recommended_clip_sec)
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
            if not ref_media_ids and not ref_video_ids and not (project.get("style_guide") or {}).get("visual_style"):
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
            "message": f"Scene {scene['scene_index']} rendered ({scene['duration_sec']}s) — ready for review",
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
            if ef and storage.exists(ef["stored_filename"]):
                attached_frames.append((storage.get_bytes(ef["stored_filename"]), ef["mime_type"]))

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
    )
    return res.model_dump()
