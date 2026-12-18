import type {
  GameDetailResponse,
  GamesResponse,
  LineupsResponse,
  MetaResponse,
  PlayerLeaderboardResponse,
  ShotChartResponse,
  TeamRatingsResponse,
} from "./types";

async function fetchJson<T>(path: string, params?: Record<string, string | number | undefined | null>): Promise<T> {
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

  getPlayers: (params: {
    season: string;
    model_version?: string;
    team?: string;
    position?: string;
    min_minutes?: number;
    search?: string;
    sort_by?: string;
    sort_dir?: "asc" | "desc";
    limit?: number;
  }) => fetchJson<PlayerLeaderboardResponse>("/api/players", params),

  getTeams: (params: { season: string; conference?: string; model_version?: string }) =>
    fetchJson<TeamRatingsResponse>("/api/teams", params),

  getGames: (params: {
    season: string;
    model_version?: string;
    status?: "all" | "scheduled" | "final";
    team?: string;
    limit?: number;
  }) => fetchJson<GamesResponse>("/api/games", params),

  getGameDetail: (gameId: string) => fetchJson<GameDetailResponse>(`/api/games/${encodeURIComponent(gameId)}`),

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
    period?: number;
    limit?: number;
  }) => fetchJson<ShotChartResponse>("/api/shots", params),
};

export function fmtSigned(val: number, digits = 1): string {
  const fixed = val.toFixed(digits);
  return val > 0 ? `+${fixed}` : fixed;
}

export function fmtPct(val: number | null | undefined, digits = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return `${(val * 100).toFixed(digits)}%`;
}
