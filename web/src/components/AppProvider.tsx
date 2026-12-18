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
  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [scoreboard, setScoreboard] = useState<ScoreboardResponse | null>(null);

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
      .catch(() => {
        // Handled per-page if API is offline
      });
  }, []);

  useEffect(() => {
    let active = true;
    const load = () => {
      api
        .getScoreboard()
        .then((sb) => {
          if (active) setScoreboard(sb);
        })
        .catch(() => {
          // Ticker stays hidden if unavailable
        });
    };
    load();
    const timer = window.setInterval(load, 45_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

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
