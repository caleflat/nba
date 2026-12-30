"""Pydantic response schemas for the FiveOnFive NBA FastAPI service."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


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
    data_source: str
    last_updated: str | None
    teams: list[TeamMetaOut]


# ---------------------------------------------------------------------------
# Live Scoreboard
# ---------------------------------------------------------------------------


class ScoreboardLeaderOut(BaseModel):
    player_id: int
    name: str
    points: int
    rebounds: int
    assists: int


class ScoreboardGameOut(BaseModel):
    game_id: str
    status: str  # 'live' | 'final' | 'scheduled'
    status_text: str
    period: int
    game_clock: str
    home_team_id: int
    home_abbr: str
    home_name: str
    home_color: str
    home_record: str
    home_score: int | None
    away_team_id: int
    away_abbr: str
    away_name: str
    away_color: str
    away_record: str
    away_score: int | None
    broadcast: str | None = None
    spread: str | None = None
    over_under: float | None = None
    home_leader: ScoreboardLeaderOut | None = None
    away_leader: ScoreboardLeaderOut | None = None


class ScoreboardResponse(BaseModel):
    game_date: str
    source: str  # 'live_cdn' | 'duckdb_fallback'
    games: list[ScoreboardGameOut]


# ---------------------------------------------------------------------------
# Official Conference Standings & Team Efficiency
# ---------------------------------------------------------------------------


class StandingRowOut(BaseModel):
    seed: int
    team_id: int
    abbr: str
    name: str
    city: str
    nickname: str
    conference: str
    division: str
    primary_color: str
    secondary_color: str
    gp: int
    wins: int
    losses: int
    win_pct: float
    gb: str  # "-" for 1st, "1.5", etc.
    home_record: str
    away_record: str
    conf_record: str
    last_10: str
    streak: str
    ppg: float
    oppg: float
    diff: float
    off_rtg: float
    def_rtg: float
    net_rtg: float
    pace: float


class StandingsResponse(BaseModel):
    season: str
    league_avg_off: float
    league_avg_def: float
    east: list[StandingRowOut]
    west: list[StandingRowOut]


# ---------------------------------------------------------------------------
# League Leaders (Objective NBA Categories)
# ---------------------------------------------------------------------------


class LeaderEntryOut(BaseModel):
    rank: int
    player_id: int
    full_name: str
    team_abbr: str
    team_color: str
    position: str
    gp: int
    value: float
    display_value: str
    secondary: str


class LeaderCategoryOut(BaseModel):
    key: str
    label: str
    short_label: str
    leaders: list[LeaderEntryOut]


class LeadersResponse(BaseModel):
    season: str
    min_gp: int
    categories: list[LeaderCategoryOut]


class HomeResponse(BaseModel):
    meta: MetaResponse
    standings: StandingsResponse
    leaders: LeadersResponse


# ---------------------------------------------------------------------------
# Official Player Stats & Player Profiles
# ---------------------------------------------------------------------------


class PlayerStatOut(BaseModel):
    rank: int
    season: str
    player_id: int
    full_name: str
    team_id: int
    team_abbr: str
    team_color: str
    position: str
    age: float | None
    height: str | None
    weight: int | None
    gp: int
    minutes: float
    mpg: float
    ppg: float
    rpg: float
    oreb_pg: float
    dreb_pg: float
    apg: float
    spg: float
    bpg: float
    tov_pg: float
    pf_pg: float
    fgm_pg: float
    fga_pg: float
    fg_pct: float
    fg3m_pg: float
    fg3a_pg: float
    fg3_pct: float
    ftm_pg: float
    fta_pg: float
    ft_pct: float
    ts_pct: float
    efg_pct: float
    usg_pct: float
    plus_minus_pg: float
    pts_total: int
    reb_total: int
    dreb_total: int = 0
    ast_total: int
    stl_total: int
    blk_total: int
    stocks_pg: float = 0.0
    stocks_total: int = 0
    pf_total: int = 0
    fg3m_total: int
    off_rating: float | None = None
    def_rating: float | None = None
    net_rating: float | None = None
    def_on_off: float | None = None
    ast_pct: float | None = None
    reb_pct: float | None = None


class PlayerStatsResponse(BaseModel):
    season: str
    per_mode: str
    total_count: int
    players: list[PlayerStatOut]


class PlayerSeasonSplitOut(BaseModel):
    season: str
    team_id: int
    team_abbr: str
    team_color: str
    age: float | None
    gp: int
    mpg: float
    ppg: float
    rpg: float
    apg: float
    spg: float
    bpg: float
    tov_pg: float
    fgm_pg: float
    fga_pg: float
    fg_pct: float
    fg3m_pg: float
    fg3a_pg: float
    fg3_pct: float
    ftm_pg: float
    fta_pg: float
    ft_pct: float
    ts_pct: float
    efg_pct: float
    plus_minus_pg: float
    dreb_pg: float = 0.0
    pf_pg: float = 0.0
    stocks_pg: float = 0.0
    off_rating: float | None = None
    def_rating: float | None = None
    net_rating: float | None = None
    def_on_off: float | None = None


class PlayerMetricRankOut(BaseModel):
    percentile: int
    rank: int
    pool_size: int


class PlayerPercentilesOut(BaseModel):
    season: str
    qualified: bool
    pool_size: int
    min_gp: int
    min_minutes: int
    ppg: PlayerMetricRankOut | None = None
    rpg: PlayerMetricRankOut | None = None
    apg: PlayerMetricRankOut | None = None
    ts_pct: PlayerMetricRankOut | None = None
    def_rating: PlayerMetricRankOut | None = None
    def_on_off: PlayerMetricRankOut | None = None


class PlayerProfileResponse(BaseModel):
    player_id: int
    full_name: str
    team_id: int
    team_abbr: str
    team_name: str
    team_color: str
    team_secondary_color: str
    position: str
    age: float | None
    height: str | None
    weight: int | None
    seasons: list[PlayerSeasonSplitOut]
    career: PlayerSeasonSplitOut | None
    percentiles: PlayerPercentilesOut | None = None
    top_lineups: list[LineupOut]


# ---------------------------------------------------------------------------
# Games, Live Box Scores, Play-by-Play & Game Center
# ---------------------------------------------------------------------------


class GamePredictionOut(BaseModel):
    game_id: str
    season: str
    game_date: str
    status: str
    status_text: str | None = None
    broadcast: str | None = None
    spread: str | None = None
    over_under: float | None = None
    home_team_id: int
    home_abbr: str
    home_name: str
    home_color: str
    home_score: int | None
    home_record: str
    home_b2b: bool
    home_rest_days: int
    away_team_id: int
    away_abbr: str
    away_name: str
    away_color: str
    away_score: int | None
    away_record: str
    away_b2b: bool
    away_rest_days: int
    home_win_prob: float
    away_win_prob: float
    pred_home_margin: float
    pred_total: float
    has_pbp: bool
    has_shots: bool


class GamesResponse(BaseModel):
    season: str
    total_count: int
    games: list[GamePredictionOut]


class PeriodScoreOut(BaseModel):
    period: int
    period_type: str
    score: int


class BoxScoreTeamStatsOut(BaseModel):
    fgm: int
    fga: int
    fg_pct: float
    fg3m: int
    fg3a: int
    fg3_pct: float
    ftm: int
    fta: int
    ft_pct: float
    reb: int
    oreb: int
    dreb: int
    ast: int
    stl: int
    blk: int
    tov: int
    pf: int
    pts_in_paint: int
    fast_break_pts: int
    pts_from_tov: int
    bench_pts: int
    biggest_lead: int


class BoxScorePlayerOut(BaseModel):
    player_id: int
    name: str
    jersey: str
    position: str
    starter: bool
    minutes: str
    minutes_sec: int
    pts: int
    reb: int
    oreb: int
    dreb: int
    ast: int
    stl: int
    blk: int
    tov: int
    pf: int
    fgm: int
    fga: int
    fg3m: int
    fg3a: int
    ftm: int
    fta: int
    plus_minus: int


class BoxScoreTeamOut(BaseModel):
    team_id: int
    abbr: str
    name: str
    score: int
    periods: list[PeriodScoreOut]
    team_stats: BoxScoreTeamStatsOut
    players: list[BoxScorePlayerOut]


class GameBoxScoreOut(BaseModel):
    game_id: str
    status: str
    status_text: str
    period: int
    game_clock: str
    arena: str | None = None
    attendance: int | None = None
    away: BoxScoreTeamOut
    home: BoxScoreTeamOut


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
    boxscore: GameBoxScoreOut | None = None
    pbp: list[PbpEventOut]
    shots: ShotChartResponse | None = None


# ---------------------------------------------------------------------------
# Lineups & Shot Charts
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Team Hub & Global Search
# ---------------------------------------------------------------------------


class TeamDetailResponse(BaseModel):
    season: str
    standing: StandingRowOut
    roster: list[PlayerStatOut]
    recent_games: list[GamePredictionOut]
    upcoming_games: list[GamePredictionOut]
    top_lineups: list[LineupOut]


class SearchPlayerResult(BaseModel):
    player_id: int
    full_name: str
    team_abbr: str
    team_color: str
    position: str
    ppg: float


class SearchTeamResult(BaseModel):
    team_id: int
    abbr: str
    name: str
    conference: str
    primary_color: str


class SearchResponse(BaseModel):
    query: str
    players: list[SearchPlayerResult]
    teams: list[SearchTeamResult]


class InjuryEntryOut(BaseModel):
    injury_id: str
    player_id: int | None = None
    full_name: str
    position: str
    team_abbr: str
    team_name: str
    team_color: str
    status: str
    injury: str
    return_date: str | None = None
    comment: str | None = None
    updated_at: str | None = None


class InjuriesResponse(BaseModel):
    total_count: int
    out_count: int
    dtd_count: int
    injuries: list[InjuryEntryOut]


class VisitIn(BaseModel):
    session_id: str = ""
    path: str = "/"
    referrer: str | None = None


class AlertRegistrationIn(BaseModel):
    """Which push alerts one Apple Watch wants. An empty `alerts` list turns them off."""

    token: str = Field(pattern=r"^[0-9a-f]{64,200}$")
    team: str = Field(pattern=r"^[A-Z]{3}$")
    alerts: list[Literal["tipoff", "close", "final"]] = Field(max_length=3)
    sandbox: bool = False


# Resolve forward refs (PlayerProfileResponse -> LineupOut, GameDetailResponse -> ShotChartResponse)
PlayerProfileResponse.model_rebuild()
GameDetailResponse.model_rebuild()
