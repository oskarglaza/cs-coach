-- One row per match.
SELECT
    match_id,
    map_name,
    match_time,
    match_time_source,
    tickrate,
    patch_version,
    server_name,
    n_players
FROM raw_matches
