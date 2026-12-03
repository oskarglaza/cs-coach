# 0028. Demo download stays manual

- Status: Accepted
- Date: 2026-12-03

## Context

Roadmap 4.2 asked whether friends could set up automatic download of their Premier demos. Spike 0002 compared four routes. Every automatic one needs a live CS2 connection to Valve's Game Coordinator, or the user's Steam login:

- **Steamworks through the user's own Steam client** (CS Demo Manager's boiler-writter): no credentials, but a native per-platform binary, CS2 briefly launched in the background, and only the last 8 matches.
- **Share codes + game authentication code**: the Steam Web API finds new share codes, but fetching the demo still needs a second "bot" Steam account signed in by the tool, its password and Steam Guard secret stored on disk, and an always-on Node/Docker job.
- **Scraping the match-history page**: needs the user's own Steam password.

Meanwhile manual download (CS2 → Watch → Your Matches → Download) is one click per match, `cs-coach watch` (ADR 0004 amendment) picks the file up at once, and Valve's download links last about a month.

## Decision

cs-coach doesn't download demos, for the MVP and for friends in Phase 5. The tool makes no network calls (ADR 0002 hard rule unchanged), stores no Steam credentials or authentication codes, and doesn't talk to the Game Coordinator. It reads whatever lands in its demo folders, however it got there.

Download is up to the user: CS2's Watch → Your Matches → Download, or a separate tool such as CS Demo Manager (CSDM), which fetches the last 8 matches through the user's own Steam client without asking for credentials. The author uses CSDM (Linux RPM), downloading into a folder cs-coach reads; it writes the `.dem.info` sidecar too, so match times are right.

## Consequences

- No new dependency, credential or background job; nothing for a gamer to set up beyond downloading in CS2.
- A match not downloaded within about a month is lost. The README (roadmap 5.4) should say so plainly.
- CSDM re-downloads any of the last 8 matches whose files were deleted from its download folder. Harmless for cs-coach (the same file has the same `match_id`: in another folder it's skipped as already read; at its old path it's parsed again, giving the same data), but it costs disk and bandwidth: delete originals only once a match has left the last 8, or not at all.
- Possible small follow-up, not yet on the roadmap: show how long ago the newest demo was played, so a gap is noticed before links expire.

## Revisit if

Friends regularly lose matches to the expiry, or Valve offers a way to fetch a player's own demos without a Game Coordinator client. Recommending CSDM to friends is the first thing to try. A hosted downloader (share codes, auth codes and a bot account on the author's own server) is a possible separate, optional service for the public release; it reverses product vision §12, so it needs its own decision, to be taken nearer Phase 5.
