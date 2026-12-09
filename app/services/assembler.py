"""Stage 5 Native Film Assembler & Mock Clip Renderer powered by PyAV (embedded FFmpeg/libav, zero shell calls)."""

from __future__ import annotations

import array
import gc
import io
import json
import logging
import math
import os
import re
import struct
import tempfile
import wave
import zipfile
from pathlib import Path
from typing import Any, Callable, Iterator, Optional, Sequence, Union

import av
from PIL import Image, ImageDraw, ImageFont

from app.db import db
from app.services.prompt_compiler import (
    extract_character_dialogue_lines,
    resolve_scene_audio_mode,
    strip_vocal_markup_tags,
)
from app.services.smart_stitch import (
    ShotSignalProfile,
    SmartStitchShotEdit,
    _synthesize_pingpong_bed,
    analyze_shot_signal,
    extract_room_tone_donor_stereo,
    mix_j_cut_prelap_into_timeline,
    mix_l_cut_postlap_into_incoming,
    overlap_append_stereo_bus_equal_power,
    patch_dead_audio_head_stereo,
    patch_dead_audio_tail_stereo,
    plan_smart_stitch_edl,
    stitch_report_matches_scenes,
)
from app.services.storage import get_media_storage

logger = logging.getLogger("storycraft.assembler")

TARGET_FPS = 24
AUDIO_SAMPLE_RATE = 48000
MASTER_AUDIO_BITRATE = 256000  # 256 kbps True Stereo 48 kHz AAC cinema master
FloatSamples = Union[array.array, list[float]]
StereoSamples = tuple[FloatSamples, FloatSamples]


def _empty_f32() -> array.array:
    """Create an empty compact float32 audio buffer (4 bytes/sample vs 32 bytes for Python list[float])."""
    return array.array("f")


def _zeros_f32(n: int) -> array.array:
    """Allocate `n` zeroed float32 samples in contiguous C memory."""
    if n <= 0:
        return array.array("f")
    return array.array("f", [0.0]) * n


def _clone_f32(samples: Sequence[float]) -> array.array:
    """Copy any float sequence into a compact float32 array."""
    return array.array("f", samples)


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def build_srt_text(
    scenes: list[dict[str, Any]],
    crossfade_sec: float = 0.0,
    scene_timings: Optional[list[tuple[float, float]]] = None,
) -> str:
    """Build standard .srt subtitle file synced to actual assembled scene timings (skipping pure music/ambient scenes)."""
    lines: list[str] = []
    cursor = 0.0
    cue_idx = 1
    use_explicit = bool(scene_timings and len(scene_timings) == len(scenes))
    for i, sc in enumerate(scenes):
        if use_explicit and scene_timings is not None:
            start_t, dur = scene_timings[i]
        else:
            dur = float(sc.get("duration_sec") or 8)
            start_t = cursor
        eff_mode = resolve_scene_audio_mode(sc)
        text = ""
        if eff_mode == "narration":
            text = strip_vocal_markup_tags((sc.get("narration_text") or "").strip())
        elif eff_mode == "dialogue":
            dial_lines = extract_character_dialogue_lines(sc.get("action_prompt") or "")
            if dial_lines:
                text = strip_vocal_markup_tags(" ".join(dial_lines))
        end_t = max(start_t + 0.5, start_t + dur - 0.15)
        if text:
            lines.append(str(cue_idx))
            lines.append(f"{_format_srt_ts(start_t)} --> {_format_srt_ts(end_t)}")
            lines.append(text)
            lines.append("")
            cue_idx += 1
        if not use_explicit:
            step = dur - (crossfade_sec if i < len(scenes) - 1 else 0.0)
            cursor += max(0.5, step)
    return "\n".join(lines).strip() + "\n"


