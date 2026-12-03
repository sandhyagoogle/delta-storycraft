"""End-to-end and security tests for Full-Film Save, Portable .zip Export, and Film Recovery."""

from __future__ import annotations

import io
import json
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, db as db_module
from app.main import app


@pytest.fixture
def isolated_backup_studio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GCS_BUCKET_NAME", raising=False)

    test_db = tmp_path / "test_backup.db"
    test_media = tmp_path / "media"
    test_backups = tmp_path / "backups"
    test_media.mkdir()
    test_backups.mkdir()

    monkeypatch.setattr(db_module.db, "db_path", test_db)
    monkeypatch.setattr(config, "MEDIA_DIR", test_media)
    monkeypatch.setattr(config, "BACKUPS_DIR", test_backups)

    import app.routers.media as media_router
    import app.routers.projects as projects_router
    import app.security as sec_mod
    import app.services.asset_foundry as af_mod
    import app.services.backup_service as backup_mod
    import app.services.scene_studio as scene_mod
    import app.services.storage as storage_mod
    import app.services.style_studio as style_mod

    local_store = lambda: storage_mod.LocalMediaStorage(root=test_media, backups_root=test_backups)
    monkeypatch.setattr(sec_mod, "MEDIA_DIR", test_media)
    monkeypatch.setattr(storage_mod, "MEDIA_DIR", test_media)
    monkeypatch.setattr(storage_mod, "BACKUPS_DIR", test_backups)
    monkeypatch.setattr(storage_mod, "get_media_storage", local_store)
    monkeypatch.setattr(af_mod, "get_media_storage", local_store)
    monkeypatch.setattr(style_mod, "get_media_storage", local_store)
    monkeypatch.setattr(scene_mod, "get_media_storage", local_store)
    monkeypatch.setattr(backup_mod, "get_media_storage", local_store)
    monkeypatch.setattr(projects_router, "get_media_storage", local_store)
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
        time.sleep(0.15)
    raise AssertionError(f"Timed out waiting for condition; last={last}")


