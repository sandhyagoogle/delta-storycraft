"""End-to-end 5-stage StoryFlow Studio pipeline test in zero-spend Mock Mode."""

from __future__ import annotations

import io
import time
from pathlib import Path

import av
import pytest
from fastapi.testclient import TestClient

from app import config, db as db_module
from app.main import app


@pytest.fixture
def isolated_studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GCS_BUCKET_NAME", raising=False)

    test_db = tmp_path / "test_storycraft.db"
    test_media = tmp_path / "media"
    test_media.mkdir()

    monkeypatch.setattr(db_module.db, "db_path", test_db)
    monkeypatch.setattr(config, "MEDIA_DIR", test_media)
    import app.security as sec_mod
    import app.services.storage as storage_mod
    monkeypatch.setattr(sec_mod, "MEDIA_DIR", test_media)
    monkeypatch.setattr(storage_mod, "MEDIA_DIR", test_media)
    monkeypatch.setattr(storage_mod, "get_media_storage", lambda: storage_mod.LocalMediaStorage(root=test_media))

    db_module.db.init()
    return tmp_path


def _wait_for_condition(fn, timeout_sec: float = 20.0):
    deadline = time.time() + timeout_sec
    last = None
    while time.time() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(0.15)
    raise AssertionError(f"Timed out waiting for async studio job. Last value: {last}")


