"""Priority, sessions, sticky focus, evidence, the profile and the session debrief
(ADR 0012, 0014, 0016, 0026, 0031)."""

from __future__ import annotations

import datetime as dt
import random
from pathlib import Path

import duckdb
import pytest
from pydantic import ValidationError
from rich.console import Console
from typer.testing import CliRunner

from cs_coach import cli, steam
from cs_coach.coach import params
from cs_coach.coach.content import Content, Impact, load_content
from cs_coach.coach.estimate import assess
from cs_coach.coach.evidence import load_evidence
from cs_coach.coach.focus import replay, rows_up_to, split_sessions
from cs_coach.coach.priority import prioritise
from cs_coach.coach.profile import MetricLine, Profile, build_profile, earlier_estimates, plan
from cs_coach.coach.reference import PlayerMatch, load_player_matches
from cs_coach.config import CONFIG_ENV_VAR, Config, save_config
from cs_coach.models.runner import rebuild
from cs_coach.render.terminal import render_profile, render_session
from tests.synth import SynthMatch, sid
from tests.test_coach import pmatch

# --- content --------------------------------------------------------------------------------


def test_packaged_metrics_have_drills_impact_and_evidence(tmp_path: Path) -> None:
    content = load_content()
    m = SynthMatch()
    m.add_round()
    m.write(tmp_path / "data")
    con = duckdb.connect(rebuild(tmp_path / "data", user_steamid=sid(1)).db_path, read_only=True)
    try:
        round_cols = {d[0] for d in con.execute("DESCRIBE fct_player_round").fetchall()}
    finally:
        con.close()
    for metric in content.metrics:
        assert metric.drills and metric.tips, metric.id
        assert {i.metric for i in content.impact} >= {metric.id}
        assert metric.evidence in round_cols, metric.id
        assert metric.evidence_note, metric.id


def _with(**changes: object) -> dict[str, object]:
    c = load_content()
    return c.model_dump() | changes


def test_content_rejects_broken_links() -> None:
    bad_drill = _with(drills=[])
    with pytest.raises(ValidationError, match="unknown drills"):
        Content.model_validate(bad_drill)
    with pytest.raises(ValidationError, match="one impact weight per band"):
        Content.model_validate(
            _with(impact=[{"metric": "traded_death_rate", "weights": [1.0], "rationale": "x"}])
        )
    with pytest.raises(ValidationError, match="unknown tips"):
        Content.model_validate(_with(tips=[]))
    with pytest.raises(ValidationError, match="unknown metric"):
        Content.model_validate(
            _with(impact=[{"metric": "nope", "weights": [1] * 7, "rationale": "x"}])
        )
    with pytest.raises(ValidationError, match="increasing"):
        Content.model_validate(_with(band_starts=[1000, 5000, 5000, 15000, 20000, 25000, 30000]))
    with pytest.raises(ValidationError, match="greater than or equal to 1"):
        Content.model_validate(
            _with(drills=[{"id": "x", "name": "x", "minutes": 0, "where": "x", "steps": "x"}])
        )
    with pytest.raises(ValidationError, match="between 0 and 1"):
        Impact(metric="x", weights=(1.5,), rationale="x")


def test_impact_weight_by_band() -> None:
    c = load_content()
    assert c.band_starts == (1000, 5000, 10000, 15000, 20000, 25000, 30000)  # Premier colours
    weights = next(i.weights for i in c.impact if i.metric == "moving_rifle_shot_rate")
    assert c.impact_weight("moving_rifle_shot_rate", 500) == weights[0]  # below the first start
    assert c.impact_weight("moving_rifle_shot_rate", 4999) == weights[0]
    assert c.impact_weight("moving_rifle_shot_rate", 5000) == weights[1]
    assert c.impact_weight("moving_rifle_shot_rate", 35000) == weights[-1]
    assert c.impact_weight("unknown", 1000) == 0.0


# --- histories of synthetic lobbies ---------------------------------------------------------


def _content(traded: float, util: float) -> Content:
    """The two metrics `pmatch` rows carry, with chosen impact weights and one rating band."""
    c = load_content()
    return Content(
        version="test",
        metrics=(c.metric("traded_death_rate"), c.metric("utility_damage_per_round")),
        drills=c.drills,
        tips=c.tips,
        band_starts=(0,),
        impact=(
            Impact(metric="traded_death_rate", weights=(traded,), rationale="test"),
            Impact(metric="utility_damage_per_round", weights=(util,), rationale="test"),
        ),
    )


