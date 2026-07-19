from __future__ import annotations

import struct
import zlib
from collections.abc import Iterable


_HEADER = b"CMR1"


def to_ranges(codepoints: Iterable[int]) -> list[tuple[int, int]]:
    values = sorted({int(cp) for cp in codepoints if 0 <= int(cp) <= 0x10FFFF})
    if not values:
        return []
    ranges: list[tuple[int, int]] = []
    start = previous = values[0]
    for value in values[1:]:
        if value == previous + 1:
            previous = value
            continue
        ranges.append((start, previous))
        start = previous = value
    ranges.append((start, previous))
    return ranges


def compress_ranges(ranges: Iterable[tuple[int, int]]) -> bytes:
    normalized = list(ranges)
    raw = bytearray(_HEADER)
    raw.extend(struct.pack(">I", len(normalized)))
    for start, end in normalized:
        if not (0 <= start <= end <= 0x10FFFF):
            raise ValueError(f"invalid cmap range: {(start, end)!r}")
        raw.extend(struct.pack(">II", start, end))
    return zlib.compress(bytes(raw), level=9)


def decompress_ranges(payload: bytes | None) -> list[tuple[int, int]]:
    if not payload:
        return []
    raw = zlib.decompress(payload)
    if raw[:4] != _HEADER or len(raw) < 8:
        raise ValueError("unsupported cmap range payload")
    count = struct.unpack_from(">I", raw, 4)[0]
    if len(raw) != 8 + count * 8:
        raise ValueError("truncated cmap range payload")
    return [struct.unpack_from(">II", raw, 8 + index * 8) for index in range(count)]


def missing_codepoints(ranges: list[tuple[int, int]], required: Iterable[int]) -> list[int]:
    required_values = sorted({int(cp) for cp in required})
    missing: list[int] = []
    range_index = 0
    for value in required_values:
        while range_index < len(ranges) and ranges[range_index][1] < value:
            range_index += 1
        if range_index >= len(ranges) or not (
            ranges[range_index][0] <= value <= ranges[range_index][1]
        ):
            missing.append(value)
    return missing
