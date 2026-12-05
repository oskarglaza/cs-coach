"""Coaching core: content registry, reference pool and shrinkage (ADR 0010, 0011, 0015, 0025)."""

from __future__ import annotations

import datetime as dt
import math
import random
import shutil
from pathlib import Path

import duckdb
import pytest
from pydantic import ValidationError

from cs_coach.coach import params
from cs_coach.coach.content import Content, MetricDef, content_root, load_content, read_content
from cs_coach.coach.estimate import assess, estimate_metric
from cs_coach.coach.reference import (
    PlayerMatch,
    build_reference,
    current_centre,
    kernel_weight,
    load_player_matches,
    match_centre,
    user_rows,
)
from cs_coach.coach.shrinkage import (
    BetaPrior,
    MeanObs,
    NormalPrior,
    RateObs,
    fit_beta,
    fit_normal,
    kish_ess,
    regularized_beta,
)
from cs_coach.models.runner import rebuild
from tests.synth import SynthMatch, sid

T0 = dt.datetime(2026, 1, 1, 20, 0, tzinfo=dt.UTC)


# --- content --------------------------------------------------------------------------------


def test_packaged_content_loads_with_a_short_version() -> None:
    content = load_content()
    assert {m.id for m in content.metrics} >= {"traded_death_rate", "utility_damage_per_round"}
    assert len(content.version) == 12
    assert content.version == read_content(content_root()).version


def test_content_version_changes_when_a_file_changes(tmp_path: Path) -> None:
    root = tmp_path / "content"
    shutil.copytree(Path(str(content_root())), root)
    before = read_content(root).version
    with (root / "metrics.toml").open("a", encoding="utf-8") as f:
        f.write("\n# a comment is still a change\n")
    assert read_content(root).version != before


def test_content_version_ignores_line_endings(tmp_path: Path) -> None:
    root = tmp_path / "content"
    shutil.copytree(Path(str(content_root())), root)
    before = read_content(root).version
    toml = root / "metrics.toml"
    toml.write_bytes(toml.read_bytes().replace(b"\n", b"\r\n"))
    assert read_content(root).version == before


def _metric(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "id": "x_rate",
        "name": "X",
        "unit": "%",
        "kind": "rate",
        "direction": "higher",
        "numerator": "n_a",
        "denominator": "n_b",
        "beginner": "b",
        "advanced": "a",
    }
    return base | overrides


def test_rates_need_count_columns_and_continuous_metrics_are_per_round() -> None:
    MetricDef.model_validate(_metric())
    with pytest.raises(ValidationError, match="n_\\* counts"):
        MetricDef.model_validate(_metric(numerator="damage"))
    with pytest.raises(ValidationError, match="per round"):
        MetricDef.model_validate(_metric(kind="continuous", numerator="damage", denominator="n_b"))


def test_metric_ids_are_unique() -> None:
    with pytest.raises(ValidationError, match="more than once"):
        Content.model_validate({"version": "v", "metrics": [_metric(), _metric()]})


def test_every_metric_reads_columns_that_exist(tmp_path: Path) -> None:
    m = SynthMatch()
    m.add_round()
    m.write(tmp_path / "data")
    report = rebuild(tmp_path / "data", user_steamid=sid(1))
    con = duckdb.connect(report.db_path, read_only=True)
    try:
        match_cols = {d[0] for d in con.execute("DESCRIBE fct_player_match").fetchall()}
        round_cols = {d[0] for d in con.execute("DESCRIBE fct_player_round").fetchall()}
    finally:
        con.close()
    for metric in load_content().metrics:
        assert {metric.numerator, metric.denominator} <= match_cols, metric.id
        if metric.kind == "continuous":
            assert metric.numerator in round_cols, metric.id


# --- maths ----------------------------------------------------------------------------------


@pytest.mark.parametrize("x", [0.05, 0.3, 0.5, 0.77, 0.99])
def test_regularized_beta_matches_closed_forms(x: float) -> None:
    assert regularized_beta(x, 1, 1) == pytest.approx(x)
    assert regularized_beta(x, 2, 1) == pytest.approx(x**2)
    assert regularized_beta(x, 1, 3) == pytest.approx(1 - (1 - x) ** 3)
    assert regularized_beta(x, 2.5, 7) == pytest.approx(1 - regularized_beta(1 - x, 7, 2.5))


