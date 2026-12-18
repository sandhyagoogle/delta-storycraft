"""Full-Film Save, Portable Backup (.zip) Export, and Hardened Film Recovery Service."""

from __future__ import annotations

import io
import json
import logging
import os
import re
import tempfile
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Optional

from pydantic import BaseModel, Field

from app.config import (
    DEFAULT_OWNER_EMAIL,
    MAX_BACKUP_ENTRIES,
    MAX_BACKUP_UNCOMPRESSED_BYTES,
    MAX_BACKUP_UPLOAD_BYTES,
    get_settings,
)
from app.db import db
from app.security import SAFE_MEDIA_FILENAME_RE
from app.services.storage import get_media_storage, validate_backup_id

logger = logging.getLogger("storycraft.backup")

BACKUP_SCHEMA_VERSION = 1
AUTOSAVE_LABEL_PREFIX = "Autosave"
_MEDIA_ENTRY_RE = re.compile(r"^media/([a-f0-9]{32}\.(?:png|jpg|webp|wav|mp3|mp4|srt))$")
_SLUG_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def is_autosave_backup(backup: Optional[dict[str, Any]]) -> bool:
    """Return True if a backup record was created by the periodic generation autosave engine."""
    if not isinstance(backup, dict):
        return False
    return str(backup.get("label") or "").strip().startswith(AUTOSAVE_LABEL_PREFIX)


def prune_old_autosave_backups(project_id: str, keep: int = 3) -> int:
    """Keep only the newest `keep` rolling autosave snapshots for a project; never touch manual Save Film backups."""
    keep_n = max(1, int(keep))
    records = db.list_backup_records(project_id=project_id, limit=100)
    autosaves = [r for r in records if is_autosave_backup(r)]
    if len(autosaves) <= keep_n:
        return 0
    storage = get_media_storage()
    pruned = 0
    for old in autosaves[keep_n:]:
        bid = str(old.get("id") or "")
        if not bid:
            continue
        try:
            storage.delete_backup(bid)
        except Exception as exc:
            logger.warning("Could not delete expired autosave blob %s: %s", bid, exc)
        if db.delete_backup_record(bid):
            pruned += 1
    return pruned


class BackupMediaEntry(BaseModel):
    archive_path: str
    mime_type: str
    ext: str


class FilmBackupManifest(BaseModel):
    schema_version: int = Field(ge=1, le=2)
    saved_at: float
    label: str = Field(default="", max_length=160)
    project: dict[str, Any]
    assets: list[dict[str, Any]] = Field(default_factory=list)
    story_scenes: list[dict[str, Any]] = Field(default_factory=list)
    scenes: list[dict[str, Any]] = Field(default_factory=list)
    rules: list[dict[str, Any]] = Field(default_factory=list)
    media_files: dict[str, BackupMediaEntry] = Field(default_factory=dict)


def safe_backup_download_filename(title: str) -> str:
    slug = _SLUG_RE.sub("-", (title or "film").strip()).strip("-").lower()[:48] or "film"
    return f"storycraft-{slug}-backup.zip"


def compute_project_save_status(
    project: dict[str, Any],
    assets: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    backups: list[dict[str, Any]],
) -> dict[str, Any]:
    """Determine whether the latest saved Vault backup matches the current state of the film.

    When GCS is the active storage backend, only backups persisted to GCP (`storage_backend == "gcs"`)
    count as saved.
    """
    settings = get_settings()
    active_backend = settings.storage_backend
    qualifying_backups = [
        b for b in backups
        if active_backend != "gcs" or b.get("storage_backend") == "gcs"
    ]
    latest_backup = qualifying_backups[0] if qualifying_backups else None
    timestamps: list[float] = [float(project.get("updated_at") or project.get("created_at") or 0.0)]
    for a in assets:
        timestamps.append(float(a.get("updated_at") or a.get("created_at") or 0.0))
    for s in scenes:
        timestamps.append(float(s.get("updated_at") or s.get("created_at") or 0.0))
    for r in rules:
        if r.get("scope") == "project":
            timestamps.append(float(r.get("created_at") or 0.0))

    latest_modified_at = max(timestamps) if timestamps else 0.0
    last_saved_at = float(latest_backup.get("created_at") or 0.0) if latest_backup else None
    is_saved_current = bool(
        latest_backup
        and last_saved_at is not None
        and (last_saved_at + 0.05) >= latest_modified_at
    )
    return {
        "is_saved_current": is_saved_current,
        "has_unsaved_changes": not is_saved_current,
        "last_saved_at": last_saved_at,
        "last_backup_id": latest_backup.get("id") if latest_backup else None,
        "last_backup_label": str(latest_backup.get("label") or "") if latest_backup else "",
        "last_saved_by_autosave": is_autosave_backup(latest_backup) if latest_backup else False,
        "storage_backend": latest_backup.get("storage_backend") if latest_backup else None,
        "active_storage_backend": active_backend,
        "latest_modified_at": latest_modified_at,
        "autosave_enabled": settings.autosave_enabled,
        "autosave_interval_sec": settings.autosave_interval_sec,
    }


