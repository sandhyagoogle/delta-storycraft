"""Tests for Two-Level Scenes -> Shots hierarchy, Anchor Frame Chaining, Master Blocking Plates, and Scene-Aware QA."""

from __future__ import annotations

import io
import time
from pathlib import Path

import av
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageStat

from app import config, db as db_module
from app.main import app
from app.services.backup_service import build_film_backup_zip, restore_film_from_zip_bytes
from app.services.prompt_compiler import compile_scene_prompt
from app.services.scene_studio import extract_smart_anchor_frame_png
from app.services.script_parser import count_explicit_script_scenes, extract_script_scene_blocks


@pytest.fixture
def isolated_studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GCS_BUCKET_NAME", raising=False)

    test_db = tmp_path / "test_scenes_shots.db"
    test_media = tmp_path / "media"
    test_media.mkdir()

    monkeypatch.setattr(db_module.db, "db_path", test_db)
    monkeypatch.setattr(config, "MEDIA_DIR", test_media)
    import app.routers.media as media_router
    import app.routers.projects as proj_router
    import app.security as sec_mod
    import app.services.asset_foundry as af_mod
    import app.services.backup_service as bak_mod
    import app.services.scene_studio as scene_mod
    import app.services.storage as storage_mod
    import app.services.style_studio as style_mod

    local_store = lambda: storage_mod.LocalMediaStorage(root=test_media)
    monkeypatch.setattr(sec_mod, "MEDIA_DIR", test_media)
    monkeypatch.setattr(storage_mod, "MEDIA_DIR", test_media)
    monkeypatch.setattr(storage_mod, "get_media_storage", local_store)
    monkeypatch.setattr(af_mod, "get_media_storage", local_store)
    monkeypatch.setattr(style_mod, "get_media_storage", local_store)
    monkeypatch.setattr(scene_mod, "get_media_storage", local_store)
    monkeypatch.setattr(media_router, "get_media_storage", local_store)
    monkeypatch.setattr(proj_router, "get_media_storage", local_store)
    monkeypatch.setattr(bak_mod, "get_media_storage", local_store)
    sec_mod.rate_limiter._hits.clear()

    db_module.db.init()
    return tmp_path


def _auth_headers(client: TestClient) -> dict[str, str]:
    sess = client.get("/api/auth/session")
    assert sess.status_code == 200
    csrf = sess.json()["csrf_token"]
    return {"X-CSRF-Token": csrf}


def _wait_for_job(project_id: str, job_id: str, timeout_sec: float = 15.0) -> dict:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        jobs = db_module.db.list_jobs(project_id, limit=50)
        job = next((j for j in jobs if j["id"] == job_id), None)
        if job and job["status"] in ("completed", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout_sec}s")


def _make_synthetic_fade_to_black_mp4(width: int = 160, height: int = 90, fps: int = 12) -> bytes:
    """Create a 3.0s MP4 with detailed sharp geometry in [0..2.2s] and pure black fade in [2.3..3.0s]."""
    buf = io.BytesIO()
    with av.open(buf, mode="w", format="mp4") as container:
        stream = container.add_stream("mpeg4", rate=fps)
        stream.width = width
        stream.height = height
        stream.pix_fmt = "yuv420p"
        total_frames = int(fps * 3.0)
        for idx in range(total_frames):
            ts = idx / float(fps)
            if ts >= 2.3:
                img = Image.new("RGB", (width, height), (0, 0, 0))
            else:
                img = Image.new("RGB", (width, height), (45, 70, 120))
                draw = ImageDraw.Draw(img)
                # Crisp high-contrast checkerboard bars so edge sharpness is high
                for x in range(8, width - 8, 16):
                    draw.rectangle([x, 12, x + 7, height - 12], fill=(235, 210, 150))
                # Slight color shift at t~1.0s to verify exact timestamp seek
                if 0.85 <= ts <= 1.15:
                    draw.rectangle([0, 0, width, 20], fill=(220, 40, 40))
            frame = av.VideoFrame.from_image(img)
            for pkt in stream.encode(frame):
                container.mux(pkt)
        for pkt in stream.encode():
            container.mux(pkt)
    return buf.getvalue()


