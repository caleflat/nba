"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import type { MetaResponse } from "@/lib/types";
import { api } from "@/lib/api";

type Theme = "light" | "dark";

interface AppContextValue {
  theme: Theme;
  toggleTheme: () => void;
  season: string;
  setSeason: (s: string) => void;
  modelVersion: string;
  setModelVersion: (m: string) => void;
  meta: MetaResponse | null;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>("dark");
  const [season, setSeason] = useState<string>("2026-27");
  const [modelVersion, setModelVersion] = useState<string>("rapm_v3");
  const [meta, setMeta] = useState<MetaResponse | null>(null);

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
        if (m.model_versions?.length) {
          setModelVersion((prev) =>
            m.model_versions.includes(prev)
              ? prev
              : m.model_versions.includes("rapm_v3")
                ? "rapm_v3"
                : m.model_versions.includes("rapm_v2")
                  ? "rapm_v2"
                  : m.model_versions[0]
          );
        }
      })
      .catch(() => {
        // Handled per-page if API is offline
      });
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
    <AppContext.Provider
      value={{ theme, toggleTheme, season, setSeason, modelVersion, setModelVersion, meta }}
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