def test_full_film_save_delete_and_recover_from_vault_and_zip(isolated_backup_studio: Path):
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # 1. Create a project, blueprint, render 1 scene + TTS, and assemble a final film MP4 + SRT
        project = client.post(
            "/api/projects",
            headers=headers,
            json={"premise": "A clockmaker builds a singing brass bird.", "skip_intake_questions": True},
        ).json()["project"]
        pid = project["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws = client.get(f"/api/projects/{pid}").json()
        scene1 = ws["scenes"][0]
        assert client.post(f"/api/projects/{pid}/scenes/{scene1['id']}/generate", headers=headers, json={}).status_code == 200
        _wait_for(
            lambda: next(
                (s for s in client.get(f"/api/projects/{pid}").json()["scenes"] if s["id"] == scene1["id"] and s["video_media_id"]),
                None,
            )
        )
        assert client.post(f"/api/projects/{pid}/assemble", headers=headers, json={}).status_code == 200
        def _assembled():
            w = client.get(f"/api/projects/{pid}").json()
            return w if w["project"].get("final_video_media_id") else None

        ws_assembled = _wait_for(_assembled)
        assert ws_assembled["project"]["final_video_media_id"] is not None
        assert ws_assembled["project"]["final_srt_media_id"] is not None

        # 2. CSRF enforcement on save
        assert client.post(f"/api/projects/{pid}/save", json={}).status_code == 403

        # 3. Save complete film backup to Vault
        r_save = client.post(f"/api/projects/{pid}/save", headers=headers, json={"label": "Director Cut v1"})
        assert r_save.status_code == 200
        backup = r_save.json()["backup"]
        bid = backup["id"]
        assert backup["has_final_video"] is True
        assert backup["rendered_scene_count"] >= 1
        assert backup["byte_size"] > 1000

        # 4. Download saved backup .zip and verify secure headers
        r_dl = client.get(f"/api/projects/backups/{bid}/download")
        assert r_dl.status_code == 200
        assert r_dl.headers["content-type"] == "application/zip"
        assert "attachment; filename=" in r_dl.headers["content-disposition"]
        assert r_dl.headers["x-content-type-options"] == "nosniff"
        exported_zip_bytes = r_dl.content
        assert exported_zip_bytes[:4] == b"PK\x03\x04"

        # 5. Delete the original project completely from SQLite & media storage!
        assert client.post(f"/api/projects/{pid}/delete", headers=headers, json={}).status_code == 200
        assert client.get(f"/api/projects/{pid}").status_code == 404

        # 6. Backup MUST still be listed & 1-click recoverable from Vault!
        backups_list = client.get("/api/projects/backups").json()["backups"]
        assert any(b["id"] == bid for b in backups_list)

        # CSRF check on restore
        assert client.post(f"/api/projects/backups/{bid}/restore", json={}).status_code == 403

        r_restore = client.post(f"/api/projects/backups/{bid}/restore", headers=headers, json={})
        assert r_restore.status_code == 200
        restored = r_restore.json()
        assert restored["has_final_video"] is True
        assert restored["scenes_restored"] == len(ws_assembled["scenes"])
        assert restored["media_restored"] >= 3

        rec_pid = restored["project"]["id"]
        rec_ws = client.get(f"/api/projects/{rec_pid}").json()
        assert "(Recovered)" in rec_ws["project"]["title"]
        # Verify final MP4 plays cleanly from the recovered project's new media ID
        final_mid = rec_ws["project"]["final_video_media_id"]
        r_vid = client.get(f"/api/media/{final_mid}")
        assert r_vid.status_code == 200
        assert b"ftyp" in r_vid.content[:48]

        # 7. Also verify direct .zip upload import recovery (and rediscovery after DB wipe)
        with db_module.db.connect() as conn:
            conn.execute("DELETE FROM project_backups")
            conn.commit()
        rediscovered = client.get("/api/projects/backups").json()["backups"]
        assert any(b["id"] == bid for b in rediscovered)

        assert client.post(
            "/api/projects/import-backup",
            files={"file": ("backup.zip", exported_zip_bytes, "application/zip")},
        ).status_code == 403

        r_imp = client.post(
            "/api/projects/import-backup",
            headers=headers,
            files={"file": ("backup.zip", exported_zip_bytes, "application/zip")},
        )
        assert r_imp.status_code == 200
        assert r_imp.json()["has_final_video"] is True


def test_backup_import_blocks_zip_slip_and_spoofed_media(isolated_backup_studio: Path):
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # Zip-slip traversal attempt
        buf_slip = io.BytesIO()
        with zipfile.ZipFile(buf_slip, "w") as zf:
            zf.writestr("../evil.txt", "pwned")
            zf.writestr("manifest.json", "{}")
        r_slip = client.post(
            "/api/projects/import-backup",
            headers=headers,
            files={"file": ("evil.zip", buf_slip.getvalue(), "application/zip")},
        )
        assert r_slip.status_code == 400
        assert "unsafe" in r_slip.json()["detail"].lower()

        # Magic-byte spoofing attempt (.png containing HTML script)
        fake_hex = "a" * 32
        manifest = {
            "schema_version": 1,
            "saved_at": time.time(),
            "label": "spoof",
            "project": {"id": "p1", "title": "Spoof Test", "premise": "Test"},
            "assets": [],
            "scenes": [],
            "rules": [],
            "media_files": {
                "m1": {
                    "archive_path": f"media/{fake_hex}.png",
                    "mime_type": "image/png",
                    "ext": ".png",
                }
            },
        }
        buf_spoof = io.BytesIO()
        with zipfile.ZipFile(buf_spoof, "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr(f"media/{fake_hex}.png", b"<script>alert(1)</script>")
        r_spoof = client.post(
            "/api/projects/import-backup",
            headers=headers,
            files={"file": ("spoof.zip", buf_spoof.getvalue(), "application/zip")},
        )
        assert r_spoof.status_code == 400
        assert "integrity" in r_spoof.json()["detail"].lower()


def test_background_save_job_and_streaming_export(isolated_backup_studio: Path):
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        project = client.post(
            "/api/projects",
            headers=headers,
            json={"premise": "A lantern keeper guides ships across a misty strait.", "skip_intake_questions": True},
        ).json()["project"]
        pid = project["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        # Background save should return a job immediately and complete asynchronously
        r_bg = client.post(f"/api/projects/{pid}/save?background=true", headers=headers, json={"label": "Async Snapshot"})
        assert r_bg.status_code == 200
        job = r_bg.json()["job"]
        assert job["job_type"] == "save_backup"

        def _save_done():
            ws = client.get(f"/api/projects/{pid}").json()
            j = next((item for item in ws["jobs"] if item["id"] == job["id"]), None)
            if j and j["status"] == "completed":
                return ws
            return None

        ws_done = _wait_for(_save_done, timeout_sec=15.0)
        assert len(ws_done["backups"]) == 1
        assert ws_done["backups"][0]["label"] == "Async Snapshot"
        assert ws_done["backups"][0]["byte_size"] > 200

        # Streaming export-backup endpoint returns valid zip with strict security headers
        r_exp = client.get(f"/api/projects/{pid}/export-backup")
        assert r_exp.status_code == 200
        assert r_exp.headers["content-type"] == "application/zip"
        assert r_exp.headers["x-content-type-options"] == "nosniff"
        assert r_exp.content[:4] == b"PK\x03\x04"


def test_gcs_storage_skips_exists_and_uses_chunked_resumable_backup(tmp_path: Path):
    from app.services.storage import GCS_BACKUP_CHUNK_SIZE, GCS_BACKUP_TIMEOUT_SEC, GCSMediaStorage

    class FakeNotFound(Exception):
        code = 404

    class FakeBlob:
        def __init__(self, name: str, store: dict[str, bytes]):
            self.name = name
            self._store = store
            self.chunk_size = None
            self.exists_called = False
            self.last_timeout = None

        def exists(self) -> bool:
            self.exists_called = True
            return self.name in self._store

        def download_as_bytes(self, timeout=None) -> bytes:
            self.last_timeout = timeout
            if self.name not in self._store:
                raise FakeNotFound("missing")
            return self._store[self.name]

        def upload_from_filename(self, filename: str, content_type=None, timeout=None) -> None:
            self.last_timeout = timeout
            self._store[self.name] = Path(filename).read_bytes()

    class FakeBucket:
        def __init__(self):
            self.store: dict[str, bytes] = {}
            self.blobs: list[FakeBlob] = []

        def blob(self, name: str) -> FakeBlob:
            b = FakeBlob(name, self.store)
            self.blobs.append(b)
            return b

    class FakeClient:
        def __init__(self):
            self.bucket_obj = FakeBucket()

        def bucket(self, _name: str) -> FakeBucket:
            return self.bucket_obj

    fake_client = FakeClient()
    gcs = GCSMediaStorage(bucket_name="unit-bucket", client=fake_client)

    # Missing object raises FileNotFoundError WITHOUT making a redundant exists() RPC
    with pytest.raises(FileNotFoundError):
        gcs.get_bytes("a" * 32 + ".png")
    assert fake_client.bucket_obj.blobs[-1].exists_called is False

    # Backup upload from disk sets 8MB chunk_size and 300s timeout
    sample_zip = tmp_path / "sample.zip"
    sample_zip.write_bytes(b"PK\x03\x04dummy-zip-payload")
    bid = gcs.put_backup_file(sample_zip)
    upload_blob = fake_client.bucket_obj.blobs[-1]
    assert upload_blob.chunk_size == GCS_BACKUP_CHUNK_SIZE
    assert upload_blob.last_timeout == GCS_BACKUP_TIMEOUT_SEC
    assert gcs.get_backup_bytes(bid) == b"PK\x03\x04dummy-zip-payload"


def test_project_save_status_tracks_saved_vs_unsaved_changes(isolated_backup_studio: Path):
    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # 1. Fresh project + blueprint has not been saved yet
        project = client.post(
            "/api/projects",
            headers=headers,
            json={"premise": "A glassblower traps starlight inside an hourglass.", "skip_intake_questions": True},
        ).json()["project"]
        pid = project["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        ws0 = client.get(f"/api/projects/{pid}").json()
        assert ws0["save_status"]["is_saved_current"] is False
        assert ws0["save_status"]["has_unsaved_changes"] is True
        assert ws0["save_status"]["last_backup_id"] is None

        # 2. Save film -> immediately reports saved and current
        r_save = client.post(f"/api/projects/{pid}/save", headers=headers, json={"label": "Snapshot 1"})
        assert r_save.status_code == 200
        save_data = r_save.json()
        assert save_data["save_status"]["is_saved_current"] is True
        assert save_data["save_status"]["has_unsaved_changes"] is False
        assert save_data["save_status"]["last_backup_id"] == save_data["backup"]["id"]

        ws_saved = client.get(f"/api/projects/{pid}").json()
        assert ws_saved["save_status"]["is_saved_current"] is True

        # 3. Editing a scene flips save_status back to unsaved
        time.sleep(0.08)
        scene_id = ws_saved["scenes"][0]["id"]
        r_scene = client.post(
            f"/api/projects/{pid}/scenes/{scene_id}/update",
            headers=headers,
            json={"title": "Revised Opening Shot"},
        )
        assert r_scene.status_code == 200
        ws_after_scene = client.get(f"/api/projects/{pid}").json()
        assert ws_after_scene["save_status"]["is_saved_current"] is False
        assert ws_after_scene["save_status"]["has_unsaved_changes"] is True

        # 4. Background save returns job with updated save_status -> flips back to saved
        r_bg = client.post(f"/api/projects/{pid}/save?background=true", headers=headers, json={"label": "Snapshot 2"})
        assert r_bg.status_code == 200
        job_id = r_bg.json()["job"]["id"]

        def _bg_done():
            w = client.get(f"/api/projects/{pid}").json()
            j = next((item for item in w["jobs"] if item["id"] == job_id), None)
            if j and j["status"] == "completed":
                return (w, j)
            return None

        ws_resaved, done_job = _wait_for(_bg_done, timeout_sec=15.0)
        assert done_job["meta"]["save_status"]["is_saved_current"] is True
        assert ws_resaved["save_status"]["is_saved_current"] is True

        # 5. Adding new content (a new cast/prop asset) flips save_status back to unsaved
        time.sleep(0.08)
        r_new_asset = client.post(
            f"/api/projects/{pid}/assets",
            headers=headers,
            json={
                "name": "Starlight Hourglass",
                "kind": "prop",
                "description": "Blown glass filled with glowing dust",
                "visual_prompt": "Hand-blown hourglass with luminous golden stardust on dark oak workbench",
            },
        )
        assert r_new_asset.status_code == 200
        ws_after_asset = client.get(f"/api/projects/{pid}").json()
        assert ws_after_asset["save_status"]["is_saved_current"] is False

        # 6. Re-save, then add & toggle a project-scoped rule -> flips back to unsaved
        assert client.post(f"/api/projects/{pid}/save", headers=headers, json={}).json()["save_status"]["is_saved_current"] is True
        time.sleep(0.08)
        r_rule = client.post(
            "/api/rules",
            headers=headers,
            json={
                "category": "composition",
                "symptom": "Flicker",
                "rule_instruction": "Keep tungsten glow steady.",
                "scope": "project",
                "project_id": pid,
            },
        )
        assert r_rule.status_code == 200
        rule_id = r_rule.json()["rule"]["id"]
        assert client.get(f"/api/projects/{pid}").json()["save_status"]["is_saved_current"] is False

        assert client.post(f"/api/projects/{pid}/save", headers=headers, json={}).json()["save_status"]["is_saved_current"] is True
        time.sleep(0.08)
        assert client.post(f"/api/rules/{rule_id}/toggle", headers=headers, json={"enabled": False}).status_code == 200
        assert client.get(f"/api/projects/{pid}").json()["save_status"]["is_saved_current"] is False


def test_compute_project_save_status_requires_gcs_when_gcs_active(monkeypatch: pytest.MonkeyPatch):
    from app.services.backup_service import compute_project_save_status

    monkeypatch.setenv("STORAGE_BACKEND", "gcs")
    monkeypatch.setenv("GCS_BUCKET_NAME", "unit-test-vault")
    now = time.time()
    project = {"id": "p1", "created_at": now - 10, "updated_at": now - 10}

    # Local-only backup must NOT mark film as saved when GCP/GCS is the active backend
    local_only = [{"id": "b1", "storage_backend": "local", "created_at": now - 2}]
    st_local = compute_project_save_status(project, [], [], [], local_only)
    assert st_local["is_saved_current"] is False
    assert st_local["active_storage_backend"] == "gcs"

    # Once saved in GCS, film is marked saved until a newer edit arrives
    gcs_backup = [{"id": "b2", "storage_backend": "gcs", "created_at": now - 1}]
    st_gcs = compute_project_save_status(project, [], [], [], gcs_backup)
    assert st_gcs["is_saved_current"] is True
    assert st_gcs["last_backup_id"] == "b2"
    assert st_gcs["storage_backend"] == "gcs"

    # Editing a scene after the GCS backup reverts is_saved_current back to False
    edited_scene = [{"id": "s1", "created_at": now - 10, "updated_at": now + 1}]
    st_edited = compute_project_save_status(project, [], edited_scene, [], gcs_backup)
    assert st_edited["is_saved_current"] is False
    assert st_edited["has_unsaved_changes"] is True


def test_periodic_generation_autosave_intervals_and_rolling_pruning(
    isolated_backup_studio: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """Generations mark projects dirty automatically, autosave on regular intervals (mid-batch & post-job), defer during assembly, and keep N rolling autosaves without deleting manual saves."""
    import asyncio
    from app.db import db
    from app.services.autosave import autosave_manager
    from app.services.backup_service import is_autosave_backup, save_film_backup

    monkeypatch.setenv("AUTOSAVE_ENABLED", "true")
    monkeypatch.setenv("AUTOSAVE_INTERVAL_SEC", "60")
    monkeypatch.setenv("AUTOSAVE_MAX_KEEP", "2")
    autosave_manager.reset_state()

    with TestClient(app) as client:
        sess = client.get("/api/auth/session").json()
        assert sess["autosave"]["enabled"] is True
        assert sess["autosave"]["interval_sec"] == 60
        assert sess["autosave"]["max_keep_per_project"] == 2
        headers = {"X-CSRF-Token": sess["csrf_token"]}

        # Create film + blueprint
        r_proj = client.post(
            "/api/projects",
            headers=headers,
            json={
                "title": "Autosave Chronicle",
                "premise": "A clockmaker's lantern keeps time across storm clouds.",
                "skip_intake_questions": True,
            },
        )
        assert r_proj.status_code == 200
        pid = r_proj.json()["project"]["id"]
        assert client.post(f"/api/projects/{pid}/blueprint", headers=headers, json={"answers": {}}).status_code == 200

        # Take 1 manual permanent backup that must NEVER be pruned by rolling autosaves
        manual_bak = save_film_backup(pid, label="Manual Milestone v1")
        assert not is_autosave_backup(manual_bak)

        # Simulate a new generated media artifact via db.create_media_file (triggers on_media_created hook!)
        time.sleep(0.08)
        from app.services.storage import get_media_storage

        storage = get_media_storage()
        stored_png = storage.put_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64, ".png", mime_type="image/png")
        mrec = db.create_media_file(pid, stored_png, "image/png", 72)
        scenes = db.list_scenes(pid)
        db.update_scene(scenes[0]["id"], anchor_frame_media_id=mrec["id"])
        t0 = time.time()

        # 1. While an assemble_film job is active, autosave must defer (never compete for RAM)
        asm_job = db.create_job(pid, "assemble_film", target_id=pid, message="Assembling...")
        db.update_job(asm_job["id"], status="running", progress_pct=40)
        res_deferred = asyncio.run(autosave_manager.run_due_autosaves_once(now=t0 + 180.0))
        assert res_deferred == []
        db.update_job(asm_job["id"], status="completed", progress_pct=100)

        # 2. During an active scene_batch job: skip before interval (30s), trigger right at interval (65s)
        batch_job = db.create_job(pid, "scene_batch", target_id=pid, message="Rendering scenes...")
        db.update_job(batch_job["id"], status="running", progress_pct=30)
        res_too_early = asyncio.run(autosave_manager.run_due_autosaves_once(now=t0 + 25.0))
        assert res_too_early == []

        res_interval = asyncio.run(autosave_manager.run_due_autosaves_once(now=t0 + 65.0))
        assert len(res_interval) == 1
        assert res_interval[0]["project_id"] == pid
        assert res_interval[0]["save_status"]["is_saved_current"] is True
        assert res_interval[0]["save_status"]["last_saved_by_autosave"] is True
        assert res_interval[0]["backup"]["label"].startswith("Autosave")
        db.update_job(batch_job["id"], status="completed", progress_pct=100)

        # 3. Generate two more times and trigger two more autosaves -> rolling prune keeps ONLY 2 autosaves + manual save!
        for step in (1, 2):
            time.sleep(0.08)
            fn = storage.put_bytes(b"\x89PNG\r\n\x1a\n" + bytes([step]) * 64, ".png", mime_type="image/png")
            mf = db.create_media_file(pid, fn, "image/png", 72)
            db.update_scene(scenes[0]["id"], continuity_frame_media_id=mf["id"])
            res_next = asyncio.run(autosave_manager.run_due_autosaves_once(now=time.time() + 120.0 * (step + 1)))
            assert len(res_next) == 1

        all_baks = db.list_backup_records(project_id=pid, limit=50)
        autosaves = [b for b in all_baks if is_autosave_backup(b)]
        manuals = [b for b in all_baks if not is_autosave_backup(b)]
        assert len(autosaves) == 2, f"Expected max_keep=2 rolling autosaves, got {len(autosaves)}"
        assert len(manuals) == 1 and manuals[0]["id"] == manual_bak["id"]

        # Verify workspace save_status reflects current Autosaved state
        ws = client.get(f"/api/projects/{pid}").json()
        assert ws["save_status"]["is_saved_current"] is True
        assert ws["save_status"]["last_saved_by_autosave"] is True

    autosave_manager.reset_state()