def test_full_five_stage_montgolfier_workflow(isolated_studio: Path):
    with TestClient(app) as client:
        # Authenticate local session
        sess = client.get("/api/auth/session").json()
        assert sess["mock_mode"] is True
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # Stage 1: Create project & get adaptive intake questions
        r_create = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "How the Montgolfier brothers in 1782 France invented the first hot air balloon and flew animals at Versailles.",
                "audience": "All ages",
                "target_duration_sec": 45,
                "aspect_ratio": "16:9",
                "resolution": "720p",
                "pacing_template": "historical_mini_doc",
                "narrator_voice": "Charon",
            },
        )
        assert r_create.status_code == 200
        project = r_create.json()["project"]
        pid = project["id"]
        assert len(project["intake_questions"]) == 3

        # Stage 1B: Generate full editable Blueprint
        r_bp = client.post(
            f"/api/projects/{pid}/blueprint",
            headers=headers,
            json={
                "answers": {
                    "visual_style": "Handcrafted wool felt stop-motion miniature diorama",
                    "color_palette": "Warm candlelit parchment and royal blue",
                    "narrator_tone": "Warm unhurried documentary storyteller",
                }
            },
        )
        assert r_bp.status_code == 200
        bp = r_bp.json()
        assets = bp["assets"]
        scenes = bp["scenes"]
        assert len(scenes) >= 3
        style_key = next(a for a in assets if a["kind"] == "style_key")
        prop_asset = next(a for a in assets if a["kind"] == "prop")

        # Stage 2: Generate & Lock Master Style Key
        r_sk = client.post(f"/api/projects/{pid}/assets/{style_key['id']}/generate", headers=headers, json={})
        assert r_sk.status_code == 200

        def _sk_ready():
            ws = client.get(f"/api/projects/{pid}").json()
            sk = next(a for a in ws["assets"] if a["id"] == style_key["id"])
            return sk if sk["media_id"] else None

        sk_done = _wait_for_condition(_sk_ready)
        r_img = client.get(f"/api/media/{sk_done['media_id']}")
        assert r_img.status_code == 200
        assert r_img.content.startswith(b"\x89PNG\r\n\x1a\n")

        r_lock = client.post(
            f"/api/projects/{pid}/assets/{style_key['id']}/update",
            headers=headers,
            json={"approved": True},
        )
        assert r_lock.status_code == 200

        # Stage 3: Generate Hero Prop v1 -> Automated Vision QA catches stray passengers!
        r_prop1 = client.post(f"/api/projects/{pid}/assets/{prop_asset['id']}/generate", headers=headers, json={})
        assert r_prop1.status_code == 200

        def _prop_v1_ready():
            ws = client.get(f"/api/projects/{pid}").json()
            p = next(a for a in ws["assets"] if a["id"] == prop_asset["id"])
            return p if p["version"] == 1 and p["qa_status"] != "pending" else None

        p1 = _wait_for_condition(_prop_v1_ready)
        assert p1["qa_status"] == "fail"
        assert p1["qa_report"]["suggested_prompt_patch"]

        # 1-Click Auto-Patch & Regenerate -> Vision QA now passes!
        r_prop2 = client.post(
            f"/api/projects/{pid}/assets/{prop_asset['id']}/generate",
            headers=headers,
            json={"use_qa_patch": True},
        )
        assert r_prop2.status_code == 200

        def _prop_v2_ready():
            ws = client.get(f"/api/projects/{pid}").json()
            p = next(a for a in ws["assets"] if a["id"] == prop_asset["id"])
            return p if p["version"] == 2 and p["qa_status"] == "pass" else None

        p2 = _wait_for_condition(_prop_v2_ready)
        assert p2["approved"] is True

        # Stage 4: Audio-first TTS + Render first 2 scenes (shortened to 3s for fast test)
        target_scenes = scenes[:2]
        for sc in target_scenes:
            r_tts = client.post(f"/api/projects/{pid}/scenes/{sc['id']}/tts", headers=headers, json={})
            assert r_tts.status_code == 200
            tts_data = r_tts.json()
            assert tts_data["tts_duration_sec"] > 0
            # Override duration to 3s so test MP4 encoding runs super fast
            client.post(
                f"/api/projects/{pid}/scenes/{sc['id']}/update",
                headers=headers,
                json={"duration_sec": 3},
            )
            r_vid = client.post(f"/api/projects/{pid}/scenes/{sc['id']}/generate", headers=headers, json={})
            assert r_vid.status_code == 200

        def _two_scenes_rendered():
            ws = client.get(f"/api/projects/{pid}").json()
            rendered = [s for s in ws["scenes"][:2] if s["video_media_id"]]
            return rendered if len(rendered) == 2 else None

        rendered_scenes = _wait_for_condition(_two_scenes_rendered, timeout_sec=30.0)
        assert len(rendered_scenes) == 2

        # Reject-and-Learn loop: report issue & save global Failure Rule
        rules_before = len(client.get("/api/rules").json()["rules"])
        r_issue = client.post(
            f"/api/projects/{pid}/scenes/{target_scenes[0]['id']}/report-issue",
            headers=headers,
            json={
                "issue_description": "Character stood statically holding the rope instead of pulling it tight.",
                "save_global_rule": True,
                "regenerate_immediately": False,
            },
        )
        assert r_issue.status_code == 200
        assert r_issue.json()["saved_rule"] is not None
        rules_after = len(client.get("/api/rules").json()["rules"])
        assert rules_after == rules_before + 1

        # Stage 5: Assemble final stitched MP4 + SRT
        r_asm = client.post(
            f"/api/projects/{pid}/assemble",
            headers=headers,
            json={"ambient_duck_db": -14.0, "crossfade_sec": 0.25, "include_subtitles": True},
        )
        assert r_asm.status_code == 200

        def _film_ready():
            ws = client.get(f"/api/projects/{pid}").json()
            p = ws["project"]
            return p if p.get("final_video_media_id") else None

        assembled_project = _wait_for_condition(_film_ready, timeout_sec=30.0)
        assert assembled_project["status"] == "assembled"
        assert assembled_project["final_srt_media_id"] is not None

        # Verify downloadable MP4 is a genuine playable H.264/AAC container
        r_mp4 = client.get(f"/api/media/{assembled_project['final_video_media_id']}?download=1")
        assert r_mp4.status_code == 200
        assert "attachment" in r_mp4.headers.get("content-disposition", "")
        with av.open(io.BytesIO(r_mp4.content)) as container:
            assert len(container.streams.video) == 1
            assert len(container.streams.audio) == 1

        # Verify SRT subtitles are valid
        r_srt = client.get(f"/api/media/{assembled_project['final_srt_media_id']}?download=1")
        assert r_srt.status_code == 200
        assert "-->" in r_srt.text


