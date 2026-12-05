# 0030. One player, several Steam accounts

- Status: Accepted
- Date: 2026-12-05

## Context

The user is one SteamID (ADR 0017: the `steamid` setting, auto-detected from the most recent Steam login). The first beta tester plays on three accounts: a main and two smurfs. Decision (the author): the accounts belong to one player with the same mechanics, so they count together.

The open part is the reference centre. ADR 0025 centres on the user's latest match. With several accounts, that centre would jump between the main's rating and a smurf's whenever the player switches account, and with it the reference, the impact band and possibly the focus.

## Decision

- **Settings.** `steamid` stays the **main account**. A new list setting, `other_steamids`, holds the player's other accounts. `cs-coach config add-account <SteamID64>` and `config remove-account` change it.
  - Adding an account writes the current `steamid` to the settings file if it was only auto-detected, so the main no longer follows whichever account signed in last.
  - `doctor` lists the other Steam accounts found in `loginusers.vdf` that aren't in the settings, with the command to add them. They are never added automatically: a shared family computer would otherwise pool someone else's matches.
- **User's data.** A player-match is the user's when its SteamID is the main or any other account (`is_user` in `stg_player_matches`). All the user's matches, on any account and in either mode (ADR 0029), are pooled with equal weight, as in ADR 0025. Sessions and the focus replay (ADR 0026) run over the merged timeline.
- **Reference pool.** Every one of the user's accounts is left out of the pool, not just the main, so the user is never compared with themselves. If two of the player's accounts are in the same match, both are the user's.
- **Centre.** The **main account's** latest Premier match: its pre-match rating, or the lobby median when unrated (ADR 0010 amendment). Only when the main has no Premier match yet does the latest Premier match on any account give the centre. A smurf's rating is deliberately below the player's level, so it would compare them with weaker players and make the advice too easy.
- **Plumbing.** `coach_settings` carries the list of the user's SteamIDs instead of one `user_steamid`. `cs-coach debrief` rebuilds when that list differs from the one the stats were built for. The debrief still doesn't store any SteamID (ADR 0026).
- **Debrief.** The closing note (ADR 0026) names the main account and how many other accounts are counted.

## Consequences

- A player who smurfs gets one coach, one focus and one history, built from all their matches.
- Smurf lobbies are usually weaker, so the user's lobby-relative metrics (opening duels, being traded) look better on those accounts than on the main. This is the same bias as weaker Competitive lobbies (ADR 0029) and is accepted for the same reason: the reference, centred on the main, stays at the player's real level.
- Other players' SteamIDs stay local, in the settings file and the data folder (ADR 0018).

## Revisit if

- The smurf bias visibly changes the focus. The next step is comparing each user match with its own lobby (a centre per match) rather than one centre for all.
- The main account changes rating band far more slowly than the player improves on a smurf, so the centre lags. Then the centre could be the highest recent rating across accounts.