def lobby(i: int, hours: float, *, traded: int, util: float = 110) -> list[PlayerMatch]:
    """One match: the user (player 1, 15 deaths) and 9 others around 10,000 rating, who trade
    about a quarter of their deaths and do about 5.5 grenade damage per round."""
    rng = random.Random(i)
    mid = f"{i:064x}"
    rows = [pmatch(mid, 1, 10000, user=True, hours=hours, traded=traded, deaths=15, util=util)]
    for p in range(2, 11):
        deaths = rng.randint(10, 20)
        rows.append(
            pmatch(
                mid,
                p,
                rng.randint(8000, 12000),
                hours=hours,
                traded=rng.binomialvariate(deaths, 0.25),
                deaths=deaths,
                util=rng.randint(20, 200),
                util_var=rng.uniform(20, 60),
            )
        )
    return rows


def history(*matches: tuple[float, int, float]) -> list[PlayerMatch]:
    """(hours since the first match, user's traded deaths of 15, user's grenade damage)."""
    rows: list[PlayerMatch] = []
    for i, (hours, traded, util) in enumerate(matches):
        rows += lobby(i, hours, traded=traded, util=util)
    return rows


def test_sessions_split_on_long_gaps() -> None:
    rows = history((0, 3, 110), (1, 3, 110), (2.5, 3, 110), (10, 3, 110), (30, 3, 110))
    sessions = split_sessions(rows)
    assert [len(s.match_ids) for s in sessions] == [3, 1, 1]
    assert [s.index for s in sessions] == [1, 2, 3]
    assert sessions[0].end == sessions[0].start + dt.timedelta(hours=2.5)
    assert len(rows_up_to(rows, sessions[1].match_ids[0])) == 40


def test_priority_is_gap_times_impact() -> None:
    rows = history(*[(h, 0, 110) for h in range(6)])
    content = _content(traded=0.5, util=1.0)
    a = assess(content, rows)
    assert a is not None
    p = {x.metric_id: x for x in prioritise(content, a)}
    traded = p["traded_death_rate"]
    assert traded.gap > 0.3  # never traded: far below the middle
    assert traded.priority == pytest.approx(traded.gap * 0.5)
    assert prioritise(content, a)[0].metric_id == "traded_death_rate"


def test_focus_is_sticky_until_clearly_overtaken() -> None:
    day = 24.0
    rows = history(
        (0, 0, 110),  # session 1: never traded, average grenades → focus on trading
        (1 * day, 0, 0),  # sessions 2-4: grenades collapse too, but trading was chosen < 7 days ago
        (2 * day, 0, 0),
        (3 * day, 0, 0),
        (8 * day, 0, 0),  # session 5: 8 days in, grenades now clearly bigger → switch
    )
    r = replay(_content(traded=0.5, util=1.0), rows)
    assert [
        (p.metric_id, p.since_session, p.until_session, p.ended_because) for p in r.periods
    ] == [
        ("traded_death_rate", 1, 5, "overtaken"),
        ("utility_damage_per_round", 5, None, None),
    ]
    assert r.focus is not None and r.focus.metric_id == "utility_damage_per_round"


def test_solved_focus_switches_at_once() -> None:
    day = 24.0
    rows = history((0, 0, 110), *[(day + i, 15, 40) for i in range(12)])
    r = replay(_content(traded=1.0, util=0.5), rows)
    first = r.periods[0]
    assert first.metric_id == "traded_death_rate"
    assert first.ended_because == "solved" and first.until_session == 2
    assert len(r.periods) == 2 and r.periods[1].metric_id == "utility_damage_per_round"


def test_no_focus_when_nothing_stands_out() -> None:
    rows = history(*[(h, 15, 300) for h in range(4)])  # always traded, lots of grenade damage
    r = replay(_content(traded=1.0, util=1.0), rows)
    assert r.periods == ()
    assert r.focus is None
    assert all(p.priority < params.MIN_FOCUS_PRIORITY for p in r.priorities)


def test_replay_is_deterministic() -> None:
    rows = history((0, 0, 110), (24, 0, 0), (200, 0, 0))
    shuffled = rows.copy()
    random.Random(4).shuffle(shuffled)
    content = _content(traded=0.5, util=1.0)
    assert replay(content, rows) == replay(content, shuffled)


# --- evidence and the debrief on synthetic demos -------------------------------------------


def _write_matches(data: Path) -> None:
    """Two sessions. The user (player 1, T) dies untraded every round; the other players' deaths
    are traded within the window."""
    for i, hours in enumerate([0, 30]):
        m = SynthMatch(match_id=f"{i + 1:x}" * 64, match_time=_T0 + dt.timedelta(hours=hours))
        for _ in range(3):
            r = m.add_round("CT")
            m.kill(r, 5, 2, 10)  # a teammate takes the opening duel
            m.kill(r, 10, 6, 1)  # user dies, nobody trades
            m.kill(r, 20, 7, 2)  # teammate dies ...
            m.kill(r, 22, 3, 7)  # ... and is traded
            m.kill(r, 30, 4, 8)  # enemy dies ...
            m.kill(r, 31, 9, 4)  # ... and is traded (9 is still alive)
        m.write(data)


