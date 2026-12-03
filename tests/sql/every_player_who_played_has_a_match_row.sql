-- Every player in a match who played at least one round has a fct_player_match row.
SELECT pm.match_id, pm.steamid
FROM stg_player_matches AS pm
WHERE EXISTS (
        SELECT 1 FROM stg_player_rounds AS r
        WHERE r.match_id = pm.match_id AND r.steamid = pm.steamid
    )
    AND NOT EXISTS (
        SELECT 1 FROM fct_player_match AS f
        WHERE f.match_id = pm.match_id AND f.steamid = pm.steamid
    )
