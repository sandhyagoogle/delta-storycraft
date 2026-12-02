"""Stage 5 Native Film Assembler & Mock Clip Renderer powered by PyAV (embedded FFmpeg/libav, zero shell calls)."""

from __future__ import annotations

import array
import io
import logging
import math
import wave
from pathlib import Path
from typing import Any, Optional

import av
from PIL import Image, ImageDraw, ImageFont

from app.db import db
from app.services.prompt_compiler import extract_character_dialogue_lines
from app.services.storage import get_media_storage

logger = logging.getLogger("storycraft.assembler")

TARGET_FPS = 24
AUDIO_SAMPLE_RATE = 48000


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def build_srt_text(scenes: list[dict[str, Any]], crossfade_sec: float = 0.0) -> str:
    """Build standard .srt subtitle file synced to scene durations."""
    lines: list[str] = []
    cursor = 0.0
    cue_idx = 1
    for i, sc in enumerate(scenes):
        dur = float(sc.get("duration_sec") or 8)
        text = (sc.get("narration_text") or "").strip()
        if not text:
            dial_lines = extract_character_dialogue_lines(sc.get("action_prompt") or "")
            if dial_lines:
                text = " ".join(dial_lines)
        start_t = cursor
        end_t = max(start_t + 0.5, start_t + dur - 0.15)
        if text:
            lines.append(str(cue_idx))
            lines.append(f"{_format_srt_ts(start_t)} --> {_format_srt_ts(end_t)}")
            lines.append(text)
            lines.append("")
            cue_idx += 1
        step = dur - (crossfade_sec if i < len(scenes) - 1 else 0.0)
        cursor += max(0.5, step)
    return "\n".join(lines).strip() + "\n"


