-- One row per player per match. In Premier, rating is the CS Rating before the match and
-- rating_after the one after it. In Competitive, rank is the skill group for the map (1-18), so
-- it goes in skill_group and the ratings stay NULL (ADR 0029). Unrated, hidden or no skill group
-- yet (the demo stores 0) are NULL too.
SELECT
    pm.match_id,
    pm.steamid,
    pm.name,
    pm.steamid = s.user_steamid AS is_user,
    m.mode,
    side_of(pm.team_num) AS starting_side,
    CASE WHEN m.mode = 'premier' THEN nullif(pm.rank, 0) END AS rating,
    CASE WHEN m.mode = 'premier' THEN nullif(pm.rank_new, 0) END AS rating_after,
    CASE WHEN m.mode = 'premier' THEN pm.rank_change END AS rating_change,
    CASE WHEN m.mode = 'competitive' THEN nullif(pm.rank, 0) END AS skill_group,
    pm.comp_wins AS n_wins,
    pm.comp_rank_type AS rank_type
FROM raw_player_matches AS pm
JOIN stg_matches AS m USING (match_id)
CROSS JOIN coach_settings AS s
WHERE is_player(pm.steamid)
