# 0025. Coaching core: first metrics, reference pool and shrinkage estimators

- Status: Accepted
- Date: 2026-12-03

## Context

Phase 3 starts the coach. ADRs 0010, 0011 and 0015 say *what* the reference and shrinkage are; turning them into code needed several smaller choices that change the advice, so they are recorded here. The author chose to start with a small set of metrics rather than every Tier A/B candidate.

## Decision

- **Core metrics.** Five, in `content/metrics.toml`: traded-death rate, opening-duel win rate, rifle shots while moving, deaths holding grenades (rates) and grenade damage per round (continuous). They cover trading, duels, aim discipline and utility. One is continuous so both shrinkage paths are exercised. Others are added one at a time, each with a test.
- **Content version.** `content_version` is the first 12 hex digits of a SHA-256 over every content file's name and bytes (line endings normalised), so it can't be forgotten.
- **Reference pool.** Every rated player-match in the user's demos **except the user's own**: the user is compared with their lobbies, not with themselves.
- **Centre.** The centre of the user's latest match that has one: the user's pre-match rating, or the lobby median when unrated (ADR 0010 amendment). Loading can stop at a given match (`up_to_match`), so a past debrief can be replayed with the data it had (ADR 0014).
- **User's data.** All the user's matches, pooled with equal weight: the rate is Σ numerator / Σ denominator.
- **Rates.** A Beta prior is fitted by weighted method of moments, using Var(p) = τ² + (μ(1 − μ) − τ²) / n. Prior strength α + β is clamped to [1, 1000]. When the pool shows no spread beyond chance, it gets the cap.
- **Continuous metrics.** These must be per round (denominator `n_rounds`). The round-to-round variance σ² is pooled from `fct_player_round`. τ² comes from Var(x̄) = τ² + σ²/n, floored at 0, and prior strength is σ²/τ², capped at 1000.
- **Effective sample.** It is computed per metric, over the player-matches with a non-zero denominator.
- **Percentile.** The fitted prior's CDF at the user's posterior mean, i.e. where the user's estimated true level sits among the true levels of players near their rating. Shown only when that metric's effective sample is at least 50 (ADR 0011). No SciPy: the Beta CDF is a continued fraction in `shrinkage.py` (ADR 0002).
- **Determinism.** Sums use `math.fsum` and rows are sorted, so the output doesn't depend on row order (ADR 0014).
- Tuning numbers live in `coach/params.py`.

## Consequences

- The coach code is pure Python over rows (`coach/reference.py` loads them), so it is tested without a database. Recovery of known priors is tested on seeded synthetic data.
- First look at real data (the author, 8 matches, 72 reference player-matches): the effective sample is 51–53, just over the percentile bar. Lobby ratings run 1,000–5,500, so with a 2,000 bandwidth nearly every lobby player has a weight near 1. Opening duels (23 tries) are still an early estimate, and the other four metrics are not.
- Lobby grenade damage is low at this level (about 1.5 HP per round), which is worth remembering when setting impact weights.

## Revisit if

- **Rate prior strength.** It hits a clamp on real pools, or moves a lot between rebuilds as demos are added.
- **Recency.** The user's own matches should be recency-weighted, because the user improves and old matches hide it. This is likely once the focus replay exists.
- **Small pools.** A pool is too small for method of moments, and a fitted prior (e.g. maximum likelihood) or a fixed hyperprior is needed.
