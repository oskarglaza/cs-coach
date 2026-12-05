-- One row per match. mode is the match's game mode ('premier' or 'competitive'): the most common
-- comp_rank_type among its players, or the match-end rank_type_id when none has one, as ingest
-- decided it (ADR 0029).
WITH codes AS (
    SELECT
        match_id,
        first(comp_rank_type ORDER BY n_comp DESC, comp_rank_type)
            FILTER (comp_rank_type IS NOT NULL) AS comp_rank_type,
        first(rank_type_id ORDER BY n_id DESC, rank_type_id)
            FILTER (rank_type_id IS NOT NULL) AS rank_type_id
    FROM (
        SELECT
            match_id,
            comp_rank_type,
            rank_type_id,
            count(*) OVER (PARTITION BY match_id, comp_rank_type) AS n_comp,
            count(*) OVER (PARTITION BY match_id, rank_type_id) AS n_id
        FROM raw_player_matches
    )
    GROUP BY match_id
)
SELECT
    m.match_id,
    mode_of(coalesce(c.comp_rank_type, c.rank_type_id)) AS mode,
    m.map_name,
    m.match_time,
    m.match_time_source,
    m.tickrate,
    m.patch_version,
    m.server_name,
    m.n_players
FROM raw_matches AS m
LEFT JOIN codes AS c USING (match_id)
