"""Parameterized SQLite persistence layer for StoryCraft."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from app.config import DB_PATH, ensure_storage_dirs
from app.seed_rules import DEFAULT_FAILURE_RULES

_DB_LOCK = threading.RLock()


class Database:
    """Thread-safe parameterized SQLite repository (clean seam for future Cloud SQL / Postgres)."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path or DB_PATH)

    def init(self) -> None:
        ensure_storage_dirs()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(
                """
                PRAGMA foreign_keys = ON;
                PRAGMA journal_mode = WAL;

                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    premise TEXT NOT NULL,
                    audience TEXT NOT NULL DEFAULT 'All ages',
                    target_duration_sec INTEGER NOT NULL DEFAULT 60,
                    aspect_ratio TEXT NOT NULL DEFAULT '16:9',
                    resolution TEXT NOT NULL DEFAULT '720p',
                    pacing_template TEXT NOT NULL DEFAULT 'historical_mini_doc',
                    intake_questions_json TEXT NOT NULL DEFAULT '[]',
                    intake_answers_json TEXT NOT NULL DEFAULT '{}',
                    style_guide_json TEXT NOT NULL DEFAULT '{}',
                    style_config_json TEXT NOT NULL DEFAULT '{}',
                    narrator_voice TEXT NOT NULL DEFAULT 'Charon',
                    narrator_style TEXT NOT NULL DEFAULT 'Warm, clear, unhurried documentary storyteller',
                    status TEXT NOT NULL DEFAULT 'intake',
                    style_key_asset_id TEXT,
                    final_video_media_id TEXT,
                    final_srt_media_id TEXT,
                    continuity_report_json TEXT NOT NULL DEFAULT '{}',
                    source_script TEXT NOT NULL DEFAULT '',
                    script_filename TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS media_files (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    stored_filename TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    byte_size INTEGER NOT NULL,
                    gemini_file_uri TEXT,
                    gemini_uri_expires_at REAL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS assets (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    visual_prompt TEXT NOT NULL,
                    media_id TEXT,
                    qa_status TEXT NOT NULL DEFAULT 'pending',
                    qa_report_json TEXT NOT NULL DEFAULT '{}',
                    character_profile_json TEXT NOT NULL DEFAULT '{}',
                    view_group_json TEXT NOT NULL DEFAULT '{}',
                    approved INTEGER NOT NULL DEFAULT 0,
                    version INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                    FOREIGN KEY (media_id) REFERENCES media_files(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS story_scenes (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    scene_number INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    location_asset_id TEXT,
                    blocking_notes TEXT NOT NULL DEFAULT '',
                    lighting_state TEXT NOT NULL DEFAULT '',
                    master_plate_media_id TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                    FOREIGN KEY (location_asset_id) REFERENCES assets(id) ON DELETE SET NULL,
                    FOREIGN KEY (master_plate_media_id) REFERENCES media_files(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS scenes (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    scene_index INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    beat_summary TEXT NOT NULL DEFAULT '',
                    narration_text TEXT NOT NULL DEFAULT '',
                    narration_delivery TEXT NOT NULL DEFAULT '',
                    on_screen_text TEXT NOT NULL DEFAULT '',
                    action_prompt TEXT NOT NULL DEFAULT '',
                    audio_prompt TEXT NOT NULL DEFAULT '',
                    compiled_prompt TEXT NOT NULL DEFAULT '',
                    asset_ids_json TEXT NOT NULL DEFAULT '[]',
                    duration_sec INTEGER NOT NULL DEFAULT 10,
                    tts_media_id TEXT,
                    tts_duration_sec REAL,
                    video_media_id TEXT,
                    omni_interaction_id TEXT,
                    status TEXT NOT NULL DEFAULT 'draft',
                    qa_notes TEXT NOT NULL DEFAULT '',
                    qa_report_json TEXT NOT NULL DEFAULT '{}',
                    continuity_frame_media_id TEXT,
                    audio_mode TEXT NOT NULL DEFAULT 'auto',
                    music_source TEXT NOT NULL DEFAULT 'film_score',
                    music_prompt TEXT NOT NULL DEFAULT '',
                    music_media_id TEXT,
                    music_duration_sec REAL,
                    music_offset_sec REAL NOT NULL DEFAULT -1.0,
                    music_gain_db REAL NOT NULL DEFAULT 0.0,
                    video_audio_gain_db REAL NOT NULL DEFAULT 0.0,
                    story_scene_id TEXT,
                    shot_index_in_scene INTEGER NOT NULL DEFAULT 1,
                    continuity_mode TEXT NOT NULL DEFAULT 'auto',
                    anchor_frame_media_id TEXT,
                    anchor_timestamp_sec REAL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                    FOREIGN KEY (story_scene_id) REFERENCES story_scenes(id) ON DELETE SET NULL,
                    FOREIGN KEY (tts_media_id) REFERENCES media_files(id) ON DELETE SET NULL,
                    FOREIGN KEY (video_media_id) REFERENCES media_files(id) ON DELETE SET NULL,
                    FOREIGN KEY (continuity_frame_media_id) REFERENCES media_files(id) ON DELETE SET NULL,
                    FOREIGN KEY (anchor_frame_media_id) REFERENCES media_files(id) ON DELETE SET NULL,
                    FOREIGN KEY (music_media_id) REFERENCES media_files(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS failure_rules (
                    id TEXT PRIMARY KEY,
                    scope TEXT NOT NULL DEFAULT 'global',
                    project_id TEXT,
                    category TEXT NOT NULL,
                    symptom TEXT NOT NULL,
                    rule_instruction TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    job_type TEXT NOT NULL,
                    target_id TEXT,
                    status TEXT NOT NULL DEFAULT 'queued',
                    progress_pct INTEGER NOT NULL DEFAULT 0,
                    message TEXT NOT NULL DEFAULT '',
                    error_public TEXT NOT NULL DEFAULT '',
                    meta_json TEXT NOT NULL DEFAULT '{}',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS project_backups (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    project_title TEXT NOT NULL,
                    label TEXT NOT NULL DEFAULT '',
                    scene_count INTEGER NOT NULL DEFAULT 0,
                    rendered_scene_count INTEGER NOT NULL DEFAULT 0,
                    has_final_video INTEGER NOT NULL DEFAULT 0,
                    byte_size INTEGER NOT NULL DEFAULT 0,
                    storage_backend TEXT NOT NULL DEFAULT 'local',
                    created_at REAL NOT NULL
                );
                """
            )
            # Safe forward migration for existing local SQLite databases
            existing_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(projects)").fetchall()
            }
            old_style_col = "style_" + "bible" + "_json"
            if old_style_col in existing_cols and "style_guide_json" not in existing_cols:
                conn.execute(f"ALTER TABLE projects RENAME COLUMN {old_style_col} TO style_guide_json")
            elif "style_guide_json" not in existing_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN style_guide_json TEXT NOT NULL DEFAULT '{}'")
            if "style_config_json" not in existing_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN style_config_json TEXT NOT NULL DEFAULT '{}'")
            if "source_script" not in existing_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN source_script TEXT NOT NULL DEFAULT ''")
            if "script_filename" not in existing_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN script_filename TEXT NOT NULL DEFAULT ''")
            if "continuity_report_json" not in existing_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN continuity_report_json TEXT NOT NULL DEFAULT '{}'")

            scene_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(scenes)").fetchall()
            }
            if "qa_report_json" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN qa_report_json TEXT NOT NULL DEFAULT '{}'")
            if "continuity_frame_media_id" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN continuity_frame_media_id TEXT")
            if "narration_delivery" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN narration_delivery TEXT NOT NULL DEFAULT ''")
            if "audio_mode" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN audio_mode TEXT NOT NULL DEFAULT 'auto'")
            if "music_source" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN music_source TEXT NOT NULL DEFAULT 'film_score'")
            if "music_prompt" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN music_prompt TEXT NOT NULL DEFAULT ''")
            if "music_media_id" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN music_media_id TEXT")
            if "music_duration_sec" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN music_duration_sec REAL")
            if "music_offset_sec" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN music_offset_sec REAL NOT NULL DEFAULT -1.0")
            if "music_gain_db" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN music_gain_db REAL NOT NULL DEFAULT 0.0")
            if "video_audio_gain_db" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN video_audio_gain_db REAL NOT NULL DEFAULT 0.0")
            if "story_scene_id" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN story_scene_id TEXT")
            if "shot_index_in_scene" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN shot_index_in_scene INTEGER NOT NULL DEFAULT 1")
            if "continuity_mode" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN continuity_mode TEXT NOT NULL DEFAULT 'auto'")
            if "anchor_frame_media_id" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN anchor_frame_media_id TEXT")
            if "anchor_timestamp_sec" not in scene_cols:
                conn.execute("ALTER TABLE scenes ADD COLUMN anchor_timestamp_sec REAL")

            asset_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(assets)").fetchall()
            }
            if "character_profile_json" not in asset_cols:
                conn.execute("ALTER TABLE assets ADD COLUMN character_profile_json TEXT NOT NULL DEFAULT '{}'")
            if "view_group_json" not in asset_cols:
                conn.execute("ALTER TABLE assets ADD COLUMN view_group_json TEXT NOT NULL DEFAULT '{}'")

            job_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()
            }
            if "meta_json" not in job_cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN meta_json TEXT NOT NULL DEFAULT '{}'")

            # Retire legacy global audio rule that forced 'No spoken dialogue' on every scene
            conn.execute(
                """
                UPDATE failure_rules
                SET enabled = 0
                WHERE scope = 'global'
                  AND category = 'audio'
                  AND LOWER(rule_instruction) LIKE '%no spoken dialogue%'
                """
            )

            # Seed any missing default global Failure Rulebook entries (idempotent across upgrades)
            existing_symptoms = {
                r["symptom"]
                for r in conn.execute(
                    "SELECT symptom FROM failure_rules WHERE scope = ?", ("global",)
                ).fetchall()
            }
            now = time.time()
            for rule in DEFAULT_FAILURE_RULES:
                if rule["symptom"] in existing_symptoms:
                    continue
                conn.execute(
                    """
                    INSERT INTO failure_rules (id, scope, project_id, category, symptom, rule_instruction, enabled, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        "global",
                        None,
                        rule["category"],
                        rule["symptom"],
                        rule["rule_instruction"],
                        1,
                        now,
                    ),
                )
            conn.commit()
        try:
            os.chmod(self.db_path, 0o600)
        except OSError:
            pass

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with _DB_LOCK:
            conn = sqlite3.connect(str(self.db_path), timeout=30.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            try:
                yield conn
            finally:
                conn.close()

    # ---------- Projects ----------

    def create_project(
        self,
        title: str,
        premise: str,
        audience: str,
        target_duration_sec: int,
        aspect_ratio: str,
        resolution: str,
        pacing_template: str,
        narrator_voice: str,
        narrator_style: str,
        intake_questions: list[dict[str, Any]],
        source_script: str = "",
        script_filename: str = "",
    ) -> dict[str, Any]:
        pid = str(uuid.uuid4())
        now = time.time()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (
                    id, title, premise, audience, target_duration_sec, aspect_ratio,
                    resolution, pacing_template, intake_questions_json, intake_answers_json,
                    style_guide_json, narrator_voice, narrator_style, status,
                    source_script, script_filename, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    title,
                    premise,
                    audience,
                    target_duration_sec,
                    aspect_ratio,
                    resolution,
                    pacing_template,
                    json.dumps(intake_questions),
                    "{}",
                    "{}",
                    narrator_voice,
                    narrator_style,
                    "intake",
                    source_script,
                    script_filename,
                    now,
                    now,
                ),
            )
            conn.commit()
        return self.get_project(pid)  # type: ignore[return-value]

    def list_projects(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        return [self._decode_project(r) for r in rows]

    def get_project(self, project_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return self._decode_project(row) if row else None

    def update_project_fields(self, project_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        allowed = {
            "title",
            "premise",
            "audience",
            "target_duration_sec",
            "aspect_ratio",
            "resolution",
            "pacing_template",
            "intake_questions_json",
            "intake_answers_json",
            "style_guide_json",
            "style_config_json",
            "narrator_voice",
            "narrator_style",
            "status",
            "style_key_asset_id",
            "final_video_media_id",
            "final_srt_media_id",
            "continuity_report_json",
            "source_script",
            "script_filename",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_project(project_id)
        updates["updated_at"] = time.time()
        # Column names strictly come from the hardcoded `allowed` allow-list above
        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        params = list(updates.values()) + [project_id]
        with self.connect() as conn:
            conn.execute(f"UPDATE projects SET {set_clause} WHERE id = ?", params)
            conn.commit()
        return self.get_project(project_id)

    def delete_project(self, project_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            conn.commit()
            return cur.rowcount > 0

    def _decode_project(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["intake_questions"] = json.loads(d.pop("intake_questions_json", "[]") or "[]")
        d["intake_answers"] = json.loads(d.pop("intake_answers_json", "{}") or "{}")
        d["style_guide"] = json.loads(d.pop("style_guide_json", "{}") or "{}")
        d["style_config"] = json.loads(d.pop("style_config_json", "{}") or "{}")
        d["continuity_report"] = json.loads(d.pop("continuity_report_json", "{}") or "{}")
        return d

    # ---------- Media Files ----------

    def create_media_file(
        self,
        project_id: str,
        stored_filename: str,
        mime_type: str,
        byte_size: int,
    ) -> dict[str, Any]:
        mid = str(uuid.uuid4())
        now = time.time()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO media_files (id, project_id, stored_filename, mime_type, byte_size, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (mid, project_id, stored_filename, mime_type, byte_size, now),
            )
            conn.commit()
        return self.get_media_file(mid)  # type: ignore[return-value]

    def get_media_file(self, media_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM media_files WHERE id = ?", (media_id,)).fetchone()
        return dict(row) if row else None

    def update_media_gemini_uri(self, media_id: str, uri: str, expires_at: float) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE media_files SET gemini_file_uri = ?, gemini_uri_expires_at = ? WHERE id = ?",
                (uri, expires_at, media_id),
            )
            conn.commit()

    # ---------- Assets ----------

    def create_asset(
        self,
        project_id: str,
        kind: str,
        name: str,
        description: str,
        visual_prompt: str,
        character_profile: Optional[dict[str, Any]] = None,
        view_group: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        aid = str(uuid.uuid4())
        now = time.time()
        profile_json = json.dumps(character_profile or {})
        vg_json = json.dumps(view_group or {})
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO assets (
                    id, project_id, kind, name, description, visual_prompt,
                    qa_status, qa_report_json, character_profile_json, view_group_json, approved, version, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (aid, project_id, kind, name, description, visual_prompt, "pending", "{}", profile_json, vg_json, 0, 0, now, now),
            )
            conn.commit()
        return self.get_asset(aid)  # type: ignore[return-value]

    def list_assets(self, project_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM assets WHERE project_id = ?
                ORDER BY CASE kind WHEN 'style_key' THEN 0 WHEN 'character' THEN 1 WHEN 'prop' THEN 2 ELSE 3 END,
                         created_at ASC
                """,
                (project_id,),
            ).fetchall()
        return [self._decode_asset(r) for r in rows]

    def get_asset(self, asset_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        return self._decode_asset(row) if row else None

    def update_asset(self, asset_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        allowed = {
            "kind",
            "name",
            "description",
            "visual_prompt",
            "media_id",
            "qa_status",
            "qa_report_json",
            "character_profile_json",
            "view_group_json",
            "approved",
            "version",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_asset(asset_id)
        updates["updated_at"] = time.time()
        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        params = list(updates.values()) + [asset_id]
        with self.connect() as conn:
            conn.execute(f"UPDATE assets SET {set_clause} WHERE id = ?", params)
            conn.commit()
        return self.get_asset(asset_id)

    def clear_project_blueprint_entities(self, project_id: str) -> None:
        now = time.time()
        with self.connect() as conn:
            conn.execute("DELETE FROM scenes WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM story_scenes WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM assets WHERE project_id = ?", (project_id,))
            conn.execute(
                "UPDATE projects SET style_key_asset_id = NULL, final_video_media_id = NULL, final_srt_media_id = NULL, updated_at = ? WHERE id = ?",
                (now, project_id),
            )
            conn.commit()

    def _decode_asset(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["qa_report"] = json.loads(d.pop("qa_report_json", "{}") or "{}")
        d["character_profile"] = json.loads(d.pop("character_profile_json", "{}") or "{}")
        d["view_group"] = json.loads(d.pop("view_group_json", "{}") or "{}")
        d["approved"] = bool(d.get("approved", 0))
        return d

    # ---------- Scenes ----------

    def create_scene(
        self,
        project_id: str,
        scene_index: int,
        title: str,
        beat_summary: str,
        narration_text: str,
        on_screen_text: str,
        action_prompt: str,
        audio_prompt: str,
        asset_ids: list[str],
        duration_sec: int = 10,
    ) -> dict[str, Any]:
        sid = str(uuid.uuid4())
        now = time.time()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO scenes (
                    id, project_id, scene_index, title, beat_summary, narration_text,
                    on_screen_text, action_prompt, audio_prompt, compiled_prompt,
                    asset_ids_json, duration_sec, status, qa_notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sid,
                    project_id,
                    scene_index,
                    title,
                    beat_summary,
                    narration_text,
                    on_screen_text,
                    action_prompt,
                    audio_prompt,
                    "",
                    json.dumps(asset_ids),
                    duration_sec,
                    "draft",
                    "",
                    now,
                    now,
                ),
            )
            conn.commit()
        return self.get_scene(sid)  # type: ignore[return-value]

    def list_scenes(self, project_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_index ASC",
                (project_id,),
            ).fetchall()
        return [self._decode_scene(r) for r in rows]

    def get_scene(self, scene_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM scenes WHERE id = ?", (scene_id,)).fetchone()
        return self._decode_scene(row) if row else None

    def update_scene(self, scene_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        allowed = {
            "scene_index",
            "title",
            "beat_summary",
            "narration_text",
            "narration_delivery",
            "on_screen_text",
            "action_prompt",
            "audio_prompt",
            "compiled_prompt",
            "asset_ids_json",
            "duration_sec",
            "tts_media_id",
            "tts_duration_sec",
            "video_media_id",
            "omni_interaction_id",
            "status",
            "qa_notes",
            "qa_report_json",
            "continuity_frame_media_id",
            "audio_mode",
            "music_source",
            "music_prompt",
            "music_media_id",
            "music_duration_sec",
            "music_offset_sec",
            "music_gain_db",
            "video_audio_gain_db",
            "story_scene_id",
            "shot_index_in_scene",
            "continuity_mode",
            "anchor_frame_media_id",
            "anchor_timestamp_sec",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_scene(scene_id)
        updates["updated_at"] = time.time()
        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        params = list(updates.values()) + [scene_id]
        with self.connect() as conn:
            conn.execute(f"UPDATE scenes SET {set_clause} WHERE id = ?", params)
            conn.commit()
        return self.get_scene(scene_id)

    def _decode_scene(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["asset_ids"] = json.loads(d.pop("asset_ids_json", "[]") or "[]")
        d["qa_report"] = json.loads(d.pop("qa_report_json", "{}") or "{}")
        return d

    # ---------- Story Scenes (Dramatic Set Containers Grouping Shots) ----------

    def create_story_scene(
        self,
        project_id: str,
        scene_number: int,
        title: str,
        *,
        location_asset_id: Optional[str] = None,
        blocking_notes: str = "",
        lighting_state: str = "",
        master_plate_media_id: Optional[str] = None,
    ) -> dict[str, Any]:
        ssid = str(uuid.uuid4())
        now = time.time()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO story_scenes (
                    id, project_id, scene_number, title, location_asset_id,
                    blocking_notes, lighting_state, master_plate_media_id,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ssid,
                    project_id,
                    int(scene_number),
                    title.strip()[:160],
                    location_asset_id,
                    (blocking_notes or "").strip()[:1200],
                    (lighting_state or "").strip()[:400],
                    master_plate_media_id,
                    now,
                    now,
                ),
            )
            conn.commit()
        return self.get_story_scene(ssid)  # type: ignore[return-value]

    def list_story_scenes(self, project_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM story_scenes WHERE project_id = ? ORDER BY scene_number ASC",
                (project_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_story_scene(self, story_scene_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM story_scenes WHERE id = ?", (story_scene_id,)).fetchone()
        return dict(row) if row else None

    def update_story_scene(self, story_scene_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        allowed = {
            "scene_number",
            "title",
            "location_asset_id",
            "blocking_notes",
            "lighting_state",
            "master_plate_media_id",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_story_scene(story_scene_id)
        updates["updated_at"] = time.time()
        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        params = list(updates.values()) + [story_scene_id]
        with self.connect() as conn:
            conn.execute(f"UPDATE story_scenes SET {set_clause} WHERE id = ?", params)
            conn.commit()
        return self.get_story_scene(story_scene_id)

    def delete_project_story_scenes(self, project_id: str) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE scenes SET story_scene_id = NULL WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM story_scenes WHERE project_id = ?", (project_id,))
            conn.commit()

    def ensure_project_story_scenes(self, project_id: str) -> list[dict[str, Any]]:
        """Idempotently group a project's shots into story_scenes by consecutive shared location asset.

        Preserves any existing story_scenes assignments cleanly; auto-groups legacy flat shots so
        consecutive shots in the same set (e.g., Ballroom 1-3, Courtyard 4-6) form cohesive Scenes.
        """
        shots = self.list_scenes(project_id)
        existing = self.list_story_scenes(project_id)
        if not shots:
            return existing
        existing_ids = {ss["id"] for ss in existing}
        if existing and all(sh.get("story_scene_id") in existing_ids for sh in shots):
            return existing

        assets_by_id = {a["id"]: a for a in self.list_assets(project_id)}

        def _primary_loc_id(sh: dict[str, Any]) -> Optional[str]:
            for aid in sh.get("asset_ids") or []:
                a = assets_by_id.get(aid)
                if a and a.get("kind") == "location":
                    return aid
            return None

        # Rebuild clean scene groups from consecutive runs of identical primary location asset
        self.delete_project_story_scenes(project_id)
        groups: list[tuple[Optional[str], list[dict[str, Any]]]] = []
        for sh in shots:
            loc_id = _primary_loc_id(sh)
            if groups and loc_id is not None and groups[-1][0] == loc_id:
                groups[-1][1].append(sh)
            else:
                groups.append((loc_id, [sh]))

        created_scenes: list[dict[str, Any]] = []
        for s_num, (loc_id, group_shots) in enumerate(groups, start=1):
            loc_asset = assets_by_id.get(loc_id) if loc_id else None
            if loc_asset:
                sc_title = loc_asset["name"]
            else:
                first_title = str(group_shots[0].get("title") or f"Scene {s_num}")
                sc_title = re.sub(r"^\s*(?:Scene|Shot)\s+\d+(?:\.\d+)?\s*[:\-–—]\s*", "", first_title, flags=re.IGNORECASE).strip() or f"Scene {s_num}"
            ss = self.create_story_scene(
                project_id=project_id,
                scene_number=s_num,
                title=sc_title,
                location_asset_id=loc_id,
            )
            created_scenes.append(ss)
            for idx_in_sc, sh in enumerate(group_shots, start=1):
                cur_mode = str(sh.get("continuity_mode") or "auto").strip()
                if cur_mode in ("", "auto"):
                    cur_mode = "establish" if idx_in_sc == 1 else "cut_anchor"
                self.update_scene(
                    sh["id"],
                    story_scene_id=ss["id"],
                    shot_index_in_scene=idx_in_sc,
                    continuity_mode=cur_mode,
                )
        return created_scenes

    # ---------- Failure Rules ----------

    def list_rules(self, project_id: Optional[str] = None, only_enabled: bool = False) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if project_id:
                if only_enabled:
                    rows = conn.execute(
                        """
                        SELECT * FROM failure_rules
                        WHERE (scope = 'global' OR project_id = ?) AND enabled = 1
                        ORDER BY created_at ASC
                        """,
                        (project_id,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT * FROM failure_rules
                        WHERE scope = 'global' OR project_id = ?
                        ORDER BY created_at ASC
                        """,
                        (project_id,),
                    ).fetchall()
            else:
                if only_enabled:
                    rows = conn.execute(
                        "SELECT * FROM failure_rules WHERE enabled = 1 ORDER BY created_at ASC"
                    ).fetchall()
                else:
                    rows = conn.execute("SELECT * FROM failure_rules ORDER BY created_at ASC").fetchall()
        result = []
        for r in rows:
            item = dict(r)
            item["enabled"] = bool(item["enabled"])
            result.append(item)
        return result

    def create_rule(
        self,
        category: str,
        symptom: str,
        rule_instruction: str,
        scope: str = "global",
        project_id: Optional[str] = None,
        enabled: bool = True,
    ) -> dict[str, Any]:
        rid = str(uuid.uuid4())
        now = time.time()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO failure_rules (id, scope, project_id, category, symptom, rule_instruction, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (rid, scope, project_id if scope == "project" else None, category, symptom, rule_instruction, int(enabled), now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM failure_rules WHERE id = ?", (rid,)).fetchone()
        item = dict(row)
        item["enabled"] = bool(item["enabled"])
        return item

    def toggle_rule(self, rule_id: str, enabled: bool) -> Optional[dict[str, Any]]:
        now = time.time()
        with self.connect() as conn:
            conn.execute("UPDATE failure_rules SET enabled = ? WHERE id = ?", (int(enabled), rule_id))
            row = conn.execute("SELECT * FROM failure_rules WHERE id = ?", (rule_id,)).fetchone()
            if row and row["project_id"]:
                conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, row["project_id"]))
            conn.commit()
        if not row:
            return None
        item = dict(row)
        item["enabled"] = bool(item["enabled"])
        return item

    def delete_rule(self, rule_id: str) -> bool:
        now = time.time()
        with self.connect() as conn:
            row = conn.execute("SELECT project_id FROM failure_rules WHERE id = ?", (rule_id,)).fetchone()
            cur = conn.execute("DELETE FROM failure_rules WHERE id = ?", (rule_id,))
            if row and row["project_id"]:
                conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, row["project_id"]))
            conn.commit()
            return cur.rowcount > 0

    # ---------- Jobs ----------

    def _decode_job(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        raw_meta = d.pop("meta_json", "{}") or "{}"
        try:
            parsed = json.loads(raw_meta)
            d["meta"] = parsed if isinstance(parsed, dict) else {}
        except (TypeError, ValueError):
            d["meta"] = {}
        return d

    def create_job(
        self,
        project_id: str,
        job_type: str,
        target_id: Optional[str] = None,
        message: str = "Queued",
        meta: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        jid = str(uuid.uuid4())
        now = time.time()
        meta_json = json.dumps(meta or {})
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (id, project_id, job_type, target_id, status, progress_pct, message, error_public, meta_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (jid, project_id, job_type, target_id, "queued", 0, message, "", meta_json, now, now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
        return self._decode_job(row)  # type: ignore[arg-type]

    def update_job(
        self,
        job_id: str,
        status: Optional[str] = None,
        progress_pct: Optional[int] = None,
        message: Optional[str] = None,
        error_public: Optional[str] = None,
        meta: Optional[dict[str, Any]] = None,
    ) -> Optional[dict[str, Any]]:
        updates: dict[str, Any] = {"updated_at": time.time()}
        if status is not None:
            updates["status"] = status
        if progress_pct is not None:
            updates["progress_pct"] = max(0, min(100, int(progress_pct)))
        if message is not None:
            updates["message"] = message
        if error_public is not None:
            updates["error_public"] = error_public
        if meta is not None:
            updates["meta_json"] = json.dumps(meta)
        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        params = list(updates.values()) + [job_id]
        with self.connect() as conn:
            conn.execute(f"UPDATE jobs SET {set_clause} WHERE id = ?", params)
            conn.commit()
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._decode_job(row) if row else None

    def list_jobs(self, project_id: str, limit: int = 30) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs WHERE project_id = ? ORDER BY created_at DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()
        return [self._decode_job(r) for r in rows]

    def recover_orphaned_jobs(self) -> int:
        """Mark any leftover queued/running jobs and generating scenes from a prior server process as failed so the UI never shows stale spinners."""
        now = time.time()
        with self.connect() as conn:
            cur = conn.execute(
                """
                UPDATE jobs
                SET status = 'failed',
                    progress_pct = 100,
                    message = 'Interrupted by server restart',
                    error_public = 'Server restarted before this task finished — click Generate or Render to retry.',
                    updated_at = ?
                WHERE status IN ('queued', 'running')
                """,
                (now,),
            )
            conn.execute(
                """
                UPDATE scenes
                SET status = CASE WHEN video_media_id IS NOT NULL THEN 'review' ELSE 'failed' END,
                    updated_at = ?
                WHERE status = 'generating'
                """,
                (now,),
            )
            conn.commit()
            return int(cur.rowcount or 0)

    # ---------- Project Backups (Persist Beyond Project Deletion) ----------

    def create_backup_record(
        self,
        backup_id: str,
        project_id: str,
        project_title: str,
        *,
        label: str = "",
        scene_count: int = 0,
        rendered_scene_count: int = 0,
        has_final_video: bool = False,
        byte_size: int = 0,
        storage_backend: str = "local",
        created_at: Optional[float] = None,
    ) -> dict[str, Any]:
        ts = float(created_at) if created_at is not None else time.time()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO project_backups (
                    id, project_id, project_title, label, scene_count, rendered_scene_count,
                    has_final_video, byte_size, storage_backend, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    backup_id,
                    project_id,
                    project_title,
                    label,
                    int(scene_count),
                    int(rendered_scene_count),
                    1 if has_final_video else 0,
                    int(byte_size),
                    storage_backend,
                    ts,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM project_backups WHERE id = ?", (backup_id,)).fetchone()
        return self._decode_backup(row)  # type: ignore[arg-type]

    def get_backup_record(self, backup_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM project_backups WHERE id = ?", (backup_id,)).fetchone()
        return self._decode_backup(row) if row else None

    def list_backup_records(self, project_id: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if project_id:
                rows = conn.execute(
                    "SELECT * FROM project_backups WHERE project_id = ? ORDER BY created_at DESC LIMIT ?",
                    (project_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM project_backups ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._decode_backup(r) for r in rows]

    def delete_backup_record(self, backup_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM project_backups WHERE id = ?", (backup_id,))
            conn.commit()
            return cur.rowcount > 0

    def _decode_backup(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["has_final_video"] = bool(d.get("has_final_video", 0))
        return d


db = Database()
