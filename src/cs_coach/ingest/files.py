"""File helpers: finding demos, hashing them, archiving them. Demos are only ever read (D8)."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import zstandard

DEMO_SUFFIX = ".dem"
ARCHIVE_ZSTD_LEVEL = 3  # spike 0001: level 10 saves only 4 points more and is 5x slower
_CHUNK = 8 * 1024 * 1024


@dataclass(frozen=True)
class DemoFile:
    path: Path
    size_bytes: int
    mtime_ns: int


def discover_demos(folders: Iterable[Path]) -> list[DemoFile]:
    """All `.dem` files directly inside `folders`, sorted by path, without duplicates.

    Not recursive: CS2 keeps demos flat in its replays folder, and recursing into a big
    folder the user pointed us at could be slow and surprising.
    """
    seen: set[str] = set()
    out: list[DemoFile] = []
    for folder in folders:
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            if not entry.name.lower().endswith(DEMO_SUFFIX):
                continue
            try:
                if not entry.is_file():
                    continue
                st = entry.stat()
            except OSError:
                continue
            path = Path(entry.path)
            key = os.path.normcase(str(path.resolve()))
            if key in seen:
                continue
            seen.add(key)
            out.append(DemoFile(path=path, size_bytes=st.st_size, mtime_ns=st.st_mtime_ns))
    out.sort(key=lambda d: str(d.path))
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def write_atomically(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".partial")
    tmp.write_bytes(data)
    tmp.replace(target)


def archive_demo(demo: Path, target: Path, level: int = ARCHIVE_ZSTD_LEVEL) -> bool:
    """Compress `demo` to `target` (`.dem.zst`) unless it's already there. Returns True if written.

    Writes to a temporary name first so an interrupted run never leaves a half archive.
    """
    if target.exists():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".partial")
    cctx = zstandard.ZstdCompressor(level=level, write_checksum=True)
    try:
        with demo.open("rb") as src, tmp.open("wb") as dst:
            cctx.copy_stream(src, dst, read_size=_CHUNK, write_size=_CHUNK)
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    return True


def restore_archive(archive: Path, target: Path) -> None:
    """Decompress an archived demo (used for re-parsing and in tests)."""
    dctx = zstandard.ZstdDecompressor()
    with archive.open("rb") as src, target.open("wb") as dst:
        dctx.copy_stream(src, dst, read_size=_CHUNK, write_size=_CHUNK)
