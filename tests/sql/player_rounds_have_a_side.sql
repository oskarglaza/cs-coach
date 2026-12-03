-- Each player plays a round on exactly one side.
SELECT match_id, round_num, steamid
FROM fct_player_round
WHERE side NOT IN ('CT', 'T')
UNION ALL
SELECT match_id, round_num, steamid
FROM fct_player_round
GROUP BY ALL
HAVING count(*) > 1
