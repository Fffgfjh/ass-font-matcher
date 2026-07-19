from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _path_env(name: str, default: str) -> Path:
    return Path(os.environ.get(name, default)).expanduser().resolve()


def _compatible_env(primary: str, legacy: str, default: str) -> str:
    return os.environ.get(primary, os.environ.get(legacy, default))


@dataclass(frozen=True, slots=True)
class Settings:
    db_path: Path
    asset_root: Path
    api_prefix: str = "/api/v1"
    max_requests: int = 250
    max_codepoints_per_request: int = 50_000
    max_total_codepoints: int = 200_000
    external_allowed_hosts: tuple[str, ...] = ()
    cors_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            db_path=Path(
                _compatible_env("FONTMATCH_DB_PATH", "FONTMATCHER_DB_PATH", "./data/catalog.db")
            ).expanduser().resolve(),
            asset_root=Path(
                _compatible_env("FONTMATCH_LOCAL_ROOT", "FONTMATCHER_ASSET_ROOT", "./data/fonts")
            ).expanduser().resolve(),
            api_prefix=os.environ.get("FONTMATCHER_API_PREFIX", "/api/v1").rstrip("/"),
            max_requests=int(os.environ.get("FONTMATCHER_MAX_REQUESTS", "250")),
            max_codepoints_per_request=int(
                os.environ.get("FONTMATCHER_MAX_CODEPOINTS_PER_REQUEST", "50000")
            ),
            max_total_codepoints=int(
                os.environ.get("FONTMATCHER_MAX_TOTAL_CODEPOINTS", "200000")
            ),
            external_allowed_hosts=tuple(
                host.strip().casefold()
                for host in _compatible_env(
                    "FONTMATCH_EXTERNAL_HOST_ALLOWLIST",
                    "FONTMATCHER_EXTERNAL_ALLOWED_HOSTS",
                    "",
                ).split(",")
                if host.strip()
            ),
            cors_origins=tuple(
                origin.strip().rstrip("/")
                for origin in os.environ.get("FONTMATCH_CORS_ORIGINS", "").split(",")
                if origin.strip()
            ),
        )
