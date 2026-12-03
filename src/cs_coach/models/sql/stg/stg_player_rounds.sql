-- Who played each round, and on which side: anyone on a team in a live position sample.
-- Players who disconnect miss rounds, so rounds played come from here, not the match total.
SELECT
    match_id,
    round_num,
    steamid,
    min(side) AS side,
    count(*) AS n_position_samples
FROM stg_positions
WHERE is_live AND side IS NOT NULL
GROUP BY ALL
