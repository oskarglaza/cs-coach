# 0017. CLI, config and auto-detection

- Status: Accepted
- Handover ref: D17
- Date: 2026-12-02

## Context

Gamers shouldn't need to configure anything to get started, but every guess must be overridable.

## Decision

Typer CLI: `cs-coach` (default flow), `ingest`, `rebuild`, `debrief`, `doctor` (detected paths, SteamID, demo counts and problems in plain language), `config`. Config is TOML in the `platformdirs` user config dir; `CS_COACH_CONFIG` overrides the location. Auto-detection: Steam root (Windows registry `HKCU\Software\Valve\Steam\SteamPath`; Linux `~/.local/share/Steam`, `~/.steam/steam`, Flatpak path); libraries from `steamapps/libraryfolders.vdf`; replays at `<library>/steamapps/common/Counter-Strike Global Offensive/game/csgo/replays`; user SteamID64 from `config/loginusers.vdf` (`MostRecent` = 1), confirmed on first run.

## Consequences

- Error messages are written for gamers: what went wrong and what to click or type next.
- Spike 0001: `loginusers.vdf` detection works on the author's Fedora install. Users may move demos elsewhere (the author keeps them on another drive), so configured folders matter.

## Revisit if

Detection fails for a meaningful share of friends' set-ups.

## Amendment (2026-12-03, Phase 1)

Settings: `steamid`, `demo_folders`, `auto_detect_replays`, `archive_demos`, `data_dir`, `archive_dir` (ADR 0008 amendment); the file only holds values that differ from the defaults. `cs-coach config` shows them; `config set`, `config add-folder` and `config remove-folder` change them. Ingestion doesn't need the SteamID (ADR 0022), so the first-run confirmation moves to the first debrief (Phase 3); `doctor` shows what was detected. Until the debrief exists, plain `cs-coach` just reads new demos.

## Amendment (2026-12-03, ADR 0026)

The debrief exists: plain `cs-coach` now reads new demos, rebuilds and shows it. The first-run SteamID confirmation is a one-line note at the end of the debrief, naming the auto-detected Steam account and how to change it, rather than a prompt.
