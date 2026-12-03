# 0011. Empirical Bayes shrinkage and display thresholds

- Status: Accepted
- Handover ref: D11
- Date: 2026-12-02

## Context

New players have little data and per-match stats are noisy. The vision asked what minimum sample to require.

## Decision

Empirical Bayes per metric, fitted on the kernel-weighted reference pool: beta-binomial for rate metrics (posterior mean = (x + α) / (n + α + β)); normal-normal for continuous per-round metrics (personal weight = n / (n + σ²/τ²)). Percentiles are shown only when the reference's Kish effective sample size is at least 50 player-matches. Results are labelled "early estimate" until the personal weight reaches 0.5.

## Consequences

- One mechanism handles cold start and noise.
- The minimum sample falls out of the data per metric instead of being hand-picked.

## Revisit if

The fitted priors are unstable on real reference pools.
