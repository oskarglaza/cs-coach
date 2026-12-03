# Roadmap

The phases come from `product-vision.md` §13. This file holds each task's text and acceptance check. GitHub holds the status: each phase is a milestone, each task is an issue (`N.M Title`), and the [project board](https://github.com/users/oskarglaza/projects) shows progress. If an issue and this file differ, this file wins.

## Phase 0 — spike

### 0.1 Feasibility spike (G1–G4)

Parse 5–10 of Azulu's Premier demos and pass the gates in `handover.md`: rating in the demo, sizes and speed, metric feasibility, and "when do I die untraded?".

**Acceptance check:** `docs/spikes/0001-feasibility.md` gives each gate an explicit pass or fail and drafts the raw schema.

## Phase 1 — ingestion

### 1.1 Scaffold

uv `src/` layout, MIT licence, privacy-safe `.gitignore`, ruff, basedpyright, pre-commit, CI and a minimal README (ADRs 0018–0020).

**Acceptance check:** CI passes on a clean clone.

### 1.2 Decision records

Split D1–D20 into ADRs 0001–0020 and add 0021 (trade window).

**Acceptance check:** `docs/adr/README.md` indexes every ADR; the handover points to them.

### 1.3 Raw data contract

Settle the raw tables, keys and types (ADR 0022).

**Acceptance check:** ADR 0022 and the data contract in `CLAUDE.md` agree.

### 1.4 Settings and Steam auto-detection

TOML settings via platformdirs; detect the Steam root, libraries, replays folder and SteamID64, Flatpak included; `archive_dir` (ADRs 0017, 0008).

**Acceptance check:** `cs-coach doctor` shows the detected paths and SteamID on Azulu's machine.

### 1.5 Ingest demos into the raw layer

Discover, hash, extract with demoparser2, write Parquet and the manifest, archive as `.dem.zst`. Premier only; idempotent.

**Acceptance check:** ingesting the same folder twice writes nothing the second time; non-Premier demos are `skipped`.

### 1.6 CLI: ingest, doctor, config

Typer commands with messages a gamer can follow.

**Acceptance check:** each command has a test.

## Phase 2 — modelling

### 2.1 SQL models, runner and data tests

`stg_*` → `int_*` → `fct_*`, an explicit registry, and SQL data tests run by pytest (ADRs 0003, 0023).

**Acceptance check:** `uv run pytest` builds every model and every data test returns zero rows.

### 2.2 Rebuild command

`cs-coach rebuild`, and a rebuild after each ingest.

**Acceptance check:** deleting `coach.duckdb` and running `rebuild` gives the same numbers.

### 2.3 Validate against an independent parser

Check every player's basic stats against CS Demo Manager's analyser (ADR 0024).

**Acceptance check:** the real-data tests pass against csda on Azulu's demos.

## Phase 3 — first debrief

### 3.1 Metric registry, reference pool and shrinkage

Five core metrics, the Gaussian-weighted reference pool and empirical-Bayes shrinkage (ADR 0025).

**Acceptance check:** tests cover the kernel weights, both shrinkage kinds and the display thresholds.

### 3.2 Priority, sticky focus and the terminal debrief

Priority = gap × impact, sessions and sticky focus by replay, evidence rounds, the `Debrief` object and the Rich renderer; plain `cs-coach` and `cs-coach debrief` (ADR 0026).

**Acceptance check:** `uv run pytest` covers focus replay (start, solved, overtaken) and the debrief shape; `cs-coach` prints a debrief from Azulu's demos.

### 3.3 Review drills and impact weights

`content/drills.toml` and `content/impact.toml` are drafts by Claude. Azulu reviews them: wording a gamer understands, drills that are practical, weights with a believable rationale.

**Acceptance check:** Azulu signs off both files; changes go in one commit.

### 3.4 Two weeks of real play

Play as usual and run `cs-coach` after each session. Keep notes (in `scratch/`, not committed) on whether the focus switches too often or too rarely, whether "solved at the median" is the right bar, and whether the advice points at things that lose rounds.

**Acceptance check:** two weeks of sessions played; a short written verdict on what to tune or change.

### 3.5 Tune the coaching parameters

From the 3.4 verdict: kernel bandwidth and bracket offset, display thresholds, session gap, focus-switch rules (handover "Still open"; ADRs 0010, 0011, 0014, 0026).

**Acceptance check:** changed values in `coach/params.py` with the reason in the commit or an ADR amendment.

### 3.6 More metrics

Add the Tier A/B candidates that 3.4 shows are worth it (for example trade-kill rate, deaths at man advantage, flash effectiveness, buy discipline). Each with a synth test, an evidence column, drills and impact weights.

**Acceptance check:** each new metric has a test built with `tests/synth.py` and shows in the debrief.

## Phase 4 — convenience

### 4.1 Watch mode

`cs-coach watch`: notice new demos, ingest, rebuild and show the debrief when a session ends (ADR 0004).

**Acceptance check:** dropping a demo into the replays folder produces a debrief without another command.

### 4.2 Investigate automatic demo download

How a friend could set up automatic download (share codes, game authentication code, whether a secondary Steam account is needed). Investigation only.

**Acceptance check:** a spike note and an ADR with a recommendation, or a reason to stay manual.

### 4.3 Show archive disk usage

Tell the user how much disk the demo archive uses, always or only when it matters (spike 0001). Low priority.

**Acceptance check:** `doctor` shows the archive size.

## Phase 5 — sharing

### 5.1 Windows back in CI

Re-add `windows-latest` to the test matrix and fix what it finds (ADR 0001 amendment).

**Acceptance check:** CI passes on Ubuntu and Windows.

### 5.2 Windows install path

Decide between a one-line `uv` installer and a packaged executable, and build it.

**Acceptance check:** an ADR; a friend on Windows installs and runs it from the README alone.

### 5.3 Static HTML report

A second renderer for the `Debrief`: one self-contained HTML file a gamer can double-click (ADR 0016).

**Acceptance check:** the HTML report shows the same items as the terminal debrief, with no network access needed.

### 5.4 Gamer-facing README

Install, first run, and what the debrief means, for someone who has never opened a terminal on purpose.

**Acceptance check:** a non-engineer friend follows it without help.

### 5.5 Friends' archive default

Review whether archiving should stay on by default for friends (ADR 0008).

**Acceptance check:** ADR 0008 amended or confirmed.

### 5.6 Public name

Check whether "CS2" in the name is acceptable under Valve's trademark guidelines before a public release.

**Acceptance check:** a decided name, recorded in an ADR.

## Phase 6 — stretch (ML)

### 6.1 Round win-probability impact model

Learn impact from round state at every kill (ADR 0013) instead of hand-set weights (ADR 0012).

**Acceptance check:** an ADR comparing the learned model with the hand-set weights on real data.
