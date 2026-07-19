from __future__ import annotations

import json
from urllib.parse import quote

import pytest

from fontmatcher.db import connect
from fontmatcher.manifest import import_manifest
from fontmatcher.matcher import match_many
from fontmatcher.schemas import FontRequest
from fontmatcher.torrent import BencodeError, bdecode, import_xz_torrent, torrent_manifest


def _bencode(value):
    if isinstance(value, int):
        return b"i" + str(value).encode() + b"e"
    if isinstance(value, bytes):
        return str(len(value)).encode() + b":" + value
    if isinstance(value, list):
        return b"l" + b"".join(_bencode(item) for item in value) + b"e"
    if isinstance(value, dict):
        return b"d" + b"".join(
            _bencode(key) + _bencode(value[key]) for key in sorted(value)
        ) + b"e"
    raise TypeError(value)


def test_external_manifest_candidate_and_alias(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"assets": [{
        "url": "https://pan.example/fonts/Example%20GBK.ttf",
        "filename": "Example GBK.ttf",
        "names": ["Example GBK"],
        "aliases": ["Example Legacy"],
    }]}), encoding="utf-8")
    db_path = tmp_path / "matcher.db"
    assert import_manifest(manifest, db_path, ("pan.example",)) == 1
    [match] = match_many(db_path, [FontRequest(id="x", name="Example Legacy")])
    assert match.status == "alias"
    assert match.coverage is None
    assert match.warnings == ["外链候选仅根据文件名推断，未扫描字体内部名称；字形覆盖未知"]
    assert match.download_href


def test_manifest_host_allowlist(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        '[{"url":"https://evil.example/font.ttf","filename":"font.ttf"}]',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="not allowed"):
        import_manifest(manifest, tmp_path / "db.sqlite", ("pan.example",))


def test_torrent_import_filters_fonts_and_url_encodes(tmp_path):
    torrent = tmp_path / "fonts.torrent"
    torrent.write_bytes(_bencode({b"info": {
        b"name": "超级字体整合包 XZ".encode(),
        b"files": [
            {b"length": 10, b"path": ["中文".encode(), b"SourceHanSans-Bold 2.001.otf"]},
            {b"length": 20, b"path": [b"docs", b"readme.txt"]},
            {b"length": 30, b"path": [b"legacy", b"Bitmap.FON"]},
        ],
    }}))
    base = "https://pan.example/downloads"
    document = torrent_manifest(str(torrent), base, ("pan.example",))
    assert len(document["assets"]) == 2
    expected = "/".join(quote(part, safe="") for part in [
        "超级字体整合包 XZ", "中文", "SourceHanSans-Bold 2.001.otf"
    ])
    assert document["assets"][0]["url"] == f"{base}/{expected}"
    assert document["assets"][0]["size_bytes"] == 10
    assert document["assets"][0]["aliases"] == ["SourceHanSans-Bold"]

    db_path = tmp_path / "matcher.db"
    assert import_xz_torrent(str(torrent), base, db_path, ("pan.example",)) == 2
    with connect(db_path) as connection:
        assert connection.execute("SELECT count(*) AS n FROM asset").fetchone()["n"] == 2
    [versionless] = match_many(
        db_path, [FontRequest(id="versionless", name="Source Han Sans Bold")]
    )
    assert versionless.status == "alias"
    assert versionless.warnings


def test_torrent_import_requires_allowlist(tmp_path):
    torrent = tmp_path / "fonts.torrent"
    torrent.write_bytes(_bencode({b"info": {b"name": b"font.ttf", b"length": 1}}))
    with pytest.raises(ValueError, match="allowed external host"):
        import_xz_torrent(
            str(torrent), "https://pan.example/downloads", tmp_path / "db", ()
        )


def test_torrent_size_limit_and_malformed_bencode(tmp_path, monkeypatch):
    import fontmatcher.torrent as torrent_module

    oversized = tmp_path / "oversized.torrent"
    oversized.write_bytes(b"x" * 17)
    monkeypatch.setattr(torrent_module, "MAX_TORRENT_BYTES", 16)
    with pytest.raises(ValueError, match="exceeds"):
        torrent_manifest(str(oversized), "https://pan.example/", ("pan.example",))
    with pytest.raises(BencodeError):
        bdecode(b"d4:infod4:name3:fooeeTRAILING")
    with pytest.raises(BencodeError, match="too complex"):
        bdecode(b"l" * 130 + b"e" * 130)


def test_torrent_source_and_redirect_are_allowlisted(monkeypatch):
    import fontmatcher.torrent as torrent_module

    with pytest.raises(ValueError, match="not allowed"):
        torrent_manifest(
            "https://evil.example/fonts.torrent",
            "https://pan.example/files",
            ("pan.example",),
        )

    payload = _bencode({b"info": {b"name": b"font.ttf", b"length": 1}})

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def geturl(self):
            return "https://evil.example/redirected.torrent"

        def read(self, size):
            return payload

    class Opener:
        def open(self, request, timeout):
            return Response()

    monkeypatch.setattr(torrent_module, "build_opener", lambda *handlers: Opener())
    with pytest.raises(ValueError, match="not allowed"):
        torrent_manifest(
            "https://pan.example/fonts.torrent",
            "https://pan.example/files",
            ("pan.example",),
        )
