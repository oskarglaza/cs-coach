# 0001. Platforms: Windows first, Linux supported

- Status: Amended (2026-12-03: Windows deferred to Phase 5)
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
- MVP scope: see the amendment.

## Revisit if

CS2 ships a macOS client again, or the user base turns out to be mostly Linux.

## Amendment (2026-12-03, end of Phase 1)

Windows support is out of the MVP (Phases 1–4). The only user until the tool is shared is the author, on Fedora, so Linux is the only supported platform for now. Windows comes back as part of Phase 5 (Sharing), together with the install path for friends.

- CI runs on `ubuntu-latest` only. Re-add `windows-latest` to the test matrix at the start of Phase 5 and fix what it finds.
- The cheap habits stay, so Phase 5 isn't a rewrite: `pathlib`, `platformdirs`, explicit `encoding="utf-8"`, no shelling out, closing DuckDB connections promptly. ADR 0002's wheel rule (Windows and Linux) also stays.
- No Windows-specific work (testing on a Windows machine, Windows paths in Steam detection, file-lock workarounds) until Phase 5. Existing Windows code paths stay but are untested.
