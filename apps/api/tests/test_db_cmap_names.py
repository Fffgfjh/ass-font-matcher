from __future__ import annotations

from fontmatcher.cmap import compress_ranges, decompress_ranges, missing_codepoints, to_ranges
from fontmatcher.db import connect, initialize
from fontmatcher.names import normalize_name


def test_schema_contains_required_tables(tmp_path):
    db_path = tmp_path / "matcher.db"
    initialize(db_path)
    with connect(db_path) as connection:
        tables = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        version = connection.execute(
            "SELECT value FROM schema_meta WHERE key='schema_version'"
        ).fetchone()["value"]
    assert {"asset", "font_face", "font_name", "alias", "cmap_ranges"} <= tables
    assert version == "1"


def test_cmap_ranges_roundtrip_and_missing():
    ranges = to_ranges([1, 2, 3, 9, 10, 100])
    assert ranges == [(1, 3), (9, 10), (100, 100)]
    assert decompress_ranges(compress_ranges(ranges)) == ranges
    assert missing_codepoints(ranges, [1, 4, 10, 99, 100]) == [4, 99]


def test_normalization_preserves_semantic_tokens_and_vertical():
    normalized = normalize_name(" @Ｍａｔｃｈｅｒ GBK-BIG5 Pro Pr6N ")
    assert normalized.vertical is True
    assert normalized.value == "matchergbkbig5propr6n"
    assert normalize_name("Font Pro").value != normalize_name("Font").value
