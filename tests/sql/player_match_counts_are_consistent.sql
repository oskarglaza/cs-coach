-- Counts stay within their denominators, so every rate is between 0 and 1.
SELECT match_id, steamid
FROM fct_player_match
WHERE n_rounds > (SELECT max(round_num) FROM stg_rounds AS r WHERE r.match_id = fct_player_match.match_id)
    OR n_rounds_ct + n_rounds_t <> n_rounds
    OR n_kast_rounds > n_rounds
    OR n_hs_kills > n_kills
    OR n_deaths_to_enemies > n_deaths
    OR n_traded_deaths > n_deaths_to_enemies
    OR n_deaths_at_advantage > n_deaths_to_enemies
    OR n_deaths_with_utility > n_deaths_to_enemies
    OR n_opening_wins > n_opening_attempts
    OR n_opening_attempts_ct + n_opening_attempts_t <> n_opening_attempts
    OR n_trade_kills > n_trade_opportunities
    OR n_rifle_shots_moving > n_rifle_shots
    OR adr < 0
