"""Read the match time from CS2's `.dem.info` sidecar.

The sidecar is a protobuf message (`CDataGCCStrike15_v2_MatchInfo`). We only need top-level
field 2 (`matchtime`, unix seconds), so a tiny varint reader replaces a protobuf dependency.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

MATCHTIME_FIELD = 2


class DemInfoError(ValueError):
    pass


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = result = 0
    while True:
        if i >= len(buf) or shift > 63:
            raise DemInfoError("truncated varint")
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, i
        shift += 7


def top_level_fields(buf: bytes) -> dict[int, list[int | bytes]]:
    out: dict[int, list[int | bytes]] = {}
    i = 0
    while i < len(buf):
        key, i = _varint(buf, i)
        field, wire = key >> 3, key & 7
        val: int | bytes
        if wire == 0:
            val, i = _varint(buf, i)
        elif wire == 2:
            n, i = _varint(buf, i)
            if i + n > len(buf):
                raise DemInfoError("truncated field")
            val, i = buf[i : i + n], i + n
        elif wire == 5:
            if i + 4 > len(buf):
                raise DemInfoError("truncated field")
            val, i = int.from_bytes(buf[i : i + 4], "little"), i + 4
        elif wire == 1:
            if i + 8 > len(buf):
                raise DemInfoError("truncated field")
            val, i = int.from_bytes(buf[i : i + 8], "little"), i + 8
        else:
            raise DemInfoError(f"unsupported wire type {wire}")
        out.setdefault(field, []).append(val)
    return out


def info_path(demo: Path) -> Path:
    return demo.with_name(demo.name + ".info")


def match_time(info: Path) -> dt.datetime | None:
    """Match start time (UTC) from a `.dem.info` file, or None if it isn't there or readable."""
    try:
        fields = top_level_fields(info.read_bytes())
    except (OSError, DemInfoError):
        return None
    values = fields.get(MATCHTIME_FIELD, [])
    ts = values[0] if values else None
    if not isinstance(ts, int) or ts <= 0:
        return None
    return dt.datetime.fromtimestamp(ts, dt.UTC)