def _read_wav_mono_float(wav_path: Path, target_rate: int = AUDIO_SAMPLE_RATE) -> array.array:
    """Read a WAV file (any standard PCM rate/channels) and linear-resample to mono float32 array."""
    if not wav_path.exists():
        return _empty_f32()
    try:
        with wave.open(str(wav_path), "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            src_rate = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
    except Exception:
        return _empty_f32()

    if sampwidth != 2 or not raw or src_rate <= 0:
        return _empty_f32()

    ints = array.array("h")
    ints.frombytes(raw)
    if n_channels > 1:
        mono = array.array(
            "f",
            (
                sum(ints[i + ch] for ch in range(n_channels)) / (n_channels * 32768.0)
                for i in range(0, len(ints) - n_channels + 1, n_channels)
            ),
        )
    else:
        mono = array.array("f", (v / 32768.0 for v in ints))

    if src_rate == target_rate or not mono:
        return mono

    return _resample_linear_float(mono, src_rate, target_rate)


def _extract_s16_plane_bytes(rframe: av.AudioFrame, channels: int) -> bytes:
    """Return strictly the valid PCM sample bytes from a PyAV s16 AudioFrame, stripping FFmpeg SIMD line-size padding."""
    valid_bytes = max(0, int(rframe.samples)) * channels * 2
    if valid_bytes <= 0:
        return b""
    return bytes(rframe.planes[0])[:valid_bytes]


def _extract_mp4_audio_mono_float(mp4_path: Path, target_rate: int = AUDIO_SAMPLE_RATE) -> array.array:
    """Extract and resample existing audio stream from an MP4 clip into compact mono float32 samples."""
    if not mp4_path.exists():
        return _empty_f32()
    samples = _empty_f32()
    try:
        with av.open(str(mp4_path)) as container:
            if not container.streams.audio:
                return _empty_f32()
            resampler = av.AudioResampler(format="s16", layout="mono", rate=target_rate)
            for frame in container.decode(audio=0):
                for rframe in resampler.resample(frame):
                    raw = _extract_s16_plane_bytes(rframe, 1)
                    if not raw:
                        continue
                    pcm = array.array("h")
                    pcm.frombytes(raw)
                    samples.extend(v / 32768.0 for v in pcm)
            for rframe in resampler.resample(None):
                raw = _extract_s16_plane_bytes(rframe, 1)
                if not raw:
                    continue
                pcm = array.array("h")
                pcm.frombytes(raw)
                samples.extend(v / 32768.0 for v in pcm)
    except Exception as exc:
        logger.warning("Could not decode ambient audio from %s: %s", mp4_path.name, exc)
    return samples


def _read_audio_file_mono_float(audio_path: Path, target_rate: int = AUDIO_SAMPLE_RATE) -> array.array:
    """Decode any supported audio container (MP3, WAV, M4A, OGG, FLAC, AAC) via PyAV into 48 kHz mono float32 samples."""
    if not audio_path.exists():
        return _empty_f32()
    samples = _empty_f32()
    try:
        with av.open(str(audio_path)) as container:
            if not container.streams.audio:
                return _read_wav_mono_float(audio_path, target_rate)
            resampler = av.AudioResampler(format="s16", layout="mono", rate=target_rate)
            for frame in container.decode(audio=0):
                for rframe in resampler.resample(frame):
                    raw = _extract_s16_plane_bytes(rframe, 1)
                    if not raw:
                        continue
                    pcm = array.array("h")
                    pcm.frombytes(raw)
                    samples.extend(v / 32768.0 for v in pcm)
            for rframe in resampler.resample(None):
                raw = _extract_s16_plane_bytes(rframe, 1)
                if not raw:
                    continue
                pcm = array.array("h")
                pcm.frombytes(raw)
                samples.extend(v / 32768.0 for v in pcm)
        if samples:
            return samples
    except Exception as exc:
        logger.warning("PyAV audio decode failed for %s (%s); falling back to WAV reader.", audio_path.name, exc)
    return _read_wav_mono_float(audio_path, target_rate)


def _resample_linear_float(samples: FloatSamples, src_rate: int, target_rate: int) -> array.array:
    if src_rate == target_rate or not samples or src_rate <= 0:
        return samples if isinstance(samples, array.array) and samples.typecode == "f" else _clone_f32(samples)
    ratio = src_rate / float(target_rate)
    out_len = max(1, int(round(len(samples) / ratio)))
    out = _zeros_f32(out_len)
    max_idx = len(samples) - 1
    for i in range(out_len):
        pos = i * ratio
        idx = int(pos)
        frac = pos - idx
        if idx >= max_idx:
            out[i] = samples[max_idx]
        else:
            out[i] = samples[idx] * (1.0 - frac) + samples[idx + 1] * frac
    return out


def _read_wav_stereo_float(wav_path: Path, target_rate: int = AUDIO_SAMPLE_RATE) -> StereoSamples:
    """Read a 16-bit PCM WAV file preserving true Left/Right stereo separation (duplicating mono to dual-channel)."""
    if not wav_path.exists():
        return _empty_f32(), _empty_f32()
    try:
        with wave.open(str(wav_path), "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            src_rate = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
    except Exception:
        return _empty_f32(), _empty_f32()

    if sampwidth != 2 or not raw or src_rate <= 0:
        return _empty_f32(), _empty_f32()

    ints = array.array("h")
    ints.frombytes(raw)
    if n_channels >= 2:
        left = array.array("f", (v / 32768.0 for v in ints[0::n_channels]))
        right = array.array("f", (v / 32768.0 for v in ints[1::n_channels]))
        left = _resample_linear_float(left, src_rate, target_rate)
        right = _resample_linear_float(right, src_rate, target_rate)
        return left, right

    mono = _resample_linear_float(array.array("f", (v / 32768.0 for v in ints)), src_rate, target_rate)
    return mono, _clone_f32(mono)


def _decode_audio_stereo_float(audio_path: Path, target_rate: int = AUDIO_SAMPLE_RATE) -> StereoSamples:
    """Decode any audio/video container (MP4, MP3, WAV, M4A, OGG, FLAC, AAC) into compact True Stereo 48 kHz float32 arrays."""
    if not audio_path.exists():
        return _empty_f32(), _empty_f32()
    left = _empty_f32()
    right = _empty_f32()
    try:
        with av.open(str(audio_path)) as container:
            if not container.streams.audio:
                return _read_wav_stereo_float(audio_path, target_rate)
            resampler = av.AudioResampler(format="s16", layout="stereo", rate=target_rate)
            for frame in container.decode(audio=0):
                for rframe in resampler.resample(frame):
                    raw = _extract_s16_plane_bytes(rframe, 2)
                    if not raw:
                        continue
                    pcm = array.array("h")
                    pcm.frombytes(raw)
                    left.extend(v / 32768.0 for v in pcm[0::2])
                    right.extend(v / 32768.0 for v in pcm[1::2])
            for rframe in resampler.resample(None):
                raw = _extract_s16_plane_bytes(rframe, 2)
                if not raw:
                    continue
                pcm = array.array("h")
                pcm.frombytes(raw)
                left.extend(v / 32768.0 for v in pcm[0::2])
                right.extend(v / 32768.0 for v in pcm[1::2])
        if left:
            return left, right
    except Exception as exc:
        logger.warning("PyAV stereo decode failed for %s (%s); falling back to WAV reader.", audio_path.name, exc)
    return _read_wav_stereo_float(audio_path, target_rate)


def _calibrate_loudness_mono(
    samples: FloatSamples,
    *,
    target_rms: float = 0.17,
    min_gain: float = 0.60,
    max_gain: float = 2.00,
    noise_floor: float = 0.008,
) -> array.array:
    """Gently calibrate active RMS loudness of a mono voice track while protecting transient headroom."""
    if not samples:
        return samples if isinstance(samples, array.array) and samples.typecode == "f" else _empty_f32()
    sq_sum = 0.0
    active_n = 0
    peak = 0.0
    for i in range(0, len(samples), 8):
        v = abs(samples[i])
        if v > peak:
            peak = v
        if v >= noise_floor:
            sq_sum += v * v
            active_n += 1
    if active_n < 120 or peak <= 1e-4:
        return samples if isinstance(samples, array.array) and samples.typecode == "f" else _clone_f32(samples)
    rms = math.sqrt(sq_sum / active_n)
    if rms <= 1e-4:
        return samples if isinstance(samples, array.array) and samples.typecode == "f" else _clone_f32(samples)
    gain = max(min_gain, min(max_gain, target_rms / rms))
    if peak * gain > 0.92:
        gain = 0.92 / peak
    if 0.94 <= gain <= 1.06:
        return samples if isinstance(samples, array.array) and samples.typecode == "f" else _clone_f32(samples)
    return array.array("f", (s * gain for s in samples))


def _calibrate_loudness_stereo(
    stereo: StereoSamples,
    *,
    target_rms: float = 0.145,
    min_gain: float = 0.45,
    max_gain: float = 1.85,
    noise_floor: float = 0.006,
) -> StereoSamples:
    """Calibrate active stereo RMS loudness uniformly across L & R (preserving exact stereo image & headroom)."""
    left, right = stereo
    n = min(len(left), len(right))
    if n == 0:
        return left, right
    sq_sum = 0.0
    active_n = 0
    peak = 0.0
    for i in range(0, n, 8):
        al = abs(left[i])
        ar = abs(right[i])
        m = al if al >= ar else ar
        if m > peak:
            peak = m
        if m >= noise_floor:
            sq_sum += 0.5 * (al * al + ar * ar)
            active_n += 1
    if active_n < 120 or peak <= 1e-4:
        return left, right
    rms = math.sqrt(sq_sum / active_n)
    if rms <= 1e-4:
        return left, right
    gain = max(min_gain, min(max_gain, target_rms / rms))
    if peak * gain > 0.92:
        gain = 0.92 / peak
    if 0.94 <= gain <= 1.06:
        return left, right
    return array.array("f", (s * gain for s in left)), array.array("f", (s * gain for s in right))


def _slice_looped_music_stereo(
    stereo: StereoSamples,
    start_idx: int,
    length: int,
    loop_xfade_samples: int = AUDIO_SAMPLE_RATE // 2,
) -> StereoSamples:
    """Slice `length` stereo samples from a music track starting at `start_idx`, looping seamlessly on both channels."""
    left, right = stereo
    if not left or length <= 0:
        zeros = _zeros_f32(max(0, length))
        return zeros, _clone_f32(zeros)
    return (
        _slice_looped_music(left, start_idx, length, loop_xfade_samples=loop_xfade_samples),
        _slice_looped_music(right, start_idx, length, loop_xfade_samples=loop_xfade_samples),
    )


def _slice_looped_music(
    samples: FloatSamples,
    start_idx: int,
    length: int,
    loop_xfade_samples: int = AUDIO_SAMPLE_RATE // 2,
) -> array.array:
    """Slice `length` samples from a music track starting at `start_idx`, looping seamlessly with crossfades if needed."""
    if not samples or length <= 0:
        return _zeros_f32(max(0, length))
    n = len(samples)
    if start_idx >= 0 and start_idx + length <= n:
        sliced = samples[start_idx : start_idx + length]
        return sliced if isinstance(sliced, array.array) and sliced.typecode == "f" else _clone_f32(sliced)

    xfade = min(loop_xfade_samples, n // 4)
    eff_len = max(1, n - xfade) if xfade > 0 else n
    out = _zeros_f32(length)
    for i in range(length):
        abs_pos = max(0, start_idx) + i
        pos = abs_pos % eff_len
        if xfade > 0 and abs_pos >= eff_len and pos < xfade:
            alpha = pos / float(xfade)
            tail_idx = eff_len + pos
            tail_v = samples[tail_idx] if tail_idx < n else 0.0
            out[i] = tail_v * (1.0 - alpha) + samples[pos] * alpha
        else:
            out[i] = samples[pos]
    return out


def _compute_smooth_speech_duck_gains(
    speech_samples: list[float],
    total_len: int,
    *,
    speech_samples_r: Optional[list[float]] = None,
    speech_offset: int = 0,
    speech_threshold: float = 0.014,
    duck_gain: float = 0.14,
    rest_gain: float = 0.36,
    block_samples: int = AUDIO_SAMPLE_RATE // 20,  # 50 ms
    lookahead_blocks: int = 3,  # 150 ms
    hold_blocks: int = 7,  # 350 ms
) -> list[float]:
    """Build a smooth per-block ducking envelope (no abrupt pumping) triggered by speech activity."""
    num_blocks = max(1, (total_len + block_samples - 1) // block_samples)
    if not speech_samples and not speech_samples_r:
        return [rest_gain] * num_blocks

    active = [False] * num_blocks
    n_speech = len(speech_samples)
    n_speech_r = len(speech_samples_r) if speech_samples_r else 0
    max_speech_n = max(n_speech, n_speech_r)
    for b in range(num_blocks):
        s0 = b * block_samples - speech_offset
        s1 = min(max_speech_n, s0 + block_samples)
        if s1 > 0 and s0 < max_speech_n:
            start_j = max(0, s0)
            peak = 0.0
            for j in range(start_j, s1, 8):
                v = abs(speech_samples[j]) if j < n_speech else 0.0
                if speech_samples_r is not None and j < n_speech_r:
                    vr = abs(speech_samples_r[j])
                    if vr > v:
                        v = vr
                if v > peak:
                    peak = v
            if peak > speech_threshold:
                active[b] = True

    # Expand speech regions slightly ahead (lookahead) and after (hold) so words stay crystal clear
    expanded = list(active)
    for b in range(num_blocks):
        if active[b]:
            lo = max(0, b - lookahead_blocks)
            hi = min(num_blocks, b + hold_blocks + 1)
            for k in range(lo, hi):
                expanded[k] = True

    # Smooth exponential attack (fast ~250ms) and release (musical ~600ms)
    gains = [rest_gain] * num_blocks
    cur = duck_gain if expanded[0] else rest_gain
    for b in range(num_blocks):
        target = duck_gain if expanded[b] else rest_gain
        if target < cur:
            cur = cur + (target - cur) * 0.42
        else:
            cur = cur + (target - cur) * 0.16
        gains[b] = cur
    return gains


def _soft_limit(sample: float) -> float:
    """Transparent soft-knee peak limiter (linear up to 0.88, smoothly saturating toward 0.98)."""
    a = abs(sample)
    if a <= 0.88:
        return sample
    excess = (a - 0.88) / 0.10
    limited = 0.88 + 0.10 * math.tanh(excess)
    return limited if sample >= 0.0 else -limited


def _encode_mono_float_to_wav_bytes(samples: list[float], sample_rate: int = AUDIO_SAMPLE_RATE) -> bytes:
    """Encode a 48 kHz mono float timeline into standard 16-bit PCM WAV bytes for NLE stem export."""
    pcm = array.array("h", (int(max(-0.98, min(0.98, _soft_limit(s))) * 32767) for s in samples))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def _overlap_append_bus(timeline: list[float], incoming: list[float], overlap: int) -> None:
    """Append `incoming` samples onto `timeline` with a linear overlap-add crossfade."""
    if overlap > 0 and timeline and incoming:
        ov = min(overlap, len(timeline), len(incoming))
        base = len(timeline) - ov
        for k in range(ov):
            alpha = (k + 1) / float(ov + 1)
            timeline[base + k] = timeline[base + k] * (1.0 - alpha) + incoming[k] * alpha
        timeline.extend(incoming[ov:])
    else:
        timeline.extend(incoming)


def _apply_music_outro_fade(bus3: list[float], fade_sec: float = 1.2) -> None:
    """Apply a smooth musical fade-out at the end of Bus 3 so the film resolves gracefully."""
    if not bus3 or len(bus3) < int(2.5 * AUDIO_SAMPLE_RATE):
        return
    fade_samples = min(int(fade_sec * AUDIO_SAMPLE_RATE), len(bus3) // 3)
    if fade_samples <= 0:
        return
    start = len(bus3) - fade_samples
    for i in range(fade_samples):
        t = 1.0 - (i / float(fade_samples))
        bus3[start + i] *= t * t  # smooth cosine-like quadratic tail


def _mix_scene_three_buses(
    sc: dict[str, Any],
    *,
    clip_sample_count: int,
    ambient: list[float],
    tts: list[float],
    tts_offset: int,
    has_native_omni_narration: bool,
    has_native_char_dialogue: bool,
    film_score_samples: list[float],
    scene_cue_samples: list[float],
    timeline_sample_cursor: int,
    ambient_duck_db: float,
    music_gain_db: float,
    music_duck_db: float,
) -> tuple[list[float], list[float], list[float], str, str]:
    """Mix one scene into 3 aligned buses: Bus 1 (Dialogue/Foley), Bus 2 (Narrator TTS), Bus 3 (Lyria Music)."""
    eff_mode = resolve_scene_audio_mode(sc, has_char_dialogue=has_native_char_dialogue)
    video_trim_db = float(sc.get("video_audio_gain_db") or 0.0)
    video_trim_gain = 10.0 ** (video_trim_db / 20.0)
    ambient_duck_gain = 10.0 ** (ambient_duck_db / 20.0)

    # Resolve Bus 3 source for this scene
    req_music_source = str(sc.get("music_source") or "film_score").strip().lower()
    active_music_source = "none"
    raw_music: list[float] = []

    if eff_mode != "ambient_only" and req_music_source != "none":
        if req_music_source == "scene_cue" and scene_cue_samples:
            offset_sec = sc.get("music_offset_sec")
            start_idx = (
                int(float(offset_sec) * AUDIO_SAMPLE_RATE)
                if offset_sec is not None and float(offset_sec) >= 0.0
                else 0
            )
            raw_music = _slice_looped_music(scene_cue_samples, start_idx, clip_sample_count)
            # Gentle 0.35s fade-in / fade-out edges on standalone scene cues
            edge = min(int(0.35 * AUDIO_SAMPLE_RATE), clip_sample_count // 4)
            for k in range(edge):
                a = k / float(max(1, edge))
                raw_music[k] *= a
                raw_music[clip_sample_count - 1 - k] *= a
            active_music_source = "scene_cue"
        elif film_score_samples:
            offset_sec = sc.get("music_offset_sec")
            # SQLite stores -1.0 as the "Auto" sentinel; ONLY explicit >= 0.0 offsets override continuous timeline_sample_cursor.
            start_idx = (
                int(float(offset_sec) * AUDIO_SAMPLE_RATE)
                if offset_sec is not None and float(offset_sec) >= 0.0
                else timeline_sample_cursor
            )
            raw_music = _slice_looped_music(film_score_samples, start_idx, clip_sample_count)
            active_music_source = "film_score"

    # --- Bus 1 (Video Dialogue & Foley) + Bus 2 (Narrator TTS) ---
    block_len = AUDIO_SAMPLE_RATE // 20  # 50 ms
    bus1 = _zeros_f32(clip_sample_count)
    bus2 = _zeros_f32(clip_sample_count)

    use_tts = bool(tts) and eff_mode == "narration" and not has_native_omni_narration
    if use_tts:
        rest_amb = 1.0 if has_native_char_dialogue else max(ambient_duck_gain, 0.72)
        b1_gains = _compute_smooth_speech_duck_gains(
            tts,
            clip_sample_count,
            speech_offset=tts_offset,
            speech_threshold=0.012,
            duck_gain=ambient_duck_gain,
            rest_gain=rest_amb,
            block_samples=block_len,
            lookahead_blocks=2,
            hold_blocks=4,
        )
        n_b1_blocks = len(b1_gains)
        n_amb = len(ambient)
        n_tts = len(tts)
        for i in range(clip_sample_count):
            b_idx = i // block_len
            if b_idx >= n_b1_blocks - 1:
                g = b1_gains[-1]
            else:
                frac = (i - b_idx * block_len) / float(block_len)
                g = b1_gains[b_idx] * (1.0 - frac) + b1_gains[b_idx + 1] * frac
            bus1[i] = (ambient[i] * g * video_trim_gain) if i < n_amb else 0.0
            t_i = i - tts_offset
            bus2[i] = tts[t_i] if 0 <= t_i < n_tts else 0.0
    else:
        # In Music + Action mode with active Lyria music, gently tuck raw video foley (-5 dB) under foreground score
        foley_balance = (10.0 ** (-5.0 / 20.0)) if (eff_mode == "music_action" and raw_music) else 1.0
        eff_b1_gain = video_trim_gain * foley_balance
        n_amb = len(ambient)
        for i in range(min(clip_sample_count, n_amb)):
            bus1[i] = ambient[i] * eff_b1_gain

    # --- Bus 3 (Lyria Music Score / Cue) with Musical Speech-Gated Ducking ---
    bus3 = _zeros_f32(clip_sample_count)
    if raw_music:
        scene_music_trim_db = float(sc.get("music_gain_db") or 0.0)
        base_music_gain = 10.0 ** ((music_gain_db + scene_music_trim_db) / 20.0)
        duck_ratio = 10.0 ** (music_duck_db / 20.0)
        bed_ratio = max(duck_ratio, 10.0 ** (-9.0 / 20.0))

        if eff_mode == "music_action":
            # Music + Action: full foreground musical swell!
            for i in range(clip_sample_count):
                bus3[i] = raw_music[i] * base_music_gain
        elif eff_mode == "narration" and (use_tts or has_native_omni_narration):
            speech_src = tts if use_tts else ambient
            speech_off = tts_offset if use_tts else 0
            thresh = 0.012 if use_tts else 0.022
            m_gains = _compute_smooth_speech_duck_gains(
                speech_src,
                clip_sample_count,
                speech_offset=speech_off,
                speech_threshold=thresh,
                duck_gain=duck_ratio,
                rest_gain=bed_ratio,
                block_samples=block_len,
            )
            n_m_blocks = len(m_gains)
            for i in range(clip_sample_count):
                b_idx = i // block_len
                if b_idx >= n_m_blocks - 1:
                    g = m_gains[-1]
                else:
                    frac = (i - b_idx * block_len) / float(block_len)
                    g = m_gains[b_idx] * (1.0 - frac) + m_gains[b_idx + 1] * frac
                bus3[i] = raw_music[i] * g * base_music_gain
        elif eff_mode == "dialogue" and ambient:
            m_gains = _compute_smooth_speech_duck_gains(
                ambient,
                clip_sample_count,
                speech_offset=0,
                speech_threshold=0.022,
                duck_gain=duck_ratio,
                rest_gain=bed_ratio,
                block_samples=block_len,
            )
            n_m_blocks = len(m_gains)
            for i in range(clip_sample_count):
                b_idx = i // block_len
                if b_idx >= n_m_blocks - 1:
                    g = m_gains[-1]
                else:
                    frac = (i - b_idx * block_len) / float(block_len)
                    g = m_gains[b_idx] * (1.0 - frac) + m_gains[b_idx + 1] * frac
                bus3[i] = raw_music[i] * g * base_music_gain
        else:
            fallback_gain = bed_ratio * base_music_gain
            for i in range(clip_sample_count):
                bus3[i] = raw_music[i] * fallback_gain

    return bus1, bus2, bus3, eff_mode, active_music_source


def _write_audio_samples_to_stream(
    container: av.container.OutputContainer,
    audio_stream: av.audio.stream.AudioStream,
    mono_samples: FloatSamples,
) -> None:
    """Encode float mono samples as stereo 48kHz AAC frames into the output MP4."""
    frame_size = 1024
    resampler = av.AudioResampler(format="fltp", layout="stereo", rate=AUDIO_SAMPLE_RATE)
    pts = 0
    total = len(mono_samples)
    for start in range(0, total, frame_size):
        chunk = list(mono_samples[start : start + frame_size])
        if len(chunk) < frame_size:
            chunk.extend([0.0] * (frame_size - len(chunk)))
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


def _encode_stereo_float_to_wav_bytes(
    stereo: StereoSamples,
    sample_rate: int = AUDIO_SAMPLE_RATE,
) -> bytes:
    """Encode a True Stereo 48 kHz float timeline into standard 2-channel 16-bit PCM WAV bytes for NLE stem export."""
    left, right = stereo
    n = max(len(left), len(right))
    pcm = array.array("h", [0]) * (n * 2)
    if n > 0:
        pcm_l = array.array("h", (int(max(-0.98, min(0.98, _soft_limit(s))) * 32767) for s in left))
        if len(pcm_l) < n:
            pcm_l.extend([0] * (n - len(pcm_l)))
        pcm_r = array.array("h", (int(max(-0.98, min(0.98, _soft_limit(s))) * 32767) for s in right))
        if len(pcm_r) < n:
            pcm_r.extend([0] * (n - len(pcm_r)))
        pcm[0::2] = pcm_l
        pcm[1::2] = pcm_r
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def _overlap_append_stereo_bus(timeline: StereoSamples, incoming: StereoSamples, overlap: int) -> None:
    """Append `incoming` True Stereo samples onto `timeline` with a linear overlap-add crossfade on both L & R."""
    _overlap_append_bus(timeline[0], incoming[0], overlap)
    _overlap_append_bus(timeline[1], incoming[1], overlap)


def _apply_stereo_music_outro_fade(bus3: StereoSamples, fade_sec: float = 1.2) -> None:
    """Apply a smooth musical fade-out identically to Left and Right channels of Bus 3."""
    _apply_music_outro_fade(bus3[0], fade_sec=fade_sec)
    _apply_music_outro_fade(bus3[1], fade_sec=fade_sec)


def _mix_scene_three_buses_stereo(
    sc: dict[str, Any],
    *,
    clip_sample_count: int,
    ambient_stereo: StereoSamples,
    tts: list[float],
    tts_offset: int,
    has_native_omni_narration: bool,
    has_native_char_dialogue: bool,
    film_score_stereo: StereoSamples,
    scene_cue_stereo: StereoSamples,
    timeline_sample_cursor: int,
    ambient_duck_db: float,
    music_gain_db: float,
    music_duck_db: float,
) -> tuple[StereoSamples, StereoSamples, StereoSamples, str, str]:
    """Mix one scene into 3 aligned True Stereo 48 kHz buses: Bus 1 (Dialogue/Foley), Bus 2 (Center Narrator), Bus 3 (Lyria Music)."""
    eff_mode = resolve_scene_audio_mode(sc, has_char_dialogue=has_native_char_dialogue)
    video_trim_db = float(sc.get("video_audio_gain_db") or 0.0)
    video_trim_gain = 10.0 ** (video_trim_db / 20.0)
    ambient_duck_gain = 10.0 ** (ambient_duck_db / 20.0)

    amb_l, amb_r = ambient_stereo
    has_ambient = bool(amb_l)

    # Resolve Bus 3 True Stereo source for this scene
    req_music_source = str(sc.get("music_source") or "film_score").strip().lower()
    active_music_source = "none"
    raw_music_l: list[float] = []
    raw_music_r: list[float] = []

    if eff_mode != "ambient_only" and req_music_source != "none":
        if req_music_source == "scene_cue" and scene_cue_stereo[0]:
            offset_sec = sc.get("music_offset_sec")
            start_idx = (
                int(float(offset_sec) * AUDIO_SAMPLE_RATE)
                if offset_sec is not None and float(offset_sec) >= 0.0
                else 0
            )
            raw_music_l, raw_music_r = _slice_looped_music_stereo(scene_cue_stereo, start_idx, clip_sample_count)
            edge = min(int(0.35 * AUDIO_SAMPLE_RATE), clip_sample_count // 4)
            for k in range(edge):
                a = k / float(max(1, edge))
                raw_music_l[k] *= a
                raw_music_r[k] *= a
                raw_music_l[clip_sample_count - 1 - k] *= a
                raw_music_r[clip_sample_count - 1 - k] *= a
            active_music_source = "scene_cue"
        elif film_score_stereo[0]:
            offset_sec = sc.get("music_offset_sec")
            # SQLite stores -1.0 as the "Auto" sentinel; ONLY explicit >= 0.0 offsets override continuous timeline_sample_cursor.
            start_idx = (
                int(float(offset_sec) * AUDIO_SAMPLE_RATE)
                if offset_sec is not None and float(offset_sec) >= 0.0
                else timeline_sample_cursor
            )
            raw_music_l, raw_music_r = _slice_looped_music_stereo(film_score_stereo, start_idx, clip_sample_count)
            active_music_source = "film_score"

    # --- Bus 1 (True Stereo Video Dialogue & Spatial Foley) + Bus 2 (Center-Channel Studio Narrator) ---
    block_len = AUDIO_SAMPLE_RATE // 20  # 50 ms
    b1_l = _zeros_f32(clip_sample_count)
    b1_r = _zeros_f32(clip_sample_count)
    b2_mono = _zeros_f32(clip_sample_count)

    use_tts = bool(tts) and eff_mode == "narration" and not has_native_omni_narration
    if use_tts:
        rest_amb = 1.0 if has_native_char_dialogue else max(ambient_duck_gain, 0.72)
        b1_gains = _compute_smooth_speech_duck_gains(
            tts,
            clip_sample_count,
            speech_offset=tts_offset,
            speech_threshold=0.012,
            duck_gain=ambient_duck_gain,
            rest_gain=rest_amb,
            block_samples=block_len,
            lookahead_blocks=2,
            hold_blocks=4,
        )
        n_b1_blocks = len(b1_gains)
        n_amb = min(len(amb_l), len(amb_r))
        n_tts = len(tts)
        for i in range(clip_sample_count):
            b_idx = i // block_len
            if b_idx >= n_b1_blocks - 1:
                g = b1_gains[-1]
            else:
                frac = (i - b_idx * block_len) / float(block_len)
                g = b1_gains[b_idx] * (1.0 - frac) + b1_gains[b_idx + 1] * frac
            if i < n_amb:
                eg = g * video_trim_gain
                b1_l[i] = amb_l[i] * eg
                b1_r[i] = amb_r[i] * eg
            t_i = i - tts_offset
            if 0 <= t_i < n_tts:
                b2_mono[i] = tts[t_i]
    else:
        # In Music + Action mode with active Lyria music, gently tuck raw video foley (-5 dB) under foreground stereo score
        foley_balance = (10.0 ** (-5.0 / 20.0)) if (eff_mode == "music_action" and raw_music_l) else 1.0
        eff_b1_gain = video_trim_gain * foley_balance
        n_amb = min(len(amb_l), len(amb_r), clip_sample_count)
        for i in range(n_amb):
            b1_l[i] = amb_l[i] * eff_b1_gain
            b1_r[i] = amb_r[i] * eff_b1_gain

    # 4 ms micro-declick fade at start and active end of Bus 1 so hard cuts or shorter clip audio never click
    active_b1_end = min(len(amb_l), len(amb_r), clip_sample_count)
    declick = min(192, active_b1_end // 4)
    if declick > 1:
        for k in range(declick):
            a = k / float(declick)
            b1_l[k] *= a
            b1_r[k] *= a
            tail_idx = active_b1_end - 1 - k
            b1_l[tail_idx] *= a
            b1_r[tail_idx] *= a

    # --- Bus 3 (True Stereo Lyria 3 Pro Music Score / Cue) with Musical Speech-Gated Ducking ---
    b3_l = _zeros_f32(clip_sample_count)
    b3_r = _zeros_f32(clip_sample_count)
    if raw_music_l:
        scene_music_trim_db = float(sc.get("music_gain_db") or 0.0)
        base_music_gain = 10.0 ** ((music_gain_db + scene_music_trim_db) / 20.0)
        duck_ratio = 10.0 ** (music_duck_db / 20.0)
        bed_ratio = max(duck_ratio, 10.0 ** (-9.0 / 20.0))

        if eff_mode == "music_action":
            for i in range(clip_sample_count):
                b3_l[i] = raw_music_l[i] * base_music_gain
                b3_r[i] = raw_music_r[i] * base_music_gain
        elif eff_mode == "narration" and (use_tts or has_native_omni_narration):
            speech_l = tts if use_tts else amb_l
            speech_r = None if use_tts else amb_r
            speech_off = tts_offset if use_tts else 0
            thresh = 0.012 if use_tts else 0.022
            m_gains = _compute_smooth_speech_duck_gains(
                speech_l,
                clip_sample_count,
                speech_samples_r=speech_r,
                speech_offset=speech_off,
                speech_threshold=thresh,
                duck_gain=duck_ratio,
                rest_gain=bed_ratio,
                block_samples=block_len,
            )
            n_m_blocks = len(m_gains)
            for i in range(clip_sample_count):
                b_idx = i // block_len
                if b_idx >= n_m_blocks - 1:
                    g = m_gains[-1]
                else:
                    frac = (i - b_idx * block_len) / float(block_len)
                    g = m_gains[b_idx] * (1.0 - frac) + m_gains[b_idx + 1] * frac
                eg = g * base_music_gain
                b3_l[i] = raw_music_l[i] * eg
                b3_r[i] = raw_music_r[i] * eg
        elif eff_mode == "dialogue" and has_ambient:
            m_gains = _compute_smooth_speech_duck_gains(
                amb_l,
                clip_sample_count,
                speech_samples_r=amb_r,
                speech_offset=0,
                speech_threshold=0.022,
                duck_gain=duck_ratio,
                rest_gain=bed_ratio,
                block_samples=block_len,
            )
            n_m_blocks = len(m_gains)
            for i in range(clip_sample_count):
                b_idx = i // block_len
                if b_idx >= n_m_blocks - 1:
                    g = m_gains[-1]
                else:
                    frac = (i - b_idx * block_len) / float(block_len)
                    g = m_gains[b_idx] * (1.0 - frac) + m_gains[b_idx + 1] * frac
                eg = g * base_music_gain
                b3_l[i] = raw_music_l[i] * eg
                b3_r[i] = raw_music_r[i] * eg
        else:
            fallback_gain = bed_ratio * base_music_gain
            for i in range(clip_sample_count):
                b3_l[i] = raw_music_l[i] * fallback_gain
                b3_r[i] = raw_music_r[i] * fallback_gain

    return (b1_l, b1_r), (b2_mono, _clone_f32(b2_mono)), (b3_l, b3_r), eff_mode, active_music_source


def _write_stereo_audio_samples_to_stream(
    container: av.container.OutputContainer,
    audio_stream: av.audio.stream.AudioStream,
    stereo_samples: StereoSamples,
) -> None:
    """Encode True Stereo float L/R samples as 48 kHz 256 kbps stereo AAC frames into the output MP4."""
    left, right = stereo_samples
    frame_size = 1024
    resampler = av.AudioResampler(format="fltp", layout="stereo", rate=AUDIO_SAMPLE_RATE)
    pts = 0
    total = max(len(left), len(right))
    for start in range(0, total, frame_size):
        l_chunk = list(left[start : start + frame_size])
        r_chunk = list(right[start : start + frame_size])
        if len(l_chunk) < frame_size:
            l_chunk.extend([0.0] * (frame_size - len(l_chunk)))
        if len(r_chunk) < frame_size:
            r_chunk.extend([0.0] * (frame_size - len(r_chunk)))
        pcm = array.array("h", [0]) * (frame_size * 2)
        pcm[0::2] = array.array("h", (int(max(-0.98, min(0.98, s)) * 32767) for s in l_chunk))
        pcm[1::2] = array.array("h", (int(max(-0.98, min(0.98, s)) * 32767) for s in r_chunk))
        in_frame = av.AudioFrame(format="s16", layout="stereo", samples=frame_size)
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


def _remux_interleaved_faststart_mp4(video_path: Path, audio_path: Path, output_path: Path) -> None:
    """Zero-copy interleave H.264 video and AAC audio in DTS order into a progressive +faststart MP4.

    Writing a non-fragmented MP4 with `movflags=+faststart` places the complete `moov` seek index at the
    start of the file and interleaves audio/video chunks so HTML5 `<video>` scrubbing is instant over HTTP Range.
    """
    with (
        av.open(str(video_path)) as vin,
        av.open(str(audio_path)) as ain,
        av.open(str(output_path), mode="w", format="mp4", options={"movflags": "+faststart"}) as fout,
    ):
        v_in = vin.streams.video[0]
        a_in = ain.streams.audio[0]
        v_out = fout.add_stream_from_template(v_in)
        a_out = fout.add_stream_from_template(a_in)

        v_iter = (p for p in vin.demux(v_in) if p.dts is not None)
        a_iter = (p for p in ain.demux(a_in) if p.dts is not None)
        vp = next(v_iter, None)
        ap = next(a_iter, None)

        while vp is not None or ap is not None:
            if ap is None or (vp is not None and float(vp.dts * v_in.time_base) <= float(ap.dts * a_in.time_base)):
                vp.stream = v_out
                fout.mux(vp)
                vp = next(v_iter, None)
            else:
                ap.stream = a_out
                fout.mux(ap)
                ap = next(a_iter, None)


def is_fragmented_mp4(mp4_header_bytes: bytes) -> bool:
    """Return True if an MP4 begins with fragmented `moof` boxes (lacks a full progressive `moov` seek index)."""
    pos = 0
    n = len(mp4_header_bytes)
    seen = 0
    while pos + 8 <= n and seen < 32:
        size, btype = struct.unpack(">I4s", mp4_header_bytes[pos : pos + 8])
        hdr = 8
        if size == 1 and pos + 16 <= n:
            size = struct.unpack(">Q", mp4_header_bytes[pos + 8 : pos + 16])[0]
            hdr = 16
        elif size == 0:
            size = n - pos
        if btype == b"moof":
            return True
        if btype == b"mdat":
            return False
        if size < hdr:
            break
        pos += size
        seen += 1
    return False


def remux_mp4_bytes_to_faststart(raw_bytes: bytes) -> Optional[bytes]:
    """Zero-copy remux any MP4 (including legacy fragmented `moof` MP4s) into a progressive +faststart MP4."""
    if not raw_bytes or len(raw_bytes) < 64:
        return None
    with tempfile.TemporaryDirectory(prefix="storycraft_remux_") as td:
        in_path = Path(td) / "in.mp4"
        out_path = Path(td) / "out.mp4"
        in_path.write_bytes(raw_bytes)
        try:
            os.chmod(in_path, 0o600)
        except OSError:
            pass
        try:
            with (
                av.open(str(in_path)) as fin,
                av.open(str(out_path), mode="w", format="mp4", options={"movflags": "+faststart"}) as fout,
            ):
                stream_map: dict[int, Any] = {}
                for s in fin.streams:
                    if s.type in ("video", "audio"):
                        stream_map[s.index] = fout.add_stream_from_template(s)
                if not stream_map:
                    return None
                for pkt in fin.demux(*[s for s in fin.streams if s.index in stream_map]):
                    if pkt.dts is None:
                        continue
                    pkt.stream = stream_map[pkt.stream.index]
                    fout.mux(pkt)
            out_bytes = out_path.read_bytes()
            if out_bytes and not is_fragmented_mp4(out_bytes[:65536]):
                return out_bytes
        except Exception as exc:
            logger.warning("Could not remux MP4 to +faststart: %s", exc)
    return None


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
    with tempfile.TemporaryDirectory(prefix="storycraft_mock_scene_") as tmp_dir:
        v_path = Path(tmp_dir) / "video.mp4"
        a_path = Path(tmp_dir) / "audio.mp4"
        out_path = Path(tmp_dir) / "scene.mp4"

        with av.open(str(v_path), mode="w", format="mp4") as vout:
            vstream = vout.add_stream("libx264", rate=TARGET_FPS)
            vstream.width = out_w
            vstream.height = out_h
            vstream.pix_fmt = "yuv420p"
            vstream.options = {"preset": "ultrafast", "crf": "26", "g": str(TARGET_FPS * 2)}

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
                    vout.mux(pkt)

            for pkt in vstream.encode(None):
                vout.mux(pkt)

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

        with av.open(str(a_path), mode="w", format="mp4") as aout:
            astream = aout.add_stream("aac", rate=AUDIO_SAMPLE_RATE)
            astream.layout = "stereo"
            _write_audio_samples_to_stream(aout, astream, ambient)

        _remux_interleaved_faststart_mp4(v_path, a_path, out_path)
        return out_path.read_bytes(), "video/mp4", ".mp4"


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
    font_sm = ImageFont.load_default(size=14)
    font_md = ImageFont.load_default(size=18)

    with tempfile.TemporaryDirectory(prefix="storycraft_mock_temp_") as tmp_dir:
        out_path = Path(tmp_dir) / "temporal.mp4"
        with av.open(str(out_path), mode="w", format="mp4", options={"movflags": "+faststart"}) as out:
            vstream = out.add_stream("libx264", rate=TARGET_FPS)
            vstream.width = out_w
            vstream.height = out_h
            vstream.pix_fmt = "yuv420p"
            vstream.options = {"preset": "ultrafast", "crf": "25", "g": str(TARGET_FPS * 2)}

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

        return out_path.read_bytes(), "video/mp4", ".mp4"


def _count_video_frames(mp4_path: Path) -> int:
    """Count total video frames in an MP4 by demuxing video packets without decoding pixels (0 MB RAM)."""
    with av.open(str(mp4_path)) as container:
        if not container.streams.video:
            return 0
        vstream = container.streams.video[0]
        count = 0
        for pkt in container.demux(vstream):
            if pkt.dts is not None:
                count += 1
        if count > 0:
            return count
        return int(vstream.frames or 0)


def _iter_resampled_clip_frames(
    mp4_path: Path,
    out_w: int,
    out_h: int,
    target_count: int,
    *,
    extra_hold_frames: int = 0,
    src_len: Optional[int] = None,
    trim_in_frames: int = 0,
    trim_out_frames: int = 0,
) -> Iterator[Image.Image]:
    """Stream-decode, resample, and optionally head/tail-trim video frames one-by-one (~1 frame in RAM)."""
    if target_count <= 0:
        return
    total_src = src_len if (src_len is not None and src_len > 0) else _count_video_frames(mp4_path)
    if total_src <= 0:
        return

    hold = max(0, int(extra_hold_frames))
    total_virtual = target_count + hold
    start_out = max(0, min(total_virtual - 1, int(trim_in_frames)))
    end_out = max(start_out + 1, total_virtual - max(0, int(trim_out_frames)))
    expected_out = end_out - start_out

    if total_src == target_count:
        repeats = [1] * total_src
    else:
        repeats = [0] * total_src
        denom = max(1, target_count - 1)
        last_src = total_src - 1
        for i in range(target_count):
            src_idx = min(last_src, int((i / denom) * last_src))
            repeats[src_idx] += 1
    repeats[-1] += hold

    emitted = 0
    v_cursor = 0
    last_img: Optional[Image.Image] = None
    with av.open(str(mp4_path)) as container:
        if not container.streams.video:
            return
        for src_idx, frame in enumerate(container.decode(video=0)):
            if src_idx >= total_src or v_cursor >= end_out:
                break
            rep = repeats[src_idx]
            seg_start = v_cursor
            seg_end = v_cursor + rep
            v_cursor = seg_end
            if rep <= 0:
                continue
            ov_start = max(seg_start, start_out)
            ov_end = min(seg_end, end_out)
            if ov_end <= ov_start:
                continue
            img = frame.to_image().convert("RGB")
            if img.size != (out_w, out_h):
                img = img.resize((out_w, out_h), Image.Resampling.BILINEAR)
            last_img = img
            for _ in range(ov_end - ov_start):
                yield img
                emitted += 1
                if emitted >= expected_out:
                    return

    # Guarantee exact frame count if decoded frame count was slightly below demuxed packet count
    if last_img is not None:
        while emitted < expected_out:
            yield last_img
            emitted += 1


def _decode_clip_frames(mp4_path: Path, out_w: int, out_h: int, target_count: int) -> list[Image.Image]:
    """Decode video frames from a scene MP4, scaling uniformly and matching target frame count."""
    return list(_iter_resampled_clip_frames(mp4_path, out_w, out_h, target_count))


def _load_project_film_score_stereo(project: dict[str, Any], storage: Any) -> StereoSamples:
    """Load the Step 2 continuous Lyria 3 Pro Film Score as True Stereo 48 kHz loudness-calibrated float32 arrays."""
    style_cfg = project.get("style_config") if isinstance(project.get("style_config"), dict) else {}
    music_cfg = style_cfg.get("music") if isinstance(style_cfg.get("music"), dict) else {}
    if not music_cfg.get("enabled", True):
        return _empty_f32(), _empty_f32()
    media_id = music_cfg.get("media_id")
    if not media_id:
        return _empty_f32(), _empty_f32()
    m_row = db.get_media_file(str(media_id))
    if not m_row or not storage.exists(m_row["stored_filename"]):
        return _empty_f32(), _empty_f32()
    with storage.local_copy(m_row["stored_filename"]) as m_path:
        stereo = _decode_audio_stereo_float(m_path, AUDIO_SAMPLE_RATE)
        return _calibrate_loudness_stereo(stereo)


def _load_scene_cue_stereo(sc: dict[str, Any], storage: Any) -> StereoSamples:
    """Load a scene's custom Lyria 3 Pro / uploaded music cue as True Stereo 48 kHz loudness-calibrated float32 arrays."""
    media_id = sc.get("music_media_id")
    if not media_id:
        return _empty_f32(), _empty_f32()
    m_row = db.get_media_file(str(media_id))
    if not m_row or not storage.exists(m_row["stored_filename"]):
        return _empty_f32(), _empty_f32()
    with storage.local_copy(m_row["stored_filename"]) as m_path:
        stereo = _decode_audio_stereo_float(m_path, AUDIO_SAMPLE_RATE)
        return _calibrate_loudness_stereo(stereo)


def _sum_three_buses_master(
    bus1: FloatSamples,
    bus2: FloatSamples,
    bus3: FloatSamples,
) -> array.array:
    """Combine Bus 1 (Dialogue/Foley), Bus 2 (Narrator), and Bus 3 (Lyria Music) through a transparent soft limiter."""
    n = max(len(bus1), len(bus2), len(bus3))
    out = _zeros_f32(n)
    n1, n2, n3 = len(bus1), len(bus2), len(bus3)
    for i in range(n):
        s = (bus1[i] if i < n1 else 0.0) + (bus2[i] if i < n2 else 0.0) + (bus3[i] if i < n3 else 0.0)
        out[i] = _soft_limit(s)
    return out


def _sum_three_stereo_buses_master(
    bus1: StereoSamples,
    bus2: StereoSamples,
    bus3: StereoSamples,
) -> StereoSamples:
    """Combine True Stereo Bus 1, Bus 2, and Bus 3 through a stereo-linked transparent soft-knee limiter."""
    b1_l, b1_r = bus1
    b2_l, b2_r = bus2
    b3_l, b3_r = bus3
    n = max(len(b1_l), len(b1_r), len(b2_l), len(b2_r), len(b3_l), len(b3_r))
    out_l = _zeros_f32(n)
    out_r = _zeros_f32(n)
    n1l, n1r = len(b1_l), len(b1_r)
    n2l, n2r = len(b2_l), len(b2_r)
    n3l, n3r = len(b3_l), len(b3_r)
    for i in range(n):
        sl = (b1_l[i] if i < n1l else 0.0) + (b2_l[i] if i < n2l else 0.0) + (b3_l[i] if i < n3l else 0.0)
        sr = (b1_r[i] if i < n1r else 0.0) + (b2_r[i] if i < n2r else 0.0) + (b3_r[i] if i < n3r else 0.0)
        peak = max(abs(sl), abs(sr))
        if peak <= 0.88:
            out_l[i] = sl
            out_r[i] = sr
        else:
            excess = (peak - 0.88) / 0.10
            scale = (0.88 + 0.10 * math.tanh(excess)) / peak
            out_l[i] = sl * scale
            out_r[i] = sr * scale
    return out_l, out_r


def _slice_stereo_rms(stereo: StereoSamples) -> float:
    """Compute fast RMS amplitude of a stereo sample pair."""
    left, right = stereo
    n = min(len(left), len(right))
    if n <= 0:
        return 0.0
    sq = 0.0
    cnt = 0
    for i in range(0, n, 4):
        lv = left[i]
        rv = right[i]
        sq += 0.5 * (lv * lv + rv * rv)
        cnt += 1
    return math.sqrt(sq / cnt) if cnt > 0 else 0.0


def _scale_stereo(stereo: StereoSamples, gain: float) -> tuple[array.array, array.array]:
    left, right = stereo
    n = min(len(left), len(right))
    if n <= 0:
        return _empty_f32(), _empty_f32()
    if abs(gain - 1.0) < 1e-4:
        return array.array("f", left[:n]), array.array("f", right[:n])
    return (
        array.array("f", (left[i] * gain for i in range(n))),
        array.array("f", (right[i] * gain for i in range(n))),
    )


def _extract_scene_j_cut_prelap(
    raw_amb: StereoSamples,
    amb_kept: StereoSamples,
    *,
    trim_in_samples: int,
    j_len: int,
    gain: float,
) -> Optional[tuple[array.array, array.array]]:
    """Build a lip-sync-safe J-cut pre-roll stereo handle (real trimmed head handle, or room-tone pre-lap)."""
    if j_len < 640:
        return None
    raw_l, raw_r = raw_amb
    n_raw = min(len(raw_l), len(raw_r))
    # Prefer real audio handle right before `trim_in_samples` when audible & not loud foreground speech
    if trim_in_samples >= j_len and n_raw >= trim_in_samples:
        h_l = array.array("f", raw_l[trim_in_samples - j_len : trim_in_samples])
        h_r = array.array("f", raw_r[trim_in_samples - j_len : trim_in_samples])
        h_rms = _slice_stereo_rms((h_l, h_r))
        if 0.0025 <= h_rms <= 0.14:
            return _scale_stereo((h_l, h_r), gain)

    # Otherwise borrow clean room-tone ambience from the incoming shot so frame-0 lip-sync stays 100% locked
    donor = extract_room_tone_donor_stereo(amb_kept[0], amb_kept[1], sample_rate=AUDIO_SAMPLE_RATE)
    if donor is None:
        return None
    bed = _synthesize_pingpong_bed(donor, j_len)
    return _scale_stereo(bed, gain * 0.85)


def _extract_scene_l_cut_postlap(
    raw_amb: StereoSamples,
    amb_kept: StereoSamples,
    *,
    trim_out_end_sample: int,
    l_len: int,
    gain: float,
) -> Optional[tuple[array.array, array.array]]:
    """Build a lip-sync-safe L-cut post-roll stereo handle (real trimmed tail handle, or room-tone tail)."""
    if l_len < 640:
        return None
    raw_l, raw_r = raw_amb
    n_raw = min(len(raw_l), len(raw_r))
    if n_raw >= trim_out_end_sample + l_len:
        h_l = array.array("f", raw_l[trim_out_end_sample : trim_out_end_sample + l_len])
        h_r = array.array("f", raw_r[trim_out_end_sample : trim_out_end_sample + l_len])
        h_rms = _slice_stereo_rms((h_l, h_r))
        if 0.0025 <= h_rms <= 0.14:
            return _scale_stereo((h_l, h_r), gain)

    donor = extract_room_tone_donor_stereo(amb_kept[0], amb_kept[1], sample_rate=AUDIO_SAMPLE_RATE)
    if donor is None:
        return None
    bed = _synthesize_pingpong_bed(donor, l_len)
    return _scale_stereo(bed, gain * 0.82)


def _slice_raw_music_for_scene_stereo(
    sc: dict[str, Any],
    *,
    eff_mode: str,
    clip_sample_count: int,
    film_score_stereo: StereoSamples,
    scene_cue_stereo: StereoSamples,
    timeline_sample_cursor: int,
) -> tuple[StereoSamples, str]:
    """Slice raw un-ducked True Stereo Bus 3 music for one scene (for continuous timeline-level ducking)."""
    req_music_source = str(sc.get("music_source") or "film_score").strip().lower()
    if eff_mode == "ambient_only" or req_music_source == "none":
        zeros = _zeros_f32(clip_sample_count)
        return (zeros, _clone_f32(zeros)), "none"

    if req_music_source == "scene_cue" and scene_cue_stereo[0]:
        offset_sec = sc.get("music_offset_sec")
        start_idx = (
            int(float(offset_sec) * AUDIO_SAMPLE_RATE)
            if offset_sec is not None and float(offset_sec) >= 0.0
            else 0
        )
        raw_l, raw_r = _slice_looped_music_stereo(scene_cue_stereo, start_idx, clip_sample_count)
        edge = min(int(0.35 * AUDIO_SAMPLE_RATE), clip_sample_count // 4)
        for k in range(edge):
            a = k / float(max(1, edge))
            raw_l[k] *= a
            raw_r[k] *= a
            raw_l[clip_sample_count - 1 - k] *= a
            raw_r[clip_sample_count - 1 - k] *= a
        return (raw_l, raw_r), "scene_cue"

    if film_score_stereo[0]:
        offset_sec = sc.get("music_offset_sec")
        start_idx = (
            int(float(offset_sec) * AUDIO_SAMPLE_RATE)
            if offset_sec is not None and float(offset_sec) >= 0.0
            else timeline_sample_cursor
        )
        raw_l, raw_r = _slice_looped_music_stereo(film_score_stereo, start_idx, clip_sample_count)
        return (raw_l, raw_r), "film_score"

    zeros = _zeros_f32(clip_sample_count)
    return (zeros, _clone_f32(zeros)), "none"


def _apply_timeline_continuous_music_ducking(
    bus3_stereo: tuple[array.array, array.array],
    bus1_stereo: StereoSamples,
    bus2_stereo: StereoSamples,
    music_spans: list[dict[str, Any]],
) -> None:
    """Apply ONE continuous, musical speech-gated ducking envelope across the full assembled Bus 3 timeline.

    Eliminates per-shot music pumping across brief pauses between shots while letting Music + Action scenes
    swell smoothly to foreground and ducking cleanly under Bus 2 narrator or Bus 1 dialogue.
    """
    b3_l, b3_r = bus3_stereo
    total_len = min(len(b3_l), len(b3_r))
    if total_len <= 0 or not music_spans:
        return

    block_len = AUDIO_SAMPLE_RATE // 20  # 50 ms
    num_blocks = max(1, (total_len + block_len - 1) // block_len)

    b1_l, b1_r = bus1_stereo
    b2_l = bus2_stereo[0]
    n_b1 = min(len(b1_l), len(b1_r))
    n_b2 = len(b2_l)

    # Map each 50 ms block to its owning scene span and detect active speech across the whole timeline
    span_for_block: list[Optional[dict[str, Any]]] = [None] * num_blocks
    speech_active = [False] * num_blocks
    span_cursor = 0
    n_spans = len(music_spans)

    for b in range(num_blocks):
        s0 = b * block_len
        s1 = min(total_len, s0 + block_len)
        mid = (s0 + s1) // 2
        while span_cursor + 1 < n_spans and mid >= music_spans[span_cursor]["end"]:
            span_cursor += 1
        sp = music_spans[span_cursor]
        span_for_block[b] = sp

        if sp["active_music"] == "none" or sp["mode"] in ("music_action", "ambient_only"):
            continue
        if sp["mode"] == "narration" and sp["use_tts"]:
            hi = min(s1, n_b2)
            peak = 0.0
            for j in range(s0, hi, 8):
                v = abs(b2_l[j])
                if v > peak:
                    peak = v
            if peak > 0.012:
                speech_active[b] = True
        elif (sp["mode"] == "narration" and sp["has_native_omni_narration"]) or sp["mode"] == "dialogue":
            hi = min(s1, n_b1)
            peak = 0.0
            for j in range(s0, hi, 8):
                vl = abs(b1_l[j])
                vr = abs(b1_r[j])
                v = vl if vl >= vr else vr
                if v > peak:
                    peak = v
            if peak > 0.022:
                speech_active[b] = True

    # Continuous lookahead (200 ms) + hold (500 ms) across shot boundaries prevents awkward pumping in brief pauses
    lookahead_blocks = 4
    hold_blocks = 10
    expanded = list(speech_active)
    for b in range(num_blocks):
        if speech_active[b]:
            lo = max(0, b - lookahead_blocks)
            hi = min(num_blocks, b + hold_blocks + 1)
            for k in range(lo, hi):
                expanded[k] = True

    # Smooth exponential attack/release envelope across the entire assembled film
    gains = [0.0] * num_blocks

    def _target_for_block(idx: int) -> float:
        sp = span_for_block[idx]
        if not sp or sp["active_music"] == "none" or sp["mode"] == "ambient_only":
            return 0.0
        base_g = float(sp["base_music_gain"])
        if sp["mode"] == "music_action":
            return base_g
        if sp["mode"] in ("narration", "dialogue"):
            return (float(sp["duck_ratio"]) if expanded[idx] else float(sp["bed_ratio"])) * base_g
        return float(sp["bed_ratio"]) * base_g

    cur = _target_for_block(0)
    for b in range(num_blocks):
        target = _target_for_block(b)
        if target < cur:
            cur = cur + (target - cur) * 0.40
        else:
            cur = cur + (target - cur) * 0.14
        gains[b] = cur

    n_g = len(gains)
    for i in range(total_len):
        b_idx = i // block_len
        if b_idx >= n_g - 1:
            g = gains[-1]
        else:
            frac = (i - b_idx * block_len) / float(block_len)
            g = gains[b_idx] * (1.0 - frac) + gains[b_idx + 1] * frac
        b3_l[i] *= g
        b3_r[i] *= g


def _inspect_scene_audio_flags(
    sc: dict[str, Any],
    has_ambient: bool,
) -> tuple[bool, bool, str]:
    """Return `(has_native_omni_narration, has_native_char_dialogue, eff_mode_pre)` for a rendered scene."""
    compiled_p = str(sc.get("compiled_prompt") or "")
    is_mock_clip = str(sc.get("omni_interaction_id") or "").startswith("mock_")
    has_native_omni_narration = (
        not is_mock_clip
        and has_ambient
        and "Off-screen narrator voiceover overlay" in compiled_p
    )
    has_native_char_dialogue = (
        not is_mock_clip
        and has_ambient
        and "Character voice references:" in compiled_p
    )
    eff_mode_pre = resolve_scene_audio_mode(sc, has_char_dialogue=has_native_char_dialogue)
    return has_native_omni_narration, has_native_char_dialogue, eff_mode_pre


def _plan_project_smart_stitch(
    project: dict[str, Any],
    scenes: list[dict[str, Any]],
    storage: Any,
    *,
    crossfade_sec: float,
    use_ai: bool,
    reuse_saved_report: bool = False,
    emit_progress: Optional[Callable[[int, str], None]] = None,
) -> tuple[dict[str, SmartStitchShotEdit], dict[str, ShotSignalProfile], bool, str, str]:
    """Run Phase 1 Smart Stitch signal profiling + optional Gemini multimodal EDL planning.

    Returns `(edits_by_scene_id, profiles_by_scene_id, ai_used, engine_label, summary_text)`.
    """
    saved_report = project.get("stitch_report")
    if reuse_saved_report and stitch_report_matches_scenes(saved_report, scenes):
        saved_edits: dict[str, SmartStitchShotEdit] = {}
        for item in saved_report.get("edits") or []:
            sid = str(item.get("scene_id") or "")
            if not sid:
                continue
            saved_edits[sid] = SmartStitchShotEdit(
                scene_index=int(item.get("scene_index") or 1),
                trim_in_sec=float(item.get("trim_in_sec") or 0.0),
                trim_out_sec=float(item.get("trim_out_sec") or 0.0),
                transition_to_next=str(item.get("transition_to_next") or "j_cut"),  # type: ignore[arg-type]
                audio_overlap_sec=float(item.get("audio_overlap_sec") or 0.0),
                fill_tail_room_tone=bool(item.get("fill_tail_room_tone", True)),
                rationale=str(item.get("rationale") or ""),
            )
        return (
            saved_edits,
            {},
            bool(saved_report.get("ai_used")),
            str(saved_report.get("engine") or "Saved Smart Stitch EDL"),
            str(saved_report.get("summary") or ""),
        )

    profiles: list[ShotSignalProfile] = []
    profiled_scenes: list[dict[str, Any]] = []
    extract_media = bool(use_ai and len(scenes) >= 2)
    total = max(1, len(scenes))

    for idx, sc in enumerate(scenes):
        v_media = db.get_media_file(sc["video_media_id"])
        if not v_media or not storage.exists(v_media["stored_filename"]):
            continue
        if emit_progress:
            emit_progress(
                13 + int((idx / float(total)) * 7),
                f"Smart Stitch: analyzing audio & motion on Scene {idx + 1}/{len(scenes)}...",
            )
        dur_sec = int(sc.get("duration_sec") or 8)
        base_target_frames = max(TARGET_FPS, dur_sec * TARGET_FPS)
        with storage.local_copy(v_media["stored_filename"]) as v_path:
            src_frame_count = _count_video_frames(v_path)
            if src_frame_count <= 0:
                continue
            amb_stereo = _decode_audio_stereo_float(v_path, AUDIO_SAMPLE_RATE)
            has_amb = bool(amb_stereo[0])
            has_omni_narr, has_char_dial, eff_mode = _inspect_scene_audio_flags(sc, has_amb)

            tts: FloatSamples = _empty_f32()
            if eff_mode == "narration" and not has_omni_narr and sc.get("tts_media_id"):
                t_media = db.get_media_file(sc["tts_media_id"])
                if t_media and storage.exists(t_media["stored_filename"]):
                    with storage.local_copy(t_media["stored_filename"]) as t_path:
                        tts = _calibrate_loudness_mono(_read_audio_file_mono_float(t_path, AUDIO_SAMPLE_RATE))

            tts_offset = int(0.25 * AUDIO_SAMPLE_RATE)
            clip_samples = int(round((base_target_frames / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))
            extra_hold = 0
            if tts:
                needed = tts_offset + len(tts) + int(0.2 * AUDIO_SAMPLE_RATE)
                if needed > clip_samples:
                    extra_hold = min(
                        int(4.5 * TARGET_FPS),
                        math.ceil(((needed - clip_samples) / float(AUDIO_SAMPLE_RATE)) * TARGET_FPS),
                    )
            total_virtual_frames = base_target_frames + extra_hold

            prof = analyze_shot_signal(
                sc,
                mp4_path=v_path,
                ambient_stereo=amb_stereo,
                tts_mono=tts,
                tts_offset_samples=tts_offset,
                target_frame_count=total_virtual_frames,
                src_frame_count=src_frame_count,
                eff_mode=eff_mode,
                has_native_omni_narration=has_omni_narr,
                has_native_char_dialogue=has_char_dial,
                extract_boundary_media=extract_media,
            )
            profiles.append(prof)
            profiled_scenes.append(sc)
            # Release decoded clip audio promptly before profiling the next shot
            amb_stereo = (_empty_f32(), _empty_f32())
            tts = _empty_f32()

    if not profiles:
        return {}, {}, False, "Signal + Motion DSP", ""

    if emit_progress:
        emit_progress(
            21,
            "AI Smart Stitch: planning dead-air trims & J/L-cut bridges..."
            if extract_media
            else "Smart Stitch: computing dead-air trims & J/L-cut bridges...",
        )

    plan, ai_used, engine_label = plan_smart_stitch_edl(
        project,
        profiled_scenes,
        profiles,
        crossfade_sec=crossfade_sec,
        use_ai=use_ai,
    )

    # Free temporary boundary frames & audio snippets immediately after EDL planning
    for p in profiles:
        p.head_thumb_frames.clear()
        p.tail_thumb_frames.clear()
        p.head_audio_snippet = _empty_f32()
        p.tail_audio_snippet = _empty_f32()

    prof_by_idx = {p.scene_index: p for p in profiles}
    edits_by_sid: dict[str, SmartStitchShotEdit] = {}
    profiles_by_sid: dict[str, ShotSignalProfile] = {p.scene_id: p for p in profiles}
    for ed in plan.edits:
        prof = prof_by_idx.get(ed.scene_index)
        if prof:
            edits_by_sid[prof.scene_id] = ed
    return edits_by_sid, profiles_by_sid, ai_used, engine_label, plan.summary


def assemble_project_film(
    project_id: str,
    *,
    ambient_duck_db: float = -14.0,
    music_gain_db: float = 0.0,
    music_duck_db: float = -17.0,
    crossfade_sec: float = 0.25,
    include_subtitles: bool = True,
    smart_stitch: bool = True,
    smart_stitch_use_ai: bool = True,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """Concatenate rendered scene clips with optional AI Smart Stitch, True Stereo 3-bus audio mastering, and SRT export."""
    def _emit_progress(pct: int, msg: str) -> None:
        if progress_cb is None:
            return
        try:
            progress_cb(pct, msg)
        except Exception:
            pass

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

    xfade_frames = max(0, min(TARGET_FPS, int(round(crossfade_sec * TARGET_FPS))))
    xfade_samples = int(round((xfade_frames / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))

    _emit_progress(12, "Loading music score & preparing 3-bus stereo master...")
    film_score_stereo = _load_project_film_score_stereo(project, storage)
    has_any_music = False

    # Phase 1: Optional AI Smart Stitch analysis & EDL planning
    edits_by_sid: dict[str, SmartStitchShotEdit] = {}
    profiles_by_sid: dict[str, ShotSignalProfile] = {}
    ai_used = False
    engine_label = "Classic Raw Stitch"
    stitch_summary = "Raw clip stitching without dead-air trimming or J/L-cut bridging."
    if smart_stitch:
        edits_by_sid, profiles_by_sid, ai_used, engine_label, stitch_summary = _plan_project_smart_stitch(
            project,
            scenes,
            storage,
            crossfade_sec=crossfade_sec,
            use_ai=smart_stitch_use_ai,
            reuse_saved_report=False,
            emit_progress=_emit_progress,
        )

    # Stream-encode video frames one-by-one into H.264 while building compact float32 True Stereo 3-bus timelines,
    # then zero-copy interleave video + audio into a progressive +faststart MP4 with a front-loaded moov seek table.
    bus1_stereo: tuple[array.array, array.array] = (_empty_f32(), _empty_f32())
    bus2_stereo: tuple[array.array, array.array] = (_empty_f32(), _empty_f32())
    bus3_stereo: tuple[array.array, array.array] = (_empty_f32(), _empty_f32())
    music_spans: list[dict[str, Any]] = []
    scene_timings: list[tuple[float, float]] = []
    report_edits: list[dict[str, Any]] = []
    tail_frames: list[Image.Image] = []
    encoded_frame_count = 0

    prev_edit: Optional[SmartStitchShotEdit] = None
    prev_music_source = "none"
    pending_l_cut_handle: Optional[tuple[array.array, array.array]] = None
    room_tone_patched_count = 0
    total_trimmed_sec = 0.0
    j_l_cut_count = 0

    with tempfile.TemporaryDirectory(prefix="storycraft_assemble_") as tmp_dir:
        v_tmp_path = Path(tmp_dir) / "video_only.mp4"
        a_tmp_path = Path(tmp_dir) / "audio_only.mp4"
        final_tmp_path = Path(tmp_dir) / "final_faststart.mp4"

        with av.open(str(v_tmp_path), mode="w", format="mp4") as vout:
            vstream = vout.add_stream("libx264", rate=TARGET_FPS)
            vstream.width = out_w
            vstream.height = out_h
            vstream.pix_fmt = "yuv420p"
            vstream.options = {"preset": "veryfast", "crf": "22", "g": str(TARGET_FPS * 2)}

            def _encode_video_frame(img: Image.Image) -> None:
                nonlocal encoded_frame_count
                vf = av.VideoFrame.from_image(img)
                vf.pts = encoded_frame_count
                encoded_frame_count += 1
                for pkt in vstream.encode(vf):
                    vout.mux(pkt)

            total_scenes = len(scenes)
            for s_idx, sc in enumerate(scenes):
                v_media = db.get_media_file(sc["video_media_id"])
                if not v_media:
                    continue
                base_pct = 24 if smart_stitch else 15
                span_pct = 54 if smart_stitch else 63
                scene_pct = base_pct + int((s_idx / max(1, total_scenes)) * span_pct)
                scene_title = str(sc.get("title") or f"Scene {s_idx + 1}")[:48]
                _emit_progress(scene_pct, f"Encoding Scene {s_idx + 1}/{total_scenes} ({scene_title})...")

                dur_sec = int(sc.get("duration_sec") or 8)
                target_frame_count = max(TARGET_FPS, dur_sec * TARGET_FPS)
                with storage.local_copy(v_media["stored_filename"]) as v_path:
                    src_frame_count = _count_video_frames(v_path)
                    if src_frame_count <= 0:
                        continue
                    raw_ambient_stereo = _decode_audio_stereo_float(v_path, AUDIO_SAMPLE_RATE)

                    has_ambient = bool(raw_ambient_stereo[0])
                    has_native_omni_narration, has_native_char_dialogue, eff_mode_pre = _inspect_scene_audio_flags(
                        sc, has_ambient
                    )

                    tts: FloatSamples = _empty_f32()
                    if eff_mode_pre == "narration" and not has_native_omni_narration and sc.get("tts_media_id"):
                        t_media = db.get_media_file(sc["tts_media_id"])
                        if t_media and storage.exists(t_media["stored_filename"]):
                            with storage.local_copy(t_media["stored_filename"]) as t_path:
                                tts = _calibrate_loudness_mono(_read_audio_file_mono_float(t_path, AUDIO_SAMPLE_RATE))

                    tts_offset = int(0.25 * AUDIO_SAMPLE_RATE)
                    base_clip_samples = int(round((target_frame_count / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))
                    extra_hold_frames = 0

                    # Zero mid-word truncation safety net for narrated scenes
                    if tts:
                        needed_samples = tts_offset + len(tts) + int(0.2 * AUDIO_SAMPLE_RATE)
                        if needed_samples > base_clip_samples:
                            max_pad_frames = int(4.5 * TARGET_FPS)
                            extra_hold_frames = min(
                                max_pad_frames,
                                math.ceil(((needed_samples - base_clip_samples) / float(AUDIO_SAMPLE_RATE)) * TARGET_FPS),
                            )

                    total_virtual_frames = target_frame_count + extra_hold_frames

                    # Resolve Smart Stitch trim window for this shot
                    edit = edits_by_sid.get(sc["id"]) if smart_stitch else None
                    trim_in_frames = 0
                    trim_out_frames = 0
                    if edit is not None:
                        trim_in_frames = max(0, int(round(edit.trim_in_sec * TARGET_FPS)))
                        trim_out_frames = max(0, int(round(edit.trim_out_sec * TARGET_FPS)))
                        if total_virtual_frames - trim_in_frames - trim_out_frames < TARGET_FPS:
                            trim_in_frames = 0
                            trim_out_frames = 0

                    total_clip_frames = total_virtual_frames - trim_in_frames - trim_out_frames
                    trim_in_samples = int(round((trim_in_frames / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))
                    clip_sample_count = int(round((total_clip_frames / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))
                    trim_out_end_sample = trim_in_samples + clip_sample_count

                    # Align Bus 1 ambient audio & Bus 2 TTS cleanly to the trimmed window
                    if trim_in_samples > 0 or trim_out_frames > 0:
                        amb_l_raw, amb_r_raw = raw_ambient_stereo
                        n_amb_raw = min(len(amb_l_raw), len(amb_r_raw))
                        lo_s = min(n_amb_raw, trim_in_samples)
                        hi_s = min(n_amb_raw, trim_out_end_sample)
                        ambient_stereo: StereoSamples = (
                            array.array("f", amb_l_raw[lo_s:hi_s]),
                            array.array("f", amb_r_raw[lo_s:hi_s]),
                        )
                        if tts:
                            if trim_in_samples <= tts_offset:
                                tts_offset -= trim_in_samples
                            else:
                                cut_tts = trim_in_samples - tts_offset
                                tts = array.array("f", tts[cut_tts:]) if cut_tts < len(tts) else _empty_f32()
                                tts_offset = 0
                    else:
                        ambient_stereo = raw_ambient_stereo

                    # Room-tone head & tail continuity fill when audio ends or starts with dead digital silence
                    was_room_tone_patched = False
                    if smart_stitch and (edit is None or edit.fill_tail_room_tone) and ambient_stereo[0]:
                        patched_l, patched_r, tail_patched = patch_dead_audio_tail_stereo(
                            ambient_stereo[0],
                            ambient_stereo[1],
                            clip_sample_count,
                            sample_rate=AUDIO_SAMPLE_RATE,
                        )
                        if tail_patched:
                            ambient_stereo = (patched_l, patched_r)
                            was_room_tone_patched = True
                        if s_idx > 0:
                            h_l, h_r, head_patched = patch_dead_audio_head_stereo(
                                ambient_stereo[0],
                                ambient_stereo[1],
                                sample_rate=AUDIO_SAMPLE_RATE,
                            )
                            if head_patched:
                                ambient_stereo = (h_l, h_r)
                                was_room_tone_patched = True
                        if was_room_tone_patched:
                            room_tone_patched_count += 1

                    will_xfade = bool(tail_frames and xfade_frames > 0 and total_clip_frames > xfade_frames)
                    planned_overlap = min(xfade_samples, len(bus1_stereo[0]), clip_sample_count) if will_xfade else 0
                    timeline_cursor = max(0, len(bus3_stereo[0]) - planned_overlap)

                    scene_cue_stereo = (
                        _load_scene_cue_stereo(sc, storage)
                        if sc.get("music_source") == "scene_cue"
                        else (_empty_f32(), _empty_f32())
                    )
                    b1, b2, b3, eff_mode, active_m_src = _mix_scene_three_buses_stereo(
                        sc,
                        clip_sample_count=clip_sample_count,
                        ambient_stereo=ambient_stereo,
                        tts=tts,
                        tts_offset=tts_offset,
                        has_native_omni_narration=has_native_omni_narration,
                        has_native_char_dialogue=has_native_char_dialogue,
                        film_score_stereo=film_score_stereo,
                        scene_cue_stereo=scene_cue_stereo,
                        timeline_sample_cursor=timeline_cursor,
                        ambient_duck_db=ambient_duck_db,
                        music_gain_db=music_gain_db,
                        music_duck_db=music_duck_db,
                    )

                    # In Smart Stitch mode, replace per-scene ducked Bus 3 with raw music so Phase 3 applies
                    # ONE smooth, continuous timeline-level ducking envelope across shot cuts!
                    if smart_stitch:
                        raw_b3, active_m_src = _slice_raw_music_for_scene_stereo(
                            sc,
                            eff_mode=eff_mode,
                            clip_sample_count=clip_sample_count,
                            film_score_stereo=film_score_stereo,
                            scene_cue_stereo=scene_cue_stereo,
                            timeline_sample_cursor=timeline_cursor,
                        )
                        b3 = raw_b3
                        scene_music_trim_db = float(sc.get("music_gain_db") or 0.0)
                        base_music_gain = 10.0 ** ((music_gain_db + scene_music_trim_db) / 20.0)
                        duck_ratio = 10.0 ** (music_duck_db / 20.0)
                        bed_ratio = max(duck_ratio, 10.0 ** (-9.0 / 20.0))
                        use_tts_flag = bool(tts) and eff_mode == "narration" and not has_native_omni_narration
                        music_spans.append(
                            {
                                "start": timeline_cursor,
                                "end": timeline_cursor + clip_sample_count,
                                "mode": eff_mode,
                                "active_music": active_m_src,
                                "use_tts": use_tts_flag,
                                "has_native_omni_narration": has_native_omni_narration,
                                "base_music_gain": base_music_gain,
                                "duck_ratio": duck_ratio,
                                "bed_ratio": bed_ratio,
                            }
                        )

                    # Compute effective Bus 1 gain for lip-sync-safe J/L-cut handles
                    video_trim_db = float(sc.get("video_audio_gain_db") or 0.0)
                    foley_bal = (10.0 ** (-5.0 / 20.0)) if (eff_mode == "music_action" and active_m_src != "none") else 1.0
                    eff_b1_handle_gain = (10.0 ** (video_trim_db / 20.0)) * foley_bal

                    # Apply incoming L-cut tail handle from previous scene (lip-sync locked!)
                    if smart_stitch and pending_l_cut_handle is not None:
                        mix_l_cut_postlap_into_incoming(
                            b1,
                            pending_l_cut_handle,
                            start_offset=planned_overlap,
                            gain_scale=0.82,
                        )
                        pending_l_cut_handle = None

                    # Extract lip-sync-safe J-cut pre-lap handle if previous junction requested a J-cut
                    j_prelap_handle: Optional[tuple[array.array, array.array]] = None
                    if smart_stitch and prev_edit is not None and prev_edit.transition_to_next == "j_cut":
                        j_extra = max(0, int(round(prev_edit.audio_overlap_sec * AUDIO_SAMPLE_RATE)) - planned_overlap)
                        j_prelap_handle = _extract_scene_j_cut_prelap(
                            raw_ambient_stereo,
                            ambient_stereo,
                            trim_in_samples=trim_in_samples,
                            j_len=j_extra,
                            gain=eff_b1_handle_gain,
                        )

                    # Extract outgoing L-cut post-lap handle for the next scene if this junction requested an L-cut
                    next_l_cut_handle: Optional[tuple[array.array, array.array]] = None
                    if smart_stitch and edit is not None and edit.transition_to_next == "l_cut" and s_idx < total_scenes - 1:
                        l_extra = max(0, int(round(edit.audio_overlap_sec * AUDIO_SAMPLE_RATE)) - xfade_samples)
                        next_l_cut_handle = _extract_scene_l_cut_postlap(
                            raw_ambient_stereo,
                            ambient_stereo,
                            trim_out_end_sample=trim_out_end_sample,
                            l_len=l_extra,
                            gain=eff_b1_handle_gain,
                        )

                    # Release per-scene source audio before streaming video frames
                    raw_ambient_stereo = (_empty_f32(), _empty_f32())
                    ambient_stereo = (_empty_f32(), _empty_f32())
                    tts = _empty_f32()
                    scene_cue_stereo = (_empty_f32(), _empty_f32())

                    blend_len = min(len(tail_frames), xfade_frames) if will_xfade else 0
                    body_len = total_clip_frames - blend_len
                    keep_tail = (
                        xfade_frames
                        if (xfade_frames > 0 and s_idx < total_scenes - 1 and body_len > xfade_frames)
                        else 0
                    )
                    tail_start_idx = total_clip_frames - keep_tail
                    next_tail_frames: list[Image.Image] = []
                    decoded_any = False

                    for f_idx, img in enumerate(
                        _iter_resampled_clip_frames(
                            v_path,
                            out_w,
                            out_h,
                            target_frame_count,
                            extra_hold_frames=extra_hold_frames,
                            src_len=src_frame_count,
                            trim_in_frames=trim_in_frames,
                            trim_out_frames=trim_out_frames,
                        )
                    ):
                        if not decoded_any:
                            decoded_any = True
                            if active_m_src != "none":
                                has_any_music = True

                            if smart_stitch and j_prelap_handle is not None and bus1_stereo[0]:
                                mix_j_cut_prelap_into_timeline(bus1_stereo, j_prelap_handle, gain_scale=0.82)
                                j_prelap_handle = None

                            if will_xfade:
                                if smart_stitch:
                                    # Equal-power cosine/sine crossfade on Bus 1 prevents the -3 dB mid-cut loudness dip!
                                    overlap_append_stereo_bus_equal_power(bus1_stereo, b1, planned_overlap)
                                else:
                                    _overlap_append_stereo_bus(bus1_stereo, b1, planned_overlap)
                                _overlap_append_stereo_bus(bus2_stereo, b2, planned_overlap)
                                # Correlated continuous film_score stays phase/amplitude flat with linear overlap;
                                # scene_cue switches use equal-power overlap!
                                if smart_stitch and not (prev_music_source == "film_score" and active_m_src == "film_score"):
                                    overlap_append_stereo_bus_equal_power(bus3_stereo, b3, planned_overlap)
                                else:
                                    _overlap_append_stereo_bus(bus3_stereo, b3, planned_overlap)
                            else:
                                for tf in tail_frames:
                                    _encode_video_frame(tf)
                                tail_frames.clear()
                                bus1_stereo[0].extend(b1[0])
                                bus1_stereo[1].extend(b1[1])
                                bus2_stereo[0].extend(b2[0])
                                bus2_stereo[1].extend(b2[1])
                                bus3_stereo[0].extend(b3[0])
                                bus3_stereo[1].extend(b3[1])
                            b1 = (_empty_f32(), _empty_f32())
                            b2 = (_empty_f32(), _empty_f32())
                            b3 = (_empty_f32(), _empty_f32())

                        if f_idx < blend_len:
                            alpha = (f_idx + 1) / float(blend_len + 1)
                            _encode_video_frame(Image.blend(tail_frames[f_idx], img, alpha))
                            if f_idx == blend_len - 1:
                                tail_frames.clear()
                        elif keep_tail > 0 and f_idx >= tail_start_idx:
                            next_tail_frames.append(img)
                        else:
                            _encode_video_frame(img)

                    if decoded_any:
                        tail_frames = next_tail_frames
                        pending_l_cut_handle = next_l_cut_handle
                        prev_edit = edit
                        prev_music_source = active_m_src

                        assembled_start_s = round(timeline_cursor / float(AUDIO_SAMPLE_RATE), 3)
                        assembled_dur_s = round(clip_sample_count / float(AUDIO_SAMPLE_RATE), 3)
                        scene_timings.append((assembled_start_s, assembled_dur_s))

                        t_in = round(trim_in_frames / float(TARGET_FPS), 2)
                        t_out = round(trim_out_frames / float(TARGET_FPS), 2)
                        total_trimmed_sec += t_in + t_out
                        if edit is not None and s_idx < total_scenes - 1 and edit.transition_to_next in ("j_cut", "l_cut"):
                            j_l_cut_count += 1
                        prof = profiles_by_sid.get(sc["id"])
                        report_edits.append(
                            {
                                "scene_id": sc["id"],
                                "scene_index": int(sc.get("scene_index") or (s_idx + 1)),
                                "title": str(sc.get("title") or f"Scene {s_idx + 1}"),
                                "video_media_id": sc.get("video_media_id"),
                                "tts_media_id": sc.get("tts_media_id"),
                                "source_duration_sec": round(total_virtual_frames / float(TARGET_FPS), 2),
                                "assembled_start_sec": round(assembled_start_s, 2),
                                "assembled_duration_sec": round(assembled_dur_s, 2),
                                "trim_in_sec": t_in,
                                "trim_out_sec": t_out,
                                "transition_to_next": edit.transition_to_next if edit else ("crossfade" if xfade_frames > 0 else "hard_cut"),
                                "audio_overlap_sec": edit.audio_overlap_sec if edit else round(crossfade_sec, 2),
                                "fill_tail_room_tone": bool(edit.fill_tail_room_tone) if edit else False,
                                "room_tone_patched": bool(was_room_tone_patched),
                                "tail_drop_db": prof.tail_drop_db if prof else 0.0,
                                "rationale": edit.rationale if edit else "Raw stitch (Smart Stitch disabled).",
                            }
                        )

                    b1 = (_empty_f32(), _empty_f32())
                    b2 = (_empty_f32(), _empty_f32())
                    b3 = (_empty_f32(), _empty_f32())
                    gc.collect()

            for tf in tail_frames:
                _encode_video_frame(tf)
            tail_frames.clear()

            if encoded_frame_count == 0:
                raise ValueError("Failed to decode frames from rendered scene videos.")

            for pkt in vstream.encode(None):
                vout.mux(pkt)

        # Free full film score before final master sum & AAC encoding
        film_score_stereo = (_empty_f32(), _empty_f32())
        _emit_progress(82, "Mastering True Stereo 48 kHz 3-bus audio mix (256 kbps AAC)...")
        if smart_stitch and has_any_music:
            _apply_timeline_continuous_music_ducking(bus3_stereo, bus1_stereo, bus2_stereo, music_spans)
        if has_any_music:
            _apply_stereo_music_outro_fade(bus3_stereo, fade_sec=1.2)
        final_audio_stereo = _sum_three_stereo_buses_master(bus1_stereo, bus2_stereo, bus3_stereo)
        bus1_stereo = (_empty_f32(), _empty_f32())
        bus2_stereo = (_empty_f32(), _empty_f32())
        bus3_stereo = (_empty_f32(), _empty_f32())
        gc.collect()

        with av.open(str(a_tmp_path), mode="w", format="mp4") as aout:
            astream = aout.add_stream("aac", rate=AUDIO_SAMPLE_RATE)
            astream.layout = "stereo"
            astream.bit_rate = MASTER_AUDIO_BITRATE
            _write_stereo_audio_samples_to_stream(aout, astream, final_audio_stereo)
        final_audio_stereo = (_empty_f32(), _empty_f32())
        gc.collect()

        _emit_progress(91, "Interleaving faststart MP4 & generating subtitles...")
        _remux_interleaved_faststart_mp4(v_tmp_path, a_tmp_path, final_tmp_path)
        mp4_bytes = final_tmp_path.read_bytes()

    _emit_progress(96, "Saving final film to Media Vault...")
    stored_mp4 = storage.put_bytes(mp4_bytes, ".mp4", mime_type="video/mp4")
    mp4_media = db.create_media_file(project_id, stored_mp4, "video/mp4", len(mp4_bytes))

    srt_media_id = None
    if include_subtitles:
        srt_text = build_srt_text(scenes, crossfade_sec=crossfade_sec, scene_timings=scene_timings or None)
        srt_bytes = srt_text.encode("utf-8")
        stored_srt = storage.put_bytes(srt_bytes, ".srt", mime_type="text/plain; charset=utf-8")
        srt_media = db.create_media_file(project_id, stored_srt, "text/plain; charset=utf-8", len(srt_bytes))
        srt_media_id = srt_media["id"]

    stitch_report = {
        "enabled": bool(smart_stitch),
        "ai_used": bool(ai_used),
        "engine": engine_label,
        "summary": stitch_summary,
        "total_trimmed_sec": round(total_trimmed_sec, 2),
        "room_tone_patched_count": room_tone_patched_count,
        "j_l_cut_count": j_l_cut_count,
        "equal_power_crossfade": bool(smart_stitch),
        "continuous_timeline_ducking": bool(smart_stitch and has_any_music),
        "crossfade_sec": round(crossfade_sec, 2),
        "edits": report_edits,
    }

    db.update_project_fields(
        project_id,
        final_video_media_id=mp4_media["id"],
        final_srt_media_id=srt_media_id,
        stitch_report_json=json.dumps(stitch_report),
        status="assembled",
    )

    total_duration = round(encoded_frame_count / float(TARGET_FPS), 1)
    music_note = " + True Stereo Lyria 3-bus mix" if has_any_music else " • True Stereo 48 kHz"
    stitch_note = (
        f" • Smart Stitch ({'AI' if ai_used else 'DSP'}"
        + (f", -{total_trimmed_sec:.1f}s dead air" if total_trimmed_sec >= 0.1 else "")
        + ")"
        if smart_stitch
        else ""
    )
    return {
        "final_video_media_id": mp4_media["id"],
        "final_srt_media_id": srt_media_id,
        "scene_count": len(scenes),
        "total_duration_sec": total_duration,
        "has_music_mix": has_any_music,
        "audio_format": "True Stereo 48 kHz / 256 kbps AAC",
        "stitch_report": stitch_report,
        "message": f"Assembled {len(scenes)}-scene film ({total_duration}s MP4 + SRT{music_note}{stitch_note})",
    }


def build_project_audio_stems_zip_bytes(
    project_id: str,
    *,
    ambient_duck_db: float = -14.0,
    music_gain_db: float = 0.0,
    music_duck_db: float = -17.0,
    crossfade_sec: float = 0.25,
    smart_stitch: bool = True,
    smart_stitch_use_ai: bool = False,
) -> tuple[bytes, str]:
    """Export time-aligned True Stereo 48 kHz 16-bit WAV stems (Dialogue/Foley, Narrator, Lyria Music, Master Mix) as a ZIP."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    scenes = [s for s in db.list_scenes(project_id) if s.get("video_media_id")]
    if not scenes:
        raise ValueError("Render at least one scene clip before exporting audio stems.")

    storage = get_media_storage()
    xfade_frames = max(0, min(TARGET_FPS, int(round(crossfade_sec * TARGET_FPS))))
    xfade_samples = int(round((xfade_frames / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))
    film_score_stereo = _load_project_film_score_stereo(project, storage)

    edits_by_sid: dict[str, SmartStitchShotEdit] = {}
    engine_label = "Classic Raw Stitch"
    if smart_stitch:
        edits_by_sid, _profiles_by_sid, _ai_used, engine_label, _summary = _plan_project_smart_stitch(
            project,
            scenes,
            storage,
            crossfade_sec=crossfade_sec,
            use_ai=smart_stitch_use_ai,
            reuse_saved_report=True,
        )

    bus1_stereo: tuple[array.array, array.array] = (_empty_f32(), _empty_f32())
    bus2_stereo: tuple[array.array, array.array] = (_empty_f32(), _empty_f32())
    bus3_stereo: tuple[array.array, array.array] = (_empty_f32(), _empty_f32())
    music_spans: list[dict[str, Any]] = []
    manifest_lines: list[str] = [
        f"StoryCraft Multi-Stem Audio Export — {project.get('title', 'Untitled Film')}",
        f"Format: True Stereo (2ch), {AUDIO_SAMPLE_RATE} Hz, 16-bit PCM WAV (all stems start identically at 00:00:00.000)",
        "Audio Models: Bus 1 = Gemini Omni 1.2 Flash | Bus 2 = Gemini 3.8 Flash TTS | Bus 3 = Vertex AI Lyria 3 Pro",
        f"Mix Settings: ambient_duck_db={ambient_duck_db:+.1f} dB, music_gain_db={music_gain_db:+.1f} dB, "
        f"music_duck_db={music_duck_db:+.1f} dB, crossfade={crossfade_sec:.2f}s, "
        f"smart_stitch={'ON (' + engine_label + ')' if smart_stitch else 'OFF'}",
        "",
        "Included Stems:",
        "  - 01_dialogue_and_foley.wav : True Stereo on-screen character dialogue & spatial video foley (Bus 1)",
        "  - 02_narrator_voiceover.wav : Loudness-calibrated center-channel studio narrator voiceover (Bus 2)",
        "  - 03_music_score.wav        : True Stereo Lyria 3 Pro film score & cues with speech ducking (Bus 3)",
        "  - 04_full_master_mix.wav    : Combined stereo-linked soft-limited master mix matching Final MP4 (256 kbps AAC)",
        "",
        "Scene Timeline Breakdown:",
    ]

    has_any_music = False
    prev_had_tail = False
    prev_edit: Optional[SmartStitchShotEdit] = None
    prev_music_source = "none"
    pending_l_cut_handle: Optional[tuple[array.array, array.array]] = None
    total_scenes = len(scenes)

    for s_idx, sc in enumerate(scenes):
        v_media = db.get_media_file(sc["video_media_id"])
        if not v_media or not storage.exists(v_media["stored_filename"]):
            continue
        dur_sec = int(sc.get("duration_sec") or 8)
        frame_count = max(TARGET_FPS, dur_sec * TARGET_FPS)
        with storage.local_copy(v_media["stored_filename"]) as v_path:
            raw_ambient_stereo = _decode_audio_stereo_float(v_path, AUDIO_SAMPLE_RATE)

        has_ambient = bool(raw_ambient_stereo[0])
        has_native_omni_narration, has_native_char_dialogue, eff_mode_pre = _inspect_scene_audio_flags(
            sc, has_ambient
        )

        tts: FloatSamples = _empty_f32()
        if eff_mode_pre == "narration" and not has_native_omni_narration and sc.get("tts_media_id"):
            t_media = db.get_media_file(sc["tts_media_id"])
            if t_media and storage.exists(t_media["stored_filename"]):
                with storage.local_copy(t_media["stored_filename"]) as t_path:
                    tts = _calibrate_loudness_mono(_read_audio_file_mono_float(t_path, AUDIO_SAMPLE_RATE))

        tts_offset = int(0.25 * AUDIO_SAMPLE_RATE)
        base_samples = int(round((frame_count / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))
        if tts:
            needed_samples = tts_offset + len(tts) + int(0.2 * AUDIO_SAMPLE_RATE)
            if needed_samples > base_samples:
                max_pad_frames = int(4.5 * TARGET_FPS)
                extra_frames = min(
                    max_pad_frames,
                    math.ceil(((needed_samples - base_samples) / float(AUDIO_SAMPLE_RATE)) * TARGET_FPS),
                )
                if extra_frames > 0:
                    frame_count += extra_frames

        edit = edits_by_sid.get(sc["id"]) if smart_stitch else None
        trim_in_frames = 0
        trim_out_frames = 0
        if edit is not None:
            trim_in_frames = max(0, int(round(edit.trim_in_sec * TARGET_FPS)))
            trim_out_frames = max(0, int(round(edit.trim_out_sec * TARGET_FPS)))
            if frame_count - trim_in_frames - trim_out_frames < TARGET_FPS:
                trim_in_frames = 0
                trim_out_frames = 0

        kept_frames = frame_count - trim_in_frames - trim_out_frames
        trim_in_samples = int(round((trim_in_frames / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))
        clip_sample_count = int(round((kept_frames / float(TARGET_FPS)) * AUDIO_SAMPLE_RATE))
        trim_out_end_sample = trim_in_samples + clip_sample_count

        if trim_in_samples > 0 or trim_out_frames > 0:
            amb_l_raw, amb_r_raw = raw_ambient_stereo
            n_amb_raw = min(len(amb_l_raw), len(amb_r_raw))
            lo_s = min(n_amb_raw, trim_in_samples)
            hi_s = min(n_amb_raw, trim_out_end_sample)
            ambient_stereo: StereoSamples = (
                array.array("f", amb_l_raw[lo_s:hi_s]),
                array.array("f", amb_r_raw[lo_s:hi_s]),
            )
            if tts:
                if trim_in_samples <= tts_offset:
                    tts_offset -= trim_in_samples
                else:
                    cut_tts = trim_in_samples - tts_offset
                    tts = array.array("f", tts[cut_tts:]) if cut_tts < len(tts) else _empty_f32()
                    tts_offset = 0
        else:
            ambient_stereo = raw_ambient_stereo

        if smart_stitch and (edit is None or edit.fill_tail_room_tone) and ambient_stereo[0]:
            patched_l, patched_r, tail_patched = patch_dead_audio_tail_stereo(
                ambient_stereo[0],
                ambient_stereo[1],
                clip_sample_count,
                sample_rate=AUDIO_SAMPLE_RATE,
            )
            if tail_patched:
                ambient_stereo = (patched_l, patched_r)
            if s_idx > 0:
                h_l, h_r, head_patched = patch_dead_audio_head_stereo(
                    ambient_stereo[0],
                    ambient_stereo[1],
                    sample_rate=AUDIO_SAMPLE_RATE,
                )
                if head_patched:
                    ambient_stereo = (h_l, h_r)

        will_xfade = bool(prev_had_tail and xfade_frames > 0 and kept_frames > xfade_frames)
        planned_overlap = min(xfade_samples, len(bus1_stereo[0]), clip_sample_count) if will_xfade else 0
        timeline_cursor = max(0, len(bus3_stereo[0]) - planned_overlap)

        scene_cue_stereo = (
            _load_scene_cue_stereo(sc, storage)
            if sc.get("music_source") == "scene_cue"
            else (_empty_f32(), _empty_f32())
        )
        b1, b2, b3, eff_mode, active_m_src = _mix_scene_three_buses_stereo(
            sc,
            clip_sample_count=clip_sample_count,
            ambient_stereo=ambient_stereo,
            tts=tts,
            tts_offset=tts_offset,
            has_native_omni_narration=has_native_omni_narration,
            has_native_char_dialogue=has_native_char_dialogue,
            film_score_stereo=film_score_stereo,
            scene_cue_stereo=scene_cue_stereo,
            timeline_sample_cursor=timeline_cursor,
            ambient_duck_db=ambient_duck_db,
            music_gain_db=music_gain_db,
            music_duck_db=music_duck_db,
        )
        if smart_stitch:
            b3, active_m_src = _slice_raw_music_for_scene_stereo(
                sc,
                eff_mode=eff_mode,
                clip_sample_count=clip_sample_count,
                film_score_stereo=film_score_stereo,
                scene_cue_stereo=scene_cue_stereo,
                timeline_sample_cursor=timeline_cursor,
            )
            scene_music_trim_db = float(sc.get("music_gain_db") or 0.0)
            base_music_gain = 10.0 ** ((music_gain_db + scene_music_trim_db) / 20.0)
            duck_ratio = 10.0 ** (music_duck_db / 20.0)
            bed_ratio = max(duck_ratio, 10.0 ** (-9.0 / 20.0))
            use_tts_flag = bool(tts) and eff_mode == "narration" and not has_native_omni_narration
            music_spans.append(
                {
                    "start": timeline_cursor,
                    "end": timeline_cursor + clip_sample_count,
                    "mode": eff_mode,
                    "active_music": active_m_src,
                    "use_tts": use_tts_flag,
                    "has_native_omni_narration": has_native_omni_narration,
                    "base_music_gain": base_music_gain,
                    "duck_ratio": duck_ratio,
                    "bed_ratio": bed_ratio,
                }
            )

        if active_m_src != "none":
            has_any_music = True

        video_trim_db = float(sc.get("video_audio_gain_db") or 0.0)
        foley_bal = (10.0 ** (-5.0 / 20.0)) if (eff_mode == "music_action" and active_m_src != "none") else 1.0
        eff_b1_handle_gain = (10.0 ** (video_trim_db / 20.0)) * foley_bal

        if smart_stitch and pending_l_cut_handle is not None:
            mix_l_cut_postlap_into_incoming(b1, pending_l_cut_handle, start_offset=planned_overlap, gain_scale=0.82)
            pending_l_cut_handle = None

        if smart_stitch and prev_edit is not None and prev_edit.transition_to_next == "j_cut" and bus1_stereo[0]:
            j_extra = max(0, int(round(prev_edit.audio_overlap_sec * AUDIO_SAMPLE_RATE)) - planned_overlap)
            j_prelap = _extract_scene_j_cut_prelap(
                raw_ambient_stereo,
                ambient_stereo,
                trim_in_samples=trim_in_samples,
                j_len=j_extra,
                gain=eff_b1_handle_gain,
            )
            if j_prelap is not None:
                mix_j_cut_prelap_into_timeline(bus1_stereo, j_prelap, gain_scale=0.82)

        next_l_cut_handle: Optional[tuple[array.array, array.array]] = None
        if smart_stitch and edit is not None and edit.transition_to_next == "l_cut" and s_idx < total_scenes - 1:
            l_extra = max(0, int(round(edit.audio_overlap_sec * AUDIO_SAMPLE_RATE)) - xfade_samples)
            next_l_cut_handle = _extract_scene_l_cut_postlap(
                raw_ambient_stereo,
                ambient_stereo,
                trim_out_end_sample=trim_out_end_sample,
                l_len=l_extra,
                gain=eff_b1_handle_gain,
            )

        start_s = timeline_cursor / float(AUDIO_SAMPLE_RATE)
        end_s = (timeline_cursor + clip_sample_count) / float(AUDIO_SAMPLE_RATE)
        trim_note = (
            f" trim=({trim_in_frames/TARGET_FPS:.2f}s/{trim_out_frames/TARGET_FPS:.2f}s)"
            if (trim_in_frames or trim_out_frames)
            else ""
        )
        manifest_lines.append(
            f"  Scene {sc['scene_index']:02d} [{start_s:05.2f}s - {end_s:05.2f}s] "
            f"mode={eff_mode:<12s} music={active_m_src:<10s}{trim_note} | {sc.get('title', '')}"
        )

        if will_xfade:
            if smart_stitch:
                overlap_append_stereo_bus_equal_power(bus1_stereo, b1, planned_overlap)
            else:
                _overlap_append_stereo_bus(bus1_stereo, b1, planned_overlap)
            _overlap_append_stereo_bus(bus2_stereo, b2, planned_overlap)
            if smart_stitch and not (prev_music_source == "film_score" and active_m_src == "film_score"):
                overlap_append_stereo_bus_equal_power(bus3_stereo, b3, planned_overlap)
            else:
                _overlap_append_stereo_bus(bus3_stereo, b3, planned_overlap)
        else:
            bus1_stereo[0].extend(b1[0])
            bus1_stereo[1].extend(b1[1])
            bus2_stereo[0].extend(b2[0])
            bus2_stereo[1].extend(b2[1])
            bus3_stereo[0].extend(b3[0])
            bus3_stereo[1].extend(b3[1])

        pending_l_cut_handle = next_l_cut_handle
        prev_edit = edit
        prev_music_source = active_m_src
        body_frames_len = kept_frames - (xfade_frames if will_xfade else 0)
        prev_had_tail = bool(xfade_frames > 0 and s_idx < total_scenes - 1 and body_frames_len > xfade_frames)

    if not bus1_stereo[0]:
        raise ValueError("No audio timeline could be rendered from scene clips.")

    film_score_stereo = (_empty_f32(), _empty_f32())
    if smart_stitch and has_any_music:
        _apply_timeline_continuous_music_ducking(bus3_stereo, bus1_stereo, bus2_stereo, music_spans)
    if has_any_music:
        _apply_stereo_music_outro_fade(bus3_stereo, fade_sec=1.2)
    master_stereo = _sum_three_stereo_buses_master(bus1_stereo, bus2_stereo, bus3_stereo)
    gc.collect()

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("01_dialogue_and_foley.wav", _encode_stereo_float_to_wav_bytes(bus1_stereo))
        zf.writestr("02_narrator_voiceover.wav", _encode_stereo_float_to_wav_bytes(bus2_stereo))
        zf.writestr("03_music_score.wav", _encode_stereo_float_to_wav_bytes(bus3_stereo))
        zf.writestr("04_full_master_mix.wav", _encode_stereo_float_to_wav_bytes(master_stereo))
        zf.writestr("stems_readme.txt", "\n".join(manifest_lines) + "\n")

    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(project.get("title") or "storycraft")).strip("_")[:48] or "storycraft"
    filename = f"storycraft_stems_{slug}.zip"
    return zip_buf.getvalue(), filename
