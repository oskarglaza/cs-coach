"""The user's level on each metric, shrunk towards the reference (ADR 0011).

`assess` is the entry point: it takes player-matches (from `reference.load_player_matches`) and
returns one `MetricEstimate` per metric. Priority and focus (ADR 0012, 0014) build on these.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from cs_coach.coach import params
from cs_coach.coach.content import Content, MetricDef
from cs_coach.coach.reference import (
    PlayerMatch,
    Reference,
    build_reference,
    current_centre,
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
)


class MetricEstimate(BaseModel):
    """The user on one metric. Rates are 0-1; continuous metrics are per round."""

    model_config = ConfigDict(frozen=True)

    metric_id: str
    n_matches: int  # user's matches with at least one try (rate) or round (continuous)
    n: float  # user's tries or rounds, summed over those matches
    raw: float | None  # user's own value, unshrunk; None with no tries
    estimate: float  # posterior mean
    personal_weight: float  # 0 = all reference, 1 = all the user's own data
    is_early: bool  # "early estimate" label (ADR 0011)
    reference_mean: float
    prior_strength: float  # tries or rounds of the user's own the reference is worth
    reference_ess: float  # Kish effective sample of the player-matches the prior was fitted on
    percentile: float | None  # 0-1 among players near the user's rating; None below the ESS bar
    standing: float | None  # like percentile, but 1 = best whatever the direction, never gated


class Assessment(BaseModel):
    model_config = ConfigDict(frozen=True)

    content_version: str
    centre: float  # rating the reference is centred on
    n_user_matches: int
    reference_ess: float  # over all rated player-matches in the pool
    estimates: tuple[MetricEstimate, ...]


def assess(content: Content, rows: Sequence[PlayerMatch]) -> Assessment | None:
    """None when there is nothing to centre on: no user matches, or no rated player in them."""
    centre = current_centre(rows)
    if centre is None:
        return None
    ref = build_reference(rows, centre)
    mine = user_rows(rows)
    estimates = tuple(
        e for m in content.metrics if (e := estimate_metric(m, ref, mine)) is not None
    )
    return Assessment(
        content_version=content.version,
        centre=centre,
        n_user_matches=len(mine),
        reference_ess=ref.ess,
        estimates=estimates,
    )


def estimate_metric(
    metric: MetricDef, ref: Reference, mine: Sequence[PlayerMatch]
) -> MetricEstimate | None:
    """None when the reference has no data for this metric."""
    num, den = metric.numerator, metric.denominator
    used = [r for r in ref.rows if r.row.values[den] > 0]
    ess = kish_ess([r.w for r in used])

    prior: BetaPrior | NormalPrior | None
    if metric.kind == "rate":
        prior = fit_beta([RateObs(r.row.values[num], r.row.values[den], r.w) for r in used])
    else:
        prior = fit_normal(
            [
                MeanObs(r.row.values[num], r.row.values[den], r.row.round_var.get(num), r.w)
                for r in used
            ]
        )
    if prior is None:
        return None

    my = [r for r in mine if r.values[den] > 0]
    x = math.fsum(r.values[num] for r in my)
    n = math.fsum(r.values[den] for r in my)
    est = prior.posterior_mean(x, n)
    cdf = prior.cdf(est)
    weight = prior.personal_weight(n)

    return MetricEstimate(
        metric_id=metric.id,
        n_matches=len(my),
        n=n,
        raw=x / n if n > 0 else None,
        estimate=est,
        personal_weight=weight,
        is_early=weight < params.EARLY_ESTIMATE_WEIGHT,
        reference_mean=prior.mean,
        prior_strength=prior.strength,
        reference_ess=ess,
        percentile=cdf if ess >= params.MIN_REFERENCE_ESS else None,
        standing=None if cdf is None else (cdf if metric.direction == "higher" else 1 - cdf),
    )
