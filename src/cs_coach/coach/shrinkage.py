"""Empirical Bayes priors and posteriors (ADR 0011, ADR 0025). Pure maths, no database.

Every fit takes observations with a kernel weight (ADR 0010) and uses weighted method-of-moments
estimators: closed form, deterministic, no optimiser. Sums use `math.fsum`, so the result doesn't
depend on row order (ADR 0014).

- Rates: each player-match has x successes out of n tries. Prior Beta(a, b) on the true
  rate, with mean mu = a / (a + b) and spread tau^2 = mu(1 - mu) / (a + b + 1). An observed rate
  p = x / n has Var(p) = tau^2 + (mu(1 - mu) - tau^2) / n, which gives tau^2 by moments.
- Continuous per-round values: each player-match has a mean xbar over n rounds. Prior
  N(mu, tau^2) on the true mean; single rounds vary around it with sigma^2, so
  Var(xbar) = tau^2 + sigma^2 / n. sigma^2 is pooled from the rounds themselves.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import NormalDist

from cs_coach.coach import params

MIN_PRIOR_STRENGTH = 1.0  # alpha + beta never below this: a prior worth one observation


@dataclass(frozen=True)
class RateObs:
    """x successes in n tries, with kernel weight w. n > 0."""

    x: float
    n: float
    w: float


@dataclass(frozen=True)
class MeanObs:
    """A total over n rounds, the sample variance of the per-round values (None below 2 rounds),
    and kernel weight w. n > 0."""

    total: float
    n: float
    round_var: float | None
    w: float


@dataclass(frozen=True)
class BetaPrior:
    alpha: float
    beta: float

    @property
    def mean(self) -> float:
        return self.alpha / (self.alpha + self.beta)

    @property
    def strength(self) -> float:
        """alpha + beta: how many tries of the user's own the prior is worth."""
        return self.alpha + self.beta

    def personal_weight(self, n: float) -> float:
        return n / (n + self.strength)

    def posterior_mean(self, x: float, n: float) -> float:
        return (x + self.alpha) / (n + self.strength)

    def cdf(self, p: float) -> float:
        return regularized_beta(p, self.alpha, self.beta)


@dataclass(frozen=True)
class NormalPrior:
    mean: float
    between_var: float  # tau^2: spread of true per-round values across player-matches
    round_var: float  # sigma^2: spread of single rounds around a player-match's true value

    @property
    def strength(self) -> float:
        """sigma^2 / tau^2: how many rounds of the user's own the prior is worth."""
        if self.between_var <= 0:
            return params.MAX_PRIOR_STRENGTH
        return min(self.round_var / self.between_var, params.MAX_PRIOR_STRENGTH)

    def personal_weight(self, n: float) -> float:
        return n / (n + self.strength)

    def posterior_mean(self, total: float, n: float) -> float:
        if n <= 0:
            return self.mean
        w = self.personal_weight(n)
        return w * (total / n) + (1 - w) * self.mean

    def cdf(self, value: float) -> float | None:
        if self.between_var <= 0:
            return None
        return NormalDist(self.mean, math.sqrt(self.between_var)).cdf(value)


def kish_ess(weights: Sequence[float]) -> float:
    """Kish effective sample size, (sum w)^2 / sum w^2. 0 for no weight."""
    sq = math.fsum(w * w for w in weights)
    return math.fsum(weights) ** 2 / sq if sq > 0 else 0.0


def fit_beta(obs: Sequence[RateObs]) -> BetaPrior | None:
    """Weighted method of moments. None when there is nothing to fit on, or the reference never
    varies (every rate 0, or every rate 1)."""
    obs = [o for o in obs if o.n > 0 and o.w > 0]
    total_wn = math.fsum(o.w * o.n for o in obs)
    if total_wn <= 0:
        return None
    total_wx = math.fsum(o.w * o.x for o in obs)
    if total_wx <= 0 or total_wx >= total_wn:
        return None  # nobody ever (or everybody always) does it: nothing to compare against
    mu = total_wx / total_wn
    binom = mu * (1 - mu)

    # Var(p) = tau^2 (1 - 1/n) + mu(1 - mu)/n
    #   ->  tau^2 = sum w[(p - mu)^2 - mu(1 - mu)/n] / sum w(1 - 1/n)
    num = math.fsum(o.w * ((o.x / o.n - mu) ** 2 - binom / o.n) for o in obs)
    den = math.fsum(o.w * (1 - 1 / o.n) for o in obs)
    if den <= 0 or num <= 0:
        strength = params.MAX_PRIOR_STRENGTH  # no spread beyond chance: lean on the reference
    else:
        tau2 = num / den
        strength = binom / tau2 - 1 if tau2 < binom else MIN_PRIOR_STRENGTH
    strength = min(max(strength, MIN_PRIOR_STRENGTH), params.MAX_PRIOR_STRENGTH)
    return BetaPrior(alpha=mu * strength, beta=(1 - mu) * strength)


def fit_normal(obs: Sequence[MeanObs]) -> NormalPrior | None:
    """Weighted method of moments. None when there is nothing to fit on, or no player-match has
    two rounds to measure round-to-round spread with."""
    obs = [o for o in obs if o.n > 0 and o.w > 0]
    total_wn = math.fsum(o.w * o.n for o in obs)
    if total_wn <= 0:
        return None
    mu = math.fsum(o.w * o.total for o in obs) / total_wn

    # sigma^2: within-match variance pooled over matches, weighted by kernel weight * (n - 1).
    with_var = [o for o in obs if o.round_var is not None and o.n >= 2]
    dof = math.fsum(o.w * (o.n - 1) for o in with_var)
    if dof <= 0:
        return None
    sigma2 = math.fsum(o.w * (o.n - 1) * (o.round_var or 0.0) for o in with_var) / dof

    # Var(xbar) = tau^2 + sigma^2/n  ->  tau^2 = sum w[(xbar - mu)^2 - sigma^2/n] / sum w
    num = math.fsum(o.w * ((o.total / o.n - mu) ** 2 - sigma2 / o.n) for o in obs)
    tau2 = max(num / math.fsum(o.w for o in obs), 0.0)
    return NormalPrior(mean=mu, between_var=tau2, round_var=sigma2)


def regularized_beta(x: float, a: float, b: float) -> float:
    """I_x(a, b), the Beta(a, b) CDF at x, by Lentz's continued fraction (Numerical Recipes 6.4).
    Kept here so the runtime needs no SciPy (ADR 0002)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    log_front = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    )
    front = math.exp(log_front)
    if x < (a + 1) / (a + b + 2):
        return front * _beta_cf(x, a, b) / a
    return 1.0 - front * _beta_cf(1 - x, b, a) / b


def _beta_cf(x: float, a: float, b: float) -> float:
    tiny = 1e-300
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 100_000):
        m2 = 2 * m
        for aa in (
            m * (b - m) * x / ((a + m2 - 1) * (a + m2)),
            -(a + m) * (a + b + m) * x / ((a + m2) * (a + m2 + 1)),
        ):
            d = 1.0 + aa * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + aa / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 1e-15:
            break
    return h
