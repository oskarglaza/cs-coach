# Roadmap

The phases come from `product-vision.md` §13. This file holds each task's text and acceptance check. GitHub holds the status: each phase is a milestone, each task is an issue (`N.M Title`), and the [project board](https://github.com/users/oskarglaza/projects/2) shows progress. If an issue and this file differ, this file wins.

## Phase 0 — spike

### 0.1 Feasibility spike (G1–G4)

Issue: [#1]

Parse 5–10 of the author's Premier demos and pass the gates in `handover.md`: rating in the demo, sizes and speed, metric feasibility, and "when do I die untraded?".

**Acceptance check:** `docs/spikes/0001-feasibility.md` gives each gate an explicit pass or fail and drafts the raw schema.

## Phase 1 — ingestion

### 1.1 Scaffold

Issue: [#2]

uv `src/` layout, MIT licence, privacy-safe `.gitignore`, ruff, basedpyright, pre-commit, CI and a minimal README (ADRs 0018–0020).

**Acceptance check:** CI passes on a clean clone.

### 1.2 Decision records

Issue: [#3]

Split D1–D20 into ADRs 0001–0020 and add 0021 (trade window).

**Acceptance check:** `docs/adr/README.md` indexes every ADR; the handover points to them.

### 1.3 Raw data contract

Issue: [#4]

Settle the raw tables, keys and types (ADR 0022).

**Acceptance check:** ADR 0022 and the data contract in `CLAUDE.md` agree.

### 1.4 Settings and Steam auto-detection

Issue: [#5]

TOML settings via platformdirs; detect the Steam root, libraries, replays folder and SteamID64, Flatpak included; `archive_dir` (ADRs 0017, 0008).

**Acceptance check:** `cs-coach doctor` shows the detected paths and SteamID on the author's machine.

### 1.5 Ingest demos into the raw layer

Issue: [#6]

Discover, hash, extract with demoparser2, write Parquet and the manifest, archive as `.dem.zst`. Premier only; idempotent.

**Acceptance check:** ingesting the same folder twice writes nothing the second time; non-Premier demos are `skipped`.

### 1.6 CLI: ingest, doctor, config

Issue: [#7]

Typer commands with messages a gamer can follow.

**Acceptance check:** each command has a test.

## Phase 2 — modelling

### 2.1 SQL models, runner and data tests

Issue: [#8]

`stg_*` → `int_*` → `fct_*`, an explicit registry, and SQL data tests run by pytest (ADRs 0003, 0023).

**Acceptance check:** `uv run pytest` builds every model and every data test returns zero rows.

### 2.2 Rebuild command

Issue: [#9]

`cs-coach rebuild`, and a rebuild after each ingest.

**Acceptance check:** deleting `coach.duckdb` and running `rebuild` gives the same numbers.

### 2.3 Validate against an independent parser

Issue: [#10]

Check every player's basic stats against CS Demo Manager's analyser (ADR 0024).

**Acceptance check:** the real-data tests pass against csda on the author's demos.

## Phase 3 — first debrief

### 3.1 Metric registry, reference pool and shrinkage

Issue: [#11]

Five core metrics, the Gaussian-weighted reference pool and empirical-Bayes shrinkage (ADR 0025).

**Acceptance check:** tests cover the kernel weights, both shrinkage kinds and the display thresholds.

### 3.2 Priority, sticky focus and the terminal debrief

Issue: [#12]

Priority = gap × impact, sessions and sticky focus by replay, evidence rounds, the `Debrief` object and the Rich renderer; plain `cs-coach` and `cs-coach debrief` (ADR 0026).

**Acceptance check:** `uv run pytest` covers focus replay (start, solved, overtaken) and the debrief shape; `cs-coach` prints a debrief from the author's demos.

### 3.3 Review drills and impact weights

Issue: [#13]

`content/drills.toml` and `content/impact.toml` are drafts by Claude. The author reviews them: wording a gamer understands, drills that are practical, weights with a believable rationale.

**Acceptance check:** the author signs off both files; changes go in one commit.

### 3.4 Thirty matches of real play

Issue: [#14]

Play as usual and run `cs-coach` after playing (or leave `cs-coach watch` running). The trial is counted in matches, not days: the coach learns per match, and a quiet week shouldn't stretch it or a busy one cut it short. It starts after the 11 demos already read on 3 December. Keep notes (in `scratch/`, not committed) on whether the focus switches too often or too rarely, whether "solved at the median" is the right bar, and whether the advice points at things that lose rounds.

**Acceptance check:** at least 30 new Premier matches on at least 8 different days; a short written verdict on what to tune or change. If no focus has lasted 7 days by then, the verdict says the overtake rule went untested.

### 3.5 Tune the coaching parameters

Issue: [#15]

From the 3.4 verdict: kernel bandwidth and bracket offset, display thresholds, focus-switch rules (handover "Still open"; ADRs 0010, 0011, 0014, 0026).

**Acceptance check:** changed values in `coach/params.py` with the reason in the commit or an ADR amendment.

### 3.6 More metrics

Issue: [#16]

Add the Tier A/B candidates that 3.4 shows are worth it (for example trade-kill rate, deaths at man advantage, flash effectiveness, buy discipline). Each with a synth test, an evidence column, drills and impact weights.

**Acceptance check:** each new metric has a test built with `tests/synth.py` and shows in the debrief.

### 3.7 Read Competitive demos

Issue: [#28]

Read Competitive demos (mode code 12) as well as Premier ones. They count towards the user's own data, sessions, focus and evidence rounds, while the reference pool stays Premier-only (ADR 0029). `stg_player_matches` gains `mode` and `skill_group`; demos skipped earlier as Competitive are read again on the next ingest; Wingman's skip reason names the mode in words. Update the data contract in `CLAUDE.md` and the product vision's scope.

**Acceptance check:** a synth test shows a Competitive match counting for the user but adding nothing to the reference pool or the centre; on the author's demos the 18 skipped Competitive demos are read after one `cs-coach` run.

### 3.8 Player profile as the home view

Issue: [#30]

Make the player profile the home view (ADR 0031). Plain `cs-coach` and the new `cs-coach profile` show where you stand, the plan (the current focus, then up to 2 metrics "up next"), strengths, every metric with a trend over the last 10 matches, and the focus history. `cs-coach debrief` and watch mode show the shorter session view. The `Debrief` object becomes `Profile`, with the latest session inside it.

**Acceptance check:** tests cover strengths, up next and the per-metric trend (including no trend before enough matches) and both renderers; `cs-coach` prints the profile from the author's demos.

### 3.9 Profile and match views instead of sessions

Issue: [#32]

Remove sessions (ADR 0033). Replay the focus match by match; `Profile` loses `session`; a match object holds one match: result, rating change (`rank_old` → `rank_new`), each metric next to the player's usual and the reference, the focus metric and the evidence rounds. `cs-coach match [N]` (latest by default) replaces `cs-coach debrief`, and the profile's header shows the latest matches. Update the vision, `CLAUDE.md` and the README.

**Acceptance check:** tests cover focus replay per match (start, solved, overtaken before and after 7 days) and the match object, including the rating change; `cs-coach match` prints the latest match from the author's demos; no sessions are left in the code or in user-facing text.

### 3.10 Local web app

Issue: [#33]

Plain `cs-coach` starts the local web app (ADR 0032): it reads new demos, serves the profile, the list of matches and each match on `127.0.0.1`, opens the browser, keeps watching the replays folder while open and refreshes the page after each new match. Dark theme by default; the screen plan comes from the author. Standard-library server, Jinja2 templates, plain CSS and JavaScript, no new runtime dependencies. Replaces 5.3. Blocked by 3.9.

**Acceptance check:** tests render every page from fixed objects and check they show the same items as the terminal views; an HTTP test runs the server on a free port and refuses a request that changes anything without the page's token; on the author's machine `cs-coach` opens the profile in the browser and a newly downloaded demo appears without a restart.

## Phase 4 — convenience

### 4.1 Watch mode

Issue: [#17]

`cs-coach watch`: notice new demos, ingest, rebuild and show the debrief when a session ends (ADR 0004).

**Acceptance check:** dropping a demo into the replays folder produces a debrief without another command.

### 4.2 Investigate automatic demo download

Issue: [#18]

How a friend could set up automatic download (share codes, game authentication code, whether a secondary Steam account is needed). Investigation only.

**Acceptance check:** a spike note and an ADR with a recommendation, or a reason to stay manual.

### 4.3 Show archive disk usage

Issue: [#19]

Tell the user how much disk the demo archive uses, always or only when it matters (spike 0001). Low priority.

**Acceptance check:** `doctor` shows the archive size.

## Phase 5 — sharing

### 5.1 Windows back in CI

Issue: [#20]

Re-add `windows-latest` to the test matrix and fix what it finds (ADR 0001 amendment).

**Acceptance check:** CI passes on Ubuntu and Windows.

### 5.2 Windows install path

Issue: [#21]

Decide between a one-line `uv` installer and a packaged executable, and build it.

**Acceptance check:** an ADR; a friend on Windows installs and runs it from the README alone.

### 5.3 Static HTML report

Issue: [#22]

Replaced by 3.10, the local web app (ADR 0032).

A second renderer for the `Profile`: one self-contained HTML file a gamer can double-click, with the player profile first and the latest session after it (ADRs 0016, 0031).

**Acceptance check:** the HTML report shows the same items as the terminal profile and session view, with no network access needed.

### 5.4 Gamer-facing README

Issue: [#23]

Install, first run, and what the debrief means, for someone who has never opened a terminal on purpose.

**Acceptance check:** a non-engineer friend follows it without help.

### 5.5 Friends' archive default

Issue: [#24]

Review whether archiving should stay on by default for friends (ADR 0008).

**Acceptance check:** ADR 0008 amended or confirmed.

### 5.6 Public name

Issue: [#25]

Check whether "CS2" in the name is acceptable under Valve's trademark guidelines before a public release.

**Acceptance check:** a decided name, recorded in an ADR.

### 5.7 Tips beyond the debrief

Issue: [#27]

Show tips (ADR 0027) outside the focus panel: a short tip after each match, and a queue of tips to read between games, picked for the player's current priorities rather than at random. Add a picture where words aren't enough (a throw, a position), in the web app. Blocked by 3.10.

**Acceptance check:** after a match the player sees a tip tied to their current priorities; tips in the web app can carry a picture; the same demos give the same tips (ADR 0014).

### 5.8 Several Steam accounts per player

Issue: [#29]

Count a player's main and other accounts as one player (ADR 0030): an `other_steamids` setting with `config add-account` / `remove-account`, every account left out of the reference pool, the centre from the main account's latest Premier match, and `doctor` listing other Steam accounts on the computer without adding them.

**Acceptance check:** synth tests cover two accounts in one timeline, two accounts in the same match and the centre staying on the main after a smurf match; the debrief's closing note names the main and how many other accounts are counted.

## Phase 6 — stretch (ML)

### 6.1 Round win-probability impact model

Issue: [#26]

Learn impact from round state at every kill (ADR 0013) instead of hand-set weights (ADR 0012).

**Acceptance check:** an ADR comparing the learned model with the hand-set weights on real data.

[#1]: https://github.com/oskarglaza/cs-coach/issues/1
[#2]: https://github.com/oskarglaza/cs-coach/issues/2
[#3]: https://github.com/oskarglaza/cs-coach/issues/3
[#4]: https://github.com/oskarglaza/cs-coach/issues/4
[#5]: https://github.com/oskarglaza/cs-coach/issues/5
[#6]: https://github.com/oskarglaza/cs-coach/issues/6
[#7]: https://github.com/oskarglaza/cs-coach/issues/7
[#8]: https://github.com/oskarglaza/cs-coach/issues/8
[#9]: https://github.com/oskarglaza/cs-coach/issues/9
[#10]: https://github.com/oskarglaza/cs-coach/issues/10
[#11]: https://github.com/oskarglaza/cs-coach/issues/11
[#12]: https://github.com/oskarglaza/cs-coach/issues/12
[#13]: https://github.com/oskarglaza/cs-coach/issues/13
[#14]: https://github.com/oskarglaza/cs-coach/issues/14
[#15]: https://github.com/oskarglaza/cs-coach/issues/15
[#16]: https://github.com/oskarglaza/cs-coach/issues/16
[#17]: https://github.com/oskarglaza/cs-coach/issues/17
[#18]: https://github.com/oskarglaza/cs-coach/issues/18
[#19]: https://github.com/oskarglaza/cs-coach/issues/19
[#20]: https://github.com/oskarglaza/cs-coach/issues/20
[#21]: https://github.com/oskarglaza/cs-coach/issues/21
[#22]: https://github.com/oskarglaza/cs-coach/issues/22
[#23]: https://github.com/oskarglaza/cs-coach/issues/23
[#24]: https://github.com/oskarglaza/cs-coach/issues/24
[#25]: https://github.com/oskarglaza/cs-coach/issues/25
[#26]: https://github.com/oskarglaza/cs-coach/issues/26
[#27]: https://github.com/oskarglaza/cs-coach/issues/27
[#28]: https://github.com/oskarglaza/cs-coach/issues/28
[#29]: https://github.com/oskarglaza/cs-coach/issues/29
[#30]: https://github.com/oskarglaza/cs-coach/issues/30
[#32]: https://github.com/oskarglaza/cs-coach/issues/32
[#33]: https://github.com/oskarglaza/cs-coach/issues/33
