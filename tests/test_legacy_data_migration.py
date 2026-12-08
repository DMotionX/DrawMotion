"""Tests for non-destructive legacy Production data migration (core/migration.py)."""

import json
import os
import sqlite3

from core.migration import (
    MIGRATION_MARKER_FILENAME,
    _table_row_count,
    migrate_legacy_production_data,
)


def _create_sample_sqlite(db_path: str, upload_path: str, audio_path: str) -> None:
    with sqlite3.connect(db_path) as conn:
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
        conn.execute(
            "INSERT INTO uploads (filename, filepath) VALUES (?, ?)",
            ("pic.png", upload_path),
        )
        conn.execute(
            "INSERT INTO scene_audio (scene_index, track_type, filepath, start_time, duration) VALUES (?, ?, ?, ?, ?)",
            (0, "voice", audio_path, 0.0, 2.5),
        )
        conn.commit()


def test_migration_skips_in_dev_mode(tmp_path):
    legacy = tmp_path / "DrawMotion-Dev"
    prod = tmp_path / "DrawMotion"
    (legacy / "Projects").mkdir(parents=True)
    (legacy / "Projects" / "task1.wip").write_bytes(b"zip-bytes")

    result = migrate_legacy_production_data(
        target_dir=str(prod),
        candidate_dirs=[str(legacy)],
        force_is_prod=False,
    )

    assert result["status"] == "skipped_dev"
    assert result["copied_files"] == 0
    assert not (prod / "Projects" / "task1.wip").exists()
    assert not (prod / MIGRATION_MARKER_FILENAME).exists()


def test_migration_copies_missing_without_overwriting_or_deleting_source(tmp_path):
    legacy = tmp_path / "DrawMotion-Dev"
    prod = tmp_path / "DrawMotion"
    (legacy / "Projects").mkdir(parents=True)
    (legacy / "assets" / "library" / "task2").mkdir(parents=True)
    (legacy / "assets" / "library" / "task3").mkdir(parents=True)
    (prod / "Projects").mkdir(parents=True)

    # Legacy files
    legacy_t1 = legacy / "Projects" / "task1.wip"
    legacy_promo = legacy / "Projects" / "promo.wip"
    legacy_t1.write_bytes(b"legacy-task1")
    legacy_promo.write_bytes(b"legacy-promo-old")
    # Non-.wip file in Projects should not be copied
    (legacy / "Projects" / "notes.tmp").write_text("ignore", encoding="utf-8")

    (legacy / "assets" / "library" / "task2" / "arduino.png").write_bytes(b"png2")
    (legacy / "assets" / "library" / "task3" / "diagram.png").write_bytes(b"png3")

    # Existing newer project & default v1.8.1 settings already in prod
    prod_promo = prod / "Projects" / "promo.wip"
    prod_promo.write_bytes(b"prod-v181-newer")
    (prod / "settings.json").write_text(
        json.dumps({"last_run_version": "1.8.1", "sfx_volume": 40}),
        encoding="utf-8",
    )

    # Legacy rich settings pointing recent_files to legacy_dir
    (legacy / "settings.json").write_text(
        json.dumps(
            {
                "last_run_version": "1.7.14",
                "hand_size": 2.1,
                "sfx_volume": 50,
                "writing_hand_dynamics": True,
                "recent_files": [str(legacy_t1), str(legacy_promo)],
            }
        ),
        encoding="utf-8",
    )

    result = migrate_legacy_production_data(
        target_dir=str(prod),
        candidate_dirs=[str(legacy)],
        force_is_prod=True,
    )

    assert result["status"] == "completed"
    assert result["copied_files"] == 3  # task1.wip + 2 library pngs
    assert result["skipped_existing"] == 1  # promo.wip preserved
    assert result["settings_migrated"] is True

    # 1. Existing prod file NOT overwritten
    assert prod_promo.read_bytes() == b"prod-v181-newer"
    # 2. Missing project and library folders recovered
    assert (prod / "Projects" / "task1.wip").read_bytes() == b"legacy-task1"
    assert (prod / "assets" / "library" / "task2" / "arduino.png").read_bytes() == b"png2"
    assert (prod / "assets" / "library" / "task3" / "diagram.png").read_bytes() == b"png3"
    assert not (prod / "Projects" / "notes.tmp").exists()
    # 3. Legacy source untouched (non-destructive)
    assert legacy_t1.read_bytes() == b"legacy-task1"
    assert legacy_promo.read_bytes() == b"legacy-promo-old"
    # 4. Settings merged & recent_files paths rewritten to prod
    prod_settings = json.loads((prod / "settings.json").read_text(encoding="utf-8"))
    assert prod_settings["last_run_version"] == "1.8.1"
    assert prod_settings["hand_size"] == 2.1
    assert prod_settings["writing_hand_dynamics"] is True
    assert os.path.normpath(str(prod / "Projects" / "task1.wip")) in prod_settings["recent_files"]
    assert os.path.normpath(str(prod / "Projects" / "promo.wip")) in prod_settings["recent_files"]

    # 5. Marker prevents re-running on next startup
    assert (prod / MIGRATION_MARKER_FILENAME).is_file()
    second = migrate_legacy_production_data(
        target_dir=str(prod),
        candidate_dirs=[str(legacy)],
        force_is_prod=True,
    )
    assert second["status"] == "already_migrated"
    assert second["copied_files"] == 0


