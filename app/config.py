"""StoryCraft configuration loaded strictly from environment variables (plus optional local .env)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MEDIA_DIR = DATA_DIR / "media"
BACKUPS_DIR = DATA_DIR / "backups"
STATIC_DIR = BASE_DIR / "app" / "static"
DB_PATH = DATA_DIR / "storycraft.db"

# Current 2026 Gemini Interactions API & Vertex AI model identifiers
MODEL_PLANNER = "gemini-4-hydrogen"
MODEL_FAST = "gemini-3-flash-preview"  # Verified live on Vertex AI global (~1-2s Vision QA, intake, style DNA & fast planning)
MODEL_VISION_QA = "gemini-4-hydrogen"
MODEL_IMAGE = "gemini-3-pro-image"  # Nano Banana Pro (verified live on Vertex AI; superior identity, style & framing adherence)
MODEL_IMAGE_FAST = "gemini-2.5-flash-image"  # Fast Flow-speed image engine (verified live on Vertex AI: ~6-8s with style refs)
MODEL_IMAGE_FALLBACK = "gemini-nano-banana-2.1"
MODEL_VIDEO = "gemini-omni-1.2-flash"
MODEL_TTS = "gemini-3.8-flash-tts"  # Latest 3.8 generation TTS with native SpeechMetadata emotion & 30 studio voices
MODEL_TTS_FALLBACK = "gemini-2.5-pro-tts"  # Verified live Vertex AI Pro TTS fallback
MODEL_MUSIC = "lyria-3-pro-preview"  # Vertex AI / DeepMind full-length Lyria 3 Pro (verified live on Vertex AI, up to ~3 min)
MODEL_MUSIC_CLIP = "lyria-3-clip-preview"  # Fast 30s music cue model for quick auditions & per-scene overlays
MODEL_MUSIC_FALLBACK = "lyria-002"  # Vertex AI us-central1 30s 48kHz instrumental fallback

# Strict upload & media limits
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB for images
MAX_VIDEO_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB for reference videos
MAX_AUDIO_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB for audio style references
MAX_MUSIC_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB for film music score / scene cue uploads
MAX_BACKUP_UPLOAD_BYTES = 600 * 1024 * 1024  # 600 MB for full multi-scene HD film .zip backups
MAX_BACKUP_UNCOMPRESSED_BYTES = 800 * 1024 * 1024  # Zip-bomb guard
MAX_BACKUP_ENTRIES = 500  # Max archive entries allowed in a film backup
MAX_REFERENCE_VIDEO_SEC = 8  # Normalize uploaded reference clips to <= 8s for fast Omni R2V
MAX_REFERENCE_AUDIO_SEC = 15  # Normalize uploaded audio style clips to <= 15s WAV
MAX_MUSIC_TRACK_SEC = 240  # Cap uploaded music scores at 4 minutes
ALLOWED_IMAGE_MIME_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
}
ALLOWED_VIDEO_MIME_EXT = {
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
}
from typing import Literal

ALLOWED_ASPECT_RATIOS = ("16:9", "9:16")
ALLOWED_RESOLUTIONS = ("360p", "720p", "1080p", "4k")

# Full 30 official Gemini 3.8 Flash TTS prebuilt studio voices (verified live on Vertex AI)
GEMINI_TTS_VOICE_CATALOG: tuple[dict[str, str], ...] = (
    {"name": "Achernar", "gender": "Female", "trait": "soft", "pitch": "high pitch", "best_for": "Gentle fairytales, delicate characters, tender narration", "tone": "amber"},
    {"name": "Achird", "gender": "Male", "trait": "friendly", "pitch": "mid pitch", "best_for": "Warm protagonists, noble leads, approachable explainers", "tone": "indigo"},
    {"name": "Algenib", "gender": "Male", "trait": "gravelly", "pitch": "low pitch", "best_for": "Weathered mentors, noir detectives, dramatic legends", "tone": "violet"},
    {"name": "Algieba", "gender": "Male", "trait": "smooth", "pitch": "mid-low pitch", "best_for": "Relaxed storytelling, documentary hosts, calm guides", "tone": "magenta"},
    {"name": "Alnilam", "gender": "Male", "trait": "firm", "pitch": "mid-low pitch", "best_for": "Commanding leaders, crisp architecture narratives, sci-fi", "tone": "slate"},
    {"name": "Aoede", "gender": "Female", "trait": "breezy", "pitch": "mid pitch", "best_for": "Poetic films, lyrical fables, Studio Ghibli-like wonder", "tone": "sage"},
    {"name": "Autonoe", "gender": "Female", "trait": "bright", "pitch": "high pitch", "best_for": "Curious explorers, spirited youth, cheerful adventures", "tone": "gold"},
    {"name": "Callirrhoe", "gender": "Female", "trait": "easy-going", "pitch": "mid pitch", "best_for": "Natural conversational narration, cozy slice-of-life", "tone": "teal"},
    {"name": "Charon", "gender": "Male", "trait": "informative", "pitch": "lower pitch", "best_for": "Historical mini-docs, ancient mysteries, authoritative lore", "tone": "crimson"},
    {"name": "Despina", "gender": "Female", "trait": "smooth", "pitch": "mid pitch", "best_for": "Polished brand stories, refined narration, graceful leads", "tone": "rose"},
    {"name": "Enceladus", "gender": "Male", "trait": "breathy", "pitch": "mid-low pitch", "best_for": "Intimate suspense, whispered tension, moody cinema", "tone": "blue"},
    {"name": "Erinome", "gender": "Female", "trait": "clear", "pitch": "mid pitch", "best_for": "Educational explainers, articulate science storytelling", "tone": "cyan"},
    {"name": "Fenrir", "gender": "Male", "trait": "excitable", "pitch": "mid-low pitch", "best_for": "High-stakes action, anime sagas, intense thrillers", "tone": "orange"},
    {"name": "Gacrux", "gender": "Female", "trait": "mature", "pitch": "mid-low pitch", "best_for": "Wise elders, prestige documentaries, weighty drama", "tone": "plum"},
    {"name": "Iapetus", "gender": "Male", "trait": "clear", "pitch": "mid-low pitch", "best_for": "Crisp developer tutorials, product demos, modern docs", "tone": "sky"},
    {"name": "Kore", "gender": "Female", "trait": "firm", "pitch": "mid pitch", "best_for": "Confident storytellers, heartfelt family adventures, heroines", "tone": "coral"},
    {"name": "Laomedeia", "gender": "Female", "trait": "upbeat", "pitch": "mid-high pitch", "best_for": "Energetic promos, joyful social shorts, lively guides", "tone": "amber"},
    {"name": "Leda", "gender": "Female", "trait": "youthful", "pitch": "mid-high pitch", "best_for": "Modern tech explainers, Vox essays, bright young leads", "tone": "violet"},
    {"name": "Orus", "gender": "Male", "trait": "firm", "pitch": "mid-low pitch", "best_for": "Classic wizarding fantasy, timeless epics, grounded heroes", "tone": "gold"},
    {"name": "Puck", "gender": "Male", "trait": "upbeat", "pitch": "mid pitch", "best_for": "Whimsical comedies, playful claymation, witty sidekicks", "tone": "teal"},
    {"name": "Pulcherrima", "gender": "Male", "trait": "forward", "pitch": "mid pitch", "best_for": "Bold trailers, punchy brand spots, assertive protagonists", "tone": "crimson"},
    {"name": "Rasalgethi", "gender": "Male", "trait": "informative", "pitch": "mid pitch", "best_for": "Structured explainers, science breakdowns, journalism", "tone": "blue"},
    {"name": "Sadachbia", "gender": "Male", "trait": "lively", "pitch": "mid pitch", "best_for": "Dynamic adventures, upbeat storytelling, animated banter", "tone": "orange"},
    {"name": "Sadaltager", "gender": "Male", "trait": "knowledgeable", "pitch": "mid-low pitch", "best_for": "Scholars, museum docs, thoughtful technical deep dives", "tone": "indigo"},
    {"name": "Schedar", "gender": "Male", "trait": "even", "pitch": "mid pitch", "best_for": "Steady neutral narration, calm step-by-step walkthroughs", "tone": "slate"},
    {"name": "Sulafat", "gender": "Female", "trait": "warm", "pitch": "mid pitch", "best_for": "Cozy storybook narrators, nurturing mentors, heartfelt tales", "tone": "rose"},
    {"name": "Umbriel", "gender": "Male", "trait": "easy-going", "pitch": "mid-low pitch", "best_for": "Casual travel stories, laid-back characters, warm humor", "tone": "sage"},
    {"name": "Vindemiatrix", "gender": "Female", "trait": "gentle", "pitch": "mid pitch", "best_for": "Bedtime stories, soothing emotional arcs, lullaby cadence", "tone": "plum"},
    {"name": "Zephyr", "gender": "Female", "trait": "bright", "pitch": "mid-high pitch", "best_for": "Airy nature wonders, cheerful travel, crisp lifestyle spots", "tone": "cyan"},
    {"name": "Zubenelgenubi", "gender": "Male", "trait": "casual", "pitch": "mid-low pitch", "best_for": "Everyday relatable characters, conversational indie films", "tone": "sky"},
)

ALLOWED_NARRATOR_VOICES: tuple[str, ...] = tuple(v["name"] for v in GEMINI_TTS_VOICE_CATALOG)

VoiceName = Literal[
    "Achernar",
    "Achird",
    "Algenib",
    "Algieba",
    "Alnilam",
    "Aoede",
    "Autonoe",
    "Callirrhoe",
    "Charon",
    "Despina",
    "Enceladus",
    "Erinome",
    "Fenrir",
    "Gacrux",
    "Iapetus",
    "Kore",
    "Laomedeia",
    "Leda",
    "Orus",
    "Puck",
    "Pulcherrima",
    "Rasalgethi",
    "Sadachbia",
    "Sadaltager",
    "Schedar",
    "Sulafat",
    "Umbriel",
    "Vindemiatrix",
    "Zephyr",
    "Zubenelgenubi",
]
MAX_OMNI_REFERENCE_IMAGES = 6  # 1 Master Style Key + up to 5 scene assets
MAX_OMNI_REFERENCE_VIDEOS_SHORT = 3  # Omni 1.2 Flash supports up to 3 ref videos for 3s-10s clips
MAX_OMNI_REFERENCE_VIDEOS_LONG = 1   # Omni 1.2 Flash supports at most 1 ref video for 11s-15s clips
MIN_CLIP_DURATION_SEC = 3
MAX_CLIP_DURATION_SEC = 15

GCP_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,127}$")

# Multi-user ownership & curated shared showcase examples
DEFAULT_OWNER_EMAIL = "sandhyapatil@google.com"
SHARED_EXAMPLE_PROJECT_IDS: tuple[str, ...] = (
    "7bfae84f-1912-4a1f-b664-2f54982b03b6",  # First Night in the Great Hall (Harry Potter)
    "768d76c9-a3d4-450d-a52a-f9768a2e4a28",  # The Golden Tick
    "e1349943-9d86-45af-9677-399d5b357162",  # Why 'The Cloud' Is Actually at the Bottom of the Ocean
    "1cf3b902-8af3-4b35-aa6b-5a4a110becd4",  # The Compounding Habit Loop
    "db9d4096-2f47-46e8-ad30-3e09e5f18292",  # FROM FOG TO COQUÍ
)


def _load_local_dotenv() -> None:
    """Load non-secret / local config from workspace .env if present without overriding shell env."""
    env_file = BASE_DIR / ".env"
    if not env_file.is_file():
        return
    try:
        for raw_line in env_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ and val:
                os.environ[key] = val
    except OSError:
        pass


_load_local_dotenv()


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"  # Local testing binds strictly to 127.0.0.1 (Cloud Run uses container entrypoint)
    port: int = field(default_factory=lambda: int(os.environ.get("PORT", os.environ.get("STUDIO_PORT", "8000"))))
    data_dir: Path = field(default_factory=lambda: DATA_DIR)
    media_dir: Path = field(default_factory=lambda: MEDIA_DIR)
    db_path: Path = field(default_factory=lambda: DB_PATH)
    mock_mode_setting: str = field(default_factory=lambda: os.environ.get("STUDIO_MOCK_MODE", "auto").strip().lower())
    use_https_cookies: bool = field(
        default_factory=lambda: (
            os.environ.get("STUDIO_HTTPS", "false").strip().lower() == "true"
            or bool(os.environ.get("K_SERVICE"))
        )
    )

    # GCP Integration Settings
    gcp_project_id: str | None = field(
        default_factory=lambda: (
            os.environ.get("GCP_PROJECT_ID", "").strip()
            or os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
            or None
        )
    )
    gcp_location: str = field(
        default_factory=lambda: (
            os.environ.get("GCP_LOCATION", "").strip()
            or os.environ.get("GOOGLE_CLOUD_LOCATION", "").strip()
            or "global"
        )
    )
    gcs_bucket_name: str | None = field(
        default_factory=lambda: os.environ.get("GCS_BUCKET_NAME", "").strip() or None
    )
    storage_backend_setting: str = field(
        default_factory=lambda: os.environ.get("STORAGE_BACKEND", "auto").strip().lower()
    )
    gemini_auth_mode_setting: str = field(
        default_factory=lambda: os.environ.get("GEMINI_AUTH_MODE", "auto").strip().lower()
    )
    use_secret_manager: bool = field(
        default_factory=lambda: os.environ.get("GCP_USE_SECRET_MANAGER", "false").strip().lower() == "true"
    )
    gcp_gemini_secret_name: str = field(
        default_factory=lambda: os.environ.get("GCP_GEMINI_SECRET_NAME", "storycraft-gemini-api-key").strip()
    )
    gcp_session_secret_name: str = field(
        default_factory=lambda: os.environ.get("GCP_SESSION_SECRET_NAME", "storycraft-session-secret").strip()
    )
    gcp_password_hash_secret_name: str = field(
        default_factory=lambda: os.environ.get("GCP_PASSWORD_HASH_SECRET_NAME", "storycraft-studio-password-hash").strip()
    )
    studio_password_hash_env: str = field(
        default_factory=lambda: os.environ.get("STUDIO_PASSWORD_HASH", "").strip()
    )
    studio_password_required_setting: str = field(
        default_factory=lambda: os.environ.get("STUDIO_PASSWORD_REQUIRED", "auto").strip().lower()
    )
    sync_db_to_gcs_setting: str = field(
        default_factory=lambda: os.environ.get("SYNC_DB_TO_GCS", "auto").strip().lower()
    )
    iap_audience: str | None = field(
        default_factory=lambda: os.environ.get("IAP_AUDIENCE", "").strip() or None
    )
    studio_admin_email: str = field(
        default_factory=lambda: (
            os.environ.get("STUDIO_ADMIN_EMAIL", DEFAULT_OWNER_EMAIL).strip().lower()
            or DEFAULT_OWNER_EMAIL
        )
    )
    local_user_email: str = field(
        default_factory=lambda: (
            os.environ.get("STUDIO_LOCAL_USER_EMAIL", DEFAULT_OWNER_EMAIL).strip().lower()
            or DEFAULT_OWNER_EMAIL
        )
    )
    autosave_enabled_setting: str = field(
        default_factory=lambda: os.environ.get("AUTOSAVE_ENABLED", "auto").strip().lower()
    )
    autosave_interval_sec_setting: str = field(
        default_factory=lambda: os.environ.get("AUTOSAVE_INTERVAL_SEC", "120").strip()
    )
    autosave_max_keep_setting: str = field(
        default_factory=lambda: os.environ.get("AUTOSAVE_MAX_KEEP", "3").strip()
    )

    @property
    def is_cloud_run(self) -> bool:
        return bool(os.environ.get("K_SERVICE"))

    @property
    def autosave_enabled(self) -> bool:
        if self.autosave_enabled_setting in ("1", "true", "yes"):
            return True
        if self.autosave_enabled_setting in ("0", "false", "no"):
            return False
        # Auto: enabled everywhere except unit test runs (unless explicitly opted in)
        return not bool(os.environ.get("PYTEST_CURRENT_TEST"))

    @property
    def autosave_interval_sec(self) -> int:
        try:
            val = int(self.autosave_interval_sec_setting)
        except ValueError:
            val = 120
        return max(30, min(3600, val))

    @property
    def autosave_max_keep(self) -> int:
        try:
            val = int(self.autosave_max_keep_setting)
        except ValueError:
            val = 3
        return max(1, min(10, val))

    @property
    def iap_required(self) -> bool:
        return bool(self.iap_audience)

    @property
    def studio_password_required(self) -> bool:
        if self.studio_password_required_setting in ("1", "true", "yes"):
            return True
        if self.studio_password_required_setting in ("0", "false", "no"):
            return False
        return bool(self.studio_password_hash_env) or self.is_cloud_run

    @property
    def sync_db_to_gcs(self) -> bool:
        if self.sync_db_to_gcs_setting in ("1", "true", "yes"):
            return self.storage_backend == "gcs" and bool(self.gcs_bucket_name)
        if self.sync_db_to_gcs_setting in ("0", "false", "no"):
            return False
        return self.is_cloud_run and self.storage_backend == "gcs" and bool(self.gcs_bucket_name)

    @property
    def gemini_api_key(self) -> str | None:
        key = os.environ.get("GEMINI_API_KEY", "").strip()
        return key or None

    @property
    def storage_backend(self) -> str:
        if self.storage_backend_setting == "gcs":
            return "gcs" if self.gcs_bucket_name else "local"
        if self.storage_backend_setting == "local":
            return "local"
        return "gcs" if self.gcs_bucket_name else "local"

    @property
    def resolved_auth_mode(self) -> str:
        if self.mock_mode_setting in ("1", "true", "yes"):
            return "mock"
        if self.gemini_auth_mode_setting == "vertex" and self.gcp_project_id:
            return "vertex"
        if self.gemini_auth_mode_setting == "api_key":
            if self.gemini_api_key or (self.gcp_project_id and self.use_secret_manager):
                return "api_key"
        # Auto resolution: env API key -> GCP Secret Manager -> GCP Vertex/Enterprise ADC -> Mock
        if self.gemini_api_key:
            return "api_key"
        if self.gcp_project_id and self.use_secret_manager:
            return "api_key"
        if self.gcp_project_id:
            return "vertex"
        if self.mock_mode_setting in ("0", "false", "no"):
            return "api_key"
        return "mock"

    @property
    def is_mock_mode(self) -> bool:
        return self.resolved_auth_mode == "mock"


def get_settings() -> Settings:
    return Settings()


def ensure_storage_dirs() -> None:
    """Create private data and media vault directories outside static web root."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(DATA_DIR, 0o700)
        os.chmod(MEDIA_DIR, 0o700)
    except OSError:
        pass
