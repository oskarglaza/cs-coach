"""Metric logic on synthetic matches: each test builds the situation it checks (CLAUDE.md)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import duckdb
import pytest

from cs_coach.models import registry
from cs_coach.models.runner import NothingToBuild, db_path, rebuild
from tests.synth import CT, SynthMatch, T, sid

USER = 1  # player 1 is "the user" in these tests (starts on T)


@contextmanager
def built(
    m: SynthMatch, tmp_path: Path, user: int | None = USER
) -> Iterator[duckdb.DuckDBPyConnection]:
    data = tmp_path / "data"
    m.write(data)
    report = rebuild(data, user_steamid=sid(user) if user else None)
    con = duckdb.connect(report.db_path, read_only=True)
    try:
        yield con
    finally:
        con.close()


def row(con: duckdb.DuckDBPyConnection, sql: str, *params: Any) -> dict[str, Any]:
    cur = con.execute(sql, list(params))
    names = [d[0] for d in cur.description or []]
    rows = cur.fetchall()
    assert len(rows) == 1, rows
    return dict(zip(names, rows[0], strict=True))


def pm(con: duckdb.DuckDBPyConnection, player: int) -> dict[str, Any]:
    return row(con, "SELECT * FROM fct_player_match WHERE steamid = ?", sid(player))


def kill_row(con: duckdb.DuckDBPyConnection, victim: int) -> dict[str, Any]:
    return row(con, "SELECT * FROM int_kills WHERE victim_steamid = ?", sid(victim))


# --- registry -----------------------------------------------------------------------------


def test_every_sql_file_is_registered_and_exists() -> None:
    sql_root = Path(str(registry.MODELS[0].sql_file())).parents[1]
    on_disk = {p.stem for p in sql_root.glob("*/*.sql")}
    assert on_disk == {m.name for m in registry.MODELS}
    assert len(on_disk) == len(registry.MODELS)


def test_models_only_read_models_built_before_them() -> None:
    names = [m.name for m in registry.MODELS]
    for i, model in enumerate(registry.MODELS):
        code = re.sub(r"--[^\n]*", "", model.sql())  # names in comments don't count
        used = set(re.findall(r"\b((?:stg|int|fct)_\w+)\b", code)) - {model.name}
        later = used & set(names[i:])
        assert not later, f"{model.name} reads {later}, which are built after it"
        unknown = used - set(names)
        assert not unknown, f"{model.name} reads unknown models {unknown}"


def test_layers_are_in_order() -> None:
    order = {"stg": 0, "int": 1, "fct": 2}
    layers = [order[m.layer] for m in registry.MODELS]
    assert layers == sorted(layers)


# --- runner -------------------------------------------------------------------------------


def test_nothing_to_build_without_demos(tmp_path: Path) -> None:
    with pytest.raises(NothingToBuild):
        rebuild(tmp_path, user_steamid=None)


def test_failed_rebuild_keeps_the_previous_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    m = SynthMatch()
    m.add_round()
    data = tmp_path / "data"
    m.write(data)
    rebuild(data, user_steamid=None)
    before = db_path(data).read_bytes()

    real_sql = registry.Model.sql

    def sql(self: registry.Model) -> str:
        return "SELECT * FROM no_such_table" if self.name == "fct_player_match" else real_sql(self)

    monkeypatch.setattr(registry.Model, "sql", sql)
    with pytest.raises(RuntimeError, match="fct_player_match"):
        rebuild(data, user_steamid=None)
    assert db_path(data).read_bytes() == before


def test_rebuild_is_deterministic(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.kill(r, 10, 6, 1)
    m.kill(r, 11, 2, 6)
    m.write(tmp_path / "data")

    def snapshot(target: Path) -> list[Any]:
        rebuild(tmp_path / "data", user_steamid=sid(USER), target=target)
        con = duckdb.connect(target, read_only=True)
        try:
            return con.execute("SELECT * FROM fct_player_round ORDER BY ALL").fetchall()
        finally:
            con.close()

    assert snapshot(tmp_path / "a.duckdb") == snapshot(tmp_path / "b.duckdb")


# --- staging ------------------------------------------------------------------------------


def test_rounds_are_assembled_and_warmup_dropped(tmp_path: Path) -> None:
    m = SynthMatch()
    r1, r2 = m.add_round("T"), m.add_round("CT")
    with built(m, tmp_path) as con:
        rounds = con.execute(
            "SELECT round_num, start_tick, freeze_end_tick, buytime_end_tick, end_tick, "
            "winner_side FROM stg_rounds ORDER BY 1"
        ).fetchall()
        n_econ = con.execute(
            "SELECT count(*) FROM stg_player_round_economy WHERE snapshot = 'buytime_end'"
        ).fetchall()[0][0]
    assert rounds == [
        (1, r1.start_tick, r1.freeze_end_tick, r1.buytime_end_tick, r1.end_tick, "T"),
        (2, r2.start_tick, r2.freeze_end_tick, r2.buytime_end_tick, r2.end_tick, "CT"),
    ]
    assert n_econ == 2 * 10  # the warm-up buy time snapshot is not round 1's


def test_user_flag_comes_from_the_setting(tmp_path: Path) -> None:
    m = SynthMatch(ratings={USER: 0, 6: 12345})
    m.add_round()
    with built(m, tmp_path) as con:
        users = con.execute("SELECT steamid FROM stg_player_matches WHERE is_user").fetchall()
        assert users == [(sid(USER),)]
        assert pm(con, USER)["rating"] is None  # 0 in the demo = unrated
        assert pm(con, 6)["rating"] == 12345


def test_damage_is_capped_at_remaining_health(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.damage(r, 5, USER, 6, dmg_health=27, health_after=73)
    m.damage(r, 6, USER, 6, dmg_health=448, health_after=0, weapon="awp")  # AWP on 73 HP
    m.kill(r, 6, USER, 6, weapon="awp")
    m.damage(r, 7, 7, USER, dmg_health=30, health_after=70)
    with built(m, tmp_path) as con:
        assert pm(con, USER)["damage"] == 100
        assert pm(con, USER)["adr"] == 100.0
        assert pm(con, 7)["damage"] == 30


def test_team_damage_does_not_count(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.damage(r, 5, USER, 2, dmg_health=40, health_after=60)
    with built(m, tmp_path) as con:
        assert pm(con, USER)["damage"] == 0


# --- kills, trades and openings -----------------------------------------------------------


def test_death_avenged_within_4_s_is_traded(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.kill(r, 10.0, 6, USER)  # CT 6 kills the user
    m.kill(r, 13.9, 2, 6)  # T 2 kills 6 3.9 s later: a trade
    with built(m, tmp_path) as con:
        death = kill_row(con, USER)
        assert death["is_traded_death"]
        assert kill_row(con, 6)["is_trade_kill"]
        assert pm(con, USER)["n_traded_deaths"] == 1
        assert pm(con, USER)["traded_death_rate"] == 1.0
        assert pm(con, USER)["n_kast_rounds"] == 1  # traded counts for KAST
        assert pm(con, 2)["n_trade_kills"] == 1


def test_death_avenged_after_4_s_is_not_traded(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.kill(r, 10.0, 6, USER)
    m.kill(r, 14.5, 2, 6)
    with built(m, tmp_path) as con:
        assert not kill_row(con, USER)["is_traded_death"]
        assert not kill_row(con, 6)["is_trade_kill"]
        assert pm(con, USER)["n_kast_rounds"] == 0


def test_trade_must_kill_the_killer(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.kill(r, 10.0, 6, USER)
    m.kill(r, 11.0, 2, 7)  # kills a different CT
    with built(m, tmp_path) as con:
        assert not kill_row(con, USER)["is_traded_death"]


def test_opening_duel_by_side(tmp_path: Path) -> None:
    m = SynthMatch(halftime=1)
    r1, r2 = m.add_round(), m.add_round()
    m.kill(r1, 5, USER, 6)  # round 1: user on T wins the opening duel
    m.kill(r1, 8, 7, 2)
    m.kill(r2, 5, 6, USER)  # round 2: user on CT loses it
    with built(m, tmp_path) as con:
        p = pm(con, USER)
        assert (p["n_opening_attempts"], p["n_opening_wins"]) == (2, 1)
        assert (p["n_opening_attempts_t"], p["n_opening_wins_t"]) == (1, 1)
        assert (p["n_opening_attempts_ct"], p["n_opening_wins_ct"]) == (1, 0)
        assert p["opening_win_rate"] == 0.5
        assert pm(con, 2)["n_opening_attempts"] == 0  # died second


def test_world_death_counts_as_a_death_but_not_an_enemy_kill(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.kill(r, 50, None, USER)  # bomb explosion
    with built(m, tmp_path) as con:
        p = pm(con, USER)
        assert (p["n_deaths"], p["n_deaths_to_enemies"]) == (1, 0)
        assert p["traded_death_rate"] is None  # no deaths to enemies
        assert p["n_kast_rounds"] == 0  # didn't survive
        assert con.execute("SELECT count(*) FROM int_kills").fetchall()[0][0] == 0


def test_leaving_the_server_is_not_a_death(tmp_path: Path) -> None:
    m = SynthMatch()
    r1 = m.add_round()
    r2 = m.add_round(length_s=60)
    m.disconnect(r1, 20, USER)  # left mid-round (and came back)
    m.disconnect(r2, 65, 2)  # left after the last round
    m.kill(r2, 30, None, 3)  # a real world death (bomb, fall) still counts
    with built(m, tmp_path) as con:
        p = pm(con, USER)
        assert p["n_deaths"] == 0
        assert p["n_kast_rounds"] == 2  # survived round 1: leaving isn't dying
        assert pm(con, 2)["n_deaths"] == 0
        assert pm(con, 3)["n_deaths"] == 1
        assert con.execute("SELECT count(*) FROM stg_kills").fetchall()[0][0] == 1


def test_team_kill_is_not_a_kill_or_an_opening(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.kill(r, 5, USER, 2)  # team kill
    m.kill(r, 8, 6, 3)
    with built(m, tmp_path) as con:
        assert pm(con, USER)["n_kills"] == 0
        assert pm(con, 6)["n_opening_wins"] == 1
        assert pm(con, 2)["n_deaths"] == 1


def test_death_after_round_end_still_counts_as_survived_for_kast(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round(length_s=60)
    m.add_round()
    m.kill(r, 62, 6, USER)  # after the round ended
    with built(m, tmp_path) as con:
        p = pm(con, USER)
        assert p["n_deaths"] == 1
        assert p["n_kast_rounds"] == 2


def test_death_after_the_last_round_ended_does_not_count(tmp_path: Path) -> None:
    """The bomb that won the match kills a player a few ticks later: the match is already over
    (csda doesn't count it either)."""
    m = SynthMatch()
    m.add_round()
    last = m.add_round("T", length_s=60)
    m.kill(last, 60.2, None, 6, weapon="planted_c4")
    m.kill(last, 30, USER, 7)
    with built(m, tmp_path) as con:
        assert pm(con, 6)["n_deaths"] == 0
        assert pm(con, 7)["n_deaths"] == 1


def test_hit_on_a_rounds_first_tick_belongs_to_the_round_before(tmp_path: Path) -> None:
    """A hit just before the respawn shares its tick with the next round's start. Counting it in
    the new round would make the victim's first real hit there look smaller."""
    m = SynthMatch()
    r1, r2 = m.add_round(), m.add_round()
    on_start_s = (r2.start_tick - r1.freeze_end_tick) / m.tickrate
    m.damage(r1, on_start_s, 7, USER, dmg_health=4, health_after=96)
    m.damage(r2, 5, 6, USER, dmg_health=26, health_after=74)
    with built(m, tmp_path) as con:
        hits = con.execute(
            "SELECT round_num, damage FROM stg_damages WHERE victim_steamid = ? ORDER BY tick",
            [sid(USER)],
        ).fetchall()
    assert hits == [(1, 4), (2, 26)]


def test_surrender_in_freeze_time_is_a_round(tmp_path: Path) -> None:
    """As on the scoreboard (and in csda): the round counts, and its freeze time ends with it."""
    m = SynthMatch()
    m.add_round("T")
    last = m.add_round("T", surrender_at_s=7.5)
    with built(m, tmp_path) as con:
        rounds = con.execute(
            "SELECT round_num, freeze_end_tick, end_tick, end_reason FROM stg_rounds ORDER BY 1"
        ).fetchall()
        assert pm(con, USER)["n_rounds"] == 2
    assert rounds[-1] == (2, last.end_tick, last.end_tick, "ct_surrender")


def test_assist_on_a_teammates_death_is_not_an_assist(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.kill(r, 5, 6, 2, assister=USER)  # user damaged teammate 2, who then died to CT 6
    m.kill(r, 9, 3, 7, assister=USER, flash_assist=True)
    with built(m, tmp_path) as con:
        p = pm(con, USER)
        assert (p["n_assists"], p["n_flash_assists"]) == (1, 1)


def test_headshot_rate(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.kill(r, 5, USER, 6, headshot=True)
    m.kill(r, 6, USER, 7)
    m.kill(r, 7, USER, 8, headshot=True)
    m.kill(r, 8, USER, 9, headshot=True)
    with built(m, tmp_path) as con:
        assert pm(con, USER)["headshot_rate"] == 0.75


def test_trade_opportunities_only_while_alive(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.kill(r, 5, 6, 2)  # teammate dies, user alive: a chance to trade
    m.kill(r, 10, 6, USER)
    m.kill(r, 15, 6, 3)  # user already dead: not a chance
    with built(m, tmp_path) as con:
        assert pm(con, USER)["n_trade_opportunities"] == 1
        assert pm(con, 4)["n_trade_opportunities"] == 3


# --- round state (ADR 0013) ---------------------------------------------------------------


def test_death_at_man_advantage_and_unused_utility(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.kill(r, 5, USER, 6)  # 5v4 for T
    m.holds(r, USER, ["AK-47", "Flashbang", "Smoke Grenade"])
    m.kill(r, 9, 7, USER)  # user dies with 5 T alive vs 4 CT, holding two grenades
    with built(m, tmp_path) as con:
        state = row(con, "SELECT * FROM int_kill_state WHERE victim_steamid = ?", sid(USER))
        assert (state["n_alive_t"], state["n_alive_ct"]) == (5, 4)
        assert (state["n_alive_own"], state["n_alive_enemy"]) == (5, 4)
        assert state["victim_n_grenades"] == 2
        p = pm(con, USER)
        assert p["n_deaths_at_advantage"] == 1
        assert p["unused_utility_death_rate"] == 1.0
        assert pm(con, 6)["n_deaths_at_advantage"] == 0  # 5v5 when 6 died


# --- utility and aim ----------------------------------------------------------------------


def test_utility_counts_flashes_and_moving_shots(tmp_path: Path) -> None:
    m = SynthMatch()
    r = m.add_round()
    m.grenade(r, 3, USER, "flashbang_detonate", entity=11)
    m.blind(r, 3, USER, 6, duration_s=2.5)
    m.blind(r, 3, USER, 7, duration_s=0.4)  # too short to count
    m.blind(r, 3, USER, 2, duration_s=1.5)  # a teammate
    m.grenade(r, 4, USER, "smokegrenade_detonate", entity=12)
    m.grenade(r, 5, USER, "hegrenade_detonate", entity=13)
    m.damage(r, 5, USER, 6, dmg_health=40, health_after=60, weapon="hegrenade")
    m.shot(r, 6, USER, weapon="weapon_ak47", speed=200)
    m.shot(r, 7, USER, weapon="weapon_ak47", speed=10)
    m.shot(r, 8, USER, weapon="weapon_glock", speed=200)  # not a rifle
    with built(m, tmp_path) as con:
        p = pm(con, USER)
        assert (p["n_grenades_thrown"], p["n_flashes"], p["n_smokes"], p["n_he"]) == (3, 1, 1, 1)
        assert (p["n_enemies_flashed"], p["n_teammates_flashed"]) == (1, 1)
        assert p["utility_damage"] == 40
        assert (p["n_rifle_shots"], p["n_rifle_shots_moving"]) == (2, 1)
        assert p["moving_rifle_shot_rate"] == 0.5


# --- rounds played ------------------------------------------------------------------------


def test_rounds_played_skip_rounds_a_player_missed(tmp_path: Path) -> None:
    m = SynthMatch(halftime=1)
    m.add_round("T")
    m.add_round("T")
    m.add_round("CT")
    m.absent = {(2, USER), (3, USER)}  # disconnected after round 1
    with built(m, tmp_path) as con:
        p = pm(con, USER)
        assert (p["n_rounds"], p["n_rounds_t"], p["n_rounds_ct"]) == (1, 1, 0)
        assert (p["n_rounds_won"], p["n_rounds_lost"]) == (1, 0)
        assert pm(con, 2)["n_rounds"] == 3
        sides = con.execute(
            "SELECT side FROM fct_player_round WHERE steamid = ? ORDER BY round_num", [sid(2)]
        ).fetchall()
        assert sides == [("T",), ("CT",), ("CT",)]


def test_no_user_setting_means_nobody_is_the_user(tmp_path: Path) -> None:
    m = SynthMatch()
    m.add_round()
    with built(m, tmp_path, user=None) as con:
        assert con.execute("SELECT count(*) FROM fct_player_match WHERE is_user").fetchall() == [
            (0,)
        ]


def test_sides_follow_team_numbers() -> None:
    m = SynthMatch(halftime=12)
    assert (m.team(1, 12), m.team(1, 13), m.team(6, 13)) == (T, CT, T)
    assert CT == 3
