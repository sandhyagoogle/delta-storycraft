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
        self.size = None

    def upload_from_string(self, data: bytes, content_type: str = "application/octet-stream", timeout=None):
        self._store[self.name] = (data, content_type)
        self.size = len(data)

    def exists(self) -> bool:
        return self.name in self._store

    def reload(self, timeout=None) -> None:
        if self.name not in self._store:
            raise FileNotFoundError(self.name)
        self.size = len(self._store[self.name][0])

    def download_as_bytes(self, start=None, end=None, timeout=None) -> bytes:
        if self.name not in self._store:
            raise FileNotFoundError(self.name)
        raw = self._store[self.name][0]
        if start is None and end is None:
            return raw
        s = 0 if start is None else int(start)
        e = len(raw) - 1 if end is None else min(int(end), len(raw) - 1)
        return raw[s : e + 1]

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


def test_gcs_media_http_range_seeking_and_head(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """GCS-backed /api/media/{id} must advertise Accept-Ranges and serve RFC 9110 206 Partial Content for scrubbing."""
    import app.routers.media as media_router
    from app.db import db

    db_path = tmp_path / "range_test.db"
    monkeypatch.setattr(db, "db_path", db_path)
    db.init()

    fake_client = _FakeGCSClient()
    fake_storage = GCSMediaStorage("test-storycraft-media", project_id="test-proj", client=fake_client)
    monkeypatch.setattr(media_router, "get_media_storage", lambda: fake_storage)
    monkeypatch.setattr(media_router, "MEDIA_RANGE_CHUNK_BYTES", 4096)

    # Create deterministic 12 KB payload so byte ranges are verifiable to the exact byte
    payload = bytes(i % 251 for i in range(12_000))
    stored = fake_storage.put_bytes(payload, ".mp4", mime_type="video/mp4")
    proj = db.create_project(
        "Range Seek Film",
        "Prompt",
        "General audiences",
        10,
        "16:9",
        "720p",
        "cinema_dramatic",
        "Charon",
        "Warm documentary tone",
        [],
    )
    media_rec = db.create_media_file(proj["id"], stored, "video/mp4", len(payload))
    mid = media_rec["id"]

    with TestClient(app) as client:
        assert client.get("/api/auth/session").status_code == 200

        # 1. HEAD returns Accept-Ranges + exact Content-Length with empty body
        r_head = client.head(f"/api/media/{mid}")
        assert r_head.status_code == 200
        assert r_head.headers["accept-ranges"] == "bytes"
        assert r_head.headers["content-length"] == str(len(payload))
        assert r_head.content == b""

        # 2. Explicit Range: bytes=0-1023 -> 206 Partial Content with exact 1024 bytes
        r_slice = client.get(f"/api/media/{mid}", headers={"Range": "bytes=0-1023"})
        assert r_slice.status_code == 206
        assert r_slice.headers["accept-ranges"] == "bytes"
        assert r_slice.headers["content-range"] == f"bytes 0-1023/{len(payload)}"
        assert r_slice.headers["content-length"] == "1024"
        assert r_slice.content == payload[:1024]

        # 3. Open-ended Range: bytes=0- (Chrome initial <video> probe) -> capped chunk + accurate total
        r_open = client.get(f"/api/media/{mid}", headers={"Range": "bytes=0-"})
        assert r_open.status_code == 206
        assert r_open.headers["content-range"] == f"bytes 0-4095/{len(payload)}"
        assert r_open.content == payload[:4096]

        # 4. Mid-file seek Range: bytes=5000- -> returns next chunk starting at 5000
        r_mid = client.get(f"/api/media/{mid}", headers={"Range": "bytes=5000-"})
        assert r_mid.status_code == 206
        assert r_mid.headers["content-range"] == f"bytes 5000-9095/{len(payload)}"
        assert r_mid.content == payload[5000:9096]

        # 5. Suffix Range: bytes=-256 (tail probe) -> last 256 bytes
        r_tail = client.get(f"/api/media/{mid}", headers={"Range": "bytes=-256"})
        assert r_tail.status_code == 206
        assert r_tail.headers["content-range"] == f"bytes {len(payload) - 256}-{len(payload) - 1}/{len(payload)}"
        assert r_tail.content == payload[-256:]

        # 6. Out-of-bounds Range -> 416 Range Not Satisfiable
        r_oob = client.get(f"/api/media/{mid}", headers={"Range": "bytes=999999-"})
        assert r_oob.status_code == 416
        assert r_oob.headers["content-range"] == f"bytes */{len(payload)}"

        # 7. Plain GET (no Range) -> 200 OK full payload with Accept-Ranges advertised
        r_full = client.get(f"/api/media/{mid}")
        assert r_full.status_code == 200
        assert r_full.headers["accept-ranges"] == "bytes"
        assert r_full.content == payload


def _parse_top_level_mp4_atoms(data: bytes) -> list[str]:
    import struct

    atoms: list[str] = []
    pos = 0
    while pos + 8 <= len(data):
        size, typ = struct.unpack(">I4s", data[pos : pos + 8])
        if size == 1 and pos + 16 <= len(data):
            size = struct.unpack(">Q", data[pos + 8 : pos + 16])[0]
        elif size == 0:
            size = len(data) - pos
        if size < 8:
            break
        atoms.append(typ.decode("latin1"))
        pos += size
    return atoms


def test_assembled_and_mock_mp4_are_progressive_faststart_seekable(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """Both mock clips and Step 5 assembled films must be non-fragmented progressive +faststart MP4s (moov before mdat)."""
    import io
    import av
    from app.db import db
    from app.services import assembler
    from app.services.storage import LocalMediaStorage

    db_path = tmp_path / "mp4_seek.db"
    media_dir = tmp_path / "media"
    monkeypatch.setattr(db, "db_path", db_path)
    db.init()
    local_store = LocalMediaStorage(root=media_dir)
    monkeypatch.setattr(assembler, "get_media_storage", lambda: local_store)

    # 1. Mock scene MP4 must have moov before mdat and zero fragmented moof boxes
    from PIL import Image

    still_buf = io.BytesIO()
    Image.new("RGB", (640, 360), (24, 36, 58)).save(still_buf, format="PNG")
    mock_bytes, mime, ext = assembler.render_mock_scene_mp4(still_buf.getvalue(), duration_sec=3)
    assert mime == "video/mp4" and ext == ".mp4"
    mock_atoms = _parse_top_level_mp4_atoms(mock_bytes)
    assert "ftyp" in mock_atoms and "moov" in mock_atoms and "mdat" in mock_atoms
    assert mock_atoms.index("moov") < mock_atoms.index("mdat")
    assert "moof" not in mock_atoms

    # 2. Assembled 2-scene final film must ALSO be interleaved progressive +faststart (moov before mdat, zero moof)
    proj = db.create_project(
        "Faststart Film",
        "Prompt",
        "General audiences",
        6,
        "16:9",
        "720p",
        "cinema_dramatic",
        "Charon",
        "Warm documentary tone",
        [],
    )
    s1 = db.create_scene(proj["id"], 1, "Scene 1", "Beat 1", "", "", "Action 1", "Sound 1", [], duration_sec=3)
    s2 = db.create_scene(proj["id"], 2, "Scene 2", "Beat 2", "", "", "Action 2", "Sound 2", [], duration_sec=3)
    for sc in (s1, s2):
        fn = local_store.put_bytes(mock_bytes, ".mp4", mime_type="video/mp4")
        mf = db.create_media_file(proj["id"], fn, "video/mp4", len(mock_bytes))
        db.update_scene(sc["id"], video_media_id=mf["id"], status="rendered")

    res = assembler.assemble_project_film(proj["id"], crossfade_sec=0.25, include_subtitles=False)
    final_rec = db.get_media_file(res["final_video_media_id"])
    assert final_rec is not None
    final_bytes = local_store.get_bytes(final_rec["stored_filename"])
    final_atoms = _parse_top_level_mp4_atoms(final_bytes)
    assert final_atoms[0] == "ftyp"
    assert "moov" in final_atoms and "mdat" in final_atoms
    assert final_atoms.index("moov") < final_atoms.index("mdat")
    assert "moof" not in final_atoms

    with av.open(io.BytesIO(final_bytes)) as container:
        assert len(container.streams.video) == 1
        assert len(container.streams.audio) == 1
        assert container.streams.audio[0].channels == 2
        assert (container.duration or 0) / float(av.time_base) >= 5.0


def test_legacy_fragmented_mp4_remux_and_gcs_local_cache_range_serving(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """Legacy fragmented moof MP4s must cleanly remux to +faststart, and GCS local SSD cache must serve <1ms 206 Ranges with ETag."""
    import io
    import av
    from PIL import Image
    import app.routers.media as media_router
    from app.db import db
    from app.services.assembler import is_fragmented_mp4, remux_mp4_bytes_to_faststart

    # 1. Build a fragmented empty_moov MP4 (legacy format) and verify is_fragmented_mp4 + remux_mp4_bytes_to_faststart
    frag_buf = io.BytesIO()
    with av.open(frag_buf, mode="w", format="mp4", options={"movflags": "frag_keyframe+empty_moov"}) as out:
        vs = out.add_stream("mpeg4", rate=12)
        vs.width, vs.height, vs.pix_fmt = 160, 90, "yuv420p"
        img = Image.new("RGB", (160, 90), (40, 80, 120))
        for _ in range(24):
            for pkt in vs.encode(av.VideoFrame.from_image(img)):
                out.mux(pkt)
        for pkt in vs.encode():
            out.mux(pkt)
    frag_bytes = frag_buf.getvalue()
    assert is_fragmented_mp4(frag_bytes[:65536]) is True

    repaired = remux_mp4_bytes_to_faststart(frag_bytes)
    assert repaired is not None
    assert is_fragmented_mp4(repaired[:65536]) is False
    atoms = _parse_top_level_mp4_atoms(repaired)
    assert "moov" in atoms and "mdat" in atoms and "moof" not in atoms
    assert atoms.index("moov") < atoms.index("mdat")

    # 2. GCSMediaStorage with local SSD LRU cache must serve Range/206 + ETag directly from cached file
    db_path = tmp_path / "cache_range.db"
    cache_dir = tmp_path / "media_cache"
    monkeypatch.setattr(db, "db_path", db_path)
    db.init()

    fake_client = _FakeGCSClient()
    cached_storage = GCSMediaStorage(
        "test-storycraft-media",
        project_id="test-proj",
        client=fake_client,
        cache_dir=cache_dir,
    )
    monkeypatch.setattr(media_router, "get_media_storage", lambda: cached_storage)

    stored = cached_storage.put_bytes(repaired, ".mp4", mime_type="video/mp4")
    # put_bytes populates the local SSD cache automatically
    cached_file = cached_storage.get_cached_local_path(stored)
    assert cached_file is not None and cached_file.exists()

    proj = db.create_project("Cached Seek Film", "Prompt", "All", 10, "16:9", "720p", "fable_legend", "Charon", "Warm", [])
    mrec = db.create_media_file(proj["id"], stored, "video/mp4", len(repaired))

    with TestClient(app) as client:
        assert client.get("/api/auth/session").status_code == 200
        mtime_before = cached_file.stat().st_mtime_ns

        r1 = client.get(f"/api/media/{mrec['id']}", headers={"Range": "bytes=0-1023"})
        assert r1.status_code == 206
        assert r1.headers["accept-ranges"] == "bytes"
        etag_1 = r1.headers["etag"]
        lm_1 = r1.headers["last-modified"]
        assert r1.headers["content-range"] == f"bytes 0-1023/{len(repaired)}"
        assert r1.content == repaired[:1024]

        # Subsequent scrub requests with If-Range: <ETag> and If-Range: <Last-Modified> must NEVER downgrade to 200 OK
        r2 = client.get(
            f"/api/media/{mrec['id']}",
            headers={"Range": "bytes=1024-2047", "If-Range": etag_1},
        )
        assert r2.status_code == 206
        assert r2.headers["etag"] == etag_1
        assert r2.headers["last-modified"] == lm_1
        assert r2.headers["content-range"] == f"bytes 1024-2047/{len(repaired)}"
        assert r2.content == repaired[1024:2048]

        r3 = client.get(
            f"/api/media/{mrec['id']}",
            headers={"Range": "bytes=2048-3071", "If-Range": lm_1},
        )
        assert r3.status_code == 206
        assert r3.headers["etag"] == etag_1
        assert r3.headers["last-modified"] == lm_1
        assert r3.content == repaired[2048:3072]

        # Reading from cache must NEVER mutate st_mtime on disk (which would corrupt ETag/Last-Modified)
        assert cached_file.stat().st_mtime_ns == mtime_before

        # Cold GCS cache-miss -> warm SSD cache-hit transition must emit identical ETag & Last-Modified
        cached_storage._cache.delete(stored)
        assert cached_storage.get_cached_local_path(stored) is None
        r_cold = client.get(f"/api/media/{mrec['id']}", headers={"Range": "bytes=0-511"})
        assert r_cold.status_code == 206
        assert r_cold.headers["etag"] == etag_1
        assert r_cold.headers["last-modified"] == lm_1

        cached_storage._cache.put_bytes(stored, repaired)
        r_warm_seek = client.get(
            f"/api/media/{mrec['id']}",
            headers={"Range": "bytes=512-1023", "If-Range": r_cold.headers["etag"]},
        )
        assert r_warm_seek.status_code == 206
        assert r_warm_seek.headers["etag"] == etag_1
        assert r_warm_seek.content == repaired[512:1024]

        # Mismatched If-Range cleanly falls back to 200 OK per RFC 9110
        r_stale = client.get(
            f"/api/media/{mrec['id']}",
            headers={"Range": "bytes=512-1023", "If-Range": '"stale-etag"'},
        )
        assert r_stale.status_code == 200
        assert r_stale.content == repaired


def test_streaming_assembler_low_ram_compact_audio_and_progress(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """Streaming frame iterator + compact float32 audio arrays must yield exact resampled/held frames and report progress."""
    import array
    import io
    from PIL import Image
    from app.db import db
    from app.services import assembler
    from app.services.storage import LocalMediaStorage

    db_path = tmp_path / "stream_asm.db"
    media_dir = tmp_path / "media"
    monkeypatch.setattr(db, "db_path", db_path)
    db.init()
    local_store = LocalMediaStorage(root=media_dir)
    monkeypatch.setattr(assembler, "get_media_storage", lambda: local_store)

    still_buf = io.BytesIO()
    Image.new("RGB", (640, 360), (42, 64, 96)).save(still_buf, format="PNG")
    clip_bytes, _, _ = assembler.render_mock_scene_mp4(still_buf.getvalue(), duration_sec=2)
    clip_path = tmp_path / "clip.mp4"
    clip_path.write_bytes(clip_bytes)

    # 1. Demux frame counter & streaming iterator (both exact match, resample up/down, and TTS extra_hold_frames)
    src_cnt = assembler._count_video_frames(clip_path)
    assert src_cnt == 2 * assembler.TARGET_FPS

    gen = assembler._iter_resampled_clip_frames(clip_path, 320, 180, target_count=30, extra_hold_frames=7)
    streamed = list(gen)
    assert len(streamed) == 37
    assert all(img.size == (320, 180) for img in streamed)

    # 2. Compact float32 array storage (4 bytes/sample instead of 32 bytes for Python list[float])
    dec_l, dec_r = assembler._decode_audio_stereo_float(clip_path, assembler.AUDIO_SAMPLE_RATE)
    assert isinstance(dec_l, array.array) and dec_l.typecode == "f"
    assert isinstance(dec_r, array.array) and dec_r.typecode == "f"
    assert dec_l.itemsize == 4

    # 3. Full multi-scene assembly reports monotonic progress callbacks & produces valid faststart MP4
    proj = db.create_project(
        "Streaming Assembly Film",
        "Prompt",
        "General audiences",
        6,
        "16:9",
        "720p",
        "cinema_dramatic",
        "Charon",
        "Warm tone",
        [],
    )
    for idx in (1, 2, 3):
        sc = db.create_scene(proj["id"], idx, f"Scene {idx}", "Beat", "", "", "Action", "Sound", [], duration_sec=2)
        fn = local_store.put_bytes(clip_bytes, ".mp4", mime_type="video/mp4")
        mf = db.create_media_file(proj["id"], fn, "video/mp4", len(clip_bytes))
        db.update_scene(sc["id"], video_media_id=mf["id"], status="rendered")

    progress_events: list[tuple[int, str]] = []
    res = assembler.assemble_project_film(
        proj["id"],
        crossfade_sec=0.25,
        include_subtitles=True,
        progress_cb=lambda pct, msg: progress_events.append((pct, msg)),
    )
    assert res["scene_count"] == 3
    assert res["final_video_media_id"]
    assert res["final_srt_media_id"]
    assert len(progress_events) >= 5
    pcts = [p for p, _ in progress_events]
    assert pcts == sorted(pcts)
    assert any("Encoding Scene 1/3" in m for _, m in progress_events)
    assert any("Encoding Scene 3/3" in m for _, m in progress_events)
    assert any("Mastering True Stereo" in m for _, m in progress_events)