def test_romeo_and_juliet_nested_scene_shot_parsing():
    script_path = Path(__file__).resolve().parent.parent / "examples" / "scripts" / "08_romeo_and_juliet.txt"
    text = script_path.read_text(encoding="utf-8")

    blocks = extract_script_scene_blocks(text)
    assert len(blocks) == 13
    assert count_explicit_script_scenes(text) == 13

    # Verify exact 5 parent Scenes grouping: 3 + 3 + 2 + 2 + 3 = 13 shots
    by_parent: dict[int, list[dict]] = {}
    for blk in blocks:
        pnum = blk["parent_scene_number"]
        by_parent.setdefault(pnum, []).append(blk)

    assert sorted(by_parent.keys()) == [1, 2, 3, 4, 5]
    assert [len(by_parent[k]) for k in (1, 2, 3, 4, 5)] == [3, 3, 2, 2, 3]
    assert "BALLROOM" in by_parent[1][0]["parent_scene_title"].upper()
    assert by_parent[1][0]["parent_set"] != ""
    assert by_parent[1][0]["parent_blocking"] != ""
    assert by_parent[5][2]["continuity_mode"] == "continuous_start_frame"


def test_legacy_project_auto_grouping_idempotent(isolated_studio):
    db = db_module.db
    proj = db.create_project(
        title="Legacy Flat Project",
        premise="Ballroom then Courtyard",
        audience="Adults",
        target_duration_sec=60,
        aspect_ratio="16:9",
        resolution="720p",
        pacing_template="fable_legend",
        narrator_voice="Charon",
        narrator_style="Warm",
        intake_questions=[],
    )
    loc_ballroom = db.create_asset(proj["id"], "location", "Verona Ballroom", "Candlelit hall", "Candlelit hall")
    loc_courtyard = db.create_asset(proj["id"], "location", "Balcony Courtyard", "Moonlit garden", "Moonlit garden")
    char_romeo = db.create_asset(proj["id"], "character", "Romeo", "Young nobleman", "Young nobleman")

    # 3 Ballroom shots followed by 3 Courtyard shots (all with story_scene_id = None initially)
    for i in range(1, 7):
        loc = loc_ballroom if i <= 3 else loc_courtyard
        db.create_scene(
            project_id=proj["id"],
            scene_index=i,
            title=f"Shot {i}",
            beat_summary=f"Beat {i}",
            narration_text="",
            on_screen_text="",
            action_prompt=f"SEQUENCE: 8s take.\nShot 1 [0-8s]: Start frame: Inside {loc['name']}. Action: Romeo turns. Ends on: Hold.",
            audio_prompt="Natural ambience.",
            asset_ids=[loc["id"], char_romeo["id"]],
            duration_sec=8,
        )

    grouped_first = db.ensure_project_story_scenes(proj["id"])
    assert len(grouped_first) == 2
    assert grouped_first[0]["title"] == "Verona Ballroom"
    assert grouped_first[0]["location_asset_id"] == loc_ballroom["id"]
    assert grouped_first[1]["title"] == "Balcony Courtyard"
    assert grouped_first[1]["location_asset_id"] == loc_courtyard["id"]

    shots = db.list_scenes(proj["id"])
    assert [s["shot_index_in_scene"] for s in shots] == [1, 2, 3, 1, 2, 3]
    assert [s["continuity_mode"] for s in shots] == [
        "establish",
        "cut_anchor",
        "cut_anchor",
        "establish",
        "cut_anchor",
        "cut_anchor",
    ]
    assert shots[0]["story_scene_id"] == grouped_first[0]["id"]
    assert shots[3]["story_scene_id"] == grouped_first[1]["id"]

    # Idempotency check: second call returns exact same story_scene IDs without rebuilding
    grouped_second = db.ensure_project_story_scenes(proj["id"])
    assert [g["id"] for g in grouped_second] == [g["id"] for g in grouped_first]


