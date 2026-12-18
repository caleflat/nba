"""Pydantic response schemas for the NBA Analytics FastAPI service."""

from __future__ import annotations

from pydantic import BaseModel


class TeamMetaOut(BaseModel):
    team_id: int
    abbr: str
    name: str
    city: str
    nickname: str
    conference: str
    division: str
    primary_color: str
    secondary_color: str


class MetaResponse(BaseModel):
    seasons: list[str]
    current_season: str
    model_versions: list[str]
    data_source: str
    last_updated: str | None
    teams: list[TeamMetaOut]


class PlayerRatingOut(BaseModel):
    rank: int
    season: str
    model_version: str
    player_id: int
    full_name: str
    team_id: int
    team_abbr: str
    team_color: str
    position: str
    age: float | None
    gp: int
    minutes: float
    mpg: float
    off_impact: float
    def_impact: float
    total_impact: float
    ewins: float
    box_prior: float
    on_off_component: float
    pts_per_36: float
    reb_per_36: float
    ast_per_36: float
    stl_per_36: float
    blk_per_36: float
    tov_per_36: float
    ts_pct: float
    usg_pct: float
    fg3a_rate: float
    pct_total: float
    pct_off: float
    pct_def: float
    pct_ts: float
    pct_usg: float


class PlayerLeaderboardResponse(BaseModel):
    season: str
    model_version: str
    total_count: int
    players: list[PlayerRatingOut]


class TeamRatingOut(BaseModel):
    rank: int
    season: str
    model_version: str
    team_id: int
    abbr: str
    name: str
    conference: str
    division: str
    primary_color: str
    secondary_color: str
    gp: int
    wins: int
    losses: int
    win_pct: float
    off_rtg: float
    def_rtg: float
    net_rtg: float
    adj_off_rtg: float
    adj_def_rtg: float
    adj_net_rtg: float
    sos: float
    pace: float
    power_rating: float
    proj_wins: float
    proj_losses: float
    playoff_prob: float


class TeamRatingsResponse(BaseModel):
    season: str
    model_version: str
    league_avg_off: float
    league_avg_def: float
    teams: list[TeamRatingOut]


class GamePredictionOut(BaseModel):
    game_id: str
    season: str
    game_date: str
    status: str
    home_team_id: int
    home_abbr: str
    home_name: str
    home_color: str
    home_score: int | None
    home_power: float
    home_b2b: bool
    home_rest_days: int
    away_team_id: int
    away_abbr: str
    away_name: str
    away_color: str
    away_score: int | None
    away_power: float
    away_b2b: bool
    away_rest_days: int
    home_win_prob: float
    away_win_prob: float
    pred_home_margin: float
    pred_total: float
    has_pbp: bool


class GamesResponse(BaseModel):
    season: str
    total_count: int
    games: list[GamePredictionOut]


class PbpEventOut(BaseModel):
    event_num: int
    period: int
    clock: str
    seconds_elapsed: float
    event_type: str
    team_id: int | None
    team_abbr: str | None
    player_id: int | None
    description: str
    home_score: int
    away_score: int
    home_win_prob: float


class GameDetailResponse(BaseModel):
    game: GamePredictionOut
    pbp: list[PbpEventOut]


class LineupOut(BaseModel):
    season: str
    group_size: int
    lineup_id: str
    team_id: int
    team_abbr: str
    team_color: str
    player_ids: list[int]
    player_names: str
    gp: int
    minutes: float
    possessions: float
    off_rating: float
    def_rating: float
    net_rating: float
    efg_pct: float | None
    ts_pct: float | None
    tov_pct: float | None
    oreb_pct: float | None
    pace: float | None
    plus_minus: float | None


class LineupsResponse(BaseModel):
    season: str
    group_size: int
    total_count: int
    lineups: list[LineupOut]


class ShotPointOut(BaseModel):
    shot_id: str
    player_id: int
    player_name: str
    team_abbr: str
    period: int
    shot_zone_basic: str
    shot_zone_area: str
    shot_distance: float
    loc_x: float
    loc_y: float
    shot_made: bool
    shot_value: int
    action_type: str | None


class ShotZoneSummaryOut(BaseModel):
    zone: str
    fga: int
    fgm: int
    fg_pct: float
    league_fg_pct: float
    diff_vs_league: float
    pps: float
    freq: float


class ShotChartResponse(BaseModel):
    season: str
    total_fga: int
    total_fgm: int
    fg_pct: float
    efg_pct: float
    pps: float
    zones: list[ShotZoneSummaryOut]
    shots: list[ShotPointOut]
