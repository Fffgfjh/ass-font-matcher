from __future__ import annotations

import hashlib
import mimetypes
from dataclasses import dataclass
from pathlib import Path

from fontTools.ttLib import TTCollection, TTFont

from .cmap import compress_ranges, to_ranges
from .db import initialize, transaction
from .names import filename_candidate, normalize_name


FONT_SUFFIXES = {".ttf", ".otf", ".ttc", ".otc"}
NAME_KINDS = {
    1: "family",
    2: "subfamily",
    3: "unique",
    4: "full",
    6: "postscript",
    16: "typographic_family",
    17: "typographic_subfamily",
    21: "wws_family",
    22: "wws_subfamily",
}
WINDOWS_LANGUAGES = {
    0x0404: "zh-TW",
    0x0804: "zh-CN",
    0x0C04: "zh-HK",
    0x1004: "zh-SG",
    0x0411: "ja-JP",
    0x0409: "en-US",
}


@dataclass(frozen=True, slots=True)
class ScanResult:
    scanned: int = 0
    indexed: int = 0
    duplicates: int = 0
    failed: int = 0


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _language(record: object) -> str:
    platform_id = int(getattr(record, "platformID", -1))
    language_id = int(getattr(record, "langID", 0))
    if platform_id == 3:
        return WINDOWS_LANGUAGES.get(language_id, f"windows-{language_id:04x}")
    if platform_id == 1:
        return f"mac-{language_id:04x}"
    if platform_id == 0:
        return f"unicode-{language_id:04x}"
    return f"platform-{platform_id}-{language_id:04x}"


def _platform(record: object) -> str:
    return {0: "unicode", 1: "macintosh", 3: "windows"}.get(
        int(getattr(record, "platformID", -1)), "unknown"
    )


def _names(font: TTFont, fallback: str) -> list[tuple[str, str, str, str]]:
    found: set[tuple[str, str, str, str]] = set()
    if "name" in font:
        for record in font["name"].names:
            kind = NAME_KINDS.get(record.nameID)
            if kind is None:
                continue
            try:
                value = record.toUnicode().strip().replace("\x00", "")
            except (UnicodeDecodeError, LookupError):
                continue
            if value:
                found.add((value, _language(record), _platform(record), kind))
    if not found:
        found.add((fallback, "und", "filename", "filename"))
    return sorted(found)


def _font_version(font: TTFont) -> str | None:
    if "name" not in font:
        return None
    for record in font["name"].names:
        if record.nameID == 5:
            try:
                return record.toUnicode().strip()
            except (UnicodeDecodeError, LookupError):
                pass
    return None


def _weight(font: TTFont) -> int:
    if "OS/2" in font:
        return int(font["OS/2"].usWeightClass)
    return 400


def _italic(font: TTFont) -> bool:
    if "OS/2" in font and int(font["OS/2"].fsSelection) & 0x01:
        return True
    return bool("head" in font and int(font["head"].macStyle) & 0x02)


def _outline(font: TTFont) -> str:
    if "glyf" in font:
        return "truetype"
    if "CFF2" in font:
        return "cff2"
    if "CFF " in font:
        return "cff"
    return "unknown"


def _open_faces(path: Path) -> tuple[list[TTFont], object | None]:
    if path.suffix.casefold() in {".ttc", ".otc"}:
        collection = TTCollection(path, lazy=True)
        return list(collection.fonts), collection
    font = TTFont(path, lazy=True)
    return [font], None


def index_font(path: Path, root: Path, db_path: Path) -> str:
    path = path.resolve(strict=True)
    root = root.resolve(strict=True)
    try:
        relative = path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"font is outside scan root: {path}") from exc

    digest = _sha256(path)
    asset_id = digest[:32]
    with transaction(db_path) as connection:
        existing = connection.execute(
            "SELECT id FROM asset WHERE sha256 = ?", (digest,)
        ).fetchone()
        if existing is not None:
            return "duplicate"

        faces, collection = _open_faces(path)
        try:
            media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            connection.execute(
                """INSERT INTO asset(
                       id, kind, sha256, storage_path, original_filename,
                       media_type, size_bytes, verified, download_enabled
                   ) VALUES (?, 'local', ?, ?, ?, ?, ?, 1, 1)""",
                (
                    asset_id,
                    digest,
                    relative.as_posix(),
                    path.name,
                    media_type,
                    path.stat().st_size,
                ),
            )
            fallback = filename_candidate(path.name)
            for face_index, font in enumerate(faces):
                cursor = connection.execute(
                    """INSERT INTO font_face(
                           asset_id, face_index, version, weight, italic, outline
                       ) VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        asset_id,
                        face_index,
                        _font_version(font),
                        _weight(font),
                        int(_italic(font)),
                        _outline(font),
                    ),
                )
                face_id = int(cursor.lastrowid)
                for value, language, platform, kind in _names(font, fallback):
                    normalized = normalize_name(value).value
                    if normalized:
                        connection.execute(
                            """INSERT OR IGNORE INTO font_name(
                                   face_id, name, normalized_name, language, platform, kind
                               ) VALUES (?, ?, ?, ?, ?, ?)""",
                            (face_id, value, normalized, language, platform, kind),
                        )
                cmap = font.getBestCmap() or {}
                ranges = to_ranges(cmap.keys())
                connection.execute(
                    """INSERT INTO cmap_ranges(face_id, codepoint_count, ranges)
                       VALUES (?, ?, ?)""",
                    (face_id, len(cmap), compress_ranges(ranges)),
                )
        finally:
            if collection is not None:
                collection.close()
            else:
                for font in faces:
                    font.close()
    return "indexed"


def scan(root: Path, db_path: Path) -> tuple[ScanResult, list[tuple[Path, str]]]:
    root = root.expanduser().resolve(strict=True)
    initialize(db_path)
    paths = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.casefold() in FONT_SUFFIXES
    )
    indexed = duplicates = failed = 0
    errors: list[tuple[Path, str]] = []
    for path in paths:
        try:
            result = index_font(path, root, db_path)
            if result == "duplicate":
                duplicates += 1
            else:
                indexed += 1
        except Exception as exc:  # continue scanning independent font files
            failed += 1
            errors.append((path, f"{type(exc).__name__}: {exc}"))
    return ScanResult(len(paths), indexed, duplicates, failed), errors
