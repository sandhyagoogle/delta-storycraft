"""Strictly validated Pydantic request and response models."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, PrivateAttr, model_validator

from app.config import MAX_CLIP_DURATION_SEC, MIN_CLIP_DURATION_SEC, VoiceName


class StudioLoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class AnalyzeScriptRequest(BaseModel):
    text: str = Field(..., min_length=15, max_length=30000)
    filename: Optional[str] = Field(default=None, max_length=120)


class CreateProjectRequest(BaseModel):
    premise: str = Field(default="", max_length=30000)
    source_script: Optional[str] = Field(default=None, max_length=30000)
    script_filename: Optional[str] = Field(default=None, max_length=120)
    title: Optional[str] = Field(default=None, max_length=140)
    audience: str = Field(default="All ages", min_length=2, max_length=120)
    target_duration_sec: int = Field(default=60, ge=15, le=600)
    aspect_ratio: Literal["16:9", "9:16"] = "16:9"
    resolution: Literal["360p", "720p", "1080p", "4k"] = "720p"
    pacing_template: Literal[
        "historical_mini_doc",
        "fable_legend",
        "educational_explainer",
        "brand_story",
        "craft_storybook",
        "claymation_explainer",
        "vox_collage_doc",
        "painted_oil_film",
        "microdrama_series",
        "beat_synced_brand_ad",
        "faceless_2d_explainer",
        "comic_panel_storyboard",
        "anime_character_action",
        "app_promo_remix",
        "science_fiction",
    ] = "historical_mini_doc"
    narrator_voice: Optional[VoiceName] = None
    narrator_style: str = Field(
        default="Warm, clear, unhurried documentary storyteller",
        min_length=3,
        max_length=240,
    )
    skip_intake_questions: bool = False
    pacing_template_user_set: bool = False
    duration_user_set: bool = False
    audience_user_set: bool = False
    aspect_ratio_user_set: bool = False
    narrator_voice_user_set: bool = False
    _premise_auto_promoted: bool = PrivateAttr(default=False)

    @model_validator(mode="after")
    def _validate_premise_or_script(self) -> "CreateProjectRequest":
        p = (self.premise or "").strip()
        s = (self.source_script or "").strip()
        if len(p) < 5 and len(s) < 15:
            raise ValueError("Provide a story premise (at least 5 characters) or upload/paste a script (at least 15 characters).")
        # If the user pasted a long full script directly into the main story box, promote it automatically to source_script
        if not s and (len(p) > 600 or ("\n" in p and len(p) > 250)):
            self.source_script = p
            if not self.script_filename:
                self.script_filename = "Pasted Script"
            s = p
            flat = " ".join(p.split())
            self.premise = (flat[:360].rsplit(" ", 1)[0] + "...") if len(flat) > 360 else flat
            self._premise_auto_promoted = True
        elif len(p) < 5 and s:
            flat = " ".join(s.split())
            self.premise = (flat[:360].rsplit(" ", 1)[0] + "...") if len(flat) > 360 else flat
            self._premise_auto_promoted = True
        elif len(p) > 1200:
            flat = " ".join(p.split())
            self.premise = (flat[:360].rsplit(" ", 1)[0] + "...") if len(flat) > 360 else flat
            self._premise_auto_promoted = True
        return self


class GenerateBlueprintRequest(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)


class UpdateProjectSettingsRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=140)
    narrator_voice: Optional[VoiceName] = None
    narrator_style: Optional[str] = Field(default=None, min_length=3, max_length=240)
    aspect_ratio: Optional[Literal["16:9", "9:16"]] = None
    resolution: Optional[Literal["360p", "720p", "1080p", "4k"]] = None
    status: Optional[
        Literal["intake", "blueprint", "style_key", "assets", "scenes", "assembled"]
    ] = None


class UpdateProjectScriptRequest(BaseModel):
    source_script: str = Field(..., min_length=15, max_length=30000)
    script_filename: Optional[str] = Field(default=None, max_length=120)
    rebuild_storyboard: bool = True


class UpdateAssetRequest(BaseModel):
    kind: Optional[Literal["character", "prop", "location"]] = None
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, min_length=1, max_length=1200)
    visual_prompt: Optional[str] = Field(default=None, min_length=5, max_length=2500)
    portrait_prompt: Optional[str] = Field(default=None, max_length=2500)
    full_body_prompt: Optional[str] = Field(default=None, max_length=2500)
    acting_style: Optional[str] = Field(default=None, max_length=600)
    approved: Optional[bool] = None


class UpdateStylesRequest(BaseModel):
    visual_prompt: Optional[str] = Field(default=None, max_length=2500)
    temporal_prompt: Optional[str] = Field(default=None, max_length=2500)
    audio_prompt: Optional[str] = Field(default=None, max_length=1200)
    narrator_voice: Optional[VoiceName] = None
    narration_mode: Optional[Literal["separate_tts", "native_omni"]] = None
    temporal_use_visual_video: Optional[bool] = None
    music_enabled: Optional[bool] = None
    music_prompt: Optional[str] = Field(default=None, max_length=1500)
    music_instrumental: Optional[bool] = None
    music_model_tier: Optional[Literal["pro", "clip"]] = None
    music_use_style_key_ref: Optional[bool] = None
    clear_visual_media: bool = False
    clear_temporal_media: bool = False
    clear_audio_media: bool = False
    clear_music_media: bool = False
    lock_styles: Optional[bool] = None


class GenerateStyleRequest(BaseModel):
    target: Literal["visual", "temporal", "audio", "music"]
    prompt: str = Field(..., min_length=3, max_length=2500)
    duration_sec: int = Field(default=4, ge=3, le=180)
    narrator_voice: Optional[VoiceName] = None
    image_quality: Literal["fast", "pro"] = "pro"
    music_instrumental: bool = True
    music_model_tier: Literal["pro", "clip"] = "pro"
    music_use_style_key_ref: bool = True


class SuggestStylesRequest(BaseModel):
    target: Literal["all", "visual", "temporal", "audio", "music"] = "all"
    feedback: str = Field(default="", max_length=600)
    different_angle: bool = False


class PreviewVoiceRequest(BaseModel):
    voice: VoiceName = "Achird"
    sample_dialogue: str = Field(
        default="Hi there! We're introducing a new feature where I can read this aloud, in a natural, human-like voice.",
        min_length=2,
        max_length=240,
    )
    performance_style: str = Field(default="", max_length=320)


class UpdateCharacterVoiceRequest(BaseModel):
    base_voice: VoiceName
    voice_name: str = Field(default="", max_length=80)
    performance_style: str = Field(default="", max_length=320)
    sample_dialogue: str = Field(default="", max_length=240)
    voice_preview_media_id: Optional[str] = None
    use_video_reference: Optional[bool] = None


class GenerateCharacterRequest(BaseModel):
    mode: Literal["both", "portrait", "full_body", "reel"] = "both"
    portrait_prompt: Optional[str] = Field(default=None, max_length=2500)
    full_body_prompt: Optional[str] = Field(default=None, max_length=2500)
    prompt_override: Optional[str] = Field(default=None, max_length=2500)
    include_video: bool = False
    include_voice_preview: bool = False
    duration_sec: int = Field(default=3, ge=3, le=5)
    image_quality: Literal["fast", "pro"] = "pro"


class GenerateAssetRequest(BaseModel):
    prompt_override: Optional[str] = Field(default=None, max_length=2500)
    use_qa_patch: bool = False
    image_quality: Literal["fast", "pro"] = "pro"
    skip_multiview_check: bool = False


class GenerateAssetGroupRequest(BaseModel):
    asset_ids: list[str] = Field(..., min_length=1, max_length=6)
    image_quality: Literal["fast", "pro"] = "pro"


class GenerateAllAssetsRequest(BaseModel):
    force: bool = False
    image_quality: Literal["fast", "pro"] = "pro"


class ApproveAssetsRequest(BaseModel):
    asset_ids: Optional[list[str]] = Field(default=None, max_length=200)
    advance_to_scenes: bool = False


class CreateAssetRequest(BaseModel):
    kind: Literal["character", "prop", "location"]
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(..., min_length=2, max_length=1200)
    visual_prompt: str = Field(..., min_length=5, max_length=2500)
    portrait_prompt: Optional[str] = Field(default=None, max_length=2500)
    full_body_prompt: Optional[str] = Field(default=None, max_length=2500)
    acting_style: Optional[str] = Field(default=None, max_length=600)


class SuggestCharacterActingRequest(BaseModel):
    feedback: str = Field(default="", max_length=400)


class UpdateSceneRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=140)
    beat_summary: Optional[str] = Field(default=None, max_length=800)
    narration_text: Optional[str] = Field(default=None, max_length=1200)
    narration_delivery: Optional[str] = Field(default=None, max_length=280)
    on_screen_text: Optional[str] = Field(default=None, max_length=160)
    action_prompt: Optional[str] = Field(default=None, max_length=2500)
    audio_prompt: Optional[str] = Field(default=None, max_length=800)
    audio_mode: Optional[Literal["auto", "dialogue", "narration", "music_action", "ambient_only"]] = None
    music_source: Optional[Literal["film_score", "scene_cue", "none"]] = None
    music_prompt: Optional[str] = Field(default=None, max_length=1200)
    music_offset_sec: Optional[float] = Field(default=None, ge=-1.0, le=600.0)
    music_gain_db: Optional[float] = Field(default=None, ge=-24.0, le=6.0)
    video_audio_gain_db: Optional[float] = Field(default=None, ge=-60.0, le=6.0)
    clear_music_media: bool = False
    asset_ids: Optional[list[str]] = Field(default=None, max_length=5)
    duration_sec: Optional[int] = Field(default=None, ge=MIN_CLIP_DURATION_SEC, le=MAX_CLIP_DURATION_SEC)
    story_scene_id: Optional[str] = Field(default=None, max_length=64)
    shot_index_in_scene: Optional[int] = Field(default=None, ge=1, le=50)
    continuity_mode: Optional[Literal["auto", "establish", "cut_anchor", "continuous_start_frame", "independent"]] = None
    clear_anchor_frame: bool = False
    status: Optional[Literal["draft", "generating", "review", "approved", "failed"]] = None


class CaptureAnchorFrameRequest(BaseModel):
    source_scene_id: Optional[str] = Field(default=None, max_length=64)
    timestamp_sec: Optional[float] = Field(default=None, ge=0.0, le=30.0)
    auto_pick: bool = False
    clear: bool = False
    upscale: bool = True
    set_as_master_plate: bool = False


class CaptureMasterPlateFromShotRequest(BaseModel):
    source_scene_id: str = Field(..., min_length=1, max_length=64)
    timestamp_sec: Optional[float] = Field(default=None, ge=0.0, le=30.0)
    auto_pick: bool = False
    upscale: bool = True
    also_bind_scene_id: Optional[str] = Field(default=None, max_length=64)


class UpdateStorySceneRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    location_asset_id: Optional[str] = Field(default=None, max_length=64)
    blocking_notes: Optional[str] = Field(default=None, max_length=1200)
    lighting_state: Optional[str] = Field(default=None, max_length=400)
    clear_master_plate: bool = False


class StageMasterPlateRequest(BaseModel):
    blocking_notes: Optional[str] = Field(default=None, max_length=1200)
    lighting_state: Optional[str] = Field(default=None, max_length=400)
    image_quality: Literal["fast", "pro"] = "pro"


class GenerateSceneMusicRequest(BaseModel):
    prompt: Optional[str] = Field(default=None, max_length=1200)
    instrumental: bool = True
    model_tier: Literal["pro", "clip"] = "pro"
    use_scene_visual_ref: bool = True


class TightenNarrationRequest(BaseModel):
    target_duration_sec: Optional[int] = Field(default=None, ge=MIN_CLIP_DURATION_SEC, le=MAX_CLIP_DURATION_SEC)
    revoice: bool = True


class FixRenderErrorRequest(BaseModel):
    error_message: str = Field(default="", max_length=1500)
    regenerate_immediately: bool = False


class ReportSceneIssueRequest(BaseModel):
    issue_description: str = Field(..., min_length=5, max_length=1000)
    save_global_rule: bool = True
    regenerate_immediately: bool = True


class CreateRuleRequest(BaseModel):
    category: Literal["character", "prop", "action", "composition", "audio", "text"]
    symptom: str = Field(..., min_length=3, max_length=240)
    rule_instruction: str = Field(..., min_length=5, max_length=1200)
    scope: Literal["global", "project"] = "global"
    project_id: Optional[str] = None


class ToggleRuleRequest(BaseModel):
    enabled: bool


class AssembleFilmRequest(BaseModel):
    ambient_duck_db: float = Field(default=-14.0, ge=-30.0, le=0.0)
    music_gain_db: float = Field(default=0.0, ge=-24.0, le=6.0)
    music_duck_db: float = Field(default=-17.0, ge=-32.0, le=0.0)
    crossfade_sec: float = Field(default=0.25, ge=0.0, le=1.0)
    include_subtitles: bool = True
    smart_stitch: bool = True
    smart_stitch_use_ai: bool = True


class ApplyContinuityFeedbackRequest(BaseModel):
    junction_indices: Optional[list[int]] = Field(default=None, max_length=30)
    from_scene: Optional[int] = Field(default=None, ge=1, le=50)
    to_scene: Optional[int] = Field(default=None, ge=1, le=50)
    regenerate: bool = True
    save_project_rule: bool = True
    re_audit_after_render: bool = True


class ApplySceneQAFeedbackRequest(BaseModel):
    regenerate: bool = True
    save_project_rule: bool = False


class UpdateStyleSetupRequest(BaseModel):
    visual_prompt: Optional[str] = Field(default=None, max_length=2500)
    temporal_prompt: Optional[str] = Field(default=None, max_length=2500)
    clear_visual_media: bool = False
    clear_temporal_media: bool = False
    lock: Optional[bool] = None


class GenerateVisualStyleRequest(BaseModel):
    prompt: Optional[str] = Field(default=None, max_length=2500)


class GenerateTemporalStyleRequest(BaseModel):
    prompt: Optional[str] = Field(default=None, max_length=2500)
    duration_sec: int = Field(default=4, ge=3, le=6)


class SaveFilmBackupRequest(BaseModel):
    label: str = Field(default="", max_length=160)
