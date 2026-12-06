# Architecture decision records

One file per decision; see [0000](0000-record-architecture-decisions.md) for the format. 0001–0020 correspond to D1–D20 in the original handover.

| ADR | Title | Status |
|---|---|---|
| [0000](0000-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0001](0001-platforms-windows-first-linux-supported.md) | Platforms: Windows first, Linux supported | Amended: Windows deferred to Phase 5 |
| [0002](0002-small-runtime-with-prebuilt-wheels-only.md) | Small runtime with prebuilt wheels only | Amended: tiered dependency rule; local web app |
| [0003](0003-sql-models-as-plain-files-with-a-small-runner-not-dbt.md) | SQL models as plain files with a small runner, not dbt | Accepted |
| [0004](0004-no-orchestrator-the-cli-runs-the-pipeline.md) | No orchestrator: the CLI runs the pipeline | Accepted |
| [0005](0005-demoparser2-as-the-only-runtime-parser-behind-an-adapter.md) | demoparser2 as the only runtime parser, behind an adapter | Accepted |
| [0006](0006-storage-immutable-parquet-raw-layer-disposable-duckdb-derived-layer.md) | Storage: immutable Parquet raw layer, disposable DuckDB derived layer | Accepted |
| [0007](0007-identity-and-keys.md) | Identity and keys | Accepted |
| [0008](0008-read-demos-in-place-archive-them-compressed.md) | Read demos in place; archive them compressed | Accepted |
| [0009](0009-mvp-scope-premier-demos-only.md) | MVP scope: Premier demos only | Amended: Competitive demos read (ADR 0029) |
| [0010](0010-rating-axis-and-kernel-weighted-brackets.md) | Rating axis and kernel-weighted brackets | Accepted |
| [0011](0011-empirical-bayes-shrinkage-and-display-thresholds.md) | Empirical Bayes shrinkage and display thresholds | Accepted |
| [0012](0012-impact-model-hand-set-weights-first-win-probability-later.md) | Impact model: hand-set weights first, win probability later | Accepted |
| [0013](0013-capture-round-state-at-every-kill.md) | Capture round state at every kill | Accepted |
| [0014](0014-deterministic-output-sessions-derived-by-replay.md) | Deterministic output; sessions derived by replay | Amended: no sessions |
| [0015](0015-content-separate-from-code.md) | Content separate from code | Accepted |
| [0016](0016-structured-debrief-with-swappable-renderers.md) | Structured debrief with swappable renderers | Amended: the profile is the home view; local web app |
| [0017](0017-cli-config-and-auto-detection.md) | CLI, config and auto-detection | Accepted |
| [0018](0018-privacy-and-repo-hygiene.md) | Privacy and repo hygiene | Accepted |
| [0019](0019-mit-licence.md) | MIT licence | Accepted |
| [0020](0020-python-and-tooling.md) | Python and tooling | Accepted |
| [0021](0021-trade-window-of-4-seconds.md) | Trade window of 4 seconds | Accepted |
| [0022](0022-raw-layer-contract.md) | Raw layer contract | Accepted |
| [0023](0023-model-conventions.md) | Model conventions | Accepted |
| [0024](0024-validate-against-an-independent-parser.md) | Validate metrics against an independent parser | Accepted |
| [0025](0025-coaching-core-metrics-references-and-shrinkage.md) | Coaching core: first metrics, reference pool and shrinkage estimators | Accepted |
| [0026](0026-priority-sticky-focus-and-the-first-debrief.md) | Priority, sticky focus and the first debrief | Amended: the profile is the home view; no sessions |
| [0027](0027-tips-and-premier-rating-bands.md) | Tips apart from drills; impact weights per Premier colour band | Accepted |
| [0028](0028-demo-download-stays-manual.md) | Demo download stays manual | Accepted |
| [0029](0029-competitive-demos-count-for-the-user-not-the-reference.md) | Competitive demos count for the user, not for the reference | Accepted |
| [0030](0030-one-player-several-steam-accounts.md) | One player, several Steam accounts | Accepted |
| [0031](0031-the-player-profile-is-the-home-view.md) | The player profile is the home view | Amended: match view instead of session view |
| [0032](0032-the-gui-is-a-local-web-app.md) | The GUI is a local web app | Accepted |
| [0033](0033-profile-and-match-views-no-sessions.md) | Profile and match views; no sessions | Accepted |
