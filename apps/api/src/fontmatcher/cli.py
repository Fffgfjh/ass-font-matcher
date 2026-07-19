from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import Settings
from .indexer import scan
from .manifest import import_manifest
from .torrent import import_xz_torrent


def _parser() -> argparse.ArgumentParser:
    defaults = Settings.from_env()
    parser = argparse.ArgumentParser(prog="fontmatcher")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser("scan", help="index local font files")
    scan_parser.add_argument("--root", type=Path, required=True)
    scan_parser.add_argument("--db", type=Path, default=defaults.db_path)

    manifest_parser = subparsers.add_parser(
        "import-manifest", help="import curated external download candidates"
    )
    manifest_parser.add_argument("--manifest", type=Path, required=True)
    manifest_parser.add_argument("--db", type=Path, default=defaults.db_path)
    manifest_parser.add_argument(
        "--allow-host", action="append", default=list(defaults.external_allowed_hosts)
    )

    torrent_parser = subparsers.add_parser(
        "import-xz-torrent",
        help="import font filename candidates from torrent metadata without downloading fonts",
    )
    torrent_parser.add_argument("--torrent", required=True, help="local path or HTTP(S) URL")
    torrent_parser.add_argument("--base-url", required=True)
    torrent_parser.add_argument("--db", type=Path, default=defaults.db_path)
    torrent_parser.add_argument(
        "--allow-host", action="append", default=list(defaults.external_allowed_hosts),
        help="approved external download hostname (repeatable)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "scan":
        result, errors = scan(args.root, args.db)
        print(json.dumps({
            "scanned": result.scanned,
            "indexed": result.indexed,
            "duplicates": result.duplicates,
            "failed": result.failed,
            "errors": [{"path": str(path), "error": error} for path, error in errors],
        }, ensure_ascii=False))
        return 1 if errors else 0
    allowed_hosts = tuple(host.casefold() for host in args.allow_host)
    if args.command == "import-xz-torrent":
        imported = import_xz_torrent(args.torrent, args.base_url, args.db, allowed_hosts)
    else:
        imported = import_manifest(args.manifest, args.db, allowed_hosts)
    print(json.dumps({"imported": imported}, ensure_ascii=False))
    return 0
