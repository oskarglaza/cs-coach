"""Every player's per-match numbers agree with CS Demo Manager's analyser (csda), an independent
parser, on all ingested demos (ADR 0024).

csda is a developer tool, never a runtime dependency. Runs only on the author's machine: set
CS_COACH_TEST_DATA_DIR to the data folder, and either put the csda binary at bin/csda or point
CS_COACH_CSDA at it. CS_COACH_TEST_STEAMID, if set, only labels the user's rows as "you".

Kills, deaths and damage use csda's own totals, where its definitions are ours. Assists, KAST
and trades are rebuilt from csda's kill list with our rules (ADR 0021, spike 0001), because
csda defines them differently: a 5 s trade window, assists on teammates' deaths and team kills,
and deaths after the round end counting against survival.

csda's output stays in pytest's temporary folder: it holds other players' SteamIDs and names
(D18).
"""

from __future__ import annotations

import json
import os
import subprocess
from collections import defaultdict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
import pytest

from cs_coach.ingest.manifest import manifest_path
from cs_coach.models import params
from cs_coach.models.runner import rebuild

DATA = os.environ.get("CS_COACH_TEST_DATA_DIR")
STEAMID = os.environ.get("CS_COACH_TEST_STEAMID")
CSDA = Path(os.environ.get("CS_COACH_CSDA") or Path(__file__).parents[1] / "bin" / "csda")

pytestmark = pytest.mark.skipif(
    not (DATA and CSDA.is_file()), reason="needs the author's demos and the csda binary"
)

ADR_TOLERANCE = 0.1  # csda's damage total matches ours exactly; this only absorbs rounding


@dataclass
class Reference:
    """One player's numbers in one match, from csda."""

    kills: int = 0
    deaths: int = 0
    assists: int = 0
    damage: int = 0
    traded_deaths: int = 0
    trade_kills: int = 0
    kast_rounds: set[int] = field(default_factory=set[int])
    died_in_round: set[int] = field(default_factory=set[int])


def _is_enemy_kill(k: dict[str, Any]) -> bool:
    killer, victim = int(k["killerSteamId"]), int(k["victimSteamId"])
    return killer != 0 and killer != victim and k["killerSide"] != k["victimSide"]


def _is_disconnect(k: dict[str, Any]) -> bool:
    return k["weaponName"].lower() == "world" and k["killerSteamId"] == k["victimSteamId"]


def reference(match: dict[str, Any], window_s: float) -> dict[int, Reference]:
    """Per-player numbers from csda's output, with our definitions where csda's differ."""
    refs: dict[int, Reference] = defaultdict(Reference)
    for sid, p in match["players"].items():
        ref = refs[int(sid)]
        ref.kills = p["killCount"]
        ref.deaths = p["deathCount"]
        ref.damage = p["healthDamage"]

    end_tick = {r["number"]: r["endTick"] for r in match["rounds"]}
    window = round(match["tickrate"] * window_s)
    kills: list[dict[str, Any]] = match["kills"]
    enemy = [k for k in kills if _is_enemy_kill(k)]

    for k in kills:
        # leaving the server shows up as a 'World' self-kill, which isn't a death (ADR 0024)
        if _is_disconnect(k):
            continue
        if k["tick"] <= end_tick[k["roundNumber"]]:
            refs[int(k["victimSteamId"])].died_in_round.add(k["roundNumber"])

    for k in enemy:
        killer, victim = int(k["killerSteamId"]), int(k["victimSteamId"])
        rnd = k["roundNumber"]
        refs[killer].kast_rounds.add(rnd)
        assister = int(k["assisterSteamId"] or 0)
        if assister and k["assisterSide"] != k["victimSide"]:
            refs[assister].assists += 1
            refs[assister].kast_rounds.add(rnd)
        # traded: the killer dies to the victim's team within the window (may cross the round end)
        if any(
            int(t["victimSteamId"]) == killer
            and t["killerSide"] == k["victimSide"]
            and k["tick"] < t["tick"] <= k["tick"] + window
            for t in enemy
        ):
            refs[victim].traded_deaths += 1
            refs[victim].kast_rounds.add(rnd)
        # trade kill: this victim had killed one of the killer's teammates within the window
        if any(
            int(t["killerSteamId"]) == victim
            and t["victimSide"] == k["killerSide"]
            and k["tick"] - window <= t["tick"] < k["tick"]
            for t in enemy
        ):
            refs[killer].trade_kills += 1
    return refs


