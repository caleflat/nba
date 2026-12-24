export interface TeamMeta {
  team_id: number;
  abbr: string;
  name: string;
  city: string;
  nickname: string;
  conference: string;
  division: string;
  primary_color: string;
  secondary_color: string;
}

export interface MetaResponse {
  seasons: string[];
  current_season: string;
  data_source: string;
  last_updated: string | null;
  teams: TeamMeta[];
}

export interface ScoreboardLeader {
  player_id: number;
  name: string;
  points: number;
  rebounds: number;
  assists: number;
}

export interface ScoreboardGame {
  game_id: string;
  status: "live" | "final" | "scheduled" | string;
  status_text: string;
  period: number;
  game_clock: string;
  home_team_id: number;
  home_abbr: string;
  home_name: string;
  home_color: string;
  home_record: string;
  home_score: number | null;
  away_team_id: number;
  away_abbr: string;
  away_name: string;
  away_color: string;
  away_record: string;
  away_score: number | null;
  broadcast?: string | null;
  spread?: string | null;
  over_under?: number | null;
  home_leader: ScoreboardLeader | null;
  away_leader: ScoreboardLeader | null;
}

export interface ScoreboardResponse {
  game_date: string;
  source: "live_cdn" | "duckdb_fallback" | string;
  games: ScoreboardGame[];
}

export interface StandingRow {
  seed: number;
  team_id: number;
  abbr: string;
  name: string;
  city: string;
  nickname: string;
  conference: string;
  division: string;
  primary_color: string;
  secondary_color: string;
  gp: number;
  wins: number;
  losses: number;
  win_pct: number;
  gb: string;
  home_record: string;
  away_record: string;
  conf_record: string;
  last_10: string;
  streak: string;
  ppg: number;
  oppg: number;
  diff: number;
  off_rtg: number;
  def_rtg: number;
  net_rtg: number;
  pace: number;
}

export interface StandingsResponse {
  season: string;
  league_avg_off: number;
  league_avg_def: number;
  east: StandingRow[];
  west: StandingRow[];
}

export interface LeaderEntry {
  rank: number;
  player_id: number;
  full_name: string;
  team_abbr: string;
  team_color: string;
  position: string;
  gp: number;
  value: number;
  display_value: string;
  secondary: string;
}

export interface LeaderCategory {
  key: string;
  label: string;
  short_label: string;
  leaders: LeaderEntry[];
}

export interface LeadersResponse {
  season: string;
  min_gp: number;
  categories: LeaderCategory[];
}

export interface HomeResponse {
  meta: MetaResponse;
  standings: StandingsResponse;
  leaders: LeadersResponse;
}

export interface PlayerStat {
  rank: number;
  season: string;
  player_id: number;
  full_name: string;
  team_id: number;
  team_abbr: string;
  team_color: string;
  position: string;
  age: number | null;
  height: string | null;
  weight: number | null;
  gp: number;
  minutes: number;
  mpg: number;
  ppg: number;
  rpg: number;
  oreb_pg: number;
  dreb_pg: number;
  apg: number;
  spg: number;
  bpg: number;
  tov_pg: number;
  pf_pg: number;
  fgm_pg: number;
  fga_pg: number;
  fg_pct: number;
  fg3m_pg: number;
  fg3a_pg: number;
  fg3_pct: number;
  ftm_pg: number;
  fta_pg: number;
  ft_pct: number;
  ts_pct: number;
  efg_pct: number;
  usg_pct: number;
  plus_minus_pg: number;
  pts_total: number;
  reb_total: number;
  dreb_total?: number;
  ast_total: number;
  stl_total: number;
  blk_total: number;
  stocks_pg?: number;
  stocks_total?: number;
  pf_total?: number;
  fg3m_total: number;
  off_rating?: number | null;
  def_rating?: number | null;
  net_rating?: number | null;
  def_on_off?: number | null;
  ast_pct?: number | null;
  reb_pct?: number | null;
}

export interface PlayerStatsResponse {
  season: string;
  per_mode: string;
  total_count: number;
  players: PlayerStat[];
}

export interface PlayerSeasonSplit {
  season: string;
  team_id: number;
  team_abbr: string;
  team_color: string;
  age: number | null;
  gp: number;
  mpg: number;
  ppg: number;
  rpg: number;
  apg: number;
  spg: number;
  bpg: number;
  tov_pg: number;
  fgm_pg: number;
  fga_pg: number;
  fg_pct: number;
  fg3m_pg: number;
  fg3a_pg: number;
  fg3_pct: number;
  ftm_pg: number;
  fta_pg: number;
  ft_pct: number;
  ts_pct: number;
  efg_pct: number;
  plus_minus_pg: number;
  dreb_pg?: number;
  pf_pg?: number;
  stocks_pg?: number;
  off_rating?: number | null;
  def_rating?: number | null;
  net_rating?: number | null;
  def_on_off?: number | null;
}

export interface PlayerMetricRank {
  percentile: number;
  rank: number;
  pool_size: number;
}

export interface PlayerPercentiles {
  season: string;
  qualified: boolean;
  pool_size: number;
  min_gp: number;
  min_minutes: number;
  ppg?: PlayerMetricRank | null;
  rpg?: PlayerMetricRank | null;
  apg?: PlayerMetricRank | null;
  ts_pct?: PlayerMetricRank | null;
  def_rating?: PlayerMetricRank | null;
  def_on_off?: PlayerMetricRank | null;
}

export interface PlayerProfileResponse {
  player_id: number;
  full_name: string;
  team_id: number;
  team_abbr: string;
  team_name: string;
  team_color: string;
  team_secondary_color: string;
  position: string;
  age: number | null;
  height: string | null;
  weight: number | null;
  seasons: PlayerSeasonSplit[];
  career: PlayerSeasonSplit | null;
  percentiles?: PlayerPercentiles | null;
  top_lineups: Lineup[];
}

