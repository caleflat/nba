import type {
  GameDetailResponse,
  GamesResponse,
  HomeResponse,
  InjuriesResponse,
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

type QueryParams = Record<string, string | number | undefined | null>;

interface CacheEntry {
  data: unknown;
  fetchedAt: number;
  ttlMs: number;
}

const RESPONSE_CACHE = new Map<string, CacheEntry>();
const INFLIGHT = new Map<string, Promise<unknown>>();
const MAX_CACHE_ENTRIES = 160;

const DEFAULT_TTL_MS = 5 * 60_000; // 5 minutes for season stats/standings/shots/profiles
const SCOREBOARD_TTL_MS = 30_000; // 30 seconds for live scoreboard
const GAME_DETAIL_TTL_MS = 45_000; // 45 seconds for live/recent game center

function buildUrl(path: string, params?: QueryParams): string {
  const qs = new URLSearchParams();
  if (params) {
    // Sort keys so semantically identical queries hit the exact same cache key
    for (const k of Object.keys(params).sort()) {
      const v = params[k];
      if (v !== undefined && v !== null && v !== "") {
        qs.set(k, String(v));
      }
    }
  }
  const q = qs.toString();
  return q ? `${path}?${q}` : path;
}

function setCache(key: string, data: unknown, ttlMs: number): void {
  if (RESPONSE_CACHE.size >= MAX_CACHE_ENTRIES && !RESPONSE_CACHE.has(key)) {
    const oldestKey = RESPONSE_CACHE.keys().next().value;
    if (oldestKey) RESPONSE_CACHE.delete(oldestKey);
  }
  RESPONSE_CACHE.set(key, { data, fetchedAt: Date.now(), ttlMs });
}

export function peekCache<T>(path: string, params?: QueryParams): T | null {
  const key = buildUrl(path, params);
  const entry = RESPONSE_CACHE.get(key);
  return entry ? (entry.data as T) : null;
}

export function __clearApiCacheForTests(): void {
  RESPONSE_CACHE.clear();
  INFLIGHT.clear();
}

async function fetchJson<T>(
  path: string,
  params?: QueryParams,
  options?: { ttlMs?: number; force?: boolean }
): Promise<T> {
  const url = buildUrl(path, params);
  const ttlMs = options?.ttlMs ?? DEFAULT_TTL_MS;
  const now = Date.now();

  if (!options?.force) {
    const cached = RESPONSE_CACHE.get(url);
    if (cached && now - cached.fetchedAt < cached.ttlMs) {
      return cached.data as T;
    }
  }

  const existing = INFLIGHT.get(url);
  if (existing) {
    return existing as Promise<T>;
  }

  const fetchWithColdStartRetry = async (): Promise<T> => {
    let res = await fetch(url);
    if (res.status === 502 || res.status === 503 || res.status === 504) {
      await new Promise((resolve) => setTimeout(resolve, 1500));
      res = await fetch(url);
    }
    if (!res.ok) {
      const text = await res.text().catch(() => res.statusText);
      throw new Error(`API error ${res.status}: ${text}`);
    }
    const data = (await res.json()) as T;
    setCache(url, data, ttlMs);
    return data;
  };

  const promise = fetchWithColdStartRetry().finally(() => {
    INFLIGHT.delete(url);
  });

  INFLIGHT.set(url, promise);
  return promise;
}

export const api = {
  getMeta: () => fetchJson<MetaResponse>("/api/meta", undefined, { ttlMs: 10 * 60_000 }),
  peekMeta: () => peekCache<MetaResponse>("/api/meta"),

  getHome: async (params: { season: string }): Promise<HomeResponse> => {
    const res = await fetchJson<HomeResponse>("/api/home", params, { ttlMs: DEFAULT_TTL_MS });
    // Hydrate individual endpoint caches so tab switches to /standings, /teams, etc. are instant
    setCache(buildUrl("/api/meta"), res.meta, 10 * 60_000);
    setCache(buildUrl("/api/standings", { season: params.season }), res.standings, DEFAULT_TTL_MS);
    setCache(buildUrl("/api/leaders", { season: params.season }), res.leaders, DEFAULT_TTL_MS);
    return res;
  },
  peekHome: (params: { season: string }) => peekCache<HomeResponse>("/api/home", params),

  getScoreboard: (force = false) =>
    fetchJson<ScoreboardResponse>("/api/scoreboard", undefined, {
      ttlMs: SCOREBOARD_TTL_MS,
      force,
    }),
  peekScoreboard: () => peekCache<ScoreboardResponse>("/api/scoreboard"),

  getStandings: (params: { season: string }) =>
    fetchJson<StandingsResponse>("/api/standings", params),
  peekStandings: (params: { season: string }) =>
    peekCache<StandingsResponse>("/api/standings", params),

  getLeaders: (params: { season: string }) =>
    fetchJson<LeadersResponse>("/api/leaders", params),
  peekLeaders: (params: { season: string }) =>
    peekCache<LeadersResponse>("/api/leaders", params),

  getPlayers: (params: {
    season: string;
    per_mode?: "per_game" | "totals" | "per_36";
    team?: string;
    conference?: "East" | "West";
    position?: string;
    min_gp?: number;
    min_minutes?: number;
    min_mpg?: number;
    min_age?: number;
    max_age?: number;
    filters?: string;
    search?: string;
    sort_by?: string;
    sort_dir?: "asc" | "desc";
    limit?: number;
    offset?: number;
  }) => fetchJson<PlayerStatsResponse>("/api/players", params),
  peekPlayers: (params: {
    season: string;
    per_mode?: "per_game" | "totals" | "per_36";
    team?: string;
    conference?: "East" | "West";
    position?: string;
    min_gp?: number;
    min_minutes?: number;
    min_mpg?: number;
    min_age?: number;
    max_age?: number;
    filters?: string;
    search?: string;
    sort_by?: string;
    sort_dir?: "asc" | "desc";
    limit?: number;
    offset?: number;
  }) => peekCache<PlayerStatsResponse>("/api/players", params),

  getPlayerProfile: (playerId: number | string) =>
    fetchJson<PlayerProfileResponse>(
      `/api/players/${encodeURIComponent(String(playerId))}`
    ),
  peekPlayerProfile: (playerId: number | string) =>
    peekCache<PlayerProfileResponse>(
      `/api/players/${encodeURIComponent(String(playerId))}`
    ),

  getTeamDetail: (abbr: string, params: { season: string }) =>
    fetchJson<TeamDetailResponse>(`/api/teams/${encodeURIComponent(abbr)}`, params),
  peekTeamDetail: (abbr: string, params: { season: string }) =>
    peekCache<TeamDetailResponse>(`/api/teams/${encodeURIComponent(abbr)}`, params),

  getGames: (
    params: {
      season: string;
      status?: "all" | "scheduled" | "final";
      team?: string;
      limit?: number;
    },
    force = false
  ) => fetchJson<GamesResponse>("/api/games", params, { ttlMs: 30_000, force }),
  peekGames: (params: {
    season: string;
    status?: "all" | "scheduled" | "final";
    team?: string;
    limit?: number;
  }) => peekCache<GamesResponse>("/api/games", params),

  getGameDetail: (gameId: string, force = false) =>
    fetchJson<GameDetailResponse>(
      `/api/games/${encodeURIComponent(gameId)}`,
      undefined,
      { ttlMs: 20_000, force }
    ),
  peekGameDetail: (gameId: string) =>
    peekCache<GameDetailResponse>(`/api/games/${encodeURIComponent(gameId)}`),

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
  peekLineups: (params: {
    season: string;
    group_size: 2 | 3 | 5;
    team?: string;
    min_poss?: number;
    search?: string;
    sort_by?: string;
    sort_dir?: "asc" | "desc";
    limit?: number;
  }) => peekCache<LineupsResponse>("/api/lineups", params),

  getShots: (params: {
    season: string;
    player_id?: number;
    team?: string;
    game_id?: string;
    period?: number;
    limit?: number;
  }) => fetchJson<ShotChartResponse>("/api/shots", params),
  peekShots: (params: {
    season: string;
    player_id?: number;
    team?: string;
    game_id?: string;
    period?: number;
    limit?: number;
  }) => peekCache<ShotChartResponse>("/api/shots", params),

  search: (q: string, season: string) =>
    fetchJson<SearchResponse>("/api/search", { q, season }),

  getInjuries: (params?: { team?: string; status?: string }) =>
    fetchJson<InjuriesResponse>("/api/injuries", params, { ttlMs: 180_000 }),
  peekInjuries: (params?: { team?: string; status?: string }) =>
    peekCache<InjuriesResponse>("/api/injuries", params),

  /** Fire-and-forget warm-up for instant tab switches */
  prefetchRouteData: (href: string, season: string, currentSeason = "2026-27") => {
    if (href === "/") {
      void api.getHome({ season }).catch(() => {});
      void api.getInjuries().catch(() => {});
    } else if (href === "/injuries") {
      void api.getInjuries().catch(() => {});
    } else if (href === "/standings") {
      void api.getStandings({ season }).catch(() => {});
    } else if (href === "/stats") {
      void api
        .getPlayers({
          season,
          per_mode: "per_game",
          min_gp: 10,
          sort_by: "ppg",
          sort_dir: "desc",
          limit: 120,
        })
        .catch(() => {});
    } else if (href === "/games") {
      void api
        .getGames({
          season,
          status: season === currentSeason ? "all" : "final",
          limit: 80,
        })
        .catch(() => {});
    } else if (href === "/lineups") {
      void api
        .getLineups({
          season,
          group_size: 5,
          min_poss: season === "2026-27" ? 60 : 150,
          sort_by: "net_rating",
          sort_dir: "desc",
          limit: 120,
        })
        .catch(() => {});
    } else if (href === "/shots") {
      void api.getShots({ season, limit: 2500 }).catch(() => {});
      void api.getPlayers({ season, limit: 300 }).catch(() => {});
    }
  },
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

export function getTodayEtIso(): string {
  try {
    return new Intl.DateTimeFormat("en-CA", {
      timeZone: "America/New_York",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(new Date());
  } catch {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, "0");
    const d = String(now.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }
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

export function formatScoreboardDate(
  isoDate: string | null | undefined,
  compact = false
): string {
  if (!isoDate) return "";
  const [y, m, d] = isoDate.split("-").map(Number);
  if (!y || !m || !d) return isoDate;
  const dt = new Date(Date.UTC(y, m - 1, d));
  const shortMd = dt.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
  if (isoDate === getTodayEtIso()) {
    return compact ? "Today" : `Today · ${shortMd}`;
  }
  if (compact) return shortMd;
  return dt.toLocaleDateString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

export function formatStatusText(statusText: string | null | undefined): string {
  if (!statusText) return "";
  const trimmed = statusText.trim();
  const todayIso = getTodayEtIso();
  if (trimmed === todayIso) return "Today";
  const match = trimmed.match(/^(\d{1,2})\/(\d{1,2})\s*[-–·]\s*(.+)$/);
  if (match) {
    const todayM = Number(todayIso.slice(5, 7));
    const todayD = Number(todayIso.slice(8, 10));
    if (Number(match[1]) === todayM && Number(match[2]) === todayD) {
      return `Today · ${match[3]}`;
    }
  }
  return trimmed;
}
