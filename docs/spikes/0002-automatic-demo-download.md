# Spike 0002: automatic demo download

*3 December 2026 · roadmap 4.2 ([#18]) · desk research only, nothing run against Steam*

## Question

Could a friend (a gamer, mostly on Windows) set up automatic download of their Premier demos, so they don't have to click Download in CS2 for every match? What would it take: share codes, the game authentication code, a second Steam account?

## Summary

Every working route needs either a live connection to Valve's Game Coordinator (GC) as a CS2 client, or the user's Steam login. Neither fits the tool's rules: no network calls in the runtime (ADR 0002), no Node or Docker, no storing anyone's Steam credentials (product vision §12). Manual download in CS2 already works with watch mode (ADR 0004 amendment), and Valve's links last about a month. **Recommendation: stay manual** (ADR 0028).

## How a demo gets from Valve to a disk

1. **Find the match.** Each matchmaking game has a share code (`CSGO-xxxxx-…`), which encodes the match ID, outcome ID and a token.
2. **Ask the GC about it.** A client signed in to Steam and "playing" CS2 sends the GC a request for the match's full info. The reply includes the download URL of the demo on Valve's replay servers (a `.dem.bz2`).
3. **Download and unpack** the file. The URL itself isn't the hard part; step 2 is.

CS2's own Watch → Your Matches → Download does all three for the user. Any automatic route has to replace step 1, step 2 or both.

## Routes found

| Route | Step 1 (which matches) | Step 2 (GC) | What the user hands over | Runtime |
|---|---|---|---|---|
| **A. Manual in CS2** (today) | CS2 | CS2 | nothing | none |
| **B. Steamworks through the user's own Steam client** (CS Demo Manager + boiler-writter) | GC's recent-match list | user's running Steam client | nothing | native binary built with the Steamworks SDK |
| **C. Share codes + auth code + bot account** (cs-demo-downloader, "auth code mode") | Steam Web API `GetNextMatchSharingCode` | a second ("bot") Steam account signed in by the tool | game authentication code, SteamID64, a recent share code; plus the bot's username, password, Steam Guard secret and Web API key | Node, usually in Docker, run on a schedule |
| **D. Scrape the match-history page** (cs-demo-downloader, "GCPD mode") | Steam's personal game data page | not needed; the page lists download links | the user's **own** Steam username, password and Steam Guard secret | Node / Docker |

### A. Manual in CS2

- One click per match, in a menu the player already visits.
- `cs-coach watch` picks the file up within seconds of the download finishing and shows one debrief per batch.
- Risk: forgetting. CS Demo Manager's docs say a match's download link expires **one month** after the match.

### B. Steamworks through the user's Steam client

- [boiler-writter] (MIT) asks the GC for the match list through the Steamworks SDK and writes the protobuf reply to a file; [CS Demo Manager][csdm-downloads] then downloads the demos. It never asks for credentials.
- Needs Steam running and signed in. CS2 is "briefly launched in the background", so the friend shows as playing CS2 for a few seconds.
- Fails while the account is in a game elsewhere ("already connected to the CS game coordinator"); CS Demo Manager flags Flatpak Steam on Linux as a problem.
- Only the **last 8 matches** come back, because that's all the GC returns.
- For us: a native, per-platform executable (not a wheel), plus downloading from Valve. Both break ADR 0002's hard rules, and it adds little over clicking Download in the same menu at the end of a session.

### C. Share codes, auth code and a bot account

- The user creates a **game authentication code** on Steam's help pages and gives it, their SteamID64 and one recent share code. The Steam Web API's `ICSGOPlayers_730/GetNextMatchSharingCode` then walks forward one share code per call. This part is a plain HTTPS call and needs a Steam Web API key.
- Step 2 still needs the GC. [cs-demo-downloader] signs in a **separate bot account** that briefly "launches" CS2; its README says you "should have a secondary bot account". The likely reason (not stated there) is that a signed-in session playing CS2 conflicts with the same account playing for real.
- So a friend would need: a second Steam account, its password and Steam Guard secret stored on disk, a Web API key, the auth code, and an always-on machine running Node or Docker. That's the opposite of a gamer-friendly install, and it means storing Steam credentials, which the product vision rules out.
- This is how hosted services (Leetify and similar) do it, with their own bot accounts on their own servers. A local-first tool can't borrow that without becoming a service.

### D. Scrape the match-history page

- Signs in as the user, with their real password and Steam Guard secret, to read the GCPD match-history page, which lists download links.
- Storing a user's main Steam credentials is a non-starter.

## Things not checked

- Whether `GetNextMatchSharingCode` covers Premier today, and any age limit on the starting share code (one secondary source mentions one month). Not needed for the recommendation.
- How many matches CS2's own Your Matches list shows; CS Demo Manager's 8 is a GC limit and probably applies to it too.
- Valve's terms for automated GC clients and bot accounts.
- cs-demo-downloader's licence and maintenance state (no licence or release dates visible on its page).

## Recommendation

Stay manual (ADR 0028). If friends often lose matches to the one-month expiry, the cheapest help is a reminder, not a downloader: e.g. `cs-coach` noting how long ago the newest demo was played. If automatic download comes back, route B is the only one that needs no credentials, and it would live as an optional, separately installed helper, behind a new ADR that amends ADR 0002.


## Outcome

The author tried route B as an end user: CS Demo Manager 3.21.1 (Linux RPM, Fedora), downloading into a folder cs-coach reads. It works and writes both the `.dem` and the `.dem.info` for each match. Deleting a downloaded file makes CSDM fetch it again while the match is still among the last 8. cs-coach itself still doesn't download (ADR 0028).

## Sources

- [cs-demo-downloader] (claabs), README: modes, credentials, bot account.
- [boiler-writter] (akiver), README: GC match list via Steamworks, MIT.
- [CS Demo Manager download guide][csdm-downloads]: requirements, last 8 matches, one-month link expiry, no credentials.
- [Steam Web API for CS2 (cs2-api.org)][cs2-api]: `GetNextMatchSharingCode`, auth code, one code per call (secondary source).

[#18]: https://github.com/oskarglaza/cs-coach/issues/18
[cs-demo-downloader]: https://github.com/claabs/cs-demo-downloader
[boiler-writter]: https://github.com/akiver/boiler-writter
[csdm-downloads]: https://cs-demo-manager.com/docs/guides/downloads
[cs2-api]: https://cs2-api.org/steam-cs2-api/
