"use client";

import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import type { MetaResponse, ScoreboardGame, ScoreboardResponse } from "@/lib/types";
import { api } from "@/lib/api";

type Theme = "light" | "dark";
export type WsStatus = "connected" | "connecting" | "offline";
export type ScoreFlashMap = Record<string, { home?: boolean; away?: boolean }>;

interface AppContextValue {
  theme: Theme;
  toggleTheme: () => void;
  season: string;
  setSeason: (s: string) => void;
  meta: MetaResponse | null;
  scoreboard: ScoreboardResponse | null;
  wsStatus: WsStatus;
  scoreFlash: ScoreFlashMap;
}

const AppContext = createContext<AppContextValue | null>(null);

const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "";

function mergeScoreboards(
  prev: ScoreboardResponse | null,
  incoming: ScoreboardResponse
): { merged: ScoreboardResponse; flashes: ScoreFlashMap } {
  if (!prev || prev.games.length === 0) {
    return { merged: incoming, flashes: {} };
  }

  const prevByMatchup = new Map<string, ScoreboardGame>();
  for (const g of prev.games) {
    prevByMatchup.set(`${g.away_abbr}@${g.home_abbr}`, g);
  }

  const flashes: ScoreFlashMap = {};
  const mergedGames = incoming.games.map((g) => {
    const key = `${g.away_abbr}@${g.home_abbr}`;
    const old = prevByMatchup.get(key);
    // Preserve official NBA game_id from DuckDB/HTTP scoreboard so /games/{id} resolves cleanly
    const resolvedId = old?.game_id && old.game_id.startsWith("00") ? old.game_id : g.game_id;

    if (old) {
      const homeChanged =
        g.home_score !== null && old.home_score !== null && g.home_score !== old.home_score;
      const awayChanged =
        g.away_score !== null && old.away_score !== null && g.away_score !== old.away_score;
      if (homeChanged || awayChanged) {
        flashes[resolvedId] = { home: homeChanged, away: awayChanged };
      }
    }

    return {
      ...g,
      game_id: resolvedId,
      home_team_id: old?.home_team_id || g.home_team_id,
      away_team_id: old?.away_team_id || g.away_team_id,
      home_leader: g.home_leader ?? old?.home_leader ?? null,
      away_leader: g.away_leader ?? old?.away_leader ?? null,
    };
  });

  return {
    merged: {
      game_date: incoming.game_date || prev.game_date,
      source: incoming.source,
      games: mergedGames,
    },
    flashes,
  };
}

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>("light");
  const [season, setSeason] = useState<string>("2026-27");
  const [meta, setMeta] = useState<MetaResponse | null>(() => api.peekMeta());
  const [scoreboard, setScoreboard] = useState<ScoreboardResponse | null>(() =>
    api.peekScoreboard()
  );
  const [wsStatus, setWsStatus] = useState<WsStatus>(WS_URL ? "connecting" : "offline");
  const [scoreFlash, setScoreFlash] = useState<ScoreFlashMap>({});
  const flashTimerRef = useRef<number | null>(null);

  useEffect(() => {
    const saved = window.localStorage.getItem("nba-theme") as Theme | null;
    const initial: Theme =
      saved === "light" || saved === "dark"
        ? saved
        : window.matchMedia("(prefers-color-scheme: dark)").matches
          ? "dark"
          : "light";
    setTheme(initial);
    document.documentElement.classList.toggle("dark", initial === "dark");
  }, []);

  useEffect(() => {
    api
      .getMeta()
      .then((m) => {
        setMeta(m);
        if (m.current_season) {
          setSeason((prev) => (m.seasons.includes(prev) ? prev : m.current_season));
        }
      })
      .catch(() => {});
  }, []);

  // Initial HTTP scoreboard load (gets DuckDB NBA game_ids) + fallback polling when WS is offline
  useEffect(() => {
    let active = true;
    api
      .getScoreboard(false)
      .then((sb) => {
        if (active) setScoreboard(sb);
      })
      .catch(() => {});

    const fallbackTimer = window.setInterval(() => {
      if (document.visibilityState !== "visible") return;
      if (WS_URL && wsStatus === "connected") return;
      api
        .getScoreboard(true)
        .then((sb) => {
          if (active) setScoreboard(sb);
        })
        .catch(() => {});
    }, 30_000);

    return () => {
      active = false;
      window.clearInterval(fallbackTimer);
    };
  }, [wsStatus]);

  // Live AWS API Gateway WebSocket stream (5-second diff push during live games)
  useEffect(() => {
    if (!WS_URL) {
      setWsStatus("offline");
      return;
    }

    let closed = false;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let attempt = 0;

    const connect = () => {
      if (closed || document.visibilityState === "hidden") return;
      setWsStatus("connecting");
      try {
        ws = new WebSocket(WS_URL);
      } catch {
        setWsStatus("offline");
        return;
      }

      ws.addEventListener("open", () => {
        attempt = 0;
        setWsStatus("connected");
        try {
          ws?.send(JSON.stringify({ action: "sync" }));
        } catch {
          // Ignore send error on closing socket
        }
      });

      ws.addEventListener("message", (ev) => {
        try {
          const msg = JSON.parse(String(ev.data)) as {
            type?: string;
            payload?: ScoreboardResponse;
          };
          if (msg.type === "scoreboard" && msg.payload) {
            setScoreboard((prev) => {
              const { merged, flashes } = mergeScoreboards(prev, msg.payload!);
              if (Object.keys(flashes).length > 0) {
                setScoreFlash(flashes);
                if (flashTimerRef.current) window.clearTimeout(flashTimerRef.current);
                flashTimerRef.current = window.setTimeout(() => setScoreFlash({}), 2400);
              }
              return merged;
            });
          }
        } catch {
          // Ignore malformed frame
        }
      });

      ws.addEventListener("close", () => {
        if (closed) return;
        setWsStatus("offline");
        const delay = Math.min(30_000, 1500 * Math.pow(2, attempt));
        attempt += 1;
        reconnectTimer = window.setTimeout(connect, delay);
      });

      ws.addEventListener("error", () => {
        ws?.close();
      });
    };

    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        if (!ws || ws.readyState === WebSocket.CLOSED) {
          attempt = 0;
          connect();
        }
      } else if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };

    connect();
    document.addEventListener("visibilitychange", onVisibilityChange);

    return () => {
      closed = true;
      document.removeEventListener("visibilitychange", onVisibilityChange);
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      if (flashTimerRef.current) window.clearTimeout(flashTimerRef.current);
      ws?.close();
    };
  }, []);

  // Quietly warm core tab data ONLY after meta resolves (avoids cold-start thundering herd)
  useEffect(() => {
    if (!meta) return;
    const currentSeason = meta.current_season ?? "2026-27";
    const timer = window.setTimeout(() => {
      api.prefetchRouteData("/", season, currentSeason);
      api.prefetchRouteData("/games", season, currentSeason);
      api.prefetchRouteData("/stats", season, currentSeason);
      api.prefetchRouteData("/lineups", season, currentSeason);
    }, 400);
    return () => window.clearTimeout(timer);
  }, [season, meta]);

  const toggleTheme = () => {
    setTheme((prev) => {
      const next: Theme = prev === "dark" ? "light" : "dark";
      window.localStorage.setItem("nba-theme", next);
      document.documentElement.classList.toggle("dark", next === "dark");
      return next;
    });
  };

  return (
    <AppContext.Provider
      value={{ theme, toggleTheme, season, setSeason, meta, scoreboard, wsStatus, scoreFlash }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useAppContext must be used within AppProvider");
  return ctx;
}
