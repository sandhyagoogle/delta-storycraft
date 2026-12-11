"""Security verification tests: headers, CSP, HTTP method allow-list, auth, CSRF, path safety, uploads, redaction."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.security import (
    resolve_safe_media_path,
    sanitize_error,
    validate_and_store_audio_upload,
    validate_and_store_image_upload,
    validate_and_store_video_upload,
)
from app.services.assembler import render_mock_temporal_style_mp4
from app.services.mock_provider import render_mock_tts_wav


def _valid_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (40, 80, 120)).save(buf, format="PNG")
    return buf.getvalue()


def test_security_headers_and_csp():
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        csp = resp.headers.get("content-security-policy", "")
        assert "default-src 'self'" in csp
        assert "unsafe-inline" not in csp
        assert "unsafe-eval" not in csp
        assert resp.headers.get("x-frame-options") == "DENY"
        assert resp.headers.get("x-content-type-options") == "nosniff"
        assert "camera=()" in resp.headers.get("permissions-policy", "")
        assert resp.headers.get("cache-control") == "no-store"


def test_disallowed_http_methods_blocked():
    with TestClient(app) as client:
        for method in ("PUT", "DELETE", "PATCH"):
            r = client.request(method, "/api/health")
            assert r.status_code == 405


def test_auth_csrf_and_logout_invalidation():
    with TestClient(app) as client:
        # Unauthenticated API call fails closed
        r_unauth = client.get("/api/projects")
        assert r_unauth.status_code == 401

        # Bootstrap local session
        r_sess = client.get("/api/auth/session")
        assert r_sess.status_code == 200
        csrf = r_sess.json()["csrf_token"]
        assert len(csrf) >= 20

        # Authenticated GET succeeds
        r_ok = client.get("/api/projects")
        assert r_ok.status_code == 200

        # POST without CSRF token fails closed (403)
        r_no_csrf = client.post("/api/rules", json={
            "category": "action",
            "symptom": "Test symptom",
            "rule_instruction": "Test instruction",
        })
        assert r_no_csrf.status_code == 403

        # POST with wrong CSRF token fails closed (403)
        r_bad_csrf = client.post(
            "/api/rules",
            headers={"X-CSRF-Token": "wrong-token"},
            json={
                "category": "action",
                "symptom": "Test symptom",
                "rule_instruction": "Test instruction",
            },
        )
        assert r_bad_csrf.status_code == 403

        # Logout invalidates session server-side
        r_out = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}, json={})
        assert r_out.status_code == 200
        r_after = client.get("/api/projects")
        assert r_after.status_code == 401


def test_path_traversal_blocked(tmp_path: Path):
    media_root = tmp_path / "media"
    media_root.mkdir()
    for bad in ("../secret.txt", "../../etc/passwd", "subdir/file.png", "not-a-uuid.png", "a" * 32 + ".exe"):
        with pytest.raises(HTTPException) as exc_info:
            resolve_safe_media_path(bad, media_root=media_root)
        assert exc_info.value.status_code == 400


def test_upload_magic_bytes_extension_and_size_validation(tmp_path: Path):
    media_root = tmp_path / "media"
    media_root.mkdir()

    # Spoofed HTML script disguised as .png must be rejected
    with pytest.raises(HTTPException) as exc:
        validate_and_store_image_upload(b"<html><script>alert(1)</script></html>", "evil.png", media_root=media_root)
    assert exc.value.status_code == 400

    # Disallowed extension (.svg) must be rejected
    with pytest.raises(HTTPException) as exc:
        validate_and_store_image_upload(b"<svg></svg>", "vector.svg", media_root=media_root)
    assert exc.value.status_code == 400

    # Oversized payload (>10 MB) must be rejected
    with pytest.raises(HTTPException) as exc:
        validate_and_store_image_upload(b"x" * (10 * 1024 * 1024 + 1), "big.png", media_root=media_root)
    assert exc.value.status_code == 413

    # Valid PNG succeeds, gets UUID filename & safe clean re-encode
    stored_name, mime, byte_size, target_path = validate_and_store_image_upload(
        _valid_png_bytes(), "../../crafted_name.png", media_root=media_root
    )
    assert mime == "image/png"
    assert byte_size > 0
    assert "crafted_name" not in stored_name
    assert stored_name.endswith(".png")
    assert target_path.exists()


def test_error_redaction_scrubs_secrets():
    leaked = "Request failed for https://api.example.com?key=SECRET123 with AIzaSyDUMMYKEY1234567890ABCDEFGHIJ and Bearer tok_999"
    clean = sanitize_error(leaked)
    assert "SECRET123" not in clean
    assert "AIzaSyDUMMYKEY" not in clean
    assert "tok_999" not in clean
    assert "[REDACTED_KEY]" in clean
    assert "[REDACTED_TOKEN]" in clean


def test_video_upload_magic_bytes_extension_size_and_reencode(tmp_path: Path):
    import av

    media_root = tmp_path / "media"
    media_root.mkdir()

    # Spoofed HTML disguised as .mp4 must be rejected
    with pytest.raises(HTTPException) as exc:
        validate_and_store_video_upload(b"<html><script>alert(1)</script></html>", "evil.mp4", media_root=media_root)
    assert exc.value.status_code == 400

    # Disallowed extension (.mkv) must be rejected
    with pytest.raises(HTTPException) as exc:
        validate_and_store_video_upload(b"\x1a\x45\xdf\xa3fake", "clip.mkv", media_root=media_root)
    assert exc.value.status_code == 400

    # Oversized payload (>50 MB) must be rejected
    with pytest.raises(HTTPException) as exc:
        validate_and_store_video_upload(b"\x00\x00\x00\x18ftyp" + b"0" * (50 * 1024 * 1024), "huge.mp4", media_root=media_root)
    assert exc.value.status_code == 413

    # Valid MP4 succeeds, gets UUID filenames, strips audio, and extracts PNG keyframe
    sample_mp4, _, _ = render_mock_temporal_style_mp4("Slow dolly zoom", duration_sec=3)
    vid_name, vid_mime, vid_size, kf_name, kf_mime, kf_size, duration = validate_and_store_video_upload(
        sample_mp4, "../../crafted_ref.mp4", media_root=media_root
    )
    assert vid_mime == "video/mp4"
    assert kf_mime == "image/png"
    assert vid_size > 0 and kf_size > 0 and duration >= 1.0
    assert "crafted_ref" not in vid_name
    assert vid_name.endswith(".mp4")
    assert kf_name.endswith(".png")
    assert (media_root / vid_name).exists()
    assert (media_root / kf_name).exists()
    assert (media_root / kf_name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    with av.open(str(media_root / vid_name)) as c:
        assert len(c.streams.video) == 1
        assert len(c.streams.audio) == 0


def test_audio_upload_magic_bytes_extension_size_and_reencode(tmp_path: Path):
    media_root = tmp_path / "media"
    media_root.mkdir()

    # Spoofed HTML disguised as .wav must be rejected
    with pytest.raises(HTTPException) as exc_info:
        validate_and_store_audio_upload(b"<html><script>alert(1)</script></html>", "evil.wav", media_root=media_root)
    assert exc_info.value.status_code == 400

    # Disallowed extension (.png) must be rejected
    with pytest.raises(HTTPException) as exc_info:
        validate_and_store_audio_upload(_valid_png_bytes(), "pic.png", media_root=media_root)
    assert exc_info.value.status_code == 400

    # Oversized payload (>15 MB) must be rejected
    with pytest.raises(HTTPException) as exc_info:
        validate_and_store_audio_upload(b"RIFF\x00\x00\x00\x00WAVE" + b"0" * (15 * 1024 * 1024), "huge.wav", media_root=media_root)
    assert exc_info.value.status_code == 413

    # Valid WAV succeeds and gets cleanly re-encoded under a UUID .wav filename
    sample_wav, _ = render_mock_tts_wav("Warm storytelling voice over gentle strings.")
    stored_name, mime, byte_size, dur = validate_and_store_audio_upload(
        sample_wav, "../../crafted_audio.wav", media_root=media_root
    )
    assert mime == "audio/wav"
    assert byte_size > 0 and dur >= 1.0
    assert "crafted_audio" not in stored_name
    assert stored_name.endswith(".wav")
    assert (media_root / stored_name).exists()
    assert (media_root / stored_name).read_bytes().startswith(b"RIFF")


def test_season1_publishing_calendar_linked_and_valid():
    import re

    from app.config import ALLOWED_NARRATOR_VOICES
    from app.seed_rules import PACING_TEMPLATES

    with TestClient(app) as client:
        # Unauthenticated access to Season 1 script loader must fail closed (401)
        assert client.get("/api/projects/season1-scripts/s1-e01").status_code == 401

        r_html = client.get("/")
        assert r_html.status_code == 200
        assert 'id="btn-open-calendar"' in r_html.text

        r_js = client.get("/static/js/season1_calendar.js")
        assert r_js.status_code == 200
        src = r_js.text

        # Strict XSS / DOM safety: zero unsafe HTML sinks
        for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            assert forbidden not in src

        # Live app URL, GCT reference doc URL, and all 4 showcase example videos linked
        for expected_url in (
            "https://storycraft-rfgeza4v5q-uc.a.run.app/",
            "https://docs.google.com/document/d/1BHuxqfmPfEMc3MnKD7yAB9G5OFVTc1obezkUkDDn8ew/edit?tab=t.0",
            "https://www.youtube.com/watch?v=snMX_FnV7wE",
            "https://www.youtube.com/watch?v=K_lw3xGDx4c",
            "https://www.youtube.com/watch?v=0oefBwW82hM",
            "https://youtu.be/APL4Kh9tj8I",
        ):
            assert expected_url in src

        # Every episode starter playbook, voice, 5+ min duration, vision, thumbnail, and S1 E 01..10 code matches allow-lists
        codes = re.findall(r'code:\s*"(S1 E \d{2})"', src)
        visions = re.findall(r'vision:\s*"([^"]+)"', src)
        thumbs = re.findall(r'thumb:\s*"(/static/images/season1/ep\d{2}\.jpg)"', src)
        templates = re.findall(r'template:\s*"([a-z0-9_]+)"', src)
        voices = re.findall(r'voice:\s*"([A-Za-z]+)"', src)
        durations = [int(d) for d in re.findall(r"duration:\s*(\d+)", src)]
        assert codes == [f"S1 E {i:02d}" for i in range(1, 11)]
        assert len(visions) == 10
        assert all(1 <= len(v.split()) <= 5 for v in visions)
        assert thumbs == [f"/static/images/season1/ep{i:02d}.jpg" for i in range(1, 11)]
        for thumb_url in thumbs:
            r_img = client.get(thumb_url)
            assert r_img.status_code == 200
            assert r_img.headers["content-type"].startswith("image/jpeg")
            assert r_img.content[:2] == b"\xff\xd8"
        assert len(templates) == 10
        assert len(voices) == 10
        assert len(durations) == 10
        assert all(d >= 300 for d in durations)
        assert "shorts" not in src.lower()
        assert "linkedin" not in src.lower()
        # Season 1 GCT compliance: approved educational playbooks & official Google Cloud product names only
        gct_allowed_playbooks = {"educational_explainer", "faceless_2d_explainer", "vox_collage_doc"}
        for banned_term in (r"nano\s+banana", r"gemini\s+omni", r"gemini\s+3\.8", r"\bgcs\b", r"\bgcp\b"):
            assert not re.search(banned_term, src, re.IGNORECASE)
        for tpl in templates:
            assert tpl in PACING_TEMPLATES
            assert tpl in gct_allowed_playbooks
        for voice in voices:
            assert voice in ALLOWED_NARRATOR_VOICES

        # Authenticated session can fetch all 10 allow-listed 5-minute GCT scripts; unknown/traversal IDs return 404
        sess = client.get("/api/auth/session").json()
        assert sess["authenticated"] is True
        assert client.get("/api/projects/season1-scripts/s1-e99").status_code == 404
        assert client.get("/api/projects/season1-scripts/..%2FREADME.md").status_code == 404

        for idx in range(1, 11):
            ep_id = f"s1-e{idx:02d}"
            r_sc = client.get(f"/api/projects/season1-scripts/{ep_id}")
            assert r_sc.status_code == 200
            data = r_sc.json()
            assert data["episode_id"] == ep_id
            assert data["explicit_scene_count"] == 30
            assert len(data["text"]) <= 30_000
            assert f"S1 E {idx:02d}:" in data["text"]
            assert data["word_count"] >= 2000
            for req_hdr in ("GCT FORMAT:", "GCT VOICE POLICY:", "GCT THUMBNAIL:", "GCT CAPTIONS:"):
                assert req_hdr in data["text"]
            for banned_term in (
                r"nano\s+banana",
                r"gemini\s+omni",
                r"gemini\s+3\.8",
                r"\bgcs\b",
                r"\bgcp\b",
                r"https?://",
                r"storycraft",
            ):
                assert not re.search(banned_term, data["text"], re.IGNORECASE)

