# 0018. Privacy and repo hygiene

- Status: Accepted
- Handover ref: D18
- Date: 2026-12-02

## Context

The repo is public under the author's real name, and every demo contains nine other people's identities.

## Decision

Never commit `.dem` files, Parquet or DuckDB files from real matches, other players' SteamIDs or names, config files, API keys or notebook outputs. Fixtures are tiny and anonymised (SteamIDs remapped to a fake range, names replaced) or synthetic. Exploration code goes in `spikes/` as plain scripts; anything with real data goes in git-ignored `scratch/`. Findings are written up by hand in `docs/spikes/`.

## Consequences

- Enforced by `.gitignore` and a pre-commit hook (also run in CI) that rejects match-data files even when force-added.

## Revisit if

Never.
