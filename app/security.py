"""Security controls: local session auth, CSRF synchronizer, rate limiting, safe paths, and upload validation."""

from __future__ import annotations

import hmac
import hashlib
import io
import logging
import os
import re
import secrets
import tempfile
import threading
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, Request, Response
import av
from PIL import Image, UnidentifiedImageError

from app.config import (
    ALLOWED_IMAGE_MIME_EXT,
    MAX_AUDIO_UPLOAD_BYTES,
    MAX_MUSIC_TRACK_SEC,
    MAX_MUSIC_UPLOAD_BYTES,
    MAX_REFERENCE_AUDIO_SEC,
    MAX_REFERENCE_VIDEO_SEC,
    MAX_UPLOAD_BYTES,
    MAX_VIDEO_UPLOAD_BYTES,
    MEDIA_DIR,
    get_settings,
)

logger = logging.getLogger("storycraft.security")

# Strict allow-list for server-generated media filenames stored in MEDIA_DIR
SAFE_MEDIA_FILENAME_RE = re.compile(r"^[a-f0-9]{32}\.(png|jpg|webp|wav|mp3|mp4|srt)$")
UUID_RE = re.compile(r"^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$")

SESSION_TTL_SEC = 8 * 3600
SESSION_IDLE_TIMEOUT_SEC = 2 * 3600


def _resolve_session_secret() -> bytes:
    """Resolve session signing secret (Env -> GCP Secret Manager -> CSPRNG ephemeral fallback).

    Never uses a hardcoded literal fallback.
    """
    env_secret = os.environ.get("STUDIO_SESSION_SECRET", "").strip()
    if env_secret and len(env_secret) >= 32:
        return env_secret.encode("utf-8")

    settings = get_settings()
    if settings.gcp_project_id and settings.use_secret_manager:
        from app.services.gcp_secrets import fetch_gcp_secret

        sm_secret = fetch_gcp_secret(settings.gcp_session_secret_name)
        if sm_secret and len(sm_secret) >= 32:
            return sm_secret.encode("utf-8")

    logger.warning(
        "STUDIO_SESSION_SECRET not set; generating ephemeral instance-isolated session secret "
        "(suitable for single-user local MVP only; configure GCP Secret Manager for Cloud Run)."
    )
    return secrets.token_bytes(32)


_SESSION_SECRET = _resolve_session_secret()


@dataclass
class SessionRecord:
    session_id: str
    csrf_token: str
    created_at: float
    last_seen_at: float
    authenticated: bool = True


_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
MIN_STUDIO_PASSWORD_LEN = 8
MAX_STUDIO_PASSWORD_LEN = 128


