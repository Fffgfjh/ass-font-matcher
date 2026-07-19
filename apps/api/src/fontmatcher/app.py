from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse

from .config import Settings
from .db import SCHEMA_VERSION, connect, initialize
from .matcher import match_many
from .schemas import HealthResponse, MatchRequestEnvelope, MatchResponse


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        resolved.db_path.parent.mkdir(parents=True, exist_ok=True)
        resolved.asset_root.mkdir(parents=True, exist_ok=True)
        initialize(resolved.db_path)
        app.state.settings = resolved
        yield

    app = FastAPI(
        title="ASS Font Matcher API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    if resolved.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(resolved.cors_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
            max_age=600,
        )

    @app.get(f"{resolved.api_prefix}/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(schema_version=SCHEMA_VERSION)

    @app.post(f"{resolved.api_prefix}/matches", response_model=MatchResponse)
    def matches(
        payload: MatchRequestEnvelope,
        app_settings: Settings = Depends(_settings),
    ) -> MatchResponse:
        if len(payload.requests) > app_settings.max_requests:
            raise HTTPException(status_code=413, detail="too many font requests")
        if any(
            len(item.required_codepoints) > app_settings.max_codepoints_per_request
            for item in payload.requests
        ):
            raise HTTPException(status_code=413, detail="too many required codepoints")
        if sum(len(item.required_codepoints) for item in payload.requests) > (
            app_settings.max_total_codepoints
        ):
            raise HTTPException(status_code=413, detail="too many total required codepoints")
        return MatchResponse(matches=match_many(app_settings.db_path, payload.requests))

    @app.get(f"{resolved.api_prefix}/assets/{{asset_id}}/download")
    def download(
        asset_id: str,
        app_settings: Settings = Depends(_settings),
    ):
        connection = connect(app_settings.db_path)
        try:
            row = connection.execute(
                """SELECT kind, storage_path, external_url, original_filename,
                          media_type, download_enabled
                   FROM asset WHERE id = ?""",
                (asset_id,),
            ).fetchone()
        finally:
            connection.close()
        if row is None or not bool(row["download_enabled"]):
            raise HTTPException(status_code=404, detail="asset not found")

        if row["kind"] == "external":
            parsed = urlsplit(row["external_url"] or "")
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise HTTPException(status_code=500, detail="invalid asset URL")
            if app_settings.external_allowed_hosts and (
                parsed.hostname or ""
            ).casefold() not in app_settings.external_allowed_hosts:
                raise HTTPException(status_code=404, detail="asset not found")
            return RedirectResponse(row["external_url"], status_code=302)

        root = app_settings.asset_root.resolve()
        candidate = (root / str(row["storage_path"])).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="asset not found") from exc
        if not candidate.is_file():
            raise HTTPException(status_code=404, detail="asset file unavailable")
        return FileResponse(
            candidate,
            media_type=row["media_type"],
            filename=Path(row["original_filename"]).name,
        )

    return app


app = create_app()
