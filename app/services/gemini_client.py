"""Unified Google Gemini Interactions API + Vertex AI client wrapper with GCP ADC & Secret Manager support."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import logging
import re
import threading
import time
import wave
from typing import Any, Optional, Type, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import (
    MAX_OMNI_REFERENCE_IMAGES,
    MAX_OMNI_REFERENCE_VIDEOS_LONG,
    MAX_OMNI_REFERENCE_VIDEOS_SHORT,
    MODEL_FAST,
    MODEL_IMAGE,
    MODEL_IMAGE_FALLBACK,
    MODEL_IMAGE_FAST,
    MODEL_PLANNER,
    MODEL_TTS,
    MODEL_VIDEO,
    MODEL_VISION_QA,
    get_settings,
)
from app.db import db
from app.security import sanitize_error
from app.services.gcp_secrets import fetch_gcp_secret
from app.services.storage import get_media_storage

logger = logging.getLogger("storycraft.gemini")
T = TypeVar("T", bound=BaseModel)

# Files API TTL is 48h; proactively re-upload after 46h (Gemini Developer API mode)
FILE_CACHE_TTL_SEC = 46 * 3600


def _normalize_file_uri(uri: str) -> str:
    match = re.search(r"files/([a-zA-Z0-9]+)", uri or "")
    if match:
        return f"https://generativelanguage.googleapis.com/files/{match.group(1)}"
    return uri


def _ensure_wav_bytes(raw_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    """Ensure TTS audio bytes carry a standard RIFF WAV header for browser playback & duration parsing."""
    if raw_bytes.startswith(b"RIFF") and raw_bytes[8:12] == b"WAVE":
        return raw_bytes, "audio/wav"

    low_mime = (mime_type or "").lower()
    if "l16" in low_mime or "pcm" in low_mime:
        rate_match = re.search(r"rate=(\d+)", low_mime)
        sample_rate = int(rate_match.group(1)) if rate_match else 24000
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(raw_bytes)
        return buf.getvalue(), "audio/wav"

    return raw_bytes, mime_type or "audio/wav"


def _download_gcs_uri_bytes(gcs_uri: str, project_id: Optional[str] = None) -> bytes:
    """Download an object from a validated gs://bucket/object URI using ADC."""
    match = re.match(r"^gs://([a-z0-9][a-z0-9._-]{1,61}[a-z0-9])/(.+)$", gcs_uri or "")
    if not match:
        raise RuntimeError("Invalid GCS URI returned by video generation service.")
    bucket_name, blob_path = match.group(1), match.group(2)
    from google.cloud import storage  # type: ignore[import-untyped]

    gcs_client = storage.Client(project=project_id)
    blob = gcs_client.bucket(bucket_name).blob(blob_path)
    return blob.download_as_bytes()


def _extract_vertex_no_image_reason(resp: Any, model_id: str) -> str:
    """Extract an actionable user-facing message when Vertex AI blocks or omits an image."""
    pf = getattr(resp, "prompt_feedback", None)
    block_reason = getattr(pf, "block_reason", None) if pf else None
    block_msg = getattr(pf, "block_reason_message", None) if pf else None
    if block_reason:
        detail = f": {block_msg}" if block_msg else ""
        return f"Image blocked by Vertex AI ({block_reason}){detail}"

    for cand in getattr(resp, "candidates", None) or []:
        finish_reason = getattr(cand, "finish_reason", None)
        finish_msg = getattr(cand, "finish_message", None)
        reason_str = str(finish_reason or "")
        if finish_msg or (reason_str and "STOP" not in reason_str.upper()):
            clean_reason = reason_str.replace("FinishReason.", "")
            if "third-party" in str(finish_msg or "").lower() or "prohibited_content" in clean_reason.lower():
                hint = " Try redesigning the subject as an original non-trademarked character/design, or upload your own authorized reference image."
            else:
                hint = ""
            msg_part = f": {finish_msg}" if finish_msg else ""
            return f"Image blocked by Vertex AI ({clean_reason}){msg_part}{hint}"
        content = getattr(cand, "content", None)
        for part in getattr(content, "parts", None) or []:
            txt = (getattr(part, "text", None) or "").strip()
            if txt:
                return f"{model_id} returned text instead of an image: {txt[:240]}"
    return f"No image returned by {model_id} on Vertex AI."


