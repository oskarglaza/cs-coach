from __future__ import annotations

import os
from pathlib import Path

import duckdb

from cs_coach.config import ARCHIVE_DIR
from cs_coach.ingest import modes, raw
from cs_coach.ingest.dem_info import info_path
from cs_coach.ingest.extract import ExtractError
from cs_coach.ingest.manifest import Manifest
from cs_coach.ingest.pipeline import Extractor, IngestReport, ingest
from tests.conftest import FakeExtraction, fake_tables, premier

PARSER = ("fakeparser", "1.0")


def run(
    demo_dir: Path, data: Path, *, extractor: Extractor = premier, archive: bool = True
) -> IngestReport:
    return ingest([demo_dir], data, parser=PARSER, extractor=extractor, archive=archive)


def statuses(report: IngestReport) -> list[str]:
    return [o.status for o in report.outcomes]


def test_ingests_writes_raw_tables_and_manifest(demo_dir: Path, tmp_path: Path) -> None:
    data = tmp_path / "data"
    info_path(demo_dir / "match0.dem").write_bytes(b"\x10\x01")
    report = run(demo_dir, data, extractor=premier)
    assert report.found == 3
    assert statuses(report) == ["ingested"] * 3

    match_ids = {o.match_id for o in report.outcomes}
    assert len(match_ids) == 3
    for mid in match_ids:
        assert mid is not None
        for table in raw.RAW_TABLES:
            assert raw.table_path(data, table, mid).exists()
        assert raw.archive_path(data / ARCHIVE_DIR, mid).exists()

    con = duckdb.connect()
    try:
        rows = con.execute(
            "SELECT DISTINCT match_id FROM read_parquet(?)",
            [str(data / "raw" / "kills" / "*.parquet")],
        ).fetchall()
        assert {r[0] for r in rows} == match_ids
        cols = [
            c[0]
            for c in con.execute(
                "DESCRIBE SELECT * FROM read_parquet(?)",
                [str(data / "raw" / "kills" / "*.parquet")],
            ).fetchall()
        ]
        assert cols[0] == "match_id"
    finally:
        con.close()

    m = Manifest.load(data)
    assert m.counts() == {"ingested": 3, "skipped": 0, "failed": 0}
    row = m.get(str(demo_dir / "match0.dem"))
    assert row is not None
    assert row.parser == "fakeparser"
    assert row.schema_version == raw.SCHEMA_VERSION
    assert row.is_archived is True
    assert raw.archive_info_path(data / ARCHIVE_DIR, row.match_id or "").exists()
    assert not list(data.rglob("*.partial"))


def test_second_run_does_nothing(demo_dir: Path, tmp_path: Path) -> None:
    data = tmp_path / "data"
    run(demo_dir, data, extractor=premier)

    def boom(_: Path) -> FakeExtraction:
        raise AssertionError("should not re-extract")

    assert statuses(run(demo_dir, data, extractor=boom)) == ["unchanged"] * 3


def test_changed_file_is_read_again(demo_dir: Path, tmp_path: Path) -> None:
    data = tmp_path / "data"
    run(demo_dir, data, extractor=premier)
    (demo_dir / "match1.dem").write_bytes(b"different content")
    assert statuses(run(demo_dir, data, extractor=premier)) == [
        "unchanged",
        "unchanged",
        "ingested",
    ]


def test_demo_files_are_never_modified(demo_dir: Path, tmp_path: Path) -> None:
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in demo_dir.iterdir()}
    run(demo_dir, tmp_path / "data", extractor=premier)
    after = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in demo_dir.iterdir()}
    assert before == after


def wingman(_: Path) -> FakeExtraction:
    return FakeExtraction(fake_tables(), rank_type=modes.WINGMAN)


def competitive(_: Path) -> FakeExtraction:
    return FakeExtraction(fake_tables(), rank_type=modes.COMPETITIVE)


def test_other_modes_are_skipped_with_a_reason(demo_dir: Path, tmp_path: Path) -> None:
    data = tmp_path / "data"
    report = run(demo_dir, data, extractor=wingman)
    assert statuses(report) == ["skipped"] * 3
    assert (report.outcomes[0].reason or "").startswith("Wingman match")
    assert not (data / "raw" / "kills").exists()
    assert not (data / "demos").exists()


def test_competitive_demos_are_read(demo_dir: Path, tmp_path: Path) -> None:
    data = tmp_path / "data"
    report = run(demo_dir, data, extractor=competitive)
    assert statuses(report) == ["ingested"] * 3
    assert {r.rank_type for r in Manifest.load(data).rows()} == {modes.COMPETITIVE}


def test_unknown_modes_are_named_by_their_code(demo_dir: Path, tmp_path: Path) -> None:
    report = run(
        demo_dir, tmp_path / "data", extractor=lambda _: FakeExtraction(fake_tables(), rank_type=99)
    )
    assert "code 99" in (report.outcomes[0].reason or "")


