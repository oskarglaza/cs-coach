"""Ingest every new demo: discover → hash → extract → write raw Parquet → archive → manifest.

The user's demo files are only ever read (D8). Each demo is handled on its own: one bad file
is recorded as failed and the rest carry on.
"""

from __future__ import annotations

import datetime as dt
import shutil
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from cs_coach import __version__
from cs_coach.config import ARCHIVE_DIR
from cs_coach.ingest import raw
from cs_coach.ingest.dem_info import info_path
from cs_coach.ingest.files import DemoFile, archive_demo, discover_demos, sha256_file
from cs_coach.ingest.manifest import Manifest, ManifestRow, Status


class ExtractionLike(Protocol):
    """What the pipeline needs from an extraction (see `extract.Extraction`)."""

    @property
    def tables(self) -> Mapping[str, object]: ...
    @property
    def is_premier(self) -> bool: ...
    @property
    def rank_type(self) -> int | None: ...
    @property
    def has_info_file(self) -> bool: ...


type Extractor = Callable[[Path], ExtractionLike]


@dataclass
class DemoOutcome:
    demo: DemoFile
    status: str  # a Status value, or "unchanged" when nothing needed doing
    reason: str | None = None
    match_id: str | None = None


@dataclass
class IngestReport:
    found: int = 0
    outcomes: list[DemoOutcome] = field(default_factory=list[DemoOutcome])

    def count(self, status: str) -> int:
        return sum(1 for o in self.outcomes if o.status == status)


type Progress = Callable[[DemoFile, int, int], None]


def default_extractor(path: Path) -> ExtractionLike:
    from cs_coach.ingest.extract import extract  # noqa: PLC0415 (keep demoparser2 import lazy)

    return extract(path)


def default_parser_version() -> tuple[str, str]:
    from cs_coach.ingest.extract import PARSER_NAME, parser_version  # noqa: PLC0415

    return PARSER_NAME, parser_version()


def ingest(
    folders: Iterable[Path],
    data_dir: Path,
    *,
    archive: bool = True,
    archive_dir: Path | None = None,
    extractor: Extractor = default_extractor,
    parser: tuple[str, str] | None = None,
    progress: Progress | None = None,
    now: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC),
) -> IngestReport:
    parser_name, parser_ver = parser or default_parser_version()
    manifest = Manifest.load(data_dir)
    archive_to = archive_dir if archive_dir is not None else data_dir / ARCHIVE_DIR
    run = _Run(
        data_dir, archive_to if archive else None, manifest, extractor, parser_name, parser_ver
    )
    demos = discover_demos(folders)
    report = IngestReport(found=len(demos))
    todo = [d for d in demos if not _unchanged(manifest.get(str(d.path)), d, parser_ver)]
    report.outcomes += [DemoOutcome(d, "unchanged") for d in demos if d not in todo]

    for i, demo in enumerate(todo, start=1):
        if progress:
            progress(demo, i, len(todo))
        outcome, row = _ingest_one(demo, run, now())
        manifest.upsert(row)
        manifest.save()
        report.outcomes.append(outcome)
    return report


def _unchanged(row: ManifestRow | None, demo: DemoFile, parser_ver: str) -> bool:
    """True when this exact file was handled before and doing it again wouldn't change anything.

    Failed demos are retried only when the code that read them has changed.
    """
    if row is None or row.size_bytes != demo.size_bytes or row.mtime_ns != demo.mtime_ns:
        return False
    if row.schema_version != raw.SCHEMA_VERSION:
        return False
    if row.status == Status.FAILED:
        return row.parser_version == parser_ver and row.app_version == __version__
    return True


@dataclass(frozen=True)
class _Run:
    data_dir: Path
    archive_dir: Path | None  # None = backups turned off
    manifest: Manifest
    extractor: Extractor
    parser_name: str
    parser_ver: str


def _ingest_one(  # noqa: PLR0911 (one early return per way a demo can end)
    demo: DemoFile, run: _Run, now: dt.datetime
) -> tuple[DemoOutcome, ManifestRow]:
    row = ManifestRow(
        path=str(demo.path),
        size_bytes=demo.size_bytes,
        mtime_ns=demo.mtime_ns,
        match_id=None,
        status=Status.FAILED,
        reason=None,
        parser=run.parser_name,
        parser_version=run.parser_ver,
        schema_version=raw.SCHEMA_VERSION,
        app_version=__version__,
        has_info_file=info_path(demo.path).exists(),
        rank_type=None,
        is_archived=False,
        ingested_at=now,
    )

    def done(status: Status, reason: str | None = None) -> tuple[DemoOutcome, ManifestRow]:
        row.status, row.reason = status.value, reason
        return DemoOutcome(demo, status.value, reason, row.match_id), row

    try:
        row.match_id = sha256_file(demo.path)
    except OSError as e:
        return done(Status.FAILED, f"couldn't read the file ({e.strerror or e})")

    # The same match can sit in two folders (e.g. a copy on another drive).
    already = run.manifest.ingested_match_ids(raw.SCHEMA_VERSION)
    if row.match_id in already and already[row.match_id] != row.path:
        prev = run.manifest.get(already[row.match_id])
        row.has_info_file = prev.has_info_file if prev else row.has_info_file
        row.rank_type = prev.rank_type if prev else None
        row.is_archived = prev.is_archived if prev else False
        return done(Status.INGESTED, f"same match as {already[row.match_id]}")

    try:
        extraction = run.extractor(demo.path)
    except Exception as e:  # any parser failure is per-demo, never fatal to the run
        return done(Status.FAILED, _reason(e))

    row.rank_type = extraction.rank_type
    row.has_info_file = extraction.has_info_file
    if not extraction.is_premier:
        return done(Status.SKIPPED, _skip_reason(extraction.rank_type))

    try:
        raw.write_tables(run.data_dir, row.match_id, extraction.tables)
    except OSError as e:
        return done(Status.FAILED, f"couldn't save the parsed data ({e.strerror or e})")
    except Exception as e:  # a bug in extraction; keep going with the other demos
        return done(Status.FAILED, f"couldn't save the parsed data ({_reason(e)})")

    if run.archive_dir is not None:
        row.is_archived, note = _archive(demo.path, run.archive_dir, row.match_id)
        if note:
            return done(Status.INGESTED, note)
    return done(Status.INGESTED)


def _archive(demo: Path, archive_dir: Path, match_id: str) -> tuple[bool, str | None]:
    try:
        archive_demo(demo, raw.archive_path(archive_dir, match_id))
        info = info_path(demo)
        target = raw.archive_info_path(archive_dir, match_id)
        if info.exists() and not target.exists():
            shutil.copyfile(info, target)
    except OSError as e:
        return False, f"parsed fine, but the backup copy couldn't be saved ({e.strerror or e})"
    return True, None


_MODES = {0: "an unranked mode", 6: "Competitive", 7: "Wingman"}


def _skip_reason(rank_type: int | None) -> str:
    mode = _MODES.get(rank_type) if rank_type is not None else None
    if mode:
        return f"not a Premier match ({mode}); only Premier is supported for now"
    return f"not a Premier match (mode code {rank_type}); only Premier is supported for now"


def _reason(e: Exception) -> str:
    text = str(e) or type(e).__name__
    return text if len(text) <= 300 else text[:297] + "..."
