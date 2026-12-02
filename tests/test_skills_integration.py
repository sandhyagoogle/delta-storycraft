"""Tests for Gemini-adapted runtime skills (17 core + 10 playbooks), Step 2 Style Analyzer & Suggestions, Step 4 Clip QA, and Step 5 Continuity."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import config, db as db_module
from app.main import app
from app.services.assembler import render_mock_temporal_style_mp4
from app.services.asset_foundry import build_style_conditioned_asset_prompt
from app.services.prompt_compiler import compile_scene_prompt
from app.services.skill_registry import (
    CORE_SKILLS,
    PLAYBOOK_SKILLS,
    get_core_skill_text,
    get_planner_skill_context,
    get_playbook_skill_text,
    get_style_suggestion_skill_context,
    list_active_skills,
)


@pytest.fixture
def isolated_skills_studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GCS_BUCKET_NAME", raising=False)

    test_db = tmp_path / "test_skills.db"
    test_media = tmp_path / "media"
    test_media.mkdir()

    monkeypatch.setattr(db_module.db, "db_path", test_db)
    monkeypatch.setattr(config, "MEDIA_DIR", test_media)
    import app.routers.media as media_router
    import app.security as sec_mod
    import app.services.asset_foundry as af_mod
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


def _sample_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (128, 72), (62, 110, 148)).save(buf, format="PNG")
    return buf.getvalue()


def test_all_gemini_adapted_skills_and_playbooks_loaded():
    summary = list_active_skills()
    assert len(summary["core"]) == len(CORE_SKILLS) == 17
    assert len(summary["playbooks"]) == len(PLAYBOOK_SKILLS) == 10
    assert all(s["loaded"] and s["description"] and s["models"] and s["source"] for s in summary["core"])
    assert all(p["loaded"] and p["description"] and p["models"] and p["source"] for p in summary["playbooks"])
    assert all(s["file"].startswith("skills/core/") and s["file"].endswith(".md") for s in summary["core"])
    assert all(p["file"].startswith("skills/playbooks/") and p["file"].endswith(".md") for p in summary["playbooks"])

    for sid in CORE_SKILLS:
        txt = get_core_skill_text(sid)
        assert len(txt) > 200
        assert not txt.startswith("---")  # frontmatter stripped cleanly from prompt body
        assert "## When to Use" in txt
        assert "<<<image_1>>>" not in txt
        if sid != "omni-cinematic-direction":
            assert "@image1" not in txt.lower()
        assert "bible" not in txt.lower(), f"Disallowed term found in core skill {sid}"

    for pid in PLAYBOOK_SKILLS:
        txt = get_playbook_skill_text(pid)
        assert len(txt) > 200
        assert not txt.startswith("---")
        assert "## When to Use" in txt
        assert "No spoken dialogue. No voiceover narration." in txt
        assert "@image1" not in txt.lower()
        assert "bible" not in txt.lower(), f"Disallowed term found in playbook {pid}"

    planner_ctx = get_planner_skill_context("vox_collage_doc")
    assert "AI Actor" in planner_ctx
    assert "Camera Safety Rule" in planner_ctx
    assert "Vox Paper-Collage" in planner_ctx
    assert "Two-Character Blocking" in planner_ctx
    assert "Rigid World-Lock" in planner_ctx
    assert "Story-Matched Visual & Temporal Style" in planner_ctx
    assert "Story-Matched Narrator & Character Voice Casting" in planner_ctx
    assert "Character Acting & Physicality Direction" in planner_ctx
    assert "Character Dialogue Voice References & Off-Screen Narration Overlay" in planner_ctx

    style_ctx = get_style_suggestion_skill_context("craft_storybook")
    assert "Story-Matched Visual & Temporal Style" in style_ctx
    assert "Story-Matched Narrator & Character Voice Casting" in style_ctx
    assert "Craft Storybook" in style_ctx

    anime_ctx = get_planner_skill_context("anime_character_action")
    assert "Complex Motion" in anime_ctx
    assert "Anime Character Action" in anime_ctx

    promo_ctx = get_planner_skill_context("app_promo_remix")
    assert "Music" in promo_ctx
    assert "App, UI & Kinetic Promo Remix" in promo_ctx


def test_asset_foundry_applies_nano_banana_location_and_prop_skill_directives():
    project = {
        "style_config": {
            "visual": {
                "source_type": "image",
                "media_id": "m-1",
                "analysis": {"style_summary": "Extracted Visual DNA: thick oil brushwork in muted earthy tones."},
            }
        }
    }
    loc_prompt = build_style_conditioned_asset_prompt(
        project,
        {"kind": "location", "name": "Harbor Pier"},
        "Rainy wooden pier overlooking lanterns",
        has_style_reference_image=True,
    )
    assert "edge-to-edge" in loc_prompt
    assert "NEVER render a tabletop diorama" in loc_prompt
    assert "Extracted Visual DNA: thick oil brushwork" in loc_prompt

    prop_prompt = build_style_conditioned_asset_prompt(
        project,
        {"kind": "prop", "name": "Wool Cloak"},
        "Folded dark slate wool cloak",
        has_style_reference_image=True,
    )
    assert "completely empty and unoccupied" in prop_prompt
    assert "invisible wearers" in prop_prompt


def test_end_to_end_playbook_reference_analyzer_clip_qa_and_continuity(isolated_skills_studio: Path):
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert len(health["skills"]["core"]) == 17
        assert len(health["skills"]["playbooks"]) == 10

        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        tpl_ids = {t["id"] for t in sess["pacing_templates"]}
        assert {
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
        }.issubset(tpl_ids)

        # Verify creating a project with one of the newly converted playbooks succeeds cleanly
        r_new_pb = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "How GPS satellites rely on Einstein's relativity to keep maps accurate.",
                "pacing_template": "faceless_2d_explainer",
                "skip_intake_questions": True,
            },
        )
        assert r_new_pb.status_code == 200
        new_pb_pid = r_new_pb.json()["project"]["id"]
        assert client.post(f"/api/projects/{new_pb_pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200
        new_pb_ws = client.get(f"/api/projects/{new_pb_pid}").json()
        assert "Faceless 2D explainer motion" in new_pb_ws["scenes"][0]["compiled_prompt"]

        # Create project using a new skill-backed playbook (vox_collage_doc)
        project = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "Why volcanoes explode from trapped gas pressure rather than heat alone.",
                "pacing_template": "vox_collage_doc",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = project["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws = client.get(f"/api/projects/{pid}").json()
        assert "Vox paper-collage motion" in ws["scenes"][0]["compiled_prompt"]

        # Upload Visual Style image -> auto-analyzes Visual Style DNA
        r_img = client.post(
            f"/api/projects/{pid}/styles/upload?target=visual",
            headers=headers,
            files={"file": ("ref_style.png", _sample_png(), "image/png")},
        )
        assert r_img.status_code == 200
        vis_cfg = r_img.json()["style_config"]["visual"]
        assert vis_cfg["analysis"] and "Extracted Visual DNA" in vis_cfg["analysis"]["style_summary"]

        # Upload Temporal Style video -> auto-analyzes Temporal Motion DNA
        mp4_bytes, _, _ = render_mock_temporal_style_mp4("Slow dolly push-in", duration_sec=3, version=1)
        r_vid = client.post(
            f"/api/projects/{pid}/styles/upload?target=temporal",
            headers=headers,
            files={"file": ("ref_motion.mp4", mp4_bytes, "video/mp4")},
        )
        assert r_vid.status_code == 200
        tmp_cfg = r_vid.json()["style_config"]["temporal"]
        assert tmp_cfg["analysis"] and "Extracted Temporal DNA" in tmp_cfg["analysis"]["motion_summary"]

        ws_after_up = client.get(f"/api/projects/{pid}").json()
        assert "Extracted visual style DNA:" in ws_after_up["scenes"][0]["compiled_prompt"]
        assert "Extracted temporal motion DNA:" in ws_after_up["scenes"][0]["compiled_prompt"]

        # Render Scenes 1 & 2, verify continuity end frame captured, run Clip QA on Scene 1, check Scene 2 handoff
        s1, s2 = ws_after_up["scenes"][0], ws_after_up["scenes"][1]
        assert client.post(f"/api/projects/{pid}/scenes/{s1['id']}/generate", headers=headers, json={}).status_code == 200
        s1_rendered = _wait_for(
            lambda: next(
                (s for s in client.get(f"/api/projects/{pid}").json()["scenes"] if s["id"] == s1["id"] and s["video_media_id"]),
                None,
            )
        )
        assert s1_rendered["continuity_frame_media_id"] is not None

        r_qa = client.post(f"/api/projects/{pid}/scenes/{s1['id']}/qa", headers=headers, json={})
        assert r_qa.status_code == 200
        qa_rep = r_qa.json()["qa_report"]
        assert qa_rep["status"] == "pass"
        assert qa_rep["identity_status"] == "pass"
        assert qa_rep["observed_end_state"]

        # Scene 2's compiled prompt must now carry Scene 1's observed continuity handoff!
        ws_after_qa = client.get(f"/api/projects/{pid}").json()
        s2_updated = next(s for s in ws_after_qa["scenes"] if s["id"] == s2["id"])
        assert "Continuity handoff from Scene 1:" in s2_updated["compiled_prompt"]

        # Render Scene 2 and run Step 5 Cross-Scene Continuity Audit
        assert client.post(f"/api/projects/{pid}/scenes/{s2['id']}/generate", headers=headers, json={}).status_code == 200
        _wait_for(
            lambda: next(
                (s for s in client.get(f"/api/projects/{pid}").json()["scenes"] if s["id"] == s2["id"] and s["video_media_id"]),
                None,
            )
        )

        # Verify CSRF enforcement on continuity-audit
        assert client.post(f"/api/projects/{pid}/continuity-audit", json={}).status_code == 403

        r_cont = client.post(f"/api/projects/{pid}/continuity-audit", headers=headers, json={})
        assert r_cont.status_code == 200
        cont_rep = r_cont.json()["continuity_report"]
        assert cont_rep["overall_status"] == "pass"
        assert len(cont_rep["junctions"]) == 1
        assert cont_rep["junctions"][0]["from_scene"] == 1
        assert cont_rep["junctions"][0]["to_scene"] == 2


def test_single_perspective_skill_rules_and_prompt_guard():
    """Skill files, seed rules, and Stage 3 compiler must enforce 1-image = 1-perspective."""
    from app.seed_rules import DEFAULT_FAILURE_RULES
    from app.services.asset_foundry import build_style_conditioned_asset_prompt
    from app.services.skill_registry import get_asset_kind_directive, get_core_skill_text

    nb_skill = get_core_skill_text("nano-banana-assets")
    qa_skill = get_core_skill_text("video-qa-continuity")
    assert "One Perspective Per Reference Image" in nb_skill
    assert "split it into two separate single-view assets" in nb_skill
    assert "Single Perspective & Framing" in qa_skill
    assert any("1-image = 1-perspective" in r["rule_instruction"] for r in DEFAULT_FAILURE_RULES)

    for kind in ("character", "prop", "location"):
        directive = get_asset_kind_directive(kind)
        assert "ONE single" in directive
        assert "split-screen" in directive.lower()

    compiled = build_style_conditioned_asset_prompt(
        {"style_config": {"visual": {"source_type": "prompt", "prompt": "Warm painterly storybook"}}},
        {"kind": "prop", "name": "Commercial Jetliner (Exterior)"},
        "Sleek white-and-teal twin-engine passenger airplane.",
        has_style_reference_image=True,
    )
    assert "STRICT SINGLE PERSPECTIVE" in compiled
    assert "cutaway" in compiled.lower()


def test_planner_auto_splits_dual_perspective_assets():
    """Planner safety-net splits dual exterior+interior assets (like Commercial Jetliner) into 2 single-view assets."""
    from app.services.planner import asset_demands_dual_perspectives, split_dual_perspective_blueprint_assets

    assert asset_demands_dual_perspectives(
        "Commercial Jetliner",
        "Sleek white-and-teal twin-engine passenger airplane with rounded oval cabin windows and blue fabric passenger seats.",
        "White-and-teal passenger jetliner showing exterior wings and interior cabin seating.",
    )
    # Normal single-view assets and already-scoped names must NOT be split
    assert not asset_demands_dual_perspectives(
        "Montgolfier Hot Air Balloon",
        "Striped taffeta hot air balloon with wicker basket, completely empty with zero passengers.",
        "Isolated balloon prop, zero cutaway, zero people.",
    )
    assert not asset_demands_dual_perspectives(
        "Commercial Jetliner (Exterior)",
        "Sleek white-and-teal twin-engine passenger airplane with rounded oval cabin windows.",
        "Single exterior view.",
    )

    bp = {
        "characters": [{"name": "Leo", "description": "Four-year-old boy.", "visual_prompt": "Single portrait."}],
        "props": [
            {
                "name": "Commercial Jetliner",
                "description": "Sleek white-and-teal twin-engine passenger airplane with rounded oval cabin windows and blue fabric passenger seats.",
                "visual_prompt": "Twin-engine passenger airplane with oval cabin windows and blue fabric passenger seats.",
            }
        ],
        "locations": [{"name": "Sunny Meadow", "description": "Green grassy meadow.", "visual_prompt": "Empty meadow."}],
        "scenes": [
            {
                "title": "Taking Off",
                "beat_summary": "The airplane lifts off the runway into bright clouds.",
                "action_prompt": "SEQUENCE: Single take. Shot 1 [0-5s]: Airplane accelerates on runway and soars into sky.",
                "asset_names": ["Commercial Jetliner"],
            },
            {
                "title": "Window Seat Wonder",
                "beat_summary": "Leo buckles into his blue fabric seat inside the cabin.",
                "action_prompt": "SEQUENCE: Single take. Shot 1 [0-5s]: Inside the passenger cabin, Leo looks out the oval window.",
                "asset_names": ["Leo", "Commercial Jetliner"],
            },
        ],
    }

    split_bp = split_dual_perspective_blueprint_assets(bp)
    prop_names = [p["name"] for p in split_bp["props"]]
    loc_names = [l["name"] for l in split_bp["locations"]]
    assert "Commercial Jetliner (Exterior)" in prop_names
    assert "Commercial Jetliner (Interior)" in loc_names
    assert "Commercial Jetliner" not in prop_names

    # Exterior scene gets Exterior; Cabin interior scene gets Interior
    assert split_bp["scenes"][0]["asset_names"] == ["Commercial Jetliner (Exterior)"]
    assert split_bp["scenes"][1]["asset_names"] == ["Leo", "Commercial Jetliner (Interior)"]


def test_split_asset_views_endpoint_creates_two_single_view_images(isolated_skills_studio: Path):
    """POST /assets/{id}/split-views splits an asset into 2 separate single-view assets and generates both."""
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        project = client.post(
            "/api/projects",
            headers=headers,
            json={"premise": "A young boy flies on his first jetliner.", "skip_intake_questions": True},
        ).json()["project"]
        pid = project["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws = client.get(f"/api/projects/{pid}").json()
        target_prop = next(a for a in ws["assets"] if a["kind"] == "prop")
        before_count = len(ws["assets"])

        # CSRF check
        assert client.post(f"/api/projects/{pid}/assets/{target_prop['id']}/split-views", json={}).status_code == 403

        r_split = client.post(
            f"/api/projects/{pid}/assets/{target_prop['id']}/split-views",
            headers=headers,
            json={},
        )
        assert r_split.status_code == 200
        body = r_split.json()
        p_asset = body["primary_asset"]
        s_asset = body["secondary_asset"]
        assert "(Exterior)" in p_asset["name"]
        assert "(Interior)" in s_asset["name"]
        assert s_asset["kind"] == "location"
        assert body["job"]["job_type"] == "asset_split_generate"

        # Wait for both split images to finish generating
        def _both_rendered():
            cur = client.get(f"/api/projects/{pid}").json()
            by_id = {a["id"]: a for a in cur["assets"]}
            if by_id.get(p_asset["id"], {}).get("media_id") and by_id.get(s_asset["id"], {}).get("media_id"):
                return cur
            return None

        ws_after = _wait_for(_both_rendered)
        assert len(ws_after["assets"]) == before_count + 1


def test_narrator_voice_style_excluded_from_omni_and_revoice_invalidates_stale_final_cut(isolated_skills_studio: Path):
    """Narrator delivery style must never leak into Omni SOUND prompts, and re-voicing must invalidate stale Final Cut."""
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        project = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "A young explorer searches a misty island for a golden singing frog.",
                "narrator_style": "Warm, whimsical classic fairytale storyteller with gentle wonder and rhythmic cadence.",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = project["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws = client.get(f"/api/projects/{pid}").json()
        s1 = ws["scenes"][0]
        music_line = next(
            (ln for ln in s1["compiled_prompt"].splitlines() if "Overall audio & music style:" in ln),
            "",
        ).lower()
        assert "fairytale storyteller" not in music_line
        assert "rhythmic cadence" not in music_line
        assert "off-screen narrator voiceover overlay (voice only" in s1["compiled_prompt"].lower()
        assert "rigidly anchored in world space" in s1["compiled_prompt"].lower()
        assert "visible physical cause" in s1["compiled_prompt"].lower()

        # Render Scene 1 and assemble a Final Cut
        assert client.post(f"/api/projects/{pid}/scenes/{s1['id']}/generate", headers=headers, json={}).status_code == 200
        _wait_for(
            lambda: next(
                (s for s in client.get(f"/api/projects/{pid}").json()["scenes"] if s["id"] == s1["id"] and s["video_media_id"]),
                None,
            )
        )
        assert client.post(f"/api/projects/{pid}/assemble", headers=headers, json={}).status_code == 200
        assembled_ws = _wait_for(lambda: client.get(f"/api/projects/{pid}").json() if client.get(f"/api/projects/{pid}").json()["project"].get("final_video_media_id") else None)
        assert assembled_ws["project"]["final_video_media_id"] is not None

        # Re-voicing Scene 1 must immediately invalidate the stale assembled Final Cut
        assert client.post(f"/api/projects/{pid}/scenes/{s1['id']}/tts", headers=headers, json={}).status_code == 200
        ws_after_revoice = client.get(f"/api/projects/{pid}").json()
        assert ws_after_revoice["project"]["final_video_media_id"] is None
        assert ws_after_revoice["project"]["final_srt_media_id"] is None


def test_story_inspired_visual_temporal_and_narrator_voice_casting(isolated_skills_studio: Path):
    """Step 1 blueprint & Step 2 Suggest from Story match Visual, Temporal, Audio, and Narrator Voice to the story."""
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # 1. Popular story: Harry Potter -> Gothic British wizarding visual, sweeping crane temporal, Orus narrator
        hp_proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Midnight at Hogwarts",
                "premise": "Harry Potter discovers an ancient glowing wand hidden behind a candlelit Hogwarts tapestry.",
                "narrator_voice": None,
                "skip_intake_questions": True,
            },
        ).json()["project"]
        hp_id = hp_proj["id"]
        assert client.post(f"/api/projects/{hp_id}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        hp_ws = client.get(f"/api/projects/{hp_id}").json()
        hp_cfg = hp_ws["style_config"]
        assert hp_ws["project"]["narrator_voice"] == "Orus"
        assert hp_cfg["audio"]["voice"] == "Orus"
        assert hp_cfg["audio"]["suggested_voice"] == "Orus"
        assert "gothic" in hp_cfg["visual"]["prompt"].lower() or "wizarding" in hp_cfg["visual"]["prompt"].lower()
        assert "crane" in hp_cfg["temporal"]["prompt"].lower()
        assert "british" in hp_cfg["audio"]["prompt"].lower() or "wonder" in hp_cfg["audio"]["prompt"].lower()
        assert hp_cfg["audio"]["soundscape_hint"]
        assert hp_cfg["visual"]["suggestion_note"]
        assert hp_cfg["temporal"]["suggestion_note"]
        assert hp_cfg["audio"]["suggestion_note"]
        # Non-vocal soundscape reaches Overall audio & music style, while narrator delivery stays strictly in off-screen overlay
        s1_prompt = hp_ws["scenes"][0]["compiled_prompt"].lower()
        hp_music_line = next(
            (ln for ln in hp_ws["scenes"][0]["compiled_prompt"].splitlines() if "Overall audio & music style:" in ln),
            "",
        ).lower()
        assert "celesta" in hp_music_line or "legato strings" in hp_music_line
        assert "conspiratorial" not in hp_music_line
        assert "@narrator orus" in s1_prompt
        assert "never depict a narrator, storyteller host" in s1_prompt

        # 2. Tech explainer script: Google Cloud Workflows -> 2D motion graphics, 2s snap-in temporal, Leda narrator
        gcp_proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Google Cloud Workflows Explainer",
                "premise": "How Google Cloud Workflows orchestrates microservices and API retries using declarative YAML.",
                "narrator_voice": None,
                "skip_intake_questions": True,
            },
        ).json()["project"]
        gcp_id = gcp_proj["id"]
        assert client.post(f"/api/projects/{gcp_id}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        gcp_ws = client.get(f"/api/projects/{gcp_id}").json()
        gcp_cfg = gcp_ws["style_config"]
        assert gcp_ws["project"]["narrator_voice"] == "Leda"
        assert gcp_cfg["audio"]["suggested_voice"] == "Leda"
        assert "2d" in gcp_cfg["visual"]["prompt"].lower() or "vector" in gcp_cfg["visual"]["prompt"].lower()
        assert "snap-in" in gcp_cfg["temporal"]["prompt"].lower()
        assert "explainer" in gcp_cfg["audio"]["prompt"].lower()

        # 3. Explicit user voice choice at Step 1 is preserved while suggested_voice still informs Step 2
        locked_proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Hogwarts Express",
                "premise": "Harry Potter boards the Hogwarts Express with a mysterious spellbook.",
                "narrator_voice": "Puck",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        locked_id = locked_proj["id"]
        assert client.post(f"/api/projects/{locked_id}/blueprint", headers=headers, json={"answers": {}}).status_code == 200
        locked_ws = client.get(f"/api/projects/{locked_id}").json()
        assert locked_ws["project"]["narrator_voice"] == "Puck"
        assert locked_ws["style_config"]["audio"]["voice"] == "Puck"
        assert locked_ws["style_config"]["audio"]["suggested_voice"] == "Orus"

        # 4. Step 2 POST /styles/suggest enforces CSRF and applies story-matched styles + recommended voice
        assert client.post(f"/api/projects/{locked_id}/styles/suggest", json={}).status_code == 403
        r_suggest = client.post(f"/api/projects/{locked_id}/styles/suggest", headers=headers, json={})
        assert r_suggest.status_code == 200
        body = r_suggest.json()
        assert body["project"]["narrator_voice"] == "Orus"
        assert body["style_config"]["audio"]["voice"] == "Orus"
        assert body["style_config"]["audio"]["suggested_voice"] == "Orus"
        assert "wizarding" in body["style_config"]["visual"]["prompt"].lower()
        assert "crane" in body["style_config"]["temporal"]["prompt"].lower()
        assert body["style_config"]["audio"]["soundscape_hint"]


def test_per_card_style_prompt_regeneration_and_steering(isolated_skills_studio: Path):
    """Creators can regenerate Visual, Temporal, or Audio style prompts independently with a fresh angle or custom steering."""
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Midnight at Hogwarts",
                "premise": "Harry Potter discovers a glowing wand hidden behind a candlelit Hogwarts tapestry.",
                "narrator_voice": None,
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = proj["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws0 = client.get(f"/api/projects/{pid}").json()
        cfg0 = ws0["style_config"]
        orig_vis = cfg0["visual"]["prompt"]
        orig_tmp = cfg0["temporal"]["prompt"]
        orig_aud = cfg0["audio"]["prompt"]
        orig_voice = cfg0["audio"]["voice"]

        # 1. Regenerate ONLY Visual with a fresh angle -> changes Visual, preserves Temporal & Audio
        r_vis = client.post(
            f"/api/projects/{pid}/styles/suggest",
            headers=headers,
            json={"target": "visual", "different_angle": True},
        )
        assert r_vis.status_code == 200
        cfg1 = r_vis.json()["style_config"]
        assert cfg1["visual"]["prompt"] != orig_vis
        assert cfg1["temporal"]["prompt"] == orig_tmp
        assert cfg1["audio"]["prompt"] == orig_aud
        assert cfg1["audio"]["voice"] == orig_voice

        # 2. Steer ONLY Visual with custom creator direction
        r_vis_steer = client.post(
            f"/api/projects/{pid}/styles/suggest",
            headers=headers,
            json={
                "target": "visual",
                "feedback": "Studio Ghibli watercolor with glowing twilight lanterns",
                "different_angle": True,
            },
        )
        assert r_vis_steer.status_code == 200
        cfg2 = r_vis_steer.json()["style_config"]
        assert "ghibli watercolor" in cfg2["visual"]["prompt"].lower()
        assert cfg2["temporal"]["prompt"] == orig_tmp
        assert cfg2["audio"]["voice"] == orig_voice

        # 3. Steer ONLY Temporal -> changes Temporal, keeps steered Visual & original Audio intact
        steered_vis = cfg2["visual"]["prompt"]
        r_tmp = client.post(
            f"/api/projects/{pid}/styles/suggest",
            headers=headers,
            json={
                "target": "temporal",
                "feedback": "Slow dreamy Steadicam glides with lingering holds",
                "different_angle": True,
            },
        )
        assert r_tmp.status_code == 200
        cfg3 = r_tmp.json()["style_config"]
        assert "steadicam" in cfg3["temporal"]["prompt"].lower()
        assert cfg3["temporal"]["prompt"] != orig_tmp
        assert cfg3["visual"]["prompt"] == steered_vis
        assert cfg3["audio"]["prompt"] == orig_aud

        # 4. Steer ONLY Audio -> updates voice & delivery, preserves Visual & Temporal, keeps vocal prompt out of Omni SOUND
        steered_tmp = cfg3["temporal"]["prompt"]
        r_aud = client.post(
            f"/api/projects/{pid}/styles/suggest",
            headers=headers,
            json={
                "target": "audio",
                "feedback": "Soft soothing poetic bedtime tone",
                "different_angle": True,
            },
        )
        assert r_aud.status_code == 200
        cfg4 = r_aud.json()["style_config"]
        assert cfg4["audio"]["voice"] == "Aoede"
        assert "bedtime" in cfg4["audio"]["prompt"].lower()
        assert cfg4["visual"]["prompt"] == steered_vis
        assert cfg4["temporal"]["prompt"] == steered_tmp
        ws_after_aud = client.get(f"/api/projects/{pid}").json()
        aud_music_line = next(
            (
                ln
                for ln in ws_after_aud["scenes"][0]["compiled_prompt"].splitlines()
                if "Overall audio & music style:" in ln
            ),
            "",
        ).lower()
        assert "bedtime" not in aud_music_line
        assert "@narrator aoede" in ws_after_aud["scenes"][0]["compiled_prompt"].lower()

        # 5. Invalid target rejected cleanly (422)
        r_bad = client.post(
            f"/api/projects/{pid}/styles/suggest",
            headers=headers,
            json={"target": "invalid_target"},
        )
        assert r_bad.status_code == 422


def test_craft_info_triggers_reference_valid_core_skills_only():
    """Every subtle 'i' provenance trigger in app.js must reference real skill IDs in CORE_SKILLS."""
    import re

    app_js = Path("app/static/js/app.js").read_text(encoding="utf-8")
    craft_js = Path("app/static/js/craft_info.js").read_text(encoding="utf-8")

    skill_blocks = re.findall(r"skillIds:\s*\[([^\]]+)\]", app_js, flags=re.DOTALL)
    referenced = {sid for blk in skill_blocks for sid in re.findall(r'"([a-z0-9-]+)"', blk)}
    assert referenced, "Expected skillIds lists in app.js provenance triggers"
    unknown = referenced - set(CORE_SKILLS.keys())
    assert not unknown, f"Unknown skill IDs in app.js craft info popups: {unknown}"

    info_calls = re.findall(r"\binfoIcon\(", app_js)
    assert len(info_calls) >= 25
    assert ".innerHTML" not in craft_js


def test_temporal_prompt_skills_and_zero_jump_cut_sanitizer(isolated_skills_studio: Path):
    """Temporal prompts must apply full camera/physics skills and strip cut-transition phrasing that triggers jump cuts."""
    from app.services.prompt_compiler import (
        compile_temporal_style_video_prompt,
        sanitize_continuous_temporal_style,
    )
    from app.services.skill_registry import get_style_suggestion_skill_ids

    # 1. Exact user-reported jump-cut prompt must be cleanly sanitized
    buggy_prompt = (
        "Smooth, unhurried cinematic motion with rigid world-lock during gentle camera dollies, "
        "crisp character eye-line pauses, and clean cut transitions."
    )
    cleaned = sanitize_continuous_temporal_style(buggy_prompt)
    assert "cut transition" not in cleaned.lower()
    assert "clean cut" not in cleaned.lower()
    assert "rigid world-lock" in cleaned.lower()
    assert "eye-line pauses" in cleaned.lower()
    assert "continuous" in cleaned.lower()

    compiled = compile_temporal_style_video_prompt(buggy_prompt, duration_sec=4)
    assert "cut transition" not in compiled.lower()
    assert "ZERO jump cuts" in compiled
    assert "rigidly anchored in world space" in compiled

    # 2. Target skill context must inject full filmmaking skills into temporal prompt generation
    tmp_ids = get_style_suggestion_skill_ids("temporal")
    assert set(tmp_ids) == {
        "story-style-inspiration",
        "omni-cinematic-direction",
        "camera-direction",
        "causal-physics-world-lock",
    }
    tmp_ctx = get_style_suggestion_skill_context("craft_storybook", target="temporal")
    assert "Camera Safety Rule" in tmp_ctx
    assert "Rigid World-Lock" in tmp_ctx
    assert "Zero Jump-Cut Rule" in tmp_ctx

    # 3. End-to-end Step 2 suggest returns prompt_meta + jump-cut-free compiled_prompt
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Noir Rain Study",
                "premise": "A rain-soaked detective mystery in a shadowy alley.",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = proj["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200
        r_tmp = client.post(
            f"/api/projects/{pid}/styles/suggest",
            headers=headers,
            json={"target": "temporal", "different_angle": True},
        )
        assert r_tmp.status_code == 200
        tmp_cfg = r_tmp.json()["style_config"]["temporal"]
        assert "cut transition" not in tmp_cfg["prompt"].lower()
        assert "eyeline cut" not in tmp_cfg["prompt"].lower()
        assert tmp_cfg["prompt_meta"]["skills_applied"] == tmp_ids
        assert tmp_cfg["prompt_meta"]["zero_cut_guard"] is True
        assert "ZERO jump cuts" in tmp_cfg["compiled_prompt"]


def test_all_30_voices_and_flow_style_character_persona_generation(isolated_skills_studio: Path):
    """All 30 Gemini TTS voices must be exposed and Flow-style Character Personas must generate 3s video + voice + Step 4 R2V binding."""
    from app.config import ALLOWED_NARRATOR_VOICES, GEMINI_TTS_VOICE_CATALOG
    from app.services.prompt_compiler import compile_scene_prompt

    assert len(ALLOWED_NARRATOR_VOICES) == 30
    assert len(GEMINI_TTS_VOICE_CATALOG) == 30
    for name in ("Achernar", "Achird", "Algenib", "Algieba", "Alnilam", "Callirrhoe", "Sulafat", "Vindemiatrix", "Zubenelgenubi"):
        assert name in ALLOWED_NARRATOR_VOICES

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        assert len(sess["narrator_voices"]) == 30
        assert len(sess["voice_catalog"]) == 30

        # 1. Create a project directly using a newly unlocked voice (Achird)
        proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Romeo of Verona",
                "premise": "A young noble named Romeo climbs a moonlit stone balcony under the Verona stars.",
                "narrator_voice": "Achird",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = proj["id"]
        assert proj["narrator_voice"] == "Achird"
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        # 2. Live 30-voice preview endpoint enforces CSRF and returns playable WAV
        assert client.post(
            f"/api/projects/{pid}/voices/preview",
            json={"voice": "Achernar", "sample_dialogue": "Hello from Achernar."},
        ).status_code == 403
        r_prev = client.post(
            f"/api/projects/{pid}/voices/preview",
            headers=headers,
            json={
                "voice": "Achird",
                "sample_dialogue": "Hi there! We're introducing a new feature where I can read this aloud.",
                "performance_style": "Youthful noble lead; earnest, warm, slightly breathless tenor",
            },
        )
        assert r_prev.status_code == 200
        prev_body = r_prev.json()
        assert prev_body["voice"] == "Achird"
        assert client.get(f"/api/media/{prev_body['media_id']}").content.startswith(b"RIFF")

        # 3. Assign Flow-style custom voice profile onto a Step 3 Character asset (reject non-character)
        ws = client.get(f"/api/projects/{pid}").json()
        char_asset = next(a for a in ws["assets"] if a["kind"] == "character")
        prop_asset = next(a for a in ws["assets"] if a["kind"] == "prop")

        assert client.post(
            f"/api/projects/{pid}/assets/{prop_asset['id']}/voice",
            headers=headers,
            json={"base_voice": "Achird", "voice_name": "Prop Voice"},
        ).status_code == 400

        r_cvoice = client.post(
            f"/api/projects/{pid}/assets/{char_asset['id']}/voice",
            headers=headers,
            json={
                "base_voice": "Achird",
                "voice_name": "Romeo Achird Custom",
                "performance_style": "Youthful noble lead; earnest, warm, slightly breathless tenor",
                "sample_dialogue": "Soft! What light through yonder window breaks?",
                "voice_preview_media_id": prev_body["media_id"],
            },
        )
        assert r_cvoice.status_code == 200
        cprof = r_cvoice.json()["character_profile"]
        assert cprof["voice_name"] == "Romeo Achird Custom"
        assert cprof["base_voice"] == "Achird"
        assert cprof["voice_preview_media_id"] == prev_body["media_id"]

        # 4. Generate Flow-style 2-Image Character (Portrait -> Full Body using Portrait as facial reference)
        assert client.post(f"/api/projects/{pid}/assets/{char_asset['id']}/generate-character", json={}).status_code == 403
        assert (char_asset.get("character_profile") or {}).get("portrait_prompt")
        assert (char_asset.get("character_profile") or {}).get("full_body_prompt")

        r_gen_both = client.post(
            f"/api/projects/{pid}/assets/{char_asset['id']}/generate-character",
            headers=headers,
            json={"mode": "both"},
        )
        assert r_gen_both.status_code == 200
        assert r_gen_both.json()["job"]["job_type"] == "character_persona_generate"

        ws_two_imgs = _wait_for(
            lambda: (
                client.get(f"/api/projects/{pid}").json()
                if next(
                    (
                        a
                        for a in client.get(f"/api/projects/{pid}").json()["assets"]
                        if a["id"] == char_asset["id"]
                        and (a.get("character_profile") or {}).get("portrait_media_id")
                        and (a.get("character_profile") or {}).get("full_body_media_id")
                    ),
                    None,
                )
                else None
            )
        )
        c_two = next(a for a in ws_two_imgs["assets"] if a["id"] == char_asset["id"])
        p_mid_1 = c_two["character_profile"]["portrait_media_id"]
        fb_mid_1 = c_two["character_profile"]["full_body_media_id"]
        assert p_mid_1 and fb_mid_1 and p_mid_1 != fb_mid_1
        assert "STRICT FACIAL IDENTITY" in c_two["character_profile"]["full_body_compiled_prompt"]

        # 4B. Regenerate ONLY Full Body with a new prompt -> preserves Portrait face image untouched!
        r_fb_only = client.post(
            f"/api/projects/{pid}/assets/{char_asset['id']}/generate-character",
            headers=headers,
            json={
                "mode": "full_body",
                "full_body_prompt": "Full-body standing figure wearing a midnight velvet doublet and silver cloak.",
            },
        )
        assert r_fb_only.status_code == 200
        ws_fb_updated = _wait_for(
            lambda: (
                client.get(f"/api/projects/{pid}").json()
                if next(
                    (
                        a
                        for a in client.get(f"/api/projects/{pid}").json()["assets"]
                        if a["id"] == char_asset["id"]
                        and (a.get("character_profile") or {}).get("full_body_media_id") not in (None, fb_mid_1)
                    ),
                    None,
                )
                else None
            )
        )
        c_fb = next(a for a in ws_fb_updated["assets"] if a["id"] == char_asset["id"])
        assert c_fb["character_profile"]["portrait_media_id"] == p_mid_1
        assert "velvet doublet" in c_fb["character_profile"]["full_body_prompt"].lower()

        # 4C. Step 4 prompt compiler automatically binds BOTH Portrait + Full Body within Omni's 6-image budget!
        scene_with_char = next(s for s in ws_fb_updated["scenes"] if char_asset["id"] in (s.get("asset_ids") or []))
        style_key = next(a for a in ws_fb_updated["assets"] if a["kind"] == "style_key")
        compiled_two = compile_scene_prompt(
            ws_fb_updated["project"],
            scene_with_char,
            style_key,
            [c_fb],
            [],
        )
        assert p_mid_1 in compiled_two.ordered_media_ids
        assert c_fb["character_profile"]["full_body_media_id"] in compiled_two.ordered_media_ids
        assert "(Portrait) — locks exact face" in compiled_two.compiled_prompt
        assert "(Full Body) — locks head-to-toe silhouette" in compiled_two.compiled_prompt

        # 5. Optional 3s Living Character Reel still works and binds into ordered_video_media_ids
        r_gen_char = client.post(
            f"/api/projects/{pid}/assets/{char_asset['id']}/generate-character",
            headers=headers,
            json={"mode": "reel", "include_video": True, "include_voice_preview": True, "duration_sec": 3},
        )
        assert r_gen_char.status_code == 200

        ws_ready = _wait_for(
            lambda: (
                client.get(f"/api/projects/{pid}").json()
                if next(
                    (
                        a
                        for a in client.get(f"/api/projects/{pid}").json()["assets"]
                        if a["id"] == char_asset["id"]
                        and (a.get("character_profile") or {}).get("character_video_media_id")
                    ),
                    None,
                )
                else None
            )
        )
        updated_char = next(a for a in ws_ready["assets"] if a["id"] == char_asset["id"])
        ucprof = updated_char["character_profile"]
        assert ucprof["character_video_media_id"] is not None
        assert "ZERO jump cuts" in ucprof["character_video_compiled_prompt"]
        assert client.get(f"/api/media/{ucprof['character_video_media_id']}").status_code == 200

        scene_with_char = next(s for s in ws_ready["scenes"] if char_asset["id"] in (s.get("asset_ids") or []))
        assert "locks 3D facial likeness" in scene_with_char["compiled_prompt"]
        compiled_res = compile_scene_prompt(
            ws_ready["project"],
            scene_with_char,
            style_key,
            [updated_char],
            [],
        )
        assert ucprof["character_video_media_id"] in compiled_res.ordered_video_media_ids


def test_character_acting_physicality_shapes_step4_video_prompts(isolated_skills_studio: Path):
    """Character acting_style (skill #16) must auto-populate, be suggestible/editable, and shape Step 4 EACH SHOT video prompts."""
    from app.services.prompt_compiler import compile_character_reel_video_prompt
    from app.services.skill_registry import get_character_acting_skill_text

    acting_skill = get_character_acting_skill_text()
    assert "Character Acting & Physicality Direction" in acting_skill
    assert "Observable Physicality Only" in acting_skill

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Harry & The Owl Post",
                "premise": "Young wizard Harry steps into a candlelit owlery beside an unhurried elderly mentor.",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = proj["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws = client.get(f"/api/projects/{pid}").json()
        char_asset = next(a for a in ws["assets"] if a["kind"] == "character")
        prop_asset = next(a for a in ws["assets"] if a["kind"] == "prop")
        style_key = next(a for a in ws["assets"] if a["kind"] == "style_key")

        # 1. Blueprint auto-populates acting_style and compiles it into EACH SHOT of linked scenes
        initial_acting = (char_asset.get("character_profile") or {}).get("acting_style", "")
        assert initial_acting
        linked_scene = next(s for s in ws["scenes"] if char_asset["id"] in (s.get("asset_ids") or []))
        each_shot_part = linked_scene["compiled_prompt"].split("EACH SHOT", 1)[1].split("SOUND", 1)[0]
        assert f"Character acting & physicality ({char_asset['name']}):" in each_shot_part
        assert initial_acting.rstrip(".") in each_shot_part

        # 2. Suggest-acting endpoint enforces CSRF (403) and rejects non-character assets (400)
        assert client.post(f"/api/projects/{pid}/assets/{char_asset['id']}/suggest-acting", json={}).status_code == 403
        assert (
            client.post(
                f"/api/projects/{pid}/assets/{prop_asset['id']}/suggest-acting",
                headers=headers,
                json={},
            ).status_code
            == 400
        )

        # 3. Suggest-acting with custom steering feedback updates profile and recompiles linked scenes
        r_sug = client.post(
            f"/api/projects/{pid}/assets/{char_asset['id']}/suggest-acting",
            headers=headers,
            json={"feedback": "hesitant tiptoeing steps and nervous glasses-pushing before smiling"},
        )
        assert r_sug.status_code == 200
        sug_body = r_sug.json()
        assert "glasses-pushing" in sug_body["acting_style"]
        assert sug_body["recompiled_scenes"] >= 1

        # 4. Direct edit via /assets/{id}/update immediately reshapes Step 4 compiled_prompt
        custom_acting = (
            "Slightly hunched guarded shoulders; nudges round spectacles higher with two fingers before stepping forward, "
            "freezes one beat when startled, then leans in with wide-eyed quiet wonder."
        )
        r_upd = client.post(
            f"/api/projects/{pid}/assets/{char_asset['id']}/update",
            headers=headers,
            json={"acting_style": custom_acting},
        )
        assert r_upd.status_code == 200
        ws2 = client.get(f"/api/projects/{pid}").json()
        updated_char = next(a for a in ws2["assets"] if a["id"] == char_asset["id"])
        assert updated_char["character_profile"]["acting_style"] == custom_acting
        updated_scene = next(s for s in ws2["scenes"] if s["id"] == linked_scene["id"])
        each_shot_2 = updated_scene["compiled_prompt"].split("EACH SHOT", 1)[1].split("SOUND", 1)[0]
        assert "nudges round spectacles higher with two fingers" in each_shot_2

        # 5. Adding a second character with contrasting acting_style triggers multi-character contrast rule
        r_add2 = client.post(
            f"/api/projects/{pid}/assets",
            headers=headers,
            json={
                "kind": "character",
                "name": "Headmaster Albus",
                "description": "Tall silver-bearded mentor in indigo starry robes",
                "visual_prompt": "Close-up portrait of tall silver-bearded mentor in indigo robes",
                "acting_style": "Unhurried upright stance with hands clasped calmly at waist and slow serene nods.",
            },
        )
        assert r_add2.status_code == 200
        char2 = r_add2.json()["asset"]
        compiled_duo = compile_scene_prompt(
            ws2["project"],
            updated_scene,
            style_key,
            [updated_char, char2],
            [],
        )
        assert f"Character acting & physicality ({updated_char['name']}):" in compiled_duo.compiled_prompt
        assert "Character acting & physicality (Headmaster Albus):" in compiled_duo.compiled_prompt
        assert "Multi-character physical contrast:" in compiled_duo.compiled_prompt

        # 6. 3s Living Character Reel prompt also embodies acting_style
        reel_prompt = compile_character_reel_video_prompt(
            ws2["project"],
            updated_char,
            duration_sec=3,
            has_style_reference_image=True,
            has_portrait_image=True,
        )
        assert "nudges round spectacles higher with two fingers" in reel_prompt
        assert "ZERO jump cuts" in reel_prompt


def test_nano_banana_pro_anti_scene_bleed_portrait_lock_and_auto_heal(
    isolated_skills_studio: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify Nano Banana Pro upgrade, subject-free Style DNA isolation, portrait-only Full Body, and QA auto-heal."""
    from app.config import MODEL_IMAGE
    from app.services import asset_foundry as af_mod
    from app.services.asset_foundry import (
        VisionQAReport,
        build_style_conditioned_asset_prompt,
        ensure_character_profile,
        generate_asset_image,
        generate_character_full_body,
    )

    assert MODEL_IMAGE == "gemini-3-pro-image"

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        assert sess["models"]["image"] == "gemini-3-pro-image"

        proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Wizarding Asset Quality Test",
                "premise": "A young wizard inspects a glowing crimson stone in a cramped wooden cupboard.",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = proj["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        # Generate a Step 2 Style Key image, then simulate stale conflicting scene-heavy Step 2 prompt + extracted painterly DNA
        png_style = _sample_png()
        r_up = client.post(
            f"/api/projects/{pid}/styles/upload?target=visual",
            headers=headers,
            files={"file": ("painterly_key.png", png_style, "image/png")},
        )
        assert r_up.status_code == 200

        # Simulate prompt-mode project whose Style Key image is painterly oil (cached analysis) while step2_prompt was changed to 35mm cinema in a Gothic study
        p_obj = db_module.db.get_project(pid)
        assert p_obj is not None
        scfg = dict(p_obj["style_config"])
        scfg["visual"]["source_type"] = "prompt"
        scfg["visual"]["prompt"] = (
            "35mm anamorphic cinema still inside a grand British wizarding study and Gothic stone gallery: "
            "warm golden-hour sunbeams streaming diagonally through stained glass"
        )
        scfg["visual"]["analysis"] = {
            "medium_and_texture": "Rich painterly oil illustration with visible impasto brushwork",
            "dominant_palette": "Warm candlelight amber, deep indigo shadows, aged bronze",
            "lighting_setup": "Warm chiaroscuro directional key lighting",
            "style_summary": "Painterly oil illustration with visible brushwork and warm amber-indigo palette.",
        }
        db_module.db.update_project_fields(pid, style_config_json=__import__("json").dumps(scfg))
        p_obj = db_module.db.get_project(pid)
        assert p_obj is not None

        ws = client.get(f"/api/projects/{pid}").json()
        prop_asset = next(a for a in ws["assets"] if a["kind"] == "prop")
        char_asset = next(a for a in ws["assets"] if a["kind"] == "character")

        # 1. Anti-scene-bleed & Visual Style DNA precedence: prop must NOT inherit "35mm", "wizarding study", or "Gothic stone gallery"
        prop_compiled = build_style_conditioned_asset_prompt(
            p_obj,
            prop_asset,
            "Palm-sized faceted deep blood-red crystal stone glowing faintly from its translucent core.",
            has_style_reference_image=True,
        )
        assert "ANTI-SCENE-BLEED" in prop_compiled
        assert "Painterly oil illustration" in prop_compiled
        assert "35mm anamorphic" not in prop_compiled
        assert "wizarding study" not in prop_compiled
        assert "Gothic stone gallery" not in prop_compiled

        # 2. Legacy contradictory & corrupted character portrait prompts are auto-sanitized without mid-word slicing
        dirty_char = dict(char_asset)
        dirty_char["character_profile"] = {
            "portrait_prompt": "Close-up head-and-shoulders portrait of Harry: Single full-body front-three-quarter portrait of an 11-year-old boy with round glasses."
        }
        cleaned_prof = ensure_character_profile(dirty_char, p_obj)
        assert "full-body" not in cleaned_prof["portrait_prompt"].lower()
        assert "rter" not in cleaned_prof["portrait_prompt"].lower()
        assert "round glasses" in cleaned_prof["portrait_prompt"].lower()

        corrupt_char = dict(char_asset)
        corrupt_char["character_profile"] = {
            "portrait_prompt": "Close-up head-and-shoulders portrait of Professor Dumbledore: rter portrait of a tall wizard"
        }
        repaired_prof = ensure_character_profile(corrupt_char, p_obj)
        assert "rter" not in repaired_prof["portrait_prompt"].lower()
        assert "generous empty headroom" in repaired_prof["portrait_prompt"].lower()

        # 2B. Auto-heal fires on warn/framing/identity defects too, not just fail
        assert af_mod._needs_auto_heal({"status": "warn", "framing_status": "fail", "issues": ["Hat tip clipped at top edge"]})
        assert af_mod._needs_auto_heal({"status": "warn", "identity_status": "warn", "issues": ["Raised nose bridge instead of slit nostrils"]})
        heal_hat = af_mod._build_heal_prompt(
            "BASE",
            {"status": "warn", "framing_status": "fail", "issues": ["Tip of pointed hat clipped at upper edge"]},
            "character",
            view="portrait",
        )
        assert "CRITICAL HEADROOM & CAMERA PULLBACK FIX" in heal_hat

        # 3. Auto-Heal retry on QA FAIL + Portrait-only reference conditioning for Full Body (in non-mock mode with stubbed Gemini calls)
        monkeypatch.setenv("STUDIO_MOCK_MODE", "false")
        monkeypatch.setenv("GEMINI_API_KEY", "test-key-for-auto-heal")

        gen_calls: list[dict] = []
        qa_calls: list[dict] = []

        def _fake_gen_image(prompt, *, aspect_ratio="16:9", image_size="1K", reference_images=None):
            gen_calls.append({"prompt": prompt, "ref_count": len(reference_images or []), "refs": reference_images})
            return _sample_png(), "image/png"

        qa_sequence = [
            # Attempt 1 on Prop fails -> should trigger auto-heal retry!
            VisionQAReport(
                status="fail",
                style_consistency_score=45,
                style_status="fail",
                framing_status="fail",
                multi_perspective_detected=True,
                summary="Cutaway cross-section and Gothic room background appeared.",
                issues=["Cutaway cross-section visible", "Gothic room behind prop instead of neutral backdrop"],
                suggested_prompt_patch="Isolated intact prop on a clean neutral studio backdrop with zero room background.",
            ),
            # Attempt 2 on Prop passes cleanly!
            VisionQAReport(
                status="pass",
                style_consistency_score=96,
                summary="Clean isolated prop matching Step 2 painterly style on neutral backdrop.",
            ),
            # Attempt 1 on Character Portrait passes!
            VisionQAReport(
                status="pass",
                style_consistency_score=95,
                summary="Clean head-and-shoulders portrait with generous headroom.",
            ),
            # Attempt 1 on Character Full Body passes!
            VisionQAReport(
                status="pass",
                style_consistency_score=97,
                summary="Full body matches portrait face and clean studio backdrop 100%.",
            ),
        ]

        def _fake_qa(qa_prompt, schema_cls, *, style_key_bytes=None, candidate_bytes=None):
            qa_calls.append({"qa_prompt": qa_prompt, "has_style": style_key_bytes is not None})
            return qa_sequence.pop(0)

        monkeypatch.setattr(af_mod.gemini_service, "generate_image", _fake_gen_image)
        monkeypatch.setattr(af_mod.gemini_service, "inspect_asset_vision_qa", _fake_qa)

        # 3A. Prop triggers auto-heal retry and keeps passing attempt 2
        res_prop = generate_asset_image(pid, prop_asset["id"])
        assert res_prop["auto_healed"] is True
        assert res_prop["qa_report"]["status"] == "pass"
        assert res_prop["asset"]["approved"] == 1
        assert len(gen_calls) == 2
        assert "MANDATORY QA SELF-HEAL CORRECTIONS" in gen_calls[1]["prompt"]
        assert "Cutaway cross-section visible" in gen_calls[1]["prompt"]

        # 3B. Character Portrait -> Full Body passes ONLY [portrait_bytes] as image ref for Full Body (zero Style Key scene bleed!)
        gen_calls.clear()
        qa_calls.clear()
        res_fb = generate_character_full_body(pid, char_asset["id"])
        assert res_fb["qa_report"]["status"] == "pass"
        # Call 0 = Portrait (1 ref = Style Key), Call 1 = Full Body (1 ref = Portrait ONLY!)
        assert len(gen_calls) == 2
        assert gen_calls[0]["ref_count"] == 1
        assert gen_calls[1]["ref_count"] == 1
        assert "STRICT FACIAL IDENTITY, COSTUME, AND VISUAL STYLE REFERENCE" in gen_calls[1]["prompt"]
        assert "NO candles, NO stone arches, NO walls, NO rooms" in gen_calls[1]["prompt"]
        # Portrait QA included view-aware portrait guidance so lower-body details aren't penalized
        assert "VIEW CONTEXT — IMAGE 1 (HEAD-AND-SHOULDERS PORTRAIT)" in qa_calls[0]["qa_prompt"]

        # 3C. Calling generate_asset_image on a Character updates portrait_media_id in lockstep with media_id!
        qa_sequence.append(
            VisionQAReport(status="pass", style_consistency_score=96, summary="Patched portrait clean.")
        )
        res_char_fix = generate_asset_image(pid, char_asset["id"], prompt_override="Updated portrait prompt with generous headroom")
        assert res_char_fix["asset"]["media_id"] == res_char_fix["asset"]["character_profile"]["portrait_media_id"]

        # 3D. Manual "✓ Keep Anyway" approval overrides prior warn status cleanly
        db_module.db.update_asset(char_asset["id"], qa_status="warn", approved=0)
        r_keep = client.post(
            f"/api/projects/{pid}/assets/{char_asset['id']}/update",
            headers=headers,
            json={"approved": True},
        )
        assert r_keep.status_code == 200
        assert r_keep.json()["asset"]["approved"] == 1
        assert r_keep.json()["asset"]["qa_status"] == "pass"


def test_character_voice_dialogue_and_offscreen_narration_overlay():
    """Verify @Voice character dialogue binding + off-screen narrator overlay (never on screen) + speech-free fallback."""
    from app.services.skill_registry import get_voice_dialogue_skill_text

    skill_txt = get_voice_dialogue_skill_text()
    assert "@Juliet Achernar Custom" in skill_txt
    assert "Off-Screen Narrator Voiceover Overlay" in skill_txt

    project = {
        "narrator_voice": "Orus",
        "narrator_style": "Warm, resonant British classic storyteller",
        "style_guide": {"visual_style": "Candlelit Renaissance 35mm cinema"},
        "style_config": {
            "visual": {"source_type": "prompt", "prompt": "Candlelit Renaissance 35mm cinema", "media_id": "m-sk"},
            "temporal": {"source_type": "prompt", "prompt": "Slow steady candlelit push-in"},
            "audio": {
                "source_type": "prompt",
                "voice": "Orus",
                "prompt": "Warm, resonant British classic storyteller",
                "soundscape_hint": "Subtle solo cello and distant courtyard wind",
            },
        },
    }
    style_key = {"id": "sk-1", "kind": "style_key", "name": "Master Style Key", "description": "Look", "media_id": "m-sk"}
    juliet = {
        "id": "c-juliet",
        "kind": "character",
        "name": "Juliet",
        "description": "Young noblewoman in crimson velvet gown",
        "media_id": "m-j",
        "character_profile": {
            "voice_name": "Juliet Achernar Custom",
            "base_voice": "Achernar",
            "performance_style": "Poised young noblewoman; earnest, clear, courageous resolve",
            "acting_style": "Holds upright poised posture, steadies hands on the phial before lifting her gaze.",
        },
    }
    friar = {
        "id": "c-friar",
        "kind": "character",
        "name": "Friar",
        "description": "Elderly monk in coarse brown habit",
        "media_id": "m-f",
        "character_profile": {
            "voice_name": "Friar Algenib Custom",
            "base_voice": "Algenib",
            "performance_style": "Weathered solemn mentor; low gravelly measured cadence",
            "acting_style": "Presses palm firmly onto parchment, nods once slowly before answering.",
        },
    }
    legacy_silent_rule = {
        "enabled": True,
        "rule_instruction": "Explicitly append 'No spoken dialogue. No voiceover narration.' so locked Gemini TTS mixes cleanly.",
    }
    normal_rule = {
        "enabled": True,
        "rule_instruction": "Keep resting table props rigidly world-locked.",
    }

    # 1. Two-speaker @Voice character dialogue + off-screen narrator overlay
    scene_spoken = {
        "duration_sec": 10,
        "narration_text": "Behind locked chapel doors, the secret bargain was sealed at midnight.",
        "action_prompt": (
            'Warm candlelit medium two-shot across the oak table. Juliet lifts the glowing cobalt phial steadily '
            'while the elderly monk presses his hand firmly over the wax-sealed parchment scroll beside them; '
            'subtle candle flicker and parchment rustle. Juliet speaks steadily using @Juliet Achernar Custom: '
            '"Give it to me, Father. Fear shall not keep us apart." The monk nods solemnly and replies using '
            '@Friar Algenib Custom: "My courier rides to Romeo at once with every word of this plan."'
        ),
        "audio_prompt": "Soft candle crackle and parchment rustle beneath the dialogue",
    }
    compiled = compile_scene_prompt(project, scene_spoken, style_key, [juliet, friar], [legacy_silent_rule, normal_rule])
    p = compiled.compiled_prompt

    # Character voice references & acoustic profiles bound in REFERENCES
    assert "Character voice references:" in p
    assert "@Juliet Achernar Custom for Juliet (Female, soft, high pitch;" in p
    assert "@Friar Algenib Custom for Friar (Male, gravelly, low pitch;" in p
    # Exact quoted dialogue preserved in EACH SHOT
    assert 'Juliet speaks steadily using @Juliet Achernar Custom: "Give it to me, Father. Fear shall not keep us apart."' in p
    assert '@Friar Algenib Custom: "My courier rides to Romeo at once with every word of this plan."' in p
    # Off-screen narrator overlay strictly VOICE ONLY — NEVER ON SCREEN
    assert "Off-screen narrator voice reference (VOICE ONLY — NEVER ON SCREEN): Use @Narrator Orus" in p
    assert "NEVER depict a narrator, storyteller host" in p
    assert 'Off-screen narrator voiceover overlay (VOICE ONLY — narrator NEVER appears on screen' in p
    assert '"Behind locked chapel doors, the secret bargain was sealed at midnight."' in p
    # Contradictory legacy "No spoken dialogue" rule filtered out while normal rule kept!
    assert "No spoken dialogue. No voiceover narration." not in p
    assert "Keep resting table props rigidly world-locked." in p
    assert "crisp lip-sync, clean turn-taking" in p

    # 2. Pure speech-free scene still preserves "No spoken dialogue. No voiceover narration."
    scene_silent = {
        "duration_sec": 6,
        "narration_text": "",
        "action_prompt": "Slow dolly across the empty candlelit oak table as wax drips down the candlestick.",
        "audio_prompt": "Quiet room tone and soft candle crackle",
    }
    compiled_silent = compile_scene_prompt(project, scene_silent, style_key, [juliet], [normal_rule])
    assert "No spoken dialogue. No voiceover narration." in compiled_silent.compiled_prompt
    assert "Character voice references:" not in compiled_silent.compiled_prompt
    assert "Off-screen narrator voiceover overlay" not in compiled_silent.compiled_prompt