def _read_wav_mono_float(wav_path: Path, target_rate: int = AUDIO_SAMPLE_RATE) -> list[float]:
    """Read a WAV file (any standard PCM rate/channels) and linear-resample to mono float32 list."""
    if not wav_path.exists():
        return []
    try:
        with wave.open(str(wav_path), "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            src_rate = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
    except Exception:
        return []

    if sampwidth != 2 or not raw or src_rate <= 0:
        return []

    ints = array.array("h")
    ints.frombytes(raw)
    if n_channels > 1:
        mono = [
            sum(ints[i + ch] for ch in range(n_channels)) / (n_channels * 32768.0)
            for i in range(0, len(ints) - n_channels + 1, n_channels)
        ]
    else:
        mono = [v / 32768.0 for v in ints]

    if src_rate == target_rate or not mono:
        return mono

    ratio = src_rate / float(target_rate)
    out_len = max(1, int(round(len(mono) / ratio)))
    out: list[float] = []
    max_idx = len(mono) - 1
    for i in range(out_len):
        pos = i * ratio
        idx = int(pos)
        frac = pos - idx
        if idx >= max_idx:
            out.append(mono[max_idx])
        else:
            out.append(mono[idx] * (1.0 - frac) + mono[idx + 1] * frac)
    return out


def _extract_mp4_audio_mono_float(mp4_path: Path, target_rate: int = AUDIO_SAMPLE_RATE) -> list[float]:
    """Extract and resample existing audio stream from an MP4 clip into mono float samples."""
    if not mp4_path.exists():
        return []
    samples: list[float] = []
    try:
        with av.open(str(mp4_path)) as container:
            if not container.streams.audio:
                return []
            resampler = av.AudioResampler(format="s16", layout="mono", rate=target_rate)
            for frame in container.decode(audio=0):
                for rframe in resampler.resample(frame):
                    pcm = array.array("h")
                    pcm.frombytes(bytes(rframe.planes[0]))
                    samples.extend(v / 32768.0 for v in pcm)
            for rframe in resampler.resample(None):
                pcm = array.array("h")
                pcm.frombytes(bytes(rframe.planes[0]))
                samples.extend(v / 32768.0 for v in pcm)
    except Exception as exc:
        logger.warning("Could not decode ambient audio from %s: %s", mp4_path.name, exc)
    return samples


def _write_audio_samples_to_stream(
    container: av.container.OutputContainer,
    audio_stream: av.audio.stream.AudioStream,
    mono_samples: list[float],
) -> None:
    """Encode float mono samples as stereo 48kHz AAC frames into the output MP4."""
    frame_size = 1024
    resampler = av.AudioResampler(format="fltp", layout="stereo", rate=AUDIO_SAMPLE_RATE)
    pts = 0
    total = len(mono_samples)
    for start in range(0, total, frame_size):
        chunk = mono_samples[start : start + frame_size]
        if len(chunk) < frame_size:
            chunk = chunk + [0.0] * (frame_size - len(chunk))
        pcm = array.array("h", (int(max(-0.98, min(0.98, s)) * 32767) for s in chunk))
        in_frame = av.AudioFrame(format="s16", layout="mono", samples=frame_size)
        in_frame.sample_rate = AUDIO_SAMPLE_RATE
        in_frame.pts = pts
        in_frame.planes[0].update(pcm.tobytes())
        pts += frame_size
        for rframe in resampler.resample(in_frame):
            for packet in audio_stream.encode(rframe):
                container.mux(packet)
    for rframe in resampler.resample(None):
        for packet in audio_stream.encode(rframe):
            container.mux(packet)
    for packet in audio_stream.encode(None):
        container.mux(packet)


def render_mock_scene_mp4(
    still_png_bytes: bytes,
    duration_sec: int = 8,
    tts_wav_path: Optional[Path] = None,
    on_screen_text: str = "",
) -> tuple[bytes, str, str]:
    """Render a real, browser-playable H.264/AAC MP4 with gentle Ken Burns motion for mock mode."""
    base_img = Image.open(io.BytesIO(still_png_bytes)).convert("RGB")
    target_w, target_h = base_img.size
    # Keep mock preview crisp & fast to encode (640x360 or 360x640, even dimensions)
    if target_w >= target_h:
        out_w, out_h = 640, 360
    else:
        out_w, out_h = 360, 640

    # Pre-scale base image slightly larger so we can apply smooth 6% Ken Burns push-in
    overscan_w, overscan_h = int(out_w * 1.08), int(out_h * 1.08)
    base_large = base_img.resize((overscan_w, overscan_h), Image.Resampling.LANCZOS)

    total_frames = max(TARGET_FPS * 2, int(duration_sec) * TARGET_FPS)
    buf = io.BytesIO()
    with av.open(buf, mode="w", format="mp4", options={"movflags": "frag_keyframe+empty_moov"}) as out:
        vstream = out.add_stream("libx264", rate=TARGET_FPS)
        vstream.width = out_w
        vstream.height = out_h
        vstream.pix_fmt = "yuv420p"
        vstream.options = {"preset": "ultrafast", "crf": "26"}

        astream = out.add_stream("aac", rate=AUDIO_SAMPLE_RATE)
        astream.layout = "stereo"

        font = ImageFont.load_default(size=22)
        for idx in range(total_frames):
            t = idx / max(1, total_frames - 1)
            # Subtle smooth zoom-in crop
            scale = 1.0 + 0.06 * t
            crop_w = int(overscan_w / scale)
            crop_h = int(overscan_h / scale)
            left = (overscan_w - crop_w) // 2
            top = (overscan_h - crop_h) // 2
            frame_img = base_large.crop((left, top, left + crop_w, top + crop_h)).resize(
                (out_w, out_h), Image.Resampling.BILINEAR
            )
            if on_screen_text and 0.12 <= t <= 0.72:
                draw = ImageDraw.Draw(frame_img)
                draw.rounded_rectangle([24, 20, min(out_w - 24, 24 + len(on_screen_text) * 14 + 34), 60], radius=8, fill=(18, 22, 34))
                draw.text((38, 28), on_screen_text[:34], fill=(247, 236, 214), font=font)

            vf = av.VideoFrame.from_image(frame_img)
            vf.pts = idx
            for pkt in vstream.encode(vf):
                out.mux(pkt)

        for pkt in vstream.encode(None):
            out.mux(pkt)

        # Gentle subtle ambient pad (represents Omni Flash ambient bed before final TTS ducking)
        total_audio_samples = int(duration_sec * AUDIO_SAMPLE_RATE)
        ambient = [
            0.03 * math.sin(2.0 * math.pi * 146.83 * (i / AUDIO_SAMPLE_RATE))
            for i in range(total_audio_samples)
        ]
        # Note: Keep individual mock clip ambient clean (final assembler mixes TTS over ducked ambient!)
        # If tts_wav_path exists, add a quiet preview mix so individual scene playback also has audible narration.
        if tts_wav_path and tts_wav_path.exists():
            tts_samples = _read_wav_mono_float(tts_wav_path, AUDIO_SAMPLE_RATE)
            for i in range(min(total_audio_samples, len(tts_samples))):
                ambient[i] = max(-0.95, min(0.95, ambient[i] * 0.35 + tts_samples[i]))

        _write_audio_samples_to_stream(out, astream, ambient)

    return buf.getvalue(), "video/mp4", ".mp4"


def render_mock_temporal_style_mp4(
    temporal_prompt: str,
    *,
    aspect_ratio: str = "16:9",
    duration_sec: int = 4,
    version: int = 1,
    base_image_bytes: Optional[bytes] = None,
) -> tuple[bytes, str, str]:
    """Render a short browser-playable H.264 MP4 preview illustrating the chosen temporal/motion style."""
    out_w, out_h = (640, 360) if aspect_ratio == "16:9" else (360, 640)
    overscan_w, overscan_h = int(out_w * 1.18), int(out_h * 1.18)

    if base_image_bytes:
        try:
            base_img = Image.open(io.BytesIO(base_image_bytes)).convert("RGB")
        except Exception:
            base_img = Image.new("RGB", (overscan_w, overscan_h), (24, 34, 54))
    else:
        base_img = Image.new("RGB", (overscan_w, overscan_h), (22, 30, 48))
        bg_draw = ImageDraw.Draw(base_img)
        for x in range(0, overscan_w, 48):
            bg_draw.line([(x, 0), (x, overscan_h)], fill=(36, 48, 72), width=1)
        for y in range(0, overscan_h, 48):
            bg_draw.line([(0, y), (overscan_w, y)], fill=(36, 48, 72), width=1)
        cx, cy = overscan_w // 2, overscan_h // 2
        bg_draw.ellipse([cx - 90, cy - 90, cx + 90, cy + 90], outline=(232, 184, 102), width=4)

    base_large = base_img.resize((overscan_w, overscan_h), Image.Resampling.LANCZOS)

    low_prompt = (temporal_prompt or "").lower()
    if any(k in low_prompt for k in ("stop-motion", "stop motion", "12fps", "choppy", "stepped", "clay")):
        motion_mode = "stop_motion"
        mode_label = "STEPPED STOP-MOTION CADENCE"
    elif any(k in low_prompt for k in ("handheld", "energetic", "fast", "whip", "kinetic", "snappy")):
        motion_mode = "handheld"
        mode_label = "KINETIC HANDHELD MOTION"
    elif any(k in low_prompt for k in ("pan", "tracking", "glide", "sweep", "lateral")):
        motion_mode = "pan"
        mode_label = "SMOOTH LATERAL TRACKING"
    else:
        motion_mode = "dolly"
        mode_label = "SLOW CINEMATIC DOLLY"

    total_frames = max(TARGET_FPS * 3, min(TARGET_FPS * 6, int(duration_sec) * TARGET_FPS))
    buf = io.BytesIO()
    font_sm = ImageFont.load_default(size=14)
    font_md = ImageFont.load_default(size=18)

    with av.open(buf, mode="w", format="mp4", options={"movflags": "frag_keyframe+empty_moov"}) as out:
        vstream = out.add_stream("libx264", rate=TARGET_FPS)
        vstream.width = out_w
        vstream.height = out_h
        vstream.pix_fmt = "yuv420p"
        vstream.options = {"preset": "ultrafast", "crf": "25"}

        for idx in range(total_frames):
            # Quantize time for stop-motion feel so regenerated cadence is visually obvious
            eff_idx = (idx // 3) * 3 if motion_mode == "stop_motion" else idx
            t = eff_idx / max(1, total_frames - 1)

            if motion_mode == "handheld":
                scale = 1.04 + 0.08 * t
                dx = int(math.sin(t * math.pi * 6.0) * 18)
                dy = int(math.cos(t * math.pi * 5.0) * 10)
            elif motion_mode == "pan":
                scale = 1.06
                dx = int((t - 0.5) * 64)
                dy = 0
            elif motion_mode == "stop_motion":
                scale = 1.02 + 0.09 * t
                dx = int(math.sin(t * math.pi * 4.0) * 10)
                dy = int(math.cos(t * math.pi * 3.0) * 6)
            else:
                scale = 1.0 + 0.11 * t
                dx = 0
                dy = 0

            crop_w = int(overscan_w / scale)
            crop_h = int(overscan_h / scale)
            left = max(0, min(overscan_w - crop_w, (overscan_w - crop_w) // 2 + dx))
            top = max(0, min(overscan_h - crop_h, (overscan_h - crop_h) // 2 + dy))

            frame_img = base_large.crop((left, top, left + crop_w, top + crop_h)).resize(
                (out_w, out_h), Image.Resampling.BILINEAR
            )
            draw = ImageDraw.Draw(frame_img)
            # Subtle cinema motion indicator bar at bottom so pacing/cadence is immediately legible
            draw.rounded_rectangle([16, 14, min(out_w - 16, 330), 44], radius=8, fill=(13, 16, 23))
            draw.text((26, 21), f"TEMPORAL PREVIEW v{version} • {mode_label}"[:44], fill=(232, 184, 102), font=font_sm)

            bar_y = out_h - 44
            draw.rounded_rectangle([16, bar_y, out_w - 16, out_h - 14], radius=8, fill=(13, 16, 23))
            snippet = (temporal_prompt or "Smooth cinematic pacing").strip()[:54]
            draw.text((26, bar_y + 6), snippet, fill=(240, 238, 232), font=font_md)
            # Moving playhead dot illustrating temporal rhythm
            dot_x = int(26 + (out_w - 60) * t)
            draw.ellipse([dot_x - 4, bar_y - 6, dot_x + 4, bar_y + 2], fill=(62, 198, 178))

            vf = av.VideoFrame.from_image(frame_img)
            vf.pts = idx
            for pkt in vstream.encode(vf):
                out.mux(pkt)

        for pkt in vstream.encode(None):
            out.mux(pkt)

    return buf.getvalue(), "video/mp4", ".mp4"


def _decode_clip_frames(mp4_path: Path, out_w: int, out_h: int, target_count: int) -> list[Image.Image]:
    """Decode video frames from a scene MP4, scaling uniformly and matching target frame count."""
    frames: list[Image.Image] = []
    with av.open(str(mp4_path)) as container:
        if not container.streams.video:
            return []
        for frame in container.decode(video=0):
            img = frame.to_image().convert("RGB")
            if img.size != (out_w, out_h):
                img = img.resize((out_w, out_h), Image.Resampling.BILINEAR)
            frames.append(img)

    if not frames:
        return []
    if len(frames) == target_count:
        return frames
    # Resample frame indices smoothly to match exact scene duration
    resampled: list[Image.Image] = []
    src_len = len(frames)
    for i in range(target_count):
        src_idx = min(src_len - 1, int((i / max(1, target_count - 1)) * (src_len - 1)))
        resampled.append(frames[src_idx])
    return resampled


def assemble_project_film(
    project_id: str,
    *,
    ambient_duck_db: float = -14.0,
    crossfade_sec: float = 0.25,
    include_subtitles: bool = True,
) -> dict[str, Any]:
    """Concatenate rendered scene clips, mix locked TTS narration over ducked ambient audio, and export MP4 + SRT."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    scenes = [s for s in db.list_scenes(project_id) if s.get("video_media_id")]
    if not scenes:
        raise ValueError("No rendered scene videos found to assemble.")

    storage = get_media_storage()
    aspect = project.get("aspect_ratio") or "16:9"
    # Detect resolution from first clip (clamped to <= 1280x720 for responsive local stitching)
    first_media = db.get_media_file(scenes[0]["video_media_id"])
    if not first_media:
        raise ValueError("First scene media record not found.")
    out_w, out_h = (640, 360) if aspect == "16:9" else (360, 640)
    try:
        with storage.local_copy(first_media["stored_filename"]) as first_path:
            with av.open(str(first_path)) as c0:
                if c0.streams.video:
                    w0, h0 = c0.streams.video[0].width, c0.streams.video[0].height
                    if w0 and h0:
                        scale = min(1.0, 1280.0 / max(w0, h0))
                        out_w = max(2, int(w0 * scale) // 2 * 2)
                        out_h = max(2, int(h0 * scale) // 2 * 2)
    except Exception:
        pass

    duck_gain = 10.0 ** (ambient_duck_db / 20.0)
    xfade_frames = max(0, min(TARGET_FPS, int(round(crossfade_sec * TARGET_FPS))))
    xfade_samples = int(round((xfade_frames / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))

    # Stream-encode video frames scene-by-scene into H.264 (keeping only <= xfade_frames overlap in RAM
    # instead of holding thousands of decoded 720p RGB PIL images simultaneously!).
    out_buf = io.BytesIO()
    final_audio: list[float] = []
    tail_frames: list[Image.Image] = []
    encoded_frame_count = 0

    with av.open(out_buf, mode="w", format="mp4", options={"movflags": "frag_keyframe+empty_moov"}) as out:
        vstream = out.add_stream("libx264", rate=TARGET_FPS)
        vstream.width = out_w
        vstream.height = out_h
        vstream.pix_fmt = "yuv420p"
        vstream.options = {"preset": "veryfast", "crf": "22"}

        astream = out.add_stream("aac", rate=AUDIO_SAMPLE_RATE)
        astream.layout = "stereo"

        def _encode_video_frame(img: Image.Image) -> None:
            nonlocal encoded_frame_count
            vf = av.VideoFrame.from_image(img)
            vf.pts = encoded_frame_count
            encoded_frame_count += 1
            for pkt in vstream.encode(vf):
                out.mux(pkt)

        for s_idx, sc in enumerate(scenes):
            v_media = db.get_media_file(sc["video_media_id"])
            if not v_media:
                continue
            dur_sec = int(sc.get("duration_sec") or 8)
            target_frame_count = max(TARGET_FPS, dur_sec * TARGET_FPS)
            with storage.local_copy(v_media["stored_filename"]) as v_path:
                clip_frames = _decode_clip_frames(v_path, out_w, out_h, target_frame_count)
                if not clip_frames:
                    continue
                ambient = _extract_mp4_audio_mono_float(v_path, AUDIO_SAMPLE_RATE)

            # Hybrid Audio Architecture mix decision:
            # - If this clip was rendered natively by Omni WITH an embedded off-screen narrator overlay ("native_omni" mode),
            #   keep Omni's full-level native audio track without double-mixing external TTS over it.
            # - Otherwise (default "separate_tts" Hybrid Split), mix the locked Gemini 3.8 TTS narrator track over dynamically
            #   ducked Omni SFX/ambience — and NEVER hard-clip the narrator mid-word if TTS runs slightly past the clip!
            compiled_p = str(sc.get("compiled_prompt") or "")
            is_mock_clip = str(sc.get("omni_interaction_id") or "").startswith("mock_")
            has_native_omni_narration = (
                not is_mock_clip
                and bool(ambient)
                and "Off-screen narrator voiceover overlay" in compiled_p
            )
            has_native_char_dialogue = (
                not is_mock_clip
                and bool(ambient)
                and "Character voice references:" in compiled_p
            )

            tts: list[float] = []
            if not has_native_omni_narration and sc.get("tts_media_id"):
                t_media = db.get_media_file(sc["tts_media_id"])
                if t_media and storage.exists(t_media["stored_filename"]):
                    with storage.local_copy(t_media["stored_filename"]) as t_path:
                        tts = _read_wav_mono_float(t_path, AUDIO_SAMPLE_RATE)

            # Slight 0.25s lead-in before narrator speaks for cinematic breathing room
            tts_offset = int(0.25 * AUDIO_SAMPLE_RATE)
            clip_sample_count = int(round((len(clip_frames) / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))

            # Zero mid-word truncation safety net: if an already-rendered clip is slightly shorter than TTS,
            # hold the final breath frame cleanly (up to 4.5s) instead of chopping off the narrator mid-sentence.
            if tts:
                needed_samples = tts_offset + len(tts) + int(0.2 * AUDIO_SAMPLE_RATE)
                if needed_samples > clip_sample_count:
                    max_pad_frames = int(4.5 * TARGET_FPS)
                    extra_frames = min(
                        max_pad_frames,
                        math.ceil(((needed_samples - clip_sample_count) / float(AUDIO_SAMPLE_RATE)) * TARGET_FPS),
                    )
                    if extra_frames > 0 and clip_frames:
                        clip_frames.extend([clip_frames[-1]] * extra_frames)
                        clip_sample_count = int(round((len(clip_frames) / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))

            mixed: list[float] = [0.0] * clip_sample_count
            if tts:
                # Dynamic speech-gated ducking: duck Omni bed cleanly while narrator speaks, then smoothly return to full
                # level during quiet visual beats or on-screen character dialogue (prevents muting character voices!).
                chunk_len = AUDIO_SAMPLE_RATE // 20  # 50ms analysis blocks
                num_blocks = max(1, (clip_sample_count + chunk_len - 1) // chunk_len)
                block_gains = [1.0] * num_blocks
                rest_gain = 1.0 if has_native_char_dialogue else max(duck_gain, 0.72)
                for b in range(num_blocks):
                    s0 = b * chunk_len
                    t0 = s0 - tts_offset
                    t1 = min(len(tts), t0 + chunk_len)
                    if t1 > 0 and t0 < len(tts):
                        start_t = max(0, t0)
                        peak = 0.0
                        for j in range(start_t, t1, 8):
                            v = abs(tts[j])
                            if v > peak:
                                peak = v
                        block_gains[b] = duck_gain if peak > 0.012 else rest_gain
                    else:
                        block_gains[b] = rest_gain
                smoothed_gains = list(block_gains)
                for b in range(num_blocks):
                    lo = max(0, b - 1)
                    hi = min(num_blocks, b + 2)
                    smoothed_gains[b] = min(block_gains[lo:hi]) if block_gains[b] > duck_gain else block_gains[b]
                for i in range(clip_sample_count):
                    g = smoothed_gains[min(num_blocks - 1, i // chunk_len)]
                    amb_s = ambient[i] * g if i < len(ambient) else 0.0
                    t_i = i - tts_offset
                    tts_s = tts[t_i] if 0 <= t_i < len(tts) else 0.0
                    mixed[i] = max(-0.98, min(0.98, amb_s + tts_s))
            else:
                for i in range(clip_sample_count):
                    amb_s = ambient[i] if i < len(ambient) else 0.0
                    mixed[i] = max(-0.98, min(0.98, amb_s))

            # Stream-encode video with smooth crossfade overlap using only tail_frames
            if tail_frames and xfade_frames > 0 and len(clip_frames) > xfade_frames:
                blend_len = min(len(tail_frames), xfade_frames)
                for k in range(blend_len):
                    alpha = (k + 1) / float(blend_len + 1)
                    _encode_video_frame(Image.blend(tail_frames[k], clip_frames[k], alpha))
                body_frames = clip_frames[blend_len:]
                # Overlap-add audio crossfade
                overlap = min(xfade_samples, len(final_audio), len(mixed))
                for k in range(overlap):
                    alpha = (k + 1) / float(overlap + 1)
                    pos = len(final_audio) - overlap + k
                    final_audio[pos] = max(
                        -0.98, min(0.98, final_audio[pos] * (1.0 - alpha) + mixed[k] * alpha)
                    )
                final_audio.extend(mixed[overlap:])
            else:
                for tf in tail_frames:
                    _encode_video_frame(tf)
                body_frames = clip_frames
                final_audio.extend(mixed)

            tail_frames = []
            if xfade_frames > 0 and s_idx < len(scenes) - 1 and len(body_frames) > xfade_frames:
                for img in body_frames[:-xfade_frames]:
                    _encode_video_frame(img)
                tail_frames = list(body_frames[-xfade_frames:])
            else:
                for img in body_frames:
                    _encode_video_frame(img)
            # Release decoded PIL frames immediately before loading the next scene
            clip_frames.clear()
            body_frames = []

        for tf in tail_frames:
            _encode_video_frame(tf)
        tail_frames.clear()

        if encoded_frame_count == 0:
            raise ValueError("Failed to decode frames from rendered scene videos.")

        for pkt in vstream.encode(None):
            out.mux(pkt)

        _write_audio_samples_to_stream(out, astream, final_audio)

    mp4_bytes = out_buf.getvalue()
    stored_mp4 = storage.put_bytes(mp4_bytes, ".mp4", mime_type="video/mp4")
    mp4_media = db.create_media_file(project_id, stored_mp4, "video/mp4", len(mp4_bytes))

    srt_media_id = None
    if include_subtitles:
        srt_text = build_srt_text(scenes, crossfade_sec=crossfade_sec)
        srt_bytes = srt_text.encode("utf-8")
        stored_srt = storage.put_bytes(srt_bytes, ".srt", mime_type="text/plain; charset=utf-8")
        srt_media = db.create_media_file(project_id, stored_srt, "text/plain; charset=utf-8", len(srt_bytes))
        srt_media_id = srt_media["id"]

    db.update_project_fields(
        project_id,
        final_video_media_id=mp4_media["id"],
        final_srt_media_id=srt_media_id,
        status="assembled",
    )

    total_duration = round(encoded_frame_count / float(TARGET_FPS), 1)
    return {
        "final_video_media_id": mp4_media["id"],
        "final_srt_media_id": srt_media_id,
        "scene_count": len(scenes),
        "total_duration_sec": total_duration,
        "message": f"Assembled {len(scenes)}-scene film ({total_duration}s MP4 + SRT)",
    }
