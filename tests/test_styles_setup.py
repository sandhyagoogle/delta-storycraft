"""End-to-end tests for the simplified Visual + Temporal Styles Setup flow."""

from __future__ import annotations

import io
import time
from pathlib import Path

import av
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import config, db as db_module
from app.main import app
from app.services.assembler import render_mock_temporal_style_mp4
from app.services.mock_provider import render_mock_tts_wav


@pytest.fixture
def isolated_studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GCS_BUCKET_NAME", raising=False)

    test_db = tmp_path / "test_styles.db"
    test_media = tmp_path / "media"
    test_media.mkdir()

    monkeypatch.setattr(db_module.db, "db_path", test_db)
    monkeypatch.setattr(config, "MEDIA_DIR", test_media)
    import app.routers.media as media_router
    import app.security as sec_mod
    import app.services.asset_foundry as af_mod
    import app.services.storage as storage_mod
    import app.services.style_studio as style_mod

    local_store = lambda: storage_mod.LocalMediaStorage(root=test_media)
    monkeypatch.setattr(sec_mod, "MEDIA_DIR", test_media)
    monkeypatch.setattr(storage_mod, "MEDIA_DIR", test_media)
    monkeypatch.setattr(storage_mod, "get_media_storage", local_store)
    monkeypatch.setattr(af_mod, "get_media_storage", local_store)
    monkeypatch.setattr(style_mod, "get_media_storage", local_store)
    monkeypatch.setattr(media_router, "get_media_storage", local_store)
    sec_mod.rate_limiter._hits.clear()

    db_module.db.init()
    return tmp_path


def _wait_for(fn, timeout_sec: float = 20.0):
    deadline = time.time() + timeout_sec
    last = None
    while time.time() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(0.1)
    raise AssertionError(f"Timed out waiting for condition. Last value: {last}")


def _sample_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (128, 72), (54, 96, 140)).save(buf, format="PNG")
    return buf.getvalue()