def test_compile_scene_prompt_6_slot_anchor_and_scene_boundary():
    project = {
        "id": "p1",
        "title": "Verona",
        "pacing_template": "fable_legend",
        "style_guide": {"visual_style": "Painterly oil cinema", "color_palette": "Gold and indigo"},
        "style_config": {"visual": {"prompt": "Painterly oil cinema"}, "audio": {"narration_mode": "separate_tts"}},
    }
    style_key = {"id": "sk1", "kind": "style_key", "name": "Master Style Key", "media_id": "mid_style"}
    loc_ballroom = {"id": "loc1", "kind": "location", "name": "Ballroom", "description": "Arched candlelit hall", "media_id": "mid_ballroom"}
    char_romeo = {
        "id": "c1",
        "kind": "character",
        "name": "Romeo",
        "description": "Indigo doublet",
        "media_id": "mid_romeo_p",
        "character_profile": {"portrait_media_id": "mid_romeo_p", "full_body_media_id": "mid_romeo_fb"},
    }
    char_juliet = {
        "id": "c2",
        "kind": "character",
        "name": "Juliet",
        "description": "Crimson gown",
        "media_id": "mid_juliet_p",
        "character_profile": {"portrait_media_id": "mid_juliet_p", "full_body_media_id": "mid_juliet_fb"},
    }
    prop_mask = {"id": "pr1", "kind": "prop", "name": "Silver Mask", "description": "Filigree mask", "media_id": "mid_mask"}

    ss_ballroom = {
        "id": "ss_1",
        "scene_number": 1,
        "title": "Capulet Ballroom",
        "location_asset_id": "loc1",
        "blocking_notes": "Juliet left of stone pillar, Romeo steps from right arcade",
        "lighting_state": "Warm golden candlelight",
        "master_plate_media_id": "mid_master_plate",
    }
    ss_courtyard = {
        "id": "ss_2",
        "scene_number": 2,
        "title": "Moonlit Courtyard",
        "location_asset_id": "loc2",
        "blocking_notes": "Juliet on upper-left balcony, Romeo in lower-right shadows",
        "lighting_state": "Cool silver moonlight",
        "master_plate_media_id": None,
    }

    shot_1_1 = {
        "id": "s1",
        "scene_index": 1,
        "title": "Arrival",
        "duration_sec": 8,
        "story_scene_id": "ss_1",
        "shot_index_in_scene": 1,
        "continuity_mode": "establish",
        "continuity_frame_media_id": "mid_shot1_sharp_anchor",
        "action_prompt": "SEQUENCE: 8s single continuous take.\nShot 1 [0-8s]: Start frame: Wide ballroom. Action: Romeo enters. Ends on: Hold.",
        "audio_prompt": "Distant footsteps.",
    }
    shot_1_2 = {
        "id": "s2",
        "scene_index": 2,
        "title": "Eyes Meet",
        "duration_sec": 8,
        "story_scene_id": "ss_1",
        "shot_index_in_scene": 2,
        "continuity_mode": "cut_anchor",
        "action_prompt": "SEQUENCE: 8s single continuous take.\nShot 1 [0-8s]: Start frame: Over-shoulder reverse angle on Juliet. Action: She lifts her gaze. Ends on: Shared stillness.",
        "audio_prompt": "Soft rustle of silk.",
    }
    shot_1_3 = {
        "id": "s3",
        "scene_index": 3,
        "title": "Continuous Hand Touch",
        "duration_sec": 8,
        "story_scene_id": "ss_1",
        "shot_index_in_scene": 3,
        "continuity_mode": "continuous_start_frame",
        "anchor_frame_media_id": "mid_shot2_manual_anchor",
        "anchor_timestamp_sec": 6.4,
        "action_prompt": "SEQUENCE: 8s single continuous take.\nShot 1 [0-8s]: Start frame: Continue gliding closer to their hands. Action: Fingers touch. Ends on: Hold.",
        "audio_prompt": "Quiet breath.",
    }
    shot_2_1 = {
        "id": "s4",
        "scene_index": 4,
        "title": "Balcony Reveal",
        "duration_sec": 8,
        "story_scene_id": "ss_2",
        "shot_index_in_scene": 1,
        "continuity_mode": "establish",
        "action_prompt": "SEQUENCE: 8s single continuous take.\nShot 1 [0-8s]: Start frame: Wide courtyard under moonlight. Action: Romeo looks upward. Ends on: Hold.",
        "audio_prompt": "Night breeze.",
    }

    # 1. Cut Anchor (Shot 1.2) — inherits Shot 1.1's frame + Master Plate + Style Key + Cast/Props, strictly <= 6 images
    c_cut = compile_scene_prompt(
        project,
        shot_1_2,
        style_key,
        [loc_ballroom, char_romeo, char_juliet, prop_mask],
        [],
        previous_scene=shot_1_1,
        story_scene=ss_ballroom,
    )
    assert c_cut.effective_continuity_mode == "cut_anchor"
    assert c_cut.active_anchor_media_id == "mid_shot1_sharp_anchor"
    assert len(c_cut.ordered_media_ids) <= 6
    assert "mid_shot1_sharp_anchor" in c_cut.ordered_media_ids
    assert "mid_master_plate" in c_cut.ordered_media_ids
    assert c_cut.ordered_media_ids[0] == "mid_style"
    assert "do NOT copy this image as a literal starting frame" in c_cut.compiled_prompt
    assert "Master Blocking Plate" in c_cut.compiled_prompt
    assert "Juliet left of stone pillar" in c_cut.compiled_prompt

    # 2. Continuous Start Frame (Shot 1.3) — manual anchor MUST occupy Slot #1 (index 0)!
    c_cont = compile_scene_prompt(
        project,
        shot_1_3,
        style_key,
        [loc_ballroom, char_romeo, char_juliet],
        [],
        previous_scene=shot_1_2,
        story_scene=ss_ballroom,
    )
    assert c_cont.effective_continuity_mode == "continuous_start_frame"
    assert c_cont.anchor_source == "manual"
    assert len(c_cont.ordered_media_ids) <= 6
    assert c_cont.ordered_media_ids[0] == "mid_shot2_manual_anchor"
    assert "EXACT STARTING FRAME" in c_cont.compiled_prompt
    assert "Use the first image as the exact literal starting frame" in c_cont.compiled_prompt
    # Anti-duplication + identity-only cast binding (1 portrait per actor, explicit headcount lock, zero clones!)
    assert "mid_romeo_p" in c_cont.ordered_media_ids
    assert "mid_juliet_p" in c_cont.ordered_media_ids
    assert "mid_romeo_fb" not in c_cont.ordered_media_ids
    assert "mid_juliet_fb" not in c_cont.ordered_media_ids
    assert "IDENTITY-ONLY reference for the SAME character Romeo ALREADY visible in the first image" in c_cont.compiled_prompt
    assert "IDENTITY-ONLY reference for the SAME character Juliet ALREADY visible in the first image" in c_cont.compiled_prompt
    assert "Anti-duplication & cast headcount lock (CRITICAL)" in c_cont.compiled_prompt
    assert "ONLY ONE Romeo and ONLY ONE Juliet (2 named cast members total" in c_cont.compiled_prompt
    assert "DO NOT spawn, add, or duplicate a second Romeo" in c_cont.compiled_prompt
    assert "animate ONLY the existing figures already standing in the first image" in c_cont.compiled_prompt

    # 2b. Continuous Start Frame with ZERO linked cast characters emits an identity-drift warning!
    c_cont_nocast = compile_scene_prompt(
        project,
        shot_1_3,
        style_key,
        [loc_ballroom],
        [],
        previous_scene=shot_1_2,
        story_scene=ss_ballroom,
    )
    assert any("without linked Cast character references" in w for w in c_cont_nocast.warnings)

    # 3. Cross-Scene Boundary (Shot 2.1) — MUST NOT inherit Shot 1.1/1.3's anchor frame!
    shot_1_3_rendered = {**shot_1_3, "continuity_frame_media_id": "mid_shot3_ballroom_end"}
    c_new_scene = compile_scene_prompt(
        project,
        shot_2_1,
        style_key,
        [char_romeo, char_juliet],
        [],
        previous_scene=shot_1_3_rendered,
        story_scene=ss_courtyard,
    )
    assert c_new_scene.effective_continuity_mode == "establish"
    assert c_new_scene.active_anchor_media_id is None
    assert "mid_shot3_ballroom_end" not in c_new_scene.ordered_media_ids
    assert "New Scene boundary" in c_new_scene.compiled_prompt