def test_regularized_beta_handles_strong_priors_and_edges() -> None:
    assert regularized_beta(0.5, 500, 500) == pytest.approx(0.5)
    assert regularized_beta(0.0, 3, 4) == 0.0
    assert regularized_beta(1.0, 3, 4) == 1.0


@pytest.mark.parametrize("a", [0.3, 1.0, 2.5, 12.0, 80.0, 600.0])
@pytest.mark.parametrize("b", [0.5, 1.0, 4.0, 30.0, 250.0, 900.0])
def test_regularized_beta_matches_scipy(a: float, b: float) -> None:
    # SciPy is a dev dependency only (ADR 0002 amendment): the runtime keeps its own Beta CDF.
    special = pytest.importorskip("scipy.special")
    for x in (1e-4, 0.01, 0.1, 0.25, 0.5, 0.62, 0.9, 0.999):
        expected = float(special.betainc(a, b, x))
        assert regularized_beta(x, a, b) == pytest.approx(expected, rel=1e-9, abs=1e-12)


def test_kish_ess() -> None:
    assert kish_ess([1.0] * 40) == pytest.approx(40)
    assert kish_ess([1.0, 1e-6, 1e-6]) == pytest.approx(1, abs=1e-3)
    assert kish_ess([]) == 0.0


def test_beta_fit_recovers_a_known_prior() -> None:
    rng = random.Random(25)  # seeded: tests are deterministic too (ADR 0014)
    obs: list[RateObs] = []
    for _ in range(3000):
        p = rng.betavariate(6, 14)  # mean 0.3, strength 20
        n = rng.randint(5, 40)
        obs.append(RateObs(rng.binomialvariate(n, p), n, 1.0))
    prior = fit_beta(obs)
    assert prior is not None
    assert prior.mean == pytest.approx(0.3, abs=0.01)
    assert prior.strength == pytest.approx(20, rel=0.2)


def test_beta_fit_with_no_spread_leans_on_the_reference() -> None:
    prior = fit_beta([RateObs(5, 10, 1.0)] * 50)
    assert prior is not None
    assert prior.mean == pytest.approx(0.5)
    assert prior.strength == params.MAX_PRIOR_STRENGTH


def test_beta_fit_ignores_empty_and_unweighted_rows() -> None:
    assert fit_beta([RateObs(0, 0, 1.0), RateObs(3, 4, 0.0)]) is None


def test_beta_posterior_by_hand() -> None:
    prior = BetaPrior(alpha=3, beta=7)
    assert prior.posterior_mean(5, 10) == pytest.approx(0.4)
    assert prior.personal_weight(10) == pytest.approx(0.5)
    assert prior.posterior_mean(0, 0) == pytest.approx(prior.mean)


def test_normal_fit_recovers_a_known_prior() -> None:
    rng = random.Random(25)
    obs: list[MeanObs] = []
    for _ in range(3000):
        theta = rng.gauss(10, 3)
        n = rng.randint(16, 30)
        rounds = [rng.gauss(theta, 20) for _ in range(n)]
        mean = math.fsum(rounds) / n
        var = math.fsum((v - mean) ** 2 for v in rounds) / (n - 1)
        obs.append(MeanObs(math.fsum(rounds), n, var, 1.0))
    prior = fit_normal(obs)
    assert prior is not None
    assert prior.mean == pytest.approx(10, abs=0.3)
    assert prior.round_var == pytest.approx(400, rel=0.05)
    assert prior.between_var == pytest.approx(9, rel=0.3)


def test_normal_fit_needs_round_spread() -> None:
    assert fit_normal([MeanObs(10, 1, None, 1.0)]) is None


def test_normal_posterior_by_hand() -> None:
    prior = NormalPrior(mean=10, between_var=4, round_var=100)  # strength 25 rounds
    assert prior.personal_weight(25) == pytest.approx(0.5)
    assert prior.posterior_mean(25 * 20, 25) == pytest.approx(15)
    assert prior.posterior_mean(0, 0) == 10
    assert prior.cdf(10) == pytest.approx(0.5)
    assert NormalPrior(mean=10, between_var=0, round_var=100).cdf(10) is None


# --- reference pool -------------------------------------------------------------------------


