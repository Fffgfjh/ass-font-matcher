# Deployment guide

The production shape is intentionally small: Caddy terminates HTTPS, the web
container serves the UI and proxies `/api/` to the private API container, and
the API persists only its catalog in a Docker volume.

## Storage decision

The referenced XZ font collection is about 54 GiB before extraction. Plan for
at least 100–120 GiB of dedicated storage after extraction, indexes, updates,
and working headroom. A dedicated block volume formatted with ext4 or XFS and
mounted read-only into the API is the simplest reliable option. Keep the small
SQLite catalog on a separate writable volume so catalog rebuilds do not touch
the font archive.

The current Oracle target has only about 97 GB free on its root disk, so the
first deployment must not extract the 54 GiB archive there. Run with the empty
`${FONTMATCH_FONTS_PATH:-./fonts}` bind directory and import the external torrent
manifest plus direct links under `pan.acgrip.com`. Add a dedicated data disk
later if local font downloads are required.

Font binaries are data, not project assets: do not commit them, bake them into
images, or publish them with source releases. Confirm redistribution rights
before exposing any local file as a download.

## Start the containers

```sh
cp .env.example .env
docker compose config --quiet
docker compose up --build -d
curl --fail http://127.0.0.1:8455/api/v1/health
```

Compose creates `${FONTMATCH_FONTS_PATH:-./fonts}` as an empty host directory
when it does not exist, so the stack can start in external-manifest-only mode.
The directory is mounted read-only inside the API. The database persists in
`fontmatch-data`; `docker compose down` does not delete it.

The bundled web proxy keeps the browser and API same-origin, so CORS is disabled
by default. If they are deliberately deployed on separate origins, set
`FONTMATCH_CORS_ORIGINS` to a comma-separated list of exact trusted origins;
never use `*` for a private deployment.

To mount a host collection later:

```sh
mkdir -p /srv/ass-font-matcher/fonts
printf 'FONTMATCH_FONTS_PATH=/srv/ass-font-matcher/fonts\n' >> .env
docker compose up -d --build
docker compose exec api fontmatcher scan --root /fonts
```

The mount stays read-only. Do not point it at `/`, a home directory, or a
directory containing credentials.

## Caddy candidate

Port 8455 is bound to `127.0.0.1` only. The candidate snippet in
`deploy/font.766113.xyz.caddy.example` maps `font.766113.xyz` to that loopback
port and includes a commented `basic_auth` block.

On the Oracle host, Caddy imports `/etc/caddy/conf.d/*.caddy`. Review the
snippet and then install it as a new file; do not overwrite the main Caddyfile:

```sh
sudo install -m 0644 deploy/font.766113.xyz.caddy.example \
  /etc/caddy/conf.d/font.766113.xyz.caddy
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo systemctl reload caddy
```

If authentication is wanted, generate a hash on the host with
`caddy hash-password`, remove the comment markers, and substitute the username
and hash. Never place the plaintext password in a file or shell history.

## Upgrade and rollback

Before an upgrade, back up the `fontmatch-data` volume and record the running
image digests. Build the new images, start them on loopback, verify the health
endpoint and one known subtitle, and only then reload Caddy if its configuration
changed. Rollback consists of restoring the previous image digests and catalog
backup; the read-only font data does not need to change.

The Compose security baseline uses a read-only root filesystem, drops all Linux
capabilities, enables `no-new-privileges`, limits CPU and memory, rotates JSON
logs, and gives the API only the two volumes it needs.
