# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Purpose: Non-destructive, one-time production data migration helper.
Features: Safely recovers projects, custom asset library folders, settings,
and local SQLite uploads/audio metadata from prior storage locations
(e.g., DrawMotion-Dev from v1.7.10-v1.7.14 or legacy %APPDATA%/DrawMotion)
without modifying or deleting source files and without overwriting existing
production files.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
from datetime import datetime, timezone

from utils.paths import get_app_data_dir, is_frozen_build

MIGRATION_MARKER_FILENAME = ".legacy_data_migrated_v1"

# Settings keys safely restored from legacy production installs when target
# production settings have no user history yet.
_RESTORABLE_SETTINGS_KEYS = (
    "canvas_size",
    "default_scene_duration",
    "auto_save_enabled",
    "auto_save_interval",
    "default_project_path",
    "default_export_path",
    "default_drawing_style",
    "hand_size",
    "drag_hand_size",
    "export_resolution",
    "export_fps",
    "export_format",
    "ui_theme",
    "language",
    "hand_style",
    "writing_hand_type",
    "writing_hand_style",
    "writing_hand_size",
    "writing_algorithm",
    "ink_effect_type",
    "sfx_volume",
    "audio_output_device",
    "hub_view_mode",
    "hub_sort_by",
    "show_hub_on_startup",
    "writing_hand_dynamics",
)


def _norm_key(path: str) -> str:
    return os.path.normcase(os.path.abspath(os.path.normpath(path)))


def _get_legacy_candidate_dirs(target_dir: str) -> list[str]:
    """Returns existing legacy candidate directories ordered by priority."""
    candidates: list[str] = []

    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        roaming_app = os.environ.get("APPDATA", "")
        user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))

        raw_paths = [
            os.path.join(local_app, "DrawMotion-Dev") if local_app else "",
            os.path.join(user_profile, "AppData", "Local", "DrawMotion-Dev"),
            os.path.join(roaming_app, "DrawMotion") if roaming_app else "",
            os.path.join(user_profile, "AppData", "Roaming", "DrawMotion"),
        ]
    else:
        xdg_data = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
        raw_paths = [
            os.path.join(xdg_data, "drawmotion-dev"),
            os.path.expanduser("~/.drawmotion"),
        ]

    target_norm = _norm_key(target_dir)
    seen: set[str] = {target_norm}

    for candidate in raw_paths:
        if not candidate:
            continue
        abs_cand = os.path.abspath(os.path.normpath(candidate))
        key = _norm_key(abs_cand)
        if key in seen:
            continue
        seen.add(key)
        if os.path.isdir(abs_cand):
            candidates.append(abs_cand)

    return candidates


def _atomic_write_json(filepath: str, payload: dict) -> None:
    tmp_path = f"{filepath}.tmp.{os.getpid()}"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=4)
    os.replace(tmp_path, filepath)


def _rewrite_legacy_path(raw_path: str, legacy_root: str, target_root: str) -> str:
    """Rewrites a path located inside `legacy_root` to its equivalent under `target_root`."""
    if not raw_path or not isinstance(raw_path, str):
        return raw_path
    try:
        abs_raw = os.path.abspath(os.path.normpath(raw_path))
        abs_legacy = os.path.abspath(os.path.normpath(legacy_root))
        rel = os.path.relpath(abs_raw, abs_legacy)
        if rel == ".." or rel.startswith(f"..{os.sep}") or os.path.isabs(rel):
            return raw_path
        return os.path.normpath(os.path.join(target_root, rel))
    except Exception:
        return raw_path


def _copy_missing_tree(
    src_dir: str,
    dst_dir: str,
    stats: dict,
    extensions: tuple[str, ...] | None = None,
) -> None:
    """Recursively copies files from `src_dir` to `dst_dir` without overwriting or deleting."""
    if not os.path.isdir(src_dir):
        return

    try:
        for root, _, filenames in os.walk(src_dir):
            rel_root = os.path.relpath(root, src_dir)
            target_subdir = dst_dir if rel_root == "." else os.path.join(dst_dir, rel_root)

            for fname in filenames:
                if extensions and not fname.lower().endswith(extensions):
                    continue

                src_file = os.path.join(root, fname)
                dst_file = os.path.join(target_subdir, fname)

                if os.path.exists(dst_file):
                    stats["skipped_existing"] += 1
                    continue

                try:
                    os.makedirs(target_subdir, exist_ok=True)
                    shutil.copy2(src_file, dst_file)
                    stats["copied_files"] += 1
                except Exception as exc:
                    stats["warnings"].append(f"copy failed ({src_file}): {exc}")
    except Exception as exc:
        stats["warnings"].append(f"walk failed ({src_dir}): {exc}")


