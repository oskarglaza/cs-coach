# CS2 Coach

A local-first, open-source coach for Counter-Strike 2. It reads your own match demos, compares you with the other players in your Premier lobbies, and gives you **one** prioritised thing to work on, with drills and the exact rounds to rewatch.

> **Status: pre-alpha.** Nothing for gamers to install yet. The feasibility spike is done ([findings](docs/spikes/0001-feasibility.md)) the tool reads your demos (Phase 1) and works out per-match stats that match Leetify on the checked matches (Phase 2); the debrief comes next.

## Why

Stats sites are great at showing *what* happened. CS2 Coach tries to tell you *what to work on next*: it ranks your gaps against players at your rating by how much they matter at that level, keeps one focus for the week, and points you at the moments in your own demos that show it.

## How it will work

- Runs on your PC: Linux for now, Windows before it's shared. No account, no upload: your demos and stats stay on your machine.
- Finds CS2's replays folder and your Steam account automatically.
- Reads the demos you download in CS2 (Watch → Your Matches → Download) and never moves or deletes them.
- Same demos in, same advice out: everything is computed, no AI-generated text.

## For developers

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync                      # install
uv run cs-coach doctor       # what it found: Steam, replays folder, SteamID, problems
uv run cs-coach              # read new demos, work out the stats, show your profile
uv run cs-coach profile      # your profile: where you stand, your plan, your trends
uv run cs-coach debrief      # your last session and the rounds to rewatch
uv run cs-coach watch        # keep running; show the session debrief after you download matches
uv run cs-coach rebuild      # work out the stats again from demos already read
uv run cs-coach config       # show settings; `config set`, `config add-folder` to change them
uv run pytest                # tests
uv run ruff check . && uv run ruff format --check .
uv run basedpyright          # type-check
uv run pre-commit install    # run the checks on every commit
```

Design: [product vision](docs/product-vision.md), [decision records](docs/adr/), [contributor notes](CLAUDE.md).

**Privacy:** never commit demos, parsed match data or other players' SteamIDs or names. The `.gitignore` blocks the usual files; real-data exploration goes in the git-ignored `scratch/` folder.

## Licence

[MIT](LICENSE)
