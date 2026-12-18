"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import type { MetaResponse, ScoreboardResponse } from "@/lib/types";
import { api } from "@/lib/api";

type Theme = "light" | "dark";

interface AppContextValue {
  theme: Theme;
  toggleTheme: () => void;
  season: string;
  setSeason: (s: string) => void;
  meta: MetaResponse | null;
  scoreboard: ScoreboardResponse | null;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>("light");
  const [season, setSeason] = useState<string>("2026-27");
  const [meta, setMeta] = useState<MetaResponse | null>(() => api.peekMeta());
  const [scoreboard, setScoreboard] = useState<ScoreboardResponse | null>(() =>
    api.peekScoreboard()
  );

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

  useEffect(() => {
    let active = true;
    const load = (force = false) => {
      api
        .getScoreboard(force)
        .then((sb) => {
          if (active) setScoreboard(sb);
        })
        .catch(() => {});
    };
    load(false);
    const timer = window.setInterval(() => load(true), 45_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  // Quietly warm core tab data after initial paint so tab navigation is instant
  useEffect(() => {
    const currentSeason = meta?.current_season ?? "2026-27";
    const timer = window.setTimeout(() => {
      api.prefetchRouteData("/", season, currentSeason);
      api.prefetchRouteData("/games", season, currentSeason);
      api.prefetchRouteData("/stats", season, currentSeason);
      api.prefetchRouteData("/lineups", season, currentSeason);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [season, meta?.current_season]);

  const toggleTheme = () => {
    setTheme((prev) => {
      const next: Theme = prev === "dark" ? "light" : "dark";
      window.localStorage.setItem("nba-theme", next);
      document.documentElement.classList.toggle("dark", next === "dark");
      return next;
    });
  };

  return (
    <AppContext.Provider value={{ theme, toggleTheme, season, setSeason, meta, scoreboard }}>
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useAppContext must be used within AppProvider");
  return ctx;
}
