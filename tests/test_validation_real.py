"""The user's own numbers on the spike's 8 Premier demos match spike 0001's validated table
(ADR, KAST and deaths checked against Leetify; see docs/spikes/0001-feasibility.md).

Runs only on the author's machine: set CS_COACH_TEST_DATA_DIR to the data folder holding those demos
and CS_COACH_TEST_STEAMID to the player's SteamID64.
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import pytest

from cs_coach.models.runner import rebuild

DATA = os.environ.get("CS_COACH_TEST_DATA_DIR")
STEAMID = os.environ.get("CS_COACH_TEST_STEAMID")

# (UTC start, map) → rounds, kills, deaths, assists, ADR, KAST % (spike 0001, after the fixes;
# the spike's table shows the same start times in CET, an hour later)
EXPECTED = {
    ("2026-11-19 01:31", "de_nuke"): (21, 19, 15, 3, 86.9, 76.2),
    ("2026-11-29 01:05", "de_anubis"): (22, 10, 16, 1, 62.3, 59.1),
    ("2026-11-29 16:06", "de_mirage"): (16, 12, 10, 3, 70.8, 75.0),
    ("2026-11-29 16:32", "de_dust2"): (16, 7, 13, 4, 66.4, 43.8),  # ADR 0024: 14 in the spike
    ("2026-11-29 17:45", "de_anubis"): (19, 18, 10, 3, 74.4, 89.5),
    ("2026-11-29 20:32", "de_cache"): (23, 20, 15, 5, 74.7, 78.3),
    ("2026-11-29 21:21", "de_nuke"): (21, 17, 15, 3, 91.9, 76.2),
    ("2026-12-03 01:17", "de_nuke"): (30, 26, 20, 3, 86.5, 73.3),
}


@pytest.mark.skipif(not (DATA and STEAMID), reason="needs the author's spike demos")
def test_user_matches_spike_validation(tmp_path: Path) -> None:
    assert DATA and STEAMID
    report = rebuild(Path(DATA), user_steamid=int(STEAMID), target=tmp_path / "coach.duckdb")
    con = duckdb.connect(report.db_path, read_only=True)
    try:
        rows = con.execute(
            "SELECT strftime(match_time AT TIME ZONE 'UTC', '%Y-%m-%d %H:%M'), map_name, "
            "n_rounds, n_kills, n_deaths, n_assists, round(adr, 1), round(100 * kast_rate, 1) "
            "FROM fct_player_match WHERE is_user"
        ).fetchall()
    finally:
        con.close()
    got = {(r[0], r[1]): tuple(r[2:]) for r in rows}
    for key, expected in EXPECTED.items():
        assert got.get(key) == expected, key
