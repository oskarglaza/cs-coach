# 0013. Capture round state at every kill

- Status: Accepted
- Handover ref: D13
- Date: 2026-12-02

## Context

A win-probability model needs the round state at each kill. Several MVP metrics (deaths at man advantage, trades) need it too. Re-ingesting everything later would be costly.

## Decision

Every kill carries a round-state snapshot from just before the kill: players alive per side, summed HP per side, equipment value per side, bomb planted (and site), and round time remaining.

## Consequences

- Spike 0001: taken with `parse_ticks` at kill tick − 1 for all players, which also gives the victim's inventory at death.

## Revisit if

Never; this is cheap insurance.