def _read_json_safe(filepath: str) -> dict | None:
    if not os.path.isfile(filepath):
        return None
    try:
        with open(filepath, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _migrate_settings_json(
    src_roots: list[str], target_root: str, stats: dict
) -> None:
    """Merges recent_files (rewritten to target_root) and default preferences if unpopulated."""
    target_settings_path = os.path.join(target_root, "settings.json")
    target_data = _read_json_safe(target_settings_path)
    target_existed = target_data is not None
    if target_data is None:
        target_data = {}

    merged_recents: list[str] = []
    seen_recents: set[str] = set()
    for p in target_data.get("recent_files", []) or []:
        if isinstance(p, str) and p:
            norm = os.path.normpath(p)
            key = _norm_key(norm)
            if key not in seen_recents:
                seen_recents.add(key)
                merged_recents.append(norm)

    changed = False
    should_restore_prefs = not target_existed or not merged_recents
    prefs_restored = False

    for src_root in src_roots:
        src_data = _read_json_safe(os.path.join(src_root, "settings.json"))
        if not src_data:
            continue

        if should_restore_prefs and not prefs_restored:
            for key in _RESTORABLE_SETTINGS_KEYS:
                if key in src_data:
                    val = src_data[key]
                    if key in ("default_project_path", "default_export_path") and isinstance(val, str):
                        val = _rewrite_legacy_path(val, src_root, target_root)
                    if target_data.get(key) != val:
                        target_data[key] = val
                        changed = True
            prefs_restored = True

        for raw_recent in src_data.get("recent_files", []) or []:
            if not isinstance(raw_recent, str) or not raw_recent:
                continue
            rewritten = _rewrite_legacy_path(raw_recent, src_root, target_root)
            chosen = rewritten if os.path.isfile(rewritten) else (
                os.path.normpath(raw_recent) if os.path.isfile(raw_recent) else ""
            )
            if not chosen:
                continue
            key = _norm_key(chosen)
            if key not in seen_recents:
                seen_recents.add(key)
                merged_recents.append(chosen)
                changed = True

    if merged_recents and target_data.get("recent_files") != merged_recents:
        target_data["recent_files"] = merged_recents
        changed = True

    if changed:
        try:
            _atomic_write_json(target_settings_path, target_data)
            stats["settings_migrated"] = True
        except Exception as exc:
            stats["warnings"].append(f"settings write failed: {exc}")


_TABLE_COUNT_QUERIES = {
    "uploads": "SELECT COUNT(*) FROM uploads",
    "scene_audio": "SELECT COUNT(*) FROM scene_audio",
}


def _table_row_count(conn: sqlite3.Connection, table_name: str) -> int:
    query = _TABLE_COUNT_QUERIES.get(table_name)
    if query is None:
        raise ValueError(f"Unsupported SQLite table name: {table_name!r}")

    cur = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
    )
    if cur.fetchone() is None:
        return 0
    return int(conn.execute(query).fetchone()[0])


