"""Run the SQL data tests (tests/sql/*.sql, must return zero rows) on a built database.

Always on a synthetic match; on real data too when CS_COACH_TEST_DATA_DIR points at a data folder
with read demos (the database is built in a temporary folder, the data folder isn't changed).
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import pytest

from cs_coach.models.runner import rebuild
from tests.synth import SynthMatch, sid

SQL_TESTS = sorted((Path(__file__).parent / "sql").glob("*.sql"))
REAL_DATA = os.environ.get("CS_COACH_TEST_DATA_DIR")


def _synthetic_match() -> SynthMatch:
    m = SynthMatch(halftime=2)
    r1, r2, r3 = m.add_round("T"), m.add_round("CT"), m.add_round("CT")
    m.damage(r1, 4, 1, 6, dmg_health=120, health_after=0)
    m.kill(r1, 4, 1, 6, headshot=True)
    m.kill(r1, 6, 7, 1)
    m.kill(r1, 8, 2, 7, assister=3)
    m.kill(r2, 5, None, 4)
    m.kill(r3, 30, 6, 2)
    m.grenade(r2, 3, 1, "flashbang_detonate")
    m.blind(r2, 3, 1, 8, 2.0)
    m.absent = {(3, 10)}
    return m


@pytest.fixture(scope="module")
def synthetic_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data = tmp_path_factory.mktemp("synth")
    _synthetic_match().write(data)
    return rebuild(data, user_steamid=sid(1)).db_path


@pytest.fixture(scope="module")
def real_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if not REAL_DATA:
        pytest.skip("set CS_COACH_TEST_DATA_DIR to a data folder with read demos")
    target = tmp_path_factory.mktemp("real") / "coach.duckdb"
    return rebuild(Path(REAL_DATA), user_steamid=None, target=target).db_path


def _failures(db: Path, test: Path) -> list[tuple[object, ...]]:
    con = duckdb.connect(db, read_only=True)
    try:
        return con.execute(test.read_text(encoding="utf-8")).fetchmany(5)
    finally:
        con.close()


@pytest.mark.parametrize("test", SQL_TESTS, ids=[t.stem for t in SQL_TESTS])
def test_synthetic(synthetic_db: Path, test: Path) -> None:
    assert _failures(synthetic_db, test) == []


@pytest.mark.parametrize("test", SQL_TESTS, ids=[t.stem for t in SQL_TESTS])
def test_real(real_db: Path, test: Path) -> None:
    assert _failures(real_db, test) == []
