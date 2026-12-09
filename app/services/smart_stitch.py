"""AI Smart Stitch: Signal + Motion Analysis, Gemini Multimodal EDL Editor & Cinema Audio Bridging.

Eliminates dead-air tails, digital-zero audio cliffs, linear crossfade loudness dips,
and abrupt per-shot audio cuts when assembling multi-shot generative films.
"""

from __future__ import annotations

import array
import io
import logging
import math
import statistics
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Optional, Sequence, Union

import av
from PIL import Image, ImageChops, ImageDraw, ImageStat
from pydantic import BaseModel, Field

from app.config import MODEL_VISION_QA, get_settings
from app.security import sanitize_error
from app.services.gemini_client import gemini_service

logger = logging.getLogger("storycraft.smart_stitch")

TARGET_FPS = 24
AUDIO_SAMPLE_RATE = 48000
RMS_WIN_SEC = 0.05  # 50 ms analysis window
RMS_WIN_SAMPLES = int(AUDIO_SAMPLE_RATE * RMS_WIN_SEC)  # 2400 samples

MIN_KEPT_SHOT_SEC = 1.5
MIN_KEPT_RATIO = 0.55
MAX_TRIM_IN_SEC = 1.2
MAX_TRIM_OUT_SEC = 2.5
BREATH_PAD_AFTER_SPEECH_SEC = 0.18
BREATH_PAD_BEFORE_SPEECH_SEC = 0.08
MAX_AUDIO_OVERLAP_SEC = 0.65
MAX_INLINE_AI_JUNCTIONS = 12

FloatSamples = Union[array.array, list[float]]
StereoSamples = tuple[FloatSamples, FloatSamples]


# ---------------------------------------------------------------------------
# Strict Pydantic schemas for Gemini Multimodal Assistant Editor EDL output
# ---------------------------------------------------------------------------


class SmartStitchShotEdit(BaseModel):
    scene_index: int = Field(ge=1, le=200)
    trim_in_sec: float = Field(
        default=0.0,
        ge=0.0,
        le=MAX_TRIM_IN_SEC,
        description="Seconds of dead lead-in to trim from start of shot (0.0 if none).",
    )
    trim_out_sec: float = Field(
        default=0.0,
        ge=0.0,
        le=MAX_TRIM_OUT_SEC,
        description="Seconds of dead tail or lingering silence to trim from end of shot (0.0 if none).",
    )
    transition_to_next: Literal["hard_cut", "j_cut", "l_cut", "crossfade"] = Field(
        default="j_cut",
        description="Audio/visual bridge style into the following shot.",
    )
    audio_overlap_sec: float = Field(
        default=0.35,
        ge=0.0,
        le=MAX_AUDIO_OVERLAP_SEC,
        description="Audio handle overlap duration in seconds for J-cut, L-cut, or crossfade.",
    )
    fill_tail_room_tone: bool = Field(
        default=True,
        description="Synthesize/extend natural room tone if shot audio ends or dips before the visual cut.",
    )
    rationale: str = Field(
        default="",
        max_length=240,
        description="Concise 1-sentence editorial rationale for this cut decision.",
    )


class SmartStitchPlanResponse(BaseModel):
    summary: str = Field(
        default="",
        max_length=320,
        description="Concise 1-2 sentence overview of the film's Smart Stitch pacing & audio smoothing pass.",
    )
    edits: list[SmartStitchShotEdit] = Field(default_factory=list)


@dataclass
class ShotSignalProfile:
    """Acoustic, speech-boundary, and visual-motion profile for one rendered shot."""

    scene_id: str
    scene_index: int
    title: str
    audio_mode: str
    source_duration_sec: float
    target_frame_count: int
    src_frame_count: int
    audio_duration_sec: float
    missing_audio_tail_sec: float
    active_rms_median: float
    tail_05s_rms: float
    tail_drop_db: float
    head_quiet_sec: float
    tail_quiet_sec: float
    first_speech_sec: Optional[float]
    last_speech_sec: Optional[float]
    has_separate_tts: bool
    tts_end_sec: float
    tts_tail_gap_sec: float
    body_motion_score: float
    head_motion_score: float
    tail_motion_score: float
    tail_is_static: bool
    rms_curve_10hz: list[float] = field(default_factory=list)
    head_thumb_frames: list[Image.Image] = field(default_factory=list)
    tail_thumb_frames: list[Image.Image] = field(default_factory=list)
    tail_audio_snippet: array.array = field(default_factory=lambda: array.array("f"))
    head_audio_snippet: array.array = field(default_factory=lambda: array.array("f"))


# ---------------------------------------------------------------------------
# Compact Audio DSP Helpers (Equal-Power Crossfades & Room-Tone Continuity)
# ---------------------------------------------------------------------------


def _empty_f32() -> array.array:
    return array.array("f")


def _zeros_f32(n: int) -> array.array:
    if n <= 0:
        return array.array("f")
    return array.array("f", [0.0]) * n


