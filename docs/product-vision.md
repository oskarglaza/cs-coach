# CS2 Coach — Product Vision

*v0.6 · 6 December 2026 · profile and match views, no sessions (ADR 0033); the GUI is a local web app (ADR 0032); decisions in `docs/adr/`*

## 1. Problem

Tools like Leetify are excellent **databases**: detailed stats that let a player understand their playstyle, strengths and weaknesses. But they rely on the player to *pull* insights and turn them into a training plan. That assumes knowledge a newer player doesn't have yet. Leetify's "Focus Areas" go in the right direction but are too basic and generic.

Leetify already attracts players who want to improve. It serves them poorly at the **start** of that journey, and even experienced players still have to do their own prioritisation.

## 2. Vision

A coach, not a dashboard. CS2 Coach **pushes** a small amount of relevant, prioritised and actionable advice, instead of waiting for the player to dig through data.

> Diagnosis → prioritisation → prescription → feedback.

Leetify covers diagnosis. CS2 Coach owns the rest of the loop.

**Two goals.** The project serves the author's own in-game improvement *and* professional development in software and data engineering. Engineering choices should be portfolio-quality, but always in service of a coach that actually helps. Where the two goals conflict, **fit for the end user wins** (see D3, dbt).

## 3. Target audience

**Broad audience, with a deliberate edge for newer players.**

- **Audience:** any CS2 player who wants to improve, across all ratings. Bracket-relative, impact-weighted coaching applies at every level. What matters most simply changes with rating.
- **Differentiator: new and low-rated players** (roughly Silver to Master Guardian / low–mid Premier rating). They're the group existing tools serve worst. They want to get better but don't know *what* to work on or *how*. This is where the guided "push" approach adds the most over Leetify, so it gets extra design attention: plain-language explanations, concrete drills and careful cold-start handling (§8).
- **Higher-rated players** get the same loop, with more depth available on request: finer metrics, map- and side-specific breakdowns, and raw numbers alongside the advice. Guidance is the default; depth is opt-in.
- **Technical proficiency:** end users are gamers, not engineers. Typical gamer = Windows PC, no Python, no terminal habits. Anything a friend must install or configure is a product decision, not an afterthought.
- **Rollout:** the author first (personal use, native CS2 on Fedora, Premier with a visible rating), then friends (mostly Windows), then possibly a public release. Each user runs the tool locally on their own demos (§12).

## 4. Product principles

1. **Relative, not absolute.** Every metric is shown against the player's own bracket (and the bracket above), never as a raw number.
2. **Impact-weighted.** What matters is the gap that holds you back the most, not simply your worst stat.
3. **One focus at a time.** A single weekly focus area beats ten simultaneous suggestions. The plan may show what comes next, but only one item is active.
4. **Every insight ends in an action.** Each stat maps to a cause, a drill and moments in your own demos.
5. **Stable before clever.** Advice shouldn't swing with per-match noise; trust comes from consistency.
6. **Honest about uncertainty.** Show confidence; don't over-claim from small samples.
7. **Guidance by default, depth on demand.** Beginners shouldn't need to understand the stats; experienced players shouldn't be limited by the simplification.
8. **Deterministic and reproducible.** Metrics and advice come from code, not a model; the same demos (and the same code and content version) always give the same result.

## 5. Core loop

1. **Ingest.** Parse new demos after each match.
2. **Diagnose.** Compute metrics for all 10 players in each match; place the user against their bracket.
3. **Prioritise.** Rank gaps by *gap size × impact at this rating level* (see §7).
4. **Prescribe.** Pick or confirm the weekly focus; attach drills and specific rounds/ticks to review.
5. **Feed back.** Track the focus metric over time; show progress; switch focus only when the evidence supports it.

