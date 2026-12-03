# 0001. Platforms: Windows first, Linux supported

- Status: Accepted
- Handover ref: D1
- Date: 2026-12-02

## Context

The first users after the author are friends, mostly on Windows. The author develops and plays natively on Fedora. CS2 has no macOS client.

## Decision

Windows is the primary user platform; Linux is supported; macOS is not a target. CI runs on `ubuntu-latest` and `windows-latest` from the first commit.

## Consequences

- `pathlib` everywhere, `platformdirs` for config/data/cache dirs, no shelling out, text files opened with `encoding="utf-8"`.
- Care with Windows file locks: close DuckDB connections promptly, don't hold Parquet files open.
- Cross-platform bugs are caught in CI instead of by friends.

## Revisit if

CS2 ships a macOS client again, or the user base turns out to be mostly Linux.
