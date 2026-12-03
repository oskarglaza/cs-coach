-- Rounds in each match are 1..N with no gaps or duplicates.
SELECT match_id, count(*) AS n, count(DISTINCT round_num) AS n_distinct, max(round_num) AS max_round
FROM stg_rounds
GROUP BY match_id
HAVING min(round_num) <> 1 OR count(*) <> max(round_num) OR count(DISTINCT round_num) <> count(*)
