from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .manifest import import_document, validate_external_url


FONT_SUFFIXES = {".ttf", ".otf", ".ttc", ".otc", ".fon"}
MAX_TORRENT_BYTES = 32 * 1024 * 1024
_VERSION_SUFFIX = re.compile(
    r"(?:\s+\(?\s*(?:v(?:er(?:sion)?)?\.?\s*)?\d+(?:\.\d+){1,3}\s*\)?)$",
    re.IGNORECASE,
)


class BencodeError(ValueError):
    pass


def bdecode(payload: bytes) -> object:
    index = 0
    nodes = 0

    def parse(depth: int = 0) -> object:
        nonlocal index, nodes
        nodes += 1
        if depth > 128 or nodes > 500_000:
            raise BencodeError("bencode structure is too complex")
        if index >= len(payload):
            raise BencodeError("unexpected end of bencode data")
        marker = payload[index : index + 1]
        if marker == b"i":
            index += 1
            end = payload.find(b"e", index)
            if end < 0:
                raise BencodeError("unterminated integer")
            raw = payload[index:end]
            index = end + 1
            try:
                return int(raw)
            except ValueError as exc:
                raise BencodeError("invalid integer") from exc
        if marker == b"l":
            index += 1
            values = []
            while index < len(payload) and payload[index : index + 1] != b"e":
                values.append(parse(depth + 1))
            if index >= len(payload):
                raise BencodeError("unterminated list")
            index += 1
            return values
        if marker == b"d":
            index += 1
            result: dict[bytes, object] = {}
            while index < len(payload) and payload[index : index + 1] != b"e":
                key = parse(depth + 1)
                if not isinstance(key, bytes):
                    raise BencodeError("dictionary key is not bytes")
                result[key] = parse(depth + 1)
            if index >= len(payload):
                raise BencodeError("unterminated dictionary")
            index += 1
            return result
        colon = payload.find(b":", index)
        if colon < 0:
            raise BencodeError("invalid byte string")
        try:
            length = int(payload[index:colon])
        except ValueError as exc:
            raise BencodeError("invalid byte string length") from exc
        index = colon + 1
        end = index + length
        if length < 0 or end > len(payload):
            raise BencodeError("truncated byte string")
        value = payload[index:end]
        index = end
        return value

    result = parse()
    if index != len(payload):
        raise BencodeError("trailing bencode data")
    return result


def _text(value: object) -> str:
    if not isinstance(value, bytes):
        raise BencodeError("torrent path component is not bytes")
    for encoding in ("utf-8", "gb18030", "big5"):
        try:
            return value.decode(encoding)
        except UnicodeDecodeError:
            continue
    return value.decode("utf-8", errors="replace")


class _AllowlistedRedirectHandler(HTTPRedirectHandler):
    def __init__(self, allowed_hosts: tuple[str, ...]) -> None:
        super().__init__()
        self.allowed_hosts = allowed_hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        validate_external_url(newurl, self.allowed_hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _load(source: str, allowed_hosts: tuple[str, ...]) -> bytes:
    parsed = urlsplit(source)
    if parsed.scheme in {"http", "https"}:
        validate_external_url(source, allowed_hosts)
        request = Request(source, headers={"User-Agent": "ass-font-matcher/0.1"})
        opener = build_opener(_AllowlistedRedirectHandler(allowed_hosts))
        with opener.open(request, timeout=20) as response:
            validate_external_url(response.geturl(), allowed_hosts)
            payload = response.read(MAX_TORRENT_BYTES + 1)
    else:
        payload = Path(source).read_bytes()
    if len(payload) > MAX_TORRENT_BYTES:
        raise ValueError("torrent metadata exceeds 32 MiB")
    return payload


def filename_aliases(filename: str) -> list[str]:
    """Return conservative filename-derived aliases without dropping font semantics."""

    stem = Path(filename).stem.strip()
    aliases: list[str] = []
    repeated_extension = Path(stem).suffix.casefold()
    if repeated_extension in FONT_SUFFIXES:
        stripped = Path(stem).stem.strip()
        if stripped and stripped != stem:
            aliases.append(stripped)
    for candidate in (stem, *aliases):
        versionless = _VERSION_SUFFIX.sub("", candidate).strip()
        if versionless and versionless != candidate and versionless not in aliases:
            aliases.append(versionless)
    return aliases


def torrent_manifest(source: str, base_url: str, allowed_hosts: tuple[str, ...]) -> dict[str, Any]:
    validate_external_url(base_url, allowed_hosts)
    document = bdecode(_load(source, allowed_hosts))
    if not isinstance(document, dict) or not isinstance(document.get(b"info"), dict):
        raise BencodeError("torrent is missing info dictionary")
    info: dict[bytes, object] = document[b"info"]  # type: ignore[assignment]
    root_name = _text(info.get(b"name.utf-8", info.get(b"name", b""))).strip()
    raw_files = info.get(b"files")
    paths: list[tuple[list[str], int | None]] = []
    if isinstance(raw_files, list):
        for raw_file in raw_files:
            if not isinstance(raw_file, dict):
                continue
            raw_path = raw_file.get(b"path.utf-8", raw_file.get(b"path"))
            if isinstance(raw_path, list):
                raw_length = raw_file.get(b"length")
                paths.append((
                    [_text(part) for part in raw_path],
                    raw_length if isinstance(raw_length, int) and raw_length >= 0 else None,
                ))
    elif root_name:
        raw_length = info.get(b"length")
        paths.append(([], raw_length if isinstance(raw_length, int) and raw_length >= 0 else None))

    entries: list[dict[str, Any]] = []
    for relative_parts, size_bytes in paths:
        parts = ([root_name] if raw_files is not None and root_name else []) + relative_parts
        if not parts:
            continue
        filename = parts[-1]
        if Path(filename).suffix.casefold() not in FONT_SUFFIXES:
            continue
        encoded_path = "/".join(quote(part, safe="") for part in parts)
        url = base_url.rstrip("/") + "/" + encoded_path
        validate_external_url(url, allowed_hosts)
        entries.append({
            "url": url,
            "filename": filename,
            "names": [Path(filename).stem],
            "aliases": filename_aliases(filename),
            "size_bytes": size_bytes,
            "download_enabled": True,
        })
    return {"assets": entries}


def import_xz_torrent(
    source: str,
    base_url: str,
    db_path: Path,
    allowed_hosts: tuple[str, ...],
) -> int:
    if not allowed_hosts:
        raise ValueError("at least one allowed external host is required")
    document = torrent_manifest(source, base_url, allowed_hosts)
    return import_document(document, db_path, allowed_hosts)