def _ensure_sqlite_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS uploads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            filepath TEXT NOT NULL,
            upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS scene_audio (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scene_index INTEGER NOT NULL,
            track_type TEXT NOT NULL,
            filepath TEXT NOT NULL,
            start_time REAL DEFAULT 0.0,
            duration REAL DEFAULT 0.0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def _migrate_sqlite_db(src_roots: list[str], target_root: str, stats: dict) -> None:
    """Imports uploads and scene_audio rows only when target SQLite tables are empty."""
    target_db = os.path.join(target_root, "local_db.sqlite")

    try:
        with sqlite3.connect(target_db) as dst_conn:
            _ensure_sqlite_schema(dst_conn)
            target_empty = (
                _table_row_count(dst_conn, "uploads") == 0
                and _table_row_count(dst_conn, "scene_audio") == 0
            )
    except Exception as exc:
        stats["warnings"].append(f"target db inspect failed: {exc}")
        return

    if not target_empty:
        return

    for src_root in src_roots:
        src_db = os.path.join(src_root, "local_db.sqlite")
        if not os.path.isfile(src_db):
            continue

        try:
            with sqlite3.connect(f"file:{src_db}?mode=ro", uri=True) as src_conn:
                uploads_count = _table_row_count(src_conn, "uploads")
                audio_count = _table_row_count(src_conn, "scene_audio")
                if uploads_count == 0 and audio_count == 0:
                    continue

                upload_rows = (
                    src_conn.execute(
                        "SELECT filename, filepath, upload_date FROM uploads"
                    ).fetchall()
                    if uploads_count > 0
                    else []
                )
                audio_rows = (
                    src_conn.execute(
                        "SELECT scene_index, track_type, filepath, start_time, duration, created_at FROM scene_audio"
                    ).fetchall()
                    if audio_count > 0
                    else []
                )

            with sqlite3.connect(target_db) as dst_conn:
                _ensure_sqlite_schema(dst_conn)
                for filename, filepath, upload_date in upload_rows:
                    new_path = _rewrite_legacy_path(filepath, src_root, target_root)
                    dst_conn.execute(
                        "INSERT INTO uploads (filename, filepath, upload_date) VALUES (?, ?, ?)",
                        (filename, new_path, upload_date),
                    )
                for scene_index, track_type, filepath, start_time, duration, created_at in audio_rows:
                    new_path = _rewrite_legacy_path(filepath, src_root, target_root)
                    dst_conn.execute(
                        "INSERT INTO scene_audio (scene_index, track_type, filepath, start_time, duration, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (scene_index, track_type, new_path, start_time, duration, created_at),
                    )
                dst_conn.commit()

            stats["db_rows_migrated"] = len(upload_rows) + len(audio_rows)
            return
        except Exception as exc:
            stats["warnings"].append(f"db migration failed ({src_db}): {exc}")


def migrate_legacy_production_data(
    target_dir: str | None = None,
    candidate_dirs: list[str] | None = None,
    force_is_prod: bool | None = None,
) -> dict:
    """
    Performs a safe, one-time, non-destructive migration of user data from legacy
    storage folders into the active Production data directory.

    Never deletes or modifies source directories, never overwrites existing target
    files, and only runs when executing in Production (frozen) mode.
    """
    stats = {
        "status": "skipped",
        "copied_files": 0,
        "skipped_existing": 0,
        "settings_migrated": False,
        "db_rows_migrated": 0,
        "sources_checked": [],
        "warnings": [],
    }

    is_prod = is_frozen_build() if force_is_prod is None else bool(force_is_prod)
    if not is_prod:
        stats["status"] = "skipped_dev"
        return stats

    try:
        target_root = os.path.abspath(
            os.path.normpath(target_dir if target_dir is not None else get_app_data_dir())
        )
        os.makedirs(target_root, exist_ok=True)
    except Exception as exc:
        stats["status"] = "error"
        stats["warnings"].append(f"target_dir init failed: {exc}")
        return stats

    marker_path = os.path.join(target_root, MIGRATION_MARKER_FILENAME)
    if os.path.exists(marker_path):
        stats["status"] = "already_migrated"
        return stats

    try:
        sources = (
            [
                os.path.abspath(os.path.normpath(p))
                for p in candidate_dirs
                if p and os.path.isdir(p) and _norm_key(p) != _norm_key(target_root)
            ]
            if candidate_dirs is not None
            else _get_legacy_candidate_dirs(target_root)
        )
        stats["sources_checked"] = list(sources)

        for src_root in sources:
            _copy_missing_tree(
                os.path.join(src_root, "Projects"),
                os.path.join(target_root, "Projects"),
                stats,
                extensions=(".wip",),
            )
            for rel_parts in (
                ("assets", "library"),
                ("assets", "svg"),
                ("assets", "uploads"),
                ("uploads",),
            ):
                _copy_missing_tree(
                    os.path.join(src_root, *rel_parts),
                    os.path.join(target_root, *rel_parts),
                    stats,
                )

        if sources:
            _migrate_settings_json(sources, target_root, stats)
            _migrate_sqlite_db(sources, target_root, stats)

        stats["status"] = "completed"
        try:
            _atomic_write_json(
                marker_path,
                {
                    "migrated_at": datetime.now(timezone.utc).isoformat(),
                    "copied_files": stats["copied_files"],
                    "skipped_existing": stats["skipped_existing"],
                    "settings_migrated": stats["settings_migrated"],
                    "db_rows_migrated": stats["db_rows_migrated"],
                    "sources_checked": stats["sources_checked"],
                    "warnings": stats["warnings"],
                },
            )
        except Exception as exc:
            stats["warnings"].append(f"marker write failed: {exc}")
    except Exception as exc:
        stats["status"] = "error"
        stats["warnings"].append(f"migration exception: {exc}")

    return stats
