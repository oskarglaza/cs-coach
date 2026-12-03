"""The raw layer on disk (D6): `<data_dir>/raw/<table>/match_id=<sha256>.parquet`.

Demo backups go to `<archive_dir>/<match_id>.dem.zst` (default `<data_dir>/demos`).

One file per demo per table, written once. Files are written under a temporary name and
renamed into place, so a crash never leaves a half-written file that looks complete.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import duckdb

RAW_DIR = "raw"

# Bump when the raw tables change shape. Demos ingested under an older version are re-ingested
# (from the archive in a later phase) so every file in the raw layer has the same shape.
SCHEMA_VERSION = 1

RAW_TABLES = (
    "matches",
    "player_matches",
    "round_events",
    "kills",
    "damages",
    "shots",
    "blinds",
    "grenades",
    "bomb_events",
    "disconnects",
    "kill_state",
    "player_round_economy",
    "positions",
)


def raw_dir(data_dir: Path) -> Path:
    return data_dir / RAW_DIR


def table_path(data_dir: Path, table: str, match_id: str) -> Path:
    return raw_dir(data_dir) / table / f"match_id={match_id}.parquet"


def archive_path(archive_dir: Path, match_id: str) -> Path:
    return archive_dir / f"{match_id}.dem.zst"


def archive_info_path(archive_dir: Path, match_id: str) -> Path:
    return archive_dir / f"{match_id}.dem.info"


def write_table(con: duckdb.DuckDBPyConnection, frame: Any, target: Path, match_id: str) -> int:
    """Write one frame (anything DuckDB can scan: pandas, Arrow) with `match_id` first."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".partial")
    con.register("frame", frame)
    try:
        con.execute(
            "COPY (SELECT ?::VARCHAR AS match_id, * FROM frame) "
            f"TO '{_sql_path(tmp)}' (FORMAT parquet, COMPRESSION zstd)",
            [match_id],
        )
        tmp.replace(target)
    finally:
        con.unregister("frame")
        tmp.unlink(missing_ok=True)
    return target.stat().st_size


def write_tables(data_dir: Path, match_id: str, tables: Mapping[str, Any]) -> dict[str, int]:
    """Write every table for one demo. Returns bytes written per table."""
    missing = set(RAW_TABLES) - set(tables)
    if missing:
        raise ValueError(f"extraction is missing tables: {sorted(missing)}")
    sizes: dict[str, int] = {}
    con = duckdb.connect()
    try:
        for name in RAW_TABLES:
            sizes[name] = write_table(
                con, tables[name], table_path(data_dir, name, match_id), match_id
            )
    finally:
        con.close()
    return sizes


def _sql_path(p: Path) -> str:
    return p.as_posix().replace("'", "''")