export interface GamePrediction {
  game_id: string;
  season: string;
  game_date: string;
  status: "final" | "scheduled" | "live" | string;
  status_text?: string | null;
  broadcast?: string | null;
  spread?: string | null;
  over_under?: number | null;
  home_team_id: number;
  home_abbr: string;
  home_name: string;
  home_color: string;
  home_score: number | null;
  home_record: string;
  home_b2b: boolean;
  home_rest_days: number;
  away_team_id: number;
  away_abbr: string;
  away_name: string;
  away_color: string;
  away_score: number | null;
  away_record: string;
  away_b2b: boolean;
  away_rest_days: number;
  home_win_prob: number;
  away_win_prob: number;
  pred_home_margin: number;
  pred_total: number;
  has_pbp: boolean;
  has_shots: boolean;
}

export interface GamesResponse {
  season: string;
  total_count: number;
  games: GamePrediction[];
}

export interface PeriodScore {
  period: number;
  period_type: string;
  score: number;
}

export interface BoxScoreTeamStats {
  fgm: number;
  fga: number;
  fg_pct: number;
  fg3m: number;
  fg3a: number;
  fg3_pct: number;
  ftm: number;
  fta: number;
  ft_pct: number;
  reb: number;
  oreb: number;
  dreb: number;
  ast: number;
  stl: number;
  blk: number;
  tov: number;
  pf: number;
  pts_in_paint: number;
  fast_break_pts: number;
  pts_from_tov: number;
  bench_pts: number;
  biggest_lead: number;
}

export interface BoxScorePlayer {
  player_id: number;
  name: string;
  jersey: string;
  position: string;
  starter: boolean;
  minutes: string;
  minutes_sec: number;
  pts: number;
  reb: number;
  oreb: number;
  dreb: number;
  ast: number;
  stl: number;
  blk: number;
  tov: number;
  pf: number;
  fgm: number;
  fga: number;
  fg3m: number;
  fg3a: number;
  ftm: number;
  fta: number;
  plus_minus: number;
}

export interface BoxScoreTeam {
  team_id: number;
  abbr: string;
  name: string;
  score: number;
  periods: PeriodScore[];
  team_stats: BoxScoreTeamStats;
  players: BoxScorePlayer[];
}

export interface GameBoxScore {
  game_id: string;
  status: string;
  status_text: string;
  period: number;
  game_clock: string;
  arena: string | null;
  attendance: number | null;
  away: BoxScoreTeam;
  home: BoxScoreTeam;
}

export interface PbpEvent {
  event_num: number;
  period: number;
  clock: string;
  seconds_elapsed: number;
  event_type: string;
  team_id: number | null;
  team_abbr: string | null;
  player_id: number | null;
  description: string;
  home_score: number;
  away_score: number;
  home_win_prob: number;
}

export interface GameDetailResponse {
  game: GamePrediction;
  boxscore: GameBoxScore | null;
  pbp: PbpEvent[];
  shots: ShotChartResponse | null;
}

export interface Lineup {
  season: string;
  group_size: number;
  lineup_id: string;
  team_id: number;
  team_abbr: string;
  team_color: string;
  player_ids: number[];
  player_names: string;
  gp: number;
  minutes: number;
  possessions: number;
  off_rating: number;
  def_rating: number;
  net_rating: number;
  efg_pct: number | null;
  ts_pct: number | null;
  tov_pct: number | null;
  oreb_pct: number | null;
  pace: number | null;
  plus_minus: number | null;
}

export interface LineupsResponse {
  season: string;
  group_size: number;
  total_count: number;
  lineups: Lineup[];
}

export interface ShotPoint {
  shot_id: string;
  player_id: number;
  player_name: string;
  team_abbr: string;
  period: number;
  shot_zone_basic: string;
  shot_zone_area: string;
  shot_distance: number;
  loc_x: number;
  loc_y: number;
  shot_made: boolean;
  shot_value: number;
  action_type: string | null;
}

export interface ShotZoneSummary {
  zone: string;
  fga: number;
  fgm: number;
  fg_pct: number;
  league_fg_pct: number;
  diff_vs_league: number;
  pps: number;
  freq: number;
}

export interface ShotChartResponse {
  season: string;
  total_fga: number;
  total_fgm: number;
  fg_pct: number;
  efg_pct: number;
  pps: number;
  zones: ShotZoneSummary[];
  shots: ShotPoint[];
}

export interface TeamDetailResponse {
  season: string;
  standing: StandingRow;
  roster: PlayerStat[];
  recent_games: GamePrediction[];
  upcoming_games: GamePrediction[];
  top_lineups: Lineup[];
}

export interface SearchPlayerResult {
  player_id: number;
  full_name: string;
  team_abbr: string;
  team_color: string;
  position: string;
  ppg: number;
}

export interface SearchTeamResult {
  team_id: number;
  abbr: string;
  name: string;
  conference: string;
  primary_color: string;
}

export interface SearchResponse {
  query: string;
  players: SearchPlayerResult[];
  teams: SearchTeamResult[];
}

export interface InjuryEntry {
  injury_id: string;
  player_id: number | null;
  full_name: string;
  position: string;
  team_abbr: string;
  team_name: string;
  team_color: string;
  status: string;
  injury: string;
  return_date: string | null;
  comment: string | null;
  updated_at: string | null;
}

export interface InjuriesResponse {
  total_count: number;
  out_count: number;
  dtd_count: number;
  injuries: InjuryEntry[];
}
