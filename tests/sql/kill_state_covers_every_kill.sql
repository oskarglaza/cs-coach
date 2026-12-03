-- Every enemy kill has a round-state snapshot with both teams counted (ADR 0013).
SELECT *
FROM int_kill_state
WHERE n_alive_ct IS NULL OR n_alive_t IS NULL OR victim_n_grenades IS NULL
    OR n_alive_own < 1
