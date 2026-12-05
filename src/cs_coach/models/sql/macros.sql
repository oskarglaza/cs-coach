-- Small helpers shared by the models, created before the first model is built.

-- Team number → side. 2 = T, 3 = CT; anything else (spectators, unassigned) is NULL.
CREATE MACRO side_of(team_num) AS CASE team_num WHEN 2 THEN 'T' WHEN 3 THEN 'CT' END;

-- Weapon ids differ by source: 'ak47' in kills and damages, 'weapon_ak47' in weapon_fire.
CREATE MACRO weapon_id(w) AS nullif(regexp_replace(w, '^weapon_', ''), '');

-- A real player: bots and the world have no SteamID (NULL or 0).
CREATE MACRO is_player(steamid) AS coalesce(steamid, 0) > 0;

-- Ticks → seconds with the match's tickrate.
CREATE MACRO ticks_to_s(ticks, tickrate) AS ticks / tickrate::DOUBLE;

-- Game mode from the demo's comp_rank_type (codes as in ingest/modes.py). Only Premier and
-- Competitive demos have raw files (ADR 0029); anything else is NULL.
CREATE MACRO mode_of(rank_type) AS
    CASE rank_type WHEN 11 THEN 'premier' WHEN 12 THEN 'competitive' END;