def pmatch(
    match: str,
    player: int,
    rating: int | None,
    *,
    user: bool = False,
    hours: float = 0,
    traded: float = 1,
    deaths: float = 2,
    util: float = 50,
    rounds: float = 20,
    util_var: float | None = 400,
    mode: str = "premier",
) -> PlayerMatch:
    return PlayerMatch(
        match_id=match,
        steamid=sid(player),
        is_user=user,
        rating=rating,
        match_time=T0 + dt.timedelta(hours=hours),
        values={
            "n_traded_deaths": traded,
            "n_deaths_to_enemies": deaths,
            "utility_damage": util,
            "n_rounds": rounds,
        },
        round_var={"utility_damage": util_var},
        mode=mode,
    )


def test_kernel_weight() -> None:
    assert kernel_weight(12000, 12000, 2000) == 1.0
    assert kernel_weight(14000, 12000, 2000) == pytest.approx(math.exp(-0.5))


def test_centre_is_the_users_rating_or_the_lobby_median() -> None:
    rated = [pmatch("a", 1, 11000, user=True), pmatch("a", 2, 15000)]
    assert match_centre(rated, "a") == 11000
    unrated = [
        pmatch("b", 1, None, user=True),
        pmatch("b", 2, 9000),
        pmatch("b", 3, 13000),
        pmatch("b", 4, None),
        pmatch("b", 5, 10000),
    ]
    assert match_centre(unrated, "b") == 10000
    assert match_centre([pmatch("c", 1, None, user=True), pmatch("c", 2, None)], "c") is None


def test_current_centre_uses_the_latest_match_that_has_one() -> None:
    rows = [
        pmatch("old", 1, 8000, user=True, hours=0),
        pmatch("new", 1, 9500, user=True, hours=5),
        pmatch("newest", 1, None, user=True, hours=9),  # no rated lobby player: skipped
    ]
    assert current_centre(rows) == 9500
    assert current_centre([pmatch("x", 2, 9000)]) is None  # no user matches


def test_reference_excludes_the_user_and_unrated_players() -> None:
    rows = [pmatch("a", 1, 10000, user=True), pmatch("a", 2, 10000), pmatch("a", 3, None)]
    ref = build_reference(rows, 10000)
    assert [w.row.steamid for w in ref.rows] == [sid(2)]
    assert ref.rows[0].w == 1.0
    assert [r.steamid for r in user_rows(rows)] == [sid(1)]


def test_competitive_matches_give_no_centre_or_reference_rows() -> None:
    """Even if a Competitive row carried a rating, it stays out (ADR 0029)."""
    rows = [
        pmatch("p", 1, 9000, user=True, hours=0),
        pmatch("p", 2, 9500),
        pmatch("c", 1, 4, user=True, hours=5, mode="competitive"),
        pmatch("c", 2, 6, mode="competitive"),
    ]
    assert match_centre(rows, "c") is None
    assert current_centre(rows) == 9000
    assert [w.row.match_id for w in build_reference(rows, 9000).rows] == ["p"]
    assert [r.match_id for r in user_rows(rows)] == ["p", "c"]


# --- estimates ------------------------------------------------------------------------------


def _core() -> Content:
    """The two metrics `pmatch` rows carry columns for: one rate, one continuous."""
    content = load_content()
    return Content(
        version="test",
        metrics=(content.metric("traded_death_rate"), content.metric("utility_damage_per_round")),
        drills=content.drills,
        tips=content.tips,
    )


def _lobbies(n_matches: int, seed: int = 3) -> list[PlayerMatch]:
    """n matches of 10: the user (player 1) plus 9 others around 10,000 rating."""
    rng = random.Random(seed)
    rows: list[PlayerMatch] = []
    for i in range(n_matches):
        mid = f"{i:064x}"
        rows.append(pmatch(mid, 1, 10000, user=True, hours=i, traded=0, deaths=15, util=20))
        for p in range(2, 11):
            deaths = rng.randint(10, 20)
            rows.append(
                pmatch(
                    mid,
                    p,
                    rng.randint(7000, 13000),
                    hours=i,
                    traded=rng.binomialvariate(deaths, 0.25),
                    deaths=deaths,
                    util=rng.randint(20, 200),
                    util_var=rng.uniform(200, 900),
                )
            )
    return rows


def test_assess_shrinks_the_user_towards_the_reference() -> None:
    rows = _lobbies(6)
    a = assess(_core(), rows)
    assert a is not None
    assert a.centre == 10000
    assert a.n_user_matches == 6
    traded = next(e for e in a.estimates if e.metric_id == "traded_death_rate")
    assert traded.raw == 0  # never traded in 90 deaths ...
    assert 0 < traded.estimate < traded.reference_mean  # ... but shrunk up towards the pool
    assert traded.n == 90
    util = next(e for e in a.estimates if e.metric_id == "utility_damage_per_round")
    assert util.raw == pytest.approx(1.0)
    assert 1.0 < util.estimate < util.reference_mean