def _collect_project_media_ids(
    project: dict[str, Any],
    assets: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
) -> set[str]:
    mids: set[str] = set()
    for k in ("final_video_media_id", "final_srt_media_id"):
        if project.get(k):
            mids.add(str(project[k]))
    style_cfg = project.get("style_config") if isinstance(project.get("style_config"), dict) else {}
    for pillar in ("visual", "audio", "music"):
        p_cfg = style_cfg.get(pillar) if isinstance(style_cfg.get(pillar), dict) else {}
        for k in ("media_id", "keyframe_media_id"):
            if p_cfg.get(k):
                mids.add(str(p_cfg[k]))
    for a in assets:
        if a.get("media_id"):
            mids.add(str(a["media_id"]))
        cprof = a.get("character_profile") if isinstance(a.get("character_profile"), dict) else {}
        for k in ("portrait_media_id", "full_body_media_id", "character_video_media_id", "voice_preview_media_id"):
            if cprof.get(k):
                mids.add(str(cprof[k]))
    for s in scenes:
        for k in ("tts_media_id", "video_media_id", "continuity_frame_media_id", "anchor_frame_media_id", "music_media_id"):
            if s.get(k):
                mids.add(str(s[k]))
    for ss in db.list_story_scenes(project["id"]) if project.get("id") else []:
        if ss.get("master_plate_media_id"):
            mids.add(str(ss["master_plate_media_id"]))
    return mids


def _format_mb(byte_size: int) -> str:
    if byte_size >= 1024 * 1024:
        return f"{byte_size / (1024 * 1024):.1f} MB"
    if byte_size >= 1024:
        return f"{byte_size / 1024:.0f} KB"
    return f"{byte_size} B"


