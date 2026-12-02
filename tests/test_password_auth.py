"""Security and end-to-end tests for StoryCraft Password Lock Screen, scrypt hashing, CSRF, rate limiting, and GCS DB sync."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db as db_module
from app import security as sec_mod
from app.main import app
from app.security import hash_studio_password, verify_studio_password
from app.services.db_sync import restore_db_from_gcs_if_missing, upload_db_snapshot_to_gcs


def test_scrypt_password_hashing_strength_and_verification():
    # Rejects short (<8) and overly long (>128) passwords
    with pytest.raises(ValueError):
        hash_studio_password("short7!")
    with pytest.raises(ValueError):
        hash_studio_password("x" * 129)

    pw = "Correct Horse! Battery #2026"
    h1 = hash_studio_password(pw)
    h2 = hash_studio_password(pw)
    assert h1.startswith("scrypt$16384$8$1$")
    # Unique per-hash CSPRNG salt
    assert h1 != h2
    assert verify_studio_password(pw, h1) is True
    assert verify_studio_password(pw, h2) is True
    assert verify_studio_password("wrong-password-123", h1) is False
    assert verify_studio_password(pw, "plaintext-not-a-hash") is False
    assert verify_studio_password(pw, "scrypt$100$8$1$00$00") is False


def test_password_lock_screen_auth_csrf_rotation_logout_and_rate_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    pw = "Cinema-Vault-Passphrase!99"
    pw_hash = hash_studio_password(pw)

    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("STUDIO_PASSWORD_HASH", pw_hash)
    monkeypatch.setenv("STUDIO_PASSWORD_REQUIRED", "true")
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setattr(db_module.db, "db_path", tmp_path / "auth_test.db")
    db_module.db.init()
    sec_mod.session_store.invalidate_all()
    sec_mod.rate_limiter._hits.clear()

    with TestClient(app) as client:
        # 1. Health endpoint hides internal GCP/model details when password-protected
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json() == {"app": "StoryCraft", "status": "ok"}

        # 2. Initial session bootstrap returns pre-auth CSRF token only (no studio metadata leak)
        r_sess = client.get("/api/auth/session")
        assert r_sess.status_code == 200
        s_pre = r_sess.json()
        assert s_pre["authenticated"] is False
        assert s_pre["password_required"] is True
        assert s_pre["csrf_token"]
        assert "gcp" not in s_pre
        assert "models" not in s_pre
        pre_cookie = client.cookies.get("storycraft_sid")
        assert pre_cookie

        # 3. Pre-auth session MUST be blocked from all protected API endpoints (401)
        assert client.get("/api/projects").status_code == 401
        assert client.get("/api/rules").status_code == 401

        # 4. Login enforces CSRF token (403 without header)
        r_no_csrf = client.post("/api/auth/login", json={"password": pw})
        assert r_no_csrf.status_code == 403

        # 5. Wrong password returns 401 without authenticating
        r_wrong = client.post(
            "/api/auth/login",
            headers={"X-CSRF-Token": s_pre["csrf_token"]},
            json={"password": "wrong-password"},
        )
        assert r_wrong.status_code == 401
        assert client.get("/api/projects").status_code == 401

        # 6. Correct password unlocks studio AND rotates both session cookie & CSRF token
        r_ok = client.post(
            "/api/auth/login",
            headers={"X-CSRF-Token": s_pre["csrf_token"]},
            json={"password": pw},
        )
        assert r_ok.status_code == 200
        s_auth = r_ok.json()
        assert s_auth["authenticated"] is True
        assert s_auth["password_required"] is True
        assert s_auth["csrf_token"] != s_pre["csrf_token"]
        post_cookie = client.cookies.get("storycraft_sid")
        assert post_cookie and post_cookie != pre_cookie

        # 7. Protected APIs now succeed cleanly
        assert client.get("/api/projects").status_code == 200

        # 8. Logout enforces CSRF and invalidates ALL active studio sessions
        assert client.post("/api/auth/logout", json={}).status_code == 403
        r_out = client.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": s_auth["csrf_token"]},
            json={},
        )
        assert r_out.status_code == 200
        assert client.get("/api/projects").status_code == 401

        # 9. Brute-force rate limiter blocks after 10 login attempts in 5 min (429)
        sec_mod.rate_limiter._hits.clear()
        s_fresh = client.get("/api/auth/session").json()
        for _ in range(10):
            resp = client.post(
                "/api/auth/login",
                headers={"X-CSRF-Token": s_fresh["csrf_token"]},
                json={"password": "bad-guess"},
            )
            assert resp.status_code == 401
        r_429 = client.post(
            "/api/auth/login",
            headers={"X-CSRF-Token": s_fresh["csrf_token"]},
            json={"password": pw},
        )
        assert r_429.status_code == 429


def test_cloud_run_fails_closed_when_password_hash_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("K_SERVICE", "storycraft")
    monkeypatch.setenv("STUDIO_HTTPS", "false")
    monkeypatch.delenv("STUDIO_PASSWORD_HASH", raising=False)
    monkeypatch.delenv("STUDIO_PASSWORD_REQUIRED", raising=False)
    monkeypatch.setenv("GCP_USE_SECRET_MANAGER", "false")
    monkeypatch.setattr(db_module.db, "db_path", tmp_path / "fail_closed.db")
    db_module.db.init()
    sec_mod.session_store.invalidate_all()
    sec_mod.rate_limiter._hits.clear()

    # On Cloud Run with K_SERVICE set, cookies default to __Host- + Secure, so use https base_url
    with TestClient(app, base_url="https://storycraft.run.app") as client:
        s_pre = client.get("/api/auth/session").json()
        assert s_pre["authenticated"] is False
        assert s_pre["password_required"] is True
        assert client.get("/api/projects").status_code == 401

        r_login = client.post(
            "/api/auth/login",
            headers={"X-CSRF-Token": s_pre["csrf_token"]},
            json={"password": "any-password-123"},
        )
        assert r_login.status_code == 503


def test_cloud_run_iap_mode_disables_password_screen_while_preserving_csrf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("K_SERVICE", "storycraft")
    monkeypatch.setenv("STUDIO_HTTPS", "true")
    monkeypatch.setenv("STUDIO_PASSWORD_REQUIRED", "false")
    monkeypatch.setenv("STUDIO_PASSWORD_HASH", sec_mod.hash_studio_password("unused-in-iap-mode-123"))
    monkeypatch.setenv("GCP_USE_SECRET_MANAGER", "false")
    monkeypatch.setattr(db_module.db, "db_path", tmp_path / "iap_mode.db")
    db_module.db.init()
    sec_mod.session_store.invalidate_all()
    sec_mod.rate_limiter._hits.clear()

    with TestClient(app, base_url="https://storycraft.run.app") as client:
        s = client.get("/api/auth/session").json()
        assert s["authenticated"] is True
        assert s["password_required"] is False
        assert client.cookies.get("__Host-storycraft_sid")
        assert client.get("/api/projects").status_code == 200
        # CSRF enforcement on mutating POST endpoints still holds in IAP mode
        assert client.post("/api/projects", json={"premise": "CSRF test"}).status_code == 403
        r_ok = client.post(
            "/api/projects",
            headers={"X-CSRF-Token": s["csrf_token"]},
            json={"premise": "A lighthouse keeper repairs a floating clock.", "skip_intake_questions": True},
        )
        assert r_ok.status_code == 200


def test_gcs_sqlite_sync_roundtrip_and_magic_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("STORAGE_BACKEND", "gcs")
    monkeypatch.setenv("GCS_BUCKET_NAME", "unit-sync-bucket")
    monkeypatch.setenv("SYNC_DB_TO_GCS", "true")

    class FakeNotFound(Exception):
        code = 404

    class FakeBlob:
        def __init__(self, name: str, store: dict[str, bytes]):
            self.name = name
            self._store = store

        def upload_from_filename(self, filename: str, content_type=None, timeout=None) -> None:
            self._store[self.name] = Path(filename).read_bytes()

        def download_to_filename(self, filename: str, timeout=None) -> None:
            if self.name not in self._store:
                raise FakeNotFound("missing")
            Path(filename).write_bytes(self._store[self.name])

    class FakeBucket:
        def __init__(self):
            self.store: dict[str, bytes] = {}

        def blob(self, name: str) -> FakeBlob:
            return FakeBlob(name, self.store)

    class FakeClient:
        def __init__(self):
            self.b = FakeBucket()

        def bucket(self, _name: str) -> FakeBucket:
            return self.b

    fake_client = FakeClient()
    src_db = tmp_path / "src.db"
    monkeypatch.setattr(db_module.db, "db_path", src_db)
    db_module.db.init()
    created = db_module.db.create_project(
        title="Cloud Sync Film",
        premise="A persisted story across Cloud Run restarts.",
        audience="All ages",
        target_duration_sec=60,
        aspect_ratio="16:9",
        resolution="720p",
        pacing_template="historical_mini_doc",
        narrator_voice="Orus",
        narrator_style="Warm",
        intake_questions=[],
    )

    assert upload_db_snapshot_to_gcs(src_db, client=fake_client) is True

    # Restore onto a fresh cold-start path
    restored_db = tmp_path / "cold_start" / "storycraft.db"
    assert restore_db_from_gcs_if_missing(restored_db, client=fake_client) is True
    assert restored_db.exists()

    monkeypatch.setattr(db_module.db, "db_path", restored_db)
    fetched = db_module.db.get_project(created["id"])
    assert fetched is not None and fetched["title"] == "Cloud Sync Film"

    # Reject corrupted non-SQLite blob safely
    fake_client.b.store["db/storycraft.db"] = b"<html>not sqlite</html>"
    bad_db = tmp_path / "bad_start" / "storycraft.db"
    assert restore_db_from_gcs_if_missing(bad_db, client=fake_client) is False
    assert not bad_db.exists()
