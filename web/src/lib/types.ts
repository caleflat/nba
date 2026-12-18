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
  model_versions: string[];
  data_source: string;
  last_updated: string | null;
  teams: TeamMeta[];
}

export interface PlayerRating {
  rank: number;
  season: string;
  model_version: string;
  player_id: number;
  full_name: string;
  team_id: number;
  team_abbr: string;
  team_color: string;
  position: string;
  age: number | null;
  gp: number;
  minutes: number;
  mpg: number;
  off_impact: number;
  def_impact: number;
  total_impact: number;
  ewins: number;
  box_prior: number;
  on_off_component: number;
  pts_per_36: number;
  reb_per_36: number;
  ast_per_36: number;
  stl_per_36: number;
  blk_per_36: number;
  tov_per_36: number;
  ts_pct: number;
  usg_pct: number;
  fg3a_rate: number;
  pct_total: number;
  pct_off: number;
  pct_def: number;
  pct_ts: number;
  pct_usg: number;
}

export interface PlayerLeaderboardResponse {
  season: string;
  model_version: string;
  total_count: number;
  players: PlayerRating[];
}

export interface TeamRating {
  rank: number;
  season: string;
  model_version: string;
  team_id: number;
  abbr: string;
  name: string;
  conference: string;
  division: string;
  primary_color: string;
  secondary_color: string;
  gp: number;
  wins: number;
  losses: number;
  win_pct: number;
  off_rtg: number;
  def_rtg: number;
  net_rtg: number;
  adj_off_rtg: number;
  adj_def_rtg: number;
  adj_net_rtg: number;
  sos: number;
  pace: number;
  power_rating: number;
  proj_wins: number;
  proj_losses: number;
  playoff_prob: number;
}

export interface TeamRatingsResponse {
  season: string;
  model_version: string;
  league_avg_off: number;
  league_avg_def: number;
  teams: TeamRating[];
}

export interface GamePrediction {
  game_id: string;
  season: string;
  game_date: string;
  status: "final" | "scheduled" | "live" | string;
  home_team_id: number;
  home_abbr: string;
  home_name: string;
  home_color: string;
  home_score: number | null;
  home_power: number;
  home_b2b: boolean;
  home_rest_days: number;
  away_team_id: number;
  away_abbr: string;
  away_name: string;
  away_color: string;
  away_score: number | null;
  away_power: number;
  away_b2b: boolean;
  away_rest_days: number;
  home_win_prob: number;
  away_win_prob: number;
  pred_home_margin: number;
  pred_total: number;
  has_pbp: boolean;
}

export interface GamesResponse {
  season: string;
  total_count: number;
  games: GamePrediction[];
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
  pbp: PbpEvent[];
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
