"""DuckDB schema definition and connection helpers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb

from nba_core.config import settings

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dim_teams (
    team_id BIGINT PRIMARY KEY,
    abbr VARCHAR NOT NULL,
    name VARCHAR NOT NULL,
    city VARCHAR NOT NULL,
    nickname VARCHAR NOT NULL,
    conference VARCHAR NOT NULL,
    division VARCHAR NOT NULL,
    primary_color VARCHAR NOT NULL,
    secondary_color VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_players (
    player_id BIGINT PRIMARY KEY,
    full_name VARCHAR NOT NULL,
    team_id BIGINT,
    position VARCHAR,
    age DOUBLE,
    height VARCHAR,
    weight INTEGER
);

CREATE TABLE IF NOT EXISTS fact_player_season_stats (
    season VARCHAR NOT NULL,
    player_id BIGINT NOT NULL,
    team_id BIGINT NOT NULL,
    position VARCHAR,
    age DOUBLE,
    gp INTEGER NOT NULL,
    minutes DOUBLE NOT NULL,
    pts DOUBLE NOT NULL,
    reb DOUBLE NOT NULL,
    oreb DOUBLE NOT NULL,
    dreb DOUBLE NOT NULL,
    ast DOUBLE NOT NULL,
    stl DOUBLE NOT NULL,
    blk DOUBLE NOT NULL,
    tov DOUBLE NOT NULL,
    pf DOUBLE NOT NULL,
    fgm DOUBLE NOT NULL,
    fga DOUBLE NOT NULL,
    fg3m DOUBLE NOT NULL,
    fg3a DOUBLE NOT NULL,
    ftm DOUBLE NOT NULL,
    fta DOUBLE NOT NULL,
    plus_minus DOUBLE NOT NULL,
    off_rating DOUBLE,
    def_rating DOUBLE,
    net_rating DOUBLE,
    usg_pct DOUBLE,
    ts_pct DOUBLE,
    efg_pct DOUBLE,
    ast_pct DOUBLE,
    reb_pct DOUBLE,
    pace DOUBLE,
    pie DOUBLE,
    PRIMARY KEY (season, player_id)
);

CREATE TABLE IF NOT EXISTS fact_team_season_stats (
    season VARCHAR NOT NULL,
    team_id BIGINT NOT NULL,
    gp INTEGER NOT NULL,
    wins INTEGER NOT NULL,
    losses INTEGER NOT NULL,
    win_pct DOUBLE NOT NULL,
    off_rating DOUBLE NOT NULL,
    def_rating DOUBLE NOT NULL,
    net_rating DOUBLE NOT NULL,
    pace DOUBLE NOT NULL,
    efg_pct DOUBLE,
    ts_pct DOUBLE,
    tov_pct DOUBLE,
    oreb_pct DOUBLE,
    ft_rate DOUBLE,
    pts_per_game DOUBLE,
    opp_pts_per_game DOUBLE,
    PRIMARY KEY (season, team_id)
);

CREATE TABLE IF NOT EXISTS fact_games (
    game_id VARCHAR PRIMARY KEY,
    season VARCHAR NOT NULL,
    game_date DATE NOT NULL,
    home_team_id BIGINT NOT NULL,
    away_team_id BIGINT NOT NULL,
    home_score INTEGER,
    away_score INTEGER,
    status VARCHAR NOT NULL, -- 'final' | 'scheduled' | 'live'
    home_rest_days INTEGER DEFAULT 1,
    away_rest_days INTEGER DEFAULT 1,
    home_b2b BOOLEAN DEFAULT FALSE,
    away_b2b BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS fact_lineups (
    season VARCHAR NOT NULL,
    group_size INTEGER NOT NULL, -- 2, 3, or 5
    lineup_id VARCHAR NOT NULL,
    team_id BIGINT NOT NULL,
    player_ids VARCHAR NOT NULL, -- comma-separated player_ids
    player_names VARCHAR NOT NULL,
    gp INTEGER NOT NULL,
    minutes DOUBLE NOT NULL,
    possessions DOUBLE NOT NULL,
    off_rating DOUBLE NOT NULL,
    def_rating DOUBLE NOT NULL,
    net_rating DOUBLE NOT NULL,
    efg_pct DOUBLE,
    ts_pct DOUBLE,
    tov_pct DOUBLE,
    oreb_pct DOUBLE,
    pace DOUBLE,
    plus_minus DOUBLE,
    PRIMARY KEY (season, group_size, lineup_id)
);

CREATE TABLE IF NOT EXISTS fact_shots (
    shot_id VARCHAR PRIMARY KEY,
    season VARCHAR NOT NULL,
    game_id VARCHAR NOT NULL,
    game_date DATE,
    player_id BIGINT NOT NULL,
    player_name VARCHAR NOT NULL,
    team_id BIGINT NOT NULL,
    period INTEGER NOT NULL,
    minutes_remaining INTEGER NOT NULL,
    seconds_remaining INTEGER NOT NULL,
    action_type VARCHAR,
    shot_type VARCHAR,
    shot_zone_basic VARCHAR NOT NULL,
    shot_zone_area VARCHAR NOT NULL,
    shot_zone_range VARCHAR,
    shot_distance DOUBLE NOT NULL,
    loc_x DOUBLE NOT NULL, -- tenths of a foot (-250 to 250)
    loc_y DOUBLE NOT NULL, -- tenths of a foot (-52 to 418)
    shot_made BOOLEAN NOT NULL,
    shot_value INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_pbp (
    game_id VARCHAR NOT NULL,
    event_num INTEGER NOT NULL,
    period INTEGER NOT NULL,
    clock VARCHAR NOT NULL,
    seconds_elapsed DOUBLE NOT NULL,
    event_type VARCHAR NOT NULL,
    team_id BIGINT,
    player_id BIGINT,
    description VARCHAR NOT NULL,
    home_score INTEGER NOT NULL,
    away_score INTEGER NOT NULL,
    home_win_prob DOUBLE,
    PRIMARY KEY (game_id, event_num)
);

-- Possession-level 5-on-5 stints: powers custom RAPM/EPM/DPM modeling (Phase 3)
CREATE TABLE IF NOT EXISTS fact_lineup_stints (
    stint_id VARCHAR PRIMARY KEY,
    season VARCHAR NOT NULL,
    game_id VARCHAR NOT NULL,
    game_date DATE,
    home_team_id BIGINT NOT NULL,
    away_team_id BIGINT NOT NULL,
    home_player_ids VARCHAR NOT NULL, -- sorted comma-separated 5 player_ids
    away_player_ids VARCHAR NOT NULL, -- sorted comma-separated 5 player_ids
    possessions DOUBLE NOT NULL,
    seconds DOUBLE NOT NULL,
    home_pts INTEGER NOT NULL,
    away_pts INTEGER NOT NULL
);

-- Versioned player impact mart: supports baseline_v1 now and custom RAPM/DPM later
CREATE TABLE IF NOT EXISTS mart_player_ratings (
    season VARCHAR NOT NULL,
    model_version VARCHAR NOT NULL,
    as_of_date DATE NOT NULL,
    player_id BIGINT NOT NULL,
    team_id BIGINT NOT NULL,
    position VARCHAR,
    age DOUBLE,
    gp INTEGER NOT NULL,
    minutes DOUBLE NOT NULL,
    mpg DOUBLE NOT NULL,
    off_impact DOUBLE NOT NULL,
    def_impact DOUBLE NOT NULL,
    total_impact DOUBLE NOT NULL,
    ewins DOUBLE NOT NULL,
    box_prior DOUBLE NOT NULL,
    on_off_component DOUBLE NOT NULL,
    pts_per_36 DOUBLE NOT NULL,
    reb_per_36 DOUBLE NOT NULL,
    ast_per_36 DOUBLE NOT NULL,
    stl_per_36 DOUBLE NOT NULL,
    blk_per_36 DOUBLE NOT NULL,
    tov_per_36 DOUBLE NOT NULL,
    ts_pct DOUBLE NOT NULL,
    usg_pct DOUBLE NOT NULL,
    fg3a_rate DOUBLE NOT NULL,
    pct_total DOUBLE NOT NULL,
    pct_off DOUBLE NOT NULL,
    pct_def DOUBLE NOT NULL,
    pct_ts DOUBLE NOT NULL,
    pct_usg DOUBLE NOT NULL,
    PRIMARY KEY (season, model_version, player_id)
);

CREATE TABLE IF NOT EXISTS mart_team_ratings (
    season VARCHAR NOT NULL,
    model_version VARCHAR NOT NULL,
    as_of_date DATE NOT NULL,
    team_id BIGINT NOT NULL,
    gp INTEGER NOT NULL,
    wins INTEGER NOT NULL,
    losses INTEGER NOT NULL,
    off_rtg DOUBLE NOT NULL,
    def_rtg DOUBLE NOT NULL,
    net_rtg DOUBLE NOT NULL,
    adj_off_rtg DOUBLE NOT NULL,
    adj_def_rtg DOUBLE NOT NULL,
    adj_net_rtg DOUBLE NOT NULL,
    sos DOUBLE NOT NULL,
    pace DOUBLE NOT NULL,
    power_rating DOUBLE NOT NULL,
    proj_wins DOUBLE NOT NULL,
    proj_losses DOUBLE NOT NULL,
    playoff_prob DOUBLE NOT NULL,
    rank INTEGER NOT NULL,
    PRIMARY KEY (season, model_version, team_id)
);

CREATE TABLE IF NOT EXISTS mart_game_predictions (
    game_id VARCHAR NOT NULL,
    season VARCHAR NOT NULL,
    model_version VARCHAR NOT NULL,
    game_date DATE NOT NULL,
    home_team_id BIGINT NOT NULL,
    away_team_id BIGINT NOT NULL,
    home_win_prob DOUBLE NOT NULL,
    away_win_prob DOUBLE NOT NULL,
    pred_home_margin DOUBLE NOT NULL,
    pred_total DOUBLE NOT NULL,
    home_power DOUBLE NOT NULL,
    away_power DOUBLE NOT NULL,
    PRIMARY KEY (game_id, model_version)
);

CREATE TABLE IF NOT EXISTS meta_pipeline_runs (
    run_id VARCHAR PRIMARY KEY,
    started_at TIMESTAMP NOT NULL,
    finished_at TIMESTAMP,
    source VARCHAR NOT NULL, -- 'live_nba_api' | 'seed'
    seasons VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    notes VARCHAR
);
"""


