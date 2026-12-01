"""GCP Secret Manager integration with strict allow-list validation and in-memory caching."""

from __future__ import annotations

import logging
import re
import threading
from typing import Optional

from app.config import get_settings

logger = logging.getLogger("storycraft.gcp_secrets")

_SECRET_CACHE: dict[tuple[str, str], str] = {}
_CACHE_LOCK = threading.Lock()
_SAFE_RESOURCE_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{1,127}$")


def clear_secret_cache() -> None:
    with _CACHE_LOCK:
        _SECRET_CACHE.clear()


def fetch_gcp_secret(
    secret_name: str,
    *,
    project_id: Optional[str] = None,
    version: str = "latest",
) -> Optional[str]:
    """Fetch a secret payload from Google Cloud Secret Manager without logging its value."""
    settings = get_settings()
    pid = (project_id or settings.gcp_project_id or "").strip()
    sname = (secret_name or "").strip()
    if not pid or not sname:
        return None
    if not _SAFE_RESOURCE_RE.match(pid) or not _SAFE_RESOURCE_RE.match(sname):
        logger.warning("Rejected invalid GCP project or secret name format.")
        return None
    if version != "latest" and not version.isdigit():
        logger.warning("Rejected invalid GCP secret version format.")
        return None

    cache_key = (pid, f"{sname}:{version}")
    with _CACHE_LOCK:
        if cache_key in _SECRET_CACHE:
            return _SECRET_CACHE[cache_key]

    try:
        from google.cloud import secretmanager  # type: ignore[import-untyped]

        client = secretmanager.SecretManagerServiceClient()
        resource_name = f"projects/{pid}/secrets/{sname}/versions/{version}"
        response = client.access_secret_version(request={"name": resource_name})
        value = response.payload.data.decode("utf-8").strip()
        if not value:
            return None
        with _CACHE_LOCK:
            _SECRET_CACHE[cache_key] = value
        return value
    except Exception as exc:
        logger.warning(
            "Unable to load secret '%s' from GCP Secret Manager (%s).",
            sname,
            type(exc).__name__,
        )
        return None
