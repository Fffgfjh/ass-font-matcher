from __future__ import annotations

import sqlite3
from pathlib import Path

from .cmap import decompress_ranges, missing_codepoints
from .db import connect
from .names import normalize_name
from .schemas import FontMatch, FontRequest, MatchCandidate


def _rows(connection: sqlite3.Connection, normalized: str) -> list[sqlite3.Row]:
    return connection.execute(
        """
        SELECT DISTINCT
            ff.id AS face_id, ff.face_index, ff.version, ff.weight, ff.italic, ff.outline,
            a.id AS asset_id, a.original_filename, a.verified, a.download_enabled,
            COALESCE(
                (SELECT fn2.name FROM font_name fn2
                 WHERE fn2.face_id = ff.id
                 ORDER BY CASE fn2.kind
                     WHEN 'full' THEN 0 WHEN 'typographic_family' THEN 1
                     WHEN 'family' THEN 2 ELSE 3 END, fn2.id LIMIT 1),
                a.original_filename
            ) AS display_name,
            CASE WHEN fn.id IS NOT NULL AND a.verified = 1
                 THEN 'exact' ELSE 'alias' END AS source,
            cr.ranges AS cmap_payload
        FROM font_face ff
        JOIN asset a ON a.id = ff.asset_id
        LEFT JOIN font_name fn
          ON fn.face_id = ff.id AND fn.normalized_name = ?
        LEFT JOIN alias al
          ON al.face_id = ff.id AND al.normalized_name = ?
        LEFT JOIN cmap_ranges cr ON cr.face_id = ff.id
        WHERE fn.id IS NOT NULL OR al.id IS NOT NULL
        ORDER BY source DESC, a.verified DESC, ff.id
        """,
        (normalized, normalized),
    ).fetchall()


def _style_distance(row: sqlite3.Row, request: FontRequest) -> tuple[int, int]:
    if isinstance(request.bold, int) and not isinstance(request.bold, bool):
        target_weight = request.bold
    else:
        target_weight = 700 if request.bold is True else 400
    italic_penalty = (
        0
        if request.italic is None or bool(row["italic"]) == request.italic
        else 1000
    )
    return italic_penalty + abs(int(row["weight"]) - target_weight), int(row["face_id"])


def match_one(connection: sqlite3.Connection, request: FontRequest) -> FontMatch:
    normalized = normalize_name(request.name, request.vertical)
    rows = _rows(connection, normalized.value)
    if not rows:
        return FontMatch(
            id=request.id,
            name=request.name,
            normalized_name=normalized.value,
            vertical=normalized.vertical,
            status="missing",
            matched_name=None,
            coverage=None,
            missing_codepoints=[],
            download_href=None,
            warnings=[],
            candidates=[],
        )

    best_distance = min(_style_distance(row, request)[0] for row in rows)
    candidates: list[MatchCandidate] = []
    preferred_count = 0
    for row in sorted(rows, key=lambda item: _style_distance(item, request)):
        ranges = decompress_ranges(row["cmap_payload"]) if row["cmap_payload"] else None
        missing = missing_codepoints(ranges, request.required_codepoints) if ranges is not None else []
        coverage = None
        if ranges is not None:
            coverage = (
                1.0
                if not request.required_codepoints
                else (len(request.required_codepoints) - len(missing))
                / len(request.required_codepoints)
            )
        href = (
            f"/api/v1/assets/{row['asset_id']}/download"
            if bool(row["download_enabled"])
            else None
        )
        candidates.append(
            MatchCandidate(
                asset_id=row["asset_id"],
                face_id=row["face_id"],
                face_index=row["face_index"],
                display_name=row["display_name"],
                filename=row["original_filename"],
                source=row["source"],
                verified=bool(row["verified"]),
                weight=row["weight"],
                italic=bool(row["italic"]),
                outline=row["outline"],
                version=row["version"],
                coverage=coverage,
                missing_codepoints=missing,
                download_href=href,
            )
        )
        if _style_distance(row, request)[0] == best_distance:
            preferred_count += 1

    selected = candidates[0]
    if preferred_count > 1:
        status = "ambiguous"
        top_download = None
    else:
        status = selected.source
        top_download = selected.download_href
    warnings: list[str] = []
    if not selected.verified:
        warnings.append("外链候选仅根据文件名推断，未扫描字体内部名称；字形覆盖未知")
    return FontMatch(
        id=request.id,
        name=request.name,
        normalized_name=normalized.value,
        vertical=normalized.vertical,
        status=status,
        matched_name=selected.display_name,
        coverage=selected.coverage,
        missing_codepoints=selected.missing_codepoints,
        download_href=top_download,
        warnings=warnings,
        candidates=candidates,
    )


def match_many(db_path: Path, requests: list[FontRequest]) -> list[FontMatch]:
    connection = connect(db_path)
    try:
        return [match_one(connection, request) for request in requests]
    finally:
        connection.close()