def build_film_backup_zip_file(
    project_id: str,
    target_path: Path,
    label: str = "",
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """Stream a self-contained portable .zip backup directly to target_path with parallel media fetches."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Project not found.")

    assets = db.list_assets(project_id)
    story_scenes = db.list_story_scenes(project_id)
    scenes = db.list_scenes(project_id)
    project_rules = [r for r in db.list_rules(project_id=project_id) if r.get("scope") == "project"]
    media_ids = _collect_project_media_ids(project, assets, scenes)

    # Resolve valid DB media records upfront
    items_to_fetch: list[tuple[str, str, str]] = []
    for mid in sorted(media_ids):
        rec = db.get_media_file(mid)
        if not rec:
            continue
        stored = rec["stored_filename"]
        if not SAFE_MEDIA_FILENAME_RE.match(stored):
            continue
        items_to_fetch.append((mid, stored, rec.get("mime_type") or "application/octet-stream"))

    storage = get_media_storage()
    saved_at = time.time()
    clean_label = (label or "").strip()[:160]
    total_media = len(items_to_fetch)

    if on_progress:
        on_progress(
            8,
            f"Collecting {total_media} media files for backup…" if total_media else "Packaging film metadata…",
        )

    def _fetch_one(item: tuple[str, str, str]) -> tuple[str, str, str, Optional[bytes]]:
        mid, stored, mime_type = item
        try:
            raw = storage.get_bytes(stored)
            return mid, stored, mime_type, raw
        except FileNotFoundError:
            logger.warning("Skipping missing media file %s during backup of project %s", stored, project_id)
            return mid, stored, mime_type, None

    media_manifest: dict[str, dict[str, str]] = {}
    with zipfile.ZipFile(target_path, mode="w", compression=zipfile.ZIP_STORED) as zf:
        if total_media > 0:
            max_workers = min(8, total_media)
            completed = 0
            # Bound in-flight fetches in waves so peak RAM stays modest even for 200+ MB films
            wave_size = max(12, max_workers * 2)
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                for start in range(0, total_media, wave_size):
                    wave = items_to_fetch[start : start + wave_size]
                    futures = [pool.submit(_fetch_one, item) for item in wave]
                    for fut in as_completed(futures):
                        mid, stored, mime_type, raw = fut.result()
                        completed += 1
                        if raw is not None:
                            ext = os.path.splitext(stored)[1].lower()
                            archive_path = f"media/{stored}"
                            comp = zipfile.ZIP_DEFLATED if ext in (".srt", ".wav") else zipfile.ZIP_STORED
                            zf.writestr(archive_path, raw, compress_type=comp)
                            media_manifest[mid] = {
                                "archive_path": archive_path,
                                "mime_type": mime_type,
                                "ext": ext,
                            }
                        if on_progress and (completed == total_media or completed % 4 == 0):
                            pct = 10 + int((completed / total_media) * 65)
                            on_progress(pct, f"Packaging media ({completed}/{total_media})…")

        if on_progress:
            on_progress(78, "Writing film manifest…")

        manifest = {
            "schema_version": BACKUP_SCHEMA_VERSION,
            "saved_at": saved_at,
            "label": clean_label,
            "project": project,
            "assets": assets,
            "story_scenes": story_scenes,
            "scenes": scenes,
            "rules": project_rules,
            "media_files": media_manifest,
        }
        zf.writestr(
            "manifest.json",
            json.dumps(manifest, indent=2).encode("utf-8"),
            compress_type=zipfile.ZIP_DEFLATED,
        )

    try:
        os.chmod(target_path, 0o600)
    except OSError:
        pass

    byte_size = target_path.stat().st_size
    return {
        "project_id": project_id,
        "project_title": project.get("title") or "Untitled Film",
        "label": clean_label,
        "scene_count": len(scenes),
        "rendered_scene_count": sum(1 for s in scenes if s.get("video_media_id")),
        "has_final_video": bool(project.get("final_video_media_id")),
        "byte_size": byte_size,
        "saved_at": saved_at,
    }


def build_film_backup_zip(
    project_id: str,
    label: str = "",
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> tuple[bytes, dict[str, Any]]:
    """Build a self-contained portable .zip backup of the entire film (metadata + all media)."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="storycraft_bak_build_"))
    tmp_zip = tmp_dir / "backup.zip"
    try:
        summary = build_film_backup_zip_file(project_id, tmp_zip, label=label, on_progress=on_progress)
        return tmp_zip.read_bytes(), summary
    finally:
        try:
            if tmp_zip.exists():
                tmp_zip.unlink()
            if tmp_dir.exists():
                tmp_dir.rmdir()
        except OSError:
            pass


def save_film_backup(
    project_id: str,
    label: str = "",
    on_progress: Optional[Callable[[int, str], None]] = None,
) -> dict[str, Any]:
    """Save a complete recoverable film snapshot into private storage (GCS or Local Vault) + SQLite index."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="storycraft_bak_save_"))
    tmp_zip = tmp_dir / "backup.zip"
    try:
        summary = build_film_backup_zip_file(project_id, tmp_zip, label=label, on_progress=on_progress)
        storage = get_media_storage()
        backend_name = get_settings().storage_backend
        if on_progress:
            where = "Cloud Vault (GCS)" if backend_name == "gcs" else "Local Vault"
            on_progress(82, f"Uploading {_format_mb(summary['byte_size'])} snapshot to {where}…")
        if hasattr(storage, "put_backup_file"):
            backup_id = storage.put_backup_file(tmp_zip)
        else:
            backup_id = storage.put_backup_bytes(tmp_zip.read_bytes())
        if on_progress:
            on_progress(96, "Finalizing backup record…")
        src_proj = db.get_project(summary["project_id"]) or {}
        owner_email = (src_proj.get("owner_email") or DEFAULT_OWNER_EMAIL).strip().lower()
        rec = db.create_backup_record(
            backup_id=backup_id,
            project_id=summary["project_id"],
            project_title=summary["project_title"],
            owner_email=owner_email,
            label=summary["label"],
            scene_count=summary["scene_count"],
            rendered_scene_count=summary["rendered_scene_count"],
            has_final_video=summary["has_final_video"],
            byte_size=summary["byte_size"],
            storage_backend=backend_name,
            created_at=summary["saved_at"],
        )
        if not is_autosave_backup(rec):
            try:
                from app.services.autosave import autosave_manager

                autosave_manager.clear_dirty(summary["project_id"], mark_saved_now=True)
            except Exception:
                pass
        return rec
    finally:
        try:
            if tmp_zip.exists():
                tmp_zip.unlink()
            if tmp_dir.exists():
                tmp_dir.rmdir()
        except OSError:
            pass


def _peek_manifest_summary_from_zip(raw_bytes: bytes) -> Optional[dict[str, Any]]:
    """Safely read ONLY manifest.json metadata from a stored vault backup without extracting media."""
    try:
        if len(raw_bytes) > MAX_BACKUP_UPLOAD_BYTES or raw_bytes[:4] not in (b"PK\x03\x04", b"PK\x05\x06"):
            return None
        with zipfile.ZipFile(io.BytesIO(raw_bytes), mode="r") as zf:
            info = zf.getinfo("manifest.json")
            if info.file_size > 10 * 1024 * 1024:
                return None
            data = json.loads(zf.read(info).decode("utf-8"))
        manifest = FilmBackupManifest.model_validate(data)
        proj = manifest.project
        return {
            "project_id": str(proj.get("id") or ""),
            "project_title": str(proj.get("title") or "Saved Film"),
            "owner_email": str(proj.get("owner_email") or DEFAULT_OWNER_EMAIL).strip().lower(),
            "label": manifest.label,
            "scene_count": len(manifest.scenes),
            "rendered_scene_count": sum(1 for s in manifest.scenes if s.get("video_media_id")),
            "has_final_video": bool(proj.get("final_video_media_id")),
            "byte_size": len(raw_bytes),
            "created_at": manifest.saved_at,
        }
    except Exception:
        return None


def list_recoverable_backups(
    project_id: Optional[str] = None,
    *,
    owner_email: Optional[str] = None,
) -> list[dict[str, Any]]:
    """List saved backups scoped strictly to owner_email; also rediscover missing vault/GCS backups."""
    clean_owner = owner_email.strip().lower() if owner_email is not None else None
    records = db.list_backup_records(project_id=project_id, owner_email=clean_owner)
    if project_id:
        return records

    all_known_ids = {r["id"] for r in db.list_backup_records(limit=500)}
    storage = get_media_storage()
    backend_name = get_settings().storage_backend
    try:
        vault_ids = storage.list_backup_ids()
    except Exception as exc:
        logger.warning("Could not scan vault backup directory: %s", exc)
        vault_ids = []

    for bid in vault_ids[:30]:
        if bid in all_known_ids:
            continue
        try:
            raw = storage.get_backup_bytes(bid)
            meta = _peek_manifest_summary_from_zip(raw)
            if meta:
                rec = db.create_backup_record(
                    backup_id=bid,
                    project_id=meta["project_id"] or bid,
                    project_title=meta["project_title"],
                    owner_email=meta["owner_email"],
                    label=meta["label"],
                    scene_count=meta["scene_count"],
                    rendered_scene_count=meta["rendered_scene_count"],
                    has_final_video=meta["has_final_video"],
                    byte_size=meta["byte_size"],
                    storage_backend=backend_name,
                    created_at=meta["created_at"],
                )
                if clean_owner is None or (rec.get("owner_email") or "").strip().lower() == clean_owner:
                    records.append(rec)
        except Exception:
            continue

    records.sort(key=lambda r: float(r.get("created_at") or 0.0), reverse=True)
    return records


def _validate_restored_media_magic(raw: bytes, ext: str) -> bool:
    """Verify restored archive media bytes match the declared extension's magic header."""
    if not raw:
        return False
    if ext == ".png":
        return raw.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".jpg":
        return raw.startswith(b"\xff\xd8\xff")
    if ext == ".webp":
        return len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    if ext == ".wav":
        return len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"
    if ext == ".mp3":
        return raw.startswith(b"ID3") or (len(raw) >= 2 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0)
    if ext == ".mp4":
        return len(raw) >= 12 and (b"ftyp" in raw[:32] or b"moov" in raw[:64])
    if ext == ".srt":
        try:
            raw.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False
    return False


def restore_film_from_zip_bytes(
    raw_zip_bytes: bytes,
    *,
    owner_email: str = DEFAULT_OWNER_EMAIL,
) -> dict[str, Any]:
    """Validate and restore an entire StoryCraft film project from a .zip backup into a fresh project record.

    Security controls:
    - Enforces compressed and decompressed byte caps + entry count cap (zip-bomb defense).
    - Strict allow-list on archive paths (blocks zip-slip traversal, absolute paths, and symlinks).
    - Magic-byte checks every media entry and stores under fresh server-generated UUID filenames.
    - TODO(security): For multi-tenant cloud deployments, scan uploaded backup archives with a
      sandboxed antivirus/CDR service prior to parsing.
    """
    if not raw_zip_bytes:
        raise ValueError("Uploaded backup file is empty.")
    if len(raw_zip_bytes) > MAX_BACKUP_UPLOAD_BYTES:
        raise ValueError(f"Backup exceeds maximum allowed size ({MAX_BACKUP_UPLOAD_BYTES // (1024 * 1024)} MB).")
    if raw_zip_bytes[:4] not in (b"PK\x03\x04", b"PK\x05\x06"):
        raise ValueError("Invalid backup file: expected a StoryCraft .zip archive.")

    try:
        zf_ctx = zipfile.ZipFile(io.BytesIO(raw_zip_bytes), mode="r")
    except zipfile.BadZipFile as exc:
        raise ValueError("Corrupted or invalid .zip backup file.") from exc

    with zf_ctx as zf:
        infos = zf.infolist()
        if len(infos) > MAX_BACKUP_ENTRIES:
            raise ValueError("Backup archive contains too many entries.")

        total_uncompressed = 0
        allowed_media_infos: dict[str, zipfile.ZipInfo] = {}
        manifest_info: Optional[zipfile.ZipInfo] = None

        for info in infos:
            name = info.filename
            # Reject directories, symlinks, Windows separators, traversal segments, and unexpected files
            if info.is_dir():
                continue
            unix_mode = (info.external_attr >> 16) & 0o170000
            if unix_mode == 0o120000:  # POSIX symlink
                raise ValueError("Backup archive contains disallowed symbolic links.")
            if "\\" in name or name.startswith("/") or ".." in name.split("/"):
                raise ValueError("Backup archive contains unsafe file paths.")

            total_uncompressed += info.file_size
            if total_uncompressed > MAX_BACKUP_UNCOMPRESSED_BYTES:
                raise ValueError("Backup archive exceeds maximum uncompressed size limit.")

            if name == "manifest.json":
                if info.file_size > 10 * 1024 * 1024:
                    raise ValueError("Backup manifest is too large.")
                manifest_info = info
            elif _MEDIA_ENTRY_RE.match(name):
                allowed_media_infos[name] = info
            else:
                raise ValueError(f"Unexpected file in backup archive: {os.path.basename(name)}")

        if manifest_info is None:
            raise ValueError("Backup archive is missing manifest.json.")

        try:
            manifest_raw = json.loads(zf.read(manifest_info).decode("utf-8"))
            manifest = FilmBackupManifest.model_validate(manifest_raw)
        except Exception as exc:
            raise ValueError("Invalid or unsupported StoryCraft backup manifest.") from exc

        proj = manifest.project
        orig_title = str(proj.get("title") or "Recovered Film").strip()[:120]
        recovered_title = orig_title if orig_title.endswith("(Recovered)") else f"{orig_title} (Recovered)"

        clean_owner = (owner_email or DEFAULT_OWNER_EMAIL).strip().lower()
        new_project = db.create_project(
            title=recovered_title,
            premise=str(proj.get("premise") or orig_title)[:2000],
            audience=str(proj.get("audience") or "All ages")[:120],
            target_duration_sec=max(15, min(600, int(proj.get("target_duration_sec") or 60))),
            aspect_ratio=str(proj.get("aspect_ratio") or "16:9") if proj.get("aspect_ratio") in ("16:9", "9:16") else "16:9",
            resolution=str(proj.get("resolution") or "720p") if proj.get("resolution") in ("360p", "720p", "1080p", "4k") else "720p",
            pacing_template=str(proj.get("pacing_template") or "historical_mini_doc")[:80],
            narrator_voice=str(proj.get("narrator_voice") or "Charon")[:40],
            narrator_style=str(proj.get("narrator_style") or "Warm, clear documentary storyteller")[:240],
            intake_questions=list(proj.get("intake_questions") or []),
            source_script=str(proj.get("source_script") or "")[:30000],
            script_filename=str(proj.get("script_filename") or "")[:120],
            owner_email=clean_owner,
            is_example=False,
        )
        new_pid = new_project["id"]

        # 1. Restore media files under fresh UUID filenames
        storage = get_media_storage()
        media_id_map: dict[str, str] = {}
        for old_mid, entry in manifest.media_files.items():
            arch_path = entry.archive_path
            if arch_path not in allowed_media_infos:
                continue
            ext = entry.ext.lower()
            raw_bytes = zf.read(allowed_media_infos[arch_path])
            if not _validate_restored_media_magic(raw_bytes, ext):
                raise ValueError(f"Media integrity check failed for {os.path.basename(arch_path)}.")
            if ext == ".mp4":
                from app.services.assembler import is_fragmented_mp4, remux_mp4_bytes_to_faststart

                if is_fragmented_mp4(raw_bytes[:65536]):
                    repaired = remux_mp4_bytes_to_faststart(raw_bytes)
                    if repaired:
                        raw_bytes = repaired
            stored_name = storage.put_bytes(raw_bytes, ext, mime_type=entry.mime_type)
            created_m = db.create_media_file(new_pid, stored_name, entry.mime_type, len(raw_bytes))
            media_id_map[old_mid] = created_m["id"]

        def _remap_mid(old_val: Any) -> Optional[str]:
            if not old_val:
                return None
            return media_id_map.get(str(old_val))

        # 2. Restore assets with remapped media IDs & view_group IDs
        asset_id_map: dict[str, str] = {}
        view_group_id_map: dict[str, str] = {}
        for a in manifest.assets:
            kind = str(a.get("kind") or "prop")
            if kind not in ("style_key", "character", "prop", "location"):
                kind = "prop"
            vgroup = json.loads(json.dumps(a.get("view_group") or {}))
            if isinstance(vgroup, dict) and vgroup.get("group_id"):
                old_gid = str(vgroup["group_id"])
                if old_gid not in view_group_id_map:
                    view_group_id_map[old_gid] = f"vg_{uuid.uuid4().hex[:12]}"
                vgroup["group_id"] = view_group_id_map[old_gid]
            created_a = db.create_asset(
                project_id=new_pid,
                kind=kind,
                name=str(a.get("name") or "Asset")[:120],
                description=str(a.get("description") or "")[:1200],
                visual_prompt=str(a.get("visual_prompt") or "")[:3000],
                view_group=vgroup if isinstance(vgroup, dict) else {},
            )
            cprof = json.loads(json.dumps(a.get("character_profile") or {}))
            if isinstance(cprof, dict):
                for mk in ("portrait_media_id", "full_body_media_id", "character_video_media_id", "voice_preview_media_id"):
                    if mk in cprof:
                        cprof[mk] = _remap_mid(cprof.get(mk))
            db.update_asset(
                created_a["id"],
                media_id=_remap_mid(a.get("media_id")),
                qa_status=str(a.get("qa_status") or "pending")[:20],
                qa_report_json=json.dumps(a.get("qa_report") or {}),
                character_profile_json=json.dumps(cprof if isinstance(cprof, dict) else {}),
                view_group_json=json.dumps(vgroup if isinstance(vgroup, dict) else {}),
                approved=1 if a.get("approved") else 0,
                version=max(0, int(a.get("version") or 0)),
            )
            if a.get("id"):
                asset_id_map[str(a["id"])] = created_a["id"]

        # 3. Restore style_config with remapped media IDs (drop any legacy temporal video reference)
        style_cfg = json.loads(json.dumps(proj.get("style_config") or {}))
        for pillar in ("visual", "audio", "music"):
            p_cfg = style_cfg.get(pillar)
            if isinstance(p_cfg, dict):
                if "media_id" in p_cfg:
                    p_cfg["media_id"] = _remap_mid(p_cfg.get("media_id"))
                if "keyframe_media_id" in p_cfg:
                    p_cfg["keyframe_media_id"] = _remap_mid(p_cfg.get("keyframe_media_id"))
        if isinstance(style_cfg.get("temporal"), dict):
            style_cfg["temporal"]["source_type"] = "prompt"
            for legacy_k in ("media_id", "media_kind", "use_video_reference", "shared_with_visual", "duration_sec", "analysis", "compiled_prompt"):
                style_cfg["temporal"].pop(legacy_k, None)

        # 4. Restore scenes with remapped asset & media IDs
        scene_id_map: dict[str, str] = {}
        # 3b. Restore story_scenes (dramatic scene containers)
        story_scene_id_map: dict[str, str] = {}
        for ss_idx, ss in enumerate(manifest.story_scenes, start=1):
            old_loc = str(ss.get("location_asset_id") or "")
            new_loc = asset_id_map.get(old_loc) if old_loc else None
            created_ss = db.create_story_scene(
                project_id=new_pid,
                scene_number=int(ss.get("scene_number") or ss_idx),
                title=str(ss.get("title") or f"Scene {ss_idx}")[:160],
                location_asset_id=new_loc,
                blocking_notes=str(ss.get("blocking_notes") or "")[:1200],
                lighting_state=str(ss.get("lighting_state") or "")[:400],
                master_plate_media_id=_remap_mid(ss.get("master_plate_media_id")),
            )
            if ss.get("id"):
                story_scene_id_map[str(ss["id"])] = created_ss["id"]

        # 4. Restore shots (`scenes` table)
        for idx, sc in enumerate(manifest.scenes, start=1):
            remapped_aids = [
                asset_id_map[str(aid)]
                for aid in (sc.get("asset_ids") or [])
                if str(aid) in asset_id_map
            ]
            created_sc = db.create_scene(
                project_id=new_pid,
                scene_index=int(sc.get("scene_index") or idx),
                title=str(sc.get("title") or f"Scene {idx}")[:160],
                beat_summary=str(sc.get("beat_summary") or "")[:1000],
                narration_text=str(sc.get("narration_text") or "")[:1200],
                on_screen_text=str(sc.get("on_screen_text") or "")[:80],
                action_prompt=str(sc.get("action_prompt") or "")[:3000],
                audio_prompt=str(sc.get("audio_prompt") or "")[:1000],
                asset_ids=remapped_aids,
                duration_sec=max(3, min(15, int(sc.get("duration_sec") or 10))),
            )
            if sc.get("id"):
                scene_id_map[str(sc["id"])] = created_sc["id"]
            audio_mode_val = str(sc.get("audio_mode") or "auto")
            if audio_mode_val not in ("auto", "dialogue", "narration", "music_action", "ambient_only"):
                audio_mode_val = "auto"
            music_src_val = str(sc.get("music_source") or "film_score")
            if music_src_val not in ("film_score", "scene_cue", "none"):
                music_src_val = "film_score"
            cont_mode_val = str(sc.get("continuity_mode") or "auto")
            if cont_mode_val not in ("auto", "establish", "cut_anchor", "continuous_start_frame", "independent"):
                cont_mode_val = "auto"
            old_ssid = str(sc.get("story_scene_id") or "")
            db.update_scene(
                created_sc["id"],
                narration_delivery=str(sc.get("narration_delivery") or "")[:280],
                compiled_prompt=str(sc.get("compiled_prompt") or ""),
                tts_media_id=_remap_mid(sc.get("tts_media_id")),
                tts_duration_sec=sc.get("tts_duration_sec"),
                video_media_id=_remap_mid(sc.get("video_media_id")),
                omni_interaction_id=sc.get("omni_interaction_id"),
                status=str(sc.get("status") or "draft")[:20],
                qa_notes=str(sc.get("qa_notes") or "")[:1000],
                qa_report_json=json.dumps(sc.get("qa_report") or {}),
                continuity_frame_media_id=_remap_mid(sc.get("continuity_frame_media_id")),
                audio_mode=audio_mode_val,
                music_source=music_src_val,
                music_prompt=str(sc.get("music_prompt") or "")[:1200],
                music_media_id=_remap_mid(sc.get("music_media_id")),
                music_duration_sec=sc.get("music_duration_sec"),
                music_offset_sec=float(sc.get("music_offset_sec") if sc.get("music_offset_sec") is not None else -1.0),
                music_gain_db=float(sc.get("music_gain_db") or 0.0),
                video_audio_gain_db=float(sc.get("video_audio_gain_db") or 0.0),
                story_scene_id=story_scene_id_map.get(old_ssid) if old_ssid else None,
                shot_index_in_scene=max(1, int(sc.get("shot_index_in_scene") or 1)),
                continuity_mode=cont_mode_val,
                anchor_frame_media_id=_remap_mid(sc.get("anchor_frame_media_id")),
                anchor_timestamp_sec=sc.get("anchor_timestamp_sec"),
            )

        # 5. Restore project-scoped failure rules
        for r in manifest.rules:
            cat = str(r.get("category") or "action")
            if cat not in ("character", "prop", "action", "composition", "audio", "text"):
                cat = "action"
            db.create_rule(
                category=cat,
                symptom=str(r.get("symptom") or "")[:300],
                rule_instruction=str(r.get("rule_instruction") or "")[:1000],
                scope="project",
                project_id=new_pid,
                owner_email=clean_owner,
            )

        # 6. Finalize project pointers
        old_sk = str(proj.get("style_key_asset_id") or "")
        final_vid = _remap_mid(proj.get("final_video_media_id"))
        final_srt = _remap_mid(proj.get("final_srt_media_id"))
        status_val = str(proj.get("status") or ("assembled" if final_vid else "scenes"))[:30]
        cont_rep = json.loads(json.dumps(proj.get("continuity_report") or {}))
        if isinstance(cont_rep, dict) and cont_rep:
            if isinstance(cont_rep.get("audited_video_ids"), dict):
                cont_rep["audited_video_ids"] = {
                    scene_id_map.get(str(sid), str(sid)): _remap_mid(vid)
                    for sid, vid in cont_rep["audited_video_ids"].items()
                    if str(sid) in scene_id_map
                }
            if isinstance(cont_rep.get("junctions"), list):
                for j in cont_rep["junctions"]:
                    if isinstance(j, dict):
                        for sk in ("from_scene_id", "to_scene_id", "target_scene_id"):
                            if j.get(sk) and str(j[sk]) in scene_id_map:
                                j[sk] = scene_id_map[str(j[sk])]
        restored_project = db.update_project_fields(
            new_pid,
            intake_answers_json=json.dumps(proj.get("intake_answers") or {}),
            style_guide_json=json.dumps(proj.get("style_guide") or {}),
            style_config_json=json.dumps(style_cfg),
            style_key_asset_id=asset_id_map.get(old_sk),
            final_video_media_id=final_vid,
            final_srt_media_id=final_srt,
            continuity_report_json=json.dumps(cont_rep if isinstance(cont_rep, dict) else {}),
            status=status_val,
        )

    try:
        from app.services.autosave import autosave_manager

        autosave_manager.clear_dirty(new_pid)
    except Exception:
        pass

    return {
        "project": restored_project,
        "assets_restored": len(asset_id_map),
        "scenes_restored": len(manifest.scenes),
        "media_restored": len(media_id_map),
        "has_final_video": bool(final_vid),
    }


def restore_film_from_saved_backup(
    backup_id: str,
    *,
    owner_email: str = DEFAULT_OWNER_EMAIL,
) -> dict[str, Any]:
    """Recover an entire film project from a previously saved vault/GCS backup."""
    clean_id = validate_backup_id(backup_id)
    storage = get_media_storage()
    raw = storage.get_backup_bytes(clean_id)
    return restore_film_from_zip_bytes(raw, owner_email=owner_email)


def duplicate_project_for_user(
    source_project_id: str,
    new_owner_email: str,
    *,
    title_suffix: str = " (My Copy)",
) -> dict[str, Any]:
    """Deep-clone a film (e.g. a shared Example Film) into a private editable copy owned by `new_owner_email`.

    Copies every referenced media blob independently (server-side copy on GCS, file copy on local vault)
    so editing or deleting the clone can never affect the original film.
    """
    proj = db.get_project(source_project_id)
    if not proj:
        raise ValueError("Source project not found.")

    clean_owner = (new_owner_email or DEFAULT_OWNER_EMAIL).strip().lower()
    assets = db.list_assets(source_project_id)
    story_scenes = db.list_story_scenes(source_project_id)
    scenes = db.list_scenes(source_project_id)
    project_rules = [r for r in db.list_rules(project_id=source_project_id) if r.get("scope") == "project"]
    media_ids = _collect_project_media_ids(proj, assets, scenes)

    base_title = str(proj.get("title") or "Untitled Film").strip()
    suffix = title_suffix if (title_suffix and not base_title.endswith(title_suffix.strip())) else ""
    cloned_title = (base_title[: max(1, 140 - len(suffix))] + suffix).strip()

    new_project = db.create_project(
        title=cloned_title,
        premise=str(proj.get("premise") or cloned_title)[:2000],
        audience=str(proj.get("audience") or "All ages")[:120],
        target_duration_sec=max(15, min(600, int(proj.get("target_duration_sec") or 60))),
        aspect_ratio=str(proj.get("aspect_ratio") or "16:9") if proj.get("aspect_ratio") in ("16:9", "9:16") else "16:9",
        resolution=str(proj.get("resolution") or "720p") if proj.get("resolution") in ("360p", "720p", "1080p", "4k") else "720p",
        pacing_template=str(proj.get("pacing_template") or "historical_mini_doc")[:80],
        narrator_voice=str(proj.get("narrator_voice") or "Charon")[:40],
        narrator_style=str(proj.get("narrator_style") or "Warm, clear documentary storyteller")[:240],
        intake_questions=list(proj.get("intake_questions") or []),
        source_script=str(proj.get("source_script") or "")[:30000],
        script_filename=str(proj.get("script_filename") or "")[:120],
        owner_email=clean_owner,
        is_example=False,
    )
    new_pid = new_project["id"]

    # 1. Copy every referenced media blob in parallel under fresh UUID filenames
    storage = get_media_storage()
    items_to_copy: list[tuple[str, str, str, str]] = []
    for old_mid in sorted(media_ids):
        rec = db.get_media_file(old_mid)
        if not rec:
            continue
        stored = rec["stored_filename"]
        if not SAFE_MEDIA_FILENAME_RE.match(stored):
            continue
        ext = os.path.splitext(stored)[1].lower()
        mime_type = rec.get("mime_type") or "application/octet-stream"
        items_to_copy.append((old_mid, stored, ext, mime_type))

    def _copy_one(item: tuple[str, str, str, str]) -> tuple[str, Optional[str], str, int]:
        old_mid, stored, ext, mime_type = item
        try:
            if hasattr(storage, "copy_object"):
                new_stored, byte_size = storage.copy_object(stored, ext, mime_type=mime_type)
            else:
                raw = storage.get_bytes(stored)
                new_stored = storage.put_bytes(raw, ext, mime_type=mime_type)
                byte_size = len(raw)
            return old_mid, new_stored, mime_type, byte_size
        except FileNotFoundError:
            logger.warning("Skipping missing media file %s while duplicating project %s", stored, source_project_id)
            return old_mid, None, mime_type, 0

    media_id_map: dict[str, str] = {}
    if items_to_copy:
        with ThreadPoolExecutor(max_workers=min(8, len(items_to_copy))) as pool:
            for old_mid, new_stored, mime_type, byte_size in pool.map(_copy_one, items_to_copy):
                if new_stored:
                    created_m = db.create_media_file(new_pid, new_stored, mime_type, byte_size)
                    media_id_map[old_mid] = created_m["id"]

    def _remap_mid(old_val: Any) -> Optional[str]:
        if not old_val:
            return None
        return media_id_map.get(str(old_val))

    # 2. Clone assets
    asset_id_map: dict[str, str] = {}
    view_group_id_map: dict[str, str] = {}
    for a in assets:
        vgroup = json.loads(json.dumps(a.get("view_group") or {}))
        if isinstance(vgroup, dict) and vgroup.get("group_id"):
            old_gid = str(vgroup["group_id"])
            if old_gid not in view_group_id_map:
                view_group_id_map[old_gid] = f"vg_{uuid.uuid4().hex[:12]}"
            vgroup["group_id"] = view_group_id_map[old_gid]
        created_a = db.create_asset(
            project_id=new_pid,
            kind=str(a.get("kind") or "prop"),
            name=str(a.get("name") or "Asset")[:120],
            description=str(a.get("description") or "")[:1200],
            visual_prompt=str(a.get("visual_prompt") or "")[:3000],
            view_group=vgroup if isinstance(vgroup, dict) else {},
        )
        cprof = json.loads(json.dumps(a.get("character_profile") or {}))
        if isinstance(cprof, dict):
            for mk in ("portrait_media_id", "full_body_media_id", "character_video_media_id", "voice_preview_media_id"):
                if mk in cprof:
                    cprof[mk] = _remap_mid(cprof.get(mk))
        db.update_asset(
            created_a["id"],
            media_id=_remap_mid(a.get("media_id")),
            qa_status=str(a.get("qa_status") or "pending")[:20],
            qa_report_json=json.dumps(a.get("qa_report") or {}),
            character_profile_json=json.dumps(cprof if isinstance(cprof, dict) else {}),
            view_group_json=json.dumps(vgroup if isinstance(vgroup, dict) else {}),
            approved=1 if a.get("approved") else 0,
            version=max(0, int(a.get("version") or 0)),
        )
        asset_id_map[str(a["id"])] = created_a["id"]

    # 3. Clone style_config with remapped media IDs (drop any legacy temporal video reference)
    style_cfg = json.loads(json.dumps(proj.get("style_config") or {}))
    for pillar in ("visual", "audio", "music"):
        p_cfg = style_cfg.get(pillar)
        if isinstance(p_cfg, dict):
            if "media_id" in p_cfg:
                p_cfg["media_id"] = _remap_mid(p_cfg.get("media_id"))
            if "keyframe_media_id" in p_cfg:
                p_cfg["keyframe_media_id"] = _remap_mid(p_cfg.get("keyframe_media_id"))
    if isinstance(style_cfg.get("temporal"), dict):
        style_cfg["temporal"]["source_type"] = "prompt"
        for legacy_k in ("media_id", "media_kind", "use_video_reference", "shared_with_visual", "duration_sec", "analysis", "compiled_prompt"):
            style_cfg["temporal"].pop(legacy_k, None)

    # 4. Clone story_scenes
    story_scene_id_map: dict[str, str] = {}
    for ss_idx, ss in enumerate(story_scenes, start=1):
        old_loc = str(ss.get("location_asset_id") or "")
        created_ss = db.create_story_scene(
            project_id=new_pid,
            scene_number=int(ss.get("scene_number") or ss_idx),
            title=str(ss.get("title") or f"Scene {ss_idx}")[:160],
            location_asset_id=asset_id_map.get(old_loc) if old_loc else None,
            blocking_notes=str(ss.get("blocking_notes") or "")[:1200],
            lighting_state=str(ss.get("lighting_state") or "")[:400],
            master_plate_media_id=_remap_mid(ss.get("master_plate_media_id")),
        )
        story_scene_id_map[str(ss["id"])] = created_ss["id"]

    # 5. Clone shots
    scene_id_map: dict[str, str] = {}
    for idx, sc in enumerate(scenes, start=1):
        remapped_aids = [
            asset_id_map[str(aid)]
            for aid in (sc.get("asset_ids") or [])
            if str(aid) in asset_id_map
        ]
        created_sc = db.create_scene(
            project_id=new_pid,
            scene_index=int(sc.get("scene_index") or idx),
            title=str(sc.get("title") or f"Scene {idx}")[:160],
            beat_summary=str(sc.get("beat_summary") or "")[:1000],
            narration_text=str(sc.get("narration_text") or "")[:1200],
            on_screen_text=str(sc.get("on_screen_text") or "")[:80],
            action_prompt=str(sc.get("action_prompt") or "")[:3000],
            audio_prompt=str(sc.get("audio_prompt") or "")[:1000],
            asset_ids=remapped_aids,
            duration_sec=max(3, min(15, int(sc.get("duration_sec") or 10))),
        )
        scene_id_map[str(sc["id"])] = created_sc["id"]
        old_ssid = str(sc.get("story_scene_id") or "")
        db.update_scene(
            created_sc["id"],
            narration_delivery=str(sc.get("narration_delivery") or "")[:280],
            compiled_prompt=str(sc.get("compiled_prompt") or ""),
            tts_media_id=_remap_mid(sc.get("tts_media_id")),
            tts_duration_sec=sc.get("tts_duration_sec"),
            video_media_id=_remap_mid(sc.get("video_media_id")),
            omni_interaction_id=None,
            status=str(sc.get("status") or "draft")[:20],
            qa_notes=str(sc.get("qa_notes") or "")[:1000],
            qa_report_json=json.dumps(sc.get("qa_report") or {}),
            continuity_frame_media_id=_remap_mid(sc.get("continuity_frame_media_id")),
            audio_mode=str(sc.get("audio_mode") or "auto"),
            music_source=str(sc.get("music_source") or "film_score"),
            music_prompt=str(sc.get("music_prompt") or "")[:1200],
            music_media_id=_remap_mid(sc.get("music_media_id")),
            music_duration_sec=sc.get("music_duration_sec"),
            music_offset_sec=float(sc.get("music_offset_sec") if sc.get("music_offset_sec") is not None else -1.0),
            music_gain_db=float(sc.get("music_gain_db") or 0.0),
            video_audio_gain_db=float(sc.get("video_audio_gain_db") or 0.0),
            story_scene_id=story_scene_id_map.get(old_ssid) if old_ssid else None,
            shot_index_in_scene=max(1, int(sc.get("shot_index_in_scene") or 1)),
            continuity_mode=str(sc.get("continuity_mode") or "auto"),
            anchor_frame_media_id=_remap_mid(sc.get("anchor_frame_media_id")),
            anchor_timestamp_sec=sc.get("anchor_timestamp_sec"),
        )

    # 6. Clone project-scoped rules
    for r in project_rules:
        db.create_rule(
            category=str(r.get("category") or "action"),
            symptom=str(r.get("symptom") or "")[:300],
            rule_instruction=str(r.get("rule_instruction") or "")[:1000],
            scope="project",
            project_id=new_pid,
            owner_email=clean_owner,
        )

    # 7. Finalize project pointers
    old_sk = str(proj.get("style_key_asset_id") or "")
    final_vid = _remap_mid(proj.get("final_video_media_id"))
    final_srt = _remap_mid(proj.get("final_srt_media_id"))
    cont_rep = json.loads(json.dumps(proj.get("continuity_report") or {}))
    if isinstance(cont_rep, dict) and cont_rep:
        if isinstance(cont_rep.get("audited_video_ids"), dict):
            cont_rep["audited_video_ids"] = {
                scene_id_map.get(str(sid), str(sid)): _remap_mid(vid)
                for sid, vid in cont_rep["audited_video_ids"].items()
                if str(sid) in scene_id_map
            }
    cloned_project = db.update_project_fields(
        new_pid,
        intake_answers_json=json.dumps(proj.get("intake_answers") or {}),
        style_guide_json=json.dumps(proj.get("style_guide") or {}),
        style_config_json=json.dumps(style_cfg),
        style_key_asset_id=asset_id_map.get(old_sk),
        final_video_media_id=final_vid,
        final_srt_media_id=final_srt,
        continuity_report_json=json.dumps(cont_rep if isinstance(cont_rep, dict) else {}),
        status=str(proj.get("status") or ("assembled" if final_vid else "scenes"))[:30],
    )
    try:
        from app.services.autosave import autosave_manager

        autosave_manager.clear_dirty(new_pid)
    except Exception:
        pass
    return {
        "project": cloned_project,
        "assets_cloned": len(asset_id_map),
        "scenes_cloned": len(scenes),
        "media_cloned": len(media_id_map),
    }
