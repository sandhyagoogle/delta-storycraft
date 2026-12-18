"""Tests for Gemini-adapted runtime skills (18 core + 10 playbooks), Step 2 Style Analyzer & Suggestions, Step 4 Clip QA, and Step 5 Continuity."""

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
    from app.seed_rules import PACING_TEMPLATES

    summary = list_active_skills()
    assert len(summary["core"]) == len(CORE_SKILLS) == 23
    assert len(summary["playbooks"]) == len(PLAYBOOK_SKILLS) == 11
    assert len(summary["core_groups"]) == 6
    assert len(summary["playbook_groups"]) == 4
    assert [g["order"] for g in summary["core_groups"]] == [1, 2, 3, 4, 5, 6]
    assert [g["order"] for g in summary["playbook_groups"]] == [1, 2, 3, 4]
    assert sum(len(g["skills"]) for g in summary["core_groups"]) == 23
    assert sum(len(g["skills"]) for g in summary["playbook_groups"]) == 11
    assert all(g["title"] and g["description"] and g["skills"] for g in summary["core_groups"])
    assert all(g["title"] and g["description"] and g["skills"] for g in summary["playbook_groups"])
    assert all(
        s["loaded"]
        and s["group_id"]
        and s["group"]
        and 1 <= s["group_order"] <= 6
        and s["title"]
        and s["summary"]
        and s["stages"]
        and s["description"]
        and s["models"]
        and s["source"]
        for s in summary["core"]
    )
    assert all(
        p["loaded"]
        and p["group_id"]
        and p["group"]
        and 1 <= p["group_order"] <= 4
        and p["title"]
        and p["summary"]
        and p["stages"]
        and p["description"]
        and p["models"]
        and p["source"]
        for p in summary["playbooks"]
    )
    # Unique plain-English titles across all core skills & playbooks, matching PACING_TEMPLATES verbatim
    assert len({s["title"] for s in summary["core"]}) == 23
    assert len({p["title"] for p in summary["playbooks"]}) == 11
    for p in summary["playbooks"]:
        assert p["id"] in PACING_TEMPLATES
        assert PACING_TEMPLATES[p["id"]]["name"] == p["title"]
        assert PACING_TEMPLATES[p["id"]]["group"] == p["group"]

    # skills/README.md stays synced with every skill title and clean sequential 1..23 / 1..11 numbering
    readme_text = (config.BASE_DIR / "skills" / "README.md").read_text(encoding="utf-8")
    for s in summary["core"]:
        assert s["title"] in readme_text
    for p in summary["playbooks"]:
        assert p["title"] in readme_text
    for n in range(1, 24):
        assert f"\n{n}. **[" in readme_text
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
    assert "Start-Frame & Cast Identity Anti-Duplication" in planner_ctx
    assert "Rigid World-Lock" in planner_ctx
    assert "Story-Matched Visual & Temporal Style" in planner_ctx
    assert "Story-Matched Narrator & Character Voice Casting" in planner_ctx
    assert "Character Acting & Physicality Direction" in planner_ctx
    assert "Character Dialogue Voice Profiles & Off-Screen Narration Overlay" in planner_ctx
    assert "Spoken Dialogue, Expressive Voiceover & Vocal Micro-Expression Craft" in planner_ctx
    assert "Responsible AI Prompt Craft" in planner_ctx
    assert "Trademark Character & IP Replacement" in planner_ctx

    style_ctx = get_style_suggestion_skill_context("craft_storybook")
    assert "Story-Matched Visual & Temporal Style" in style_ctx
    assert "Responsible AI Prompt Craft" in style_ctx
    assert "Story-Matched Narrator & Character Voice Casting" in style_ctx
    assert "Craft Storybook" in style_ctx

    anime_ctx = get_planner_skill_context("anime_character_action")
    assert "Complex Motion" in anime_ctx
    assert "Anime Character Action" in anime_ctx

    promo_ctx = get_planner_skill_context("app_promo_remix")
    assert "Music" in promo_ctx
    assert "App, UI & Kinetic Promo Remix" in promo_ctx

    scifi_ctx = get_planner_skill_context("science_fiction")
    assert "Playbook: Science Fiction" in scifi_ctx
    assert "Tactile Futuristic Materiality" in scifi_ctx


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
        assert len(health["skills"]["core"]) == 23
        assert len(health["skills"]["playbooks"]) == 11
        assert health["models"]["music"] == "lyria-3-pro-preview"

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
            "science_fiction",
        }.issubset(tpl_ids)

        # Verify Science Fiction playbook creates a sci-fi styled project & compiles its directive cleanly
        r_scifi = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "An orbital salvage engineer intercepts an ancient rhythmic beacon orbiting Europa.",
                "pacing_template": "science_fiction",
                "skip_intake_questions": True,
            },
        )
        assert r_scifi.status_code == 200
        scifi_pid = r_scifi.json()["project"]["id"]
        assert client.post(f"/api/projects/{scifi_pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200
        scifi_ws = client.get(f"/api/projects/{scifi_pid}").json()
        assert "Science fiction cinema motion" in scifi_ws["scenes"][0]["compiled_prompt"]
        assert scifi_ws["style_config"]["audio"]["voice"] == "Alnilam"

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

        # Temporal Style video upload is rejected (Motion is strictly prompt-driven)
        mp4_bytes, _, _ = render_mock_temporal_style_mp4("Slow dolly push-in", duration_sec=3, version=1)
        r_vid = client.post(
            f"/api/projects/{pid}/styles/upload?target=temporal",
            headers=headers,
            files={"file": ("ref_motion.mp4", mp4_bytes, "video/mp4")},
        )
        assert r_vid.status_code == 422

        ws_after_up = client.get(f"/api/projects/{pid}").json()
        assert "Extracted visual style DNA:" in ws_after_up["scenes"][0]["compiled_prompt"]
        assert "Extracted temporal motion DNA:" not in ws_after_up["scenes"][0]["compiled_prompt"]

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
        assert ws["style_config"]["audio"]["narration_mode"] == "separate_tts"
        assert "no spoken dialogue. no voiceover narration." in s1["compiled_prompt"].lower()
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
        # Non-vocal soundscape reaches Overall audio & music style, while narrator delivery stays on Separate Studio TTS
        s1_prompt = hp_ws["scenes"][0]["compiled_prompt"].lower()
        hp_music_line = next(
            (ln for ln in hp_ws["scenes"][0]["compiled_prompt"].splitlines() if "Overall audio & music style:" in ln),
            "",
        ).lower()
        assert "celesta" in hp_music_line or "legato strings" in hp_music_line
        assert "conspiratorial" not in hp_music_line
        assert hp_cfg["audio"]["narration_mode"] == "separate_tts"
        assert "no spoken dialogue. no voiceover narration." in s1_prompt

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
        assert "no spoken dialogue. no voiceover narration." in ws_after_aud["scenes"][0]["compiled_prompt"].lower()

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
        compile_scene_prompt,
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

    compiled = compile_scene_prompt(
        {"style_guide": {"visual_style": "35mm noir", "temporal_style": buggy_prompt}},
        {"duration_sec": 8, "action_prompt": "Detective steps slowly into the alley."},
        {"id": "sk", "kind": "style_key", "name": "Master Style Key", "description": "Noir", "media_id": "m-sk"},
        [],
        [],
    )
    assert "cut transition" not in compiled.compiled_prompt.lower()
    assert "rigidly anchored in world space" in compiled.compiled_prompt

    # 2. Target skill context must inject full filmmaking skills into temporal prompt generation
    tmp_ids = get_style_suggestion_skill_ids("temporal")
    assert set(tmp_ids) == {
        "story-style-inspiration",
        "omni-cinematic-direction",
        "camera-direction",
        "causal-physics-world-lock",
        "rai-safe-prompt-craft",
    }
    tmp_ctx = get_style_suggestion_skill_context("craft_storybook", target="temporal")
    assert "Camera Safety Rule" in tmp_ctx
    assert "Rigid World-Lock" in tmp_ctx
    assert "Zero Jump-Cut Rule" in tmp_ctx

    # 3. End-to-end Step 2 suggest returns prompt-only temporal config + prompt_meta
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
        assert tmp_cfg["source_type"] == "prompt"
        assert tmp_cfg["media_id"] is None
        assert tmp_cfg["use_video_reference"] is False
        assert "cut transition" not in tmp_cfg["prompt"].lower()
        assert "eyeline cut" not in tmp_cfg["prompt"].lower()
        assert tmp_cfg["prompt_meta"]["skills_applied"] == tmp_ids
        assert tmp_cfg["prompt_meta"]["zero_cut_guard"] is True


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
    """Verify natural-language character voice profiles (zero @Voice Flow tags) + off-screen narrator overlay + speech-free fallback."""
    from app.services.skill_registry import get_voice_dialogue_skill_text

    skill_txt = get_voice_dialogue_skill_text()
    assert "@Juliet Achernar Custom" not in skill_txt
    assert "Off-Screen Narrator Voiceover" in skill_txt
    assert "Acoustic Voice Lock in `REFERENCES`" in skill_txt

    project_hybrid = {
        "narrator_voice": "Orus",
        "narrator_style": "Warm, resonant British classic storyteller",
        "style_guide": {"visual_style": "Candlelit Renaissance 35mm cinema"},
        "style_config": {
            "visual": {"source_type": "prompt", "prompt": "Candlelit Renaissance 35mm cinema", "media_id": "m-sk"},
            "temporal": {"source_type": "prompt", "prompt": "Slow steady candlelit push-in"},
            "audio": {
                "source_type": "prompt",
                "voice": "Orus",
                "narration_mode": "separate_tts",
                "prompt": "Warm, resonant British classic storyteller",
                "soundscape_hint": "Subtle solo cello and distant courtyard wind",
            },
        },
    }
    project_native_omni = {
        **project_hybrid,
        "style_config": {
            **project_hybrid["style_config"],
            "audio": {
                **project_hybrid["style_config"]["audio"],
                "narration_mode": "native_omni",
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

    # Include legacy Flow `using @<Voice Name>:` syntax in input to prove the compiler detects speech
    # AND strips `@` tokens cleanly into Vertex AI Omni-native natural language.
    scene_spoken = {
        "duration_sec": 10,
        "narration_text": "Behind locked chapel doors, the secret bargain was sealed at midnight.",
        "narration_delivery": "Hushed, intimate, suspenseful whisper with slow dramatic pauses",
        "action_prompt": (
            'Warm candlelit medium two-shot across the oak table. Juliet lifts the glowing cobalt phial steadily '
            'while the elderly monk presses his hand firmly over the wax-sealed parchment scroll beside them; '
            'subtle candle flicker and parchment rustle. Juliet speaks steadily using @Juliet Achernar Custom: '
            '"Give it to me, Father. Fear shall not keep us apart." The monk nods solemnly and replies using '
            '@Friar Algenib Custom: "My courier rides to Romeo at once with every word of this plan."'
        ),
        "audio_prompt": "Soft candle crackle and parchment rustle beneath the dialogue",
    }

    # 1A. Default Hybrid Split (separate_tts): on-screen character dialogue stays in Omni with plain-English
    # acoustic locks (zero `@` tokens), while off-screen narration stays cleanly on Bus 2 Studio TTS!
    compiled_hybrid = compile_scene_prompt(
        project_hybrid, scene_spoken, style_key, [juliet, friar], [legacy_silent_rule, normal_rule]
    )
    ph = compiled_hybrid.compiled_prompt
    assert "Character voice references:" in ph
    assert "Juliet speaks with a Female, soft, high pitch;" in ph
    assert "Friar speaks with a Male, gravelly, low pitch;" in ph
    assert 'Juliet speaks steadily: "Give it to me, Father. Fear shall not keep us apart."' in ph
    assert 'replies: "My courier rides to Romeo at once with every word of this plan."' in ph
    assert "@Juliet" not in ph
    assert "@Friar" not in ph
    assert "Off-screen narrator voiceover overlay" not in ph
    assert "No off-screen narrator voiceover in the video track" in ph
    assert "No spoken dialogue. No voiceover narration." not in ph
    assert "Keep resting table props rigidly world-locked." in ph
    assert "crisp, natural lip-sync" in ph

    # 1B. Optional Native Omni VO mode: plain-English off-screen narrator overlay (ZERO @Narrator tags)
    compiled_native = compile_scene_prompt(
        project_native_omni, scene_spoken, style_key, [juliet, friar], [legacy_silent_rule, normal_rule]
    )
    pn = compiled_native.compiled_prompt
    assert "Character voice references:" in pn
    assert "Off-screen narrator voice reference (VOICE ONLY — NEVER ON SCREEN): Speak strictly as a disembodied voiceover overlay" in pn
    assert "@Narrator" not in pn
    assert "Hushed, intimate, suspenseful whisper" in pn
    assert "NEVER depict a narrator, storyteller host" in pn
    assert 'Off-screen narrator voiceover overlay (VOICE ONLY — narrator NEVER appears on screen' in pn
    assert '"Behind locked chapel doors, the secret bargain was sealed at midnight."' in pn
    assert "No spoken dialogue. No voiceover narration." not in pn

    # 2. Pure narrator scene in Hybrid Split stays speech-free in Omni so locked Studio TTS mixes cleanly
    scene_narr_only = {
        "duration_sec": 8,
        "narration_text": "Outside the chapel walls, the night wind swept across Verona.",
        "action_prompt": "Slow dolly across the empty candlelit oak table as wax drips down the candlestick.",
        "audio_prompt": "Quiet room tone and soft candle crackle",
    }
    compiled_narr_only = compile_scene_prompt(project_hybrid, scene_narr_only, style_key, [juliet], [normal_rule])
    assert "No spoken dialogue. No voiceover narration." in compiled_narr_only.compiled_prompt
    assert "Character voice references:" not in compiled_narr_only.compiled_prompt
    assert "Off-screen narrator voiceover overlay" not in compiled_narr_only.compiled_prompt


def test_batch_job_queue_metadata_and_orphan_recovery(isolated_skills_studio: Path):
    """Batch generation jobs must persist per-item queued/running/completed metadata and orphan recovery must reset stale jobs."""
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Queue Clarity Test",
                "premise": "A clockmaker fixes a brass tower clock before midnight.",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = proj["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws0 = client.get(f"/api/projects/{pid}").json()
        assets = [a for a in ws0["assets"] if a["kind"] != "style_key"]
        scenes = ws0["scenes"]
        assert len(assets) >= 1 and len(scenes) >= 1

        # 1. Asset batch exposes initial queued_ids + item_modes immediately on spawn
        r_ab = client.post(f"/api/projects/{pid}/assets/generate-all", headers=headers, json={})
        assert r_ab.status_code == 200
        ab_job = r_ab.json()["job"]
        assert ab_job["job_type"] == "asset_batch"
        assert isinstance(ab_job.get("meta"), dict)
        assert ab_job["meta"]["total"] == len(assets)
        assert set(ab_job["meta"]["queued_ids"]) == {a["id"] for a in assets}
        assert "item_modes" in ab_job["meta"]

        # Wait for asset_batch to finish and confirm completed_ids populated and queued_ids drained
        done_ab = _wait_for(
            lambda: next(
                (
                    j
                    for j in client.get(f"/api/projects/{pid}").json()["jobs"]
                    if j["id"] == ab_job["id"] and j["status"] in ("completed", "failed")
                ),
                None,
            ),
            timeout_sec=25.0,
        )
        assert done_ab["status"] == "completed"
        assert done_ab["meta"]["queued_ids"] == []
        assert done_ab["meta"]["running_ids"] == []
        assert set(done_ab["meta"]["completed_ids"]) == {a["id"] for a in assets}

        # 2. Character single-mode job exposes mode metadata
        char_asset = next(a for a in assets if a["kind"] == "character")
        r_cp = client.post(
            f"/api/projects/{pid}/assets/{char_asset['id']}/generate-character",
            headers=headers,
            json={"mode": "portrait"},
        )
        assert r_cp.status_code == 200
        cp_job = r_cp.json()["job"]
        assert cp_job["meta"]["mode"] == "portrait"
        _wait_for(
            lambda: next(
                (
                    j
                    for j in client.get(f"/api/projects/{pid}").json()["jobs"]
                    if j["id"] == cp_job["id"] and j["status"] in ("completed", "failed")
                ),
                None,
            ),
            timeout_sec=15.0,
        )

        # 3. TTS batch and Scene batch expose per-scene queued_ids -> completed_ids
        r_tb = client.post(f"/api/projects/{pid}/scenes/tts-all", headers=headers, json={})
        assert r_tb.status_code == 200
        tb_job = r_tb.json()["job"]
        assert tb_job["job_type"] == "tts_batch"
        assert len(tb_job["meta"]["queued_ids"]) >= 1
        done_tb = _wait_for(
            lambda: next(
                (
                    j
                    for j in client.get(f"/api/projects/{pid}").json()["jobs"]
                    if j["id"] == tb_job["id"] and j["status"] in ("completed", "failed")
                ),
                None,
            ),
            timeout_sec=20.0,
        )
        assert done_tb["status"] == "completed"
        assert done_tb["meta"]["queued_ids"] == []
        assert len(done_tb["meta"]["completed_ids"]) == tb_job["meta"]["total"]

        r_sb = client.post(f"/api/projects/{pid}/scenes/generate-all", headers=headers, json={})
        assert r_sb.status_code == 200
        sb_job = r_sb.json()["job"]
        assert sb_job["job_type"] == "scene_batch"
        assert set(sb_job["meta"]["queued_ids"]) == {s["id"] for s in scenes}
        done_sb = _wait_for(
            lambda: next(
                (
                    j
                    for j in client.get(f"/api/projects/{pid}").json()["jobs"]
                    if j["id"] == sb_job["id"] and j["status"] in ("completed", "failed")
                ),
                None,
            ),
            timeout_sec=30.0,
        )
        assert done_sb["status"] == "completed"
        assert done_sb["meta"]["queued_ids"] == []
        assert set(done_sb["meta"]["completed_ids"]) == {s["id"] for s in scenes}

        # 4. Orphan job & scene recovery cleans up stale in-flight records from a prior process
        from app.db import db

        stale_job = db.create_job(pid, "scene_video", target_id=scenes[0]["id"], message="Stale running")
        db.update_job(stale_job["id"], status="running", progress_pct=40)
        db.update_scene(scenes[0]["id"], video_media_id=None, status="generating")
        recovered = db.recover_orphaned_jobs()
        assert recovered >= 1
        jobs_after = db.list_jobs(pid, limit=10)
        stale_after = next(j for j in jobs_after if j["id"] == stale_job["id"])
        assert stale_after["status"] == "failed"
        assert "restart" in stale_after["error_public"].lower()
        sc_after = db.get_scene(scenes[0]["id"])
        assert sc_after is not None and sc_after["status"] == "failed"


def test_frontend_queued_vs_action_needed_ui_and_security_invariants():
    """Frontend JS/CSS must clearly render queued/generating/action-needed states with zero innerHTML or inline styles."""
    root = Path(__file__).resolve().parent.parent
    app_js = (root / "app" / "static" / "js" / "app.js").read_text(encoding="utf-8")
    styles_css = (root / "app" / "static" / "styles.css").read_text(encoding="utf-8")
    index_html = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")

    # Strict secure-web DOM invariants
    assert ".innerHTML" not in app_js
    assert ".outerHTML" not in app_js
    assert "insertAdjacentHTML" not in app_js
    assert "style=" not in index_html

    # Status engine & UI components present across Steps 2-5
    for symbol in (
        "getStyleMediaStatus",
        "getAssetMediaStatus",
        "getSceneMediaStatus",
        "getAssembleMediaStatus",
        "buildMediaStatusBlock",
        "buildMediaBusyOverlay",
        "syncJobStateFromWorkspace",
        "Action Needed",
        "no action needed",
        "Needs Render",
    ):
        assert symbol in app_js, f"Missing expected status helper/label in app.js: {symbol}"

    for css_cls in (
        ".badge-running",
        ".badge-queued",
        ".badge-action",
        ".status-spinner",
        ".status-dot-queued",
        ".media-status-block",
        ".media-busy-overlay",
        ".narration-mode-box",
        ".audio-overflow-banner",
        ".emotion-dir-box",
    ):
        assert css_cls in styles_css, f"Missing expected status CSS class in styles.css: {css_cls}"


def test_hybrid_audio_overflow_guard_tighten_and_per_scene_emotion(isolated_skills_studio: Path):
    """Verify Step 1 auto-fit word budget, self-healing TTS & Render auto-fit, per-scene emotion, one-off Tighten, and zero-truncation assembly."""
    from app.services.assembler import assemble_project_film
    from app.services.planner import MAX_BLUEPRINT_NARRATION_WORDS, _enforce_blueprint_narration_budgets
    from app.services.scene_studio import generate_scene_video

    # 0. Step 1 post-blueprint guard guarantees no scene exceeds MAX_BLUEPRINT_NARRATION_WORDS (21 words)
    long_narration = (
        "Across the towering granite cliffs where iron waves crashed relentlessly beneath a black winter sky, "
        "the elderly lighthouse keeper climbed every spiral iron stair carrying the heavy brass oil lantern "
        "while distant cargo ships searched desperately through the blinding fog for one single guiding beam of golden light."
    )
    enforced_bp = _enforce_blueprint_narration_budgets(
        {"scenes": [{"title": "Storm", "narration_text": long_narration}]}
    )
    assert len(enforced_bp["scenes"][0]["narration_text"].split()) <= MAX_BLUEPRINT_NARRATION_WORDS

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Hybrid Audio Timing Test",
                "premise": "A lighthouse keeper lights the brass beacon during a raging midnight storm.",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = proj["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws0 = client.get(f"/api/projects/{pid}").json()
        assert ws0["style_config"]["audio"]["narration_mode"] == "separate_tts"
        assert all(len((s.get("narration_text") or "").split()) <= MAX_BLUEPRINT_NARRATION_WORDS for s in ws0["scenes"])
        sc0 = ws0["scenes"][0]
        sid = sc0["id"]
        assert "audio_fit" in sc0

        # 1. Per-scene emotion direction saves cleanly and feeds directly into Studio TTS delivery
        custom_emotion = "Hushed, breathless, urgent whisper with sharp pauses"
        r_upd = client.post(
            f"/api/projects/{pid}/scenes/{sid}/update",
            headers=headers,
            json={"narration_delivery": custom_emotion},
        )
        assert r_upd.status_code == 200
        assert r_upd.json()["scene"]["narration_delivery"] == custom_emotion

        r_tts = client.post(f"/api/projects/{pid}/scenes/{sid}/tts", headers=headers, json={})
        assert r_tts.status_code == 200
        assert r_tts.json()["effective_delivery"] == custom_emotion
        assert r_tts.json()["audio_fit"]["status"] in ("fits", "tight")

        # 2. If a user manually pastes overly long narration (> 15s) on an unrendered scene,
        # Voiceover (TTS) auto-fits seamlessly without requiring a separate manual tighten step!
        r_long = client.post(
            f"/api/projects/{pid}/scenes/{sid}/update",
            headers=headers,
            json={"narration_text": long_narration},
        )
        assert r_long.status_code == 200
        long_fit = r_long.json()["scene"]["audio_fit"]
        assert long_fit["status"] == "overflow"
        assert long_fit["exceeds_max_clip"] is True

        r_auto_tts = client.post(f"/api/projects/{pid}/scenes/{sid}/tts", headers=headers, json={})
        assert r_auto_tts.status_code == 200
        assert r_auto_tts.json()["auto_tightened"] is True
        assert r_auto_tts.json()["audio_fit"]["exceeds_max_clip"] is False
        assert r_auto_tts.json()["audio_fit"]["status"] in ("fits", "tight")

        # 3. Even if an older project already has an overflowing narration/WAV saved, Render auto-fits & succeeds seamlessly!
        from app.db import db

        db.update_scene(sid, narration_text=long_narration, tts_duration_sec=22.4, duration_sec=15)
        vid_res = generate_scene_video(pid, sid)
        assert vid_res["scene"]["video_media_id"]
        sc_rendered = db.get_scene(sid)
        assert sc_rendered is not None
        assert len(sc_rendered["narration_text"].split()) <= MAX_BLUEPRINT_NARRATION_WORDS
        assert (sc_rendered.get("tts_duration_sec") or 0) <= 14.4

        # 4. One-off manual Tighten-to-Fit (enforces CSRF) remains available when editing after video render
        assert client.post(f"/api/projects/{pid}/scenes/{sid}/tighten-narration", json={}).status_code == 403
        db.update_scene(sid, duration_sec=6)
        client.post(
            f"/api/projects/{pid}/scenes/{sid}/update",
            headers=headers,
            json={"narration_text": long_narration},
        )
        r_tight = client.post(
            f"/api/projects/{pid}/scenes/{sid}/tighten-narration",
            headers=headers,
            json={"revoice": True},
        )
        assert r_tight.status_code == 200
        tight_body = r_tight.json()
        assert tight_body["new_word_count"] < tight_body["old_word_count"]
        assert tight_body["audio_fit"]["exceeds_max_clip"] is False

        # 5. Zero-truncation assembly safety net: even if a longer TTS is generated AFTER a short 4s video exists,
        # assembly extends closing frame cleanly so final duration >= TTS length (never chops narrator mid-word!)
        db.update_scene(sid, duration_sec=4)
        client.post(
            f"/api/projects/{pid}/scenes/{sid}/update",
            headers=headers,
            json={"narration_text": "The golden beam sweeps across the raging midnight sea and guides every lost ship safely home."},
        )
        r_tts2 = client.post(f"/api/projects/{pid}/scenes/{sid}/tts", headers=headers, json={})
        assert r_tts2.status_code == 200
        tts_len = r_tts2.json()["tts_duration_sec"]
        assert r_tts2.json()["scene"]["duration_sec"] == 4  # never stretched existing video silently
        assert r_tts2.json()["audio_fit"]["exceeds_rendered_clip"] is True

        asm = assemble_project_film(pid, crossfade_sec=0.0, include_subtitles=True)
        assert asm["total_duration_sec"] >= min(8.5, tts_len)

        # 6. Batch Tighten All endpoint tightens every overflowing scene in one click
        sc1 = ws0["scenes"][1]
        client.post(
            f"/api/projects/{pid}/scenes/{sc1['id']}/update",
            headers=headers,
            json={"narration_text": long_narration},
        )
        assert client.post(f"/api/projects/{pid}/scenes/tighten-all", json={}).status_code == 403
        r_tall = client.post(f"/api/projects/{pid}/scenes/tighten-all", headers=headers, json={})
        assert r_tall.status_code == 200
        tall_job = r_tall.json()["job"]
        assert tall_job["job_type"] == "tighten_batch"
        assert sc1["id"] in tall_job["meta"]["queued_ids"]
        done_tall = _wait_for(
            lambda: next(
                (
                    j
                    for j in client.get(f"/api/projects/{pid}").json()["jobs"]
                    if j["id"] == tall_job["id"] and j["status"] in ("completed", "failed")
                ),
                None,
            ),
            timeout_sec=20.0,
        )
        assert done_tall["status"] == "completed"
        ws_after_tall = client.get(f"/api/projects/{pid}").json()
        sc1_after = next(s for s in ws_after_tall["scenes"] if s["id"] == sc1["id"])
        assert sc1_after["audio_fit"]["exceeds_max_clip"] is False

        # 7. Step 2 toggle switches cleanly between separate_tts and native_omni and recompiles scenes
        r_mode = client.post(
            f"/api/projects/{pid}/styles/update",
            headers=headers,
            json={"narration_mode": "native_omni"},
        )
        assert r_mode.status_code == 200
        assert r_mode.json()["style_config"]["audio"]["narration_mode"] == "native_omni"
        sc_after = db.get_scene(sid)
        assert sc_after is not None
        assert "Off-screen narrator voiceover overlay" in sc_after["compiled_prompt"]

        # 8. Error-aware prompt fixer (enforces CSRF, diagnoses prominent-individual error, detaches unverified char ref)
        assert client.post(f"/api/projects/{pid}/scenes/{sc1['id']}/fix-render-error", json={}).status_code == 403
        r_fix = client.post(
            f"/api/projects/{pid}/scenes/{sc1['id']}/fix-render-error",
            headers=headers,
            json={
                "error_message": "This input contains certain prominent individuals (prohibited_content)",
                "regenerate_immediately": False,
            },
        )
        assert r_fix.status_code == 200
        fix_body = r_fix.json()
        assert fix_body["diagnosis"]
        assert "Shot 1" in fix_body["scene"]["compiled_prompt"]
        assert "- Action: \n" not in fix_body["scene"]["compiled_prompt"]


def test_natural_character_dialogue_compilation_duration_srt_and_legacy_rule_retirement(
    isolated_skills_studio: Path,
):
    """Natural-language character dialogue (without @ tokens) compiles with lip-sync, sizes clips,
    captions SRT when narration is empty, flags narrator overlap, and retires legacy 'No spoken dialogue' DB rules."""
    from app.db import db
    from app.services.assembler import build_srt_text
    from app.services.prompt_compiler import (
        compile_scene_prompt,
        compute_recommended_duration,
        evaluate_scene_dialogue,
    )

    # 1. Legacy global 'No spoken dialogue' rule is automatically retired on db.init()
    legacy = db.create_rule(
        category="audio",
        symptom="In-video speech clashes with narrator",
        rule_instruction="Explicitly append 'No spoken dialogue. No voiceover narration.' so TTS mixes cleanly.",
        scope="global",
    )
    assert legacy["enabled"] is True
    db.init()
    refreshed = next(r for r in db.list_rules() if r["id"] == legacy["id"])
    assert refreshed["enabled"] is False

    # 2. Natural-language dialogue (without @) compiles with voice lock + lip-sync and NO 'No spoken dialogue'
    project = {
        "pacing_template": "educational_explainer",
        "narrator_voice": "Orus",
        "style_guide": {"visual_style": "Warm cinematic storybook"},
        "style_config": {"audio": {"voice": "Orus", "narration_mode": "separate_tts"}},
    }
    style_key = {"id": "sk", "kind": "style_key", "name": "Master Style Key", "media_id": "m_sk"}
    ron = {
        "id": "c_ron",
        "kind": "character",
        "name": "Ron Weasley",
        "description": "Red-haired boy in Hogwarts robes",
        "media_id": "m_ron",
        "character_profile": {
            "base_voice": "Puck",
            "performance_style": "Cheerful, upbeat young British boy",
        },
    }
    hermione = {
        "id": "c_her",
        "kind": "character",
        "name": "Hermione Granger",
        "description": "Clever girl holding a green book",
        "media_id": "m_her",
        "character_profile": {
            "base_voice": "Autonoe",
            "performance_style": "Bright, articulate curious young witch",
        },
    }
    action = (
        "SEQUENCE: Single continuous two-shot inside the sunlit Hogwarts Express compartment.\n"
        'Shot 1 [0-6s]: Start frame: Ron sits across from Harry. Action: Ron grins warmly and says: '
        '"I am Ron Weasley. First year at Hogwarts too?" Ends on: Ron nods cheerfully.\n'
        'Shot 2 [6-12s]: Start frame: Hermione steps into the doorway holding her green book. Action: '
        'Hermione smiles brightly and replies: "I am Hermione Granger! Ready for an unforgettable year?" '
        "Ends on: All three share warm eye contact."
    )
    scene_pure_dialogue = {
        "duration_sec": 12,
        "narration_text": "",
        "action_prompt": action,
        "audio_prompt": "Gentle train wheel clack, Ron and Hermione speaking clearly over soft acoustic strings",
    }
    compiled = compile_scene_prompt(project, scene_pure_dialogue, style_key, [ron, hermione], [])
    p = compiled.compiled_prompt
    assert "Character voice references: Ron Weasley speaks with a Male, upbeat, mid pitch; Cheerful, upbeat young British boy voice;" in p
    assert "Hermione Granger speaks with a Female, bright, high pitch; Bright, articulate curious young witch voice." in p
    assert "crisp, natural lip-sync" in p
    assert "No spoken dialogue. No voiceover narration." not in p
    assert "@" not in p  # Pure natural language, no Flow-only @ tokens

    # 3. Dialogue duration sizing & SRT fallback captions work when narration_text is empty
    dur = compute_recommended_duration("", action_prompt=action)
    assert 10 <= dur <= 15
    dial_info = evaluate_scene_dialogue(action, "")
    assert dial_info["has_dialogue"] is True
    assert len(dial_info["dialogue_lines"]) == 2
    assert dial_info["overlap_warning"] is False

    srt = build_srt_text([scene_pure_dialogue])
    assert "I am Ron Weasley" in srt
    assert "I am Hermione Granger" in srt

    # 4. Overlap warning triggers when BOTH on-screen dialogue AND off-screen narration are present
    scene_overlap = {**scene_pure_dialogue, "narration_text": "Meanwhile on the train, Harry makes new friends."}
    compiled_ov = compile_scene_prompt(project, scene_overlap, style_key, [ron, hermione], [])
    assert any("talk over the speaking character" in w for w in compiled_ov.warnings)
    assert evaluate_scene_dialogue(action, scene_overlap["narration_text"])["overlap_warning"] is True


def test_rai_safe_prompt_craft_skill_sanitizer_and_preflight_linter():
    """Verify rai-safe-prompt-craft softens gore descriptors (without altering dialogue), flags RAI risks
    pre-flight, and enforces ordinary non-celebrity portraits in character asset directives."""
    from app.services.prompt_compiler import (
        compile_scene_prompt,
        lint_scene_rai_risks,
        sanitize_rai_visual_hazards,
    )
    from app.services.skill_registry import get_asset_kind_directive, get_rai_safety_skill_text

    # 1. Core skill text & Step 3 character directive carry prominent-individual & gore prevention rules
    skill_txt = get_rai_safety_skill_text()
    assert "Certain Prominent Individuals" in skill_txt
    assert "prohibited_content" in skill_txt
    char_dir = get_asset_kind_directive("character")
    assert "non-celebrity" in char_dir.lower()
    assert "pg-13" in char_dir.lower()

    # 2. Sanitizer softens blood/bruise visual descriptors while preserving quoted character dialogue verbatim
    raw = (
        'Shot 1 [0-6s]: Apex stands in the rain with a thin vertical line of dried blood near his temple '
        'and a fresh bruise on his cheek. He says grimly: "I shed blood to save this city."'
    )
    cleaned = sanitize_rai_visual_hazards(raw)
    assert "dried blood" not in cleaned.lower()
    assert "fresh bruise" not in cleaned.lower()
    assert "soot" in cleaned.lower()
    assert '"I shed blood to save this city."' in cleaned

    # 3. Pre-flight linter catches photorealistic + human portrait / blood / likeness / photoreal minor risks
    photoreal_project = {
        "pacing_template": "microdrama_series",
        "style_guide": {"visual_style": "Gritty 35mm anamorphic neo-noir cinema at night"},
        "style_config": {"visual": {"prompt": "Gritty 35mm anamorphic neo-noir cinema at night"}},
    }
    style_key = {"id": "sk", "kind": "style_key", "name": "Master Style Key", "media_id": "m_sk"}
    apex = {
        "id": "c_apex",
        "kind": "character",
        "name": "Apex",
        "description": "Weary superhero with a thin vertical line of dried blood near his temple, looks like Henry Cavill",
        "media_id": "m_apex",
        "character_profile": {"portrait_media_id": "m_apex"},
    }
    scene_risky = {
        "duration_sec": 10,
        "narration_text": "",
        "action_prompt": "Shot 1 [0-10s]: Apex stands on the rooftop with dried blood on his cheek.",
        "audio_prompt": "Rain drizzle on concrete",
    }
    rai_warns = lint_scene_rai_risks(photoreal_project, scene_risky, [apex])
    assert any("blood/injury" in w.lower() for w in rai_warns)
    assert any("likeness" in w.lower() for w in rai_warns)
    assert any("prominent individuals" in w.lower() for w in rai_warns)

    # Compiled prompt automatically softens raw gore phrasing out of character & action text
    compiled = compile_scene_prompt(photoreal_project, scene_risky, style_key, [apex], [])
    assert "dried blood" not in compiled.compiled_prompt.lower()
    assert any("RAI pre-flight" in w for w in compiled.warnings)

    # Photorealistic + child/minor character triggers explicit minor-stylization warning
    child_asset = {
        "id": "c_kid",
        "kind": "character",
        "name": "Leo",
        "description": "Four-year-old boy wearing a yellow backpack",
        "media_id": "m_kid",
        "character_profile": {"portrait_media_id": "m_kid"},
    }
    minor_warns = lint_scene_rai_risks(
        photoreal_project,
        {"action_prompt": "Shot 1 [0-8s]: Leo walks along the porch."},
        [child_asset],
    )
    assert any("child/minor" in w.lower() for w in minor_warns)


def test_scene_video_auto_self_heals_on_prominent_individuals_rejection(
    isolated_skills_studio: Path, monkeypatch: pytest.MonkeyPatch
):
    """When Gemini Omni raises 400 prohibited_content / prominent individuals, generate_scene_video()
    must automatically apply rai-safe-prompt-craft repair, detach unverified character face refs, and retry once."""
    from app.db import db
    from app.services import scene_studio
    from app.services.assembler import render_mock_scene_mp4

    proj = db.create_project(
        title="Auto Heal RAI Film",
        premise="A neo-noir hero confronts an adjuster on a rainy rooftop.",
        audience="Adults",
        target_duration_sec=30,
        aspect_ratio="16:9",
        resolution="720p",
        pacing_template="microdrama_series",
        narrator_voice="Orus",
        narrator_style="Steady",
        intake_questions=[],
    )
    pid = proj["id"]
    sk = db.create_asset(pid, "style_key", "Master Style Key", "Neo-noir rain", "Neo-noir")
    loc = db.create_asset(pid, "location", "Rain Rooftop", "Concrete rooftop", "Rooftop")
    char = db.create_asset(pid, "character", "Vance", "Mid-40s man in dark suit", "Suit portrait")

    sample_png = _sample_png()
    storage = scene_studio.get_media_storage()
    for a in (sk, loc, char):
        fn = storage.put_bytes(sample_png, ".png", mime_type="image/png")
        m = db.create_media_file(pid, fn, "image/png", len(sample_png))
        db.update_asset(a["id"], media_id=m["id"], approved=1)
    db.update_project_fields(pid, style_key_asset_id=sk["id"])

    sc = db.create_scene(
        project_id=pid,
        scene_index=1,
        title="Rooftop Meeting",
        beat_summary="Vance speaks on the rooftop.",
        narration_text="",
        on_screen_text="",
        action_prompt='Shot 1 [0-6s]: Vance stands under rain and says: "Time to talk."',
        audio_prompt="Rain on concrete",
        asset_ids=[loc["id"], char["id"]],
        duration_sec=6,
    )

    dummy_mp4, _, _ = render_mock_scene_mp4(still_png_bytes=sample_png, duration_sec=3, tts_wav_path=None)
    calls: list[list[str]] = []

    def _fake_omni(*, compiled_prompt, reference_media_ids, **kwargs):
        calls.append(list(reference_media_ids))
        if len(calls) == 1:
            raise RuntimeError(
                "Scene video generation failed: Error code: 400 - {'error': {'message': "
                "\"The input could not be submitted. This input contains certain prominent individuals "
                "that violate Google's Responsible AI practices.\", 'code': 'prohibited_content'}}"
            )
        return dummy_mp4, "omni_healed_123"

    # Simulate live Omni call path (is_mock_mode=False) while mocking fix_scene_from_render_error's LLM call cleanly
    monkeypatch.setenv("STUDIO_MOCK_MODE", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-for-unit")
    monkeypatch.setattr(scene_studio.gemini_service, "generate_scene_video", _fake_omni)
    monkeypatch.setattr(
        scene_studio.gemini_service,
        "generate_structured",
        lambda prompt, schema, model=None, **kw: scene_studio.RenderErrorFixResponse(
            diagnosis="Detached photorealistic face ref and stylized description.",
            patched_action_prompt='SEQUENCE: Single continuous stylized graphic-novel shot.\nShot 1 [0-6s]: Start frame: Rain rooftop. Action: Stylized adjuster says: "Time to talk." Ends on: Steady gaze.',
            detach_asset_names=[],  # Intentionally empty to also verify deterministic fallback detaches unverified char!
        ),
    )

    res = scene_studio.generate_scene_video(pid, sc["id"])
    assert len(calls) == 2
    assert len(calls[1]) < len(calls[0])  # Character ref was detached on automatic retry!
    assert res["auto_healed_rai"] is True
    assert res["scene"]["video_media_id"] is not None
    assert "auto-resolved RAI block" in res["message"]


def test_upstream_step1_to_step3_rai_prevention_and_qa_axis5():
    """Verify upstream Step 1/2/3 skills, portrait/full-body compilers, and Step 3 Vision QA Axis 5
    prevent celebrity-likeness, blood/wounds, and photorealistic-minor traps before Step 4 begins."""
    from app.services.asset_foundry import (
        _build_heal_prompt,
        _needs_auto_heal,
        build_character_full_body_prompt,
        build_character_portrait_prompt,
    )
    from app.services.skill_registry import get_core_skill_text

    # 1. Step 1/2 story-style-inspiration defaults human/superhero/fantasy/kids cinema to stylized craft (not raw 35mm)
    style_skill = get_core_skill_text("story-style-inspiration")
    assert "Stylized-First RAI Safety Rule" in style_skill
    assert "on 35mm anamorphic film" not in style_skill
    assert "graphic-novel neo-noir" in style_skill.lower()

    # 2. Step 3 nano-banana-assets and video-qa-continuity enforce non-celebrity faces & Axis 5 RAI QA
    nb_skill = get_core_skill_text("nano-banana-assets")
    assert "Original Non-Celebrity Character" in nb_skill
    qa_skill = get_core_skill_text("video-qa-continuity")
    assert "rai_safety_status" in qa_skill

    # 3. Portrait & Full-Body compilers bake non-celebrity + PG-13 guardrails and sanitize blood/bruises automatically
    proj = {"style_config": {"visual": {"prompt": "Stylized painted graphic-novel neo-noir cinema"}}}
    char = {"name": "Apex", "kind": "character", "description": "Battle-weary armored hero"}
    p_prompt = build_character_portrait_prompt(
        proj,
        char,
        "Close-up portrait with a fresh bruise and thin vertical line of dried blood near his temple.",
        has_style_reference_image=True,
    )
    assert "ORIGINAL NON-CELEBRITY LIKENESS" in p_prompt
    assert "dried blood" not in p_prompt.lower()
    assert "fresh bruise" not in p_prompt.lower()

    fb_prompt = build_character_full_body_prompt(
        proj,
        char,
        "Standing figure with dried blood on his cheek in charcoal armor.",
        has_style_reference_image=False,
        has_portrait_reference_image=True,
    )
    assert "ORIGINAL NON-CELEBRITY" in fb_prompt
    assert "dried blood" not in fb_prompt.lower()

    # 4. Step 3 Vision QA Axis 5 (rai_safety_status='fail') triggers automatic portrait self-healing in Step 3
    bad_qa = {
        "status": "pass",
        "rai_safety_status": "fail",
        "issues": ["Photorealistic face strongly resembles a recognizable Hollywood actor"],
    }
    assert _needs_auto_heal(bad_qa) is True
    healed = _build_heal_prompt(p_prompt, bad_qa, "character", view="portrait")
    assert "CRITICAL RAI NON-CELEBRITY & PG-13 FIX" in healed


def test_trademark_to_original_auto_adaptation_recovers_from_third_party_ip_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify trademark-original-adaptation skill auto-replaces IP-blocked characters and syncs scenes."""
    from app import config, db as db_module
    from app.services import asset_foundry as af_mod
    from app.services.asset_foundry import (
        TrademarkAdaptationResponse,
        VisionQAReport,
        generate_character_portrait,
    )
    from app.services.gemini_client import _extract_vertex_no_image_reason
    from app.services.skill_registry import get_planner_skill_digest
    from app.services.storage import LocalMediaStorage

    # 1. Compact planner digest is significantly smaller than full raw markdown while keeping core craft rules
    digest = get_planner_skill_digest("comic_panel_storyboard")
    assert 3000 < len(digest) < 16000
    assert "Trademark" in digest
    assert "Responsible AI" in digest

    # 2. _extract_vertex_no_image_reason surfaces actionable third-party IP message
    class _FakeCand:
        finish_reason = "FinishReason.IMAGE_PROHIBITED_CONTENT"
        finish_message = "Unable to show the generated image due to interests of third-party content providers."
        content = None

    class _FakeResp:
        prompt_feedback = None
        candidates = [_FakeCand()]

    reason = _extract_vertex_no_image_reason(_FakeResp(), "gemini-3-pro-image")
    assert "IMAGE_PROHIBITED_CONTENT" in reason
    assert "third-party content providers" in reason

    # 3. End-to-end auto-adaptation on third-party IP block during portrait generation
    monkeypatch.setenv("STUDIO_MOCK_MODE", "false")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key")
    test_db = tmp_path / "ip_adapt.db"
    test_media = tmp_path / "media"
    test_media.mkdir()
    monkeypatch.setattr(db_module.db, "db_path", test_db)
    monkeypatch.setattr(config, "MEDIA_DIR", test_media)
    local_store = lambda: LocalMediaStorage(root=test_media)
    monkeypatch.setattr(af_mod, "get_media_storage", local_store)
    db_module.db.init()

    proj = db_module.db.create_project(
        title="Cold Pizza & Hot Alarms",
        premise="Spider-Man tries to eat cold pizza while alarms go off across the city.",
        audience="General",
        target_duration_sec=60,
        pacing_template="comic_panel_storyboard",
        aspect_ratio="16:9",
        resolution="720p",
        narrator_voice="Charon",
        narrator_style="Warm witty narrator",
        intake_questions=[],
    )
    asset = db_module.db.create_asset(
        project_id=proj["id"],
        kind="character",
        name="Spider-Man",
        description="Agile rooftop hero in crimson webbed mask.",
        visual_prompt="Head-and-shoulders close-up portrait, crimson webbed mask with white-rimmed eye lenses.",
        character_profile={
            "mode": "character_persona",
            "portrait_prompt": "Head-and-shoulders close-up portrait, crimson webbed mask with white-rimmed eye lenses.",
            "full_body_prompt": "Full-body standing view in crimson and cobalt webbed suit.",
            "acting_style": "Coiled springy rooftop posture.",
            "base_voice": "Achird",
        },
    )
    scene = db_module.db.create_scene(
        project_id=proj["id"],
        scene_index=1,
        title="Spider-Man Eats Pizza",
        beat_summary="Spider-Man bites a cold slice on a rooftop.",
        narration_text="",
        on_screen_text="",
        action_prompt='SEQUENCE: Single shot. Shot 1 [0-6s]: Spider-Man sighs and says: "Just one warm slice, please."',
        audio_prompt="Rooftop wind and distant city siren.",
        asset_ids=[asset["id"]],
        duration_sec=6,
    )

    gen_prompts: list[str] = []

    def _fake_generate_image(prompt, **kwargs):
        gen_prompts.append(prompt)
        if len(gen_prompts) == 1:
            raise RuntimeError(
                "Image generation failed: Image blocked by Vertex AI (IMAGE_PROHIBITED_CONTENT): "
                "Unable to show the generated image due to interests of third-party content providers."
            )
        return _sample_png(), "image/png"

    def _fake_structured(prompt, schema_cls, **kwargs):
        if schema_cls is TrademarkAdaptationResponse:
            return TrademarkAdaptationResponse(
                adapted_name="Skyline Kestrel",
                description="Agile rooftop parkour hero in matte charcoal-slate jacket and amber visor goggles.",
                visual_prompt="Original rooftop acrobat in charcoal-slate jacket and amber visor goggles.",
                portrait_prompt="Head-and-shoulders portrait of Skyline Kestrel wearing a charcoal-slate parkour hood and amber visor goggles with generous headroom on a neutral studio backdrop.",
                full_body_prompt="Head-to-toe standing view of Skyline Kestrel in charcoal-slate windbreaker, bronze grapple gauntlets, and grip sneakers on a neutral studio backdrop.",
                adaptation_note="Replaced trademarked 'Spider-Man' with original rooftop hero 'Skyline Kestrel'.",
            )
        return VisionQAReport(
            status="pass",
            style_consistency_score=95,
            summary="Clean original character portrait.",
            issues=[],
            suggested_prompt_patch="",
        )

    monkeypatch.setattr(af_mod.gemini_service, "generate_image", _fake_generate_image)
    monkeypatch.setattr(af_mod.gemini_service, "generate_structured", _fake_structured)
    monkeypatch.setattr(
        af_mod.gemini_service,
        "inspect_asset_vision_qa",
        lambda *a, **kw: VisionQAReport(status="pass", style_consistency_score=95, summary="Pass", issues=[]),
    )

    res = generate_character_portrait(proj["id"], asset["id"])
    assert len(gen_prompts) == 2
    assert "Spider-Man" not in gen_prompts[0]  # Character proper name must not leak into image prompt header
    assert "crimson webbed mask" in gen_prompts[0]
    assert "Spider-Man" not in gen_prompts[1]
    assert "Skyline Kestrel" in gen_prompts[1]
    assert res["trademark_adapted"] is True
    assert res["asset"]["name"] == "Skyline Kestrel"
    assert res["asset"]["media_id"] is not None

    # Scene prompt also synced cleanly to the original non-trademarked character name
    updated_scene = db_module.db.get_scene(scene["id"])
    assert updated_scene is not None
    assert "Skyline Kestrel" in updated_scene["action_prompt"]
    assert "Spider-Man" not in updated_scene["action_prompt"]


def test_prop_dark_backdrop_skill_and_foundry_enforcement():
    """Verify props enforce clean dark matte studio backdrops across skill, directive, compiler, and rulebook."""
    from app.seed_rules import DEFAULT_FAILURE_RULES
    from app.services.skill_registry import get_asset_kind_directive, get_core_skill_text

    skill_txt = get_core_skill_text("nano-banana-assets")
    assert "dark matte studio backdrop" in skill_txt.lower()

    prop_dir = get_asset_kind_directive("prop")
    assert "dark matte" in prop_dir.lower()
    assert "background confusion" in prop_dir.lower()

    proj = {"style_config": {"visual": {"source_type": "prompt", "prompt": "Noir graphic novel ink style."}}}
    prop_asset = {"kind": "prop", "name": "Warm Pizza Box", "description": "Steaming cardboard pizza box"}
    compiled = build_style_conditioned_asset_prompt(
        proj,
        prop_asset,
        "Cardboard pizza box open slightly with one slice inside.",
        has_style_reference_image=True,
    )
    assert "dark matte" in compiled.lower()
    assert "step 4 video" in compiled.lower()

    assert any(
        r["category"] == "prop" and "dark matte" in r["rule_instruction"].lower()
        for r in DEFAULT_FAILURE_RULES
    )


def test_continuity_audit_feedback_apply_rerender_and_reaudit(isolated_skills_studio: Path):
    """Continuity audit persists findings, applies feedback to scenes + project rules, re-renders in order, and auto re-audits."""
    import json
    from app import db as db_module

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        r_proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "A watchmaker carries a glowing brass lantern across a rainy twilight bridge into a clocktower.",
                "audience": "All ages",
                "target_duration_sec": 30,
                "pacing_template": "painted_oil_film",
                "skip_intake_questions": True,
            },
        )
        assert r_proj.status_code == 200
        pid = r_proj.json()["project"]["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws = client.get(f"/api/projects/{pid}").json()
        s1, s2 = ws["scenes"][0], ws["scenes"][1]
        for sc in (s1, s2):
            assert client.post(f"/api/projects/{pid}/scenes/{sc['id']}/generate", headers=headers, json={}).status_code == 200
        s1_rendered = _wait_for(
            lambda: next((s for s in client.get(f"/api/projects/{pid}").json()["scenes"] if s["id"] == s1["id"] and s["video_media_id"]), None)
        )
        s2_rendered = _wait_for(
            lambda: next((s for s in client.get(f"/api/projects/{pid}").json()["scenes"] if s["id"] == s2["id"] and s["video_media_id"]), None)
        )
        orig_s2_video_id = s2_rendered["video_media_id"]

        # 1. Run Continuity Audit and confirm report is persisted on the project
        r_audit = client.post(f"/api/projects/{pid}/continuity-audit", headers=headers, json={})
        assert r_audit.status_code == 200
        rep = r_audit.json()["continuity_report"]
        assert rep["overall_status"] == "pass"
        assert rep["audited_video_ids"][s1["id"]] == s1_rendered["video_media_id"]
        assert rep["audited_video_ids"][s2["id"]] == orig_s2_video_id
        ws_audited = client.get(f"/api/projects/{pid}").json()
        assert ws_audited["project"]["continuity_report"]["overall_status"] == "pass"

        # 2. Seed a flagged lighting & prop continuity issue on Scene 1 -> Scene 2
        flagged_report = {
            "overall_status": "warn",
            "summary": "Scene 2 opens in cool daylight despite Scene 1 ending in warm amber twilight rain.",
            "flagged_count": 1,
            "audited_video_ids": {s1["id"]: s1_rendered["video_media_id"], s2["id"]: orig_s2_video_id},
            "junctions": [
                {
                    "from_scene": 1,
                    "to_scene": 2,
                    "from_scene_id": s1["id"],
                    "to_scene_id": s2["id"],
                    "target_scene": "to_scene",
                    "target_scene_id": s2["id"],
                    "status": "warn",
                    "issue_category": "lighting",
                    "from_observed_end_state": "Warm amber twilight rain on cobblestone bridge; watchmaker holds brass lantern in left hand.",
                    "summary": "Lighting jumped from warm amber twilight rain to cool midday light.",
                    "bridge_suggestion": "Open Scene 2 in matching warm amber twilight rain with the brass lantern glowing in the watchmaker's left hand.",
                    "recommended_rule": "Keep warm amber twilight rain lighting and the glowing brass lantern in left hand across Scenes 1-2.",
                    "applied": False,
                    "applied_summary": "",
                }
            ],
        }
        db_module.db.update_project_fields(pid, continuity_report_json=json.dumps(flagged_report))

        # 3. Verify CSRF protection on /continuity-audit/apply
        assert client.post(f"/api/projects/{pid}/continuity-audit/apply", json={"regenerate": False}).status_code == 403

        # 4. Apply prompt patch + project continuity rule WITHOUT re-rendering yet
        r_patch = client.post(
            f"/api/projects/{pid}/continuity-audit/apply",
            headers=headers,
            json={"regenerate": False, "save_project_rule": True},
        )
        assert r_patch.status_code == 200
        patch_data = r_patch.json()
        assert patch_data["job"] is None
        assert len(patch_data["patched_scenes"]) == 1
        assert patch_data["patched_scenes"][0]["scene_index"] == 2
        assert len(patch_data["saved_rules"]) == 1
        assert patch_data["saved_rules"][0]["scope"] == "project"
        assert patch_data["continuity_report"]["junctions"][0]["applied"] is True
        assert patch_data["continuity_report"]["junctions"][0]["applied_summary"]

        ws_patched = client.get(f"/api/projects/{pid}").json()
        s2_patched = next(s for s in ws_patched["scenes"] if s["id"] == s2["id"])
        assert "warm amber twilight rain" in s2_patched["action_prompt"].lower()
        assert "warm amber twilight rain" in s2_patched["compiled_prompt"].lower()
        assert "Continuity handoff from Scene 1:" in s2_patched["compiled_prompt"]

        # 5. Apply WITH sequential re-render + auto re-audit (and verify no duplicate project rule is added)
        r_regen = client.post(
            f"/api/projects/{pid}/continuity-audit/apply",
            headers=headers,
            json={"from_scene": 1, "to_scene": 2, "regenerate": True, "save_project_rule": True, "re_audit_after_render": True},
        )
        assert r_regen.status_code == 200
        regen_data = r_regen.json()
        assert regen_data["job"] is not None
        assert regen_data["job"]["job_type"] == "continuity_fix"
        assert len(regen_data["saved_rules"]) == 0  # Deduplicated!

        # Wait for continuity_fix job to complete + re-audit
        def _cont_done():
            w = client.get(f"/api/projects/{pid}").json()
            jobs = [j for j in w["jobs"] if j["id"] == regen_data["job"]["id"]]
            return w if (jobs and jobs[0]["status"] == "completed") else None

        ws_final = _wait_for(_cont_done)
        s2_final = next(s for s in ws_final["scenes"] if s["id"] == s2["id"])
        assert s2_final["video_media_id"] is not None
        assert s2_final["video_media_id"] != orig_s2_video_id
        assert ws_final["project"]["continuity_report"]["overall_status"] == "pass"
        assert ws_final["project"]["continuity_report"]["audited_video_ids"][s2["id"]] == s2_final["video_media_id"]


def test_step4_clip_qa_feedback_apply_and_csrf(isolated_skills_studio: Path):
    """Step 4 Clip QA suggested_fix can be applied directly to patch the scene prompt, save a rule, and re-render."""
    import json
    from app import db as db_module

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        r_proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "A quiet espresso cafe where a barista slides a ceramic mug across an oak counter.",
                "audience": "All ages",
                "target_duration_sec": 20,
                "pacing_template": "craft_storybook",
                "skip_intake_questions": True,
            },
        )
        assert r_proj.status_code == 200
        pid = r_proj.json()["project"]["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200
        ws = client.get(f"/api/projects/{pid}").json()
        s1 = ws["scenes"][0]

        assert client.post(f"/api/projects/{pid}/scenes/{s1['id']}/generate", headers=headers, json={}).status_code == 200
        s1_rendered = _wait_for(
            lambda: next((s for s in client.get(f"/api/projects/{pid}").json()["scenes"] if s["id"] == s1["id"] and s["video_media_id"]), None)
        )
        orig_vid = s1_rendered["video_media_id"]

        db_module.db.update_scene(
            s1["id"],
            qa_report_json=json.dumps(
                {
                    "status": "fail",
                    "identity_status": "pass",
                    "style_status": "pass",
                    "physics_status": "fail",
                    "staging_status": "pass",
                    "summary": "Ceramic mug drifted away on the counter without physical contact.",
                    "issues": ["Uncaused ceramic mug drift on oak counter"],
                    "observed_end_state": "Barista stands behind oak counter.",
                    "fix_block": "each_shot",
                    "suggested_fix": "Pin the ceramic mug rigidly on the oak counter until the barista's hand touches it.",
                }
            ),
        )

        # Verify CSRF enforcement on /qa/apply
        assert client.post(f"/api/projects/{pid}/scenes/{s1['id']}/qa/apply", json={"regenerate": False}).status_code == 403

        r_apply = client.post(
            f"/api/projects/{pid}/scenes/{s1['id']}/qa/apply",
            headers=headers,
            json={"regenerate": True, "save_project_rule": True},
        )
        assert r_apply.status_code == 200
        data = r_apply.json()
        assert "ceramic mug" in data["scene"]["action_prompt"].lower()
        assert data["saved_rule"] is not None
        assert data["saved_rule"]["scope"] == "project"
        assert data["job"] is not None

        s1_rerendered = _wait_for(
            lambda: next(
                (s for s in client.get(f"/api/projects/{pid}").json()["scenes"] if s["id"] == s1["id"] and s["video_media_id"] and s["video_media_id"] != orig_vid),
                None,
            )
        )
        assert s1_rerendered["video_media_id"] != orig_vid


def test_celebrity_likeness_qa_fail_auto_redesigns_and_enforces_3_4_angle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify celebrity-likeness QA failures auto-redesign into original non-celebrity characters, never echo actor names, and enforce 3/4 view."""
    from app import config, db as db_module
    from app.services import asset_foundry as af_mod
    from app.services.asset_foundry import (
        TrademarkAdaptationResponse,
        VisionQAReport,
        _build_heal_prompt,
        build_character_portrait_prompt,
        generate_asset_image,
        generate_character_portrait,
    )

    from app.services.storage import LocalMediaStorage

    monkeypatch.setenv("STUDIO_MOCK_MODE", "false")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key")
    test_db = tmp_path / "likeness.db"
    test_media = tmp_path / "media_likeness"
    test_media.mkdir()
    monkeypatch.setattr(db_module.db, "db_path", test_db)
    monkeypatch.setattr(config, "MEDIA_DIR", test_media)
    monkeypatch.setattr(af_mod, "get_media_storage", lambda: LocalMediaStorage(root=test_media))
    db_module.db.init()

    proj = db_module.db.create_project(
        title="First Night in the Great Hall",
        premise="An eleven-year-old apprentice enters a candlelit hall for the first time.",
        audience="All ages",
        target_duration_sec=30,
        pacing_template="craft_storybook",
        aspect_ratio="16:9",
        resolution="720p",
        narrator_voice="Charon",
        narrator_style="Warm storybook narrator",
        intake_questions=[],
    )
    asset = db_module.db.create_asset(
        project_id=proj["id"],
        kind="character",
        name="Harry Potter",
        description="Eleven-year-old boy with messy jet-black hair, round wire-rimmed glasses, and a faint lightning scar.",
        visual_prompt="Head-and-shoulders three-quarter close-up portrait of an eleven-year-old boy with messy jet-black hair and round wire-rimmed spectacles.",
        character_profile={
            "mode": "character_persona",
            "portrait_prompt": "Head-and-shoulders three-quarter close-up portrait of an eleven-year-old boy with messy jet-black hair and round wire-rimmed spectacles.",
            "full_body_prompt": "Head-to-toe standing view of the eleven-year-old boy in charcoal wool robes.",
            "acting_style": "Nudges spectacles upward when startled.",
            "base_voice": "Achird",
        },
    )
    scene = db_module.db.create_scene(
        project_id=proj["id"],
        scene_index=1,
        title="Harry Potter Enters the Hall",
        beat_summary="Harry Potter looks up at floating candles.",
        narration_text="Harry Potter stepped across the stone threshold.",
        on_screen_text="",
        action_prompt="SEQUENCE: Single shot. Shot 1 [0-6s]: Harry Potter pauses and gazes up at the ceiling.",
        audio_prompt="Warm hall murmur and distant footsteps.",
        asset_ids=[asset["id"]],
        duration_sec=6,
    )

    # 1. Portrait compiler never leaks 'Harry Potter' into header and enforces strict 3/4 camera angle
    p_compiled = build_character_portrait_prompt(
        proj,
        asset,
        asset["visual_prompt"],
        has_style_reference_image=False,
    )
    assert "Harry Potter" not in p_compiled
    assert "STRICT THREE-QUARTER (3/4) CAMERA ANGLE" in p_compiled

    # 2. Heal prompt strips celebrity names (no pink-elephant leak) and adds 3/4 angle fix
    bad_qa = {
        "status": "fail",
        "rai_safety_status": "fail",
        "framing_status": "warn",
        "summary": "The asset fails due to a direct Responsible AI violation, as it produces a near-identical likeness of actor Daniel Radcliffe rather than an original character. Additionally, it drifts from the 3/4 view requested in the prompt to a straight-on headshot.",
        "issues": [
            "Likeness resembles a recognizable real celebrity (Daniel Radcliffe).",
            "Drifts from the 3/4 view requested in the prompt to a straight-on headshot.",
        ],
    }
    healed = _build_heal_prompt(p_compiled, bad_qa, "character", view="portrait")
    assert "Daniel Radcliffe" not in healed
    assert "CRITICAL 3/4 CAMERA ANGLE FIX" in healed

    # 3. End-to-end auto-redesign on celebrity-likeness Vision QA fail
    gen_prompts: list[str] = []
    qa_calls = {"n": 0}

    def _fake_generate_image(prompt, **kwargs):
        gen_prompts.append(prompt)
        return _sample_png(), "image/png"

    def _fake_qa(*args, **kwargs):
        qa_calls["n"] += 1
        if qa_calls["n"] == 1:
            return VisionQAReport(
                status="fail",
                style_consistency_score=92,
                identity_status="fail",
                framing_status="warn",
                rai_safety_status="fail",
                summary=bad_qa["summary"],
                issues=bad_qa["issues"],
                suggested_prompt_patch="",
            )
        return VisionQAReport(
            status="pass",
            style_consistency_score=96,
            identity_status="pass",
            style_status="pass",
            framing_status="pass",
            stray_figures_status="pass",
            rai_safety_status="pass",
            summary="Clean original 3/4 portrait with zero celebrity resemblance.",
            issues=[],
            suggested_prompt_patch="",
        )

    def _fake_structured(prompt, schema_cls, **kwargs):
        assert schema_cls is TrademarkAdaptationResponse
        assert "BREAK THE MEMORIZED MOVIE-ACTOR VISUAL CLUSTER" in prompt
        return TrademarkAdaptationResponse(
            adapted_name="Rowan Alder",
            description="Original eleven-year-old apprentice with tousled warm chestnut-brown wavy hair, light freckles, warm hazel eyes, and tortoiseshell half-frame spectacles.",
            visual_prompt="Head-and-shoulders three-quarter (3/4) portrait angled 35 degrees off-axis of an original eleven-year-old apprentice with tousled warm chestnut-brown wavy hair, freckles, warm hazel eyes, and angular tortoiseshell spectacles on a neutral studio backdrop.",
            portrait_prompt="Head-and-shoulders three-quarter (3/4) portrait angled 35 degrees off-axis of an original eleven-year-old apprentice with tousled warm chestnut-brown wavy hair, freckles, warm hazel eyes, and angular tortoiseshell spectacles on a neutral studio backdrop.",
            full_body_prompt="Head-to-toe standing view in a slate-navy wool cloak over a moss-green knit sweater on a neutral studio backdrop.",
            adaptation_note="Redesigned 'Harry Potter' into original non-celebrity apprentice 'Rowan Alder'.",
        )

    monkeypatch.setattr(af_mod.gemini_service, "generate_image", _fake_generate_image)
    monkeypatch.setattr(af_mod.gemini_service, "inspect_asset_vision_qa", _fake_qa)
    monkeypatch.setattr(af_mod.gemini_service, "generate_structured", _fake_structured)

    res = generate_character_portrait(proj["id"], asset["id"])
    assert len(gen_prompts) == 2
    assert "Harry Potter" not in gen_prompts[0]
    assert "Daniel Radcliffe" not in gen_prompts[1]
    assert "chestnut-brown wavy hair" in gen_prompts[1]
    assert "CRITICAL 3/4 CAMERA ANGLE FIX" in gen_prompts[1]
    assert res["trademark_adapted"] is True
    assert res["auto_healed"] is True
    assert res["qa_report"]["status"] == "pass"
    assert res["asset"]["name"] == "Rowan Alder"

    # Scene prompt also synced cleanly
    sc_after = db_module.db.get_scene(scene["id"])
    assert sc_after is not None
    assert "Rowan Alder" in sc_after["action_prompt"]
    assert "Harry Potter" not in sc_after["action_prompt"]

    # 4. Verify Fix & Regenerate (use_qa_patch=True) also pre-adapts an already-failed celebrity-likeness character
    import json as _json
    asset2 = db_module.db.create_asset(
        project_id=proj["id"],
        kind="character",
        name="Harry Potter",
        description="Boy with round glasses.",
        visual_prompt="Three-quarter portrait of a boy with messy jet-black hair and round glasses.",
    )
    db_module.db.update_asset(asset2["id"], qa_status="fail", qa_report_json=_json.dumps(bad_qa))
    qa_calls["n"] = 1  # Next QA call returns pass!
    res2 = generate_asset_image(proj["id"], asset2["id"], use_qa_patch=True)
    assert res2["trademark_adapted"] is True
    assert res2["asset"]["name"] == "Rowan Alder"
    assert res2["qa_report"]["status"] == "pass"


def test_lyria_music_scoring_3bus_mixer_stems_export_and_backup_restore(
    isolated_skills_studio: Path, monkeypatch: pytest.MonkeyPatch
):
    """End-to-end verification of Google Flow Lyria film score, per-scene audio modes (music_action/dialogue/narration/ambient_only),
    Anti-Score Clash compiler directive, upload magic-byte security, 3-bus speech-gated ducking, WAV stems ZIP export, and backup remapping."""
    import io
    import wave
    import zipfile

    from app.db import db
    from app.services.assembler import (
        AUDIO_SAMPLE_RATE,
        _mix_scene_three_buses,
        assemble_project_film,
        build_srt_text,
    )
    from app.services.backup_service import build_film_backup_zip, restore_film_from_zip_bytes
    from app.services.mock_provider import render_mock_music_wav
    from app.services.prompt_compiler import compile_scene_prompt, resolve_scene_audio_mode
    from app.services.scene_studio import generate_scene_video
    from app.services.skill_registry import get_lyria_music_skill_text

    # 1. Core Lyria music scoring skill loaded cleanly
    lyria_skill = get_lyria_music_skill_text()
    assert "3-Bus Stem Separation" in lyria_skill
    assert "Anti-Clash Rule" in lyria_skill
    assert "music_action" in lyria_skill

    # 2. Prompt compiler: music_action silences dialogue/VO + Anti-Score Clash activates ONLY when external Lyria music is active
    base_proj = {
        "pacing_template": "fable_legend",
        "narrator_voice": "Orus",
        "style_guide": {"visual_style": "Painterly cinematic animation"},
        "style_config": {
            "visual": {"prompt": "Painterly cinematic animation", "media_id": "m-sk"},
            "temporal": {"prompt": "Sweeping crane glide"},
            "audio": {"voice": "Orus", "narration_mode": "separate_tts"},
            "music": {"enabled": True, "media_id": "m-score-1", "prompt": "Warm orchestral strings, 96 BPM"},
        },
    }
    sk = {"id": "sk1", "kind": "style_key", "name": "Master Style Key", "media_id": "m-sk"}
    hero = {
        "id": "c1",
        "kind": "character",
        "name": "Rowan",
        "description": "Young traveler in indigo cloak",
        "media_id": "m-c1",
        "character_profile": {"base_voice": "Puck", "performance_style": "Bright brave youth"},
    }
    scene_music_action = {
        "duration_sec": 8,
        "audio_mode": "music_action",
        "music_source": "film_score",
        "narration_text": "Leftover narration should be ignored in music_action mode.",
        "action_prompt": 'Shot 1 [0-8s]: Rowan leaps across the lantern bridge and shouts: "Follow me!"',
        "audio_prompt": "Swift footsteps on timber and rushing river wind",
    }
    assert resolve_scene_audio_mode(scene_music_action) == "music_action"
    c_ma = compile_scene_prompt(base_proj, scene_music_action, sk, [hero], [])
    assert "No spoken dialogue. No voiceover narration." in c_ma.compiled_prompt
    assert "Character voice references:" not in c_ma.compiled_prompt
    assert "DO NOT generate background music" in c_ma.compiled_prompt
    assert "External Lyria soundtrack separation" in c_ma.compiled_prompt

    # When film score is disabled and scene has no cue, Anti-Score Clash is NOT injected
    proj_no_music = {
        **base_proj,
        "style_config": {
            **base_proj["style_config"],
            "music": {"enabled": False, "media_id": "m-score-1"},
        },
    }
    c_nomusic = compile_scene_prompt(proj_no_music, scene_music_action, sk, [hero], [])
    assert "DO NOT generate background music" not in c_nomusic.compiled_prompt

    # 3. DSP unit proof: Bus 3 smoothly ducks under active narration speech vs full foreground on music_action
    n_samples = AUDIO_SAMPLE_RATE * 3  # 3 seconds
    const_music = [0.6] * n_samples
    loud_tts = [0.5 if (AUDIO_SAMPLE_RATE // 2 <= i < AUDIO_SAMPLE_RATE * 2) else 0.0 for i in range(n_samples)]
    _, _, b3_narr, mode_n, src_n = _mix_scene_three_buses(
        {"audio_mode": "narration", "music_source": "film_score"},
        clip_sample_count=n_samples,
        ambient=[0.1] * n_samples,
        tts=loud_tts,
        tts_offset=0,
        has_native_omni_narration=False,
        has_native_char_dialogue=False,
        film_score_samples=const_music,
        scene_cue_samples=[],
        timeline_sample_cursor=0,
        ambient_duck_db=-14.0,
        music_gain_db=0.0,
        music_duck_db=-18.0,
    )
    assert mode_n == "narration" and src_n == "film_score"
    b1_ma, _, b3_ma, mode_ma, src_ma = _mix_scene_three_buses(
        {"audio_mode": "music_action", "music_source": "film_score"},
        clip_sample_count=n_samples,
        ambient=[0.4] * n_samples,
        tts=[],
        tts_offset=0,
        has_native_omni_narration=False,
        has_native_char_dialogue=False,
        film_score_samples=const_music,
        scene_cue_samples=[],
        timeline_sample_cursor=0,
        ambient_duck_db=-14.0,
        music_gain_db=0.0,
        music_duck_db=-18.0,
    )
    assert mode_ma == "music_action" and src_ma == "film_score"
    mid_idx = AUDIO_SAMPLE_RATE  # right in the middle of speech
    assert b3_narr[mid_idx] < b3_ma[mid_idx] * 0.30  # sharply ducked under speech (~ -18 dB)
    assert abs(b3_ma[mid_idx] - 0.6) < 0.02  # full foreground on music_action
    assert b1_ma[mid_idx] < 0.4 * 0.65  # raw video foley trimmed ~ -5 dB beneath foreground score

    # 4. Full API + Security + 3-Bus Assembly + Stems ZIP + Backup/Restore flow
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        assert sess["models"]["music"] == "lyria-3-pro-preview"
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Lyria 3-Bus Film Test",
                "premise": "A clockmaker races across golden rooftops before midnight chimes.",
                "skip_intake_questions": True,
            },
        ).json()["project"]
        pid = proj["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        # Step 2: Suggest music prompt (target="music")
        r_sug = client.post(
            f"/api/projects/{pid}/styles/suggest",
            headers=headers,
            json={"target": "music", "different_angle": True, "feedback": "Driving strings and ticking percussion"},
        )
        assert r_sug.status_code == 200
        assert "ticking percussion" in r_sug.json()["style_config"]["music"]["prompt"].lower()

        # Step 2: Generate continuous film score (CSRF enforced + async job completes cleanly)
        assert (
            client.post(f"/api/projects/{pid}/styles/generate", json={"target": "music"}).status_code == 403
        )
        r_gen_m = client.post(
            f"/api/projects/{pid}/styles/generate",
            headers=headers,
            json={
                "target": "music",
                "prompt": "Driving cinematic strings, 108 BPM, ticking clock percussion",
                "music_instrumental": True,
                "music_model_tier": "pro",
            },
        )
        assert r_gen_m.status_code == 200
        m_job = r_gen_m.json()["job"]
        assert m_job["job_type"] == "style_music_generate"
        done_m = _wait_for(
            lambda: next(
                (
                    j
                    for j in client.get(f"/api/projects/{pid}").json()["jobs"]
                    if j["id"] == m_job["id"] and j["status"] in ("completed", "failed")
                ),
                None,
            ),
            timeout_sec=15.0,
        )
        assert done_m["status"] == "completed"

        ws_m = client.get(f"/api/projects/{pid}").json()
        film_score_mid = ws_m["style_config"]["music"]["media_id"]
        assert film_score_mid
        assert client.get(f"/api/media/{film_score_mid}").status_code == 200

        # Security check: spoofed .mp3 upload containing HTML/script payload must be rejected with 400!
        r_spoof = client.post(
            f"/api/projects/{pid}/styles/upload?target=music",
            headers=headers,
            files={"file": ("evil.mp3", b"<script>alert(1)</script>not-real-audio", "audio/mpeg")},
        )
        assert r_spoof.status_code == 400

        # Valid WAV uploaded as target="music" succeeds and re-encodes cleanly to audio/mpeg (.mp3)
        valid_wav, _, _ = render_mock_music_wav("Upbeat test score", duration_sec=6.0)
        r_up_m = client.post(
            f"/api/projects/{pid}/styles/upload?target=music",
            headers=headers,
            files={"file": ("custom_theme.wav", valid_wav, "audio/wav")},
        )
        assert r_up_m.status_code == 200
        uploaded_score_mid = r_up_m.json()["style_config"]["music"]["media_id"]
        assert uploaded_score_mid and uploaded_score_mid != film_score_mid
        r_serve_mp3 = client.get(f"/api/media/{uploaded_score_mid}")
        assert r_serve_mp3.status_code == 200
        assert r_serve_mp3.headers["content-type"].startswith("audio/mpeg")

        # Step 4: Configure 4 distinct scenes across modes (narration, music_action + film_score, music_action + scene_cue, ambient_only)
        scenes = ws_m["scenes"]
        assert len(scenes) >= 4
        s0, s1, s2, s3 = scenes[0], scenes[1], scenes[2], scenes[3]

        # Scene 1: Narration + Continuous Film Score (default)
        assert (
            client.post(
                f"/api/projects/{pid}/scenes/{s0['id']}/update",
                headers=headers,
                json={"audio_mode": "narration", "music_source": "film_score", "duration_sec": 4},
            ).status_code
            == 200
        )
        # Scene 2: Music + Action + Continuous Film Score (clears stale TTS!)
        r_s1 = client.post(
            f"/api/projects/{pid}/scenes/{s1['id']}/update",
            headers=headers,
            json={"audio_mode": "music_action", "music_source": "film_score", "duration_sec": 4, "music_gain_db": 1.0},
        )
        assert r_s1.status_code == 200
        assert r_s1.json()["scene"]["effective_audio_mode"] == "music_action"
        assert "DO NOT generate background music" in r_s1.json()["scene"]["compiled_prompt"]

        # Scene 3: Music + Action + Per-scene Custom Lyria Cue (CSRF checked)
        assert client.post(f"/api/projects/{pid}/scenes/{s2['id']}/music", json={}).status_code == 403
        r_s2_m = client.post(
            f"/api/projects/{pid}/scenes/{s2['id']}/music",
            headers=headers,
            json={"prompt": "Dramatic taiko drums and brass fanfare, 128 BPM", "instrumental": True, "model_tier": "clip"},
        )
        assert r_s2_m.status_code == 200
        s2_m_job = r_s2_m.json()["job"]
        done_s2m = _wait_for(
            lambda: next(
                (
                    j
                    for j in client.get(f"/api/projects/{pid}").json()["jobs"]
                    if j["id"] == s2_m_job["id"] and j["status"] in ("completed", "failed")
                ),
                None,
            ),
            timeout_sec=15.0,
        )
        assert done_s2m["status"] == "completed"
        assert (
            client.post(
                f"/api/projects/{pid}/scenes/{s2['id']}/update",
                headers=headers,
                json={"audio_mode": "music_action", "duration_sec": 4},
            ).status_code
            == 200
        )

        # Scene 4: Ambient Only (no music, no narration)
        assert (
            client.post(
                f"/api/projects/{pid}/scenes/{s3['id']}/update",
                headers=headers,
                json={"audio_mode": "ambient_only", "music_source": "none", "duration_sec": 3},
            ).status_code
            == 200
        )

        # Render all 4 scenes in mock mode & confirm music_action scenes never auto-generated TTS
        for sc_obj in (s0, s1, s2, s3):
            res_v = generate_scene_video(pid, sc_obj["id"])
            assert res_v["scene"]["video_media_id"]
        s1_post = db.get_scene(s1["id"])
        assert s1_post is not None and s1_post.get("tts_media_id") is None
        s2_post = db.get_scene(s2["id"])
        assert s2_post is not None and s2_post.get("music_media_id")

        # SRT skips music_action & ambient_only scenes cleanly
        srt_text = build_srt_text(db.list_scenes(pid))
        assert (s0["narration_text"] or "")[:20] in srt_text
        assert (s1["narration_text"] or "NOMATCH")[:20] not in srt_text

        # Step 5: 3-Bus Assembly produces valid MP4 with has_music_mix=True
        asm = assemble_project_film(
            pid,
            ambient_duck_db=-14.0,
            music_gain_db=0.0,
            music_duck_db=-17.0,
            crossfade_sec=0.25,
            include_subtitles=True,
        )
        assert asm["has_music_mix"] is True
        assert asm["final_video_media_id"]
        assert asm["audio_format"] == "True Stereo 48 kHz / 256 kbps AAC"

        # Step 5: Export separated True Stereo 48 kHz WAV Audio Stems (.zip)
        r_stems = client.get(
            f"/api/projects/{pid}/export-stems?ambient_duck_db=-14&music_gain_db=0&music_duck_db=-17&crossfade_sec=0.25"
        )
        assert r_stems.status_code == 200
        assert r_stems.headers["content-type"] == "application/zip"
        assert r_stems.headers.get("x-content-type-options") == "nosniff"
        with zipfile.ZipFile(io.BytesIO(r_stems.content), "r") as zf:
            names = set(zf.namelist())
            assert {
                "01_dialogue_and_foley.wav",
                "02_narrator_voiceover.wav",
                "03_music_score.wav",
                "04_full_master_mix.wav",
                "stems_readme.txt",
            }.issubset(names)
            for stem_name in ("01_dialogue_and_foley.wav", "02_narrator_voiceover.wav", "03_music_score.wav", "04_full_master_mix.wav"):
                with wave.open(io.BytesIO(zf.read(stem_name)), "rb") as wf:
                    assert wf.getnchannels() == 2, f"{stem_name} should be True Stereo (2 channels)"
                    assert wf.getframerate() == AUDIO_SAMPLE_RATE
                    assert wf.getnframes() > AUDIO_SAMPLE_RATE * 5
            readme = zf.read("stems_readme.txt").decode("utf-8")
            assert "True Stereo (2ch)" in readme
            assert "mode=music_action" in readme
            assert "music=scene_cue" in readme
            assert "music=film_score" in readme

        # Backup & Restore preserves & remaps BOTH style_config.music.media_id and scene.music_media_id!
        b_bytes, _manifest = build_film_backup_zip(pid)
        restored = restore_film_from_zip_bytes(b_bytes)
        r_pid = restored["project"]["id"]
        r_ws = client.get(f"/api/projects/{r_pid}").json()
        r_score_mid = r_ws["style_config"]["music"]["media_id"]
        assert r_score_mid and r_score_mid != uploaded_score_mid
        assert client.get(f"/api/media/{r_score_mid}").status_code == 200
        r_s2 = next(s for s in r_ws["scenes"] if s["scene_index"] == s2["scene_index"])
        assert r_s2["music_media_id"] and r_s2["music_media_id"] != s2_post["music_media_id"]
        assert client.get(f"/api/media/{r_s2['music_media_id']}").status_code == 200
        assert r_s2["audio_mode"] == "music_action"
        assert r_s2["music_source"] == "scene_cue"

        # Frontend music controls & CSS invariants present
        root = Path(__file__).resolve().parent.parent
        app_js = (root / "app" / "static" / "js" / "app.js").read_text(encoding="utf-8")
        styles_css = (root / "app" / "static" / "styles.css").read_text(encoding="utf-8")
        for sym in ("Generate Score", "Music + Action", "Download Stems (.zip)", "export-stems"):
            assert sym in app_js
        for cls in (".badge-music", ".style-music-card", ".music-preview-bar", ".scene-audio-mode-row"):
            assert cls in styles_css

        # Verify live-mode 3-tuple unpacking in BOTH generate_music_style_from_prompt and generate_scene_music
        from app.services import scene_studio as ss_mod
        from app.services import style_studio as st_mod

        monkeypatch.setenv("STUDIO_MOCK_MODE", "false")
        monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-for-unit")
        monkeypatch.setattr(
            st_mod.gemini_service,
            "generate_music",
            lambda *a, **kw: (valid_wav, "audio/wav", "[Intro] Warm strings"),
        )
        live_style_res = st_mod.generate_music_style_from_prompt(pid, prompt="Warm strings", instrumental=True)
        assert live_style_res["style_config"]["music"]["media_id"]
        assert live_style_res["style_config"]["music"]["lyrics_or_structure"] == "[Intro] Warm strings"

        live_scene_res = ss_mod.generate_scene_music(pid, s2["id"], prompt="Heroic chase", instrumental=True)
        assert live_scene_res["music_media_id"]
        assert live_scene_res["lyrics_or_structure"] == "[Intro] Warm strings"

        # Verify flagship audio model defaults, True Stereo L!=R separation, loudness calibration, and linked limiting
        from app.config import MODEL_MUSIC, MODEL_TTS, MODEL_TTS_FALLBACK, MODEL_VIDEO
        from app.models import GenerateSceneMusicRequest
        from app.services.assembler import (
            _calibrate_loudness_mono,
            _calibrate_loudness_stereo,
            _mix_scene_three_buses_stereo,
            _sum_three_stereo_buses_master,
        )

        assert MODEL_VIDEO == "gemini-omni-1.2-flash"
        assert MODEL_TTS == "gemini-3.8-flash-tts"
        assert MODEL_TTS_FALLBACK == "gemini-2.5-pro-tts"
        assert MODEL_MUSIC == "lyria-3-pro-preview"
        assert GenerateSceneMusicRequest().model_tier == "pro"
        assert 'let sceneCueTier = "pro";' in app_js

        n_st = AUDIO_SAMPLE_RATE * 2
        st_score_l = [0.40] * n_st
        st_score_r = [-0.20] * n_st
        st_tts = [0.35 if (AUDIO_SAMPLE_RATE // 4 <= i < AUDIO_SAMPLE_RATE) else 0.0 for i in range(n_st)]
        b1_s, b2_s, b3_s, mode_s, src_s = _mix_scene_three_buses_stereo(
            {"audio_mode": "narration", "music_source": "film_score"},
            clip_sample_count=n_st,
            ambient_stereo=([0.10] * n_st, [-0.05] * n_st),
            tts=st_tts,
            tts_offset=0,
            has_native_omni_narration=False,
            has_native_char_dialogue=False,
            film_score_stereo=(st_score_l, st_score_r),
            scene_cue_stereo=([], []),
            timeline_sample_cursor=0,
            ambient_duck_db=-14.0,
            music_gain_db=0.0,
            music_duck_db=-18.0,
        )
        assert mode_s == "narration" and src_s == "film_score"
        # True stereo separation preserved on both Bus 1 and Bus 3 (L != R) while Bus 2 narrator sits dead-center (L == R)
        assert b1_s[0][AUDIO_SAMPLE_RATE // 2] > 0.0 and b1_s[1][AUDIO_SAMPLE_RATE // 2] < 0.0
        assert b2_s[0][AUDIO_SAMPLE_RATE // 2] == b2_s[1][AUDIO_SAMPLE_RATE // 2] > 0.2
        assert b3_s[0][AUDIO_SAMPLE_RATE // 2] > 0.0 and b3_s[1][AUDIO_SAMPLE_RATE // 2] < 0.0
        assert abs(b3_s[0][AUDIO_SAMPLE_RATE // 2]) < abs(b3_s[0][int(AUDIO_SAMPLE_RATE * 1.8)])

        # Loudness calibration lifts quiet stereo tracks uniformly without altering L/R ratio
        cal_l, cal_r = _calibrate_loudness_stereo(([0.05] * 2400, [-0.025] * 2400))
        assert cal_l[100] > 0.075
        assert abs((cal_l[100] / cal_r[100]) - (-2.0)) < 1e-6
        assert _calibrate_loudness_mono([0.08] * 2400)[100] > 0.12

        # Stereo-linked master limiter preserves exact L/R ratio under loud peaks
        m_l, m_r = _sum_three_stereo_buses_master(([0.70], [0.35]), ([0.50], [0.25]), ([0.0], [0.0]))
        assert m_l[0] <= 0.98 and abs((m_l[0] / m_r[0]) - 2.0) < 1e-6


def test_pre_generation_multiview_analysis_grouping_and_backup_restore(isolated_skills_studio: Path):
    """Proactive pre-generation multi-view analysis splits Exterior+Interior & Closed+Open assets BEFORE rendering, groups them via view_group, routes scenes, and survives backup/restore."""
    import json

    from app.db import db
    from app.services.backup_service import build_film_backup_zip, restore_film_from_zip_bytes
    from app.services.planner import split_dual_perspective_blueprint_assets

    # 1. Scene-driven blueprint split attaches matching view_group metadata to both Exterior & Interior siblings
    scene_driven_bp = {
        "characters": [{"name": "Mira", "description": "Orbital engineer.", "visual_prompt": "Single portrait."}],
        "props": [
            {
                "name": "Starship Horizon",
                "description": "Weathered titanium orbital research vessel.",
                "visual_prompt": "Weathered titanium orbital shuttle with ceramic thermal tiles.",
            }
        ],
        "locations": [{"name": "Lunar Ridge", "description": "Cratered ridge.", "visual_prompt": "Empty lunar ridge."}],
        "scenes": [
            {
                "title": "Orbital Approach",
                "beat_summary": "Starship Horizon glides through orbit firing blue thrusters.",
                "action_prompt": "SEQUENCE: Single take. Shot 1 [0-5s]: Exterior view of Starship Horizon gliding across orbit.",
                "asset_names": ["Starship Horizon"],
            },
            {
                "title": "Bridge Telemetry",
                "beat_summary": "Mira checks the helm console inside the command bridge.",
                "action_prompt": "SEQUENCE: Single take. Shot 1 [0-5s]: Inside the cockpit bridge, Mira studies glowing dials.",
                "asset_names": ["Mira", "Starship Horizon"],
            },
        ],
    }
    split_bp = split_dual_perspective_blueprint_assets(scene_driven_bp)
    ext_item = next(p for p in split_bp["props"] if p["name"] == "Starship Horizon (Exterior)")
    int_item = next(l for l in split_bp["locations"] if l["name"] == "Starship Horizon (Interior)")
    assert ext_item["view_group"]["group_id"]
    assert ext_item["view_group"]["group_id"] == int_item["view_group"]["group_id"]
    assert ext_item["view_group"]["group_name"] == "Starship Horizon"
    assert ext_item["view_group"]["group_kind"] == "prop"
    assert ext_item["view_group"]["view_label"] == "Exterior"
    assert int_item["view_group"]["view_label"] == "Interior"
    assert split_bp["scenes"][0]["asset_names"] == ["Starship Horizon (Exterior)"]
    assert split_bp["scenes"][1]["asset_names"] == ["Mira", "Starship Horizon (Interior)"]

    # 2. End-to-end pre-generation split on BOTH single /generate and batch /generate-all + /generate-group + backup/restore
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        project = client.post(
            "/api/projects",
            headers=headers,
            json={"premise": "An inventor opens a sealed brass vault on an orbital station.", "skip_intake_questions": True},
        ).json()["project"]
        pid = project["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        # Add a multi-view prop (explicit exterior + interior) AND a simple single-view prop
        ship_a = client.post(
            f"/api/projects/{pid}/assets",
            headers=headers,
            json={
                "kind": "prop",
                "name": "Orbital Shuttle",
                "description": "Twin-thruster shuttle with exterior hull and interior cockpit seating.",
                "visual_prompt": "Twin-thruster orbital shuttle showing exterior and interior cockpit.",
            },
        ).json()["asset"]
        simple_a = client.post(
            f"/api/projects/{pid}/assets",
            headers=headers,
            json={
                "kind": "prop",
                "name": "Silver Compass",
                "description": "Engraved pocket compass on wooden tabletop.",
                "visual_prompt": "Isolated vintage silver pocket compass resting cleanly on neutral backdrop.",
            },
        ).json()["asset"]
        locket_a = client.post(
            f"/api/projects/{pid}/assets",
            headers=headers,
            json={
                "kind": "prop",
                "name": "Clockwork Locket",
                "description": "Engraved bronze locket shown closed and opened interior revealing a glowing star map.",
                "visual_prompt": "Bronze locket closed latch and opened interior star map.",
            },
        ).json()["asset"]

        # Link Orbital Shuttle to Scene 1 & Scene 2 before generating
        ws0 = client.get(f"/api/projects/{pid}").json()
        sc1, sc2 = ws0["scenes"][0], ws0["scenes"][1]
        db.update_scene(
            sc1["id"],
            title="Orbit Launch",
            action_prompt="Exterior shot of the orbital shuttle soaring outside above clouds.",
            asset_ids_json=json.dumps([ship_a["id"]]),
        )
        db.update_scene(
            sc2["id"],
            title="Cockpit Check",
            action_prompt="Inside the cockpit cabin, checking controls seated at the console.",
            asset_ids_json=json.dumps([ship_a["id"]]),
        )

        # 2A. Single /generate on Orbital Shuttle proactively splits BEFORE rendering and generates BOTH grouped views!
        r_gen_ship = client.post(
            f"/api/projects/{pid}/assets/{ship_a['id']}/generate",
            headers=headers,
            json={},
        )
        assert r_gen_ship.status_code == 200
        ship_job_id = r_gen_ship.json()["job"]["id"]
        done_ship = _wait_for(
            lambda: next(
                (j for j in client.get(f"/api/projects/{pid}").json()["jobs"] if j["id"] == ship_job_id and j["status"] in ("completed", "failed")),
                None,
            ),
            timeout_sec=15.0,
        )
        assert done_ship["status"] == "completed"
        ws_after_ship = client.get(f"/api/projects/{pid}").json()
        ship_views = [a for a in ws_after_ship["assets"] if (a.get("view_group") or {}).get("group_name") == "Orbital Shuttle"]
        assert len(ship_views) == 2
        assert ship_views[0]["view_group"]["group_id"] == ship_views[1]["view_group"]["group_id"]
        assert {v["view_group"]["view_label"] for v in ship_views} == {"Exterior", "Interior"}
        assert all(v.get("media_id") for v in ship_views)

        # Smart scene routing: exterior scene got Exterior, interior scene got Interior
        ext_id = next(v["id"] for v in ship_views if v["view_group"]["view_label"] == "Exterior")
        int_id = next(v["id"] for v in ship_views if v["view_group"]["view_label"] == "Interior")
        sc1_post = next(s for s in ws_after_ship["scenes"] if s["id"] == sc1["id"])
        sc2_post = next(s for s in ws_after_ship["scenes"] if s["id"] == sc2["id"])
        assert sc1_post["asset_ids"] == [ext_id]
        assert sc2_post["asset_ids"] == [int_id]

        # 2B. Batch /generate-all proactively splits Clockwork Locket (Closed + Open) while keeping Silver Compass 1 view!
        r_all = client.post(f"/api/projects/{pid}/assets/generate-all", headers=headers, json={})
        assert r_all.status_code == 200
        batch_id = r_all.json()["job"]["id"]
        done_batch = _wait_for(
            lambda: next(
                (j for j in client.get(f"/api/projects/{pid}").json()["jobs"] if j["id"] == batch_id and j["status"] in ("completed", "failed")),
                None,
            ),
            timeout_sec=20.0,
        )
        assert done_batch["status"] == "completed"
        ws_after_all = client.get(f"/api/projects/{pid}").json()
        locket_views = [a for a in ws_after_all["assets"] if (a.get("view_group") or {}).get("group_name") == "Clockwork Locket"]
        assert len(locket_views) == 2
        assert {v["view_group"]["view_label"] for v in locket_views} == {"Closed", "Open"}
        assert all(v.get("media_id") for v in locket_views)
        compass_row = next(a for a in ws_after_all["assets"] if a["id"] == simple_a["id"])
        assert compass_row.get("media_id")
        assert not (compass_row.get("view_group") or {}).get("group_id")
        assert (compass_row.get("view_group") or {}).get("single_view_verified") is True

        # 2C. Grouped card Regenerate endpoint (CSRF protected + regenerates all views cleanly)
        assert client.post(
            f"/api/projects/{pid}/assets/generate-group",
            json={"asset_ids": [ext_id, int_id]},
        ).status_code == 403
        r_grp = client.post(
            f"/api/projects/{pid}/assets/generate-group",
            headers=headers,
            json={"asset_ids": [ext_id, int_id]},
        )
        assert r_grp.status_code == 200
        grp_job_id = r_grp.json()["job"]["id"]
        done_grp = _wait_for(
            lambda: next(
                (j for j in client.get(f"/api/projects/{pid}").json()["jobs"] if j["id"] == grp_job_id and j["status"] in ("completed", "failed")),
                None,
            ),
            timeout_sec=15.0,
        )
        assert done_grp["status"] == "completed"

        # 2D. Backup & Restore preserves & remaps view_group.group_id cleanly so grouped cards stay grouped!
        orig_gid = ship_views[0]["view_group"]["group_id"]
        b_bytes, _manifest = build_film_backup_zip(pid)
        restored = restore_film_from_zip_bytes(b_bytes)
        r_ws = client.get(f"/api/projects/{restored['project']['id']}").json()
        r_ship_views = [a for a in r_ws["assets"] if (a.get("view_group") or {}).get("group_name") == "Orbital Shuttle"]
        assert len(r_ship_views) == 2
        r_gid = r_ship_views[0]["view_group"]["group_id"]
        assert r_gid and r_gid != orig_gid
        assert r_ship_views[1]["view_group"]["group_id"] == r_gid

        # 2E. Frontend grouped multi-view UI components & CSS present with zero unsafe DOM sinks
        root = Path(__file__).resolve().parent.parent
        app_js = (root / "app" / "static" / "js" / "app.js").read_text(encoding="utf-8")
        styles_css = (root / "app" / "static" / "styles.css").read_text(encoding="utf-8")
        for sym in ("groupStage3Assets", "buildGroupedMultiViewAssetCard", "openMultiViewGroupModal", "/assets/generate-group"):
            assert sym in app_js
        for cls in (".multi-view-grid-3", ".multi-view-count-chip"):
            assert cls in styles_css


def test_spoken_dialogue_performance_skill_tags_srt_and_timing():
    """Verify spoken-dialogue-performance skill loading, angle-bracket TTS tag normalization, pause-aware timing, clean SRT captions, and Omni tag stripping."""
    from app.services.assembler import build_srt_text
    from app.services.planner import BlueprintSceneItem
    from app.services.prompt_compiler import (
        compile_scene_prompt,
        compute_recommended_duration,
        estimate_vocal_tag_pause_sec,
        evaluate_narration_fit,
        normalize_tts_markup_tags,
        strip_vocal_markup_tags,
    )
    from app.services.skill_registry import (
        get_planner_skill_digest,
        get_spoken_dialogue_skill_text,
        get_style_suggestion_skill_ids,
    )

    skill_txt = get_spoken_dialogue_skill_text()
    assert "<short pause>" in skill_txt
    assert "<sigh>" in skill_txt
    assert "Breath Units" in skill_txt
    assert "spoken-dialogue-performance" in get_style_suggestion_skill_ids("audio")
    assert "Spoken Dialogue" in get_planner_skill_digest("science_fiction")

    # Square-bracket tags get normalized to empirically verified angle-bracket tags & adjacent tags collapse
    norm = normalize_tts_markup_tags(
        "[whispering] Out past Kepler... [short pause] [sigh] Helios-Nine drifts alone. [long pause] Forgotten."
    )
    assert "<whispering>" in norm
    assert "<short pause>" in norm
    assert "<long pause>" in norm
    assert "[" not in norm and "]" not in norm
    assert "<short pause> <sigh>" not in norm  # adjacent tags collapsed safely

    # Spoken-only stripping preserves clean punctuation and drops markup tags completely
    sample_narr = "Out past Kepler... <short pause> Helios-Nine drifts alone. <sigh> Silent. <long pause> Forgotten."
    stripped = strip_vocal_markup_tags(sample_narr)
    assert stripped == "Out past Kepler... Helios-Nine drifts alone. Silent. Forgotten."

    # Timing accounts for spoken words (8 words) PLUS real pause seconds (+0.45 + 0.45 + 1.0 = 1.9s)
    assert abs(estimate_vocal_tag_pause_sec(sample_narr) - 1.9) < 1e-6
    fit = evaluate_narration_fit(sample_narr, duration_sec=10)
    assert fit["word_count"] == 8
    assert fit["estimated_sec"] > round(8 / 1.95, 1) + 1.5
    assert compute_recommended_duration(sample_narr) >= 7

    # SRT subtitles MUST strip vocal tags cleanly
    srt = build_srt_text([{"duration_sec": 9, "audio_mode": "narration", "narration_text": sample_narr}])
    assert "<short pause>" not in srt and "<sigh>" not in srt and "<long pause>" not in srt
    assert "Out past Kepler... Helios-Nine drifts alone. Silent. Forgotten." in srt

    # Native Omni fallback mode strips <...> tags so Omni never reads XML-like tags aloud
    proj = {
        "id": "p1",
        "title": "Helios",
        "pacing_template": "science_fiction",
        "narrator_voice": "Enceladus",
        "narrator_style": "Hushed awe",
        "style_guide": {},
        "style_config": {"audio": {"narration_mode": "native_omni", "voice": "Enceladus", "prompt": "Hushed awe"}},
    }
    scene = {
        "id": "s1",
        "scene_index": 1,
        "title": "Vigil",
        "audio_mode": "narration",
        "duration_sec": 9,
        "narration_text": sample_narr,
        "narration_delivery": "Hushed close-mic wonder with subtle quiver",
        "action_prompt": "SEQUENCE: Single take. Shot 1 [0-9s]: Start frame: Station drifts. Action: Slow orbit. Ends on: Quiet.",
        "audio_prompt": "Low hull hum.",
        "asset_ids": [],
    }
    compiled = compile_scene_prompt(proj, scene, None, [], [])
    assert "<short pause>" not in compiled.compiled_prompt
    assert "<sigh>" not in compiled.compiled_prompt
    assert "Helios-Nine drifts alone." in compiled.compiled_prompt

    # BlueprintSceneItem carries per-scene narration_delivery
    item = BlueprintSceneItem(
        title="Vigil",
        beat_summary="Opening orbital drift.",
        narration_text=sample_narr,
        narration_delivery="Hushed close-mic wonder with faint vocal tremor",
        action_prompt="SEQUENCE: Single take.",
        audio_prompt="Quiet hum.",
        asset_names=[],
    )
    assert "tremor" in item.narration_delivery


def test_step5_audio_decode_zero_simd_padding_static(tmp_path: Path):
    """Verify PyAV s16 resampled frames strip FFmpeg SIMD line-size padding so Step 5 MP4/WAV & voice uploads have ZERO static clicks or length drift."""
    import array
    import math
    import wave

    import av

    from app.security import validate_and_store_audio_upload
    from app.services.assembler import (
        AUDIO_SAMPLE_RATE,
        _decode_audio_stereo_float,
        _read_audio_file_mono_float,
    )

    # 1. Pure 440Hz L / 554.37Hz R 2-second 44.1kHz stereo MP3 (triggers FFmpeg SIMD padding on every resampled frame!)
    mp3_path = tmp_path / "pure_sine.mp3"
    n_src = 44100 * 2
    with av.open(str(mp3_path), mode="w", format="mp3") as out:
        st = out.add_stream("libmp3lame", rate=44100)
        st.layout = "stereo"
        st.bit_rate = 192000
        res = av.AudioResampler(format="s16p", layout="stereo", rate=44100)
        for start in range(0, n_src, 1152):
            cnt = min(1152, n_src - start)
            pcm = array.array("h", [0]) * (cnt * 2)
            for i in range(cnt):
                t = (start + i) / 44100.0
                pcm[2 * i] = int(0.4 * math.sin(2 * math.pi * 440.0 * t) * 32767)
                pcm[2 * i + 1] = int(0.4 * math.sin(2 * math.pi * 554.37 * t) * 32767)
            fr = av.AudioFrame(format="s16", layout="stereo", samples=cnt)
            fr.sample_rate = 44100
            fr.pts = start
            fr.planes[0].update(pcm.tobytes())
            for rf in res.resample(fr):
                for pkt in st.encode(rf):
                    out.mux(pkt)
        for pkt in st.encode(None):
            out.mux(pkt)

    dec_l, dec_r = _decode_audio_stereo_float(mp3_path, AUDIO_SAMPLE_RATE)
    assert abs(len(dec_l) - AUDIO_SAMPLE_RATE * 2) <= 2500
    assert len(dec_l) == len(dec_r)
    expected_step_l = 0.4 * 2 * math.pi * 440.0 / AUDIO_SAMPLE_RATE
    big_jumps_l = sum(
        1 for i in range(2000, len(dec_l) - 2000) if abs(dec_l[i] - dec_l[i - 1]) > expected_step_l * 3.0
    )
    assert big_jumps_l == 0, f"Detected {big_jumps_l} static clicks in stereo PyAV decode!"

    # 2. Pure 300Hz 2-second 24kHz mono WAV (like Gemini 3.8 Flash TTS) -> 48kHz mono decode
    wav_path = tmp_path / "pure_tts.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        pcm24 = array.array("h", [int(0.5 * math.sin(2 * math.pi * 300.0 * i / 24000.0) * 32767) for i in range(48000)])
        wf.writeframes(pcm24.tobytes())

    dec_mono = _read_audio_file_mono_float(wav_path, AUDIO_SAMPLE_RATE)
    assert abs(len(dec_mono) - AUDIO_SAMPLE_RATE * 2) <= 1024
    expected_step_m = 0.5 * 2 * math.pi * 300.0 / AUDIO_SAMPLE_RATE
    big_jumps_m = sum(
        1 for i in range(2000, len(dec_mono) - 2000) if abs(dec_mono[i] - dec_mono[i - 1]) > expected_step_m * 3.0
    )
    assert big_jumps_m == 0, f"Detected {big_jumps_m} static clicks in mono PyAV decode!"

    # 3. Voice upload transcode in security.py also strips SIMD padding cleanly
    up_dir = tmp_path / "up"
    up_dir.mkdir()
    stored, mime, _sz, dur_s = validate_and_store_audio_upload(mp3_path.read_bytes(), "pure_sine.mp3", media_root=up_dir)
    assert mime == "audio/wav" and 1.8 <= dur_s <= 2.2
    with wave.open(str(up_dir / stored), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    up_pcm = array.array("h")
    up_pcm.frombytes(raw)
    up_f = [v / 32768.0 for v in up_pcm]
    # L+R downmix of 440Hz + 554Hz at 24kHz has max step <= ~0.06
    big_jumps_up = sum(1 for i in range(1000, len(up_f) - 1000) if abs(up_f[i] - up_f[i - 1]) > 0.16)
    assert big_jumps_up == 0, f"Detected {big_jumps_up} static clicks in uploaded audio transcode!"


def test_stitched_film_score_continues_across_scenes_when_offset_is_auto_minus_one():
    """Regression: SQLite's default music_offset_sec=-1.0 ('Auto') must advance Bus 3 continuously via timeline_sample_cursor, never restarting at 0:00."""
    from app.services.assembler import AUDIO_SAMPLE_RATE, _mix_scene_three_buses, _mix_scene_three_buses_stereo

    sr = AUDIO_SAMPLE_RATE
    # 3-second stepped film score: 0.1 in sec 0..1, 0.5 in sec 1..2, 0.9 in sec 2..3
    score_l = [0.1] * sr + [0.5] * sr + [0.9] * sr
    score_r = [0.15] * sr + [0.55] * sr + [0.95] * sr
    silence_stereo = ([0.0] * sr, [0.0] * sr)

    sc_auto = {"audio_mode": "music_action", "music_source": "film_score", "music_offset_sec": -1.0}
    sc_explicit_zero = {"audio_mode": "music_action", "music_source": "film_score", "music_offset_sec": 0.0}

    # Stereo mixer across 3 stitched scenes (timeline_sample_cursor = 0, sr, 2*sr)
    _, _, b3_s1, _, src1 = _mix_scene_three_buses_stereo(
        sc_auto, clip_sample_count=sr, ambient_stereo=silence_stereo, tts=[], tts_offset=0,
        has_native_omni_narration=False, has_native_char_dialogue=False,
        film_score_stereo=(score_l, score_r), scene_cue_stereo=([], []),
        timeline_sample_cursor=0, ambient_duck_db=-14.0, music_gain_db=0.0, music_duck_db=-17.0,
    )
    _, _, b3_s2, _, src2 = _mix_scene_three_buses_stereo(
        sc_auto, clip_sample_count=sr, ambient_stereo=silence_stereo, tts=[], tts_offset=0,
        has_native_omni_narration=False, has_native_char_dialogue=False,
        film_score_stereo=(score_l, score_r), scene_cue_stereo=([], []),
        timeline_sample_cursor=sr, ambient_duck_db=-14.0, music_gain_db=0.0, music_duck_db=-17.0,
    )
    _, _, b3_s3, _, src3 = _mix_scene_three_buses_stereo(
        sc_auto, clip_sample_count=sr, ambient_stereo=silence_stereo, tts=[], tts_offset=0,
        has_native_omni_narration=False, has_native_char_dialogue=False,
        film_score_stereo=(score_l, score_r), scene_cue_stereo=([], []),
        timeline_sample_cursor=2 * sr, ambient_duck_db=-14.0, music_gain_db=0.0, music_duck_db=-17.0,
    )
    assert (src1, src2, src3) == ("film_score", "film_score", "film_score")
    mid = sr // 2
    assert abs(b3_s1[0][mid] - 0.1) < 0.01
    assert abs(b3_s2[0][mid] - 0.5) < 0.01, f"Scene 2 restarted score instead of continuing! got {b3_s2[0][mid]}"
    assert abs(b3_s3[0][mid] - 0.9) < 0.01, f"Scene 3 restarted score instead of continuing! got {b3_s3[0][mid]}"
    assert abs(b3_s2[1][mid] - 0.55) < 0.01

    # Explicit 0.0 offset must still be honored when intentionally set
    _, _, b3_exp, _, _ = _mix_scene_three_buses_stereo(
        sc_explicit_zero, clip_sample_count=sr, ambient_stereo=silence_stereo, tts=[], tts_offset=0,
        has_native_omni_narration=False, has_native_char_dialogue=False,
        film_score_stereo=(score_l, score_r), scene_cue_stereo=([], []),
        timeline_sample_cursor=2 * sr, ambient_duck_db=-14.0, music_gain_db=0.0, music_duck_db=-17.0,
    )
    assert abs(b3_exp[0][mid] - 0.1) < 0.01

    # Mono helper also respects -1.0 -> timeline_sample_cursor
    _, _, b3_mono2, _, _ = _mix_scene_three_buses(
        sc_auto, clip_sample_count=sr, ambient=[0.0] * sr, tts=[], tts_offset=0,
        has_native_omni_narration=False, has_native_char_dialogue=False,
        film_score_samples=score_l, scene_cue_samples=[],
        timeline_sample_cursor=sr, ambient_duck_db=-14.0, music_gain_db=0.0, music_duck_db=-17.0,
    )
    assert abs(b3_mono2[mid] - 0.5) < 0.01


def test_prompt_compiler_strips_music_phrases_from_bus1_when_external_score_active():
    """When Step 5 overlays an external Lyria score, Omni Step 4 SOUND prompts must strip musical phrases so Bus 1 stays pure foley/dialogue."""
    proj = {
        "style_guide": {"visual_style": "35mm Renaissance cinema"},
        "style_config": {
            "visual": {"source_type": "prompt", "prompt": "35mm Renaissance cinema", "media_id": "m-sk"},
            "music": {"enabled": True, "media_id": "m-lyria-score"},
        },
    }
    sk = {"id": "sk", "kind": "style_key", "name": "Style Key", "description": "Look", "media_id": "m-sk"}

    sc1 = {
        "duration_sec": 10,
        "audio_mode": "narration",
        "music_source": "film_score",
        "narration_text": "In fair Verona, two proud houses nurse a grudge.",
        "action_prompt": "Slow dolly across a candlelit ballroom.",
        "audio_prompt": "Warm hushed ballroom murmur, rustling silk fabrics, and the soft crackle of flickering chandeliers beneath a delicate lute melody.",
    }
    cp1 = compile_scene_prompt(proj, sc1, sk, [], []).compiled_prompt
    tl1 = next(ln for ln in cp1.splitlines() if ln.startswith("- Audio timeline"))
    assert "ballroom murmur" in tl1 and "flickering chandeliers" in tl1
    assert "lute" not in tl1.lower() and "melody" not in tl1.lower()
    assert "ZERO VIDEO MUSIC" in cp1

    sc13 = {
        "duration_sec": 10,
        "audio_mode": "narration",
        "music_source": "film_score",
        "narration_text": "A glooming peace this morning with it brings.",
        "action_prompt": "Slow pull-back inside the vaulted crypt arches.",
        "audio_prompt": "Distant soft morning breeze through high stone arches fading into a final mournful cello note.",
    }
    cp13 = compile_scene_prompt(proj, sc13, sk, [], []).compiled_prompt
    tl13 = next(ln for ln in cp13.splitlines() if ln.startswith("- Audio timeline"))
    assert "morning breeze" in tl13
    assert "cello" not in tl13.lower() and "mournful" not in tl13.lower()





















