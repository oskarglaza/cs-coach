-- Every round has start < freeze end < end, and ends before the next one starts. A surrender
-- during freeze time ends the round and its freeze time on the same tick.
SELECT *
FROM stg_rounds
WHERE freeze_end_tick IS NULL OR end_tick IS NULL OR winner_side NOT IN ('CT', 'T')
    OR NOT (
        start_tick < freeze_end_tick
        AND (
            freeze_end_tick < end_tick
            OR (freeze_end_tick = end_tick AND end_reason LIKE '%surrender')
        )
    )
    OR end_tick > coalesce(next_start_tick, end_tick)
