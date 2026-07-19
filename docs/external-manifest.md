# External font manifest

External records let the service match a subtitle against font metadata while
returning a link hosted elsewhere. The service does not mirror the font body.
For the first private deployment, records may point to direct downloads under
`https://pan.acgrip.com/` and to the torrent-backed collection metadata.

Only HTTP(S) URLs whose hosts are listed in
`FONTMATCH_EXTERNAL_HOST_ALLOWLIST` are accepted; use HTTPS in production. The
default is exactly `pan.acgrip.com`. Keep server-side redirects subject to the
same check, and never add loopback, private-network, or link-local destinations.

The manifest is either a JSON array or an object containing an `assets` array.
Each record needs a URL and should provide the real font names whenever known:

```json
{
  "assets": [
    {
      "url": "https://pan.acgrip.com/path/to/font.otf",
      "filename": "font.otf",
      "names": ["Example Font", "示例字体"],
      "aliases": ["ExampleFont"],
      "face_index": 0,
      "weight": 400,
      "italic": false,
      "download_enabled": true
    }
  ]
}
```

Optional fields include `media_type`, `size_bytes`, `version`, `outline`,
`language`, and a `codepoints` integer array. Importing updates catalog metadata
only; it does not download fonts:

```sh
docker compose cp ./external-manifest.json api:/tmp/external-manifest.json
docker compose exec api fontmatcher import-manifest \
  --manifest /tmp/external-manifest.json --allow-host pan.acgrip.com
```

The XZ collection can instead be indexed from torrent metadata without
downloading its 54 GiB payload. `--base-url` must resolve each torrent path to
an allowed download host:

```sh
docker compose cp ./font-pack.torrent api:/tmp/font-pack.torrent
docker compose exec api fontmatcher import-xz-torrent \
  --torrent /tmp/font-pack.torrent \
  --base-url https://pan.acgrip.com/ \
  --allow-host pan.acgrip.com
```

The running HTTP API schema is available at `/api/docs` and
`/api/openapi.json`.

Operationally, keep the production manifest outside Git and back it up with the
catalog. Do not put cookies, access tokens, expiring signed URLs, or private
tracker credentials in a manifest.