def _window_rms_stereo(
    left: FloatSamples,
    right: FloatSamples,
    total_samples: int,
    win_samples: int = RMS_WIN_SAMPLES,
) -> list[float]:
    """Compute per-window stereo RMS envelope across `total_samples` (0.0 beyond decoded audio length)."""
    n_avail = min(len(left), len(right))
    n_wins = max(1, (total_samples + win_samples - 1) // win_samples)
    out = [0.0] * n_wins
    for w in range(n_wins):
        s0 = w * win_samples
        s1 = min(total_samples, s0 + win_samples)
        if s0 >= n_avail or s1 <= s0:
            out[w] = 0.0
            continue
        end = min(s1, n_avail)
        sq = 0.0
        cnt = 0
        # Stride by 4 samples (12 kHz effective sampling) for fast, accurate RMS envelope
        for i in range(s0, end, 4):
            lv = left[i]
            rv = right[i]
            sq += 0.5 * (lv * lv + rv * rv)
            cnt += 1
        out[w] = math.sqrt(sq / cnt) if cnt > 0 else 0.0
    return out


def _window_rms_mono(
    samples: FloatSamples,
    total_samples: int,
    *,
    offset_samples: int = 0,
    win_samples: int = RMS_WIN_SAMPLES,
) -> list[float]:
    """Compute per-window mono RMS envelope aligned at `offset_samples`."""
    n_avail = len(samples)
    n_wins = max(1, (total_samples + win_samples - 1) // win_samples)
    out = [0.0] * n_wins
    if n_avail == 0:
        return out
    for w in range(n_wins):
        s0 = w * win_samples - offset_samples
        s1 = s0 + win_samples
        if s1 <= 0 or s0 >= n_avail:
            out[w] = 0.0
            continue
        lo = max(0, s0)
        hi = min(n_avail, s1)
        sq = 0.0
        cnt = 0
        for i in range(lo, hi, 4):
            v = samples[i]
            sq += v * v
            cnt += 1
        out[w] = math.sqrt(sq / cnt) if cnt > 0 else 0.0
    return out


def overlap_append_bus_equal_power(
    timeline: array.array,
    incoming: FloatSamples,
    overlap: int,
) -> None:
    """Append `incoming` onto `timeline` using an equal-power cosine/sine crossfade (zero -3 dB dip)."""
    if overlap > 0 and timeline and incoming:
        ov = min(overlap, len(timeline), len(incoming))
        base = len(timeline) - ov
        half_pi = math.pi * 0.5
        denom = float(ov + 1)
        for k in range(ov):
            alpha = (k + 1) / denom
            theta = alpha * half_pi
            timeline[base + k] = timeline[base + k] * math.cos(theta) + incoming[k] * math.sin(theta)
        timeline.extend(incoming[ov:])
    else:
        timeline.extend(incoming)


def overlap_append_stereo_bus_equal_power(
    timeline: tuple[array.array, array.array],
    incoming: StereoSamples,
    overlap: int,
) -> None:
    """Append True Stereo `incoming` onto `timeline` with equal-power cosine/sine crossfade on both channels."""
    overlap_append_bus_equal_power(timeline[0], incoming[0], overlap)
    overlap_append_bus_equal_power(timeline[1], incoming[1], overlap)


def extract_room_tone_donor_stereo(
    amb_l: FloatSamples,
    amb_r: FloatSamples,
    *,
    donor_sec: float = 0.50,
    sample_rate: int = AUDIO_SAMPLE_RATE,
) -> Optional[tuple[array.array, array.array]]:
    """Extract a clean, speech-free room-tone / ambience donor slice from the shot's own audio.

    Selects the steadiest low-to-mid energy active segment (15th-45th percentile RMS, excluding
    digital silence and loud speech transients) so patched tails match the exact room acoustic.
    """
    n = min(len(amb_l), len(amb_r))
    min_donor = int(0.18 * sample_rate)
    if n < min_donor:
        return None

    donor_len = min(int(donor_sec * sample_rate), max(min_donor, n // 3))
    step = max(int(0.05 * sample_rate), donor_len // 4)
    candidates: list[tuple[float, float, int]] = []  # (rms, peak, start_idx)

    for start in range(0, n - donor_len + 1, step):
        sq = 0.0
        peak = 0.0
        cnt = 0
        for i in range(start, start + donor_len, 8):
            lv = abs(amb_l[i])
            rv = abs(amb_r[i])
            m = lv if lv >= rv else rv
            if m > peak:
                peak = m
            sq += 0.5 * (lv * lv + rv * rv)
            cnt += 1
        rms = math.sqrt(sq / cnt) if cnt > 0 else 0.0
        # Must be genuinely audible room tone (not digital zero)
        if rms >= 0.0025:
            candidates.append((rms, peak, start))

    if not candidates:
        return None

    # Sort by RMS and pick around the 25th-35th percentile (natural room floor, avoiding loud dialogue)
    candidates.sort(key=lambda item: item[0])
    # Prefer segments with low crest factor (steady ambience, not sharp transient clicks/speech)
    lo_idx = max(0, int(len(candidates) * 0.15))
    hi_idx = max(lo_idx + 1, min(len(candidates), int(len(candidates) * 0.50) + 1))
    band = candidates[lo_idx:hi_idx]
    best_rms, _best_peak, best_start = min(band, key=lambda item: item[1] / max(item[0], 1e-5))

    # Trim gently if donor RMS is unusually loud (e.g. entire clip was loud foley) so tail patch stays tasteful
    scale = min(1.0, 0.045 / best_rms) if best_rms > 0.045 else 1.0
    dl = array.array("f", (amb_l[i] * scale for i in range(best_start, best_start + donor_len)))
    dr = array.array("f", (amb_r[i] * scale for i in range(best_start, best_start + donor_len)))
    return dl, dr


def _synthesize_pingpong_bed(
    donor: tuple[array.array, array.array],
    length: int,
    *,
    xfade_samples: int = int(0.06 * AUDIO_SAMPLE_RATE),
) -> tuple[array.array, array.array]:
    """Generate a seamless `length`-sample stereo ambient bed via ping-pong equal-power looping."""
    dl, dr = donor
    dlen = min(len(dl), len(dr))
    if dlen <= 0 or length <= 0:
        return _zeros_f32(max(0, length)), _zeros_f32(max(0, length))

    # Build a forward + reversed ping-pong unit with equal-power internal splice so zero rhythmic click occurs
    xf = min(xfade_samples, dlen // 4)
    if dlen >= length:
        return array.array("f", dl[:length]), array.array("f", dr[:length])

    rev_l = array.array("f", reversed(dl))
    rev_r = array.array("f", reversed(dr))
    out_l = array.array("f", dl)
    out_r = array.array("f", dr)
    forward = False
    while len(out_l) < length:
        seg_l = dl if forward else rev_l
        seg_r = dr if forward else rev_r
        overlap_append_stereo_bus_equal_power((out_l, out_r), (seg_l, seg_r), xf)
        forward = not forward
    return array.array("f", out_l[:length]), array.array("f", out_r[:length])


def patch_dead_audio_tail_stereo(
    amb_l: FloatSamples,
    amb_r: FloatSamples,
    target_samples: int,
    *,
    sample_rate: int = AUDIO_SAMPLE_RATE,
) -> tuple[array.array, array.array, bool]:
    """Ensure stereo Bus 1 audio never drops to an unnatural digital-zero cliff before `target_samples`.

    Returns `(patched_l, patched_r, was_patched)`.
    """
    n_avail = min(len(amb_l), len(amb_r))
    out_l = array.array("f", amb_l[: min(n_avail, target_samples)])
    out_r = array.array("f", amb_r[: min(n_avail, target_samples)])
    if len(out_l) < target_samples:
        pad = target_samples - len(out_l)
        out_l.extend([0.0] * pad)
        out_r.extend([0.0] * pad)

    if target_samples <= int(0.4 * sample_rate) or n_avail < int(0.3 * sample_rate):
        return out_l, out_r, False

    rms_curve = _window_rms_stereo(out_l, out_r, target_samples, win_samples=RMS_WIN_SAMPLES)
    active = [r for r in rms_curve if r >= 0.003]
    if len(active) < 4:
        return out_l, out_r, False

    med_rms = statistics.median(active)
    # Trigger tail fill if either:
    # 1) decoded audio literally stopped short of target_samples by >= 60ms, OR
    # 2) trailing windows plummeted below 18% of median active RMS (<= -15 dB unnatural cliff)
    cliff_thresh = max(0.0022, min(0.010, med_rms * 0.18))
    dead_tail_wins = 0
    for r in reversed(rms_curve):
        if r < cliff_thresh:
            dead_tail_wins += 1
        else:
            break

    missing_samples = max(0, target_samples - n_avail)
    if dead_tail_wins < 2 and missing_samples < int(0.06 * sample_rate):
        return out_l, out_r, False

    donor = extract_room_tone_donor_stereo(amb_l, amb_r, sample_rate=sample_rate)
    if donor is None:
        return out_l, out_r, False

    # Cap how far back we patch (at most last 2.2s) so we never overwrite intentional mid-scene quiet beats
    max_patch_samples = min(int(2.2 * sample_rate), target_samples // 2)
    dead_start_from_rms = target_samples - dead_tail_wins * RMS_WIN_SAMPLES
    dead_start = min(dead_start_from_rms, n_avail)
    dead_start = max(target_samples - max_patch_samples, max(0, dead_start))
    patch_len = target_samples - dead_start
    if patch_len < int(0.06 * sample_rate):
        return out_l, out_r, False

    xfade = min(int(0.08 * sample_rate), patch_len // 2, dead_start)
    synth_start = max(0, dead_start - xfade)
    synth_len = target_samples - synth_start
    bed_l, bed_r = _synthesize_pingpong_bed(donor, synth_len)

    # Blend room-tone bed smoothly into the decaying tail using equal-power crossfade
    half_pi = math.pi * 0.5
    fade_n = max(1, xfade)
    for k in range(synth_len):
        idx = synth_start + k
        if k < fade_n:
            alpha = (k + 1) / float(fade_n + 1)
            theta = alpha * half_pi
            # Blend existing decaying signal with rising room-tone bed
            out_l[idx] = out_l[idx] * math.cos(theta) + bed_l[k] * math.sin(theta)
            out_r[idx] = out_r[idx] * math.cos(theta) + bed_r[k] * math.sin(theta)
        else:
            # Keep any residual faint original audio + steady room tone so transition is organic
            out_l[idx] = out_l[idx] * 0.25 + bed_l[k] * 0.90
            out_r[idx] = out_r[idx] * 0.25 + bed_r[k] * 0.90

    return out_l, out_r, True


def patch_dead_audio_head_stereo(
    amb_l: FloatSamples,
    amb_r: FloatSamples,
    *,
    sample_rate: int = AUDIO_SAMPLE_RATE,
) -> tuple[array.array, array.array, bool]:
    """Fill an unnatural digital-zero opening lead-in (when visual motion kept the opening frames) with matched room tone."""
    n = min(len(amb_l), len(amb_r))
    out_l = array.array("f", amb_l[:n])
    out_r = array.array("f", amb_r[:n])
    if n <= int(0.4 * sample_rate):
        return out_l, out_r, False

    rms_curve = _window_rms_stereo(out_l, out_r, n, win_samples=RMS_WIN_SAMPLES)
    active = [r for r in rms_curve if r >= 0.003]
    if len(active) < 4:
        return out_l, out_r, False

    med_rms = statistics.median(active)
    cliff_thresh = max(0.0022, min(0.010, med_rms * 0.18))
    dead_head_wins = 0
    for r in rms_curve:
        if r < cliff_thresh:
            dead_head_wins += 1
        else:
            break

    if dead_head_wins < 2:
        return out_l, out_r, False

    donor = extract_room_tone_donor_stereo(out_l, out_r, sample_rate=sample_rate)
    if donor is None:
        return out_l, out_r, False

    max_patch_samples = min(int(1.2 * sample_rate), n // 3)
    dead_end = min(max_patch_samples, dead_head_wins * RMS_WIN_SAMPLES)
    if dead_end < int(0.08 * sample_rate):
        return out_l, out_r, False

    xfade = min(int(0.08 * sample_rate), dead_end // 2, n - dead_end)
    synth_len = dead_end + xfade
    bed_l, bed_r = _synthesize_pingpong_bed(donor, synth_len)

    half_pi = math.pi * 0.5
    fade_n = max(1, xfade)
    for k in range(synth_len):
        if k < dead_end:
            out_l[k] = out_l[k] * 0.25 + bed_l[k] * 0.85
            out_r[k] = out_r[k] * 0.25 + bed_r[k] * 0.85
        else:
            alpha = (k - dead_end + 1) / float(fade_n + 1)
            theta = alpha * half_pi
            out_l[k] = bed_l[k] * math.cos(theta) + out_l[k] * math.sin(theta)
            out_r[k] = bed_r[k] * math.cos(theta) + out_r[k] * math.sin(theta)

    return out_l, out_r, True


def mix_j_cut_prelap_into_timeline(
    timeline: tuple[array.array, array.array],
    prelap: tuple[array.array, array.array],
    *,
    gain_scale: float = 0.85,
) -> None:
    """Blend a lip-sync-safe J-cut pre-roll audio handle underneath the tail of `timeline`.

    Fades `prelap` smoothly IN (sin curve) right up to the end of `timeline`, where Shot N+1's
    frame-0 audio begins sample-locked in continuous sync.
    """
    pl_l, pl_r = prelap
    n_pre = min(len(pl_l), len(pl_r), len(timeline[0]), len(timeline[1]))
    if n_pre < 64:
        return
    base = len(timeline[0]) - n_pre
    half_pi = math.pi * 0.5
    denom = float(n_pre + 1)
    for k in range(n_pre):
        alpha = (k + 1) / denom
        theta = alpha * half_pi
        fade_in = math.sin(theta) * gain_scale
        # Gently yield outgoing tail slightly during the last half of the J-cut lead-in
        yield_out = 1.0 - 0.28 * (alpha * alpha)
        timeline[0][base + k] = timeline[0][base + k] * yield_out + pl_l[k] * fade_in
        timeline[1][base + k] = timeline[1][base + k] * yield_out + pl_r[k] * fade_in


def mix_l_cut_postlap_into_incoming(
    incoming: tuple[array.array, array.array],
    postlap: tuple[array.array, array.array],
    *,
    start_offset: int = 0,
    gain_scale: float = 0.85,
) -> None:
    """Blend a lip-sync-safe L-cut post-roll audio handle from Shot N decaying under Shot N+1's opening."""
    po_l, po_r = postlap
    n_in = min(len(incoming[0]), len(incoming[1]))
    avail = max(0, n_in - start_offset)
    n_post = min(len(po_l), len(po_r), avail)
    if n_post < 64:
        return
    half_pi = math.pi * 0.5
    denom = float(n_post + 1)
    for k in range(n_post):
        alpha = (k + 1) / denom
        theta = alpha * half_pi
        fade_out = math.cos(theta) * gain_scale
        idx = start_offset + k
        incoming[0][idx] = incoming[0][idx] + po_l[k] * fade_out
        incoming[1][idx] = incoming[1][idx] + po_r[k] * fade_out


# ---------------------------------------------------------------------------
# Shot Signal + Visual Motion Profiler
# ---------------------------------------------------------------------------


def _analyze_video_motion_and_boundary_frames(
    mp4_path: Path,
    src_frame_count: int,
    *,
    extract_thumbs: bool = False,
) -> tuple[float, float, float, list[Image.Image], list[Image.Image]]:
    """Compute lightweight head/body/tail visual motion scores + optional small boundary thumbs in 1 fast pass."""
    if src_frame_count <= 2 or not mp4_path.exists():
        return 0.0, 0.0, 0.0, [], []

    # Sample roughly every 4th frame (~6 fps) in tiny 96x54 grayscale for minimal CPU/RAM
    stride = max(1, min(6, src_frame_count // 28 or 1))
    head_cut = max(2, int(src_frame_count * 0.14))
    tail_cut = max(head_cut + 1, int(src_frame_count * 0.78))

    # Pick exact indices for 2 head thumbs & 3 tail thumbs if AI visual review is active
    head_thumb_idxs = {
        min(src_frame_count - 1, max(0, int(src_frame_count * 0.02))),
        min(src_frame_count - 1, max(1, int(src_frame_count * 0.09))),
    }
    tail_thumb_idxs = {
        min(src_frame_count - 1, max(0, int(src_frame_count * 0.80))),
        min(src_frame_count - 1, max(0, int(src_frame_count * 0.90))),
        max(0, src_frame_count - 2),
    }

    head_diffs: list[float] = []
    body_diffs: list[float] = []
    tail_diffs: list[float] = []
    head_thumbs: list[Image.Image] = []
    tail_thumbs: list[Image.Image] = []

    prev_gray: Optional[Image.Image] = None
    try:
        with av.open(str(mp4_path)) as container:
            if not container.streams.video:
                return 0.0, 0.0, 0.0, [], []
            for idx, frame in enumerate(container.decode(video=0)):
                need_thumb = extract_thumbs and (idx in head_thumb_idxs or idx in tail_thumb_idxs)
                need_motion = (idx % stride == 0) or (idx == src_frame_count - 1)
                if not need_thumb and not need_motion:
                    continue
                rgb = frame.to_image().convert("RGB")
                if need_thumb:
                    t_img = rgb.resize((128, 72), Image.Resampling.BILINEAR)
                    if idx in head_thumb_idxs and len(head_thumbs) < 2:
                        head_thumbs.append(t_img)
                    if idx in tail_thumb_idxs and len(tail_thumbs) < 3:
                        tail_thumbs.append(t_img)
                if need_motion:
                    gray = rgb.convert("L").resize((96, 54), Image.Resampling.BILINEAR)
                    if prev_gray is not None:
                        diff_img = ImageChops.difference(prev_gray, gray)
                        mean_diff = float(ImageStat.Stat(diff_img).mean[0])
                        if idx <= head_cut:
                            head_diffs.append(mean_diff)
                        elif idx >= tail_cut:
                            tail_diffs.append(mean_diff)
                        else:
                            body_diffs.append(mean_diff)
                    prev_gray = gray
    except Exception as exc:
        logger.warning("Smart Stitch motion scan skipped for %s: %s", mp4_path.name, sanitize_error(exc))

    body_score = float(statistics.median(body_diffs)) if body_diffs else (float(statistics.mean(head_diffs + tail_diffs)) if (head_diffs or tail_diffs) else 0.0)
    head_score = float(statistics.mean(head_diffs)) if head_diffs else body_score
    tail_score = float(statistics.mean(tail_diffs)) if tail_diffs else body_score
    return round(body_score, 2), round(head_score, 2), round(tail_score, 2), head_thumbs, tail_thumbs


def analyze_shot_signal(
    sc: dict[str, Any],
    *,
    mp4_path: Path,
    ambient_stereo: StereoSamples,
    tts_mono: FloatSamples,
    tts_offset_samples: int,
    target_frame_count: int,
    src_frame_count: int,
    eff_mode: str,
    has_native_omni_narration: bool,
    has_native_char_dialogue: bool,
    extract_boundary_media: bool = False,
) -> ShotSignalProfile:
    """Measure acoustic dead air, speech boundaries, and visual tail motion for a single rendered shot."""
    source_duration_sec = target_frame_count / float(TARGET_FPS)
    clip_sample_count = int(round(source_duration_sec * AUDIO_SAMPLE_RATE))

    amb_l, amb_r = ambient_stereo
    n_amb = min(len(amb_l), len(amb_r))
    audio_duration_sec = n_amb / float(AUDIO_SAMPLE_RATE)
    missing_audio_tail_sec = max(0.0, source_duration_sec - audio_duration_sec)

    b1_rms = _window_rms_stereo(amb_l, amb_r, clip_sample_count, win_samples=RMS_WIN_SAMPLES)
    has_tts = bool(tts_mono) and eff_mode == "narration" and not has_native_omni_narration
    b2_rms = (
        _window_rms_mono(tts_mono, clip_sample_count, offset_samples=tts_offset_samples, win_samples=RMS_WIN_SAMPLES)
        if has_tts
        else [0.0] * len(b1_rms)
    )
    combined_rms = [max(a, b) for a, b in zip(b1_rms, b2_rms)]

    active_b1 = [r for r in b1_rms if r >= 0.003]
    active_rms_median = float(statistics.median(active_b1)) if active_b1 else 0.0

    # Last 0.5s RMS vs median active RMS (quantifies unnatural volume drop-off at shot tail)
    last_wins = b1_rms[-10:] if len(b1_rms) >= 10 else b1_rms
    tail_05s_rms = float(statistics.mean(last_wins)) if last_wins else 0.0
    if active_rms_median >= 0.003:
        tail_drop_db = 20.0 * math.log10(max(1e-5, tail_05s_rms) / active_rms_median)
    else:
        tail_drop_db = 0.0

    # Speech boundary detection (guarantees we NEVER clip a spoken word)
    first_speech_sec: Optional[float] = None
    last_speech_sec: Optional[float] = None
    tts_end_sec = 0.0
    tts_tail_gap_sec = 0.0

    if has_tts:
        tts_active_idxs = [i for i, r in enumerate(b2_rms) if r >= 0.010]
        if tts_active_idxs:
            first_speech_sec = tts_active_idxs[0] * RMS_WIN_SEC
            last_speech_sec = (tts_active_idxs[-1] + 1) * RMS_WIN_SEC
            tts_end_sec = last_speech_sec
        else:
            tts_end_sec = (tts_offset_samples + len(tts_mono)) / float(AUDIO_SAMPLE_RATE)
            last_speech_sec = tts_end_sec
        tts_tail_gap_sec = max(0.0, source_duration_sec - tts_end_sec)
    elif eff_mode in ("dialogue", "narration") or has_native_omni_narration or has_native_char_dialogue:
        speech_thresh = max(0.014, active_rms_median * 0.45) if active_rms_median > 0.012 else 0.012
        sp_idxs = [i for i, r in enumerate(b1_rms) if r >= speech_thresh]
        if sp_idxs:
            first_speech_sec = sp_idxs[0] * RMS_WIN_SEC
            last_speech_sec = (sp_idxs[-1] + 1) * RMS_WIN_SEC

    # Dynamic dead-air floor (steady quiet ambient pads stay above this and won't false-trigger!)
    dead_thresh = max(0.0025, min(0.014, active_rms_median * 0.24)) if active_rms_median > 0.0 else 0.003

    head_quiet_wins = 0
    for r in combined_rms:
        if r < dead_thresh:
            head_quiet_wins += 1
        else:
            break

    tail_quiet_wins = 0
    for r in reversed(combined_rms):
        if r < dead_thresh:
            tail_quiet_wins += 1
        else:
            break

    head_quiet_sec = round(head_quiet_wins * RMS_WIN_SEC, 2)
    tail_quiet_sec = round(tail_quiet_wins * RMS_WIN_SEC, 2)

    # Also detect soft-decay dead tails (>= 10 dB drop below shot median with no speech)
    if tail_quiet_sec < 0.25 and active_rms_median >= 0.018 and tail_drop_db <= -10.0:
        decay_thresh = active_rms_median * 0.35
        decay_wins = 0
        for idx in range(len(combined_rms) - 1, -1, -1):
            t_win = idx * RMS_WIN_SEC
            if last_speech_sec is not None and t_win < last_speech_sec:
                break
            if combined_rms[idx] < decay_thresh:
                decay_wins += 1
            else:
                break
        tail_quiet_sec = max(tail_quiet_sec, round(decay_wins * RMS_WIN_SEC, 2))

    # Include any literal audio-stream early truncation
    tail_quiet_sec = max(tail_quiet_sec, round(missing_audio_tail_sec, 2))

    body_m, head_m, tail_m, head_thumbs, tail_thumbs = _analyze_video_motion_and_boundary_frames(
        mp4_path,
        src_frame_count,
        extract_thumbs=extract_boundary_media,
    )
    tail_is_static = tail_m < max(2.2, body_m * 0.50)

    # Compact 10 Hz RMS curve (pair adjacent 50ms windows)
    rms_10hz: list[float] = []
    for i in range(0, len(combined_rms), 2):
        chunk = combined_rms[i : i + 2]
        rms_10hz.append(round(max(chunk), 3))

    # Extract lightweight 16 kHz mono boundary snippets ONLY when multimodal AI review is requested
    head_snip = _empty_f32()
    tail_snip = _empty_f32()
    if extract_boundary_media and n_amb > 0:
        head_n = min(n_amb, int(1.2 * AUDIO_SAMPLE_RATE))
        head_snip = array.array("f", (0.5 * (amb_l[i] + amb_r[i]) for i in range(0, head_n, 3)))
        tail_start_s = max(0, n_amb - int(1.8 * AUDIO_SAMPLE_RATE))
        tail_snip = array.array("f", (0.5 * (amb_l[i] + amb_r[i]) for i in range(tail_start_s, n_amb, 3)))
        # Append zero-padding for any missing audio tail so Gemini literally hears the silence cliff!
        if missing_audio_tail_sec > 0.05:
            pad_16k = min(int(1.8 * 16000), int(round(missing_audio_tail_sec * 16000)))
            tail_snip.extend([0.0] * pad_16k)

    return ShotSignalProfile(
        scene_id=str(sc.get("id") or ""),
        scene_index=int(sc.get("scene_index") or 1),
        title=str(sc.get("title") or f"Scene {sc.get('scene_index', 1)}"),
        audio_mode=eff_mode,
        source_duration_sec=round(source_duration_sec, 3),
        target_frame_count=target_frame_count,
        src_frame_count=src_frame_count,
        audio_duration_sec=round(audio_duration_sec, 3),
        missing_audio_tail_sec=round(missing_audio_tail_sec, 3),
        active_rms_median=round(active_rms_median, 4),
        tail_05s_rms=round(tail_05s_rms, 4),
        tail_drop_db=round(tail_drop_db, 1),
        head_quiet_sec=head_quiet_sec,
        tail_quiet_sec=tail_quiet_sec,
        first_speech_sec=round(first_speech_sec, 2) if first_speech_sec is not None else None,
        last_speech_sec=round(last_speech_sec, 2) if last_speech_sec is not None else None,
        has_separate_tts=has_tts,
        tts_end_sec=round(tts_end_sec, 2),
        tts_tail_gap_sec=round(tts_tail_gap_sec, 2),
        body_motion_score=body_m,
        head_motion_score=head_m,
        tail_motion_score=tail_m,
        tail_is_static=tail_is_static,
        rms_curve_10hz=rms_10hz,
        head_thumb_frames=head_thumbs,
        tail_thumb_frames=tail_thumbs,
        tail_audio_snippet=tail_snip,
        head_audio_snippet=head_snip,
    )


# ---------------------------------------------------------------------------
# Deterministic Signal Baseline + Server-Side Safety Guardrail Clamping
# ---------------------------------------------------------------------------


def clamp_shot_edit(
    profile: ShotSignalProfile,
    raw_edit: SmartStitchShotEdit,
    *,
    is_last: bool,
    default_crossfade_sec: float,
) -> SmartStitchShotEdit:
    """Enforce hard acoustic & duration safety guardrails on any AI or heuristic edit decision."""
    dur = profile.source_duration_sec
    min_keep = min(dur, max(MIN_KEPT_SHOT_SEC, dur * MIN_KEPT_RATIO))

    # 1. Clamp trim_in: never clip opening speech
    trim_in = max(0.0, min(MAX_TRIM_IN_SEC, float(raw_edit.trim_in_sec)))
    if profile.first_speech_sec is not None:
        max_in_for_speech = max(0.0, profile.first_speech_sec - BREATH_PAD_BEFORE_SPEECH_SEC)
        trim_in = min(trim_in, max_in_for_speech)

    # 2. Clamp trim_out: never clip ending speech or separate TTS
    trim_out = max(0.0, min(MAX_TRIM_OUT_SEC, float(raw_edit.trim_out_sec)))
    min_end = 0.0
    if profile.last_speech_sec is not None:
        min_end = max(min_end, profile.last_speech_sec + BREATH_PAD_AFTER_SPEECH_SEC)
    if profile.has_separate_tts and profile.tts_end_sec > 0.0:
        min_end = max(min_end, profile.tts_end_sec + BREATH_PAD_AFTER_SPEECH_SEC)
    if min_end > 0.0:
        max_out_for_speech = max(0.0, dur - min_end)
        trim_out = min(trim_out, max_out_for_speech)

    # 3. Ensure kept shot never drops below min_keep
    if dur - trim_in - trim_out < min_keep:
        excess = min_keep - (dur - trim_in - trim_out)
        # First give back trim_in, then trim_out
        give_in = min(trim_in, excess)
        trim_in -= give_in
        excess -= give_in
        if excess > 0.0:
            trim_out = max(0.0, trim_out - excess)

    # Snap trims to clean 24fps frame boundaries
    trim_in = round(round(trim_in * TARGET_FPS) / float(TARGET_FPS), 3)
    trim_out = round(round(trim_out * TARGET_FPS) / float(TARGET_FPS), 3)

    kept_dur = max(0.5, dur - trim_in - trim_out)
    trans = raw_edit.transition_to_next
    overlap = float(raw_edit.audio_overlap_sec)
    if is_last:
        trans = "hard_cut"
        overlap = 0.0
    else:
        max_ov = min(MAX_AUDIO_OVERLAP_SEC, kept_dur * 0.25)
        overlap = max(0.0, min(max_ov, overlap))
        if trans in ("j_cut", "l_cut", "crossfade") and overlap < 0.08:
            overlap = min(max_ov, max(0.20, default_crossfade_sec))
        overlap = round(overlap, 2)

    return SmartStitchShotEdit(
        scene_index=profile.scene_index,
        trim_in_sec=trim_in,
        trim_out_sec=trim_out,
        transition_to_next=trans,
        audio_overlap_sec=overlap,
        fill_tail_room_tone=bool(raw_edit.fill_tail_room_tone),
        rationale=(raw_edit.rationale or "").strip()[:240],
    )


def compute_signal_stitch_plan(
    profiles: list[ShotSignalProfile],
    *,
    crossfade_sec: float = 0.25,
) -> SmartStitchPlanResponse:
    """Build a deterministic DSP + motion-aware Smart Stitch EDL (works offline & as AI baseline)."""
    edits: list[SmartStitchShotEdit] = []
    n = len(profiles)

    for i, prof in enumerate(profiles):
        is_first = i == 0
        is_last = i == n - 1
        next_prof = profiles[i + 1] if not is_last else None

        # --- Head trim ---
        trim_in = 0.0
        if prof.head_quiet_sec >= (0.35 if is_first else 0.22):
            candidate_in = max(0.0, prof.head_quiet_sec - 0.10)
            # Don't chop active opening camera motion aggressively
            if prof.head_motion_score > max(5.0, prof.body_motion_score * 0.85):
                candidate_in = min(candidate_in, 0.25)
            trim_in = min(MAX_TRIM_IN_SEC, candidate_in)

        # --- Tail trim ---
        trim_out = 0.0
        reasons: list[str] = []
        fill_room_tone = prof.missing_audio_tail_sec >= 0.06 or prof.tail_drop_db <= -11.0

        if prof.tail_quiet_sec >= 0.22 or prof.missing_audio_tail_sec >= 0.18:
            candidate_out = max(0.0, prof.tail_quiet_sec - 0.14)
            if not prof.tail_is_static and prof.missing_audio_tail_sec < 0.35:
                # Preserve visual motion payoff; keep up to 0.55s of moving visual tail and rely on room-tone + J-cut
                candidate_out = max(0.0, prof.tail_quiet_sec - 0.55)
                fill_room_tone = True
                if candidate_out >= 0.12:
                    reasons.append(f"trimmed {candidate_out:.2f}s dead air while keeping visual tail motion")
                else:
                    reasons.append("kept moving visual tail and bridged quiet audio with room tone")
            else:
                if candidate_out >= 0.12:
                    reasons.append(f"trimmed {candidate_out:.2f}s quiet tail ({prof.tail_drop_db:+.0f} dB drop)")
            trim_out = min(MAX_TRIM_OUT_SEC, candidate_out)
        elif prof.has_separate_tts and prof.tts_tail_gap_sec >= 0.70 and prof.tail_is_static and prof.tail_05s_rms < 0.045:
            # Narration finished well before a static visual hold — tighten lingering dead gap cleanly
            trim_out = min(1.5, max(0.0, prof.tts_tail_gap_sec - 0.30))
            if trim_out >= 0.12:
                reasons.append(f"tightened {trim_out:.2f}s post-narration linger")

        # --- Transition & Audio Bridge into Shot N+1 ---
        trans: Literal["hard_cut", "j_cut", "l_cut", "crossfade"] = "hard_cut"
        overlap = 0.0
        if not is_last and next_prof is not None:
            if fill_room_tone or next_prof.head_quiet_sec >= 0.22 or prof.tail_drop_db <= -9.0:
                trans = "j_cut"
                overlap = min(0.45, max(0.30, crossfade_sec + 0.12))
                reasons.append(f"{overlap:.2f}s J-cut audio lead-in")
            elif trim_out >= 0.25 and prof.missing_audio_tail_sec < 0.15:
                trans = "l_cut"
                overlap = min(0.40, max(0.28, crossfade_sec + 0.10))
                reasons.append(f"{overlap:.2f}s L-cut ambience carry")
            elif crossfade_sec > 0.0:
                trans = "crossfade"
                overlap = max(0.20, crossfade_sec)
                reasons.append(f"{overlap:.2f}s equal-power crossfade")
            else:
                trans = "j_cut"
                overlap = 0.22
                reasons.append("0.22s micro J-cut audio seam on hard cut")

        if trim_in >= 0.12:
            reasons.insert(0, f"trimmed {trim_in:.2f}s silent lead-in")

        rationale = "; ".join(reasons).capitalize() + "." if reasons else "Clean active audio to boundary; preserved full shot."
        raw = SmartStitchShotEdit(
            scene_index=prof.scene_index,
            trim_in_sec=trim_in,
            trim_out_sec=trim_out,
            transition_to_next=trans,
            audio_overlap_sec=overlap,
            fill_tail_room_tone=fill_room_tone,
            rationale=rationale,
        )
        edits.append(clamp_shot_edit(prof, raw, is_last=is_last, default_crossfade_sec=crossfade_sec))

    total_trimmed = round(sum(e.trim_in_sec + e.trim_out_sec for e in edits), 2)
    j_l_cnt = sum(1 for e in edits[:-1] if e.transition_to_next in ("j_cut", "l_cut"))
    summary = (
        f"Signal Smart Stitch trimmed {total_trimmed:.1f}s of dead air across {n} shot(s) "
        f"with {j_l_cnt} J/L-cut audio bridge(s) and equal-power mastering."
        if total_trimmed >= 0.1
        else f"Signal Smart Stitch smoothed {max(0, n - 1)} cut(s) with equal-power crossfades and {j_l_cnt} J/L-cut bridge(s)."
    )
    return SmartStitchPlanResponse(summary=summary, edits=edits)


# ---------------------------------------------------------------------------
# Gemini Multimodal Assistant Editor (Audio + Visual Boundary Review)
# ---------------------------------------------------------------------------


def _build_junction_contact_strip_jpeg(
    prev_prof: ShotSignalProfile,
    next_prof: ShotSignalProfile,
) -> Optional[bytes]:
    """Assemble a compact 640x84 JPEG strip: [Shot N tail frames] | gold divider | [Shot N+1 head frames]."""
    left_frames = prev_prof.tail_thumb_frames[:3]
    right_frames = next_prof.head_thumb_frames[:2]
    if not left_frames and not right_frames:
        return None

    tile_w, tile_h = 120, 68
    pad = 4
    divider_w = 6
    n_l = max(1, len(left_frames))
    n_r = max(1, len(right_frames))
    canvas_w = pad + n_l * (tile_w + pad) + divider_w + pad + n_r * (tile_w + pad)
    canvas_h = tile_h + 22
    canvas = Image.new("RGB", (canvas_w, canvas_h), (14, 18, 28))
    draw = ImageDraw.Draw(canvas)

    x = pad
    for im in left_frames:
        canvas.paste(im.resize((tile_w, tile_h), Image.Resampling.BILINEAR), (x, 18))
        x += tile_w + pad
    if not left_frames:
        x += tile_w + pad

    draw.rectangle([x, 16, x + divider_w - 1, canvas_h - 4], fill=(242, 184, 75))
    div_x = x
    x += divider_w + pad

    for im in right_frames:
        canvas.paste(im.resize((tile_w, tile_h), Image.Resampling.BILINEAR), (x, 18))
        x += tile_w + pad

    draw.text((pad + 2, 3), f"Shot {prev_prof.scene_index} Tail (-1.4s -> end)", fill=(220, 226, 236))
    draw.text((div_x + divider_w + pad + 2, 3), f"Shot {next_prof.scene_index} Head (0s -> +0.6s)", fill=(62, 198, 178))

    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=78, optimize=True)
    return buf.getvalue()


def _build_junction_audio_wav(
    prev_prof: ShotSignalProfile,
    next_prof: ShotSignalProfile,
) -> Optional[bytes]:
    """Encode a compact 16 kHz mono WAV of Shot N's last 1.8s + 120ms subtle cut beep + Shot N+1's first 1.2s."""
    sr = 16000
    tail = prev_prof.tail_audio_snippet
    head = next_prof.head_audio_snippet
    if not tail and not head:
        return None

    # 120 ms gentle low-volume 880 Hz marker tone separates Shot N tail from Shot N+1 head cleanly for Gemini
    marker_len = int(0.12 * sr)
    marker = array.array(
        "f",
        (0.06 * math.sin(2.0 * math.pi * 880.0 * (i / float(sr))) * math.sin(math.pi * i / float(marker_len)) for i in range(marker_len)),
    )
    combined = array.array("f")
    combined.extend(tail)
    combined.extend(marker)
    combined.extend(head)
    if len(combined) < 400:
        return None

    pcm = array.array("h", (int(max(-0.98, min(0.98, s)) * 32767) for s in combined))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def plan_smart_stitch_edl(
    project: dict[str, Any],
    scenes: list[dict[str, Any]],
    profiles: list[ShotSignalProfile],
    *,
    crossfade_sec: float = 0.25,
    use_ai: bool = True,
) -> tuple[SmartStitchPlanResponse, bool, str]:
    """Produce a guardrail-clamped Smart Stitch EDL (Gemini multimodal editor with instant DSP fallback).

    Returns `(plan, ai_used, engine_label)`.
    """
    baseline = compute_signal_stitch_plan(profiles, crossfade_sec=crossfade_sec)
    if not use_ai or len(profiles) < 2 or get_settings().is_mock_mode:
        return baseline, False, "Signal + Motion DSP"

    # Select up to MAX_INLINE_AI_JUNCTIONS highest-priority junctions for audio+visual attachments
    junction_indices = list(range(len(profiles) - 1))
    if len(junction_indices) > MAX_INLINE_AI_JUNCTIONS:
        junction_indices.sort(
            key=lambda idx: (
                profiles[idx].tail_quiet_sec + profiles[idx].missing_audio_tail_sec + profiles[idx + 1].head_quiet_sec
            ),
            reverse=True,
        )
        attached_set = set(junction_indices[:MAX_INLINE_AI_JUNCTIONS])
    else:
        attached_set = set(junction_indices)

    images: list[tuple[bytes, str]] = []
    audio_clips: list[tuple[bytes, str]] = []
    attachment_legend: list[str] = []

    for idx in range(len(profiles) - 1):
        if idx not in attached_set:
            continue
        p_prev = profiles[idx]
        p_next = profiles[idx + 1]
        strip = _build_junction_contact_strip_jpeg(p_prev, p_next)
        wav = _build_junction_audio_wav(p_prev, p_next)
        parts_desc: list[str] = []
        if strip:
            images.append((strip, "image/jpeg"))
            parts_desc.append(f"Image {len(images)} (tail frames | head frames)")
        if wav:
            audio_clips.append((wav, "audio/wav"))
            parts_desc.append(f"Audio {len(audio_clips)} (last 1.8s of Shot {p_prev.scene_index} + short tone + first 1.2s of Shot {p_next.scene_index})")
        if parts_desc:
            attachment_legend.append(f"- Junction Shot {p_prev.scene_index} -> Shot {p_next.scene_index}: " + " & ".join(parts_desc))

    # Build concise per-shot telemetry block for Gemini
    scene_by_idx = {int(sc.get("scene_index") or (i + 1)): sc for i, sc in enumerate(scenes)}
    baseline_by_idx = {e.scene_index: e for e in baseline.edits}
    telemetry_lines: list[str] = []
    for p in profiles:
        sc = scene_by_idx.get(p.scene_index, {})
        b_ed = baseline_by_idx.get(p.scene_index)
        narr = (sc.get("narration_text") or "").strip()[:120]
        aud_p = (sc.get("audio_prompt") or "").strip()[:120]
        sp_range = (
            f"{p.first_speech_sec:.2f}s..{p.last_speech_sec:.2f}s"
            if (p.first_speech_sec is not None and p.last_speech_sec is not None)
            else "none"
        )
        telemetry_lines.append(
            f"Shot {p.scene_index} ('{p.title[:48]}'): dur={p.source_duration_sec:.2f}s, "
            f"audio_dur={p.audio_duration_sec:.2f}s (missing_tail={p.missing_audio_tail_sec:.2f}s), "
            f"mode={p.audio_mode}, speech={sp_range}, med_rms={p.active_rms_median:.3f}, "
            f"tail_drop={p.tail_drop_db:+.1f}dB, head_quiet={p.head_quiet_sec:.2f}s, "
            f"tail_quiet={p.tail_quiet_sec:.2f}s, tail_static={p.tail_is_static} "
            f"(motion body={p.body_motion_score:.1f} vs tail={p.tail_motion_score:.1f}), "
            f"tts_tail_gap={p.tts_tail_gap_sec:.2f}s, "
            f"baseline_trim=({b_ed.trim_in_sec:.2f}s in, {b_ed.trim_out_sec:.2f}s out, {b_ed.transition_to_next} {b_ed.audio_overlap_sec:.2f}s)"
            + (f" | narration='{narr}'" if narr else "")
            + (f" | sound='{aud_p}'" if aud_p else "")
        )

    prompt = (
        "You are a senior cinema picture & sound editor performing an AI Smart Stitch pass on a multi-shot AI film.\n"
        f"Project: '{project.get('title', 'Untitled Film')}' | Pacing style: {project.get('pacing_template', 'cinema')} | "
        f"User preferred visual transition: {crossfade_sec:.2f}s.\n\n"
        "PROBLEM TO SOLVE:\n"
        "AI-generated video shots frequently finish speaking or decay to unnatural dead air / silence in the final 0.3s-2.0s "
        "(or have silent lead-ins), causing jarring quiet dips when stitched sequentially.\n\n"
        "YOUR EDITORIAL RULES:\n"
        "1. NEVER cut into active speech or mid-word! Always leave >= 0.16s natural breath after speech ends and >= 0.08s before opening speech.\n"
        "2. Distinguish UNINTENTIONAL DEAD AIR (trim_out_sec cleanly to tighten pacing) vs. INTENTIONAL VISUAL PAYOFF / MOTION "
        "(keep the video frames, set fill_tail_room_tone=true, and bridge with a 0.30-0.55s 'j_cut' so Shot N+1 ambience starts under Shot N's visual tail!).\n"
        "3. Prefer 'j_cut' when Shot N ends quiet/soft and Shot N+1 introduces a new beat or room; prefer 'l_cut' when Shot N has rich lingering ambience/reverb that can bleed smoothly under Shot N+1's opening.\n"
        "4. If a shot already has clean, steady sound all the way to the boundary, keep trim_in_sec=0.0 and trim_out_sec=0.0.\n"
        "5. Return ONE SmartStitchShotEdit entry for EVERY shot in ascending scene_index order.\n\n"
        "SHOT TELEMETRY:\n"
        + "\n".join(telemetry_lines)
        + ("\n\nATTACHED MULTIMODAL JUNCTION PREVIEWS:\n" + "\n".join(attachment_legend) if attachment_legend else "")
    )

    ai_resp: Optional[SmartStitchPlanResponse] = None
    ai_mode_label = "Gemini Multimodal AI Editor"
    try:
        ai_resp = gemini_service.generate_structured(
            prompt,
            SmartStitchPlanResponse,
            model=MODEL_VISION_QA,
            system_instruction="You are a meticulous film picture and sound editor. Output valid JSON matching the schema.",
            images=images or None,
            audio_clips=audio_clips or None,
            fast=True,
            thinking_level="LOW",
        )
    except Exception as exc:
        logger.warning(
            "Smart Stitch multimodal audio+vision call failed (%s); retrying vision+telemetry only.",
            sanitize_error(exc),
        )
        if audio_clips:
            try:
                ai_resp = gemini_service.generate_structured(
                    prompt,
                    SmartStitchPlanResponse,
                    model=MODEL_VISION_QA,
                    system_instruction="You are a meticulous film picture and sound editor. Output valid JSON matching the schema.",
                    images=images or None,
                    fast=True,
                    thinking_level="LOW",
                )
                ai_mode_label = "Gemini Vision + Telemetry AI Editor"
            except Exception as exc2:
                logger.warning("Smart Stitch Gemini fallback failed (%s); using DSP Smart Stitch.", sanitize_error(exc2))
                return baseline, False, "Signal + Motion DSP (AI fallback)"
        else:
            return baseline, False, "Signal + Motion DSP (AI fallback)"

    if not ai_resp or not ai_resp.edits:
        return baseline, False, "Signal + Motion DSP (empty AI fallback)"

    # Merge AI decisions with baseline for any omitted shots, then enforce strict server-side safety clamps
    ai_by_idx = {e.scene_index: e for e in ai_resp.edits}
    clamped_edits: list[SmartStitchShotEdit] = []
    for i, prof in enumerate(profiles):
        is_last = i == len(profiles) - 1
        raw_ed = ai_by_idx.get(prof.scene_index) or baseline_by_idx[prof.scene_index]
        clamped_edits.append(
            clamp_shot_edit(prof, raw_ed, is_last=is_last, default_crossfade_sec=crossfade_sec)
        )

    total_trimmed = round(sum(e.trim_in_sec + e.trim_out_sec for e in clamped_edits), 2)
    j_l_cnt = sum(1 for e in clamped_edits[:-1] if e.transition_to_next in ("j_cut", "l_cut"))
    clean_summary = (ai_resp.summary or "").strip()
    if not clean_summary:
        clean_summary = (
            f"AI Smart Stitch trimmed {total_trimmed:.1f}s of dead air across {len(profiles)} shots "
            f"with {j_l_cnt} J/L-cut audio bridge(s)."
        )
    return SmartStitchPlanResponse(summary=clean_summary[:320], edits=clamped_edits), True, ai_mode_label


def stitch_report_matches_scenes(
    report: Any,
    scenes: list[dict[str, Any]],
) -> bool:
    """Return True if a persisted project `stitch_report` matches the current rendered video & TTS media IDs."""
    if not isinstance(report, dict) or not report.get("enabled"):
        return False
    saved_edits = report.get("edits")
    if not isinstance(saved_edits, list) or len(saved_edits) != len(scenes):
        return False
    for sc, ed in zip(scenes, saved_edits):
        if not isinstance(ed, dict):
            return False
        if ed.get("scene_id") != sc.get("id"):
            return False
        if ed.get("video_media_id") != sc.get("video_media_id"):
            return False
        if (ed.get("tts_media_id") or None) != (sc.get("tts_media_id") or None):
            return False
    return True