def test_visual_and_temporal_styles_prompts_images_videos_and_regeneration(isolated_studio: Path):
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # Create project (fast skip_intake_questions flow) & build storyboard directly
        project = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "A clockmaker crafts a tiny brass songbird that wakes a quiet winter village.",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        assert project["intake_questions"] == []
        pid = project["id"]

        bp_res = client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}})
        assert bp_res.status_code == 200

        ws = client.get(f"/api/projects/{pid}").json()
        assert "style_config" in ws
        assert ws["style_config"]["visual"]["prompt"]
        assert ws["style_config"]["temporal"]["prompt"]

        # 1. Generate & iteratively regenerate Visual Style via prompt (v1 -> v2)
        r_v1 = client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={"target": "visual", "prompt": "Warm oil painting with golden twilight shadows"},
        )
        assert r_v1.status_code == 200
        vis_v1 = _wait_for(
            lambda: (
                client.get(f"/api/projects/{pid}").json()["style_config"]["visual"]
                if client.get(f"/api/projects/{pid}").json()["style_config"]["visual"]["version"] >= 1
                else None
            )
        )
        assert vis_v1["source_type"] == "prompt"
        assert vis_v1["media_kind"] == "image"
        assert vis_v1["media_id"]

        r_v2 = client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={"target": "visual", "prompt": "Crisp gouache illustration in icy silver and candle amber"},
        )
        assert r_v2.status_code == 200
        vis_v2 = _wait_for(
            lambda: (
                client.get(f"/api/projects/{pid}").json()["style_config"]["visual"]
                if client.get(f"/api/projects/{pid}").json()["style_config"]["visual"]["version"] >= 2
                else None
            )
        )
        assert vis_v2["media_id"] != vis_v1["media_id"]
        assert "gouache" in vis_v2["prompt"].lower()

        # 2. Generate & regenerate Temporal Style 4s preview via prompt (v1 -> v2)
        r_t1 = client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={"target": "temporal", "prompt": "12fps handcrafted stop-motion cadence", "duration_sec": 3},
        )
        assert r_t1.status_code == 200
        tmp_v1 = _wait_for(
            lambda: (
                client.get(f"/api/projects/{pid}").json()["style_config"]["temporal"]
                if client.get(f"/api/projects/{pid}").json()["style_config"]["temporal"]["version"] >= 1
                else None
            )
        )
        assert tmp_v1["media_kind"] == "video"
        r_mp4 = client.get(f"/api/media/{tmp_v1['media_id']}")
        assert r_mp4.status_code == 200
        with av.open(io.BytesIO(r_mp4.content)) as container:
            assert len(container.streams.video) == 1

        # 3. Upload Image for Visual Style (allowed), rejected for Temporal & Both!
        png_bytes = _sample_png_bytes()
        r_img_ok = client.post(
            f"/api/projects/{pid}/styles/upload?target=visual",
            headers=headers,
            files={"file": ("palette.png", png_bytes, "image/png")},
        )
        assert r_img_ok.status_code == 200
        assert r_img_ok.json()["style_config"]["visual"]["source_type"] == "image"

        r_img_tmp_fail = client.post(
            f"/api/projects/{pid}/styles/upload?target=temporal",
            headers=headers,
            files={"file": ("palette.png", png_bytes, "image/png")},
        )
        assert r_img_tmp_fail.status_code == 400

        r_img_both_fail = client.post(
            f"/api/projects/{pid}/styles/upload?target=both",
            headers=headers,
            files={"file": ("palette.png", png_bytes, "image/png")},
        )
        assert r_img_both_fail.status_code == 400

        # 4. Upload 1 Reference Video for BOTH Visual & Temporal Style
        sample_mp4, _, _ = render_mock_temporal_style_mp4("Smooth sweeping crane glide", duration_sec=3, version=1)
        r_both = client.post(
            f"/api/projects/{pid}/styles/upload?target=both",
            headers=headers,
            files={"file": ("ref_both.mp4", sample_mp4, "video/mp4")},
        )
        assert r_both.status_code == 200
        cfg_both = r_both.json()["style_config"]
        assert cfg_both["visual"]["source_type"] == "video"
        assert cfg_both["visual"]["media_kind"] == "video"
        assert cfg_both["visual"]["keyframe_media_id"] is not None
        assert cfg_both["temporal"]["source_type"] == "video"
        assert cfg_both["temporal"]["shared_with_visual"] is True
        assert cfg_both["temporal"]["media_id"] == cfg_both["visual"]["media_id"]

        # Verify scenes automatically recompiled with shared video reference binding
        ws_after_both = client.get(f"/api/projects/{pid}").json()
        assert "Video reference binding" in ws_after_both["scenes"][0]["compiled_prompt"]

        # 5. Regenerate Visual Style with a prompt while keeping Temporal Style reference video intact!
        ver_before = cfg_both["visual"]["version"]
        r_vis_regen = client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={"target": "visual", "prompt": "Warm woodcut print with indigo ink and parchment paper"},
        )
        assert r_vis_regen.status_code == 200
        ws_after_regen = _wait_for(
            lambda: (
                client.get(f"/api/projects/{pid}").json()
                if client.get(f"/api/projects/{pid}").json()["style_config"]["visual"]["version"] > ver_before
                else None
            )
        )
        assert ws_after_regen["style_config"]["visual"]["source_type"] == "prompt"
        assert ws_after_regen["style_config"]["visual"]["media_kind"] == "image"
        assert ws_after_regen["style_config"]["temporal"]["source_type"] == "video"
        assert ws_after_regen["style_config"]["temporal"]["shared_with_visual"] is False

        # 5B. Generate Audio Style preview via prompt + voice, upload custom audio, reject image for audio
        r_aud = client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={
                "target": "audio",
                "prompt": "Warm acoustic ukulele with soft ocean breeze and calm bedtime voice",
                "narrator_voice": "Kore",
            },
        )
        assert r_aud.status_code == 200
        aud_v1 = _wait_for(
            lambda: (
                client.get(f"/api/projects/{pid}").json()["style_config"]["audio"]
                if client.get(f"/api/projects/{pid}").json()["style_config"]["audio"]["version"] >= 1
                else None
            )
        )
        assert aud_v1["voice"] == "Kore"
        assert aud_v1["media_id"] is not None
        r_wav = client.get(f"/api/media/{aud_v1['media_id']}")
        assert r_wav.status_code == 200
        assert r_wav.content.startswith(b"RIFF")

        # Image upload to audio style must be rejected
        r_img_aud_fail = client.post(
            f"/api/projects/{pid}/styles/upload?target=audio",
            headers=headers,
            files={"file": ("palette.png", png_bytes, "image/png")},
        )
        assert r_img_aud_fail.status_code == 400

        # Valid WAV upload to audio style succeeds
        sample_wav, _ = render_mock_tts_wav("Gentle tropical evening breeze and warm guitar.")
        r_wav_up = client.post(
            f"/api/projects/{pid}/styles/upload?target=audio",
            headers=headers,
            files={"file": ("ref_audio.wav", sample_wav, "audio/wav")},
        )
        assert r_wav_up.status_code == 200
        assert r_wav_up.json()["style_config"]["audio"]["source_type"] == "audio"

        # 6. Lock styles (Visual + Temporal + Audio) & verify stage advances cleanly to assets
        r_lock = client.post(
            f"/api/projects/{pid}/styles/update",
            headers=headers,
            json={
                "visual_prompt": "Warm woodcut print with indigo ink",
                "temporal_prompt": "Slow macro dolly with deliberate unhurried cuts",
                "audio_prompt": "Warm acoustic guitar and hushed wonder",
                "narrator_voice": "Aoede",
                "lock_styles": True,
            },
        )
        assert r_lock.status_code == 200
        assert r_lock.json()["style_config"]["locked"] is True
        assert r_lock.json()["style_config"]["audio"]["voice"] == "Aoede"
        assert r_lock.json()["project"]["narrator_voice"] == "Aoede"
        assert r_lock.json()["project"]["status"] == "assets"
        ws_locked = client.get(f"/api/projects/{pid}").json()
        assert "Warm acoustic guitar and hushed wonder" in ws_locked["scenes"][0]["compiled_prompt"]

        # 7. Verify CSRF is strictly enforced on style routes
        r_no_csrf = client.post(
            f"/api/projects/{pid}/styles/update",
            json={"visual_prompt": "Should fail without CSRF"},
        )
        assert r_no_csrf.status_code == 403


