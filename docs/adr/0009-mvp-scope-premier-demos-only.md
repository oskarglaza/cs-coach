# 0009. MVP scope: Premier demos only

- Status: Accepted
- Handover ref: D9
- Date: 2026-12-02

## Context

The author plays Premier with a visible rating, which gives one rating axis. Own-demo priors are the default design anyway.

## Decision

The MVP ingests Premier demos only (`comp_rank_type = 11`, confirmed in spike 0001). Other modes are recorded in the manifest as `skipped` with a reason. Leetify integration is not built in the MVP (config key reserved). No FACEIT support.

## Consequences

- Scope stays small until the advice is proven.
- Values of `comp_rank_type` for other modes are not yet confirmed from real demos.

## Revisit if

Friends mostly play other modes, or Premier alone gives too few demos.

## Amendment (2026-12-05, ADR 0029)

Real demos confirm the mode codes: 12 is Competitive and 7 is Wingman (not 6, as expected above). ADR 0029 reads Competitive demos for the user's own data while the reference pool stays Premier-only.
