-- Capped damage is between 0 and 100 per hit, and a player takes at most 100 per round.
SELECT match_id, round_num, victim_steamid, sum(damage) AS total, min(damage) AS lo, max(damage) AS hi
FROM stg_damages
GROUP BY ALL
HAVING sum(damage) > 100 OR min(damage) < 0 OR max(damage) > 100
