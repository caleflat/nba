"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  Calendar,
  Crosshair,
  Home,
  Moon,
  MoreHorizontal,
  Search,
  Sun,
  Trophy,
  Users,
  X,
} from "lucide-react";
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

const MOBILE_PRIMARY_TABS = [
  { href: "/", label: "Home", Icon: Home },
  { href: "/games", label: "Scores", Icon: Calendar },
  { href: "/standings", label: "Standings", Icon: Trophy },
  { href: "/stats", label: "Stats", Icon: BarChart3 },
];

const MOBILE_MORE_ITEMS = [
  { href: "/shots", label: "Shot Charts", desc: "Gaussian KDE heatmaps & scatter", Icon: Crosshair },
  { href: "/lineups", label: "Lineups", desc: "2-man, 3-man & 5-man net ratings", Icon: Users },
  { href: "/injuries", label: "Injury Report", desc: "Live league-wide status updates", Icon: Activity },
];

function isNavActive(href: string, pathname: string): boolean {
  if (href === "/") return pathname === "/";
  return (
    pathname === href ||
    pathname.startsWith(`${href}/`) ||
    (href === "/standings" && pathname.startsWith("/teams")) ||
    (href === "/stats" && pathname.startsWith("/players"))
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { theme, toggleTheme, season, setSeason, meta } = useAppContext();
  const [mobileSearchOpen, setMobileSearchOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const moreRef = useRef<HTMLDivElement>(null);

  const seasons = meta?.seasons?.length
    ? meta.seasons
    : ["2026-27", "2025-26", "2024-25", "2023-24", "2022-23"];

  const moreActive = MOBILE_MORE_ITEMS.some((item) => isNavActive(item.href, pathname));

  useEffect(() => {
    setMoreOpen(false);
    setMobileSearchOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!moreOpen) return;
    const onOutside = (e: MouseEvent) => {
      if (moreRef.current && !moreRef.current.contains(e.target as Node)) {
        setMoreOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, [moreOpen]);

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <VisitTracker />
      <ScoreboardTicker />

      <header className="sticky top-0 z-30 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div className="max-w-[1400px] mx-auto px-3 sm:px-4 h-11 flex items-center justify-between gap-2 sm:gap-4">
          <div className="flex items-center gap-6 min-w-0 h-full">
            <Link
              href="/"
              className="text-sm font-black tracking-tight uppercase shrink-0 text-[var(--text-primary)]"
            >
              FiveOnFive
            </Link>

            <nav className="hidden md:flex items-stretch h-full">
              {NAV_ITEMS.map(({ href, label }) => {
                const active = isNavActive(href, pathname);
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

          <div className="flex items-center gap-1.5 sm:gap-2">
            {/* Desktop / tablet inline search */}
            <div className="hidden sm:block">
              <GlobalSearch />
            </div>

            {/* Mobile search toggle */}
            <button
              type="button"
              onClick={() => setMobileSearchOpen((v) => !v)}
              aria-label="Toggle player and team search"
              aria-expanded={mobileSearchOpen}
              className={`sm:hidden inline-flex items-center justify-center h-7 w-7 border bg-[var(--bg-canvas)] cursor-pointer shrink-0 ${
                mobileSearchOpen
                  ? "border-[var(--accent)] text-[var(--accent)]"
                  : "border-[var(--border-subtle)] text-[var(--text-secondary)]"
              }`}
            >
              {mobileSearchOpen ? <X className="w-3.5 h-3.5" /> : <Search className="w-3.5 h-3.5" />}
            </button>

            <select
              aria-label="Select NBA season"
              value={season}
              onChange={(e) => setSeason(e.target.value)}
              className="num border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 sm:px-2 py-1 text-xs font-semibold text-[var(--text-primary)] focus:outline-none focus:border-[var(--accent)]"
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

        {/* Expandable full-width mobile search bar */}
        {mobileSearchOpen && (
          <div className="sm:hidden border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2">
            <GlobalSearch
              autoFocus
              className="w-full"
              onNavigate={() => setMobileSearchOpen(false)}
            />
          </div>
        )}
      </header>

      <main className="flex-1 max-w-[1400px] w-full mx-auto px-3 sm:px-4 py-3 sm:py-4 pb-20 md:pb-4">
        {children}
      </main>

      <footer className="hidden md:block border-t border-[var(--border-subtle)] py-3 text-center text-[11px] text-[var(--text-muted)]">
        FiveOnFive · {season} NBA Season
      </footer>

      {/* Mobile Bottom Tab Bar + "More" Sheet */}
      <div ref={moreRef} className="md:hidden fixed bottom-0 inset-x-0 z-40">
        {moreOpen && (
          <div className="border-t border-x border-[var(--border-strong)] bg-[var(--bg-surface)] mx-2 mb-1 shadow-lg divide-y divide-[var(--border-subtle)]">
            {MOBILE_MORE_ITEMS.map(({ href, label, desc, Icon }) => {
              const active = isNavActive(href, pathname);
              return (
                <Link
                  key={href}
                  href={href}
                  prefetch
                  onClick={() => setMoreOpen(false)}
                  className={`flex items-center gap-3 px-3.5 py-2.5 text-xs ${
                    active
                      ? "bg-[var(--bg-subtle)] text-[var(--accent)] font-bold"
                      : "text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <div className="min-w-0">
                    <div className="font-semibold leading-tight">{label}</div>
                    <div className="text-[10px] text-[var(--text-muted)] truncate">{desc}</div>
                  </div>
                </Link>
              );
            })}
          </div>
        )}

        <nav
          aria-label="Mobile navigation"
          className="border-t border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 backdrop-blur-sm safe-pb"
        >
          <div className="grid grid-cols-5 h-13">
            {MOBILE_PRIMARY_TABS.map(({ href, label, Icon }) => {
              const active = isNavActive(href, pathname);
              return (
                <Link
                  key={href}
                  href={href}
                  prefetch
                  onTouchStart={() =>
                    api.prefetchRouteData(href, season, meta?.current_season ?? "2026-27")
                  }
                  className={`flex flex-col items-center justify-center gap-0.5 text-[10px] font-semibold transition-colors ${
                    active
                      ? "text-[var(--accent)]"
                      : "text-[var(--text-muted)] active:text-[var(--text-primary)]"
                  }`}
                >
                  <Icon className="w-4 h-4" strokeWidth={active ? 2.4 : 1.9} />
                  <span>{label}</span>
                </Link>
              );
            })}

            <button
              type="button"
              onClick={() => setMoreOpen((v) => !v)}
              aria-expanded={moreOpen}
              aria-label="More sections"
              className={`flex flex-col items-center justify-center gap-0.5 text-[10px] font-semibold cursor-pointer transition-colors ${
                moreOpen || moreActive
                  ? "text-[var(--accent)]"
                  : "text-[var(--text-muted)] active:text-[var(--text-primary)]"
              }`}
            >
              <MoreHorizontal className="w-4 h-4" strokeWidth={moreOpen || moreActive ? 2.4 : 1.9} />
              <span>More</span>
            </button>
          </div>
        </nav>
      </div>
    </div>
  );
}