_T0 = dt.datetime(2026, 2, 1, 18, 0, tzinfo=dt.UTC)


@pytest.fixture
def coach_db(tmp_path: Path) -> Path:
    _write_matches(tmp_path / "data")
    return rebuild(tmp_path / "data", user_steamid=sid(1)).db_path


def test_evidence_points_at_the_users_untraded_deaths(coach_db: Path) -> None:
    metric = load_content().metric("traded_death_rate")
    con = duckdb.connect(coach_db, read_only=True)
    try:
        ev = load_evidence(con, metric, ["2" * 64], 2)
        none = load_evidence(con, metric, [], 2)
    finally:
        con.close()
    assert none == ()
    assert len(ev) == 2
    assert {e.match_id for e in ev} == {"2" * 64}
    assert all(e.side == "T" and e.count == 1 for e in ev)
    assert all(e.round_time_s == pytest.approx(10) for e in ev)


def test_build_profile(coach_db: Path) -> None:
    con = duckdb.connect(coach_db, read_only=True)
    try:
        d = build_profile(con, load_content())
    finally:
        con.close()
    assert d is not None
    assert d.n_matches == 2 and d.n_sessions == 2
    assert [m.match_id for m in d.session] == ["2" * 64]
    assert d.session[0].result == "L" and d.session[0].rounds_lost == 3
    assert d.centre_rating == 10000 and d.is_user_rated
    assert d.metrics[0].priority >= d.metrics[-1].priority
    assert d.focus is not None
    assert d.focus.metric.metric_id == "traded_death_rate"
    assert d.focus.metric.session_raw == 0
    assert d.focus.tips and d.focus.drills and d.focus.evidence
    assert d.focus.target == pytest.approx(d.focus.metric.reference_mean)
    assert Profile.model_validate_json(d.model_dump_json()) == d


def test_terminal_profile(coach_db: Path) -> None:
    con = duckdb.connect(coach_db, read_only=True)
    try:
        d = build_profile(con, load_content())
    finally:
        con.close()
    assert d is not None
    console = Console(record=True, width=100)
    render_profile(d, console)
    out = console.export_text()
    assert "Your profile" in out and "over 2 sessions" in out
    assert "Last session (3 Feb): Synth L 0-3" in out
    assert "This week's focus: Deaths your team traded" in out
    assert "demo_gototick" in out
    assert "In your next matches" in out and "Practice" in out
    assert "Goal:" in out
    assert "All your stats" in out and "too early to tell" in out
    assert "Your focus so far" in out and "since 1 Feb: now" in out
    assert d.content_version in out


def test_terminal_session(coach_db: Path) -> None:
    con = duckdb.connect(coach_db, read_only=True)
    try:
        d = build_profile(con, load_content())
    finally:
        con.close()
    assert d is not None
    console = Console(record=True, width=100)
    render_session(d, console)
    out = console.export_text()
    assert "Your last session: 1 match (Synth L 0-3)" in out
    assert "This session" in out and "Your usual" in out
    assert "Your focus: Deaths your team traded" in out
    assert "demo_gototick" in out and "Goal:" in out
    assert "Practice" not in out  # the plan lives in the profile
    assert "cs-coach profile" in out


def _metric_line(metric_id: str, priority: float, standing: float | None) -> MetricLine:
    return MetricLine(
        metric_id=metric_id,
        name=metric_id,
        unit="",
        kind="rate",
        direction="higher",
        estimate=0.5,
        raw=0.5,
        session_raw=None,
        reference_mean=0.5,
        percentile=standing,
        standing=standing,
        is_early=False,
        priority=priority,
    )


def test_plan_up_next_and_strengths() -> None:
    lines = [
        _metric_line("focus", 0.20, 0.10),
        _metric_line("second", 0.10, 0.20),
        _metric_line("third", 0.05, 0.30),
        _metric_line("fourth", 0.03, 0.40),
        _metric_line("tiny", 0.01, 0.45),  # not worth a mention
        _metric_line("good", 0.0, 0.65),
        _metric_line("great", 0.0, 0.90),
        _metric_line("best", 0.0, 0.95),
        _metric_line("also_good", 0.0, 0.70),
        _metric_line("unknown", 0.0, None),
    ]
    up_next, strengths = plan(lines, "focus")
    assert [x.metric_id for x in up_next] == ["second", "third"]  # N_UP_NEXT = 2
    assert [x.metric_id for x in strengths] == ["best", "great", "also_good"]  # N_STRENGTHS = 3
    assert [x.metric_id for x in plan(lines[1:5], None)[0]] == ["second", "third"]
    assert plan(lines[4:5], None) == ((), ())