def test_demos_skipped_in_a_mode_now_read_are_read_again(demo_dir: Path, tmp_path: Path) -> None:
    """A Competitive demo skipped before ADR 0029 is read on the next run, with nothing to do."""
    data = tmp_path / "data"
    run(demo_dir, data, extractor=wingman)
    manifest = Manifest.load(data)
    for row in manifest.rows():
        row.rank_type = modes.COMPETITIVE  # what an older version recorded for Competitive
        manifest.upsert(row)
    manifest.save()

    report = run(demo_dir, data, extractor=competitive)
    assert statuses(report) == ["ingested"] * 3
    assert statuses(run(demo_dir, data, extractor=competitive)) == ["unchanged"] * 3

    assert statuses(run(demo_dir, tmp_path / "other", extractor=wingman)) == ["skipped"] * 3
    assert statuses(run(demo_dir, tmp_path / "other", extractor=wingman)) == ["unchanged"] * 3


def test_failures_are_recorded_and_not_retried_until_code_changes(
    demo_dir: Path, tmp_path: Path
) -> None:
    data = tmp_path / "data"

    def flaky(path: Path) -> FakeExtraction:
        if path.name == "match1.dem":
            raise ExtractError("the demo file couldn't be read (bad header)")
        return premier(path)

    report = run(demo_dir, data, extractor=flaky)
    assert statuses(report) == ["ingested", "failed", "ingested"]
    assert "bad header" in (report.outcomes[1].reason or "")

    assert statuses(run(demo_dir, data, extractor=flaky)) == ["unchanged"] * 3
    newer = ingest([demo_dir], data, parser=("fakeparser", "2.0"), extractor=premier)
    assert [o.status for o in newer.outcomes] == ["unchanged", "unchanged", "ingested"]


def test_unexpected_errors_do_not_stop_the_run(demo_dir: Path, tmp_path: Path) -> None:
    def broken(path: Path) -> FakeExtraction:
        if path.name == "match0.dem":
            raise RuntimeError("x" * 1000)
        return premier(path)

    report = run(demo_dir, tmp_path / "data", extractor=broken)
    assert statuses(report) == ["failed", "ingested", "ingested"]
    assert len(report.outcomes[0].reason or "") <= 300


def test_same_match_in_two_folders_is_read_once(demo_dir: Path, tmp_path: Path) -> None:
    data = tmp_path / "data"
    copy_dir = tmp_path / "backup"
    copy_dir.mkdir()
    (copy_dir / "renamed.dem").write_bytes((demo_dir / "match0.dem").read_bytes())
    calls: list[str] = []

    def counting(path: Path) -> FakeExtraction:
        calls.append(path.name)
        return premier(path)

    report = ingest([demo_dir, copy_dir], data, parser=PARSER, extractor=counting)
    assert len(calls) == 3  # one of match0.dem / renamed.dem is never parsed
    assert {"match1.dem", "match2.dem"} < set(calls)
    dups = [o for o in report.outcomes if o.reason and "same match" in o.reason]
    assert len(dups) == 1
    assert dups[0].status == "ingested"
    assert dups[0].demo.path.name in {"match0.dem", "renamed.dem"}


def test_archive_can_be_turned_off(demo_dir: Path, tmp_path: Path) -> None:
    data = tmp_path / "data"
    run(demo_dir, data, extractor=premier, archive=False)
    assert not (data / "demos").exists()
    assert all(not r.is_archived for r in Manifest.load(data).rows())


def test_archive_can_go_to_another_folder(demo_dir: Path, tmp_path: Path) -> None:
    data, backups = tmp_path / "data", tmp_path / "hdd" / "backups"
    info_path(demo_dir / "match0.dem").write_bytes(b"\x10\x01")
    ingest([demo_dir], data, parser=PARSER, extractor=premier, archive_dir=backups)
    assert not (data / ARCHIVE_DIR).exists()
    rows = [r for r in Manifest.load(data).rows() if r.status == "ingested"]
    assert rows and all(r.is_archived for r in rows)
    for r in rows:
        assert raw.archive_path(backups, r.match_id or "").exists()
    assert len(list(backups.glob("*.dem.info"))) == 1


def test_missing_table_fails_the_demo(demo_dir: Path, tmp_path: Path) -> None:
    def partial(_: Path) -> FakeExtraction:
        t = fake_tables()
        del t["positions"]
        return FakeExtraction(t)

    report = run(demo_dir, tmp_path / "data", extractor=partial)
    assert statuses(report) == ["failed"] * 3
    assert "positions" in (report.outcomes[0].reason or "")


def test_unreadable_demo_fails_cleanly(demo_dir: Path, tmp_path: Path) -> None:
    if os.name == "nt":
        return  # chmod can't make a file unreadable on Windows
    target = demo_dir / "match2.dem"
    target.chmod(0)
    try:
        report = run(demo_dir, tmp_path / "data", extractor=premier)
    finally:
        target.chmod(0o644)
    assert statuses(report)[2] == "failed"
    assert "couldn't read the file" in (report.outcomes[2].reason or "")