def test_migration_imports_sqlite_rows_only_when_prod_db_empty(tmp_path):
    legacy = tmp_path / "DrawMotion-Dev"
    prod = tmp_path / "DrawMotion"
    (legacy / "assets" / "uploads").mkdir(parents=True)
    prod.mkdir(parents=True)

    legacy_img = legacy / "assets" / "uploads" / "pic.png"
    legacy_audio = legacy / "temp_records" / "voice.wav"
    legacy_img.write_bytes(b"img")

    _create_sample_sqlite(
        str(legacy / "local_db.sqlite"),
        str(legacy_img),
        str(legacy_audio),
    )

    # Simulate v1.8.1 having created an empty SQLite schema on first launch
    with sqlite3.connect(str(prod / "local_db.sqlite")) as conn:
        conn.execute(
            "CREATE TABLE uploads (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT NOT NULL, filepath TEXT NOT NULL, upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.execute(
            "CREATE TABLE scene_audio (id INTEGER PRIMARY KEY AUTOINCREMENT, scene_index INTEGER NOT NULL, track_type TEXT NOT NULL, filepath TEXT NOT NULL, start_time REAL DEFAULT 0.0, duration REAL DEFAULT 0.0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.commit()

    result = migrate_legacy_production_data(
        target_dir=str(prod),
        candidate_dirs=[str(legacy)],
        force_is_prod=True,
    )

    assert result["status"] == "completed"
    assert result["db_rows_migrated"] == 2

    with sqlite3.connect(str(prod / "local_db.sqlite")) as conn:
        up = conn.execute("SELECT filepath FROM uploads").fetchone()[0]
        au = conn.execute("SELECT filepath FROM scene_audio").fetchone()[0]
    assert up == os.path.normpath(str(prod / "assets" / "uploads" / "pic.png"))
    assert au == os.path.normpath(str(prod / "temp_records" / "voice.wav"))


def test_migration_fail_safe_on_corrupted_legacy_files(tmp_path):
    legacy = tmp_path / "DrawMotion-Dev"
    prod = tmp_path / "DrawMotion"
    legacy.mkdir(parents=True)
    prod.mkdir(parents=True)

    (legacy / "settings.json").write_text("{broken-json", encoding="utf-8")
    (legacy / "local_db.sqlite").write_bytes(b"not-a-sqlite-db")

    result = migrate_legacy_production_data(
        target_dir=str(prod),
        candidate_dirs=[str(legacy)],
        force_is_prod=True,
    )

    assert result["status"] == "completed"
    assert (prod / MIGRATION_MARKER_FILENAME).is_file()


def test_table_row_count_rejects_unlisted_tables():
    import pytest

    with sqlite3.connect(":memory:") as conn:
        assert _table_row_count(conn, "uploads") == 0
        assert _table_row_count(conn, "scene_audio") == 0
        with pytest.raises(ValueError, match="Unsupported SQLite table name"):
            _table_row_count(conn, "sqlite_master; DROP TABLE uploads")