**The player profile is the home view** (ADR 0031). It rests on every match the user has played, not one match, so it's steadier and it's where a long-term improvement plan belongs: where you stand, the plan (the current focus, then what's up next), strengths, a trend for every metric and the focus history. The match view is the second view (ADR 0033): one map with one set of players, round by round, how you did next to your usual, and which rounds to rewatch. Sessions are not a unit: the focus is re-checked after every match.

## 6. Bracket comparison and data sources

**Rating axis:** Premier CS Rating, read from each demo (demoparser2 player fields `rank` / `comp_rank_type`; confirmed in the Phase 0 spike). The MVP reads Premier and Competitive demos: Competitive matches count towards the user's own data, while the reference pool stays Premier-only, because Competitive skill groups aren't on the CS Rating scale (ADR 0029). Other modes are recorded as skipped. Competitive ranks may be supported later as a secondary axis.

**Brackets** are a sliding window weighted by rating distance (Gaussian kernel), not hard bins. The 5,000-point colour bands are for display only. "Bracket above" is the same window centred higher, drawn from higher-rated players in the user's own lobbies, and is shown only when the effective sample is large enough.

**Data sources:**

| Source | What it gives | Notes |
|---|---|---|
| User's own demos (**default**) | User's performance **plus 9 other players at roughly the same rating** in every match | The default and, in the MVP, only source of bracket priors. About 900 player-performances after 100 matches. Same parser and metric definitions for everyone. Bias: same region, play times and matchmaking pool, which is arguably the right population. |
| Leetify Public API (**optional, post-MVP**) | Player profiles, match history and per-match metrics by Steam64 ID | Enrichment with the user's **own** key. Config key reserved, not built in the MVP. Attribution required wherever its data is shown ("Data Provided by Leetify"); "Leetify" can't be used in the app's name. |
| FACEIT Data API | Demos of the user's FACEIT matches; broader population | **Low priority**, possible future addition. |
| Other public sources (public demo sets) | Broader population, higher brackets | To evaluate later. |

## 7. Prioritisation model

The coach's main differentiator.

- For each metric *m*: **priority(m) = gap(user, bracket) × impact(m | rating level)**
- **gap**: the user's position relative to the bracket distribution (percentile or z-score), using smoothed estimates (§8).
- **impact**: how strongly the metric predicts winning *at this rating level*. **MVP:** hand-set weights per rating band in a versioned data file, each with a written rationale. **Long-term definition:** round win-probability added (WPA): each action is valued by how much it changed the team's chance of winning the round. Ingestion captures round state at each kill from day one so this stays possible.
- Also useful: **what separates bracket N from N+1.** Metrics with the biggest difference between adjacent brackets are good candidates for "this is what's holding you back".

Example output: *"Your aim is in line with your bracket; your utility is in the bottom 20%, and at your level utility is one of the strongest predictors of climbing. Focus here."*

## 8. Cold start and stability

New players have little personal data, and per-match stats are noisy.

- **Population priors first.** Priors come from the other 9 players in each of the user's own demos, so from match 1 the coach can make sensible, bracket-typical assumptions.
- **Shrinkage toward the prior (empirical Bayes).** Rate metrics use a beta-binomial model, continuous per-round metrics a normal-normal model, both fitted on the reference pool. Personal data outweighs the prior once the sample exceeds the metric's own noise-to-spread ratio (σ²/τ²), so the "minimum sample" is computed per metric from data rather than hand-picked.
- **Display thresholds.** Percentiles are shown only when the reference pool's effective sample size is large enough (default ≥ 50 player-matches, roughly 6 demos). Until the user's own data carries at least half the weight, results are labelled as early estimates.
- **Rolling windows** (e.g. last 20–30 matches) so improvement shows without single games dominating.
- **Sticky focus.** Keep a weekly focus area. Switch only when the focus metric has clearly improved or another gap has clearly overtaken it, with confidence shown. The focus is re-checked after every match, and its history is recomputed by replaying matches in order, so it stays deterministic and rebuildable.

## 9. Making insights actionable

Each metric maps to:

1. **Observable cause.** What specifically happened (e.g. died with unused grenades in 9/24 rounds, twice the bracket median).
2. **Drill.** A concrete, time-boxed exercise (e.g. learn two smokes per side on Mirage on a practice map, 10 minutes before queueing).
3. **Evidence.** 2–3 specific rounds from the user's own demos, with ticks to jump to (`demo_gototick`).
4. **Success criterion.** The number the user is trying to move and the target.

Explanations and drills are pitched to the user's level: more context and fundamentals for newer players, more specific and nuanced for higher ratings. Metric definitions, explanations and drills live in versioned content files, separate from code.

### Example player profile

> **Your profile**, from 40 matches against players around 9,800 CS Rating. Latest matches: Mirage W 13-9 (+139) · Ancient L 10-13 (−113).
> **This week's focus: Utility** (week 2 of focus; trending ↑)
> - Unused utility at death: 9 of 24 rounds (bracket median: 4). Last week: 12.
> - Drill: two smokes per side on Mirage, 10 min on a practice map before queueing.
> - Watch: rounds 7, 14, 19 (ticks attached).
> **Up next:** trading your teammates' deaths, then shooting while moving.
> **Keep doing:** Opening duels are ahead of 70% of players near your rating. 👍
> **All your stats**, each with a trend over your last 10 matches.

## 10. MVP scope

1. Demo ingestion and parsing in Python with demoparser2; raw events as Parquet per demo, derived tables in DuckDB.
2. 10–15 core metrics for all 10 players per demo (candidate list in the handover): trades, opening duels, utility thrown and unused at death, flash assists, shooting while moving, etc.
3. Bracket reference distributions from own-demo players.
4. Heuristic impact weights per rating band.
5. **Player profile** as the home view, with a view of each match beside it, generated from computed metrics and templates (no LLM). Shown in the terminal first, then in a local web app (ADR 0032) once the advice is useful.

The MVP is built around the author's own bracket, but metric definitions, bracket handling and the impact model should not hard-code assumptions about low ratings.

**Out of MVP scope:** Leetify integration, Wingman demos, Competitive lobbies as a reference, FACEIT support, LLM-generated text, hosted service, custom 2D replay viewer, automatic demo download.

## 11. Later ideas

- Higher-bracket comparisons and "next bracket" targets.
- Learned impact model per rating level (round win-probability model).
- Drill library linked to workshop and practice maps, tagged by skill level.
- Advanced view for experienced players (deeper breakdowns, raw stats).
- Friends using the tool; possible public release.
- Leetify enrichment; Competitive ranks as a secondary axis.
- FACEIT demo support (low priority).
- LLM features, only if a genuine use appears that can't be solved in-house (§12).

## 12. Delivery and distribution (decided)

- **Local-first, open-source tool, MIT licence.** Each user runs it on their own machine against their own demos. No hosting, no server costs, and no storing other people's Steam authentication codes or data.
- **Windows is the primary target for users; Linux is supported** (it's the author's platform). CS2 has no macOS client, so macOS is not a target. Windows is deferred until Phase 5 (Sharing); until then CI runs on Ubuntu only (ADR 0001 amendment).
- **What users install is deliberately small:** Python + demoparser2 + DuckDB and a few pure-Python libraries. No dbt, no Dagster, no Node, no Docker, no background services. Every dependency must ship prebuilt wheels for Windows and Linux.
- **Zero-config by default:** auto-detect the Steam library, CS2's replays folder and the logged-in SteamID64; everything overridable in a TOML config. Optional API keys from config or environment, never hard-coded.
- **Hosted service is out of scope.** It would need Steam login, secure storage of third-party codes, storage costs, a review of Valve's terms and GDPR compliance. Revisit only if there's strong demand.
- **Code lives on the author's public, real-name GitHub** from the start, so it doubles as a portfolio piece: README, tests, CI and decision records. No demos, parsed real matches, other players' SteamIDs/names or secrets are ever committed.
- **Leetify is optional** (user's own key); the tool must be fully useful without it.
- **FACEIT is low priority**, possible future addition.
- **No LLM for now**, because of cost. Advice is generated deterministically.

## 13. Technical approach (decided)

Full rationale: `docs/handover.md`, decisions D1–D20.

**Data acquisition**
- MVP: manual download (CS2 → Watch → Your Matches → Download). The tool reads demos where CS2 puts them (`…/game/csgo/replays`, auto-detected, including Flatpak Steam) or any configured folder. It never moves or deletes the user's files.
- Valve doesn't keep demos indefinitely, so download soon after playing. Automatic download was investigated in Phase 4 (spike 0002); every route needs a Game Coordinator client or the user's Steam login, so download stays manual (ADR 0028).

**Ingestion and storage**
- Match identity = SHA-256 of the `.dem` file. Ingestion is idempotent; a manifest records file hash, parser version and schema version, so every number is traceable.
- demoparser2 is the extraction layer, behind an adapter that outputs our own schema. awpy is a dev-time cross-check only.
- Raw layer: Parquet per demo per table (immutable). Derived layer: one DuckDB file, always rebuildable from the Parquet.
- Raw demos are archived (compressed) by default so data can be re-parsed after parser fixes or CS2 updates; the default for friends is reviewed once the spike has measured sizes.
- Table grain: match, player-match, round, kill (with round-state snapshot), damage, shot, grenade, blind, purchase, bomb event, sampled positions.

**Modelling and quality**
- Plain SQL models (staging → intermediate → facts → player-match metrics) run by DuckDB through a small, tested Python runner with an explicit dependency order. Data tests are SQL assertions, run by pytest and as runtime sanity checks. No dbt.
- Coaching logic (reference distributions, shrinkage, priority, focus) in Python.
- Check basic metrics (ADR, KAST, K/D) against CS Demo Manager and Leetify for the same matches.
- pytest on small anonymised fixtures rather than full demos; ruff, basedpyright, CI on Ubuntu (Windows from Phase 5).

**Orchestration and presentation**
- No Dagster. The default command ingests new demos and shows the player profile; while it runs, it watches for new demos and refreshes the views after each match.
- The coach produces structured profile and match objects; renderers turn them into terminal output and a local web app: a dark, visual GUI that cs-coach serves on the player's own computer and shows in their browser while it is open (ADR 0032). No new dependencies, no service left running.
- Evidence links are console commands that jump to the tick; use CS Demo Manager for visual review rather than building a custom 2D viewer.

**Project hygiene**
- `CLAUDE.md` with conventions and the data contract; decision records in `docs/adr/`.
- Packaging with `uv`; `src/` layout; Python ≥ 3.12.
- Don't commit Valve's radar images; fetch them at runtime.

**Phased roadmap**
0. **Spike:** parse 5–10 own Premier demos; pass the gates in the handover (rating field, sizes, metric feasibility) and answer "when do I die untraded?".
1. **Ingestion:** repo scaffold, CLI, auto-detection, Parquet + manifest, tests, CI.
2. **Modelling:** SQL models and data tests; check against CS Demo Manager and Leetify.
3. **First debrief:** metrics registry, references, shrinkage, heuristic impact, sticky focus, terminal debrief, then the player profile as the home view; then a trial of real play (30 matches) before building more; profile and match views instead of sessions, and the local web app.
4. **Convenience:** one-command flow, watch mode, investigate automatic demo download.
5. **Sharing:** Windows support and CI, Windows install path, gamer-facing README. (The GUI moved forward into Phase 3.)
6. **Stretch (ML):** round win-probability model as the impact definition.

## 14. Open questions

Answered in this revision: dbt/Dagster (not in the product), licence (MIT), impact definition (WPA long-term, heuristics first), minimum sample (per-metric, from empirical Bayes), early prior size (display threshold on effective sample size).

Still open:
- How should demos be fetched automatically, in a way friends can set up easily? (Phase 4.)
- Which candidate metrics are reliable from demos at MVP stage? (Phase 0 gate.)
- What is the Windows install path for friends: one-line `uv`-based installer or a packaged executable? (Phase 5.)
- Public name: does "CS2" in the name raise trademark issues before a public release?