def test_percentiles_need_enough_reference() -> None:
    content = _core()
    small = assess(content, _lobbies(5))  # 45 reference player-matches
    big = assess(content, _lobbies(8))  # 72
    assert small is not None and big is not None
    assert small.reference_ess < params.MIN_REFERENCE_ESS
    assert all(e.percentile is None for e in small.estimates)
    assert big.reference_ess >= params.MIN_REFERENCE_ESS
    traded = next(e for e in big.estimates if e.metric_id == "traded_death_rate")
    assert traded.percentile is not None and traded.percentile < 0.5


def test_early_estimate_label_follows_personal_weight() -> None:
    metric = load_content().metric("traded_death_rate")
    rows = _lobbies(8)
    ref = build_reference(rows, 10000)
    one = estimate_metric(metric, ref, user_rows(rows)[:1])
    many = estimate_metric(metric, ref, [*user_rows(rows), *user_rows(_lobbies(60))])
    assert one is not None and many is not None
    assert one.personal_weight < many.personal_weight
    assert one.is_early == (one.personal_weight < params.EARLY_ESTIMATE_WEIGHT)
    assert not many.is_early


def test_user_with_no_tries_gets_the_reference() -> None:
    metric = load_content().metric("traded_death_rate")
    rows = _lobbies(6)
    mine = [pmatch("z", 1, 10000, user=True, traded=0, deaths=0)]
    e = estimate_metric(metric, build_reference(rows, 10000), mine)
    assert e is not None
    assert e.raw is None and e.n == 0 and e.n_matches == 0
    assert e.estimate == pytest.approx(e.reference_mean)
    assert e.is_early


def test_assess_is_deterministic_whatever_the_row_order() -> None:
    rows = _lobbies(8)
    shuffled = rows.copy()
    random.Random(1).shuffle(shuffled)
    content = _core()
    assert assess(content, rows) == assess(content, shuffled)


def test_assess_needs_somewhere_to_centre() -> None:
    assert assess(_core(), [pmatch("a", 2, 10000)]) is None


# --- loading from coach.duckdb --------------------------------------------------------------


def _two_matches(tmp_path: Path) -> duckdb.DuckDBPyConnection:
    data = tmp_path / "data"
    for i, (match_id, hours) in enumerate([("b" * 64, 0), ("c" * 64, 3)]):
        m = SynthMatch(
            match_id=match_id,
            match_time=T0 + dt.timedelta(hours=hours),
            ratings={1: 0, 2: 9000 + i, 6: 12000},
        )
        r1, r2 = m.add_round(), m.add_round()
        m.damage(r1, 5, 1, 6, dmg_health=40, health_after=60, weapon="hegrenade")
        dmg = 10 * (i + 1)
        m.damage(r2, 5, 1, 6, dmg_health=dmg, health_after=100 - dmg, weapon="inferno")
        m.write(data)
    report = rebuild(data, user_steamid=sid(1))
    return duckdb.connect(report.db_path, read_only=True)


def test_load_player_matches(tmp_path: Path) -> None:
    con = _two_matches(tmp_path)
    try:
        rows = load_player_matches(con, load_content())
        early = load_player_matches(con, load_content(), up_to_match="b" * 64)
    finally:
        con.close()

    assert len(rows) == 20 and len(early) == 10
    assert {r.match_id for r in early} == {"b" * 64}
    me = user_rows(rows)
    assert [r.match_id for r in me] == ["b" * 64, "c" * 64]
    assert me[0].rating is None  # 0 in the demo = unrated
    assert me[1].values["utility_damage"] == 60 and me[1].values["n_rounds"] == 2
    assert me[1].round_var["utility_damage"] == pytest.approx(200)  # var of (40, 20)
    other = next(r for r in rows if r.steamid == sid(2) and r.match_id == "c" * 64)
    assert other.rating == 9001 and not other.is_user
    assert current_centre(rows) == 10000  # unrated: lobby median of 9001, 10000 x7, 12000


def test_beta_fit_needs_some_variation_in_outcomes() -> None:
    assert fit_beta([RateObs(0, 10, 1.0)] * 20) is None  # nobody ever does it
    assert fit_beta([RateObs(10, 10, 1.0)] * 20) is None  # everybody always does
