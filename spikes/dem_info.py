"""Minimal reader for CS2's `.dem.info` sidecar (protobuf CDataGCCStrike15_v2_MatchInfo).

Only top-level scalar fields are decoded, without a protobuf dependency:
field 1 = matchid (uint64), field 2 = matchtime (unix seconds, uint32).
Usage: uv run python spikes/dem_info.py <file.dem.info> [...]
"""

import datetime as dt
import sys
from pathlib import Path


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = result = 0
    while True:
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
        if wire == 0:
            val, i = _varint(buf, i)
        elif wire == 2:
            n, i = _varint(buf, i)
            val, i = buf[i : i + n], i + n
        elif wire == 5:
            val, i = int.from_bytes(buf[i : i + 4], "little"), i + 4
        elif wire == 1:
            val, i = int.from_bytes(buf[i : i + 8], "little"), i + 8
        else:
            raise ValueError(f"unsupported wire type {wire}")
        out.setdefault(field, []).append(val)
    return out


def match_time(path: Path) -> dt.datetime | None:
    fields = top_level_fields(path.read_bytes())
    ts = fields.get(2, [None])[0]
    return dt.datetime.fromtimestamp(ts, dt.UTC) if isinstance(ts, int) else None


if __name__ == "__main__":
    for a in sys.argv[1:]:
        f = top_level_fields(Path(a).read_bytes())
        print(
            Path(a).name,
            {k: (len(v), type(v[0]).__name__) for k, v in f.items()},
            match_time(Path(a)),
        )
