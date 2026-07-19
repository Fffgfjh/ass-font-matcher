from __future__ import annotations

from fontmatcher.db import connect
from fontmatcher.indexer import scan
from fontmatcher.matcher import match_many
from fontmatcher.schemas import FontRequest


def test_dynamic_font_scan_match_coverage_and_dedup(tmp_path, font_factory):
    root = tmp_path / "fonts"
    root.mkdir()
    font_factory(root / "matcher.ttf")
    db_path = tmp_path / "matcher.db"

    result, errors = scan(root, db_path)
    assert errors == []
    assert (result.scanned, result.indexed, result.duplicates) == (1, 1, 0)

    duplicate_result, duplicate_errors = scan(root, db_path)
    assert duplicate_errors == []
    assert duplicate_result.duplicates == 1

    [match] = match_many(db_path, [FontRequest(
        id="style-1",
        name="@Matcher Test GBK Pro Pr6N",
        vertical=False,
        required_codepoints=[0x41, 0x4E00, 0x4E8C],
    )])
    assert match.status == "exact"
    assert match.vertical is True
    assert match.coverage == 2 / 3
    assert match.missing_codepoints == [0x4E8C]
    assert match.download_href is not None


def test_alias_and_ambiguous_matches(tmp_path, font_factory):
    root = tmp_path / "fonts"
    root.mkdir()
    font_factory(root / "one.ttf", family="Shared Family", extra_codepoint=0x42)
    font_factory(root / "two.ttf", family="Shared Family", extra_codepoint=0x43)
    db_path = tmp_path / "matcher.db"
    scan(root, db_path)

    [ambiguous] = match_many(db_path, [FontRequest(id="a", name="Shared Family")])
    assert ambiguous.status == "ambiguous"
    assert len(ambiguous.candidates) == 2
    assert ambiguous.download_href is None

    with connect(db_path) as connection:
        face_id = connection.execute("SELECT id FROM font_face ORDER BY id LIMIT 1").fetchone()["id"]
        connection.execute(
            "INSERT INTO alias(face_id, name, normalized_name, source) VALUES (?, ?, ?, ?)",
            (face_id, "Legacy GBK", "legacygbk", "test"),
        )
    [alias] = match_many(db_path, [FontRequest(id="b", name="Legacy GBK")])
    assert alias.status == "alias"


def test_missing_match(tmp_path):
    from fontmatcher.db import initialize

    db_path = tmp_path / "empty.db"
    initialize(db_path)
    [match] = match_many(db_path, [FontRequest(id="x", name="No Such Font")])
    assert match.status == "missing"
    assert match.candidates == []
