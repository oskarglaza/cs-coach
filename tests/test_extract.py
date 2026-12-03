"""Extractor helpers on synthetic frames, plus an opt-in check against a real demo.

Set CS_COACH_TEST_DEMO to a local .dem path to run the real-demo test; it never runs in CI
because demos must not be committed (D18).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from cs_coach.ingest import extract
from cs_coach.ingest.raw import RAW_TABLES


def test_normalise_keeps_17_digit_steamids_exact() -> None:
    big = 76561199884843757  # not representable as a float64
    df = pd.DataFrame(
        {
            "user_steamid": [str(big), None, "0"],
            "steamid": np.array([big, big - 1, 1], dtype="uint64"),
            "attacker_team_num": [2.0, np.nan, 3.0],
            "health": [100.0, 37.0, np.nan],
            "X": [1.5, 2.5, 3.5],
            "weapon": ["ak47", "m4a1", None],
        }
    )
    out = extract._normalise(df)  # pyright: ignore[reportPrivateUsage]
    assert out["user_steamid"].tolist()[0] == big
    assert pd.isna(out["user_steamid"].tolist()[1])
    assert out["steamid"].tolist() == [big, big - 1, 1]
    assert str(out["attacker_team_num"].dtype) == "Int64"
    assert str(out["health"].dtype) == "Int64"
    assert out["X"].dtype == np.float64
    assert out["weapon"].tolist()[:2] == ["ak47", "m4a1"]


def test_mode_ignores_zero_and_missing_and_breaks_ties_low() -> None:
    mode = extract._mode  # pyright: ignore[reportPrivateUsage]
    assert mode([11, 11, 0, None, float("nan"), 6]) == 11
    assert mode([7, 6]) == 6
    assert mode([0, None]) is None


def test_tickrate_from_round_events() -> None:
    rounds = pd.DataFrame({"tick": [1000, 7400], "game_time": [10.0, 110.0]})
    assert extract._tickrate(rounds) == 64  # pyright: ignore[reportPrivateUsage]
    assert extract._tickrate(rounds.head(1)) is None  # pyright: ignore[reportPrivateUsage]


def test_parser_is_imported_only_by_extract() -> None:
    """D5: the parser sits behind one adapter module."""
    src = Path(extract.__file__).parents[1]
    pattern = re.compile(r"^\s*(import|from)\s+demoparser2\b", re.MULTILINE)
    offenders = [
        p.relative_to(src).as_posix()
        for p in src.rglob("*.py")
        if p.name != "extract.py" and pattern.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


REAL_DEMO = os.environ.get("CS_COACH_TEST_DEMO")


@pytest.mark.skipif(not REAL_DEMO, reason="set CS_COACH_TEST_DEMO to a local Premier demo")
def test_real_demo() -> None:
    x = extract.extract(Path(REAL_DEMO or ""))
    assert set(x.tables) == set(RAW_TABLES)
    assert x.is_premier and x.rank_type == extract.PREMIER_RANK_TYPE
    pm = x.tables["player_matches"]
    assert len(pm) >= 10
    assert min(int(s) for s in pm["steamid"]) >= 76561197960265728
    m = x.tables["matches"].iloc[0]
    assert int(m["tickrate"]) == 64
    assert str(m["map_name"]).startswith("de_")
    assert len(x.tables["kills"]) > 0
    ticks = [int(t) for t in x.tables["positions"]["tick"]]
    assert ticks == sorted(ticks)