def test_smart_anchor_frame_extraction_skips_black_fade_and_seeks_timestamp():
    mp4_bytes = _make_synthetic_fade_to_black_mp4()

    # Smart `cut_anchor` MUST skip the black [2.3..3.0s] fade and extract a bright sharp frame (< 2.3s)
    png_smart, ts_smart = extract_smart_anchor_frame_png(mp4_bytes, mode="cut_anchor")
    assert png_smart is not None
    assert ts_smart < 2.3
    luma_smart = ImageStat.Stat(Image.open(io.BytesIO(png_smart)).convert("L")).mean[0]
    assert luma_smart > 40.0

    # Explicit timestamp seek at 1.0s extracts the red-bannered frame right near 1.0s
    png_ts, ts_exact = extract_smart_anchor_frame_png(mp4_bytes, timestamp_sec=1.0)
    assert png_ts is not None
    assert abs(ts_exact - 1.0) <= 0.15
    img_ts = Image.open(io.BytesIO(png_ts)).convert("RGB")
    r_top, g_top, b_top = img_ts.getpixel((img_ts.width // 2, 4))
    assert r_top > 150 and g_top < 90


def test_end_to_end_scenes_shots_capture_master_plate_batch_audit_and_backup(isolated_studio):
    with TestClient(app) as client:
        _run_end_to_end_scenes_shots(client)


def _run_end_to_end_scenes_shots(client: TestClient):
    headers = _auth_headers(client)

    # 1. Create a 2-Scene (2 shots each = 4 shots total) project and test all endpoints + security guards
    p_resp = client.post(
        "/api/projects",
        headers=headers,
        json={
            "premise": "Two scenes in Verona",
            "audience": "Adults",
            "target_duration_sec": 40,
            "aspect_ratio": "16:9",
            "resolution": "720p",
            "pacing_template": "fable_legend",
            "narrator_voice": "Charon",
        },
    )
    assert p_resp.status_code == 200
    pid = p_resp.json()["project"]["id"]

    # Create a second project to verify strict cross-project IDOR isolation!
    p2_resp = client.post(
        "/api/projects",
        headers=headers,
        json={"premise": "Other Project", "audience": "Adults"},
    )
    assert p2_resp.status_code == 200
    pid2 = p2_resp.json()["project"]["id"]

    db = db_module.db
    loc1 = db.create_asset(pid, "location", "Grand Ballroom", "Candlelit hall", "Candlelit hall")
    loc2 = db.create_asset(pid, "location", "Stone Courtyard", "Moonlit courtyard", "Moonlit courtyard")
    loc_other = db.create_asset(pid2, "location", "Other Set", "Other", "Other")
    hero = db.create_asset(pid, "character", "Romeo", "Young nobleman", "Young nobleman")
    sk = db.create_asset(pid, "style_key", "Master Style Key", "Painterly", "Painterly")
    db.update_project_fields(pid, style_key_asset_id=sk["id"])

    s1 = db.create_scene(pid, 1, "Ballroom Wide", "Enter", "", "", "SEQUENCE: 6s take.\nShot 1 [0-6s]: Start frame: Wide. Action: Walk. Ends on: Stop.", "Footsteps.", [loc1["id"], hero["id"]], 6)
    s2 = db.create_scene(pid, 2, "Ballroom Close", "Eyes meet", "", "", "SEQUENCE: 6s take.\nShot 1 [0-6s]: Start frame: Close. Action: Turn. Ends on: Hold.", "Silk rustle.", [loc1["id"], hero["id"]], 6)
    s3 = db.create_scene(pid, 3, "Courtyard Wide", "Moonlight", "", "", "SEQUENCE: 6s take.\nShot 1 [0-6s]: Start frame: Garden. Action: Look up. Ends on: Hold.", "Breeze.", [loc2["id"], hero["id"]], 6)
    s4 = db.create_scene(pid, 4, "Courtyard Reverse", "Vow", "", "", "SEQUENCE: 6s take.\nShot 1 [0-6s]: Start frame: Balcony. Action: Reach out. Ends on: Hold.", "Quiet night.", [loc2["id"], hero["id"]], 6)
    s_other = db.create_scene(pid2, 1, "Other Shot", "Other", "", "", "SEQUENCE: 6s.\nShot 1 [0-6s]: Start frame: X. Action: Y. Ends on: Z.", "Quiet.", [loc_other["id"]], 6)

    # 2. Workspace GET auto-groups into 2 Story Scenes
    ws_resp = client.get(f"/api/projects/{pid}")
    assert ws_resp.status_code == 200
    ws = ws_resp.json()
    assert len(ws["story_scenes"]) == 2
    ss1, ss2 = ws["story_scenes"]
    assert ss1["title"] == "Grand Ballroom"
    assert ss2["title"] == "Stone Courtyard"

    # 3. IDOR guard: updating ss1 with other project's location asset MUST be rejected (400)
    idor_loc = client.post(
        f"/api/projects/{pid}/scenes/story-scenes/{ss1['id']}/update",
        headers=headers,
        json={"location_asset_id": loc_other["id"]},
    )
    assert idor_loc.status_code == 400

    # Valid update to Story Scene blocking + lighting
    upd_ss = client.post(
        f"/api/projects/{pid}/scenes/story-scenes/{ss1['id']}/update",
        headers=headers,
        json={
            "title": "Capulet Masquerade Ballroom",
            "blocking_notes": "Romeo stage-right by pillar, chandelier centered overhead",
            "lighting_state": "Warm golden candlelight",
        },
    )
    assert upd_ss.status_code == 200
    assert upd_ss.json()["story_scene"]["title"] == "Capulet Masquerade Ballroom"
    assert "Romeo stage-right by pillar" in db.get_scene(s2["id"])["compiled_prompt"]

    # 4. Stage Master Blocking Plate (Phase 3)
    plate_resp = client.post(
        f"/api/projects/{pid}/scenes/story-scenes/{ss1['id']}/stage-master-plate",
        headers=headers,
        json={"image_quality": "fast"},
    )
    assert plate_resp.status_code == 200
    plate_job = _wait_for_job(pid, plate_resp.json()["job"]["id"])
    assert plate_job["status"] == "completed"
    fresh_ss1 = db.get_story_scene(ss1["id"])
    assert fresh_ss1["master_plate_media_id"] is not None
    assert "Master Blocking Plate" in db.get_scene(s1["id"])["compiled_prompt"]

    # 5. Scene-Parallel / Shot-Sequential Batch Render (`POST /generate-all`)
    batch_resp = client.post(f"/api/projects/{pid}/scenes/generate-all", headers=headers, json={})
    assert batch_resp.status_code == 200
    batch_job = _wait_for_job(pid, batch_resp.json()["job"]["id"], timeout_sec=30.0)
    assert batch_job["status"] == "completed"
    assert batch_job["meta"]["execution_mode"] == "scene_parallel_shot_sequential"
    assert batch_job["meta"]["scene_group_count"] == 2

    # Verify Shot 1.2 compiled with Shot 1.1's anchor frame (within-scene chaining!)
    fresh_s1 = db.get_scene(s1["id"])
    fresh_s2 = db.get_scene(s2["id"])
    fresh_s3 = db.get_scene(s3["id"])
    assert fresh_s1["continuity_frame_media_id"] is not None
    assert "spatial & blocking continuity anchor" in fresh_s2["compiled_prompt"]
    assert "New Scene boundary" in fresh_s3["compiled_prompt"]

    # 6. Manual Frame Capture + Cross-Project IDOR guard
    idor_cap = client.post(
        f"/api/projects/{pid}/scenes/{s2['id']}/capture-anchor-frame",
        headers=headers,
        json={"source_scene_id": s_other["id"], "timestamp_sec": 1.5},
    )
    assert idor_cap.status_code == 404

    cap_resp = client.post(
        f"/api/projects/{pid}/scenes/{s2['id']}/capture-anchor-frame",
        headers=headers,
        json={"source_scene_id": s1["id"], "timestamp_sec": 2.4},
    )
    assert cap_resp.status_code == 200
    cap_data = cap_resp.json()
    assert cap_data["anchor_media_id"] is not None
    assert abs(cap_data["anchor_timestamp_sec"] - 2.4) <= 0.3
    assert cap_data["upscale_meta"]["upscaled"] is True
    assert max(cap_data["upscale_meta"]["width"], cap_data["upscale_meta"]["height"]) >= 1920
    assert db.get_scene(s2["id"])["anchor_frame_media_id"] == cap_data["anchor_media_id"]

    # Capture with upscale=False keeps native decoded frame size
    raw_cap = client.post(
        f"/api/projects/{pid}/scenes/{s2['id']}/capture-anchor-frame",
        headers=headers,
        json={"source_scene_id": s1["id"], "timestamp_sec": 2.0, "upscale": False},
    )
    assert raw_cap.status_code == 200
    assert raw_cap.json()["upscale_meta"]["upscaled"] is False

    # Capture current frame directly as Scene 1's crisp 2K Master Blocking Plate!
    mp_cap = client.post(
        f"/api/projects/{pid}/scenes/story-scenes/{ss1['id']}/capture-master-plate",
        headers=headers,
        json={"source_scene_id": s1["id"], "timestamp_sec": 2.4, "upscale": True},
    )
    assert mp_cap.status_code == 200, mp_cap.text
    mp_data = mp_cap.json()
    assert mp_data["master_plate_media_id"] is not None
    assert mp_data["upscale_meta"]["upscaled"] is True
    assert max(mp_data["upscale_meta"]["width"], mp_data["upscale_meta"]["height"]) >= 1920
    assert db.get_story_scene(ss1["id"])["master_plate_media_id"] == mp_data["master_plate_media_id"]
    assert "Master Blocking Plate" in db.get_scene(s2["id"])["compiled_prompt"]

    # Re-capture crisp 2K anchor on s2 for subsequent backup assertions
    cap_resp = client.post(
        f"/api/projects/{pid}/scenes/{s2['id']}/capture-anchor-frame",
        headers=headers,
        json={"source_scene_id": s1["id"], "timestamp_sec": 2.4, "upscale": True},
    )
    assert cap_resp.status_code == 200
    cap_data = cap_resp.json()

    # Switch Shot 1.2 to continuous_start_frame and verify Slot 1 literal start frame wording
    mode_resp = client.post(
        f"/api/projects/{pid}/scenes/{s2['id']}/update",
        headers=headers,
        json={"continuity_mode": "continuous_start_frame"},
    )
    assert mode_resp.status_code == 200
    assert "EXACT STARTING FRAME" in mode_resp.json()["scene"]["compiled_prompt"]

    # 7. Scene-Aware Step 5 Continuity Audit
    audit_resp = client.post(f"/api/projects/{pid}/continuity-audit", headers=headers, json={})
    assert audit_resp.status_code == 200
    junctions = audit_resp.json()["continuity_report"]["junctions"]
    assert len(junctions) == 3
    # 1->2 (Same Scene 1), 2->3 (New Scene 1->2), 3->4 (Same Scene 2)
    assert [j["same_story_scene"] for j in junctions] == [True, False, True]
    assert [j["scene_boundary_type"] for j in junctions] == ["same_scene", "new_scene", "same_scene"]
    assert junctions[0]["from_shot_label"] == "Scene 1 • Shot 1"
    assert junctions[0]["to_shot_label"] == "Scene 1 • Shot 2"

    # 8. Backup & Restore preserves story_scenes, master_plate_media_id, anchor_frame_media_id & continuity_mode!
    zip_bytes, _summary = build_film_backup_zip(pid)
    restored = restore_film_from_zip_bytes(zip_bytes)
    r_pid = restored["project"]["id"]
    assert r_pid != pid
    r_story_scenes = db.list_story_scenes(r_pid)
    assert len(r_story_scenes) == 2
    assert r_story_scenes[0]["title"] == "Capulet Masquerade Ballroom"
    assert r_story_scenes[0]["master_plate_media_id"] is not None
    assert r_story_scenes[0]["master_plate_media_id"] != fresh_ss1["master_plate_media_id"]

    r_shots = db.list_scenes(r_pid)
    assert len(r_shots) == 4
    assert r_shots[0]["story_scene_id"] == r_story_scenes[0]["id"]
    assert r_shots[1]["story_scene_id"] == r_story_scenes[0]["id"]
    assert r_shots[1]["continuity_mode"] == "continuous_start_frame"
    assert r_shots[1]["anchor_frame_media_id"] is not None
    assert r_shots[1]["anchor_frame_media_id"] != cap_data["anchor_media_id"]
    assert r_shots[2]["story_scene_id"] == r_story_scenes[1]["id"]


def test_upscale_captured_frame_live_nano_banana_pro_2k_and_fallback(monkeypatch):
    """In live mode, upscale_captured_frame_image invokes Nano Banana Pro at 2K and falls back cleanly to Lanczos 2K on error."""
    from app.services import gemini_client
    from app.services.scene_studio import upscale_captured_frame_image

    # Build a small 640x360 raw PNG frame
    src_img = Image.new("RGB", (640, 360), (40, 55, 75))
    buf = io.BytesIO()
    src_img.save(buf, format="PNG")
    raw_png = buf.getvalue()

    # Build a crisp 2752x1536 simulated Nano Banana Pro 2K output
    hi_img = Image.new("RGB", (2752, 1536), (40, 55, 75))
    hi_buf = io.BytesIO()
    hi_img.save(hi_buf, format="PNG")
    hi_png = hi_buf.getvalue()

    seen_kwargs: dict = {}

    def _fake_gen_image(prompt: str, **kwargs):
        seen_kwargs.update(kwargs)
        return hi_png, "image/png"

    monkeypatch.setenv("STUDIO_MOCK_MODE", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")
    monkeypatch.setattr(gemini_client.gemini_service, "generate_image", _fake_gen_image)

    out_bytes, out_mime, meta = upscale_captured_frame_image(raw_png, aspect_ratio="16:9", visual_style="35mm cinema")
    assert out_mime == "image/png"
    assert meta["upscaled"] is True
    assert meta["method"] == "nano_banana_pro_2k"
    assert (meta["width"], meta["height"]) == (2752, 1536)
    assert seen_kwargs["image_size"] == "2K"
    assert seen_kwargs["fast_image"] is False
    assert len(seen_kwargs["reference_images"]) == 1

    # Verify graceful Lanczos 2K fallback when AI call raises
    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated transient Vertex AI error")

    monkeypatch.setattr(gemini_client.gemini_service, "generate_image", _boom)
    fb_bytes, fb_mime, fb_meta = upscale_captured_frame_image(raw_png, aspect_ratio="16:9")
    assert fb_mime == "image/png"
    assert fb_meta["upscaled"] is True
    assert fb_meta["method"] == "lanczos_2k_fallback"
    assert max(fb_meta["width"], fb_meta["height"]) >= 2048
    with Image.open(io.BytesIO(fb_bytes)) as fb_im:
        assert fb_im.size == (fb_meta["width"], fb_meta["height"])

