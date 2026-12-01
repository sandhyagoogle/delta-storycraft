"""Strictly validated Pydantic request and response models."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.config import MAX_CLIP_DURATION_SEC, MIN_CLIP_DURATION_SEC


class CreateProjectRequest(BaseModel):
    premise: str = Field(..., min_length=5, max_length=1200)
    title: Optional[str] = Field(default=None, max_length=140)
    audience: str = Field(default="All ages", min_length=2, max_length=120)
    target_duration_sec: int = Field(default=60, ge=15, le=300)
    aspect_ratio: Literal["16:9", "9:16"] = "16:9"
    resolution: Literal["360p", "720p", "1080p", "4k"] = "720p"
    pacing_template: Literal[
        "historical_mini_doc",
        "fable_legend",
        "educational_explainer",
        "brand_story",
    ] = "historical_mini_doc"
    narrator_voice: Literal[
        "Kore", "Puck", "Charon", "Fenrir", "Aoede", "Leda", "Orus", "Zephyr"
    ] = "Charon"
    narrator_style: str = Field(
        default="Warm, clear, unhurried documentary storyteller",
        min_length=3,
        max_length=240,
    )
    skip_intake_questions: bool = False


class GenerateBlueprintRequest(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)


class UpdateProjectSettingsRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=140)
    narrator_voice: Optional[
        Literal["Kore", "Puck", "Charon", "Fenrir", "Aoede", "Leda", "Orus", "Zephyr"]
    ] = None
    narrator_style: Optional[str] = Field(default=None, min_length=3, max_length=240)
    aspect_ratio: Optional[Literal["16:9", "9:16"]] = None
    resolution: Optional[Literal["360p", "720p", "1080p", "4k"]] = None
    status: Optional[
        Literal["intake", "blueprint", "style_key", "assets", "scenes", "assembled"]
    ] = None


class UpdateAssetRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, min_length=1, max_length=1200)
    visual_prompt: Optional[str] = Field(default=None, min_length=5, max_length=2500)
    approved: Optional[bool] = None


class UpdateStylesRequest(BaseModel):
    visual_prompt: Optional[str] = Field(default=None, max_length=2500)
    temporal_prompt: Optional[str] = Field(default=None, max_length=2500)
    audio_prompt: Optional[str] = Field(default=None, max_length=1200)
    narrator_voice: Optional[
        Literal["Kore", "Puck", "Charon", "Fenrir", "Aoede", "Leda", "Orus", "Zephyr"]
    ] = None
    temporal_use_visual_video: Optional[bool] = None
    clear_visual_media: bool = False
    clear_temporal_media: bool = False
    clear_audio_media: bool = False
    lock_styles: Optional[bool] = None


class GenerateStyleRequest(BaseModel):
    target: Literal["visual", "temporal", "audio"]
    prompt: str = Field(..., min_length=3, max_length=2500)
    duration_sec: int = Field(default=4, ge=3, le=6)
    narrator_voice: Optional[
        Literal["Kore", "Puck", "Charon", "Fenrir", "Aoede", "Leda", "Orus", "Zephyr"]
    ] = None


class GenerateAssetRequest(BaseModel):
    prompt_override: Optional[str] = Field(default=None, max_length=2500)
    use_qa_patch: bool = False


class CreateAssetRequest(BaseModel):
    kind: Literal["character", "prop", "location"]
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(..., min_length=2, max_length=1200)
    visual_prompt: str = Field(..., min_length=5, max_length=2500)


class UpdateSceneRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=140)
    beat_summary: Optional[str] = Field(default=None, max_length=800)
    narration_text: Optional[str] = Field(default=None, max_length=1200)
    on_screen_text: Optional[str] = Field(default=None, max_length=160)
    action_prompt: Optional[str] = Field(default=None, max_length=2500)
    audio_prompt: Optional[str] = Field(default=None, max_length=800)
    asset_ids: Optional[list[str]] = Field(default=None, max_length=5)
    duration_sec: Optional[int] = Field(default=None, ge=MIN_CLIP_DURATION_SEC, le=MAX_CLIP_DURATION_SEC)
    status: Optional[Literal["draft", "generating", "review", "approved", "failed"]] = None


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
    crossfade_sec: float = Field(default=0.25, ge=0.0, le=1.0)
    include_subtitles: bool = True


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
