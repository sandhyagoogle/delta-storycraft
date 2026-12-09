"""Unit, integration, and security tests for AI Smart Stitch assembly & audio smoothing."""

from __future__ import annotations

import array
import io
import math
import random
import time
import zipfile
from pathlib import Path

import av
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.main import app


def _render_custom_mp4(
    *,
    duration_sec: int,
    audio_fn,
    moving_head: bool = True,
    moving_tail: bool = False,
    audio_duration_sec: float | None = None,
) -> bytes:
    """Build a real H.264 + stereo AAC MP4 with controllable audio envelope and visual motion."""
    fps = 24
    sr = 48000
    w, h = 320, 180
    total_frames = duration_sec * fps
    aud_dur = duration_sec if audio_duration_sec is None else audio_duration_sec
    total_samples = int(round(aud_dur * sr))

    buf = io.BytesIO()
    with av.open(buf, mode="w", format="mp4") as out:
        vs = out.add_stream("libx264", rate=fps)
        vs.width = w
        vs.height = h
        vs.pix_fmt = "yuv420p"
        vs.options = {"preset": "ultrafast", "crf": "28"}

        astream = out.add_stream("aac", rate=sr)
        astream.layout = "stereo"

        for idx in range(total_frames):
            t = idx / float(fps)
            img = Image.new("RGB", (w, h), (22, 30, 46))
            draw = ImageDraw.Draw(img)
            in_head = t < duration_sec * 0.18
            in_tail = t >= duration_sec * 0.60
            should_move = (moving_head if in_head else (moving_tail if in_tail else True))
            if should_move:
                cx = int(40 + (t / max(0.1, duration_sec)) * (w - 80))
                cy = int(h // 2 + math.sin(t * 7.0) * 45)
                draw.rectangle([cx - 32, cy - 32, cx + 32, cy + 32], fill=(242, 184, 75))
                draw.ellipse([w - cx - 22, h - cy - 22, w - cx + 22, h - cy + 22], fill=(62, 198, 178))
            else:
                # Static held frame during silent lead-in or tail
                draw.rectangle([140, 68, 180, 108], fill=(242, 184, 75))
            vf = av.VideoFrame.from_image(img)
            vf.pts = idx
            for pkt in vs.encode(vf):
                out.mux(pkt)
        for pkt in vs.encode(None):
            out.mux(pkt)

        # Encode stereo AAC audio stream
        res = av.AudioResampler(format="fltp", layout="stereo", rate=sr)
        frame_size = 1024
        pts = 0
        for start in range(0, total_samples, frame_size):
            pcm = array.array("h", [0]) * (frame_size * 2)
            for k in range(frame_size):
                i = start + k
                if i < total_samples:
                    t = i / float(sr)
                    lv, rv = audio_fn(t)
                    pcm[2 * k] = int(max(-0.98, min(0.98, lv)) * 32767)
                    pcm[2 * k + 1] = int(max(-0.98, min(0.98, rv)) * 32767)
            af = av.AudioFrame(format="s16", layout="stereo", samples=frame_size)
            af.sample_rate = sr
            af.pts = pts
            af.planes[0].update(pcm.tobytes())
            pts += frame_size
            for rf in res.resample(af):
                for pkt in astream.encode(rf):
                    out.mux(pkt)
        for rf in res.resample(None):
            for pkt in astream.encode(rf):
                out.mux(pkt)
        for pkt in astream.encode(None):
            out.mux(pkt)

    return buf.getvalue()


def test_equal_power_crossfade_preserves_rms_energy_no_mid_cut_dip():
    """Equal-power cosine/sine crossfade must keep RMS flat across uncorrelated stereo ambience (no -3 dB dip)."""
    from app.services.smart_stitch import overlap_append_stereo_bus_equal_power

    sr = 48000
    rng = random.Random(42)
    # Two uncorrelated stereo ambience beds with identical RMS ~ 0.12
    a_l = array.array("f", (rng.uniform(-0.21, 0.21) for _ in range(sr)))
    a_r = array.array("f", (rng.uniform(-0.21, 0.21) for _ in range(sr)))
    b_l = array.array("f", (rng.uniform(-0.21, 0.21) for _ in range(sr)))
    b_r = array.array("f", (rng.uniform(-0.21, 0.21) for _ in range(sr)))

    def _rms(arr: array.array, s0: int, s1: int) -> float:
        return math.sqrt(sum(v * v for v in arr[s0:s1]) / max(1, s1 - s0))

    base_rms = _rms(a_l, 4000, 40000)
    ov = int(0.4 * sr)
    tl = (array.array("f", a_l), array.array("f", a_r))
    overlap_append_stereo_bus_equal_power(tl, (b_l, b_r), ov)

    assert len(tl[0]) == 2 * sr - ov
    # Midpoint of crossfade region should maintain ~100% RMS (linear crossfade would drop to ~70.7% / -3 dB)
    mid_start = sr - ov + ov // 4
    mid_end = sr - ov // 4
    mid_rms = _rms(tl[0], mid_start, mid_end)
    assert mid_rms >= base_rms * 0.90, f"Mid-crossfade RMS dipped too low: {mid_rms:.4f} vs base {base_rms:.4f}"


def test_patch_dead_audio_tail_fills_silence_cliff_without_touching_steady_clips():
    """Dead digital-zero tails must be smoothly filled with matched room tone; steady clips must stay untouched."""
    from app.services.smart_stitch import patch_dead_audio_tail_stereo

    sr = 48000
    # 1. Clip with 3s steady room tone + 1s abrupt silence cliff
    rng = random.Random(7)
    amb_l = array.array("f", (0.03 * math.sin(2 * math.pi * 160 * i / sr) + rng.uniform(-0.008, 0.008) for i in range(3 * sr)))
    amb_r = array.array("f", (0.03 * math.sin(2 * math.pi * 165 * i / sr) + rng.uniform(-0.008, 0.008) for i in range(3 * sr)))
    amb_l.extend([0.0] * sr)
    amb_r.extend([0.0] * sr)

    patched_l, patched_r, was_patched = patch_dead_audio_tail_stereo(amb_l, amb_r, 4 * sr, sample_rate=sr)
    assert was_patched is True
    assert len(patched_l) == 4 * sr and len(patched_r) == 4 * sr
    tail_rms = math.sqrt(sum(v * v for v in patched_l[int(3.2 * sr) :]) / int(0.8 * sr))
    assert tail_rms >= 0.012, f"Patched tail remained too quiet: {tail_rms:.5f}"

    # 2. Steady clip (active room tone all the way to the end) must NOT be falsely patched
    steady_l = array.array("f", (0.03 * math.sin(2 * math.pi * 146.83 * i / sr) for i in range(3 * sr)))
    steady_r = array.array("f", steady_l)
    _, _, steady_patched = patch_dead_audio_tail_stereo(steady_l, steady_r, 3 * sr, sample_rate=sr)
    assert steady_patched is False


def test_clamp_shot_edit_never_clips_active_speech_even_on_aggressive_ai_output():
    """Server-side safety clamp must prevent any AI EDL hallucination from clipping spoken dialogue or TTS."""
    from app.services.smart_stitch import ShotSignalProfile, SmartStitchShotEdit, clamp_shot_edit

    prof = ShotSignalProfile(
        scene_id="sc-1",
        scene_index=1,
        title="Dialogue Shot",
        audio_mode="dialogue",
        source_duration_sec=7.0,
        target_frame_count=7 * 24,
        src_frame_count=7 * 24,
        audio_duration_sec=7.0,
        missing_audio_tail_sec=0.0,
        active_rms_median=0.14,
        tail_05s_rms=0.01,
        tail_drop_db=-22.0,
        head_quiet_sec=0.30,
        tail_quiet_sec=0.80,
        first_speech_sec=0.30,
        last_speech_sec=6.20,
        has_separate_tts=False,
        tts_end_sec=0.0,
        tts_tail_gap_sec=0.0,
        body_motion_score=8.0,
        head_motion_score=6.0,
        tail_motion_score=1.0,
        tail_is_static=True,
    )
    # Hallucinated aggressive trim trying to cut 1.2s head and 2.5s tail (would destroy speech!)
    aggressive = SmartStitchShotEdit(
        scene_index=1,
        trim_in_sec=1.2,
        trim_out_sec=2.5,
        transition_to_next="j_cut",
        audio_overlap_sec=0.65,
        fill_tail_room_tone=True,
        rationale="Aggressive test trim",
    )
    clamped = clamp_shot_edit(prof, aggressive, is_last=False, default_crossfade_sec=0.25)
    # Speech starts at 0.30s -> max trim_in <= 0.22s; speech ends at 6.20s -> kept end >= 6.38s -> trim_out <= 0.62s
    assert clamped.trim_in_sec <= 0.25, f"Head speech clipped! trim_in={clamped.trim_in_sec}"
    assert prof.source_duration_sec - clamped.trim_out_sec >= 6.35, f"Tail speech clipped! trim_out={clamped.trim_out_sec}"


def test_smart_stitch_trims_dead_tails_eliminates_quiet_dips_and_syncs_stems(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """End-to-end: Smart Stitch trims dead audio tails between shots, eliminates unnatural quiet dips, and aligns stems + SRT."""
    from app.db import db
    from app.services import assembler
    from app.services.storage import LocalMediaStorage

    db_path = tmp_path / "smart_stitch.db"
    media_dir = tmp_path / "media"
    monkeypatch.setattr(db, "db_path", db_path)
    db.init()
    local_store = LocalMediaStorage(root=media_dir)
    monkeypatch.setattr(assembler, "get_media_storage", lambda: local_store)

    # Shot 1 (5s): active audio 0.0..3.3s, dead silent static tail 3.3..5.0s (1.7s dead air!)
    shot1_bytes = _render_custom_mp4(
        duration_sec=5,
        moving_tail=False,
        audio_fn=lambda t: (
            (0.22 * math.sin(2 * math.pi * 280 * t), 0.22 * math.sin(2 * math.pi * 285 * t))
            if t < 3.3
            else (0.0, 0.0)
        ),
    )
    # Shot 2 (5s): 0.7s static silent lead-in, active audio 0.7..4.8s
    shot2_bytes = _render_custom_mp4(
        duration_sec=5,
        moving_head=False,
        moving_tail=False,
        audio_fn=lambda t: (
            (0.20 * math.sin(2 * math.pi * 340 * t), 0.20 * math.sin(2 * math.pi * 345 * t))
            if t >= 0.7
            else (0.0, 0.0)
        ),
    )

    proj = db.create_project(
        "Smart Stitch Film",
        "Testing seamless shot stitching",
        "General audiences",
        10,
        "16:9",
        "720p",
        "cinema_dramatic",
        "Charon",
        "Warm tone",
        [],
    )
    s1 = db.create_scene(proj["id"], 1, "Shot One", "Beat 1", "", "", '"Hello there."', "Room ambience", [], duration_sec=5)
    s2 = db.create_scene(proj["id"], 2, "Shot Two", "Beat 2", "", "", '"Welcome back."', "Warm hall", [], duration_sec=5)
    for sc, raw in ((s1, shot1_bytes), (s2, shot2_bytes)):
        fn = local_store.put_bytes(raw, ".mp4", mime_type="video/mp4")
        mf = db.create_media_file(proj["id"], fn, "video/mp4", len(raw))
        db.update_scene(sc["id"], video_media_id=mf["id"], status="rendered", audio_mode="dialogue")

    # 1. Classic raw stitch (smart_stitch=False): leaves the ~2.1s dead-air gap intact
    raw_res = assembler.assemble_project_film(
        proj["id"],
        crossfade_sec=0.25,
        include_subtitles=True,
        smart_stitch=False,
    )
    assert raw_res["total_duration_sec"] >= 9.5

    # 2. Smart Stitch (smart_stitch=True): trims Shot 1 dead tail & Shot 2 silent head, removes unnatural silence dip!
    smart_res = assembler.assemble_project_film(
        proj["id"],
        crossfade_sec=0.25,
        include_subtitles=True,
        smart_stitch=True,
        smart_stitch_use_ai=False,
    )
    report = smart_res["stitch_report"]
    assert report["enabled"] is True
    assert report["total_trimmed_sec"] >= 1.2, f"Expected dead air trimming >= 1.2s, got {report}"
    assert smart_res["total_duration_sec"] < raw_res["total_duration_sec"] - 1.0

    # Verify persisted stitch_report on project
    reloaded = db.get_project(proj["id"])
    assert reloaded is not None and reloaded["stitch_report"]["enabled"] is True
    assert len(reloaded["stitch_report"]["edits"]) == 2
    assert reloaded["stitch_report"]["edits"][0]["trim_out_sec"] >= 1.0
    assert reloaded["stitch_report"]["edits"][1]["trim_in_sec"] >= 0.4

    # Verify decoded assembled MP4 audio has NO long unnatural silence chasm (>= 0.6s) across the middle junction!
    mp4_rec = db.get_media_file(smart_res["final_video_media_id"])
    assert mp4_rec is not None
    mp4_path = tmp_path / "assembled_smart.mp4"
    mp4_path.write_bytes(local_store.get_bytes(mp4_rec["stored_filename"]))
    out_l, out_r = assembler._decode_audio_stereo_float(mp4_path, assembler.AUDIO_SAMPLE_RATE)
    win = int(0.1 * assembler.AUDIO_SAMPLE_RATE)
    max_quiet_run = 0
    cur_run = 0
    # Check across the interior junction (skip very start/end 0.2s)
    for start in range(2 * win, len(out_l) - 2 * win, win):
        rms = math.sqrt(sum(out_l[i] * out_l[i] for i in range(start, start + win, 4)) / (win // 4))
        if rms < 0.01:
            cur_run += 1
            max_quiet_run = max(max_quiet_run, cur_run)
        else:
            cur_run = 0
    assert max_quiet_run <= 4, f"Found {max_quiet_run * 0.1:.1f}s unnatural silence gap across smart-stitched cut!"

    # 3. Stem export with smart_stitch=True must reuse saved EDL and match MP4 duration closely!
    zip_bytes, _fname = assembler.build_project_audio_stems_zip_bytes(
        proj["id"],
        crossfade_sec=0.25,
        smart_stitch=True,
    )
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        readme = zf.read("stems_readme.txt").decode("utf-8")
        assert "smart_stitch=ON" in readme
        assert "trim=(" in readme
        master_wav = zf.read("04_full_master_mix.wav")
        import wave

        with wave.open(io.BytesIO(master_wav), "rb") as wf:
            stem_dur = wf.getnframes() / float(wf.getframerate())
        assert abs(stem_dur - smart_res["total_duration_sec"]) <= 0.25


def test_smart_stitch_preserves_moving_visual_tail_and_bridges_with_room_tone(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """When visual action continues during a quiet audio tail, Smart Stitch keeps motion and fills room tone + J-cut."""
    from app.db import db
    from app.services import assembler
    from app.services.smart_stitch import analyze_shot_signal, compute_signal_stitch_plan

    # Shot 1 (5s): active audio 0..3.6s, quiet 3.6..5.0s, WITH continuous visual motion through the tail!
    shot1_bytes = _render_custom_mp4(
        duration_sec=5,
        moving_tail=True,
        audio_fn=lambda t: (
            (0.18 * math.sin(2 * math.pi * 220 * t), 0.18 * math.sin(2 * math.pi * 224 * t))
            if t < 3.6
            else (0.0, 0.0)
        ),
    )
    shot2_bytes = _render_custom_mp4(
        duration_sec=4,
        moving_tail=True,
        audio_fn=lambda t: (0.16 * math.sin(2 * math.pi * 310 * t), 0.16 * math.sin(2 * math.pi * 315 * t)),
    )
    p1 = tmp_path / "m1.mp4"
    p2 = tmp_path / "m2.mp4"
    p1.write_bytes(shot1_bytes)
    p2.write_bytes(shot2_bytes)

    amb1 = assembler._decode_audio_stereo_float(p1, assembler.AUDIO_SAMPLE_RATE)
    amb2 = assembler._decode_audio_stereo_float(p2, assembler.AUDIO_SAMPLE_RATE)

    prof1 = analyze_shot_signal(
        {"id": "s1", "scene_index": 1, "title": "Moving Reveal"},
        mp4_path=p1,
        ambient_stereo=amb1,
        tts_mono=array.array("f"),
        tts_offset_samples=0,
        target_frame_count=5 * 24,
        src_frame_count=5 * 24,
        eff_mode="ambient_only",
        has_native_omni_narration=False,
        has_native_char_dialogue=False,
    )
    prof2 = analyze_shot_signal(
        {"id": "s2", "scene_index": 2, "title": "Next Beat"},
        mp4_path=p2,
        ambient_stereo=amb2,
        tts_mono=array.array("f"),
        tts_offset_samples=0,
        target_frame_count=4 * 24,
        src_frame_count=4 * 24,
        eff_mode="ambient_only",
        has_native_omni_narration=False,
        has_native_char_dialogue=False,
    )
    assert prof1.tail_is_static is False
    plan = compute_signal_stitch_plan([prof1, prof2], crossfade_sec=0.25)
    ed1 = plan.edits[0]
    # Keeps ~0.55s of the moving visual tail instead of aggressively trimming all 1.4s
    assert ed1.trim_out_sec <= 1.0
    assert ed1.fill_tail_room_tone is True
    assert ed1.transition_to_next == "j_cut"


def test_smart_stitch_gemini_multimodal_edl_and_graceful_fallback(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """Live AI Smart Stitch must pass visual strips + boundary WAVs to Gemini, clamp outputs, and fall back cleanly on error."""
    from types import SimpleNamespace
    from app.services import assembler, smart_stitch
    from app.services.smart_stitch import (
        SmartStitchPlanResponse,
        SmartStitchShotEdit,
        analyze_shot_signal,
        plan_smart_stitch_edl,
    )

    shot1_bytes = _render_custom_mp4(
        duration_sec=5,
        moving_tail=False,
        audio_fn=lambda t: (0.2 * math.sin(2 * math.pi * 240 * t), 0.2 * math.sin(2 * math.pi * 242 * t)) if t < 3.4 else (0.0, 0.0),
    )
    shot2_bytes = _render_custom_mp4(
        duration_sec=5,
        moving_tail=False,
        audio_fn=lambda t: (0.2 * math.sin(2 * math.pi * 300 * t), 0.2 * math.sin(2 * math.pi * 303 * t)),
    )
    p1 = tmp_path / "ai1.mp4"
    p2 = tmp_path / "ai2.mp4"
    p1.write_bytes(shot1_bytes)
    p2.write_bytes(shot2_bytes)

    prof1 = analyze_shot_signal(
        {"id": "s1", "scene_index": 1, "title": "Opening"},
        mp4_path=p1,
        ambient_stereo=assembler._decode_audio_stereo_float(p1, assembler.AUDIO_SAMPLE_RATE),
        tts_mono=array.array("f"),
        tts_offset_samples=0,
        target_frame_count=5 * 24,
        src_frame_count=5 * 24,
        eff_mode="dialogue",
        has_native_omni_narration=False,
        has_native_char_dialogue=True,
        extract_boundary_media=True,
    )
    prof2 = analyze_shot_signal(
        {"id": "s2", "scene_index": 2, "title": "Reply"},
        mp4_path=p2,
        ambient_stereo=assembler._decode_audio_stereo_float(p2, assembler.AUDIO_SAMPLE_RATE),
        tts_mono=array.array("f"),
        tts_offset_samples=0,
        target_frame_count=5 * 24,
        src_frame_count=5 * 24,
        eff_mode="dialogue",
        has_native_omni_narration=False,
        has_native_char_dialogue=True,
        extract_boundary_media=True,
    )

    # Simulate live mode (is_mock_mode=False)
    monkeypatch.setattr(smart_stitch, "get_settings", lambda: SimpleNamespace(is_mock_mode=False))

    captured_calls = []

    def _fake_generate_structured(prompt, schema_cls, **kwargs):
        captured_calls.append(kwargs)
        return SmartStitchPlanResponse(
            summary="Trimmed dead 1.4s tail on Shot 1 and added 0.45s J-cut into Shot 2.",
            edits=[
                SmartStitchShotEdit(
                    scene_index=1,
                    trim_in_sec=0.0,
                    trim_out_sec=1.35,
                    transition_to_next="j_cut",
                    audio_overlap_sec=0.45,
                    fill_tail_room_tone=True,
                    rationale="Dialogue finishes at 3.4s; trimmed dead tail and started Shot 2 room tone early.",
                ),
                SmartStitchShotEdit(
                    scene_index=2,
                    trim_in_sec=0.0,
                    trim_out_sec=0.0,
                    transition_to_next="hard_cut",
                    audio_overlap_sec=0.0,
                    fill_tail_room_tone=False,
                    rationale="Final shot clean to end.",
                ),
            ],
        )

    monkeypatch.setattr(smart_stitch.gemini_service, "generate_structured", _fake_generate_structured)

    plan, ai_used, engine = plan_smart_stitch_edl(
        {"title": "AI Test Film", "pacing_template": "microdrama_series"},
        [{"scene_index": 1, "title": "Opening"}, {"scene_index": 2, "title": "Reply"}],
        [prof1, prof2],
        crossfade_sec=0.25,
        use_ai=True,
    )
    assert ai_used is True
    assert "Gemini" in engine
    assert len(captured_calls) == 1
    assert captured_calls[0]["images"] and len(captured_calls[0]["images"]) == 1
    assert captured_calls[0]["audio_clips"] and len(captured_calls[0]["audio_clips"]) == 1
    assert captured_calls[0]["audio_clips"][0][1] == "audio/wav"
    assert plan.edits[0].transition_to_next == "j_cut"
    assert plan.edits[0].trim_out_sec >= 1.2

    # Failure fallback: Gemini throws -> must gracefully fall back to Signal + Motion DSP without raising!
    def _failing_gemini(*args, **kwargs):
        raise RuntimeError("Simulated Vertex timeout")

    monkeypatch.setattr(smart_stitch.gemini_service, "generate_structured", _failing_gemini)
    fb_plan, fb_ai_used, fb_engine = plan_smart_stitch_edl(
        {"title": "Fallback Film"},
        [{"scene_index": 1}, {"scene_index": 2}],
        [prof1, prof2],
        crossfade_sec=0.25,
        use_ai=True,
    )
    assert fb_ai_used is False
    assert "DSP" in fb_engine
    assert len(fb_plan.edits) == 2


def test_timeline_continuous_music_ducking_holds_steady_across_short_shot_gap():
    """Timeline-level Bus 3 ducking must NOT swell/pump during a brief 0.3s inter-shot breath."""
    from app.services.assembler import AUDIO_SAMPLE_RATE, _apply_timeline_continuous_music_ducking

    sr = AUDIO_SAMPLE_RATE
    total = 4 * sr
    # Constant-amplitude stereo music bed (1.0)
    b3_l = array.array("f", [1.0]) * total
    b3_r = array.array("f", [1.0]) * total
    b1 = (array.array("f", [0.0]) * total, array.array("f", [0.0]) * total)
    # Speech on Bus 2: active 0.0..1.85s, brief 0.30s breath 1.85..2.15s across shot boundary @ 2.0s, active 2.15..4.0s
    b2_l = array.array("f", [0.0]) * total
    for i in range(0, int(1.85 * sr)):
        b2_l[i] = 0.25
    for i in range(int(2.15 * sr), total):
        b2_l[i] = 0.25
    b2 = (b2_l, array.array("f", b2_l))

    duck_r = 10.0 ** (-17.0 / 20.0)
    bed_r = 10.0 ** (-9.0 / 20.0)
    spans = [
        {
            "start": 0,
            "end": 2 * sr,
            "mode": "narration",
            "active_music": "film_score",
            "use_tts": True,
            "has_native_omni_narration": False,
            "base_music_gain": 1.0,
            "duck_ratio": duck_r,
            "bed_ratio": bed_r,
        },
        {
            "start": 2 * sr,
            "end": total,
            "mode": "narration",
            "active_music": "film_score",
            "use_tts": True,
            "has_native_omni_narration": False,
            "base_music_gain": 1.0,
            "duck_ratio": duck_r,
            "bed_ratio": bed_r,
        },
    ]

    _apply_timeline_continuous_music_ducking((b3_l, b3_r), b1, b2, spans)
    # Right at the 2.0s shot boundary inside the 0.30s breath, music MUST stay steadily ducked near duck_r (no swell!)
    boundary_gain = b3_l[2 * sr]
    assert abs(boundary_gain - duck_r) < 0.02, f"Music pumped at shot boundary: {boundary_gain:.3f} vs duck {duck_r:.3f}"


def test_smart_stitch_api_contract_and_validation(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """POST /assemble accepts smart_stitch flags, validates input types, and stores stitch_report on project."""
    from app.db import db
    from app.security import rate_limiter
    from app.services import assembler
    from app.services.storage import LocalMediaStorage

    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STUDIO_PASSWORD_REQUIRED", "false")
    rate_limiter._hits.clear()

    db_path = tmp_path / "api_stitch.db"
    media_dir = tmp_path / "media"
    monkeypatch.setattr(db, "db_path", db_path)
    db.init()
    local_store = LocalMediaStorage(root=media_dir)
    monkeypatch.setattr(assembler, "get_media_storage", lambda: local_store)

    with TestClient(app) as client:
        sess = client.get("/api/auth/session")
        assert sess.status_code == 200
        csrf = sess.json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}

        r_proj = client.post(
            "/api/projects",
            headers=headers,
            json={"premise": "Two astronauts discover an ancient lantern on Europa.", "skip_intake_questions": True},
        )
        assert r_proj.status_code == 200
        pid = r_proj.json()["project"]["id"]

        # Create 2 quick rendered mock scenes
        shot_bytes = _render_custom_mp4(
            duration_sec=3,
            moving_tail=False,
            audio_fn=lambda t: (0.18 * math.sin(2 * math.pi * 260 * t), 0.18 * math.sin(2 * math.pi * 260 * t)) if t < 2.0 else (0.0, 0.0),
        )
        for idx in (1, 2):
            sc = db.create_scene(pid, idx, f"Scene {idx}", "Beat", "", "", "Action", "Sound", [], duration_sec=3)
            fn = local_store.put_bytes(shot_bytes, ".mp4", mime_type="video/mp4")
            mf = db.create_media_file(pid, fn, "video/mp4", len(shot_bytes))
            db.update_scene(sc["id"], video_media_id=mf["id"], status="rendered")

        # Invalid type for smart_stitch must return 422
        r_bad = client.post(
            f"/api/projects/{pid}/assemble",
            headers=headers,
            json={"smart_stitch": "not-a-bool-value"},
        )
        assert r_bad.status_code == 422

        # Valid Smart Stitch assembly request
        r_ok = client.post(
            f"/api/projects/{pid}/assemble",
            headers=headers,
            json={
                "ambient_duck_db": -14.0,
                "crossfade_sec": 0.25,
                "include_subtitles": True,
                "smart_stitch": True,
                "smart_stitch_use_ai": True,
            },
        )
        assert r_ok.status_code == 200

        deadline = time.time() + 25.0
        proj_data = None
        while time.time() < deadline:
            ws = client.get(f"/api/projects/{pid}")
            if ws.status_code == 200 and ws.json()["project"].get("final_video_media_id"):
                proj_data = ws.json()["project"]
                break
            time.sleep(0.2)

        assert proj_data is not None
        assert proj_data["status"] == "assembled"
        assert proj_data["stitch_report"]["enabled"] is True
        assert len(proj_data["stitch_report"]["edits"]) == 2

        # Stems endpoint also accepts smart_stitch query flag cleanly
        r_stems = client.get(f"/api/projects/{pid}/export-stems?smart_stitch=true")
        assert r_stems.status_code == 200
        assert r_stems.headers["content-type"] == "application/zip"
