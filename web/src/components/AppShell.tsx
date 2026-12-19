"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Moon, Sun } from "lucide-react";
import { useAppContext } from "./AppProvider";
import { ScoreboardTicker } from "./ScoreboardTicker";
import { GlobalSearch } from "./GlobalSearch";
import { VisitTracker } from "./VisitTracker";
import { api } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Home" },
  { href: "/games", label: "Scores" },
  { href: "/standings", label: "Standings" },
  { href: "/stats", label: "Stats" },
  { href: "/shots", label: "Shots" },
  { href: "/lineups", label: "Lineups" },
  { href: "/injuries", label: "Injuries" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { theme, toggleTheme, season, setSeason, meta } = useAppContext();
  const seasons = meta?.seasons?.length
    ? meta.seasons
    : ["2026-27", "2025-26", "2024-25", "2023-24", "2022-23"];

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <VisitTracker />
      <ScoreboardTicker />

      <header className="sticky top-0 z-30 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div className="max-w-[1400px] mx-auto px-4 h-11 flex items-center justify-between gap-4">
          <div className="flex items-center gap-6 min-w-0 h-full">
            <Link
              href="/"
              className="text-sm font-black tracking-tight uppercase shrink-0 text-[var(--text-primary)]"
            >
              FiveOnFive
            </Link>

            <nav className="hidden md:flex items-stretch h-full">
              {NAV_ITEMS.map(({ href, label }) => {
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
                    className={`inline-flex items-center px-3 text-xs font-semibold border-b-2 transition-colors ${
                      active
                        ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                        : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2">
            <GlobalSearch />

            <select
              aria-label="Select NBA season"
              value={season}
              onChange={(e) => setSeason(e.target.value)}
              className="num border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs font-semibold text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent)]"
            >
              {seasons.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle light or dark mode"
              className="inline-flex items-center justify-center h-7 w-7 border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer shrink-0"
            >
              {theme === "dark" ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>

        {/* Mobile Nav */}
        <nav className="flex md:hidden items-center gap-1 overflow-x-auto px-4 border-t border-[var(--border-subtle)]">
          {NAV_ITEMS.map(({ href, label }) => {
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
                className={`px-2.5 py-2 text-xs font-semibold whitespace-nowrap border-b-2 ${
                  active
                    ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                    : "border-transparent text-[var(--text-muted)]"
                }`}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      </header>

      <main className="flex-1 max-w-[1400px] w-full mx-auto px-4 py-4">{children}</main>

      <footer className="border-t border-[var(--border-subtle)] py-3 text-center text-[11px] text-[var(--text-muted)]">
        FiveOnFive · {season} NBA Season
      </footer>
    </div>
  );
}
