"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, BarChart3, Calendar, Layers, Moon, Sun, Target } from "lucide-react";
import { useAppContext } from "./AppProvider";

const NAV_ITEMS = [
  { href: "/", label: "Players", icon: BarChart3 },
  { href: "/teams", label: "Teams", icon: Activity },
  { href: "/games", label: "Games", icon: Calendar },
  { href: "/lineups", label: "Lineups", icon: Layers },
  { href: "/shots", label: "Shot Charts", icon: Target },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { theme, toggleTheme, season, setSeason, modelVersion, setModelVersion, meta } = useAppContext();
  const seasons = meta?.seasons?.length ? meta.seasons : ["2026-27", "2025-26", "2024-25"];
  const models = meta?.model_versions?.length
    ? meta.model_versions
    : ["rapm_v3", "proj_v3", "rapm_v2", "baseline_v1"];

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <header className="sticky top-0 z-30 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/90 backdrop-blur-md">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
          <div className="flex items-center gap-6">
            <Link href="/" className="flex items-center gap-2.5 shrink-0">
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-md bg-teal-600 dark:bg-teal-500 text-white dark:text-slate-950 font-bold text-xs tracking-tight">
                N+
              </span>
              <div className="leading-tight">
                <div className="text-sm font-semibold tracking-tight">CourtMetric</div>
                <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                  NBA Impact Lab
                </div>
              </div>
            </Link>

            <nav className="hidden md:flex items-center gap-1">
              {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
                const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
                return (
                  <Link
                    key={href}
                    href={href}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                      active
                        ? "bg-teal-500/15 text-teal-700 dark:text-teal-300"
                        : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    {label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            {meta?.data_source && (
              <span
                title={`Data source: ${meta.data_source}`}
                className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    meta.data_source === "live_nba_api" ? "bg-emerald-500" : "bg-amber-500"
                  }`}
                />
                {meta.data_source === "live_nba_api" ? "Live NBA Data" : "Seed Dataset"}
              </span>
            )}

            <label className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
              <span className="hidden sm:inline">Model</span>
              <select
                aria-label="Select impact model"
                value={modelVersion}
                onChange={(e) => setModelVersion(e.target.value)}
                className="num rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs font-medium text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-teal-500/40"
              >
                {models.map((m) => (
                  <option key={m} value={m}>
                    {m === "rapm_v3"
                      ? "rapm_v3 (Current Impact)"
                      : m === "proj_v3"
                        ? "proj_v3 (Age Projected)"
                        : m === "rapm_v2"
                          ? "rapm_v2 (Prior RAPM)"
                          : m}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
              <span className="hidden sm:inline">Season</span>
              <select
                aria-label="Select NBA season"
                value={season}
                onChange={(e) => setSeason(e.target.value)}
                className="num rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-teal-500/40"
              >
                {seasons.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle light or dark mode"
              className="inline-flex items-center justify-center h-8 w-8 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors cursor-pointer"
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* Mobile Nav */}
        <nav className="flex md:hidden items-center gap-1 overflow-x-auto px-4 pb-2">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium whitespace-nowrap ${
                  active
                    ? "bg-teal-500/15 text-teal-700 dark:text-teal-300"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {label}
              </Link>
            );
          })}
        </nav>
      </header>

      <main className="flex-1 max-w-[1440px] w-full mx-auto px-4 sm:px-6 py-6">{children}</main>

      <footer className="border-t border-[var(--border-subtle)] py-4 text-center text-xs text-[var(--text-muted)]">
        CourtMetric Local Analytics Engine · DuckDB + FastAPI + Next.js · Active Model{" "}
        <span className="num font-medium text-[var(--text-secondary)]">{modelVersion}</span>
      </footer>
    </div>
  );
}