class GeminiService:
    """Server-side BFF wrapper supporting both GCP Vertex/Enterprise ADC and Gemini Developer API Key."""

    def __init__(self) -> None:
        self._client_lock = threading.Lock()
        self._client_cache: dict[tuple[Any, ...], genai.Client] = {}

    def _resolve_api_key(self) -> Optional[str]:
        settings = get_settings()
        if settings.gemini_api_key:
            return settings.gemini_api_key
        if settings.gcp_project_id and settings.use_secret_manager:
            return fetch_gcp_secret(settings.gcp_gemini_secret_name)
        return None

    def _client(self, *, api_version: Optional[str] = None, timeout_sec: int = 300) -> genai.Client:
        """Return a cached Interactions API client (Vertex Enterprise ADC or Developer API Key)."""
        settings = get_settings()
        mode = settings.resolved_auth_mode

        if mode == "vertex":
            if not settings.gcp_project_id:
                raise RuntimeError("GCP_PROJECT_ID must be set when using GCP Vertex/Enterprise ADC auth.")
            cache_key = ("enterprise", settings.gcp_project_id, settings.gcp_location, timeout_sec)
            with self._client_lock:
                cached = self._client_cache.get(cache_key)
                if cached is not None:
                    return cached
                client = genai.Client(
                    enterprise=True,
                    project=settings.gcp_project_id,
                    location=settings.gcp_location,
                    http_options=types.HttpOptions(timeout=timeout_sec * 1000),
                )
                self._client_cache[cache_key] = client
                return client

        key = self._resolve_api_key()
        if not key:
            raise RuntimeError(
                "No Gemini credentials found. Set GCP_PROJECT_ID (for GCP ADC) or GEMINI_API_KEY "
                "(or enable GCP Secret Manager)."
            )
        key_fp = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
        cache_key = ("apikey", key_fp, api_version or "", timeout_sec)
        with self._client_lock:
            cached = self._client_cache.get(cache_key)
            if cached is not None:
                return cached
            opts: dict[str, Any] = {"timeout": timeout_sec * 1000}
            if api_version:
                opts["api_version"] = api_version
            client = genai.Client(api_key=key, http_options=types.HttpOptions(**opts))
            self._client_cache[cache_key] = client
            return client

    def _vertex_models_client(self, *, timeout_sec: int = 240) -> genai.Client:
        """Return a cached standard Vertex AI client (reuses HTTP/2 connections and ADC tokens)."""
        settings = get_settings()
        if not settings.gcp_project_id:
            raise RuntimeError("GCP_PROJECT_ID must be set when using GCP Vertex ADC auth.")
        cache_key = ("vertex_models", settings.gcp_project_id, settings.gcp_location, timeout_sec)
        with self._client_lock:
            cached = self._client_cache.get(cache_key)
            if cached is not None:
                return cached
            client = genai.Client(
                vertexai=True,
                project=settings.gcp_project_id,
                location=settings.gcp_location,
                http_options=types.HttpOptions(timeout=timeout_sec * 1000),
            )
            self._client_cache[cache_key] = client
            return client

    def generate_structured(
        self,
        prompt: str,
        schema_cls: Type[T],
        *,
        model: str = MODEL_PLANNER,
        system_instruction: Optional[str] = None,
        images: Optional[list[tuple[bytes, str]]] = None,
        fast: bool = False,
        thinking_level: Optional[str] = None,
    ) -> T:
        """Invoke Gemini with strict JSON Schema output (fast Flash routing on Vertex AI or Enterprise Hydrogen)."""
        settings = get_settings()

        # Fast-lane structured generation on Vertex AI via gemini-3-flash-preview (~1-2s QA/helpers, ~12-16s blueprints)
        if fast and settings.resolved_auth_mode == "vertex" and MODEL_FAST:
            try:
                vclient = self._vertex_models_client(timeout_sec=180)
                contents: Any
                if images:
                    contents = [prompt]
                    for img_bytes, mime in images:
                        contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime))
                else:
                    contents = prompt
                lvl = (thinking_level or "LOW").strip().upper()
                if lvl not in ("MINIMAL", "LOW", "MEDIUM", "HIGH"):
                    lvl = "LOW"
                cfg_kwargs: dict[str, Any] = {
                    "response_mime_type": "application/json",
                    "response_schema": schema_cls,
                    "thinking_config": types.ThinkingConfig(thinking_level=lvl),
                }
                if system_instruction:
                    cfg_kwargs["system_instruction"] = system_instruction
                resp = vclient.models.generate_content(
                    model=MODEL_FAST,
                    contents=contents,
                    config=types.GenerateContentConfig(**cfg_kwargs),
                )
                text = getattr(resp, "text", None) or ""
                if not text:
                    raise RuntimeError("Empty structured output received from fast Gemini model.")
                return schema_cls.model_validate_json(text)
            except Exception as fast_exc:
                logger.warning(
                    "Fast model %s failed; falling back to %s: %s",
                    MODEL_FAST,
                    model,
                    sanitize_error(fast_exc),
                )

        client = self._client(timeout_sec=180)
        if images:
            input_payload: Any = [{"type": "text", "text": prompt}]
            for img_bytes, mime in images:
                input_payload.append(
                    {
                        "type": "image",
                        "data": base64.b64encode(img_bytes).decode("utf-8"),
                        "mime_type": mime,
                    }
                )
        else:
            input_payload = prompt

        kwargs: dict[str, Any] = {
            "model": model,
            "input": input_payload,
            "generation_config": {"thinking_level": (thinking_level or "low").strip().lower()},
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": schema_cls.model_json_schema(),
            },
        }
        if system_instruction:
            kwargs["system_instruction"] = system_instruction

        try:
            interaction = client.interactions.create(**kwargs)
            text = interaction.output_text
            if not text:
                raise RuntimeError("Empty structured output received from Gemini.")
            return schema_cls.model_validate_json(text)
        except Exception as exc:
            logger.error("Gemini structured call failed: %s", sanitize_error(exc))
            raise RuntimeError(f"Gemini planning/QA request failed: {sanitize_error(exc)}") from exc

    def generate_image(
        self,
        prompt: str,
        *,
        aspect_ratio: str = "16:9",
        image_size: str = "1K",
        reference_images: Optional[list[tuple[bytes, str]]] = None,
        fast_image: bool = False,
    ) -> tuple[bytes, str]:
        """Generate a Visual Style image or Style-conditioned asset via Nano Banana Pro (or Fast Flash Image)."""
        settings = get_settings()
        model_candidates: list[str] = []
        if fast_image and MODEL_IMAGE_FAST:
            model_candidates.append(MODEL_IMAGE_FAST)
        if MODEL_IMAGE and MODEL_IMAGE not in model_candidates:
            model_candidates.append(MODEL_IMAGE)
        if MODEL_IMAGE_FALLBACK and MODEL_IMAGE_FALLBACK not in model_candidates:
            model_candidates.append(MODEL_IMAGE_FALLBACK)

        # On GCP Vertex AI, image models run on models.generate_content (vertexai=True)
        if settings.resolved_auth_mode == "vertex":
            client = self._vertex_models_client(timeout_sec=240)
            contents: Any
            if reference_images:
                contents = [prompt]
                for img_bytes, mime in reference_images[:14]:
                    contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime))
            else:
                contents = prompt

            last_exc: Exception | None = None
            for idx, model_id in enumerate(model_candidates):
                try:
                    resp = client.models.generate_content(
                        model=model_id,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            response_modalities=["IMAGE"],
                            image_config=types.ImageConfig(
                                aspect_ratio=aspect_ratio,
                                image_size=image_size,
                            ),
                        ),
                    )
                    candidates = getattr(resp, "candidates", None) or []
                    for cand in candidates:
                        content = getattr(cand, "content", None)
                        for part in getattr(content, "parts", None) or []:
                            inline = getattr(part, "inline_data", None)
                            if inline and inline.data:
                                raw = inline.data if isinstance(inline.data, bytes) else base64.b64decode(inline.data)
                                mime = getattr(inline, "mime_type", None) or "image/png"
                                return raw, mime
                    raise RuntimeError(_extract_vertex_no_image_reason(resp, model_id))
                except Exception as exc:
                    last_exc = exc
                    err_str = str(exc)
                    if idx + 1 < len(model_candidates) and ("404" in err_str or "NOT_FOUND" in err_str):
                        logger.warning(
                            "Image model %s unavailable on endpoint; falling back to %s: %s",
                            model_id,
                            model_candidates[idx + 1],
                            sanitize_error(exc),
                        )
                        continue
                    logger.error("Image generation (%s, Vertex) failed: %s", model_id, sanitize_error(exc))
                    raise RuntimeError(f"Image generation failed: {sanitize_error(exc)}") from exc
            raise RuntimeError(f"Image generation failed: {sanitize_error(last_exc or RuntimeError('unknown'))}")

        # Gemini Developer API (API Key) via Interactions API
        client = self._client(timeout_sec=240)
        if reference_images:
            input_payload: Any = [{"type": "text", "text": prompt}]
            for img_bytes, mime in reference_images[:14]:
                input_payload.append(
                    {
                        "type": "image",
                        "data": base64.b64encode(img_bytes).decode("utf-8"),
                        "mime_type": mime,
                    }
                )
        else:
            input_payload = prompt

        last_exc = None
        for idx, model_id in enumerate(model_candidates):
            try:
                interaction = client.interactions.create(
                    model=model_id,
                    input=input_payload,
                    response_format={
                        "type": "image",
                        "mime_type": "image/jpeg",
                        "aspect_ratio": aspect_ratio,
                        "image_size": image_size,
                    },
                )
                out_img = interaction.output_image
                if not out_img or not out_img.data:
                    raise RuntimeError(f"No image returned by {model_id}.")
                raw = out_img.data if isinstance(out_img.data, bytes) else base64.b64decode(out_img.data)
                mime = getattr(out_img, "mime_type", None) or "image/jpeg"
                return raw, mime
            except Exception as exc:
                last_exc = exc
                err_str = str(exc)
                if idx + 1 < len(model_candidates) and ("404" in err_str or "NOT_FOUND" in err_str):
                    logger.warning(
                        "Image model %s unavailable on Developer API; falling back to %s: %s",
                        model_id,
                        model_candidates[idx + 1],
                        sanitize_error(exc),
                    )
                    continue
                logger.error("Nano Banana Pro (%s) generation failed: %s", model_id, sanitize_error(exc))
                raise RuntimeError(f"Image generation failed: {sanitize_error(exc)}") from exc
        raise RuntimeError(f"Image generation failed: {sanitize_error(last_exc or RuntimeError('unknown'))}")

    def generate_tts(
        self,
        narration_text: str,
        *,
        voice: str = "Charon",
        style: str = "Warm, clear, unhurried documentary storyteller",
    ) -> tuple[bytes, str]:
        """Generate locked-voice WAV narration via Gemini 3.8 Flash TTS."""
        settings = get_settings()

        # On GCP Vertex AI, Gemini 3.8 Flash TTS runs on models.generate_content (vertexai=True)
        # Pass style via Part.speech_metadata (NOT concatenated into Part.text!) so the style
        # direction is never spoken aloud before the narration.
        if settings.resolved_auth_mode == "vertex":
            client = self._vertex_models_client(timeout_sec=180)
            clean_narration = narration_text.strip()
            clean_style = (style or "").strip()
            part_kwargs: dict[str, Any] = {"text": clean_narration}
            if clean_style:
                part_kwargs["speech_metadata"] = types.SpeechMetadata(style=clean_style)
            tts_content = types.Content(role="user", parts=[types.Part(**part_kwargs)])
            try:
                resp = client.models.generate_content(
                    model=MODEL_TTS,
                    contents=tts_content,
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
                            )
                        ),
                    ),
                )
                candidates = getattr(resp, "candidates", None) or []
                for cand in candidates:
                    content = getattr(cand, "content", None)
                    for part in getattr(content, "parts", None) or []:
                        inline = getattr(part, "inline_data", None)
                        if inline and inline.data:
                            raw = inline.data if isinstance(inline.data, bytes) else base64.b64decode(inline.data)
                            mime = getattr(inline, "mime_type", None) or "audio/wav"
                            return _ensure_wav_bytes(raw, mime)
                raise RuntimeError("No audio returned by Gemini 3.8 Flash TTS on Vertex AI.")
            except Exception as exc:
                logger.error("Gemini TTS (Vertex) generation failed: %s", sanitize_error(exc))
                raise RuntimeError(f"Narrator TTS generation failed: {sanitize_error(exc)}") from exc

        # Gemini Developer API (API Key) via Interactions API
        client = self._client(api_version="v1beta", timeout_sec=180)
        try:
            interaction = client.interactions.create(
                model=MODEL_TTS,
                input=[
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": narration_text,
                                "annotations": [
                                    {
                                        "type": "speech_metadata",
                                        "style": style,
                                    }
                                ],
                            }
                        ],
                    }
                ],
                response_format={"type": "audio"},
                generation_config={
                    "speech_config": [{"voice": voice}],
                },
            )
            out_audio = interaction.output_audio
            if not out_audio or not out_audio.data:
                raise RuntimeError("No audio returned by Gemini 3.8 Flash TTS.")
            raw = out_audio.data if isinstance(out_audio.data, bytes) else base64.b64decode(out_audio.data)
            mime = getattr(out_audio, "mime_type", None) or "audio/wav"
            return _ensure_wav_bytes(raw, mime)
        except Exception as exc:
            logger.error("Gemini TTS generation failed: %s", sanitize_error(exc))
            raise RuntimeError(f"Narrator TTS generation failed: {sanitize_error(exc)}") from exc

    def ensure_uploaded_file_uri(self, media_id: str) -> tuple[str, str]:
        """Upload a private media file to Gemini Files API with 48h caching (Developer API mode)."""
        media = db.get_media_file(media_id)
        if not media:
            raise RuntimeError("Referenced media file record not found.")

        now = time.time()
        cached_uri = media.get("gemini_file_uri")
        expires_at = media.get("gemini_uri_expires_at") or 0
        if cached_uri and expires_at > now:
            return cached_uri, media["mime_type"]

        storage = get_media_storage()
        client = self._client(timeout_sec=180)
        try:
            with storage.local_copy(media["stored_filename"]) as local_path:
                uploaded = client.files.upload(file=str(local_path))
                file_name = uploaded.name
                deadline = time.time() + 120
                while getattr(uploaded, "state", None) not in ("ACTIVE", None):
                    state_str = str(getattr(uploaded, "state", ""))
                    if "ACTIVE" in state_str:
                        break
                    if "FAILED" in state_str:
                        raise RuntimeError("Gemini Files API processing failed for uploaded asset.")
                    if time.time() > deadline:
                        raise RuntimeError("Timed out waiting for uploaded asset to become ACTIVE.")
                    time.sleep(2)
                    uploaded = client.files.get(name=file_name)

                uri = _normalize_file_uri(uploaded.uri)
                mime = uploaded.mime_type or media["mime_type"]
                db.update_media_gemini_uri(media_id, uri, now + FILE_CACHE_TTL_SEC)
                return uri, mime
        except Exception as exc:
            logger.error("Gemini Files upload failed: %s", sanitize_error(exc))
            raise RuntimeError(f"Asset upload to Gemini Files API failed: {sanitize_error(exc)}") from exc

    def _build_omni_media_part(self, media_id: str, part_type: str) -> dict[str, Any]:
        """Build an Interactions API image/video input block for either Vertex Enterprise or Developer API."""
        settings = get_settings()
        if settings.resolved_auth_mode == "vertex":
            media = db.get_media_file(media_id)
            if not media:
                raise RuntimeError("Referenced media file record not found.")
            storage = get_media_storage()
            raw = storage.get_bytes(media["stored_filename"])
            return {
                "type": part_type,
                "data": base64.b64encode(raw).decode("utf-8"),
                "mime_type": media["mime_type"],
            }

        uri, mime = self.ensure_uploaded_file_uri(media_id)
        return {"type": part_type, "uri": uri, "mime_type": mime}

    def generate_scene_video(
        self,
        compiled_prompt: str,
        reference_media_ids: list[str],
        *,
        reference_video_media_ids: Optional[list[str]] = None,
        aspect_ratio: str = "16:9",
        duration_sec: int = 10,
        resolution: str = "720p",
    ) -> tuple[bytes, Optional[str]]:
        """Generate a 3s-15s Reference-to-Video clip using Gemini Omni 1.2 Flash (images + optional ref videos)."""
        if len(reference_media_ids) > MAX_OMNI_REFERENCE_IMAGES:
            raise ValueError(f"Gemini Omni 1.2 Flash supports at most {MAX_OMNI_REFERENCE_IMAGES} reference images.")

        video_refs = list(reference_video_media_ids or [])
        max_ref_vids = MAX_OMNI_REFERENCE_VIDEOS_LONG if int(duration_sec) > 10 else MAX_OMNI_REFERENCE_VIDEOS_SHORT
        if len(video_refs) > max_ref_vids:
            raise ValueError(
                f"Gemini Omni 1.2 Flash supports at most {max_ref_vids} reference video(s) for {int(duration_sec)}s clips."
            )

        settings = get_settings()
        is_vertex = settings.resolved_auth_mode == "vertex"

        all_ref_specs: list[tuple[str, str]] = [(mid, "image") for mid in reference_media_ids] + [
            (vid_mid, "video") for vid_mid in video_refs
        ]
        if len(all_ref_specs) > 1:
            with ThreadPoolExecutor(max_workers=min(6, len(all_ref_specs))) as pool:
                input_parts: list[dict[str, Any]] = list(
                    pool.map(lambda spec: self._build_omni_media_part(spec[0], spec[1]), all_ref_specs)
                )
        else:
            input_parts = [self._build_omni_media_part(mid, ptype) for mid, ptype in all_ref_specs]
        input_parts.append({"type": "text", "text": compiled_prompt})

        response_format: dict[str, Any] = {
            "type": "video",
            "aspect_ratio": aspect_ratio,
            "duration": f"{int(duration_sec)}s",
            "resolution": resolution,
        }
        if not is_vertex:
            response_format["delivery"] = "uri"

        timeout_s = 900 if resolution == "4k" or duration_sec >= 13 else 600
        client = self._client(timeout_sec=timeout_s)
        try:
            interaction = client.interactions.create(
                model=MODEL_VIDEO,
                input=input_parts,
                response_format=response_format,
            )
            output_video = interaction.output_video
            if not output_video:
                if video_refs:
                    raise RuntimeError(
                        "No video returned by Gemini Omni 1.2 Flash. Reference-video inputs may be restricted in "
                        "your region; try prompt-based or image-based styles if this persists."
                    )
                raise RuntimeError("No video returned by Gemini Omni 1.2 Flash.")

            video_data = getattr(output_video, "data", None)
            video_uri = getattr(output_video, "uri", None)
            if video_data:
                video_bytes = video_data if isinstance(video_data, bytes) else base64.b64decode(video_data)
            elif video_uri and str(video_uri).startswith("gs://"):
                video_bytes = _download_gcs_uri_bytes(str(video_uri), project_id=settings.gcp_project_id)
            elif video_uri:
                video_bytes = client.files.download(file=video_uri)
            else:
                raise RuntimeError("Gemini Omni 1.2 Flash returned an empty video response.")

            return video_bytes, getattr(interaction, "id", None)
        except Exception as exc:
            logger.error("Gemini Omni 1.2 Flash video gen failed: %s", sanitize_error(exc))
            raise RuntimeError(f"Scene video generation failed: {sanitize_error(exc)}") from exc

    def inspect_asset_vision_qa(
        self,
        prompt: str,
        schema_cls: Type[T],
        *,
        style_key_bytes: Optional[tuple[bytes, str]],
        candidate_bytes: tuple[bytes, str],
    ) -> T:
        """Compare a generated asset image against the locked Style Key via fast Flash Vision QA (~1.8s)."""
        imgs: list[tuple[bytes, str]] = []
        if style_key_bytes:
            imgs.append(style_key_bytes)
        imgs.append(candidate_bytes)
        return self.generate_structured(
            prompt,
            schema_cls,
            model=MODEL_VISION_QA,
            images=imgs,
            fast=True,
            thinking_level="LOW",
        )


gemini_service = GeminiService()
