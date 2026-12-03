"""Build `coach.duckdb` from the raw layer (ADR 0003, ADR 0006).

The database is built under a temporary name and swapped into place at the end, so a failed or
interrupted rebuild leaves the previous database untouched. Every rebuild is a full rebuild.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

import duckdb

from cs_coach import __version__
from cs_coach.ingest import raw
from cs_coach.models import params
from cs_coach.models.registry import MODELS, Model

DB_NAME = "coach.duckdb"


class NothingToBuild(Exception):
    """There are no read demos yet, so there is nothing to build."""


@dataclass(frozen=True)
class RebuildReport:
    db_path: Path
    n_matches: int
    models: tuple[str, ...]


def db_path(data_dir: Path) -> Path:
    return data_dir / DB_NAME


def rebuild(
    data_dir: Path, *, user_steamid: int | None, target: Path | None = None
) -> RebuildReport:
    """Build every model from the raw layer in `data_dir` into `target` (default: coach.duckdb)."""
    tables = _raw_tables(data_dir)
    if not tables:
        raise NothingToBuild

    target = target or db_path(data_dir)
    building = target.with_name(target.name + ".building")
    _remove(building, Path(f"{building}.wal"))

    con = duckdb.connect(building)
    try:
        _prelude(con, tables, user_steamid)
        for model in MODELS:
            build_model(con, model)
        n_matches = _count(con, "SELECT count(*) FROM stg_matches")
    finally:
        con.close()

    _remove(Path(f"{target}.wal"))
    building.replace(target)
    return RebuildReport(target, n_matches, tuple(m.name for m in MODELS))


def build_model(con: duckdb.DuckDBPyConnection, model: Model) -> None:
    kind = "VIEW" if model.materialise == "view" else "TABLE"
    sql = model.sql().strip().rstrip(";")
    try:
        con.execute(f"CREATE OR REPLACE {kind} {model.name} AS\n{sql}")
    except duckdb.Error as e:
        raise RuntimeError(f"model {model.name} failed: {e}") from e


def _raw_tables(data_dir: Path) -> dict[str, Path]:
    """Raw tables that have at least one file, by name."""
    out: dict[str, Path] = {}
    for table in raw.RAW_TABLES:
        folder = raw.raw_dir(data_dir) / table
        if folder.is_dir() and any(folder.glob("*.parquet")):
            out[table] = folder
    return out


def _prelude(
    con: duckdb.DuckDBPyConnection, tables: dict[str, Path], user_steamid: int | None
) -> None:
    missing = [t for t in raw.RAW_TABLES if t not in tables]
    if missing:
        raise RuntimeError(f"raw tables with no files: {', '.join(missing)}")
    for table, folder in tables.items():
        pattern = _sql_string((folder / "*.parquet").as_posix())
        con.execute(
            f"CREATE VIEW raw_{table} AS "
            f"SELECT * FROM read_parquet({pattern}, union_by_name = true)"
        )
    con.execute(
        "CREATE TABLE coach_settings AS SELECT "
        "CAST($user_steamid AS BIGINT) AS user_steamid, "
        "CAST($trade_window_s AS DOUBLE) AS trade_window_s, "
        "CAST($moving_speed AS DOUBLE) AS moving_speed, "
        "CAST($flash_min_blind_s AS DOUBLE) AS flash_min_blind_s, "
        "CAST($schema_version AS INTEGER) AS raw_schema_version, "
        "CAST($app_version AS VARCHAR) AS app_version",
        {
            "user_steamid": user_steamid,
            "trade_window_s": params.TRADE_WINDOW_S,
            "moving_speed": params.MOVING_SPEED,
            "flash_min_blind_s": params.FLASH_MIN_BLIND_S,
            "schema_version": raw.SCHEMA_VERSION,
            "app_version": __version__,
        },
    )
    con.execute((files("cs_coach.models") / "sql" / "macros.sql").read_text(encoding="utf-8"))


def _count(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    rows = con.execute(sql).fetchall()
    return int(rows[0][0]) if rows else 0


def _sql_string(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _remove(*paths: Path) -> None:
    for p in paths:
        p.unlink(missing_ok=True)
