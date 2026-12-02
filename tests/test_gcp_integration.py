"""Unit tests for StoryCraft GCP integration: GCS Media Vault, Secret Manager, Vertex ADC, and Cloud Run cookies."""

from __future__ import annotations

import types
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.security import get_session_cookie_name
from app.services import gcp_secrets
from app.services.gemini_client import GeminiService
from app.services.storage import GCSMediaStorage


class _FakeBlob:
    def __init__(self, store: dict[str, tuple[bytes, str]], name: str):
        self._store = store
        self.name = name

    def upload_from_string(self, data: bytes, content_type: str = "application/octet-stream", timeout=None):
        self._store[self.name] = (data, content_type)

    def exists(self) -> bool:
        return self.name in self._store

    def download_as_bytes(self, timeout=None) -> bytes:
        if self.name not in self._store:
            raise FileNotFoundError(self.name)
        return self._store[self.name][0]

    def delete(self) -> None:
        self._store.pop(self.name, None)


class _FakeBucket:
    def __init__(self):
        self.store: dict[str, tuple[bytes, str]] = {}

    def blob(self, name: str) -> _FakeBlob:
        return _FakeBlob(self.store, name)


class _FakeGCSClient:
    def __init__(self):
        self.bucket_obj = _FakeBucket()

    def bucket(self, _name: str) -> _FakeBucket:
        return self.bucket_obj


def test_gcs_storage_roundtrip_temp_cleanup_and_traversal_block():
    fake_client = _FakeGCSClient()
    storage = GCSMediaStorage("my-proj-storycraft-media", project_id="my-proj", client=fake_client)

    stored = storage.put_bytes(b"\x89PNG\r\n\x1a\nfake", ".png", mime_type="image/png")
    assert stored.endswith(".png")
    assert storage.exists(stored) is True
    assert f"media/{stored}" in fake_client.bucket_obj.store
    assert storage.get_bytes(stored) == b"\x89PNG\r\n\x1a\nfake"

    # local_copy downloads cleanly and removes temp file on context exit
    with storage.local_copy(stored) as local_p:
        assert local_p.exists()
        assert local_p.read_bytes() == b"\x89PNG\r\n\x1a\nfake"
        captured_path = local_p
    assert not captured_path.exists()

    # Path traversal / invalid object keys must be rejected
    for bad in ("../secret.png", "media/../../etc/passwd", "not-hex.png", "a" * 32 + ".sh"):
        with pytest.raises(ValueError):
            storage.get_bytes(bad)

    storage.delete(stored)
    assert storage.exists(stored) is False


def test_gcp_secret_manager_validation_and_caching(monkeypatch: pytest.MonkeyPatch):
    gcp_secrets.clear_secret_cache()

    # Invalid project/secret identifiers are rejected before calling SDK
    assert gcp_secrets.fetch_gcp_secret("../bad", project_id="good-proj") is None
    assert gcp_secrets.fetch_gcp_secret("good-secret", project_id="bad/proj") is None

    mock_client = MagicMock()
    mock_resp = types.SimpleNamespace(payload=types.SimpleNamespace(data=b"super-secret-value-1234567890"))
    mock_client.access_secret_version.return_value = mock_resp

    fake_sm_module = types.SimpleNamespace(SecretManagerServiceClient=lambda: mock_client)
    monkeypatch.setitem(__import__("sys").modules, "google.cloud.secretmanager", fake_sm_module)
    monkeypatch.setattr(__import__("google.cloud"), "secretmanager", fake_sm_module, raising=False)

    val1 = gcp_secrets.fetch_gcp_secret("storycraft-gemini-api-key", project_id="storycraft-prod")
    val2 = gcp_secrets.fetch_gcp_secret("storycraft-gemini-api-key", project_id="storycraft-prod")
    assert val1 == "super-secret-value-1234567890"
    assert val2 == val1
    # Cached after first fetch
    assert mock_client.access_secret_version.call_count == 1
    gcp_secrets.clear_secret_cache()


