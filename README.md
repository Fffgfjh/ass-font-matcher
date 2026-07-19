# ASS Font Matcher

ASS Font Matcher is a small self-hosted web application that reads ASS/SSA
subtitles, identifies every referenced font, checks a curated catalog, reports
missing glyphs, and returns an approved download link when a match is available.

The browser parses subtitle text locally. The API receives only normalized font
requests and required Unicode code points; it does not need the original
subtitle body.

> This repository contains application code only. It does not include fonts,
> subtitle archives, torrent payloads, or a production external manifest.

## Architecture

```mermaid
flowchart LR
    A["Browser: ASS/SSA parser"] -->|"font names + code points"| B["FastAPI match API"]
    C["Read-only local font directory"] --> D["fontTools indexer"]
    E["Curated external manifest"] --> F["Metadata importer"]
    D --> G["SQLite catalog"]
    F --> G
    G --> B
    B -->|"match, coverage, approved link"| A
    H["nginx on :8080"] -->|"/api/"| B
```

- `apps/web`: React/Vite UI and deterministic ASS/SSA parser. The production
  image uses unprivileged nginx on port 8080 and proxies `/api/` to the API.
- `apps/api`: FastAPI, SQLite, `fontTools`, local scanning, external-manifest
  import, torrent-metadata import, matching, glyph coverage, and downloads.
- `compose.yml`: loopback-only production candidate with read-only roots,
  dropped capabilities, resource limits, health checks, and persistent catalog.

## Quick start

Requirements: Docker Engine with Compose v2.

```sh
cp .env.example .env
docker compose config --quiet
docker compose up --build -d
curl --fail http://127.0.0.1:8455/api/v1/health
```

Open `http://127.0.0.1:8455`. The default host font directory is `./fonts`;
Compose creates it when absent and mounts it read-only. An empty directory is a
supported first-run configuration for an external-manifest-only catalog.

The web container itself listens on 8080. The host mapping defaults to
`127.0.0.1:8455` so a local HTTPS reverse proxy can be the only public entry.

## Index fonts

Put font files under the host path configured as `FONTMATCH_FONTS_PATH`. TTF,
OTF, TTC, and OTC collections are indexed without installing them into the
container or host operating system.

```sh
docker compose exec api fontmatcher scan --root /fonts
```

The catalog stores names, aliases, face index, weight/style information, glyph
coverage, and the path relative to the read-only font root. Re-running a scan
updates the catalog; it does not modify font files.

## Import external links

A curated JSON manifest can point matches at an approved external download
without storing its font body on this server:

```sh
docker compose cp ./external-manifest.json api:/tmp/external-manifest.json
docker compose exec api fontmatcher import-manifest \
  --manifest /tmp/external-manifest.json --allow-host pan.acgrip.com
```

The XZ collection can also be indexed from torrent metadata without downloading
the roughly 54 GiB payload:

```sh
docker compose cp ./catalog.torrent api:/tmp/catalog.torrent
docker compose exec api fontmatcher import-xz-torrent \
  --torrent /tmp/catalog.torrent \
  --base-url https://pan.acgrip.com/ \
  --allow-host pan.acgrip.com
```

The allowlist is enforced during import and again before an external redirect.
The default permits only `pan.acgrip.com`. See
[`docs/external-manifest.md`](docs/external-manifest.md) for the schema and
operational rules.

The default UI and API are same-origin. When intentionally hosting them on
different origins, configure the API with an exact `FONTMATCH_CORS_ORIGINS`
allowlist before using the UI's custom service address setting.

## HTTP API

Interactive OpenAPI documentation is available at `/api/docs`; the document is
served at `/api/openapi.json`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | Health and catalog schema version |
| `POST` | `/api/v1/matches` | Match font requests and check required glyphs |
| `GET` | `/api/v1/assets/{asset_id}/download` | Serve an allowed local file or redirect to an allowed external link |

Example match request:

```json
{
  "schema_version": 1,
  "requests": [
    {
      "id": "style:Default",
      "name": "Source Han Sans SC",
      "vertical": false,
      "bold": 700,
      "italic": false,
      "required_codepoints": [20320, 22909]
    }
  ]
}
```

The response distinguishes `exact`, `alias`, `ambiguous`, and `missing`
results. A fuzzy guess is never promoted to a confirmed match. Candidates may
include coverage, missing code points, version, face index, and a download path.

## Storage sizing

The referenced XZ baseline is about 54 GiB before extraction. A local deployment
should reserve at least 100–120 GiB on a dedicated block volume for extracted
fonts, catalog growth, replacements, and safe operating headroom. Mount that
volume at `/fonts` read-only and keep the SQLite database on the separate
`fontmatch-data` volume.

If that capacity is not available, use external metadata and direct links first.
Object storage is useful for an authorized download archive, but the current
scanner expects a local filesystem, so an attached ext4/XFS volume is the most
predictable local-font option. More detail is in
[`docs/deployment.md`](docs/deployment.md).

## Privacy and security

- Subtitle parsing happens in the browser; the API receives font usage data,
  not complete subtitle dialogue.
- The font directory is read-only and container root filesystems are read-only.
- External hosts are deny-by-default. Do not add arbitrary user-supplied hosts.
- SQLite data and production manifests may reveal a private catalog; back them
  up securely and do not commit them.
- Put authentication in Caddy or another maintained reverse proxy for a private
  deployment. A commented candidate is provided under `deploy/`.

This software cannot grant redistribution rights for a font or subtitle. Verify
the provenance and license of every record you make downloadable.

## Prior art and roadmap

ListAssFonts is an important behavioral reference for the workflow: list fonts
used by ASS/SSA, show whether they are available, and export or locate matching
files. This project does not include, decompile, or reuse ListAssFonts source
code.

A later Windows helper can consume the same match response, download selected
fonts after explicit confirmation, load them for the current user/process with
Windows font APIs, start the chosen player, and reliably unload them on exit.
That helper should be a separate opt-in executable with signed releases,
checksum verification, a visible session list, and no background installation.

## Development

```sh
make install
make test
make compose-check
```

See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`SECURITY.md`](SECURITY.md).
The source code is licensed under the [MIT License](LICENSE); font and subtitle
data remain under their respective licenses.
