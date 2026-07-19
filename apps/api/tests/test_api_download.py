from __future__ import annotations

import json

from fastapi.testclient import TestClient

from fontmatcher.app import create_app
from fontmatcher.config import Settings
from fontmatcher.db import connect, initialize
from fontmatcher.indexer import scan
from fontmatcher.manifest import import_manifest


def _settings(tmp_path):
    return Settings(
        db_path=tmp_path / "matcher.db",
        asset_root=tmp_path / "fonts",
        external_allowed_hosts=("pan.example",),
    )


def test_health_and_matches_api(tmp_path, font_factory):
    settings = _settings(tmp_path)
    settings.asset_root.mkdir()
    font_factory(settings.asset_root / "matcher.ttf")
    scan(settings.asset_root, settings.db_path)

    with TestClient(create_app(settings)) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "schema_version": 1}

        response = client.post("/api/v1/matches", json={"requests": [{
            "id": "s1",
            "name": "Matcher Test GBK Pro Pr6N",
            "vertical": False,
            "bold": False,
            "italic": None,
            "required_codepoints": [0x41, 0x4E8C],
        }]})
        assert response.status_code == 200
        assert response.json()["schema_version"] == 1
        match = response.json()["matches"][0]
        assert match["status"] == "exact"
        assert match["missing_codepoints"] == [0x4E8C]

        download = client.get(match["download_href"])
        assert download.status_code == 200
        assert download.content == (settings.asset_root / "matcher.ttf").read_bytes()

        numeric_weight = client.post("/api/v1/matches", json={"requests": [{
            "id": "s2", "name": "Matcher Test GBK Pro Pr6N", "bold": 620,
            "italic": None,
        }]})
        assert numeric_weight.status_code == 200


def test_external_redirect_is_database_controlled(tmp_path):
    settings = _settings(tmp_path)
    settings.asset_root.mkdir()
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps([{
        "url": "https://pan.example/files/Test.ttf",
        "filename": "Test.ttf",
    }]), encoding="utf-8")
    import_manifest(manifest, settings.db_path, settings.external_allowed_hosts)
    with connect(settings.db_path) as connection:
        asset_id = connection.execute("SELECT id FROM asset").fetchone()["id"]

    with TestClient(create_app(settings), follow_redirects=False) as client:
        response = client.get(f"/api/v1/assets/{asset_id}/download")
        assert response.status_code == 302
        assert response.headers["location"] == "https://pan.example/files/Test.ttf"
        assert client.get(
            f"/api/v1/assets/{asset_id}/download?url=https://evil.example/x"
        ).headers["location"] == "https://pan.example/files/Test.ttf"


def test_local_download_rejects_traversal_and_unknown_asset(tmp_path):
    settings = _settings(tmp_path)
    settings.asset_root.mkdir()
    outside = tmp_path / "outside.ttf"
    outside.write_bytes(b"secret")
    initialize(settings.db_path)
    with connect(settings.db_path) as connection:
        connection.execute(
            """INSERT INTO asset(
                   id, kind, storage_path, original_filename, verified, download_enabled
               ) VALUES ('escape', 'local', '../outside.ttf', 'outside.ttf', 1, 1)"""
        )

    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/assets/escape/download").status_code == 404
        assert client.get("/api/v1/assets/nope/download").status_code == 404


def test_match_input_limits(tmp_path):
    settings = Settings(
        db_path=tmp_path / "matcher.db",
        asset_root=tmp_path / "fonts",
        max_requests=1,
        max_codepoints_per_request=1,
    )
    with TestClient(create_app(settings)) as client:
        too_many = client.post("/api/v1/matches", json={"requests": [
            {"id": "1", "name": "A"}, {"id": "2", "name": "B"}
        ]})
        assert too_many.status_code == 413
        invalid = client.post("/api/v1/matches", json={"requests": [{
            "id": "1", "name": "A", "required_codepoints": [-1]
        }]})
        assert invalid.status_code == 422

    total_settings = Settings(
        db_path=tmp_path / "total.db",
        asset_root=tmp_path / "total-fonts",
        max_requests=3,
        max_codepoints_per_request=2,
        max_total_codepoints=2,
    )
    with TestClient(create_app(total_settings)) as client:
        total = client.post("/api/v1/matches", json={"requests": [
            {"id": "1", "name": "A", "required_codepoints": [1, 2]},
            {"id": "2", "name": "B", "required_codepoints": [3]},
        ]})
        assert total.status_code == 413
        assert total.json()["detail"] == "too many total required codepoints"


def test_cors_is_opt_in_and_origin_scoped(tmp_path):
    settings = Settings(
        db_path=tmp_path / "cors.db",
        asset_root=tmp_path / "fonts",
        cors_origins=("https://web.example",),
    )
    with TestClient(create_app(settings)) as client:
        allowed = client.options(
            "/api/v1/matches",
            headers={
                "Origin": "https://web.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert allowed.status_code == 200
        assert allowed.headers["access-control-allow-origin"] == "https://web.example"

        denied = client.options(
            "/api/v1/matches",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert "access-control-allow-origin" not in denied.headers
