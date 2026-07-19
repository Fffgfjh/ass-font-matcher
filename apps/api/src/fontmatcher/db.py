from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA_VERSION = 1

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS asset (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('local', 'external')),
    sha256 TEXT UNIQUE,
    storage_path TEXT,
    external_url TEXT,
    original_filename TEXT NOT NULL,
    media_type TEXT NOT NULL DEFAULT 'application/octet-stream',
    size_bytes INTEGER,
    verified INTEGER NOT NULL DEFAULT 0 CHECK (verified IN (0, 1)),
    download_enabled INTEGER NOT NULL DEFAULT 1 CHECK (download_enabled IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (
        (kind = 'local' AND storage_path IS NOT NULL AND external_url IS NULL) OR
        (kind = 'external' AND storage_path IS NULL AND external_url IS NOT NULL)
    )
);

CREATE TABLE IF NOT EXISTS font_face (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id TEXT NOT NULL REFERENCES asset(id) ON DELETE CASCADE,
    face_index INTEGER NOT NULL DEFAULT 0,
    version TEXT,
    weight INTEGER NOT NULL DEFAULT 400,
    italic INTEGER NOT NULL DEFAULT 0 CHECK (italic IN (0, 1)),
    outline TEXT NOT NULL DEFAULT 'unknown',
    UNIQUE(asset_id, face_index)
);

CREATE TABLE IF NOT EXISTS font_name (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    face_id INTEGER NOT NULL REFERENCES font_face(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'und',
    platform TEXT NOT NULL DEFAULT 'unknown',
    kind TEXT NOT NULL,
    UNIQUE(face_id, name, language, platform, kind)
);

CREATE INDEX IF NOT EXISTS idx_font_name_normalized ON font_name(normalized_name);

CREATE TABLE IF NOT EXISTS alias (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    face_id INTEGER NOT NULL REFERENCES font_face(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'manifest',
    UNIQUE(face_id, normalized_name)
);

CREATE INDEX IF NOT EXISTS idx_alias_normalized ON alias(normalized_name);

CREATE TABLE IF NOT EXISTS cmap_ranges (
    face_id INTEGER PRIMARY KEY REFERENCES font_face(id) ON DELETE CASCADE,
    encoding TEXT NOT NULL DEFAULT 'zlib-cmr1',
    codepoint_count INTEGER NOT NULL DEFAULT 0,
    ranges BLOB NOT NULL
);
"""


def connect(db_path: Path | str) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection


def initialize(db_path: Path | str) -> None:
    with connect(db_path) as connection:
        connection.executescript(SCHEMA_SQL)
        row = connection.execute(
            "SELECT value FROM schema_meta WHERE key = 'schema_version'"
        ).fetchone()
        if row is not None and int(row["value"]) > SCHEMA_VERSION:
            raise RuntimeError("database schema is newer than this application")
        connection.execute(
            "INSERT INTO schema_meta(key, value) VALUES('schema_version', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(SCHEMA_VERSION),),
        )


@contextmanager
def transaction(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    connection = connect(db_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
