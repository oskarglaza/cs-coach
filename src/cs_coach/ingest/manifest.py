"""The manifest: one row per demo file seen, with what happened to it (D6).

Stored as a single small Parquet file and rewritten atomically after each demo, so an
interrupted run loses at most the demo it was working on.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, fields
from enum import StrEnum
from pathlib import Path

import duckdb

from cs_coach.ingest.raw import raw_dir

MANIFEST_FILE = "manifest.parquet"


class Status(StrEnum):
    INGESTED = "ingested"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass
class ManifestRow:
    path: str
    size_bytes: int
    mtime_ns: int
    match_id: str | None
    status: str
    reason: str | None
    parser: str
    parser_version: str
    schema_version: int
    app_version: str
    has_info_file: bool | None
    rank_type: int | None
    is_archived: bool
    ingested_at: dt.datetime


_SQL_TYPES = {
    "path": "VARCHAR",
    "size_bytes": "BIGINT",
    "mtime_ns": "BIGINT",
    "match_id": "VARCHAR",
    "status": "VARCHAR",
    "reason": "VARCHAR",
    "parser": "VARCHAR",
    "parser_version": "VARCHAR",
    "schema_version": "INTEGER",
    "app_version": "VARCHAR",
    "has_info_file": "BOOLEAN",
    "rank_type": "INTEGER",
    "is_archived": "BOOLEAN",
    "ingested_at": "TIMESTAMPTZ",
}
assert list(_SQL_TYPES) == [f.name for f in fields(ManifestRow)]


def manifest_path(data_dir: Path) -> Path:
    return raw_dir(data_dir) / "manifest" / MANIFEST_FILE


class Manifest:
    def __init__(self, path: Path, rows: list[ManifestRow] | None = None) -> None:
        self.path = path
        self._rows: dict[str, ManifestRow] = {r.path: r for r in rows or []}

    @classmethod
    def load(cls, data_dir: Path) -> Manifest:
        path = manifest_path(data_dir)
        if not path.exists():
            return cls(path)
        con = duckdb.connect()
        try:
            cols = ", ".join(_SQL_TYPES)
            result = con.execute(
                f"SELECT {cols} FROM read_parquet(?) ORDER BY path", [str(path)]
            ).fetchall()
        finally:
            con.close()
        names = list(_SQL_TYPES)
        rows = [ManifestRow(**dict(zip(names, r, strict=True))) for r in result]
        return cls(path, rows)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".partial")
        cols = ", ".join(f"{k} {v}" for k, v in _SQL_TYPES.items())
        con = duckdb.connect()
        try:
            con.execute(f"CREATE TABLE manifest ({cols})")
            rows = [tuple(asdict(r).values()) for r in self.rows()]
            if rows:
                placeholders = ", ".join("?" for _ in _SQL_TYPES)
                con.executemany(f"INSERT INTO manifest VALUES ({placeholders})", rows)
            sql_tmp = tmp.as_posix().replace("'", "''")
            con.execute(
                f"COPY (SELECT * FROM manifest ORDER BY path) TO '{sql_tmp}' (FORMAT parquet)"
            )
        finally:
            con.close()
        tmp.replace(self.path)

    def get(self, path: str) -> ManifestRow | None:
        return self._rows.get(path)

    def upsert(self, row: ManifestRow) -> None:
        self._rows[row.path] = row

    def rows(self) -> list[ManifestRow]:
        return [self._rows[k] for k in sorted(self._rows)]

    def ingested_match_ids(self, schema_version: int) -> dict[str, str]:
        """match_id -> path for demos already in the raw layer at this schema version."""
        return {
            r.match_id: r.path
            for r in self.rows()
            if r.status == Status.INGESTED and r.match_id and r.schema_version == schema_version
        }

    def counts(self) -> dict[str, int]:
        out = {s.value: 0 for s in Status}
        for r in self._rows.values():
            out[r.status] = out.get(r.status, 0) + 1
        return out
