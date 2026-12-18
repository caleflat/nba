"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Search, X } from "lucide-react";
import { api } from "@/lib/api";
import type { SearchResponse } from "@/lib/types";
import { useAppContext } from "./AppProvider";

export function GlobalSearch() {
  const router = useRouter();
  const { season } = useAppContext();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResponse | null>(null);
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setResults(null);
      return;
    }
    let cancelled = false;
    const handle = window.setTimeout(() => {
      api
        .search(trimmed, season)
        .then((res) => {
          if (!cancelled) {
            setResults(res);
            setOpen(true);
          }
        })
        .catch(() => {});
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(handle);
    };
  }, [query, season]);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const hasResults =
    results && (results.teams.length > 0 || results.players.length > 0);

  return (
    <div ref={containerRef} className="relative w-44 sm:w-56">
      <div className="relative flex items-center">
        <Search className="w-3.5 h-3.5 absolute left-2.5 text-[var(--text-muted)] pointer-events-none" />
        <input
          type="text"
          value={query}
          onFocus={() => results && setOpen(true)}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search players, teams..."
          aria-label="Search NBA players and teams"
          className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] pl-8 pr-7 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-red-500/35"
        />
        {query && (
          <button
            type="button"
            onClick={() => {
              setQuery("");
              setResults(null);
              setOpen(false);
            }}
            aria-label="Clear search"
            className="absolute right-2 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {open && query.trim().length >= 2 && (
        <div className="absolute right-0 mt-1.5 w-72 sm:w-80 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] shadow-xl overflow-hidden z-50">
          {!hasResults ? (
            <div className="px-4 py-4 text-xs text-[var(--text-muted)] text-center">
              No matching players or teams for &ldquo;{query.trim()}&rdquo;
            </div>
          ) : (
            <div className="max-h-80 overflow-y-auto divide-y divide-[var(--border-subtle)]">
              {results.teams.length > 0 && (
                <div className="p-2">
                  <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                    Teams
                  </div>
                  {results.teams.map((t) => (
                    <button
                      key={t.team_id}
                      type="button"
                      onClick={() => {
                        setOpen(false);
                        setQuery("");
                        router.push(`/teams/${t.abbr}`);
                      }}
                      className="w-full flex items-center justify-between px-2 py-1.5 rounded-md hover:bg-[var(--bg-subtle)] text-left text-xs cursor-pointer"
                    >
                      <span className="flex items-center gap-2 font-medium">
                        <span
                          className="h-2.5 w-2.5 rounded-full shrink-0"
                          style={{ backgroundColor: t.primary_color }}
                        />
                        {t.name}
                      </span>
                      <span className="text-[11px] font-bold text-[var(--text-muted)]">
                        {t.abbr}
                      </span>
                    </button>
                  ))}
                </div>
              )}

              {results.players.length > 0 && (
                <div className="p-2">
                  <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                    Players ({season})
                  </div>
                  {results.players.map((p) => (
                    <button
                      key={p.player_id}
                      type="button"
                      onClick={() => {
                        setOpen(false);
                        setQuery("");
                        router.push(`/players/${p.player_id}`);
                      }}
                      className="w-full flex items-center justify-between px-2 py-1.5 rounded-md hover:bg-[var(--bg-subtle)] text-left text-xs cursor-pointer"
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <span
                          className="h-2.5 w-1 rounded-full shrink-0"
                          style={{ backgroundColor: p.team_color }}
                        />
                        <span className="font-medium truncate">{p.full_name}</span>
                        <span className="text-[11px] text-[var(--text-muted)] shrink-0">
                          {p.team_abbr} · {p.position}
                        </span>
                      </span>
                      <span className="num text-[11px] font-semibold text-[var(--text-secondary)] shrink-0">
                        {p.ppg.toFixed(1)} PPG
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