def test_gcp_auth_mode_resolution_and_cloud_run_cookie(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("STUDIO_MOCK_MODE", "auto")
    monkeypatch.setenv("GEMINI_AUTH_MODE", "auto")
    monkeypatch.setenv("GCP_PROJECT_ID", "my-storycraft-gcp")
    monkeypatch.setenv("GCP_LOCATION", "global")
    monkeypatch.setenv("GCS_BUCKET_NAME", "my-storycraft-gcp-storycraft-media")
    monkeypatch.setenv("STORAGE_BACKEND", "auto")
    monkeypatch.setenv("K_SERVICE", "storycraft")

    cfg = get_settings()
    assert cfg.resolved_auth_mode == "vertex"
    assert cfg.is_mock_mode is False
    assert cfg.storage_backend == "gcs"
    assert cfg.use_https_cookies is True
    assert get_session_cookie_name() == "__Host-storycraft_sid"

    # Verify GeminiService instantiates enterprise=True client with GCP project & location
    captured_kwargs = {}

    class _DummyClient:
        def __init__(self, **kwargs):
            captured_kwargs.update(kwargs)

    import app.services.gemini_client as gc_mod
    monkeypatch.setattr(gc_mod.genai, "Client", _DummyClient)
    GeminiService()._client(timeout_sec=90)
    assert captured_kwargs.get("enterprise") is True
    assert captured_kwargs.get("project") == "my-storycraft-gcp"
    assert captured_kwargs.get("location") == "global"


def test_storycraft_branding_and_gcp_health_metadata(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STUDIO_MOCK_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "auto")
    monkeypatch.setenv("GCP_PROJECT_ID", "demo-storycraft-proj")
    monkeypatch.setenv("GCS_BUCKET_NAME", "demo-storycraft-proj-storycraft-media")
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["app"] == "StoryCraft"
        assert health["gcp"]["project_id"] == "demo-storycraft-proj"
        assert health["gcp"]["storage_backend"] == "gcs"
        assert health["gcp"]["gcs_bucket_configured"] is True

        html = client.get("/").text
        assert "StoryCraft" in html


def test_vertex_image_tts_and_video_routing(monkeypatch: pytest.MonkeyPatch):
    import base64

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("STUDIO_MOCK_MODE", "auto")
    monkeypatch.setenv("GEMINI_AUTH_MODE", "vertex")
    monkeypatch.setenv("GCP_PROJECT_ID", "delta-storycraft")
    monkeypatch.setenv("GCP_LOCATION", "global")

    import app.services.gemini_client as gc_mod

    calls = []

    class _FakeModels:
        def generate_content(self, **kwargs):
            calls.append(("models.generate_content", kwargs["model"], kwargs.get("contents")))
            if "tts" in kwargs["model"]:
                # Return raw L16 PCM to verify automatic RIFF WAV wrapping
                part = types.SimpleNamespace(
                    inline_data=types.SimpleNamespace(data=b"\x00\x00" * 1000, mime_type="audio/L16;rate=24000")
                )
            else:
                part = types.SimpleNamespace(
                    inline_data=types.SimpleNamespace(data=b"\x89PNG\r\n\x1a\nfakeimg", mime_type="image/png")
                )
            return types.SimpleNamespace(candidates=[types.SimpleNamespace(content=types.SimpleNamespace(parts=[part]))])

    class _FakeInteractions:
        def create(self, **kwargs):
            calls.append(("interactions.create", kwargs["model"], kwargs.get("response_format")))
            ov = types.SimpleNamespace(
                data=base64.b64encode(b"\x00\x00\x00\x18ftypmp42fakevid").decode("utf-8"),
                uri=None,
                mime_type="video/mp4",
            )
            return types.SimpleNamespace(id="int_123", output_video=ov)

    class _FakeClient:
        def __init__(self, **kwargs):
            calls.append(("client", kwargs.get("enterprise"), kwargs.get("vertexai")))
            self.models = _FakeModels()
            self.interactions = _FakeInteractions()

    monkeypatch.setattr(gc_mod.genai, "Client", _FakeClient)
    svc = GeminiService()

    # 1. Image uses vertexai=True models.generate_content
    img_b, img_m = svc.generate_image("Watercolor boat", aspect_ratio="16:9")
    assert img_b.startswith(b"\x89PNG")
    assert img_m == "image/png"

    # 2. TTS uses vertexai=True models.generate_content, passes style in speech_metadata (never spoken in text), and wraps PCM to WAV
    wav_b, wav_m = svc.generate_tts("Hello world", voice="Charon", style="Warm whimsical storyteller.")
    assert wav_b.startswith(b"RIFF") and wav_b[8:12] == b"WAVE"
    assert wav_m == "audio/wav"
    tts_call = next(c for c in calls if c[0] == "models.generate_content" and "tts" in c[1])
    tts_part = tts_call[2].parts[0]
    assert tts_part.text == "Hello world"
    assert tts_part.speech_metadata is not None
    assert tts_part.speech_metadata.style == "Warm whimsical storyteller."

    # 3. Video uses enterprise=True interactions.create with inline output_video.data (no delivery="uri")
    vid_b, iid = svc.generate_scene_video("Slow ocean dolly", reference_media_ids=[], duration_sec=4)
    assert b"ftyp" in vid_b
    assert iid == "int_123"
    vid_call = next(c for c in calls if c[0] == "interactions.create")
    assert "delivery" not in vid_call[2]
