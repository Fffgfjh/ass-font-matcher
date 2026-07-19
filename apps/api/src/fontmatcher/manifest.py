from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .cmap import compress_ranges, to_ranges
from .db import initialize, transaction
from .names import filename_candidate, normalize_name


def validate_external_url(value: object, allowed_hosts: tuple[str, ...] = ()) -> str:
    if not isinstance(value, str):
        raise ValueError("manifest asset url must be a string")
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("manifest asset url must be an absolute HTTP(S) URL")
    if parsed.username or parsed.password:
        raise ValueError("manifest asset url must not contain credentials")
    if allowed_hosts and (parsed.hostname or "").casefold() not in allowed_hosts:
        raise ValueError(f"manifest asset host is not allowed: {parsed.hostname}")
    return value


def _string_list(value: object, field: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    raise ValueError(f"manifest {field} must be a string or list of strings")


def _entries(document: object) -> list[dict[str, Any]]:
    value = document.get("assets") if isinstance(document, dict) else document
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError("manifest must be a list or an object with an assets list")
    return value


def import_document(
    document: object,
    db_path: Path,
    allowed_hosts: tuple[str, ...] = (),
) -> int:
    entries = _entries(document)
    initialize(db_path)
    imported = 0
    with transaction(db_path) as connection:
        for entry in entries:
            url = validate_external_url(entry.get("url"), allowed_hosts)
            filename = entry.get("filename")
            if not isinstance(filename, str) or not filename.strip():
                filename = Path(urlsplit(url).path).name or "font-download"
            asset_id = "ext-" + hashlib.sha256(
                f"{url}\0{filename}".encode("utf-8")
            ).hexdigest()[:28]
            connection.execute(
                """INSERT INTO asset(
                       id, kind, external_url, original_filename, media_type,
                       size_bytes, verified, download_enabled
                   ) VALUES (?, 'external', ?, ?, ?, ?, 0, ?)
                   ON CONFLICT(id) DO UPDATE SET
                       external_url = excluded.external_url,
                       original_filename = excluded.original_filename,
                       media_type = excluded.media_type,
                       size_bytes = excluded.size_bytes,
                       verified = 0,
                       download_enabled = excluded.download_enabled""",
                (
                    asset_id,
                    url,
                    filename,
                    str(entry.get("media_type") or "application/octet-stream"),
                    entry.get("size_bytes") if isinstance(entry.get("size_bytes"), int) else None,
                    int(bool(entry.get("download_enabled", True))),
                ),
            )
            connection.execute("DELETE FROM font_face WHERE asset_id = ?", (asset_id,))
            face_index = int(entry.get("face_index", 0))
            cursor = connection.execute(
                """INSERT INTO font_face(
                       asset_id, face_index, version, weight, italic, outline
                   ) VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    asset_id,
                    face_index,
                    str(entry["version"]) if entry.get("version") is not None else None,
                    int(entry.get("weight", 400)),
                    int(bool(entry.get("italic", False))),
                    str(entry.get("outline", "unknown")),
                ),
            )
            face_id = int(cursor.lastrowid)
            names = _string_list(entry.get("names"), "names")
            if not names:
                names = [filename_candidate(filename)]
            for name in names:
                normalized = normalize_name(name).value
                if normalized:
                    connection.execute(
                        """INSERT OR IGNORE INTO font_name(
                               face_id, name, normalized_name, language, platform, kind
                           ) VALUES (?, ?, ?, ?, 'manifest', 'filename_candidate')""",
                        (face_id, name, normalized, str(entry.get("language", "und"))),
                    )
            for alias in _string_list(entry.get("aliases"), "aliases"):
                normalized = normalize_name(alias).value
                if normalized:
                    connection.execute(
                        """INSERT OR IGNORE INTO alias(face_id, name, normalized_name, source)
                           VALUES (?, ?, ?, 'manifest')""",
                        (face_id, alias, normalized),
                    )
            codepoints = entry.get("codepoints")
            if isinstance(codepoints, list) and all(isinstance(cp, int) for cp in codepoints):
                unique = set(codepoints)
                connection.execute(
                    "INSERT INTO cmap_ranges(face_id, codepoint_count, ranges) VALUES (?, ?, ?)",
                    (face_id, len(unique), compress_ranges(to_ranges(unique))),
                )
            imported += 1
    return imported


def import_manifest(
    manifest_path: Path,
    db_path: Path,
    allowed_hosts: tuple[str, ...] = (),
) -> int:
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    return import_document(document, db_path, allowed_hosts)
