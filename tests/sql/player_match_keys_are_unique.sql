-- One row per player per match.
SELECT match_id, steamid, count(*) AS n
FROM fct_player_match
GROUP BY ALL
HAVING count(*) > 1
