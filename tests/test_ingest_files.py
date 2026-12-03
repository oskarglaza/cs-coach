import datetime as dt
import hashlib
from pathlib import Path

import pytest

from cs_coach.ingest import dem_info, files


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _info_bytes(matchtime: int) -> bytes:
    # field 1 (uint64 matchid), field 2 (matchtime), field 5 (a length-delimited round stat)
    return (
        _varint(1 << 3 | 0)
        + _varint(3_857_448_091_477_082_269)
        + _varint(2 << 3 | 0)
        + _varint(matchtime)
        + _varint(5 << 3 | 2)
        + _varint(3)
        + b"abc"
    )


def test_match_time_from_info(tmp_path: Path) -> None:
    demo = tmp_path / "m.dem"
    info = dem_info.info_path(demo)
    assert info.name == "m.dem.info"
    info.write_bytes(_info_bytes(1_764_724_668))
    assert dem_info.match_time(info) == dt.datetime(2025, 12, 3, 1, 17, 48, tzinfo=dt.UTC)


@pytest.mark.parametrize("content", [b"", b"\xff\xff", _info_bytes(5)[:-2], b"\x0f"])
def test_match_time_bad_files_give_none(tmp_path: Path, content: bytes) -> None:
    info = tmp_path / "x.dem.info"
    info.write_bytes(content)
    assert dem_info.match_time(info) is None
    assert dem_info.match_time(tmp_path / "missing.dem.info") is None


def test_discover_demos(demo_dir: Path, tmp_path: Path) -> None:
    (demo_dir / "UPPER.DEM").write_bytes(b"x")
    (demo_dir / "sub").mkdir()
    (demo_dir / "sub" / "nested.dem").write_bytes(b"x")
    found = files.discover_demos([demo_dir, demo_dir, tmp_path / "missing"])
    assert [d.path.name for d in found] == ["UPPER.DEM", "match0.dem", "match1.dem", "match2.dem"]
    assert all(d.size_bytes > 0 for d in found)


def test_sha256(demo_dir: Path) -> None:
    p = demo_dir / "match0.dem"
    assert files.sha256_file(p) == hashlib.sha256(p.read_bytes()).hexdigest()


def test_archive_round_trip_leaves_source_alone(demo_dir: Path, tmp_path: Path) -> None:
    src = demo_dir / "match0.dem"
    before = (src.read_bytes(), src.stat().st_mtime_ns)
    target = tmp_path / "data" / "demos" / "abc.dem.zst"
    assert files.archive_demo(src, target) is True
    assert files.archive_demo(src, target) is False  # already there
    assert not target.with_name(target.name + ".partial").exists()
    restored = tmp_path / "restored.dem"
    files.restore_archive(target, restored)
    assert restored.read_bytes() == src.read_bytes()
    assert (src.read_bytes(), src.stat().st_mtime_ns) == before
