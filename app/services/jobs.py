"""Async background job runner and SSE event broadcaster."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, AsyncIterator, Awaitable, Callable, Optional

from app.db import db
from app.security import sanitize_error
from app.services.db_sync import schedule_db_sync

logger = logging.getLogger("storycraft.jobs")


class JobManager:
    """Manages per-project background tasks and fans out SSE updates to connected studio clients."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
        self._tasks: set[asyncio.Task[Any]] = set()

    def subscribe(self, project_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._subscribers.setdefault(project_id, set()).add(q)
        return q

    def unsubscribe(self, project_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subscribers.get(project_id)
        if subs:
            subs.discard(q)
            if not subs:
                self._subscribers.pop(project_id, None)

    async def publish(self, project_id: str, event_type: str, payload: dict[str, Any]) -> None:
        if event_type == "project_refresh":
            # Persist incremental mid-batch SQLite updates to GCS immediately (4s debounce)
            schedule_db_sync(db.db_path)
        subs = list(self._subscribers.get(project_id, ()))
        event = {"type": event_type, "payload": payload}
        for q in subs:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass

    async def stream_events(self, project_id: str) -> AsyncIterator[str]:
        q = self.subscribe(project_id)
        try:
            yield f"data: {json.dumps({'type': 'connected', 'payload': {'project_id': project_id}})}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(q.get(), timeout=20.0)
                    yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            self.unsubscribe(project_id, q)

    def spawn(
        self,
        project_id: str,
        job_type: str,
        target_id: Optional[str],
        initial_message: str,
        coro_factory: Callable[[str], Awaitable[dict[str, Any]]],
        initial_meta: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        job = db.create_job(
            project_id,
            job_type,
            target_id=target_id,
            message=initial_message,
            meta=initial_meta,
        )
        job_id = job["id"]

        async def _runner() -> None:
            try:
                updated = db.update_job(job_id, status="running", progress_pct=10, message=initial_message)
                if updated:
                    await self.publish(project_id, "job_update", updated)
                result = await coro_factory(job_id)
                done_meta = result.get("meta") if isinstance(result, dict) and isinstance(result.get("meta"), dict) else None
                done = db.update_job(
                    job_id,
                    status="completed",
                    progress_pct=100,
                    message=result.get("message", "Done") if isinstance(result, dict) else "Done",
                    meta=done_meta,
                )
                if done:
                    await self.publish(project_id, "job_update", done)
                await self.publish(project_id, "project_refresh", {"project_id": project_id, "job_type": job_type})
                schedule_db_sync(db.db_path)
                try:
                    from app.services.autosave import autosave_manager

                    if job_type == "save_backup":
                        autosave_manager.clear_dirty(project_id, mark_saved_now=True)
                    else:
                        autosave_manager.mark_generation_dirty(project_id, reason=job_type, sync_db=False)
                except Exception:
                    pass
            except Exception as exc:
                safe_err = sanitize_error(exc) or "Background generation failed."
                logger.error("Job %s (%s) failed: %s", job_id, job_type, safe_err)
                failed = db.update_job(
                    job_id,
                    status="failed",
                    progress_pct=100,
                    message="Failed",
                    error_public=safe_err,
                )
                if failed:
                    await self.publish(project_id, "job_update", failed)
                await self.publish(project_id, "project_refresh", {"project_id": project_id, "job_type": job_type})
                schedule_db_sync(db.db_path)

        task = asyncio.create_task(_runner())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job


job_manager = JobManager()
