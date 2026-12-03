-- Each player has at most one freeze-end and one buy-time-end snapshot per round.
SELECT match_id, round_num, steamid, snapshot, count(*) AS n
FROM stg_player_round_economy
GROUP BY ALL
HAVING count(*) > 1