def hash_studio_password(password: str) -> str:
    """Hash a studio password with memory-hard scrypt and a fresh 128-bit CSPRNG salt.

    Enforces minimum 8 characters (12+ recommended) up to 128 characters while allowing all characters.
    TODO(security): For multi-user SaaS, layer OAuth 2.0 / OIDC + MFA and leaked-password screening
    (e.g. k-anonymity HIBP check) on top of per-user credential storage.
    """
    if not isinstance(password, str) or len(password) < MIN_STUDIO_PASSWORD_LEN:
        raise ValueError(f"Studio password must be at least {MIN_STUDIO_PASSWORD_LEN} characters long.")
    if len(password) > MAX_STUDIO_PASSWORD_LEN:
        raise ValueError(f"Studio password must be at most {MAX_STUDIO_PASSWORD_LEN} characters long.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_studio_password(password: str, stored_hash: str) -> bool:
    """Verify a candidate password against a salted scrypt hash in constant time."""
    if not password or not stored_hash or len(password) > MAX_STUDIO_PASSWORD_LEN:
        return False
    parts = stored_hash.strip().split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        if n < 1024 or n > 1048576 or (n & (n - 1)) != 0:
            return False
        if not (1 <= r <= 32) or not (1 <= p <= 16):
            return False
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
        if len(salt) < 16 or len(expected) < 32:
            return False
        computed = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
        return hmac.compare_digest(computed, expected)
    except (ValueError, TypeError):
        return False


def resolve_studio_password_hash() -> Optional[str]:
    """Resolve the salted scrypt studio password hash (Env -> GCP Secret Manager). Never logs secrets."""
    settings = get_settings()
    if settings.studio_password_hash_env:
        return settings.studio_password_hash_env
    if settings.gcp_project_id and settings.use_secret_manager:
        from app.services.gcp_secrets import fetch_gcp_secret

        sm_val = fetch_gcp_secret(settings.gcp_password_hash_secret_name)
        if sm_val:
            return sm_val.strip()
    return None


def is_password_auth_required() -> bool:
    """Return True whenever app-level password login is enforced.

    Defaults to True on Cloud Run (fail-closed) unless explicitly disabled via
    STUDIO_PASSWORD_REQUIRED=false (e.g., when authentication is enforced by Google Cloud IAP).
    """
    settings = get_settings()
    if settings.studio_password_required_setting in ("0", "false", "no"):
        return False
    if settings.studio_password_required:
        return True
    return bool(resolve_studio_password_hash())


def get_client_ip(request: Request) -> str:
    """Extract client IP safely (honoring X-Forwarded-For behind Cloud Run load balancer)."""
    if get_settings().is_cloud_run:
        xff = request.headers.get("x-forwarded-for", "").strip()
        if xff:
            return xff.split(",")[0].strip()[:64] or "unknown"
    return (request.client.host if request.client else "local") or "local"


class SessionStore:
    """In-memory server-side session store with expiry, idle timeout, and auth-state tracking.

    TODO(security): For multi-user SaaS, back sessions with Redis / DB tied to OAuth 2.0 / OIDC
    user identities, add MFA, and enforce per-user RBAC ownership checks on every resource query.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, SessionRecord] = {}

    def _sign(self, session_id: str) -> str:
        sig = hmac.new(_SESSION_SECRET, session_id.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"{session_id}.{sig}"

    def _verify_cookie(self, cookie_val: str) -> Optional[str]:
        if not cookie_val or "." not in cookie_val:
            return None
        parts = cookie_val.split(".", 1)
        if len(parts) != 2:
            return None
        session_id, provided_sig = parts
        expected_sig = hmac.new(_SESSION_SECRET, session_id.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            return None
        return session_id

    def create(self, *, authenticated: bool = True) -> tuple[SessionRecord, str]:
        now = time.time()
        sid = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        rec = SessionRecord(
            session_id=sid,
            csrf_token=csrf,
            created_at=now,
            last_seen_at=now,
            authenticated=authenticated,
        )
        with self._lock:
            self._purge_expired_locked(now)
            self._sessions[sid] = rec
        return rec, self._sign(sid)

    def rotate_to_authenticated(self, old_cookie_val: Optional[str]) -> tuple[SessionRecord, str]:
        """Invalidate any pre-auth session ID and mint a fresh authenticated session ID + CSRF token."""
        if old_cookie_val:
            self.invalidate(old_cookie_val)
        return self.create(authenticated=True)

    def get_valid(self, cookie_val: Optional[str]) -> Optional[SessionRecord]:
        if not cookie_val:
            return None
        sid = self._verify_cookie(cookie_val)
        if not sid:
            return None
        now = time.time()
        with self._lock:
            rec = self._sessions.get(sid)
            if not rec:
                return None
            if (now - rec.created_at) > SESSION_TTL_SEC or (now - rec.last_seen_at) > SESSION_IDLE_TIMEOUT_SEC:
                self._sessions.pop(sid, None)
                return None
            rec.last_seen_at = now
            return rec

    def invalidate(self, cookie_val: Optional[str]) -> None:
        if not cookie_val:
            return
        sid = self._verify_cookie(cookie_val)
        if not sid:
            return
        with self._lock:
            self._sessions.pop(sid, None)

    def invalidate_all(self) -> None:
        with self._lock:
            self._sessions.clear()

    def _purge_expired_locked(self, now: float) -> None:
        expired = [
            sid
            for sid, rec in self._sessions.items()
            if (now - rec.created_at) > SESSION_TTL_SEC or (now - rec.last_seen_at) > SESSION_IDLE_TIMEOUT_SEC
        ]
        for sid in expired:
            self._sessions.pop(sid, None)


session_store = SessionStore()


def get_session_cookie_name() -> str:
    # Use __Host- cookie prefix whenever served over HTTPS (automatic on Cloud Run); fall back on localhost HTTP
    # TODO(security): Always run behind TLS with STUDIO_HTTPS=true in production so __Host- + Secure are mandatory.
    return "__Host-storycraft_sid" if get_settings().use_https_cookies else "storycraft_sid"


def set_session_cookie(response: Response, signed_cookie: str) -> None:
    use_https = get_settings().use_https_cookies
    response.set_cookie(
        key=get_session_cookie_name(),
        value=signed_cookie,
        httponly=True,
        secure=use_https,
        samesite="strict",
        path="/",
        max_age=SESSION_TTL_SEC,
    )


def clear_session_cookie(response: Response) -> None:
    use_https = get_settings().use_https_cookies
    response.delete_cookie(
        key=get_session_cookie_name(),
        httponly=True,
        secure=use_https,
        samesite="strict",
        path="/",
    )


def require_csrf_session(request: Request) -> SessionRecord:
    """Require a valid server-side session (pre-auth or authenticated) + CSRF token (used by login)."""
    cookie_val = request.cookies.get(get_session_cookie_name())
    rec = session_store.get_valid(cookie_val)
    if rec is None:
        raise HTTPException(status_code=401, detail="Session expired. Reload the page and sign in again.")
    provided_csrf = request.headers.get("x-csrf-token", "")
    if not provided_csrf or not hmac.compare_digest(provided_csrf, rec.csrf_token):
        raise HTTPException(status_code=403, detail="Invalid or missing CSRF token.")
    return rec


def require_authenticated_session(request: Request) -> SessionRecord:
    """Enforce valid authenticated server-side session on API endpoints, plus CSRF token on POST."""
    cookie_val = request.cookies.get(get_session_cookie_name())
    rec = session_store.get_valid(cookie_val)
    if rec is None or not rec.authenticated:
        raise HTTPException(status_code=401, detail="Authentication required. Sign in to unlock StoryCraft.")

    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        provided_csrf = request.headers.get("x-csrf-token", "")
        if not provided_csrf or not hmac.compare_digest(provided_csrf, rec.csrf_token):
            raise HTTPException(status_code=403, detail="Invalid or missing CSRF token.")
    return rec


class SlidingWindowRateLimiter:
    """Thread-safe per-client sliding window rate limiter for all API routes."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, client_key: str, bucket: str, limit: int, window_sec: int = 60) -> None:
        now = time.time()
        cutoff = now - window_sec
        key = (client_key, bucket)
        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(status_code=429, detail="Rate limit exceeded. Please wait briefly.")
            q.append(now)


rate_limiter = SlidingWindowRateLimiter()


def validate_uuid(value: str, label: str = "id") -> str:
    if not value or not UUID_RE.match(value):
        raise HTTPException(status_code=400, detail=f"Invalid {label} format.")
    return value


def resolve_safe_media_path(stored_filename: str, media_root: Optional[Path] = None) -> Path:
    """Strictly validate a server-generated media filename and enforce directory boundary."""
    root = (media_root or MEDIA_DIR).resolve()
    base = os.path.basename(stored_filename or "")
    if base != stored_filename or not SAFE_MEDIA_FILENAME_RE.match(base):
        raise HTTPException(status_code=400, detail="Invalid media file identifier.")
    resolved = (root / base).resolve()
    root_prefix = str(root) + os.sep
    if not str(resolved).startswith(root_prefix):
        raise HTTPException(status_code=400, detail="Media path outside storage boundary.")
    return resolved


def write_private_media_bytes(raw_bytes: bytes, ext: str, media_root: Optional[Path] = None) -> tuple[str, Path]:
    """Write media bytes to MEDIA_DIR under a fresh unpredictable UUID filename (non-executable)."""
    clean_ext = ext.lower()
    if clean_ext not in (".png", ".jpg", ".webp", ".wav", ".mp3", ".mp4", ".srt"):
        raise ValueError(f"Unsupported media extension: {ext}")
    root = (media_root or MEDIA_DIR).resolve()
    root.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{clean_ext}"
    target = resolve_safe_media_path(filename, root)
    target.write_bytes(raw_bytes)
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return filename, target


def validate_and_store_image_upload(
    raw_bytes: bytes,
    claimed_filename: str,
    media_root: Optional[Path] = None,
) -> tuple[str, str, int, Path]:
    """Validate uploaded image via size cap, extension allow-list, magic bytes, and Pillow re-encode.

    Re-encoding strips trailing polyglot payloads and EXIF metadata while verifying full image structure.
    TODO(security): In multi-user cloud environments, integrate malware/AV scanning before persistent storage.
    """
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded image exceeds 10 MB size limit.")

    safe_name = os.path.basename(claimed_filename or "")
    _, ext = os.path.splitext(safe_name.lower())
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        raise HTTPException(status_code=400, detail="Only PNG, JPEG, and WebP images are permitted.")

    # Verify magic bytes header before parsing
    is_png = raw_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    is_jpg = raw_bytes.startswith(b"\xff\xd8\xff")
    is_webp = raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP"
    if not (is_png or is_jpg or is_webp):
        raise HTTPException(status_code=400, detail="File signature does not match an allowed image type.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img_format = (img.format or "").upper()
            if img_format not in ("PNG", "JPEG", "WEBP"):
                raise HTTPException(status_code=400, detail="Unsupported decoded image format.")
            if img.width > 8192 or img.height > 8192 or img.width < 16 or img.height < 16:
                raise HTTPException(status_code=400, detail="Image dimensions must be between 16px and 8192px.")
            # Re-encode to clean PNG to strip metadata/EXIF and ensure canonical safe bytes
            out_buf = io.BytesIO()
            rgb_img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
            rgb_img.save(out_buf, format="PNG", optimize=True)
            clean_bytes = out_buf.getvalue()
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image.")

    if media_root is not None:
        stored_name, target_path = write_private_media_bytes(clean_bytes, ".png", media_root=media_root)
        return stored_name, "image/png", len(clean_bytes), target_path

    from app.services.storage import get_media_storage

    storage = get_media_storage()
    stored_name = storage.put_bytes(clean_bytes, ".png", mime_type="image/png")
    target_path = resolve_safe_media_path(stored_name) if hasattr(storage, "root") else Path(stored_name)
    return stored_name, "image/png", len(clean_bytes), target_path


def validate_and_store_video_upload(
    raw_bytes: bytes,
    claimed_filename: str,
    media_root: Optional[Path] = None,
) -> tuple[str, str, int, str, str, int, float]:
    """Validate uploaded reference video via size cap, extension allow-list, magic bytes, and PyAV re-encode.

    Normalizes to a clean silent H.264 MP4 (<= 720p, <= MAX_REFERENCE_VIDEO_SEC) stripping metadata & audio,
    and extracts a canonical PNG keyframe for visual style preview and Cast & Sets conditioning.
    TODO(security): In multi-user cloud environments, integrate malware/AV scanning before persistent storage.
    """
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded video file is empty.")
    if len(raw_bytes) > MAX_VIDEO_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded video exceeds 50 MB size limit.")

    safe_name = os.path.basename(claimed_filename or "")
    _, ext = os.path.splitext(safe_name.lower())
    if ext not in (".mp4", ".mov", ".webm"):
        raise HTTPException(status_code=400, detail="Only MP4, MOV, and WebM reference videos are permitted.")

    is_isobmff = len(raw_bytes) >= 12 and raw_bytes[4:8] == b"ftyp"
    is_webm = raw_bytes.startswith(b"\x1a\x45\xdf\xa3")
    if ext in (".mp4", ".mov") and not is_isobmff:
        raise HTTPException(status_code=400, detail="File signature does not match a valid MP4/MOV video.")
    if ext == ".webm" and not is_webm:
        raise HTTPException(status_code=400, detail="File signature does not match a valid WebM video.")

    target_fps = 24
    max_out_frames = MAX_REFERENCE_VIDEO_SEC * target_fps
    max_decode_frames = MAX_REFERENCE_VIDEO_SEC * 120  # Hard frame cap against decompression bombs

    sampled_frames: list[Image.Image] = []
    out_w = 640
    out_h = 360

    try:
        with av.open(io.BytesIO(raw_bytes)) as container:
            if not container.streams.video:
                raise HTTPException(status_code=400, detail="Uploaded file does not contain a video stream.")
            vstream = container.streams.video[0]
            src_w = int(vstream.width or 0)
            src_h = int(vstream.height or 0)
            if src_w < 16 or src_h < 16 or src_w > 4096 or src_h > 4096:
                raise HTTPException(status_code=400, detail="Video dimensions must be between 16px and 4096px.")

            # Scale proportionally so longest side <= 1280 and both dimensions are even
            scale = min(1.0, 1280.0 / float(max(src_w, src_h)))
            out_w = max(16, int(src_w * scale) // 2 * 2)
            out_h = max(16, int(src_h * scale) // 2 * 2)

            src_fps = float(vstream.average_rate or vstream.guessed_rate or target_fps)
            if src_fps < 1.0 or src_fps > 120.0:
                src_fps = float(target_fps)

            decoded_count = 0
            next_sample_time = 0.0
            sample_step = 1.0 / float(target_fps)

            for frame in container.decode(video=0):
                if decoded_count >= max_decode_frames or len(sampled_frames) >= max_out_frames:
                    break
                if frame.pts is not None and vstream.time_base is not None:
                    frame_time = float(frame.pts * vstream.time_base)
                else:
                    frame_time = decoded_count / src_fps
                decoded_count += 1
                if frame_time > float(MAX_REFERENCE_VIDEO_SEC) + 0.05:
                    break
                if frame_time + 1e-4 >= next_sample_time:
                    img = frame.to_image().convert("RGB")
                    if img.size != (out_w, out_h):
                        img = img.resize((out_w, out_h), Image.Resampling.BILINEAR)
                    sampled_frames.append(img)
                    next_sample_time += sample_step
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Uploaded file could not be decoded as a valid video.")

    if not sampled_frames:
        raise HTTPException(status_code=400, detail="Uploaded video contained no readable frames.")

    # Extract a representative mid-clip keyframe as canonical PNG (strips EXIF/metadata)
    mid_frame = sampled_frames[len(sampled_frames) // 2]
    kf_buf = io.BytesIO()
    mid_frame.save(kf_buf, format="PNG", optimize=True)
    keyframe_bytes = kf_buf.getvalue()

    # Re-encode clean silent progressive +faststart H.264 MP4 (no original audio stream, no container metadata)
    try:
        with tempfile.TemporaryDirectory(prefix="storycraft_vid_upload_") as tmp_dir:
            out_path = Path(tmp_dir) / "clean.mp4"
            with av.open(str(out_path), mode="w", format="mp4", options={"movflags": "+faststart"}) as out:
                enc = out.add_stream("libx264", rate=target_fps)
                enc.width = out_w
                enc.height = out_h
                enc.pix_fmt = "yuv420p"
                enc.options = {"preset": "veryfast", "crf": "24", "g": str(target_fps * 2)}
                for idx, frame_img in enumerate(sampled_frames):
                    vf = av.VideoFrame.from_image(frame_img)
                    vf.pts = idx
                    for pkt in enc.encode(vf):
                        out.mux(pkt)
                for pkt in enc.encode(None):
                    out.mux(pkt)
            clean_mp4 = out_path.read_bytes()
    except Exception:
        raise HTTPException(status_code=400, detail="Failed to normalize uploaded reference video.")
    duration_sec = round(max(0.5, len(sampled_frames) / float(target_fps)), 2)

    if media_root is not None:
        vid_name, _ = write_private_media_bytes(clean_mp4, ".mp4", media_root=media_root)
        kf_name, _ = write_private_media_bytes(keyframe_bytes, ".png", media_root=media_root)
        return vid_name, "video/mp4", len(clean_mp4), kf_name, "image/png", len(keyframe_bytes), duration_sec

    from app.services.storage import get_media_storage

    storage = get_media_storage()
    vid_name = storage.put_bytes(clean_mp4, ".mp4", mime_type="video/mp4")
    kf_name = storage.put_bytes(keyframe_bytes, ".png", mime_type="image/png")
    return vid_name, "video/mp4", len(clean_mp4), kf_name, "image/png", len(keyframe_bytes), duration_sec


def validate_and_store_audio_upload(
    raw_bytes: bytes,
    claimed_filename: str,
    media_root: Optional[Path] = None,
) -> tuple[str, str, int, float]:
    """Validate uploaded audio via size cap, extension allow-list, magic bytes, and PyAV clean WAV re-encode.

    Re-encoding to 24kHz mono 16-bit PCM WAV strips container metadata and polyglots while capping duration.
    TODO(security): In multi-user cloud environments, integrate malware/AV scanning before persistent storage.
    """
    import wave

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")
    if len(raw_bytes) > MAX_AUDIO_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded audio exceeds 15 MB size limit.")

    safe_name = os.path.basename(claimed_filename or "")
    _, ext = os.path.splitext(safe_name.lower())
    if ext not in (".wav", ".mp3", ".m4a", ".ogg"):
        raise HTTPException(status_code=400, detail="Only WAV, MP3, M4A, and OGG audio files are permitted.")

    # Verify container magic bytes before decoding
    is_wav = len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE"
    is_mp3 = raw_bytes.startswith(b"ID3") or (len(raw_bytes) >= 2 and raw_bytes[0] == 0xFF and (raw_bytes[1] & 0xE0) == 0xE0)
    is_m4a = len(raw_bytes) >= 12 and raw_bytes[4:8] == b"ftyp"
    is_ogg = raw_bytes.startswith(b"OggS")

    if ext == ".wav" and not is_wav:
        raise HTTPException(status_code=400, detail="File signature does not match a valid WAV audio file.")
    if ext == ".mp3" and not is_mp3:
        raise HTTPException(status_code=400, detail="File signature does not match a valid MP3 audio file.")
    if ext == ".m4a" and not is_m4a:
        raise HTTPException(status_code=400, detail="File signature does not match a valid M4A audio file.")
    if ext == ".ogg" and not is_ogg:
        raise HTTPException(status_code=400, detail="File signature does not match a valid OGG audio file.")

    target_rate = 24000
    max_samples = MAX_REFERENCE_AUDIO_SEC * target_rate
    pcm_chunks: list[bytes] = []
    sample_count = 0

    try:
        with av.open(io.BytesIO(raw_bytes)) as container:
            if not container.streams.audio:
                raise HTTPException(status_code=400, detail="Uploaded file does not contain an audio stream.")
            resampler = av.AudioResampler(format="s16", layout="mono", rate=target_rate)
            for frame in container.decode(audio=0):
                for rframe in resampler.resample(frame):
                    valid_bytes = max(0, int(rframe.samples)) * 2
                    if valid_bytes <= 0:
                        continue
                    chunk = bytes(rframe.planes[0])[:valid_bytes]
                    n_samp = len(chunk) // 2
                    if sample_count + n_samp > max_samples:
                        keep = max(0, max_samples - sample_count)
                        pcm_chunks.append(chunk[: keep * 2])
                        sample_count += keep
                        break
                    pcm_chunks.append(chunk)
                    sample_count += n_samp
                if sample_count >= max_samples:
                    break
            if sample_count < max_samples:
                for rframe in resampler.resample(None):
                    valid_bytes = max(0, int(rframe.samples)) * 2
                    if valid_bytes <= 0:
                        continue
                    chunk = bytes(rframe.planes[0])[:valid_bytes]
                    n_samp = len(chunk) // 2
                    keep = min(n_samp, max_samples - sample_count)
                    if keep > 0:
                        pcm_chunks.append(chunk[: keep * 2])
                        sample_count += keep
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Uploaded file could not be decoded as valid audio.")

    if sample_count < 2400:  # < 0.1s
        raise HTTPException(status_code=400, detail="Uploaded audio clip is too short or unreadable.")

    wav_buf = io.BytesIO()
    with wave.open(wav_buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(target_rate)
        wf.writeframes(b"".join(pcm_chunks))
    clean_wav = wav_buf.getvalue()
    duration_sec = round(sample_count / float(target_rate), 2)

    if media_root is not None:
        stored_name, _ = write_private_media_bytes(clean_wav, ".wav", media_root=media_root)
        return stored_name, "audio/wav", len(clean_wav), duration_sec

    from app.services.storage import get_media_storage

    storage = get_media_storage()
    stored_name = storage.put_bytes(clean_wav, ".wav", mime_type="audio/wav")
    return stored_name, "audio/wav", len(clean_wav), duration_sec


def validate_and_store_music_upload(
    raw_bytes: bytes,
    claimed_filename: str,
    media_root: Optional[Path] = None,
) -> tuple[str, str, int, float]:
    """Validate uploaded music track via size cap, extension allow-list, magic bytes, and PyAV clean MP3 re-encode.

    Re-encoding to 44.1kHz stereo MP3 strips container metadata/polyglots while supporting up to 4-minute scores.
    TODO(security): In multi-user cloud environments, integrate malware/AV scanning before persistent storage.
    """
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded music file is empty.")
    if len(raw_bytes) > MAX_MUSIC_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded music track exceeds 25 MB size limit.")

    safe_name = os.path.basename(claimed_filename or "")
    _, ext = os.path.splitext(safe_name.lower())
    if ext not in (".wav", ".mp3", ".m4a", ".ogg"):
        raise HTTPException(status_code=400, detail="Only WAV, MP3, M4A, and OGG music files are permitted.")

    is_wav = len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE"
    is_mp3 = raw_bytes.startswith(b"ID3") or (len(raw_bytes) >= 2 and raw_bytes[0] == 0xFF and (raw_bytes[1] & 0xE0) == 0xE0)
    is_m4a = len(raw_bytes) >= 12 and raw_bytes[4:8] == b"ftyp"
    is_ogg = raw_bytes.startswith(b"OggS")

    if ext == ".wav" and not is_wav:
        raise HTTPException(status_code=400, detail="File signature does not match a valid WAV audio file.")
    if ext == ".mp3" and not is_mp3:
        raise HTTPException(status_code=400, detail="File signature does not match a valid MP3 audio file.")
    if ext == ".m4a" and not is_m4a:
        raise HTTPException(status_code=400, detail="File signature does not match a valid M4A audio file.")
    if ext == ".ogg" and not is_ogg:
        raise HTTPException(status_code=400, detail="File signature does not match a valid OGG audio file.")

    target_rate = 48000
    max_samples = MAX_MUSIC_TRACK_SEC * target_rate
    out_buf = io.BytesIO()
    total_samples = 0

    try:
        with av.open(io.BytesIO(raw_bytes)) as src_container:
            if not src_container.streams.audio:
                raise HTTPException(status_code=400, detail="Uploaded file does not contain an audio stream.")
            resampler = av.AudioResampler(format="fltp", layout="stereo", rate=target_rate)
            with av.open(out_buf, mode="w", format="mp3") as dst_container:
                out_stream = dst_container.add_stream("libmp3lame", rate=target_rate)
                out_stream.layout = "stereo"
                out_stream.bit_rate = 256000
                pts = 0
                for frame in src_container.decode(audio=0):
                    for rframe in resampler.resample(frame):
                        if total_samples >= max_samples:
                            break
                        rframe.pts = pts
                        pts += rframe.samples
                        total_samples += rframe.samples
                        for pkt in out_stream.encode(rframe):
                            dst_container.mux(pkt)
                    if total_samples >= max_samples:
                        break
                if total_samples < max_samples:
                    for rframe in resampler.resample(None):
                        rframe.pts = pts
                        pts += rframe.samples
                        total_samples += rframe.samples
                        for pkt in out_stream.encode(rframe):
                            dst_container.mux(pkt)
                for pkt in out_stream.encode(None):
                    dst_container.mux(pkt)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Uploaded music file could not be decoded as valid audio.")

    if total_samples < int(0.3 * target_rate):
        raise HTTPException(status_code=400, detail="Uploaded music track is too short or unreadable.")

    clean_mp3 = out_buf.getvalue()
    duration_sec = round(total_samples / float(target_rate), 2)

    if media_root is not None:
        stored_name, _ = write_private_media_bytes(clean_mp3, ".mp3", media_root=media_root)
        return stored_name, "audio/mpeg", len(clean_mp3), duration_sec

    from app.services.storage import get_media_storage

    storage = get_media_storage()
    stored_name = storage.put_bytes(clean_mp3, ".mp3", mime_type="audio/mpeg")
    return stored_name, "audio/mpeg", len(clean_mp3), duration_sec


def sanitize_error(err: object) -> str:
    """Scrub API keys, OAuth tokens, query secrets, and internal URLs from error strings."""
    if err is None:
        return ""
    text = str(err)
    active_key = get_settings().gemini_api_key
    if active_key and len(active_key) >= 8:
        text = text.replace(active_key, "[REDACTED_KEY]")
    text = re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "[REDACTED_KEY]", text)
    text = re.sub(r"AQ\.[0-9A-Za-z_\-]{16,}", "[REDACTED_KEY]", text)
    text = re.sub(r"ya29\.[0-9A-Za-z_\-]+", "[REDACTED_TOKEN]", text)
    text = re.sub(r"Bearer\s+[A-Za-z0-9_\-\.]+", "Bearer [REDACTED_TOKEN]", text, flags=re.IGNORECASE)
    text = re.sub(
        r"([?&](?:key|api_key|apiKey|access_token|auth|signature|token)=)[^&\s\"'<>()]+",
        r"\1[REDACTED]",
        text,
    )
    text = re.sub(r"https?://[a-zA-Z0-9.\-_]*\.corp\.goog[^\s\"'<>)]*", "[INTERNAL_HOST]", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > 320:
        text = text[:317] + "..."
    return text
