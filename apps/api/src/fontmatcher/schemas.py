from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FontRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=500)
    vertical: bool = False
    bold: bool | int | None = False
    italic: bool | None = False
    required_codepoints: list[int] = Field(default_factory=list, max_length=50_000)

    @field_validator("required_codepoints")
    @classmethod
    def validate_codepoints(cls, value: list[int]) -> list[int]:
        if any(cp < 0 or cp > 0x10FFFF for cp in value):
            raise ValueError("codepoints must be between 0 and U+10FFFF")
        return sorted(set(value))

    @field_validator("bold")
    @classmethod
    def validate_bold(cls, value: bool | int | None) -> bool | int | None:
        if isinstance(value, int) and not isinstance(value, bool) and not 1 <= value <= 1000:
            raise ValueError("numeric bold weight must be between 1 and 1000")
        return value


class MatchRequestEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    requests: list[FontRequest] = Field(max_length=250)


class MatchCandidate(BaseModel):
    asset_id: str
    face_id: int
    face_index: int
    display_name: str
    filename: str
    source: Literal["exact", "alias"]
    verified: bool
    weight: int
    italic: bool
    outline: str
    version: str | None
    coverage: float | None
    missing_codepoints: list[int]
    download_href: str | None


class FontMatch(BaseModel):
    id: str
    name: str
    normalized_name: str
    vertical: bool
    status: Literal["exact", "alias", "ambiguous", "missing"]
    matched_name: str | None
    coverage: float | None
    missing_codepoints: list[int]
    download_href: str | None
    warnings: list[str] = Field(default_factory=list)
    candidates: list[MatchCandidate]


class MatchResponse(BaseModel):
    schema_version: Literal[1] = 1
    matches: list[FontMatch]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    schema_version: int
