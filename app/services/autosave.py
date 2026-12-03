"""Periodic generation autosave engine (SQLite->GCS sync + rolling recoverable Vault snapshots).

Guarantees zero lost work across all 5 production stages:
1. Tier 1 (Immediate): Every generated media artifact (images, TTS, music, video clips, final MP4)
   triggers a debounced atomic SQLite -> GCS sync so even mid-batch scenes survive container recycles.
2. Tier 2 (Periodic Vault Checkpoints): A background loop saves complete recoverable `.zip` snapshots
   into private storage (Cloud Vault GCS or Local Vault) at regular intervals (`AUTOSAVE_INTERVAL_SEC`,
   default 120s) during active batch renders and shortly after generations settle, while rolling-pruning
   only older `Autosave` snapshots (`AUTOSAVE_MAX_KEEP`, default 3) so manual `Save Film` backups are
   never touched and bucket storage stays tightly bounded.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any, Optional

from app.config import get_settings
from app.db import db
from app.services.backup_service import (
    AUTOSAVE_LABEL_PREFIX,
    compute_project_save_status,
    list_recoverable_backups,
    prune_old_autosave_backups,
    save_film_backup,
)
from app.services.db_sync import schedule_db_sync, upload_db_snapshot_to_gcs

logger = logging.getLogger("storycraft.autosave")

# Job types whose concurrent execution should defer autosave until they finish
_DEFERRING_JOB_TYPES = frozenset({"save_backup", "assemble_film"})


def _sanitize_autosave_backup(rec: dict[str, Any]) -> dict[str, Any]:
    """Strip internal owner email from SSE backup payloads."""
    return {k: v for k, v in rec.items() if k != "owner_email"}


def _build_autosave_label(
    project: dict[str, Any],
    assets: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
) -> str:
    """Create a concise human-readable checkpoint label prefixed with AUTOSAVE_LABEL_PREFIX."""
    total_scenes = len(scenes)
    rendered_scenes = sum(1 for s in scenes if s.get("video_media_id"))
    if project.get("final_video_media_id"):
        if total_scenes > 0:
            return f"{AUTOSAVE_LABEL_PREFIX} • Final Cut ({rendered_scenes}/{total_scenes} scenes)"
        return f"{AUTOSAVE_LABEL_PREFIX} • Final Cut"
    if rendered_scenes > 0:
        return f"{AUTOSAVE_LABEL_PREFIX} • {rendered_scenes}/{total_scenes} scenes rendered"
    tts_scenes = sum(1 for s in scenes if s.get("tts_media_id"))
    if tts_scenes > 0:
        return f"{AUTOSAVE_LABEL_PREFIX} • {tts_scenes}/{total_scenes} scenes voiced"
    ready_assets = sum(
        1
        for a in assets
        if a.get("kind") != "style_key"
        and (
            a.get("media_id")
            or (
                isinstance(a.get("character_profile"), dict)
                and (
                    a["character_profile"].get("portrait_media_id")
                    or a["character_profile"].get("full_body_media_id")
                )
            )
        )
    )
    if ready_assets > 0:
        return f"{AUTOSAVE_LABEL_PREFIX} • {ready_assets} cast & sets"
    return f"{AUTOSAVE_LABEL_PREFIX} • Story & Styles"


class AutosaveManager:
    """Tracks generation activity per project and runs periodic rolling Vault autosaves."""

    def __init__(self) -> None:
        self._state_lock = threading.Lock()
        self._dirty_projects: dict[str, dict[str, Any]] = {}
        self._last_autosave_at: dict[str, float] = {}
        self._running_project_id: Optional[str] = None
        self._last_db_flush_at: float = 0.0
        self._task: Optional[asyncio.Task[Any]] = None
        self._save_lock: Optional[asyncio.Lock] = None

    def _get_save_lock(self) -> asyncio.Lock:
        if self._save_lock is None:
            self._save_lock = asyncio.Lock()
        return self._save_lock

    def _on_media_created(self, project_id: str, mime_type: str) -> None:
        if not project_id:
            return
        self.mark_generation_dirty(project_id, reason=mime_type or "media")

    def mark_generation_dirty(
        self,
        project_id: str,
        *,
        reason: str = "generation",
        sync_db: bool = True,
        now: Optional[float] = None,
    ) -> None:
        """Record that a project produced new generated output and needs periodic autosave."""
        if not project_id:
            return
        if sync_db:
            schedule_db_sync(db.db_path)
        ts = float(now) if now is not None else time.time()
        with self._state_lock:
            entry = self._dirty_projects.get(project_id)
            if entry is None:
                self._dirty_projects[project_id] = {
                    "first_dirty_at": ts,
                    "last_dirty_at": ts,
                    "reason": str(reason or "generation")[:64],
                    "generation_count": 1,
                }
            else:
                entry["last_dirty_at"] = max(float(entry["last_dirty_at"]), ts)
                entry["reason"] = str(reason or entry["reason"])[:64]
                entry["generation_count"] = int(entry.get("generation_count", 0)) + 1

    def clear_dirty(self, project_id: str, *, mark_saved_now: bool = False, now: Optional[float] = None) -> None:
        """Clear pending dirty flag (e.g., after manual Save Film, restore, duplicate, or delete)."""
        if not project_id:
            return
        ts = float(now) if now is not None else time.time()
        with self._state_lock:
            self._dirty_projects.pop(project_id, None)
            if mark_saved_now:
                self._last_autosave_at[project_id] = ts

    def reset_state(self) -> None:
        """Clear in-memory tracking state (primarily for unit tests)."""
        with self._state_lock:
            self._dirty_projects.clear()
            self._last_autosave_at.clear()
            self._running_project_id = None
            self._last_db_flush_at = 0.0

    def get_status_summary(self) -> dict[str, Any]:
        settings = get_settings()
        with self._state_lock:
            pending_count = len(self._dirty_projects)
            running_pid = self._running_project_id
        return {
            "enabled": settings.autosave_enabled,
            "interval_sec": settings.autosave_interval_sec,
            "max_keep_per_project": settings.autosave_max_keep,
            "pending_projects": pending_count,
            "saving_project_id": running_pid,
        }

    def start(self) -> None:
        """Attach DB media creation hook and launch the periodic autosave background task."""
        db.on_media_created = self._on_media_created
        settings = get_settings()
        if not settings.autosave_enabled:
            logger.info("Generation autosave loop disabled by environment configuration.")
            return
        if self._task is not None and not self._task.done():
            return
        self._save_lock = asyncio.Lock()
        self._task = asyncio.create_task(self._loop(), name="storycraft-autosave-loop")
        logger.info(
            "Generation autosave started (interval=%ds, max_keep=%d rolling checkpoints/film).",
            settings.autosave_interval_sec,
            settings.autosave_max_keep,
        )

    async def stop(self) -> None:
        """Stop the periodic autosave task gracefully on server shutdown."""
        if db.on_media_created == self._on_media_created:
            db.on_media_created = None
        task = self._task
        self._task = None
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def _publish_status(self, project_id: str, payload: dict[str, Any]) -> None:
        try:
            from app.services.jobs import job_manager

            await job_manager.publish(project_id, "autosave_status", payload)
        except Exception:
            pass

    async def _loop(self) -> None:
        while True:
            settings = get_settings()
            interval = settings.autosave_interval_sec
            poll_sec = min(15.0, max(5.0, interval / 4.0))
            try:
                await asyncio.sleep(poll_sec)
                if not settings.autosave_enabled:
                    continue
                await self.run_due_autosaves_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Autosave loop tick error: %s", type(exc).__name__)

    async def run_due_autosaves_once(
        self,
        *,
        now: Optional[float] = None,
        force: bool = False,
    ) -> list[dict[str, Any]]:
        """Run periodic DB flush and autosave any dirty projects whose interval or settle window is due."""
        settings = get_settings()
        ts = float(now) if now is not None else time.time()

        # Belt-and-suspenders periodic SQLite -> GCS flush if DB has unsynced writes
        if (ts - self._last_db_flush_at) >= 30.0 or force:
            self._last_db_flush_at = ts
            await asyncio.to_thread(upload_db_snapshot_to_gcs, db.db_path, only_if_dirty=True)

        interval_sec = float(settings.autosave_interval_sec)
        settle_sec = min(15.0, max(5.0, interval_sec / 8.0))

        with self._state_lock:
            candidates = [
                (pid, dict(entry), self._last_autosave_at.get(pid, 0.0))
                for pid, entry in self._dirty_projects.items()
            ]
        candidates.sort(key=lambda item: float(item[1]["first_dirty_at"]))

        saved_results: list[dict[str, Any]] = []
        for pid, entry, last_save_ts in candidates:
            active_jobs = [
                j for j in db.list_jobs(pid, limit=15) if j.get("status") in ("queued", "running")
            ]
            # Never race a manual Save Film or compete for memory with Final Film Assembly
            if any(j.get("job_type") in _DEFERRING_JOB_TYPES for j in active_jobs):
                continue

            if not force:
                has_active_gen = bool(active_jobs)
                if has_active_gen:
                    # Mid-batch generation: checkpoint strictly on regular `interval_sec` cadence
                    anchor = last_save_ts if last_save_ts > 0.0 else float(entry["first_dirty_at"])
                    if (ts - anchor) < interval_sec:
                        continue
                else:
                    # Post-generation settle: save promptly after quiet window OR at interval cap
                    since_last_change = ts - float(entry["last_dirty_at"])
                    anchor = last_save_ts if last_save_ts > 0.0 else float(entry["first_dirty_at"])
                    hit_interval = (ts - anchor) >= interval_sec
                    if since_last_change < settle_sec and not hit_interval:
                        continue

            res = await self._autosave_single_project(pid, save_started_at=ts)
            if res is not None:
                saved_results.append(res)

        return saved_results

    async def _autosave_single_project(
        self,
        project_id: str,
        *,
        save_started_at: float,
    ) -> Optional[dict[str, Any]]:
        lock = self._get_save_lock()
        async with lock:
            project = db.get_project(project_id)
            if not project:
                self.clear_dirty(project_id)
                return None

            assets = db.list_assets(project_id)
            scenes = db.list_scenes(project_id)
            rules = db.list_rules(project_id=project_id)
            existing_backups = db.list_backup_records(project_id=project_id, limit=25)
            pre_status = compute_project_save_status(project, assets, scenes, rules, existing_backups)
            if not pre_status.get("has_unsaved_changes"):
                self.clear_dirty(project_id, mark_saved_now=True, now=save_started_at)
                return None

            settings = get_settings()
            label = _build_autosave_label(project, assets, scenes)
            with self._state_lock:
                self._running_project_id = project_id

            await self._publish_status(
                project_id,
                {
                    "project_id": project_id,
                    "status": "saving",
                    "label": label,
                    "interval_sec": settings.autosave_interval_sec,
                },
            )
            try:
                backup = await asyncio.to_thread(save_film_backup, project_id, label)
                pruned = await asyncio.to_thread(
                    prune_old_autosave_backups,
                    project_id,
                    settings.autosave_max_keep,
                )
                schedule_db_sync(db.db_path)

                fresh_project = db.get_project(project_id) or project
                fresh_backups = list_recoverable_backups(project_id=project_id)
                fresh_status = compute_project_save_status(
                    fresh_project,
                    db.list_assets(project_id),
                    db.list_scenes(project_id),
                    db.list_rules(project_id=project_id),
                    fresh_backups,
                )
                done_ts = time.time()
                with self._state_lock:
                    self._last_autosave_at[project_id] = done_ts
                    cur_entry = self._dirty_projects.get(project_id)
                    # Only clear dirty if no newer generations landed while the snapshot was uploading
                    if cur_entry is not None and float(cur_entry["last_dirty_at"]) <= save_started_at:
                        self._dirty_projects.pop(project_id, None)
                    elif cur_entry is not None:
                        cur_entry["first_dirty_at"] = done_ts

                logger.info(
                    "Autosaved project %s (%s, %d bytes, pruned=%d old autosaves).",
                    project_id,
                    label,
                    int(backup.get("byte_size") or 0),
                    pruned,
                )
                safe_backup = _sanitize_autosave_backup(backup)
                await self._publish_status(
                    project_id,
                    {
                        "project_id": project_id,
                        "status": "saved",
                        "label": label,
                        "backup": safe_backup,
                        "save_status": fresh_status,
                        "pruned_count": pruned,
                        "interval_sec": settings.autosave_interval_sec,
                    },
                )
                return {
                    "project_id": project_id,
                    "backup": safe_backup,
                    "save_status": fresh_status,
                    "pruned_count": pruned,
                }
            except Exception as exc:
                logger.warning("Autosave failed for project %s: %s", project_id, type(exc).__name__)
                await self._publish_status(
                    project_id,
                    {
                        "project_id": project_id,
                        "status": "failed",
                        "interval_sec": settings.autosave_interval_sec,
                    },
                )
                return None
            finally:
                with self._state_lock:
                    if self._running_project_id == project_id:
                        self._running_project_id = None


autosave_manager = AutosaveManager()
