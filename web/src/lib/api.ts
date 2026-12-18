import type {
  GameDetailResponse,
  GamesResponse,
  LeadersResponse,
  LineupsResponse,
  MetaResponse,
  PlayerProfileResponse,
  PlayerStatsResponse,
  ScoreboardResponse,
  SearchResponse,
  ShotChartResponse,
  StandingsResponse,
  TeamDetailResponse,
} from "./types";

async function fetchJson<T>(
  path: string,
  params?: Record<string, string | number | undefined | null>
): Promise<T> {
  const qs = new URLSearchParams();
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") {
        qs.set(k, String(v));
      }
    }
  }
  const url = qs.toString() ? `${path}?${qs.toString()}` : path;
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`API error ${res.status}: ${text}`);
  }
  return (await res.json()) as T;
}

export const api = {
  getMeta: () => fetchJson<MetaResponse>("/api/meta"),

  getScoreboard: () => fetchJson<ScoreboardResponse>("/api/scoreboard"),

  getStandings: (params: { season: string }) =>
    fetchJson<StandingsResponse>("/api/standings", params),

  getLeaders: (params: { season: string }) =>
    fetchJson<LeadersResponse>("/api/leaders", params),

  getPlayers: (params: {
    season: string;
    per_mode?: "per_game" | "totals" | "per_36";
    team?: string;
    position?: string;
    min_gp?: number;
    min_minutes?: number;
    search?: string;
    sort_by?: string;
    sort_dir?: "asc" | "desc";
    limit?: number;
    offset?: number;
  }) => fetchJson<PlayerStatsResponse>("/api/players", params),

  getPlayerProfile: (playerId: number | string) =>
    fetchJson<PlayerProfileResponse>(`/api/players/${encodeURIComponent(String(playerId))}`),

  getTeamDetail: (abbr: string, params: { season: string }) =>
    fetchJson<TeamDetailResponse>(`/api/teams/${encodeURIComponent(abbr)}`, params),

  getGames: (params: {
    season: string;
    status?: "all" | "scheduled" | "final";
    team?: string;
    limit?: number;
  }) => fetchJson<GamesResponse>("/api/games", params),

  getGameDetail: (gameId: string) =>
    fetchJson<GameDetailResponse>(`/api/games/${encodeURIComponent(gameId)}`),

  getLineups: (params: {
    season: string;
    group_size: 2 | 3 | 5;
    team?: string;
    min_poss?: number;
    search?: string;
    sort_by?: string;
    sort_dir?: "asc" | "desc";
    limit?: number;
  }) => fetchJson<LineupsResponse>("/api/lineups", params),

  getShots: (params: {
    season: string;
    player_id?: number;
    team?: string;
    game_id?: string;
    period?: number;
    limit?: number;
  }) => fetchJson<ShotChartResponse>("/api/shots", params),

  search: (q: string, season: string) =>
    fetchJson<SearchResponse>("/api/search", { q, season }),
};

export function fmtSigned(val: number, digits = 1): string {
  const fixed = val.toFixed(digits);
  return val > 0 ? `+${fixed}` : fixed;
}

export function fmtPct(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return `${(val * 100).toFixed(digits)}%`;
}

export function fmtWinPct(val: number): string {
  if (val >= 1) return "1.000";
  return val.toFixed(3).replace(/^0/, "");
}

export function formatGameDate(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  if (!y || !m || !d) return isoDate;
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.toLocaleDateString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
}
