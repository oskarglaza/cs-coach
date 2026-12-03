-- At most one opening kill per round.
SELECT match_id, round_num, count(*) AS n
FROM int_kills
WHERE is_opening
GROUP BY ALL
HAVING count(*) > 1
