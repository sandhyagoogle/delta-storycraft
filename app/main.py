"""StoryCraft FastAPI BFF entrypoint with strict web security middleware and GCP integration."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import (
    ALLOWED_NARRATOR_VOICES,
    GEMINI_TTS_VOICE_CATALOG,
    MODEL_IMAGE,
    MODEL_MUSIC,
    MODEL_PLANNER,
    MODEL_TTS,
    MODEL_VIDEO,
    MODEL_VISION_QA,
    STATIC_DIR,
    ensure_storage_dirs,
    get_settings,
)
from app.db import db
from app.models import StudioLoginRequest
from app.routers import assembly, assets, media, projects, rules, scenes, styles
from app.security import (
    SessionRecord,
    clear_session_cookie,
    get_client_ip,
    get_session_cookie_name,
    is_password_auth_required,
    is_studio_admin,
    mask_email_for_ui,
    normalize_user_email,
    rate_limiter,
    require_authenticated_session,
    require_csrf_session,
    resolve_request_user_identity,
    resolve_studio_password_hash,
    sanitize_error,
    session_store,
    set_session_cookie,
    verify_studio_password,
)
from app.seed_rules import PACING_TEMPLATES
from app.services.autosave import autosave_manager
from app.services.db_sync import (
    cancel_pending_db_sync,
    restore_db_from_gcs_if_missing,
    schedule_db_sync,
    upload_db_snapshot_to_gcs,
)
from app.services.skill_registry import list_active_skills

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("storycraft.main")

ALLOWED_HTTP_METHODS = {"GET", "HEAD", "POST"}
STRICT_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' blob:; "
    "media-src 'self' blob:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_storage_dirs()
    restore_db_from_gcs_if_missing(db.db_path)
    db.init()
    recovered = db.recover_orphaned_jobs()
    if recovered:
        logger.info("Recovered %d orphaned background job(s) from prior process.", recovered)
        schedule_db_sync(db.db_path)
    settings = get_settings()
    autosave_manager.start()
    logger.info(
        "StoryCraft initialized (host=%s, port=%s, auth_mode=%s, storage=%s, gcp_project=%s, password_required=%s, db_sync=%s, autosave=%s/%ds)",
        settings.host,
        settings.port,
        settings.resolved_auth_mode,
        settings.storage_backend,
        settings.gcp_project_id or "none",
        is_password_auth_required(),
        settings.sync_db_to_gcs,
        settings.autosave_enabled,
        settings.autosave_interval_sec,
    )
    try:
        yield
    finally:
        await autosave_manager.stop()
        cancel_pending_db_sync()
        upload_db_snapshot_to_gcs(db.db_path, only_if_dirty=True)


app = FastAPI(
    title="StoryCraft",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)


@app.middleware("http")
async def security_headers_and_method_guard(request: Request, call_next):
    # Strictly enforce HTTP method allow-list (blocks TRACE, PUT, DELETE, PATCH)
    if request.method.upper() not in ALLOWED_HTTP_METHODS:
        return JSONResponse(status_code=405, content={"detail": "Method not allowed."})

    try:
        response: Response = await call_next(request)
    except Exception as exc:
        logger.error("Unhandled server error on %s: %s", request.url.path, sanitize_error(exc))
        response = JSONResponse(
            status_code=500,
            content={"detail": "An internal studio error occurred. Check server logs for diagnostics."},
        )

    response.headers["Content-Security-Policy"] = STRICT_CSP
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"

    if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/media/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"

    if (
        request.method.upper() == "POST"
        and response.status_code < 400
        and request.url.path.startswith("/api/")
        and not request.url.path.startswith("/api/auth/")
    ):
        schedule_db_sync(db.db_path)

    return response


# Include API routers
app.include_router(projects.router)
app.include_router(styles.router)
app.include_router(assets.router)
app.include_router(scenes.router)
app.include_router(rules.router)
app.include_router(assembly.router)
app.include_router(media.router)


def _build_authenticated_session_payload(rec: SessionRecord, *, password_required: bool) -> dict:
    settings = get_settings()
    return {
        "app": "StoryCraft",
        "authenticated": True,
        "password_required": password_required,
        "csrf_token": rec.csrf_token,
        "user": {
            "masked_email": mask_email_for_ui(rec.user_email),
            "is_admin": is_studio_admin(rec),
            "auth_provider": "iap" if settings.iap_required else ("password" if password_required else "local"),
        },
        "mock_mode": settings.is_mock_mode,
        "has_gemini_api_key": bool(settings.gemini_api_key),
        "gcp": {
            "project_id": settings.gcp_project_id,
            "location": settings.gcp_location,
            "auth_mode": settings.resolved_auth_mode,
            "storage_backend": settings.storage_backend,
            "gcs_bucket_configured": bool(settings.gcs_bucket_name),
            "secret_manager_enabled": settings.use_secret_manager,
        },
        "pacing_templates": list(PACING_TEMPLATES.values()),
        "narrator_voices": list(ALLOWED_NARRATOR_VOICES),
        "voice_catalog": list(GEMINI_TTS_VOICE_CATALOG),
        "models": {
            "planner": MODEL_PLANNER,
            "vision_qa": MODEL_VISION_QA,
            "image": MODEL_IMAGE,
            "video": MODEL_VIDEO,
            "tts": MODEL_TTS,
            "music": MODEL_MUSIC,
        },
        "autosave": autosave_manager.get_status_summary(),
        "skills": list_active_skills(),
    }


@app.get("/api/health")
async def health_check():
    if is_password_auth_required():
        return {"app": "StoryCraft", "status": "ok"}
    settings = get_settings()
    return {
        "app": "StoryCraft",
        "status": "ok",
        "mock_mode": settings.is_mock_mode,
        "gcp": {
            "project_id": settings.gcp_project_id,
            "location": settings.gcp_location,
            "auth_mode": settings.resolved_auth_mode,
            "storage_backend": settings.storage_backend,
            "gcs_bucket_configured": bool(settings.gcs_bucket_name),
            "secret_manager_enabled": settings.use_secret_manager,
        },
        "models": {
            "planner": MODEL_PLANNER,
            "vision_qa": MODEL_VISION_QA,
            "image": MODEL_IMAGE,
            "video": MODEL_VIDEO,
            "tts": MODEL_TTS,
            "music": MODEL_MUSIC,
        },
        "autosave": autosave_manager.get_status_summary(),
        "skills": list_active_skills(),
    }


@app.get("/api/auth/session")
async def bootstrap_local_session(request: Request, response: Response):
    """Bootstrap or validate the studio session bound to the verified IAP (or local) user identity."""
    rate_limiter.check(get_client_ip(request), "auth", 60)
    user_email, user_sub = resolve_request_user_identity(request)
    pw_required = is_password_auth_required()
    cookie_val = request.cookies.get(get_session_cookie_name())
    rec = session_store.get_valid(cookie_val)

    # Rotate immediately whenever the underlying Google IAP identity changes
    if rec is not None and normalize_user_email(rec.user_email) != user_email:
        session_store.invalidate(cookie_val)
        rec = None

    if pw_required:
        if rec is None:
            rec, signed_cookie = session_store.create(
                authenticated=False,
                user_email=user_email,
                user_sub=user_sub,
            )
            set_session_cookie(response, signed_cookie)
        if not rec.authenticated:
            return {
                "app": "StoryCraft",
                "authenticated": False,
                "password_required": True,
                "csrf_token": rec.csrf_token,
            }
        return _build_authenticated_session_payload(rec, password_required=True)

    if rec is None or not rec.authenticated:
        rec, signed_cookie = session_store.create(
            authenticated=True,
            user_email=user_email,
            user_sub=user_sub,
        )
        set_session_cookie(response, signed_cookie)
    return _build_authenticated_session_payload(rec, password_required=False)


@app.post("/api/auth/login")
async def login_with_password(
    body: StudioLoginRequest,
    request: Request,
    response: Response,
    _csrf_session: SessionRecord = Depends(require_csrf_session),
):
    """Authenticate into StoryCraft using the salted scrypt password hash with CSRF & brute-force protection.

    Never logs submitted credentials or accepts credentials in URL query parameters.
    """
    rate_limiter.check(get_client_ip(request), "login", 10, window_sec=300)
    user_email, user_sub = resolve_request_user_identity(request)
    pw_required = is_password_auth_required()

    if pw_required:
        stored_hash = resolve_studio_password_hash()
        if not stored_hash:
            logger.error("Studio password authentication required, but STUDIO_PASSWORD_HASH is not configured.")
            raise HTTPException(
                status_code=503,
                detail="Studio password is not configured on this server. Set STUDIO_PASSWORD_HASH in Secret Manager.",
            )
        if not verify_studio_password(body.password, stored_hash):
            raise HTTPException(status_code=401, detail="Incorrect studio password.")

    old_cookie = request.cookies.get(get_session_cookie_name())
    new_rec, signed_cookie = session_store.rotate_to_authenticated(
        old_cookie,
        user_email=user_email,
        user_sub=user_sub,
    )
    set_session_cookie(response, signed_cookie)
    return _build_authenticated_session_payload(new_rec, password_required=pw_required)


@app.post("/api/auth/logout")
async def logout_session(
    request: Request,
    response: Response,
    session: SessionRecord = Depends(require_authenticated_session),
):
    """Sign out and invalidate all active sessions for this user without disrupting other users."""
    session_store.invalidate_user_sessions(session.user_email)
    clear_session_cookie(response)
    return {"logged_out": True}


# Serve zero-build frontend static assets cleanly
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def serve_studio_index(request: Request):
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        return JSONResponse(status_code=503, content={"detail": "Studio frontend assets not built yet."})
    resp = FileResponse(str(index_path), media_type="text/html; charset=utf-8")
    # Provision a session cookie right on initial page load bound to the verified IAP/local user
    pw_required = is_password_auth_required()
    settings = get_settings()
    try:
        user_email, user_sub = resolve_request_user_identity(request)
    except HTTPException:
        if settings.iap_required:
            raise
        user_email, user_sub = settings.local_user_email, "local"
    cookie_val = request.cookies.get(get_session_cookie_name())
    existing = session_store.get_valid(cookie_val)
    if existing is None or normalize_user_email(existing.user_email) != user_email:
        if existing is not None:
            session_store.invalidate(cookie_val)
        _, signed_cookie = session_store.create(
            authenticated=not pw_required,
            user_email=user_email,
            user_sub=user_sub,
        )
        set_session_cookie(resp, signed_cookie)
    return resp


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("app.main:app", host="127.0.0.1", port=cfg.port, reload=False)