def ensure_data_dirs(db_path: Path | None = None) -> Path:
    target = db_path or settings.db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    settings.raw_dir.mkdir(parents=True, exist_ok=True)
    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    return target


@contextmanager
def get_connection(
    db_path: Path | None = None,
    *,
    read_only: bool = False,
) -> Iterator[duckdb.DuckDBPyConnection]:
    target = db_path or settings.db_path
    if not read_only:
        ensure_data_dirs(target)
    conn = duckdb.connect(str(target), read_only=read_only)
    try:
        yield conn
    finally:
        conn.close()


def init_schema(db_path: Path | None = None) -> None:
    with get_connection(db_path, read_only=False) as conn:
        conn.execute(SCHEMA_SQL)


def export_parquet_snapshots(db_path: Path | None = None, out_dir: Path | None = None) -> list[Path]:
    """Export core DuckDB tables to Parquet for portable analytical workflows & Phase 3 modeling."""
    dest = out_dir or settings.processed_dir
    dest.mkdir(parents=True, exist_ok=True)
    tables = [
        "dim_teams",
        "dim_players",
        "fact_player_season_stats",
        "fact_team_season_stats",
        "fact_games",
        "fact_lineups",
        "fact_shots",
        "fact_lineup_stints",
        "mart_player_ratings",
        "mart_team_ratings",
        "mart_game_predictions",
    ]
    written: list[Path] = []
    with get_connection(db_path, read_only=True) as conn:
        for table in tables:
            out_file = dest / f"{table}.parquet"
            conn.execute(f"COPY {table} TO '{out_file}' (FORMAT PARQUET)")
            written.append(out_file)
    return written
