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