def test_metric_trend_compares_with_ten_matches_ago() -> None:
    content = _content(traded=1.0, util=1.0)
    n = params.PROFILE_TREND_MATCHES
    # Never traded for a while, then always traded for the last 10 matches.
    rows = history(*[(h, 0, 110) for h in range(n)], *[(n + h, 15, 110) for h in range(n)])
    then = earlier_estimates(content, rows)
    now = assess(content, rows)
    assert then is not None and now is not None
    by_id = {e.metric_id: e for e in now.estimates}
    traded_now, traded_then = by_id["traded_death_rate"], then["traded_death_rate"]
    assert traded_now.standing is not None and traded_then.standing is not None
    assert traded_now.standing - traded_then.standing >= params.TREND_STANDING_DELTA
    # The earlier point is exactly the matches before the last 10.
    assert earlier_estimates(content, rows[: 10 * (n + 1)]) is not None
    assert earlier_estimates(content, rows[: 10 * n]) is None  # not more than 10 matches yet


def test_cli_debrief(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_path = tmp_path / "settings" / "config.toml"
    monkeypatch.setenv(CONFIG_ENV_VAR, str(config_path))
    monkeypatch.setenv("COLUMNS", "120")
    save_config(Config(data_dir=tmp_path / "data"), config_path)
    account = steam.SteamAccount(sid(1), "acct", "Player", most_recent=True)
    monkeypatch.setattr(cli.steam, "detect", lambda: steam.SteamDetection(account=account))
    runner = CliRunner()

    empty = runner.invoke(cli.app, ["debrief"])
    assert empty.exit_code == 0 and "No stats yet" in empty.output

    _write_matches(tmp_path / "data")
    rebuild(tmp_path / "data", user_steamid=sid(2))  # built for someone else: debrief rebuilds
    result = runner.invoke(cli.app, ["debrief"])
    assert result.exit_code == 0, result.output
    assert "Stats updated" in result.output
    assert "Your focus: Deaths your team traded" in result.output
    assert "Coaching the Steam account Player" in result.output

    profile = runner.invoke(cli.app, ["profile"])
    assert profile.exit_code == 0, profile.output
    assert "Your profile" in profile.output and "This week's focus" in profile.output

    monkeypatch.setattr(cli.steam, "detect", steam.SteamDetection)
    unknown = runner.invoke(cli.app, ["debrief"])
    assert unknown.exit_code == 1 and "which player is you" in unknown.output


# --- Competitive matches (ADR 0029) --------------------------------------------------------


@pytest.fixture
def with_competitive(tmp_path: Path) -> Path:
    """The two Premier matches, then a Competitive one in the latest session. Its lobby has skill
    groups (here 3-7), which must not be read as CS Ratings; the user has no skill group yet."""
    data = tmp_path / "data"
    _write_matches(data)
    m = SynthMatch(
        match_id="c" * 64,
        match_time=_T0 + dt.timedelta(hours=31),
        rank_type=12,
        ratings={1: 0} | {p: 3 + p % 5 for p in range(2, 11)},
    )
    for _ in range(3):
        r = m.add_round("CT")
        m.kill(r, 10, 6, 1)
    m.write(data)
    return rebuild(data, user_steamid=sid(1)).db_path


def test_competitive_counts_for_the_user_not_the_reference(with_competitive: Path) -> None:
    content = load_content()
    con = duckdb.connect(with_competitive, read_only=True)
    try:
        staged = con.execute(
            "SELECT steamid, mode, rating, skill_group FROM stg_player_matches "
            "WHERE match_id = ? ORDER BY steamid",
            ["c" * 64],
        ).fetchall()
        rows = load_player_matches(con, content)
        d = build_profile(con, content)
    finally:
        con.close()

    assert staged[0] == (sid(1), "competitive", None, None)  # 0 = no skill group yet
    assert staged[1] == (sid(2), "competitive", None, 5)
    comp = [r for r in rows if r.match_id == "c" * 64]
    assert comp and all(r.mode == "competitive" and r.rating is None for r in comp)

    assert d is not None
    assert d.n_matches == 3  # the user's Competitive match counts ...
    assert d.centre_rating == 10000 and d.is_user_rated  # ... but the centre is from Premier
    a = assess(content, rows)
    premier_only = assess(content, [r for r in rows if r.match_id != "c" * 64 or r.is_user])
    assert a is not None and premier_only is not None
    assert a.reference_ess == premier_only.reference_ess
    assert [m.mode for m in d.session] == ["premier", "competitive"]

    console = Console(record=True, width=120)
    render_profile(d, console)
    assert "Synth (Competitive) L 0-3" in console.export_text()
