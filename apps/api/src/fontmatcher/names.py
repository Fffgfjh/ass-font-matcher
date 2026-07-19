from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


_SEPARATORS = re.compile(r"[\s\-_./\\·・]+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class NormalizedName:
    value: str
    vertical: bool


def split_vertical(name: str, requested_vertical: bool = False) -> tuple[str, bool]:
    value = name.strip()
    prefixed = value.startswith("@")
    if prefixed:
        value = value[1:].lstrip()
    return value, requested_vertical or prefixed


def normalize_name(name: str, requested_vertical: bool = False) -> NormalizedName:
    """Normalize presentation differences without dropping semantic suffix tokens.

    NFKC unifies full-width forms and casefold handles casing. Only spacing and
    filename-style separators are removed, so tokens such as GBK, BIG5, Pro,
    and Pr6N remain part of the key instead of being treated as disposable.
    """

    base, vertical = split_vertical(name, requested_vertical)
    folded = unicodedata.normalize("NFKC", base).casefold()
    return NormalizedName(_SEPARATORS.sub("", folded), vertical)


def filename_candidate(filename: str) -> str:
    value = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    for suffix in (".ttf", ".otf", ".ttc", ".otc", ".fon"):
        if value.casefold().endswith(suffix):
            return value[: -len(suffix)]
    return value
