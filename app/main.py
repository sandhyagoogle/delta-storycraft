"""StoryCraft FastAPI BFF entrypoint with strict web security middleware and GCP integration."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import (
    ALLOWED_NARRATOR_VOICES,
    GEMINI_TTS_VOICE_CATALOG,
    MODEL_IMAGE,
    MODEL_PLANNER,
    MODEL_TTS,
    MODEL_VIDEO,
    MODEL_VISION_QA,
    STATIC_DIR,
    ensure_storage_dirs,
    get_settings,
)
from app.db import db
from app.routers import assembly, assets, media, projects, rules, scenes, styles
from app.security import (
    SessionRecord,
    clear_session_cookie,
    get_session_cookie_name,
    rate_limiter,
    require_authenticated_session,
    sanitize_error,
    session_store,
    set_session_cookie,
)
from app.seed_rules import PACING_TEMPLATES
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
    db.init()
    settings = get_settings()
    logger.info(
        "StoryCraft initialized (host=%s, port=%s, auth_mode=%s, storage=%s, gcp_project=%s)",
        settings.host,
        settings.port,
        settings.resolved_auth_mode,
        settings.storage_backend,
        settings.gcp_project_id or "none",
    )
    yield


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

    return response


# Include API routers
app.include_router(projects.router)
app.include_router(styles.router)
app.include_router(assets.router)
app.include_router(scenes.router)
app.include_router(rules.router)
app.include_router(assembly.router)
app.include_router(media.router)


@app.get("/api/health")
async def health_check():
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
        },
        "skills": list_active_skills(),
    }


@app.get("/api/auth/session")
async def bootstrap_local_session(request: Request, response: Response):
    """Bootstrap or validate the studio session and return the synchronizer CSRF token.

    TODO(security): In multi-user SaaS deployments, replace local auto-bootstrap with OAuth 2.0 / OIDC
    + MFA authentication (or Google Cloud IAP identity verification) and issue sessions only after verified sign-in.
    """
    rate_limiter.check(request.client.host if request.client else "local", "auth", 60)
    cookie_val = request.cookies.get(get_session_cookie_name())
    rec = session_store.get_valid(cookie_val)
    if rec is None:
        rec, signed_cookie = session_store.create()
        set_session_cookie(response, signed_cookie)

    settings = get_settings()
    return {
        "app": "StoryCraft",
        "authenticated": True,
        "csrf_token": rec.csrf_token,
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
        },
        "skills": list_active_skills(),
    }


@app.post("/api/auth/logout")
async def logout_session(
    request: Request,
    response: Response,
    _session: SessionRecord = Depends(require_authenticated_session),
):
    cookie_val = request.cookies.get(get_session_cookie_name())
    session_store.invalidate(cookie_val)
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
    # Ensure a session cookie is provisioned right on initial page load
    cookie_val = request.cookies.get(get_session_cookie_name())
    if session_store.get_valid(cookie_val) is None:
        _, signed_cookie = session_store.create()
        set_session_cookie(resp, signed_cookie)
    return resp


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("app.main:app", host="127.0.0.1", port=cfg.port, reload=False)
