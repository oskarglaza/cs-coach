# 0012. Impact model: hand-set weights first, win probability later

- Status: Accepted
- Handover ref: D12
- Date: 2026-12-02

## Context

Priority is gap × impact; impact needs a definition that works before there is enough data to learn one.

## Decision

MVP: hand-set impact weights per metric × rating band in `content/impact.toml`, each with a one-line rationale and a source where there is one. Long term (Phase 6): round win-probability added. Data checks in between (e.g. which metrics differ most between adjacent bands) can inform the weights.

## Consequences

- Weights are content, versioned with `content_version` (0015).
- Round state is captured from day one to keep Phase 6 possible (0013).

## Revisit if

The hand-set weights produce advice that real play contradicts.
