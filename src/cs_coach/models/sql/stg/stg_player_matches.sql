-- One row per player per match, with the Premier rating before and after the match.
-- rating is NULL for unrated or hidden players (the demo stores 0).
SELECT
    pm.match_id,
    pm.steamid,
    pm.name,
    pm.steamid = s.user_steamid AS is_user,
    side_of(pm.team_num) AS starting_side,
    nullif(pm.rank, 0) AS rating,
    nullif(pm.rank_new, 0) AS rating_after,
    pm.rank_change AS rating_change,
    pm.comp_wins AS n_premier_wins,
    pm.comp_rank_type AS rank_type
FROM raw_player_matches AS pm
CROSS JOIN coach_settings AS s
WHERE is_player(pm.steamid)
