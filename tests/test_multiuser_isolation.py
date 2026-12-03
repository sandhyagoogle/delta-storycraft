"""Security & multi-user isolation tests: IAP JWT auth, per-user project/media/backup/rule IDOR guards, and shared Example Films."""

from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_OWNER_EMAIL, SHARED_EXAMPLE_PROJECT_IDS
from app.db import db
from app.main import app
from app.security import _IAP_VERIFIED_CACHE, mask_email_for_ui, rate_limiter, session_store
from app.services.storage import LocalMediaStorage


def _make_fake_jwt(alg: str, payload: dict) -> str:
    h = base64.urlsafe_b64encode(json.dumps({"alg": alg, "kid": "test-kid"}).encode()).rstrip(b"=").decode()
    p = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    s = base64.urlsafe_b64encode(b"fakesignaturebytes").rstrip(b"=").decode()
    return f"{h}.{p}.{s}"


@pytest.fixture()
def isolated_multiuser_studio(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STUDIO_PASSWORD_REQUIRED", "false")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.delenv("GCS_BUCKET_NAME", raising=False)
    monkeypatch.setenv("IAP_AUDIENCE", "/projects/182882668485/locations/us-central1/services/storycraft")
    monkeypatch.setenv("STUDIO_ADMIN_EMAIL", DEFAULT_OWNER_EMAIL)

    test_db = tmp_path / "multiuser.db"
    test_media = tmp_path / "media"
    test_media.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(db, "db_path", test_db)
    local_store = LocalMediaStorage(root=test_media)
    for target in (
        "app.services.storage.get_media_storage",
        "app.routers.media.get_media_storage",
        "app.routers.projects.get_media_storage",
        "app.services.backup_service.get_media_storage",
    ):
        monkeypatch.setattr(target, lambda _s=local_store: _s)
    session_store.invalidate_all()
    _IAP_VERIFIED_CACHE.clear()
    rate_limiter._hits.clear()
    db.init()

    # Mock cryptographic verification of ES256 tokens using the embedded payload while enforcing real alg/iss/aud/exp checks
    def _fake_verify_token(token: str, request, audience=None, certs_url=None, clock_skew_in_seconds=0):
        parts = token.split(".")
        assert len(parts) == 3
        raw_p = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
        claims = json.loads(base64.urlsafe_b64decode(raw_p.encode()).decode())
        if claims.get("aud") != audience:
            raise ValueError("Audience mismatch")
        if float(claims.get("exp") or 0) + clock_skew_in_seconds < time.time():
            raise ValueError("Token expired")
        return claims

    monkeypatch.setattr("google.oauth2.id_token.verify_token", _fake_verify_token)
    yield tmp_path, local_store
    session_store.invalidate_all()
    _IAP_VERIFIED_CACHE.clear()


def _iap_headers(email: str, *, alg: str = "ES256", iss: str = "https://cloud.google.com/iap", aud: str = "/projects/182882668485/locations/us-central1/services/storycraft") -> dict[str, str]:
    tok = _make_fake_jwt(
        alg,
        {
            "iss": iss,
            "aud": aud,
            "email": email,
            "sub": f"sub-{email}",
            "exp": int(time.time()) + 300,
        },
    )
    return {"X-Goog-IAP-JWT-Assertion": tok}


def test_iap_jwt_fail_closed_and_account_mixup_protection(isolated_multiuser_studio):
    """Missing/malformed/non-ES256/wrong-issuer IAP JWTs fail closed (401), and account switches invalidate stale sessions."""
    assert mask_email_for_ui("sandhyapatil@google.com") == "sa***l@google.com"

    with TestClient(app) as client:
        # Missing IAP header -> 401 fail closed
        assert client.get("/api/auth/session").status_code == 401
        assert client.get("/").status_code == 401
        assert client.get("/api/projects").status_code == 401

        # Reject 'none' and 'HS256' algorithms BEFORE verification
        assert client.get("/api/auth/session", headers=_iap_headers("alice@google.com", alg="none")).status_code == 401
        assert client.get("/api/auth/session", headers=_iap_headers("alice@google.com", alg="HS256")).status_code == 401
        # Reject wrong issuer or wrong audience
        assert client.get("/api/auth/session", headers=_iap_headers("alice@google.com", iss="https://evil.example")).status_code == 401
        assert client.get("/api/auth/session", headers=_iap_headers("alice@google.com", aud="/projects/999/locations/us-central1/services/other")).status_code == 401

        # Valid ES256 IAP assertion succeeds and masks email in UI payload
        alice_hdr = _iap_headers("alice@google.com")
        r_sess = client.get("/api/auth/session", headers=alice_hdr)
        assert r_sess.status_code == 200
        sess_data = r_sess.json()
        assert sess_data["authenticated"] is True
        assert sess_data["user"]["auth_provider"] == "iap"
        assert sess_data["user"]["masked_email"] == "al***e@google.com"
        assert "alice@google.com" not in json.dumps(sess_data)

        # Presenting Alice's cookie alongside Bob's IAP JWT MUST fail closed (401) on API routes
        bob_hdr = _iap_headers("bob@google.com")
        r_mix = client.get("/api/projects", headers=bob_hdr)
        assert r_mix.status_code == 401


def test_per_user_isolation_shared_examples_and_duplicate_flow(isolated_multiuser_studio):
    """Each user sees only their own films + the 3 shared Example Films; examples are read-only and cleanly duplicatable."""
    _tmp, local_store = isolated_multiuser_studio

    # Seed one of the 3 designated Example Films owned by primary admin (sandhyapatil@google.com)
    ex_id = SHARED_EXAMPLE_PROJECT_IDS[0]
    now = time.time()
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO projects (
                id, title, premise, audience, target_duration_sec, aspect_ratio,
                resolution, pacing_template, intake_questions_json, intake_answers_json,
                style_guide_json, style_config_json, narrator_voice, narrator_style, status,
                owner_email, is_example, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '[]', '{}', '{}', '{}', 'Orus', 'Warm', 'assembled', ?, 1, ?, ?)
            """,
            (
                ex_id,
                "First Night in the Great Hall",
                "Harry enters the candlelit Great Hall.",
                "All ages",
                60,
                "16:9",
                "720p",
                "fable_legend",
                DEFAULT_OWNER_EMAIL,
                now,
                now,
            ),
        )
        conn.commit()
    # Attach a real stored media file to the example film
    ex_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    ex_stored = local_store.put_bytes(ex_png, ".png", mime_type="image/png")
    ex_media = db.create_media_file(ex_id, ex_stored, "image/png", len(ex_png))
    ex_asset = db.create_asset(ex_id, "location", "Great Hall", "Candlelit hall", "Candlelit hall")
    db.update_asset(ex_asset["id"], media_id=ex_media["id"], approved=1)
    db.create_scene(
        project_id=ex_id,
        scene_index=1,
        title="Candlelit Entrance",
        beat_summary="Wide shot of Great Hall",
        narration_text="",
        on_screen_text="",
        action_prompt="SEQUENCE: 8s take.\nShot 1 [0-8s]: Start frame: Hall. Action: Candles glow. Ends on: Hold.",
        audio_prompt="Soft murmur.",
        asset_ids=[ex_asset["id"]],
        duration_sec=8,
    )

    with TestClient(app) as alice, TestClient(app) as bob:
        # 1. Authenticate Alice & Bob independently via IAP
        a_hdr = _iap_headers("alice@google.com")
        b_hdr = _iap_headers("bob@google.com")
        a_sess = alice.get("/api/auth/session", headers=a_hdr).json()
        b_sess = bob.get("/api/auth/session", headers=b_hdr).json()
        a_post = {**a_hdr, "X-CSRF-Token": a_sess["csrf_token"]}
        b_post = {**b_hdr, "X-CSRF-Token": b_sess["csrf_token"]}

        # 2. Alice creates a private film, generates blueprint, saves a backup, and adds a custom rule
        r_ap = alice.post(
            "/api/projects",
            headers=a_post,
            json={"premise": "Alice's secret orbital mission film", "skip_intake_questions": True},
        )
        assert r_ap.status_code == 200
        alice_proj = r_ap.json()["project"]
        alice_pid = alice_proj["id"]
        assert alice_proj["is_owner"] is True
        assert alice_proj["can_edit"] is True
        assert alice_proj["is_example"] is False
        assert "owner_email" not in alice_proj

        assert alice.post(f"/api/projects/{alice_pid}/blueprint", headers=a_post, json={"answers": {}}).status_code == 200
        a_stored = local_store.put_bytes(ex_png, ".png", mime_type="image/png")
        a_media = db.create_media_file(alice_pid, a_stored, "image/png", len(ex_png))
        a_bak = alice.post(f"/api/projects/{alice_pid}/save", headers=a_post, json={"label": "Alice v1"})
        assert a_bak.status_code == 200
        alice_backup_id = a_bak.json()["backup"]["id"]

        a_rule_resp = alice.post(
            "/api/rules",
            headers=a_post,
            json={"category": "action", "symptom": "Alice custom rule", "rule_instruction": "Keep Alice framing steady.", "scope": "global"},
        )
        assert a_rule_resp.status_code == 200
        alice_rule_id = a_rule_resp.json()["rule"]["id"]

        # 3. Bob creates his own private film
        r_bp = bob.post(
            "/api/projects",
            headers=b_post,
            json={"premise": "Bob's private underwater documentary", "skip_intake_questions": True},
        )
        assert r_bp.status_code == 200
        bob_pid = r_bp.json()["project"]["id"]

        # 4. Verify list_projects isolation: Bob sees ONLY Bob's film + shared Example Film (NEVER Alice's film!)
        bob_list = bob.get("/api/projects", headers=b_hdr).json()["projects"]
        bob_ids = {p["id"] for p in bob_list}
        assert bob_pid in bob_ids
        assert ex_id in bob_ids
        assert alice_pid not in bob_ids
        assert all("owner_email" not in p for p in bob_list)

        # 5. Cross-user IDOR blocking: Bob cannot read/edit/delete Alice's project, media, backups, or rules!
        assert bob.get(f"/api/projects/{alice_pid}", headers=b_hdr).status_code == 404
        assert bob.post(f"/api/projects/{alice_pid}/settings", headers=b_post, json={"title": "Hacked"}).status_code == 404
        assert bob.post(f"/api/projects/{alice_pid}/delete", headers=b_post, json={}).status_code == 404
        assert bob.post(f"/api/projects/{alice_pid}/styles/update", headers=b_post, json={"visual_prompt": "Hacked"}).status_code == 404
        assert bob.post(f"/api/projects/{alice_pid}/assets", headers=b_post, json={"kind": "prop", "name": "X", "description": "XX", "visual_prompt": "XXXXX"}).status_code == 404
        assert bob.post(f"/api/projects/{alice_pid}/assemble", headers=b_post, json={}).status_code == 404
        assert bob.get(f"/api/projects/{alice_pid}/events", headers=b_hdr).status_code == 404
        assert bob.get(f"/api/media/{a_media['id']}", headers=b_hdr).status_code == 404
        assert bob.get("/api/projects/backups", headers=b_hdr).json()["backups"] == []
        assert bob.get(f"/api/projects/backups/{alice_backup_id}/download", headers=b_hdr).status_code == 404
        assert bob.post(f"/api/projects/backups/{alice_backup_id}/restore", headers=b_post, json={}).status_code == 404
        assert bob.post(f"/api/rules/{alice_rule_id}/delete", headers=b_post, json={}).status_code == 404
        bob_rules = bob.get("/api/rules", headers=b_hdr).json()["rules"]
        assert all(r["id"] != alice_rule_id for r in bob_rules)
        sys_rule = next(r for r in bob_rules if r.get("is_system_default"))
        assert sys_rule["can_edit"] is False
        assert bob.post(f"/api/rules/{sys_rule['id']}/toggle", headers=b_post, json={"enabled": False}).status_code == 403

        # 6. Shared Example Film: Bob can watch & inspect read-only, CANNOT mutate (403), CAN duplicate to his own editable copy!
        ex_ws = bob.get(f"/api/projects/{ex_id}", headers=b_hdr)
        assert ex_ws.status_code == 200
        assert ex_ws.json()["project"]["is_example"] is True
        assert ex_ws.json()["project"]["can_edit"] is False
        assert ex_ws.json()["backups"] == []
        assert bob.get(f"/api/media/{ex_media['id']}", headers=b_hdr).status_code == 200

        # Blocked write attempts on Example Film -> 403 Forbidden
        assert bob.post(f"/api/projects/{ex_id}/settings", headers=b_post, json={"title": "Vandalized"}).status_code == 403
        assert bob.post(f"/api/projects/{ex_id}/delete", headers=b_post, json={}).status_code == 403
        assert bob.post(f"/api/projects/{ex_id}/styles/update", headers=b_post, json={"visual_prompt": "Vandalized"}).status_code == 403
        assert bob.post(f"/api/projects/{ex_id}/assemble", headers=b_post, json={}).status_code == 403

        # Duplicate Example Film to Bob's Films
        dup_resp = bob.post(f"/api/projects/{ex_id}/duplicate", headers=b_post, json={})
        assert dup_resp.status_code == 200, dup_resp.text
        dup_proj = dup_resp.json()["project"]
        dup_pid = dup_proj["id"]
        assert dup_pid != ex_id
        assert dup_proj["is_owner"] is True
        assert dup_proj["can_edit"] is True
        assert dup_proj["is_example"] is False
        assert "(My Copy)" in dup_proj["title"]
        assert dup_resp.json()["media_cloned"] == 1

        # Alice STILL cannot see Bob's duplicated copy!
        assert alice.get(f"/api/projects/{dup_pid}", headers=a_hdr).status_code == 404

        # Bob CAN edit and delete his duplicated copy without harming the original Example Film or its media file!
        assert bob.post(f"/api/projects/{dup_pid}/settings", headers=b_post, json={"title": "Bob's Wizard Remix"}).status_code == 200
        assert bob.post(f"/api/projects/{dup_pid}/delete", headers=b_post, json={}).status_code == 200
        assert bob.get(f"/api/media/{ex_media['id']}", headers=b_hdr).status_code == 200

        # 7. Simulated Cloud Run container recycle (in-memory session_store cleared):
        # Verified IAP ES256 JWT still authorizes read-only /api/media Range scrubbing for Alice's own media,
        # while still blocking Bob from Alice's private media (404) and still enforcing session auth on /api/projects!
        import app.security as sec_mod

        sec_mod.session_store._sessions.clear()
        r_media_after_recycle = alice.get(
            f"/api/media/{a_media['id']}",
            headers={**a_hdr, "Range": "bytes=0-3"},
        )
        assert r_media_after_recycle.status_code == 206
        assert bob.get(f"/api/media/{a_media['id']}", headers={**b_hdr, "Range": "bytes=0-3"}).status_code == 404
        assert bob.get(f"/api/media/{ex_media['id']}", headers={**b_hdr, "Range": "bytes=0-3"}).status_code == 206

        # Re-establish sessions for logout isolation check
        a_sess2 = alice.get("/api/auth/session", headers=a_hdr).json()
        a_post2 = {**a_hdr, "X-CSRF-Token": a_sess2["csrf_token"]}
        assert bob.get("/api/auth/session", headers=b_hdr).status_code == 200

        # 8. Alice logging out invalidates Alice's session WITHOUT kicking Bob out!
        assert alice.post("/api/auth/logout", headers=a_post2, json={}).status_code == 200
        assert alice.get("/api/projects", headers=a_hdr).status_code == 401
        assert bob.get("/api/projects", headers=b_hdr).status_code == 200


def test_real_cryptographic_es256_iap_jwt_verification_without_pyjwt(monkeypatch: pytest.MonkeyPatch):
    """End-to-end cryptographic test verifying a real EC P-256 ES256 IAP JWT via PEM certs without PyJWT."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from google.auth import jwt as google_jwt
    from google.auth.crypt import es256
    from google.oauth2 import id_token
    import app.security as sec_mod

    assert sec_mod.IAP_CERTS_URL == "https://www.gstatic.com/iap/verify/public_key"

    priv = ec.generate_private_key(ec.SECP256R1())
    priv_pem = priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")

    aud = "/projects/182882668485/locations/us-central1/services/storycraft"
    now = int(time.time())
    signer = es256.ES256Signer.from_string(priv_pem, key_id="iap-es256-kid")

    valid_token = google_jwt.encode(
        signer,
        {
            "iss": "https://cloud.google.com/iap",
            "aud": aud,
            "sub": "accounts.google.com:987654321",
            "email": "SandhyaPatil@google.com",
            "iat": now,
            "exp": now + 600,
        },
        header={"alg": "ES256", "kid": "iap-es256-kid"},
    ).decode("ascii")

    # Only mock cert HTTP fetch to return Google's exact PEM dict format; run real id_token.verify_token()!
    monkeypatch.setattr(id_token, "_fetch_certs", lambda _req, url: {"iap-es256-kid": pub_pem})
    sec_mod._IAP_VERIFIED_CACHE.clear()

    email, sub = sec_mod.verify_iap_jwt_assertion(valid_token, aud)
    assert email == "sandhyapatil@google.com"
    assert sub == "accounts.google.com:987654321"

    # Wrong audience must fail closed
    with pytest.raises(Exception):
        sec_mod.verify_iap_jwt_assertion(valid_token, "/projects/999/locations/us-central1/services/other")

    # Tampered signature must fail closed
    tampered = valid_token[:-4] + ("AAAA" if not valid_token.endswith("AAAA") else "BBBB")
    with pytest.raises(Exception):
        sec_mod.verify_iap_jwt_assertion(tampered, aud)

    # Non-ES256 alg ("none") must fail closed before verification
    none_header = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').decode("ascii").rstrip("=")
    fake_none = f"{none_header}.{valid_token.split('.')[1]}."
    with pytest.raises(ValueError, match="Unsupported IAP JWT signing algorithm"):
        sec_mod.verify_iap_jwt_assertion(fake_none, aud)