def test_cast_and_sets_strictly_follow_step2_visual_style(isolated_studio: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify Step 2 Visual Style governs Stage 3 Cast & Sets prompts, reference images, invalidation, and force regen."""
    from app.services.asset_foundry import (
        VisionQAReport,
        _load_step2_visual_style,
        build_style_conditioned_asset_prompt,
        generate_asset_image,
    )

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        project = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "A young violinist explores a rain-soaked lantern harbor with a brass compass.",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = project["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws = client.get(f"/api/projects/{pid}").json()
        cast_assets = [a for a in ws["assets"] if a["kind"] != "style_key"]
        assert len(cast_assets) >= 2
        char_asset = next(a for a in cast_assets if a["kind"] == "character")

        # --- Case 1: Prompt-only Step 2 Visual Style (no reference image yet) ---
        r_upd = client.post(
            f"/api/projects/{pid}/styles/update",
            headers=headers,
            json={"visual_prompt": "Tactile wool-felt stop-motion diorama with warm tungsten practical lights"},
        )
        assert r_upd.status_code == 200
        proj_prompt_only = db_module.db.get_project(pid)
        assert proj_prompt_only is not None
        p_only = build_style_conditioned_asset_prompt(
            proj_prompt_only, char_asset, char_asset["visual_prompt"], has_style_reference_image=False
        )
        assert "STRICT VISUAL STYLE:" in p_only
        assert "Tactile wool-felt stop-motion diorama" in p_only
        assert "zero text labels" in p_only

        # --- Case 2: Prompt + generated Visual Style image ---
        r_vis = client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={"target": "visual", "prompt": "Soft 3D painterly gouache storybook with sunlit mango gold"},
        )
        assert r_vis.status_code == 200
        _wait_for(
            lambda: client.get(f"/api/projects/{pid}").json()["style_config"]["visual"]["media_id"]
        )
        proj_prompt_img = db_module.db.get_project(pid)
        assert proj_prompt_img is not None
        vis_cfg, ref_bytes = _load_step2_visual_style(proj_prompt_img)
        assert vis_cfg["source_type"] == "prompt"
        assert ref_bytes is not None
        p_match = build_style_conditioned_asset_prompt(
            proj_prompt_img, char_asset, char_asset["visual_prompt"], has_style_reference_image=True
        )
        assert "STRICT VISUAL STYLE MATCH:" in p_match
        assert "Soft 3D painterly gouache storybook" in p_match

        # --- Case 3: Uploaded Visual Style image (must NOT inject conflicting Step 2 prompt text) ---
        png_bytes = _sample_png_bytes()
        r_img = client.post(
            f"/api/projects/{pid}/styles/upload?target=visual",
            headers=headers,
            files={"file": ("custom_look.png", png_bytes, "image/png")},
        )
        assert r_img.status_code == 200
        proj_uploaded_img = db_module.db.get_project(pid)
        assert proj_uploaded_img is not None
        p_transfer = build_style_conditioned_asset_prompt(
            proj_uploaded_img, char_asset, char_asset["visual_prompt"], has_style_reference_image=True
        )
        assert "STRICT VISUAL STYLE TRANSFER:" in p_transfer
        assert "Soft 3D painterly gouache storybook" not in p_transfer

        # --- Case 4: Verify non-mock generate_asset_image actually passes Step 2 reference image + conditioned prompt ---
        captured: dict = {}

        def _fake_generate_image(prompt, *, aspect_ratio="16:9", image_size="1K", reference_images=None):
            captured["prompt"] = prompt
            captured["reference_images"] = reference_images
            return png_bytes, "image/png"

        def _fake_qa(qa_prompt, schema_cls, *, style_key_bytes=None, candidate_bytes=None):
            captured["qa_prompt"] = qa_prompt
            captured["qa_style_key_bytes"] = style_key_bytes
            return VisionQAReport(status="pass", style_consistency_score=96, summary="Matches Step 2 style cleanly.")

        monkeypatch.setenv("STUDIO_MOCK_MODE", "false")
        monkeypatch.setenv("GEMINI_API_KEY", "test-dummy-key-for-unit-test")
        from app.services import asset_foundry as af_mod

        monkeypatch.setattr(af_mod.gemini_service, "generate_image", _fake_generate_image)
        monkeypatch.setattr(af_mod.gemini_service, "inspect_asset_vision_qa", _fake_qa)

        gen_res = generate_asset_image(pid, char_asset["id"])
        assert gen_res["qa_report"]["status"] == "pass"
        assert "STRICT VISUAL STYLE TRANSFER:" in captured["prompt"]
        assert captured["reference_images"] is not None and len(captured["reference_images"]) == 1
        assert captured["qa_style_key_bytes"] is not None

        # Switch back to mock mode for fast batch & invalidation checks
        monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)

        # Mark all cast assets generated + approved so we can verify selective invalidation & force regen
        for a in cast_assets:
            db_module.db.update_asset(a["id"], media_id=gen_res["asset"]["media_id"], version=1, qa_status="pass", approved=1)

        # Changing Temporal Style (video upload) must NOT invalidate approved Cast & Sets
        sample_mp4, _, _ = render_mock_temporal_style_mp4("Slow gliding dolly", duration_sec=3, version=1)
        r_tmp = client.post(
            f"/api/projects/{pid}/styles/upload?target=temporal",
            headers=headers,
            files={"file": ("motion_only.mp4", sample_mp4, "video/mp4")},
        )
        assert r_tmp.status_code == 200
        assert all(
            a["approved"] == 1 for a in db_module.db.list_assets(pid) if a["kind"] != "style_key"
        )

        # Changing Audio Style must NOT invalidate approved Cast & Sets
        r_aud = client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={"target": "audio", "prompt": "Warm cello and gentle rain", "narrator_voice": "Charon"},
        )
        assert r_aud.status_code == 200
        _wait_for(lambda: client.get(f"/api/projects/{pid}").json()["style_config"]["audio"]["media_id"])
        assert all(
            a["approved"] == 1 for a in db_module.db.list_assets(pid) if a["kind"] != "style_key"
        )

        # Changing Visual Style (prompt generation) MUST mark approved Cast & Sets for restyle
        r_vis2 = client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={"target": "visual", "prompt": "Crisp Japanese woodblock print in indigo and vermilion"},
        )
        assert r_vis2.status_code == 200
        _wait_for(
            lambda: (
                client.get(f"/api/projects/{pid}").json()["style_config"]["visual"]["prompt"].startswith("Crisp Japanese")
            )
        )
        after_vis_change = [a for a in db_module.db.list_assets(pid) if a["kind"] != "style_key"]
        assert all(a["approved"] == 0 and a["qa_status"] == "pending" for a in after_vis_change)

        # Re-approve all cast assets, then verify generate-all with force=True regenerates ALL of them
        for a in after_vis_change:
            db_module.db.update_asset(a["id"], approved=1, qa_status="pass")
        versions_before = {a["id"]: a["version"] for a in after_vis_change}

        r_force = client.post(
            f"/api/projects/{pid}/assets/generate-all",
            headers=headers,
            json={"force": True},
        )
        assert r_force.status_code == 200
        assert r_force.json()["job"] is not None

        _wait_for(
            lambda: all(
                a["version"] > versions_before[a["id"]]
                for a in db_module.db.list_assets(pid)
                if a["kind"] != "style_key"
            )
        )

        # Verify asset recategorization (e.g. moving a prop to location) works & protects style_key
        prop_asset = next((a for a in after_vis_change if a["kind"] == "prop"), char_asset)
        r_recat = client.post(
            f"/api/projects/{pid}/assets/{prop_asset['id']}/update",
            headers=headers,
            json={"kind": "location"},
        )
        assert r_recat.status_code == 200
        assert r_recat.json()["asset"]["kind"] == "location"

        style_key = next(a for a in db_module.db.list_assets(pid) if a["kind"] == "style_key")
        r_sk = client.post(
            f"/api/projects/{pid}/assets/{style_key['id']}/update",
            headers=headers,
            json={"kind": "location"},
        )
        assert r_sk.status_code == 200
        assert r_sk.json()["asset"]["kind"] == "style_key"


def test_concurrent_music_and_temporal_generation_never_clobbers(isolated_studio, monkeypatch):
    """Regression test: concurrent Music generation finishing after Motion generation must NEVER wipe temporal.media_id."""
    import threading
    import app.services.style_studio as style_mod

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "Orbital station suspense above a pale forgotten world.",
                "skip_intake_questions": True,
                "target_duration_sec": 30,
            },
        ).json()["project"]
        pid = proj["id"]

        music_started = threading.Event()
        temporal_finished = threading.Event()
        orig_render_music = style_mod.render_mock_music_wav

        def _slow_music(prompt: str, duration_sec: float = 30.0):
            # Signal that music has ALREADY read initial style_config (before temporal finished)
            music_started.set()
            assert temporal_finished.wait(timeout=10), "Temporal generation did not finish in time"
            return orig_render_music(prompt, duration_sec=duration_sec)

        monkeypatch.setattr(style_mod, "render_mock_music_wav", _slow_music)

        music_res_box: dict = {}
        temporal_res_box: dict = {}
        errors: list[Exception] = []

        def _run_music():
            try:
                music_res_box["res"] = style_mod.generate_music_style_from_prompt(
                    pid,
                    "Tense dark sci-fi synth pulse with brooding cello, 82 BPM",
                    instrumental=True,
                )
            except Exception as exc:
                errors.append(exc)

        def _run_temporal():
            try:
                assert music_started.wait(timeout=10), "Music generation did not start in time"
                temporal_res_box["res"] = style_mod.generate_temporal_style_from_prompt(
                    pid,
                    "Slow stately 35mm orbital push-in, steady locked cadence",
                    duration_sec=4,
                )
            except Exception as exc:
                errors.append(exc)
            finally:
                temporal_finished.set()

        t_music = threading.Thread(target=_run_music)
        t_temp = threading.Thread(target=_run_temporal)
        t_music.start()
        t_temp.start()
        t_music.join(timeout=15)
        t_temp.join(timeout=15)

        assert not errors, f"Unexpected thread errors: {errors}"
        temporal_mid = temporal_res_box["res"]["style_config"]["temporal"]["media_id"]
        music_mid = music_res_box["res"]["style_config"]["music"]["media_id"]
        assert temporal_mid, "Temporal video should have been created"
        assert music_mid, "Music track should have been created"

        # Re-read persisted project from DB after BOTH finished: NEITHER pillar may be wiped!
        final_proj = db_module.db.get_project(pid)
        final_cfg = style_mod.get_normalized_style_config(final_proj)
        assert final_cfg["temporal"]["media_id"] == temporal_mid, (
            "Music completion clobbered the Motion video media_id!"
        )
        assert final_cfg["temporal"]["media_kind"] == "video"
        assert final_cfg["music"]["media_id"] == music_mid, (
            "Music media_id missing after concurrent generation!"
        )


def test_approve_restyle_assets_on_continue_and_subset_approval(isolated_studio: Path):
    """Verify assets marked for restyle can be kept without regenerating and Continue marks Step 3 done."""
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "Deep-sea technicians repair a glowing fiber optic cable on the ocean floor.",
                "skip_intake_questions": True,
                "target_duration_sec": 30,
            },
        ).json()["project"]
        pid = proj["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        # Create a second project to verify cross-project asset_id isolation
        other_proj = client.post(
            "/api/projects",
            headers=headers,
            json={"premise": "A clockmaker builds an astrolabe.", "skip_intake_questions": True},
        ).json()["project"]
        assert (
            client.post(f"/api/projects/{other_proj['id']}/blueprint", headers=headers, json={"answers": {}}).status_code
            == 200
        )
        other_ws = client.get(f"/api/projects/{other_proj['id']}").json()
        other_asset_id = next(a["id"] for a in other_ws["assets"] if a["kind"] != "style_key")

        # Generate all initial cast & sets assets in mock mode
        r_gen = client.post(f"/api/projects/{pid}/assets/generate-all", headers=headers, json={})
        assert r_gen.status_code == 200
        batch_job_id = r_gen.json()["job"]["id"]
        _wait_for(
            lambda: (
                next((j for j in db_module.db.list_jobs(pid) if j["id"] == batch_job_id), {}).get("status")
                == "completed"
            )
        )
        assert all(
            bool(a.get("media_id"))
            for a in db_module.db.list_assets(pid)
            if a["kind"] != "style_key"
        )

        # In mock mode, prop v1 intentionally fails Vision QA — verify approve-all can approve QA-flagged assets as-is
        r_keep_qa = client.post(
            f"/api/projects/{pid}/assets/approve",
            headers=headers,
            json={"advance_to_scenes": False},
        )
        assert r_keep_qa.status_code == 200
        assert all(
            a["approved"] is True and a["qa_status"] == "pass"
            for a in db_module.db.list_assets(pid)
            if a["kind"] != "style_key"
        )

        # Add one ungenerated prop (no media_id) to ensure approve-all never approves empty assets
        ungenerated = client.post(
            f"/api/projects/{pid}/assets",
            headers=headers,
            json={
                "kind": "prop",
                "name": "Spare Optical Splice Kit",
                "description": "Compact waterproof splice case.",
                "visual_prompt": "Compact waterproof fiber optic splice case on dark slate.",
            },
        ).json()["asset"]

        # Changing Step 2 Visual Style prompt marks all generated Cast & Sets for restyle
        r_vis = client.post(
            f"/api/projects/{pid}/styles/update",
            headers=headers,
            json={"visual_prompt": "Bioluminescent deep-sea cyan rim light on matte basalt", "lock_styles": True},
        )
        assert r_vis.status_code == 200

        ws_restyle = client.get(f"/api/projects/{pid}").json()
        style_key_id = next(a["id"] for a in ws_restyle["assets"] if a["kind"] == "style_key")
        generated_assets = [
            a for a in ws_restyle["assets"] if a["kind"] != "style_key" and a["id"] != ungenerated["id"]
        ]
        assert len(generated_assets) >= 2
        assert all(not a["approved"] and a["qa_status"] == "pending" for a in generated_assets)
        char_assets = [a for a in generated_assets if a["kind"] == "character"]
        for ch in char_assets:
            assert ch["character_profile"]["full_body_qa_status"] == "pending"

        # Security checks: missing CSRF -> 403; style_key -> 404; cross-project asset_id -> 404
        assert client.post(f"/api/projects/{pid}/assets/approve", json={}).status_code == 403
        assert (
            client.post(
                f"/api/projects/{pid}/assets/approve",
                headers=headers,
                json={"asset_ids": [style_key_id]},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/projects/{pid}/assets/approve",
                headers=headers,
                json={"asset_ids": [other_asset_id]},
            ).status_code
            == 404
        )

        # Subset approval (e.g. keeping a single card or grouped views) approves only the requested asset
        first_id = generated_assets[0]["id"]
        r_one = client.post(
            f"/api/projects/{pid}/assets/approve",
            headers=headers,
            json={"asset_ids": [first_id], "advance_to_scenes": False},
        )
        assert r_one.status_code == 200
        one_data = r_one.json()
        assert one_data["approved_count"] == 1
        assert one_data["approved_ids"] == [first_id]
        assert "owner_email" not in one_data["project"]
        assert db_module.db.get_asset(first_id)["approved"] is True
        assert db_module.db.get_asset(first_id)["qa_status"] == "pass"
        assert db_module.db.get_asset(generated_assets[1]["id"])["approved"] is False

        # Clicking Continue -> approves all remaining generated assets and advances status to "scenes"
        db_module.db.update_project_fields(pid, status="assets")
        r_cont = client.post(
            f"/api/projects/{pid}/assets/approve",
            headers=headers,
            json={"advance_to_scenes": True},
        )
        assert r_cont.status_code == 200
        cont_data = r_cont.json()
        assert cont_data["approved_count"] == len(generated_assets) - 1
        assert cont_data["project"]["status"] == "scenes"
        assert "owner_email" not in cont_data["project"]

        ws_after = client.get(f"/api/projects/{pid}").json()
        by_id = {a["id"]: a for a in ws_after["assets"]}
        for a in generated_assets:
            assert by_id[a["id"]]["approved"] is True
            assert by_id[a["id"]]["qa_status"] == "pass"
            if a["kind"] == "character":
                assert by_id[a["id"]]["character_profile"]["full_body_qa_status"] == "pass"
        # Ungenerated asset must NOT be falsely approved
        assert by_id[ungenerated["id"]]["approved"] is False
        assert by_id[ungenerated["id"]]["qa_status"] == "pending"

        # Calling Continue -> when film is already assembled must NOT downgrade status back to "scenes"
        db_module.db.update_project_fields(pid, status="assembled")
        r_asm = client.post(
            f"/api/projects/{pid}/assets/approve",
            headers=headers,
            json={"advance_to_scenes": True},
        )
        assert r_asm.status_code == 200
        assert r_asm.json()["approved_count"] == 0
        assert r_asm.json()["project"]["status"] == "assembled"


