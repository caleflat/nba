"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  Calendar,
  Home,
  Layers,
  Moon,
  Sun,
  Target,
  Trophy,
} from "lucide-react";
import { useAppContext } from "./AppProvider";
import { ScoreboardTicker } from "./ScoreboardTicker";
import { GlobalSearch } from "./GlobalSearch";
import { api } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Home", icon: Home },
  { href: "/games", label: "Scores", icon: Calendar },
  { href: "/standings", label: "Standings", icon: Trophy },
  { href: "/stats", label: "Stats", icon: BarChart3 },
  { href: "/shots", label: "Shot Charts", icon: Target },
  { href: "/lineups", label: "Lineups", icon: Layers },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { theme, toggleTheme, season, setSeason, meta } = useAppContext();
  const seasons = meta?.seasons?.length
    ? meta.seasons
    : ["2026-27", "2025-26", "2024-25", "2023-24", "2022-23"];

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Live ESPN-style Scoreboard Ticker */}
      <ScoreboardTicker />

      {/* Main Broadcast Navigation */}
      <header className="sticky top-0 z-30 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 backdrop-blur-md">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-3">
          <div className="flex items-center gap-5 min-w-0">
            <Link href="/" className="flex items-center gap-2.5 shrink-0 group">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-md bg-red-600 text-white font-black text-xs tracking-tighter shadow-sm group-hover:bg-red-700 transition-colors">
                5v5
              </span>
              <div className="leading-none">
                <div className="text-sm font-extrabold tracking-tight">FiveOnFive</div>
                <div className="text-[10px] font-semibold uppercase tracking-widest text-red-600 dark:text-red-400 mt-0.5">
                  NBA Hub
                </div>
              </div>
            </Link>

            <nav className="hidden lg:flex items-center gap-0.5">
              {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
                const active =
                  href === "/"
                    ? pathname === "/"
                    : pathname === href ||
                      pathname.startsWith(`${href}/`) ||
                      (href === "/standings" && pathname.startsWith("/teams")) ||
                      (href === "/stats" && pathname.startsWith("/players"));
                return (
                  <Link
                    key={href}
                    href={href}
                    prefetch
                    onMouseEnter={() =>
                      api.prefetchRouteData(href, season, meta?.current_season ?? "2026-27")
                    }
                    onFocus={() =>
                      api.prefetchRouteData(href, season, meta?.current_season ?? "2026-27")
                    }
                    className={`relative inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-xs font-semibold transition-colors ${
                      active
                        ? "text-red-600 dark:text-red-400 bg-red-500/10"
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

          <div className="flex items-center gap-2">
            <GlobalSearch />

            <label className="flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
              <span className="sr-only">Season</span>
              <select
                aria-label="Select NBA season"
                value={season}
                onChange={(e) => setSeason(e.target.value)}
                className="num rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1.5 text-xs font-semibold text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-red-500/35"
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
              className="inline-flex items-center justify-center h-8 w-8 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] transition-colors cursor-pointer shrink-0"
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* Mobile / Tablet Nav */}
        <nav className="flex lg:hidden items-center gap-1 overflow-x-auto px-4 pb-2">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const active =
              href === "/"
                ? pathname === "/"
                : pathname === href ||
                  pathname.startsWith(`${href}/`) ||
                  (href === "/standings" && pathname.startsWith("/teams")) ||
                  (href === "/stats" && pathname.startsWith("/players"));
            return (
              <Link
                key={href}
                href={href}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold whitespace-nowrap ${
                  active
                    ? "bg-red-500/12 text-red-600 dark:text-red-400"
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

      <footer className="border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] py-4 text-center text-xs text-[var(--text-muted)]">
        FiveOnFive NBA · Live Scores, Official Standings, Box Scores, Player Profiles &amp; Shot Charts ·{" "}
        <span className="num font-medium text-[var(--text-secondary)]">{season} Season</span>
      </footer>
    </div>
  );
}
