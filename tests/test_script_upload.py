"""Security & E2E tests for StoryCraft script uploads (.txt, .md, .fountain, .docx, .fdx)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db as db_module
from app.main import app
from app.services.script_parser import MAX_SCRIPT_UPLOAD_BYTES


@pytest.fixture
def isolated_script_studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GCS_BUCKET_NAME", raising=False)

    test_db = tmp_path / "test_script_upload.db"
    test_media = tmp_path / "media"
    test_media.mkdir()

    monkeypatch.setattr(db_module.db, "db_path", test_db)
    monkeypatch.setattr(config, "MEDIA_DIR", test_media)
    import app.routers.media as media_router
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
    monkeypatch.setattr(bak_mod, "get_media_storage", local_store)
    sec_mod.rate_limiter._hits.clear()

    db_module.db.init()
    return tmp_path


def _make_docx_bytes(paragraphs: list[str], extra_entry: tuple[str, bytes] | None = None, raw_xml: bytes | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        if raw_xml is not None:
            xml_bytes = raw_xml
        else:
            p_xml = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
            xml_bytes = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                f"<w:body>{p_xml}</w:body></w:document>"
            ).encode("utf-8")
        zf.writestr("word/document.xml", xml_bytes)
        if extra_entry:
            zf.writestr(extra_entry[0], extra_entry[1])
    return buf.getvalue()


def test_parse_and_adapt_uploaded_scripts_all_formats(isolated_script_studio: Path):
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # 1. Fountain / Markdown plain-text script
        fountain = (
            "Title: The Clockmaker's Sparrow\n\n"
            "INT. CLOCKWORK ATTIC - DAWN\n"
            "Dust motes drift over brass gears as Mina winds a tiny mechanical sparrow.\n\n"
            "EXT. RAINY ROOFTOPS - MORNING\n"
            "The copper sparrow leaps from the windowsill and glides across the misty bells.\n\n"
            "INT. TOWN SQUARE - SUNRISE\n"
            "Children look up in wonder as the chime rings across the cobblestones.\n"
        ).encode("utf-8")
        r_f = client.post(
            "/api/projects/parse-script",
            headers=headers,
            files={"file": ("clockmaker_sparrow.fountain", fountain, "text/plain")},
        )
        assert r_f.status_code == 200
        parsed_f = r_f.json()
        assert parsed_f["format"] == "fountain"
        assert parsed_f["suggested_title"] == "The Clockmaker's Sparrow"
        assert parsed_f["estimated_scenes"] == 3
        assert parsed_f["word_count"] > 30

        # 2. Create project using ONLY the uploaded script (empty premise auto-populated)
        r_proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "",
                "source_script": parsed_f["text"],
                "script_filename": parsed_f["filename"],
                "title": parsed_f["suggested_title"],
                "skip_intake_questions": True,
            },
        )
        assert r_proj.status_code == 200
        proj = r_proj.json()["project"]
        pid = proj["id"]
        assert proj["source_script"] == parsed_f["text"]
        assert proj["script_filename"] == "clockmaker_sparrow.fountain"

        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200
        ws = client.get(f"/api/projects/{pid}").json()
        assert len(ws["scenes"]) >= 3
        all_narr = " ".join(s["narration_text"] for s in ws["scenes"])
        assert "Mina winds a tiny mechanical sparrow" in all_narr
        assert "copper sparrow leaps" in all_narr

        # 3. Backup & Restore preserves uploaded script cleanly
        r_bak = client.post(f"/api/projects/{pid}/save", headers=headers, json={"label": "with-script"})
        assert r_bak.status_code == 200
        bid = r_bak.json()["backup"]["id"]
        r_rec = client.post(f"/api/projects/backups/{bid}/restore", headers=headers, json={})
        assert r_rec.status_code == 200
        rec_proj = r_rec.json()["project"]
        assert rec_proj["source_script"] == parsed_f["text"]
        assert rec_proj["script_filename"] == "clockmaker_sparrow.fountain"

        # 4. Upload a DOCX script onto an existing project to replace & adapt its storyboard
        docx_bytes = _make_docx_bytes(
            [
                "Title: Paper Lantern Harbor",
                "SCENE 1: A boy folds an amber paper lantern beside a wooden pier.",
                "SCENE 2: The evening breeze lifts the warm lantern over calm dark water.",
                "SCENE 3: Dozens of glowing lanterns reflect like stars across the bay.",
            ]
        )
        r_up = client.post(
            f"/api/projects/{pid}/upload-script",
            headers=headers,
            files={"file": ("lantern_harbor.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        )
        assert r_up.status_code == 200
        assert r_up.json()["script"]["format"] == "docx"
        ws2 = client.get(f"/api/projects/{pid}").json()
        assert ws2["project"]["script_filename"] == "lantern_harbor.docx"
        narr2 = " ".join(s["narration_text"] for s in ws2["scenes"])
        assert "amber paper lantern" in narr2

        # 5. Parse Final Draft (.fdx) XML screenplay
        fdx_xml = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<FinalDraft DocumentType="Script" Version="4"><Content>'
            b'<Paragraph Type="Scene Heading"><Text>EXT. FOREST TRAIL - DAY</Text></Paragraph>'
            b'<Paragraph Type="Action"><Text>A golden fox pauses beside a mossy boulder as pine needles sway in the breeze.</Text></Paragraph>'
            b'<Paragraph Type="Scene Heading"><Text>EXT. SUNLIT CLEARING - DAY</Text></Paragraph>'
            b'<Paragraph Type="Action"><Text>The fox steps cleanly into warm morning light and listens to a distant waterfall.</Text></Paragraph>'
            b"</Content></FinalDraft>"
        )
        r_fdx = client.post(
            "/api/projects/parse-script",
            headers=headers,
            files={"file": ("golden_fox.fdx", fdx_xml, "application/xml")},
        )
        assert r_fdx.status_code == 200
        assert r_fdx.json()["format"] == "fdx"
        assert "golden fox pauses" in r_fdx.json()["text"]


def test_script_upload_security_controls(isolated_script_studio: Path):
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        valid_txt = b"SCENE 1: A quiet lighthouse stands against crashing Atlantic waves."

        # 1. CSRF required on parse-script
        assert (
            client.post("/api/projects/parse-script", files={"file": ("ok.txt", valid_txt, "text/plain")}).status_code
            == 403
        )

        # 2. Disallowed extension (.html, .svg, .exe) rejected
        for bad_name in ("evil.html", "payload.svg", "malware.exe"):
            r = client.post(
                "/api/projects/parse-script",
                headers=headers,
                files={"file": (bad_name, b"<script>alert(1)</script> enough text here", "text/plain")},
            )
            assert r.status_code == 400

        # 3. Binary payload disguised as .txt rejected
        r_bin = client.post(
            "/api/projects/parse-script",
            headers=headers,
            files={"file": ("fake.txt", b"ELF\x00\x00binary content payload here", "text/plain")},
        )
        assert r_bin.status_code == 400

        # 4. Oversized script (> 2 MB) rejected with 413
        r_big = client.post(
            "/api/projects/parse-script",
            headers=headers,
            files={"file": ("huge.txt", b"A" * (MAX_SCRIPT_UPLOAD_BYTES + 100), "text/plain")},
        )
        assert r_big.status_code == 413

        # 5. Path traversal filename sanitized to clean basename
        r_trav = client.post(
            "/api/projects/parse-script",
            headers=headers,
            files={"file": ("../../../etc/secret_script.txt", valid_txt, "text/plain")},
        )
        assert r_trav.status_code == 200
        assert r_trav.json()["filename"] == "secret_script.txt"
        assert ".." not in r_trav.json()["filename"]

        # 6. DOCX zip-slip entry rejected
        zip_slip_docx = _make_docx_bytes(["Valid script text inside docx."], extra_entry=("../pwn.txt", b"bad"))
        r_zs = client.post(
            "/api/projects/parse-script",
            headers=headers,
            files={"file": ("slip.docx", zip_slip_docx, "application/octet-stream")},
        )
        assert r_zs.status_code == 400

        # 7. XXE / DTD entity attack in DOCX rejected before XML parsing
        xxe_xml = (
            b'<?xml version="1.0"?>'
            b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
            b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            b"<w:body><w:p><w:r><w:t>&xxe;</w:t></w:r></w:p></w:body></w:document>"
        )
        xxe_docx = _make_docx_bytes([], raw_xml=xxe_xml)
        r_xxe_docx = client.post(
            "/api/projects/parse-script",
            headers=headers,
            files={"file": ("xxe.docx", xxe_docx, "application/octet-stream")},
        )
        assert r_xxe_docx.status_code == 400

        # 8. XXE / DTD entity attack in .fdx rejected before XML parsing
        xxe_fdx = (
            b'<?xml version="1.0"?>'
            b'<!DOCTYPE FinalDraft [<!ENTITY lol "lololol">]>'
            b"<FinalDraft><Content><Paragraph><Text>&lol;</Text></Paragraph></Content></FinalDraft>"
        )
        r_xxe_fdx = client.post(
            "/api/projects/parse-script",
            headers=headers,
            files={"file": ("xxe.fdx", xxe_fdx, "application/xml")},
        )
        assert r_xxe_fdx.status_code == 400

        # 9. Frontend XSS guard: confirm zero DOM innerHTML/outerHTML usage in app.js
        app_js = (Path(__file__).resolve().parent.parent / "app" / "static" / "js" / "app.js").read_text(encoding="utf-8")
        assert ".innerHTML" not in app_js
        assert ".outerHTML" not in app_js


def test_long_script_pasted_directly_into_premise_auto_promotes_to_source_script(isolated_script_studio: Path):
    """Pasting a multi-scene 3,500+ char script straight into the main story box must succeed (no 422) and promote to source_script."""
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}
        long_script = (
            "Key Takeaway\n\n"
            "Google Cloud Workflows orchestrates complex service chains by acting as a central state machine.\n\n"
            "Scene 1: The Broken Pipeline (0:00 - 0:15)\n"
            "Visual Graphic: An animated web of microservices dropping packets.\n"
            "Voiceover Script: In modern cloud architectures, applications rely on dozens of separate APIs.\n\n"
            "Scene 2: Introducing Workflows (0:15 - 0:35)\n"
            "Visual Graphic: The chaotic web snaps into a clean vertical flowchart.\n"
            "Voiceover Script: Enter Google Cloud Workflows, a serverless stateful orchestration engine.\n\n"
            "Scene 3: Resiliency in Action (0:35 - 0:60)\n"
            "Visual Graphic: A step flashes amber, pauses, retries, and turns green.\n"
            "Voiceover Script: Workflows automatically retries failed calls with exponential backoff.\n\n"
        ) * 3  # ~2,500+ chars (well over the old 1,200 char limit)
        assert len(long_script) > 2000

        r = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": long_script,
                "pacing_template": "faceless_2d_explainer",
                "target_duration_sec": 90,
                "skip_intake_questions": True,
            },
        )
        assert r.status_code == 200, r.text
        proj = r.json()["project"]
        assert proj["source_script"] == long_script.strip()
        assert proj["script_filename"] == "Pasted Script"
        assert len(proj["premise"]) <= 365
        assert client.post(f"/api/projects/{proj['id']}/blueprint", headers=headers, json={"answers": {}}).status_code == 200


def test_13_scene_scifi_script_preserves_all_13_scenes_and_auto_detects_details(isolated_script_studio: Path):
    """Uploading or pasting a 13-scene sci-fi script must auto-detect Science Fiction, scale duration, and keep all 13 scenes (never compress to 6)."""
    from app.services.prompt_compiler import strip_vocal_markup_tags
    from app.services.script_parser import infer_script_metadata_heuristic

    examples_dir = Path(__file__).resolve().parent.parent / "examples" / "scripts"
    expected_playbooks = {
        "01_motion_graphics.txt": "faceless_2d_explainer",
        "02_screencast.txt": "app_promo_remix",
        "03_whiteboard.txt": "faceless_2d_explainer",
        "04_vlog_talking_head.txt": "microdrama_series",
        "05_scifi.txt": "science_fiction",
        "06_documentary.txt": "historical_mini_doc",
        "07_thriller.txt": "microdrama_series",
        "08_romeo_and_juliet.txt": "microdrama_series",
    }

    # Verify all 8 reformatted example scripts parse cleanly with 13 scenes and <=20 spoken narration words per scene
    for fname, exp_tpl in expected_playbooks.items():
        path = examples_dir / fname
        assert path.is_file(), f"Missing reformatted script: {path}"
        raw_text = path.read_text(encoding="utf-8")
        intel = infer_script_metadata_heuristic(raw_text, fname)
        assert intel["explicit_scene_count"] == 13, f"{fname} expected 13 scenes, got {intel['explicit_scene_count']}"
        assert intel["suggested_pacing_template"] == exp_tpl, f"{fname} expected {exp_tpl}, got {intel['suggested_pacing_template']}"
        for ln in raw_text.splitlines():
            if ln.startswith("NARRATION:"):
                spoken = strip_vocal_markup_tags(ln.split(":", 1)[1].strip())
                wc = len(spoken.split())
                assert wc <= 20, f"{fname} narration over 20 spoken words ({wc}): {spoken}"

    scifi_path = examples_dir / "05_scifi.txt"
    scifi_bytes = scifi_path.read_bytes()

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # 1. /parse-script auto-detects Science Fiction + 13 scenes + ~130s duration
        r_parse = client.post(
            "/api/projects/parse-script",
            headers=headers,
            files={"file": ("05_scifi.txt", scifi_bytes, "text/plain")},
        )
        assert r_parse.status_code == 200, r_parse.text
        parsed = r_parse.json()
        assert parsed["explicit_scene_count"] == 13
        assert parsed["estimated_scenes"] == 13
        assert parsed["suggested_pacing_template"] == "science_fiction"
        assert parsed["suggested_duration_sec"] == 130
        assert "Sci-fi" in parsed["suggested_audience"]

        # 2. /analyze-script works identically for pasted text
        r_an = client.post(
            "/api/projects/analyze-script",
            headers=headers,
            json={"text": parsed["text"], "filename": "Pasted Script"},
        )
        assert r_an.status_code == 200, r_an.text
        assert r_an.json()["suggested_pacing_template"] == "science_fiction"
        assert r_an.json()["explicit_scene_count"] == 13

        # 3. Creating a project with default 60s / historical_mini_doc STILL auto-detects science_fiction, 130s, and builds ALL 13 scenes
        r_create = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": "",
                "source_script": parsed["text"],
                "script_filename": "05_scifi.txt",
                "target_duration_sec": 60,
                "pacing_template": "historical_mini_doc",
                "skip_intake_questions": True,
            },
        )
        assert r_create.status_code == 200, r_create.text
        proj = r_create.json()["project"]
        assert proj["pacing_template"] == "science_fiction"
        assert proj["target_duration_sec"] == 130

        r_bp = client.post(f"/api/projects/{proj['id']}/blueprint", headers=headers, json={"answers": {}})
        assert r_bp.status_code == 200, r_bp.text
        scenes = r_bp.json()["scenes"]
        assert len(scenes) == 13, f"Expected all 13 scripted scenes preserved, got {len(scenes)}"
        assert proj["narrator_voice"] == "Alnilam"


def test_pipe_scene_headings_runtime_and_word_boundary_genre_detection():
    """Pipe-styled scene headers, explicit runtime headers, and word-boundary genre matching must all parse cleanly."""
    from app.services.script_parser import infer_script_metadata_heuristic

    vox_script = (
        "TITLE: Why The Cloud Lives Underwater\n"
        "TARGET RUNTIME: 2:00 (120 seconds)\n"
        "TONE & STYLE: Crisp investigative documentary (Vox / Veritasium style)\n\n"
        "SCENE 1 | 0:00 - 0:20 | THE HOOK\n"
        "VISUAL: Paper-collage satellite zooms into the North Atlantic ocean floor.\n"
        "NARRATION: Almost all global internet traffic runs through cables on the seabed.\n\n"
        "SCENE 2 | 0:20 - 0:40 | THE CABLE\n"
        "VISUAL: Cross-cut diagrams show optical glass fibers wrapped in copper.\n"
        "NARRATION: Each strand carries terabits of light pulses every second.\n\n"
        "SCENE 3 | 0:40 - 1:00 | THE SHIPS\n"
        "VISUAL: Cable-laying ship glides through slate-gray ocean swells.\n"
        "NARRATION: Specialized vessels spool thousands of miles across abyssal plains.\n\n"
        "SCENE 4 | 1:00 - 1:20 | THE LANDING\n"
        "VISUAL: Conduit rises onto a misty coastal beach into a grey station.\n"
        "NARRATION: Quiet beach sheds connect whole continents in milliseconds.\n\n"
        "SCENE 5 | 1:20 - 1:40 | THE RISK\n"
        "VISUAL: Ship anchor drags near an armored seabed cable.\n"
        "NARRATION: Repair crews scramble whenever fishing trawlers snag a trunk line.\n\n"
        "SCENE 6 | 1:40 - 2:00 | THE TAKEAWAY\n"
        "VISUAL: Glowing map of subsea networks pulses beneath blue oceans.\n"
        "NARRATION: The cloud isn't in the sky — it rests on the ocean floor.\n\n"
        "MUSIC CUE SUMMARY\n"
        "Scene 1 | 0:00 - 0:20 | Plucky marimba\n"
        "Scene 2 | 0:20 - 0:40 | Warm pulse\n"
    )
    vox_meta = infer_script_metadata_heuristic(vox_script, "cloud_ocean.txt")
    assert vox_meta["explicit_scene_count"] == 6
    assert vox_meta["suggested_pacing_template"] == "vox_collage_doc"
    assert vox_meta["suggested_duration_sec"] == 120
    assert vox_meta["detected_runtime_sec"] == 120

    hero_script = (
        "TITLE: Cold Pizza & Hot Alarms\n"
        "Run Time: Exactly 2 Minutes\n\n"
        "A tired masked superhero sits on a rain-slicked rooftop holding a cold slice of pizza. "
        "His mechanical web-launcher clicks quietly as sirens echo across Manhattan rooftops. "
        "Like a classic comic book graphic novel vigilante, he leaps into the neon storm.\n"
    )
    hero_meta = infer_script_metadata_heuristic(hero_script, "hero.txt")
    assert hero_meta["suggested_pacing_template"] == "comic_panel_storyboard"
    assert hero_meta["suggested_pacing_template"] != "anime_character_action"
    assert hero_meta["detected_runtime_sec"] == 120
    assert hero_meta["suggested_duration_sec"] == 120


def test_live_llm_compression_guard_enforces_all_13_scenes(isolated_script_studio: Path, monkeypatch):
    """Even when live Gemini lazily compresses a 13-scene script into 6 scenes, _enforce_script_scene_count guarantees all 13."""
    from app.services import gemini_client, planner
    from app.services.planner import (
        BlueprintAssetItem,
        BlueprintSceneItem,
        BlueprintStyleGuide,
        ScriptScenesExpansionResponse,
        StoryBlueprintResponse,
    )

    scifi_text = (Path(__file__).resolve().parent.parent / "examples" / "scripts" / "05_scifi.txt").read_text(encoding="utf-8")

    # Simulate a lazy live LLM returning only 6 scenes on pass 1 AND only 6 scenes on pass 2!
    def _fake_scene(i: int) -> BlueprintSceneItem:
        return BlueprintSceneItem(
            title=f"Compressed Beat {i}",
            beat_summary=f"Summary {i}",
            narration_text="",
            action_prompt=f"SEQUENCE: 10s take.\nShot 1 [0-10s]: Start frame: Comms bay. Action: Commander checks telemetry {i}. Ends on: Hold.",
            audio_prompt="Low station hum.",
            audio_mode="ambient_only",
            asset_names=["Comms Bay (Interior)", "Commander Mara Chen"],
        )

    calls: list[str] = []

    def _fake_generate_structured(prompt: str, schema_cls, **kwargs):
        calls.append(schema_cls.__name__)
        if schema_cls is StoryBlueprintResponse:
            return StoryBlueprintResponse(
                title="SIGNAL FROM KEPLER-442",
                style_guide=BlueprintStyleGuide(
                    visual_style="65mm hard sci-fi cinema",
                    color_palette="Weathered titanium and cyan console glow",
                    lighting="Practical cyan and amber instrument glow",
                    camera_language="Slow stately orbital dolly glides",
                    narrator_tone="Grounded mission-log gravity",
                    style_key_prompt="65mm anamorphic hard sci-fi orbital station interior with weathered titanium and cyan glow",
                    music_score_prompt="Atmospheric hard sci-fi score at 84 BPM",
                ),
                characters=[
                    BlueprintAssetItem(
                        name="Commander Mara Chen",
                        description="38-year-old flight commander in navy-slate orbital flight suit",
                        visual_prompt="Portrait of Commander Mara Chen in weathered navy-slate flight suit",
                    )
                ],
                props=[
                    BlueprintAssetItem(
                        name="Helios-9 Comms Console",
                        description="Brushed titanium telemetry desk",
                        visual_prompt="Isolated brushed titanium telemetry desk on dark backdrop",
                    )
                ],
                locations=[
                    BlueprintAssetItem(
                        name="Comms Bay (Interior)",
                        description="Dim eye-level orbital workstation interior",
                        visual_prompt="Eye-level interior of dim orbital comms bay, unoccupied",
                    ),
                    BlueprintAssetItem(
                        name="Observation Deck (Interior)",
                        description="Wide viewport deck facing exoplanet",
                        visual_prompt="Eye-level interior of orbital observation deck, unoccupied",
                    ),
                ],
                scenes=[_fake_scene(i) for i in range(1, 7)],  # ONLY 6 scenes instead of 13!
            )
        if schema_cls is ScriptScenesExpansionResponse:
            return ScriptScenesExpansionResponse(scenes=[_fake_scene(i) for i in range(1, 7)])
        raise AssertionError(f"Unexpected schema call: {schema_cls}")

    monkeypatch.setattr(gemini_client.gemini_service, "generate_structured", _fake_generate_structured)

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # Paste full 13-scene sci-fi script directly into `premise` (like users do in the hero pitch box)
        r_create = client.post(
            "/api/projects",
            headers=headers,
            json={
                "premise": scifi_text,
                "skip_intake_questions": True,
            },
        )
        assert r_create.status_code == 200, r_create.text
        proj = r_create.json()["project"]
        assert proj["pacing_template"] == "science_fiction"
        assert proj["target_duration_sec"] == 130
        assert proj["narrator_voice"] == "Alnilam"
        assert "Sci-fi" in proj["audience"]
        assert len(proj["premise"]) <= 360
        assert "orbital station commander" in proj["premise"].lower()

        # Flip to live mode just for build_and_persist_blueprint so our monkeypatched lazy LLM runs
        monkeypatch.setenv("STUDIO_MOCK_MODE", "false")
        monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-for-mocked-llm")
        try:
            bp_res = planner.build_and_persist_blueprint(proj["id"], {})
        finally:
            monkeypatch.setenv("STUDIO_MOCK_MODE", "true")

        assert "StoryBlueprintResponse" in calls
        assert "ScriptScenesExpansionResponse" in calls
        assert len(bp_res["scenes"]) == 13, f"Expected hard 1-to-1 enforcement of 13 scenes, got {len(bp_res['scenes'])}"


def test_modify_project_script_inline_save_only_and_readapt(isolated_script_studio: Path):
    """Step 1 inline script modification supports Save Script Only (preserving scenes) and Save & Re-adapt Storyboard with strict sanitization."""
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        initial_script = (
            "SCENE 1: THE HARBOR\n"
            "NARRATOR (V.O.): Fog drapes the wooden piers at dawn.\n\n"
            "SCENE 2: THE COMPASS\n"
            "NARRATOR (V.O.): Elena lifts a brass compass from the weathered crate.\n"
        )
        r_create = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Harbor Script Film",
                "premise": "Elena discovers a brass compass at dawn.",
                "source_script": initial_script,
                "script_filename": "harbor_v1.txt",
                "skip_intake_questions": True,
            },
        )
        assert r_create.status_code == 200, r_create.text
        proj_id = r_create.json()["project"]["id"]

        # Build initial storyboard
        r_bp = client.post(f"/api/projects/{proj_id}/blueprint", headers=headers, json={"answers": {}})
        assert r_bp.status_code == 200, r_bp.text
        orig_scenes = r_bp.json()["scenes"]
        assert len(orig_scenes) >= 2
        orig_scene_ids = [s["id"] for s in orig_scenes]

        # 1. Save Script Only: preserves existing scenes, strips path traversal + control chars
        tweaked_script = initial_script + "\nSCENE 3: THE DEPARTURE\nNARRATOR (V.O.): Sails catch the \x00cold harbor wind.\n"
        r_save = client.post(
            f"/api/projects/{proj_id}/script",
            headers=headers,
            json={
                "source_script": tweaked_script,
                "script_filename": "../../unsafe/harbor_v2.txt",
                "rebuild_storyboard": False,
            },
        )
        assert r_save.status_code == 200, r_save.text
        save_data = r_save.json()
        assert save_data["rebuilt"] is False
        assert save_data["script"]["filename"] == "harbor_v2.txt"
        assert "\x00" not in save_data["project"]["source_script"]
        assert "THE DEPARTURE" in save_data["project"]["source_script"]

        ws_after_save = client.get(f"/api/projects/{proj_id}").json()
        assert [s["id"] for s in ws_after_save["scenes"]] == orig_scene_ids

        # 2. Save & Re-adapt Storyboard: rebuilds scenes from modified 4-scene script
        expanded_script = (
            tweaked_script
            + "\nSCENE 4: THE OPEN SEA\n"
            + "NARRATOR (V.O.): Beyond the lighthouse, the needle finally locks due north.\n"
        )
        r_adapt = client.post(
            f"/api/projects/{proj_id}/script",
            headers=headers,
            json={
                "source_script": expanded_script,
                "script_filename": "harbor_v3.txt",
                "rebuild_storyboard": True,
            },
        )
        assert r_adapt.status_code == 200, r_adapt.text
        adapt_data = r_adapt.json()
        assert adapt_data["rebuilt"] is True
        assert adapt_data["script"]["filename"] == "harbor_v3.txt"
        assert adapt_data["script"]["explicit_scene_count"] == 4
        assert len(adapt_data["scenes"]) == 4
        assert [s["id"] for s in adapt_data["scenes"]] != orig_scene_ids

        # 3. Validation guards: reject too-short script & missing CSRF
        r_short = client.post(
            f"/api/projects/{proj_id}/script",
            headers=headers,
            json={"source_script": "too short", "rebuild_storyboard": False},
        )
        assert r_short.status_code == 422

        r_only_ctrl = client.post(
            f"/api/projects/{proj_id}/script",
            headers=headers,
            json={"source_script": "hi" + ("\x00" * 20), "rebuild_storyboard": False},
        )
        assert r_only_ctrl.status_code == 400