def test_visual_and_temporal_styles_setup_flows(isolated_studio: Path):
    from PIL import Image
    from app.services.assembler import render_mock_temporal_style_mp4

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # Create project & blueprint
        pid = client.post(
            "/api/projects",
            headers=headers,
            json={"premise": "A tiny paper boat sails across a rain-slick cobblestone city street at night."},
        ).json()["project"]["id"]
        client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}})

        # 1. Generate & regenerate Visual Style with prompts until satisfied (v1 -> v2)
        assert client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={"target": "visual", "prompt": "Warm watercolor ink storybook with rainy lantern glow"},
        ).status_code == 200

        def _vis_v1():
            ws = client.get(f"/api/projects/{pid}").json()
            v = ws["style_config"]["visual"]
            return v if v["version"] == 1 and v["media_id"] else None

        v1 = _wait_for_condition(_vis_v1)
        assert v1["source_type"] == "prompt"
        assert v1["media_kind"] == "image"

        assert client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={"target": "visual", "prompt": "Deep indigo gouache with warm amber reflections"},
        ).status_code == 200

        def _vis_v2():
            ws = client.get(f"/api/projects/{pid}").json()
            v = ws["style_config"]["visual"]
            return v if v["version"] == 2 and v["media_id"] != v1["media_id"] else None

        v2 = _wait_for_condition(_vis_v2)
        assert "indigo gouache" in v2["prompt"]

        # 2. Generate & regenerate Temporal Style preview video with prompts (v1 -> v2)
        assert client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={"target": "temporal", "prompt": "Tactile 12fps stop-motion cadence", "duration_sec": 3},
        ).status_code == 200

        def _tmp_v1():
            ws = client.get(f"/api/projects/{pid}").json()
            t = ws["style_config"]["temporal"]
            return t if t["version"] == 1 and t["media_id"] else None

        t1 = _wait_for_condition(_tmp_v1)
        assert t1["media_kind"] == "video"
        r_tmp_vid = client.get(f"/api/media/{t1['media_id']}")
        assert r_tmp_vid.status_code == 200
        with av.open(io.BytesIO(r_tmp_vid.content)) as c:
            assert len(c.streams.video) == 1

        # 3. Upload Image for Visual Style (allowed), reject Image for Temporal Style (400)
        png_buf = io.BytesIO()
        Image.new("RGB", (128, 72), (30, 60, 95)).save(png_buf, format="PNG")
        png_bytes = png_buf.getvalue()

        r_img_vis = client.post(
            f"/api/projects/{pid}/styles/upload?target=visual",
            headers=headers,
            files={"file": ("look.png", png_bytes, "image/png")},
        )
        assert r_img_vis.status_code == 200
        assert r_img_vis.json()["style_config"]["visual"]["source_type"] == "image"

        r_img_tmp = client.post(
            f"/api/projects/{pid}/styles/upload?target=temporal",
            headers=headers,
            files={"file": ("bad_for_temporal.png", png_bytes, "image/png")},
        )
        assert r_img_tmp.status_code == 400

        # 4. Upload single shared Reference Video for BOTH Visual & Temporal Style
        sample_mp4, _, _ = render_mock_temporal_style_mp4("Smooth lateral pan glide", duration_sec=3)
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

        # 5. Lock styles & verify scenes compile with both visual & temporal bindings
        r_lock = client.post(
            f"/api/projects/{pid}/styles/update",
            headers=headers,
            json={
                "visual_prompt": "Rainy lantern gouache diorama",
                "temporal_prompt": "Smooth lateral pan glide with gentle breath",
                "lock_styles": True,
            },
        )
        assert r_lock.status_code == 200
        ws_after = client.get(f"/api/projects/{pid}").json()
        assert ws_after["style_config"]["locked"] is True
        assert ws_after["project"]["status"] == "assets"
        assert "Video reference binding" in ws_after["scenes"][0]["compiled_prompt"]
        assert "Temporal style (motion, camera & pacing)" in ws_after["scenes"][0]["compiled_prompt"]