def _run_csda(demo: Path, out_dir: Path) -> Path:
    out_dir.mkdir()
    subprocess.run(  # D1's no-shelling-out rule is for the app; this is a developer test
        [str(CSDA), f"-demo-path={demo}", f"-output={out_dir}", "-format=json", "-minify"],
        check=True,
        capture_output=True,
    )
    (out,) = out_dir.glob("*.json")
    return out


@pytest.fixture(scope="module")
def csda_matches(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """csda's output for every ingested demo, by our match_id."""
    assert DATA
    con = duckdb.connect()
    try:
        rows = con.execute(
            "SELECT match_id, path FROM read_parquet(?) WHERE status = 'ingested' ORDER BY path",
            [manifest_path(Path(DATA)).as_posix()],
        ).fetchall()
    finally:
        con.close()
    rows = [r for r in rows if Path(r[1]).exists()]  # demos can be moved after they're read
    assert rows, "no ingested demos in the data folder"
    root = tmp_path_factory.mktemp("csda")
    with ThreadPoolExecutor(max_workers=4) as pool:
        outs = pool.map(lambda r: _run_csda(Path(r[1]), root / r[0]), rows)
        return {
            match_id: json.loads(out.read_text(encoding="utf-8"))
            for (match_id, _), out in zip(rows, outs, strict=True)
        }


@pytest.fixture(scope="module")
def ours(tmp_path_factory: pytest.TempPathFactory) -> Iterator[duckdb.DuckDBPyConnection]:
    assert DATA
    report = rebuild(Path(DATA), user_steamid=None, target=tmp_path_factory.mktemp("db") / "c.db")
    con = duckdb.connect(report.db_path, read_only=True)
    yield con
    con.close()


def test_matches_csda(
    csda_matches: dict[str, dict[str, Any]], ours: duckdb.DuckDBPyConnection
) -> None:
    user = int(STEAMID) if STEAMID else None
    problems: list[str] = []
    n_players = 0
    for match_id, match in csda_matches.items():
        n_rounds = len(match["rounds"])
        (our_rounds,) = ours.execute(
            "SELECT count(*) FROM stg_rounds WHERE match_id = ?", [match_id]
        ).fetchone() or (0,)
        where = f"match {match_id[:8]} ({match['mapName']})"
        if our_rounds != n_rounds:
            problems.append(f"{where}: {our_rounds} rounds, csda {n_rounds}")
            continue

        refs = reference(match, params.TRADE_WINDOW_S)
        rows = ours.execute(
            "SELECT steamid, n_rounds, n_kills, n_deaths, n_assists, damage, adr, "
            "n_traded_deaths, n_trade_kills FROM fct_player_match WHERE match_id = ? "
            "ORDER BY steamid",
            [match_id],
        ).fetchall()
        kast = defaultdict[int, set[int]](set)
        for sid, rnd in ours.execute(
            "SELECT steamid, round_num FROM fct_player_round WHERE match_id = ? AND is_kast",
            [match_id],
        ).fetchall():
            kast[sid].add(rnd)
        played = defaultdict[int, set[int]](set)
        for sid, rnd in ours.execute(
            "SELECT steamid, round_num FROM fct_player_round WHERE match_id = ?", [match_id]
        ).fetchall():
            played[sid].add(rnd)

        if {r[0] for r in rows} != {int(s) for s in match["players"]}:
            problems.append(f"{where}: the players differ from csda's")
        for i, (sid, rounds, kills, deaths, assists, damage, adr, traded, trade_k) in enumerate(
            rows, start=1
        ):
            ref = refs[sid]
            who = f"{where}, {'you' if sid == user else f'player {i}'}"
            n_players += 1
            checks = {
                "kills": (kills, ref.kills),
                "deaths": (deaths, ref.deaths),
                "assists": (assists, ref.assists),
                "damage": (damage, ref.damage),
                "traded deaths": (traded, ref.traded_deaths),
                "trade kills": (trade_k, ref.trade_kills),
                # a player who left only played some rounds: survival only counts in those
                "KAST rounds": (
                    sorted(kast[sid]),
                    sorted((ref.kast_rounds | (played[sid] - ref.died_in_round)) & played[sid]),
                ),
            }
            for name, (got, want) in checks.items():
                if got != want:
                    problems.append(f"{who}: {name} {got}, csda {want}")
            # csda divides by every round of the match; we divide by rounds played
            their_adr = match["players"][str(sid)]["averageDamagePerRound"]
            if rounds == n_rounds and abs(adr - their_adr) > ADR_TOLERANCE:
                problems.append(f"{who}: ADR {adr:.1f}, csda {their_adr:.1f}")

    assert n_players, "no players compared"
    assert not problems, f"{len(problems)} differences:\n" + "\n".join(problems)
