"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Search, X } from "lucide-react";
import { api } from "@/lib/api";
import type { SearchResponse } from "@/lib/types";
import { useAppContext } from "./AppProvider";
import { TeamLogo } from "./TeamLogo";

export function GlobalSearch({
  autoFocus = false,
  onNavigate,
  className = "w-44 sm:w-56",
}: {
  autoFocus?: boolean;
  onNavigate?: () => void;
  className?: string;
} = {}) {
  const router = useRouter();
  const { season } = useAppContext();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResponse | null>(null);
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (autoFocus) inputRef.current?.focus();
  }, [autoFocus]);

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
    }, 150);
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
    <div ref={containerRef} className={`relative ${className}`}>
      <div className="relative flex items-center">
        <Search className="w-3.5 h-3.5 absolute left-2 text-[var(--text-muted)] pointer-events-none" />
        <input
          ref={inputRef}
          type="text"
          value={query}
          onFocus={() => results && setOpen(true)}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search players, teams..."
          aria-label="Search NBA players and teams"
          className="w-full border border-[var(--border-subtle)] bg-[var(--bg-canvas)] pl-7 pr-6 py-1 text-[16px] sm:text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:border-[var(--accent)]"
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
            className="absolute right-1.5 text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {open && query.trim().length >= 2 && (
        <div className="absolute left-0 right-0 sm:left-auto sm:right-0 mt-1 sm:w-80 border border-[var(--border-strong)] bg-[var(--bg-surface)] z-50">
          {!hasResults ? (
            <div className="px-3 py-3 text-xs text-[var(--text-muted)] text-center">
              No results for &ldquo;{query.trim()}&rdquo;
            </div>
          ) : (
            <div className="max-h-80 overflow-y-auto divide-y divide-[var(--border-subtle)]">
              {results.teams.length > 0 && (
                <div>
                  <div className="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                    Teams
                  </div>
                  {results.teams.map((t) => (
                    <button
                      key={t.team_id}
                      type="button"
                      onClick={() => {
                        setOpen(false);
                        setQuery("");
                        onNavigate?.();
                        router.push(`/teams/${t.abbr}`);
                      }}
                      className="w-full flex items-center justify-between px-2.5 py-1.5 hover:bg-[var(--bg-subtle)] text-left text-xs cursor-pointer"
                    >
                      <span className="flex items-center gap-2 font-medium">
                        <TeamLogo abbr={t.abbr} color={t.primary_color} size={18} />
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
                <div>
                  <div className="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                    Players ({season})
                  </div>
                  {results.players.map((p) => (
                    <button
                      key={p.player_id}
                      type="button"
                      onClick={() => {
                        setOpen(false);
                        setQuery("");
                        onNavigate?.();
                        router.push(`/players/${p.player_id}`);
                      }}
                      className="w-full flex items-center justify-between px-2.5 py-1.5 hover:bg-[var(--bg-subtle)] text-left text-xs cursor-pointer"
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <TeamLogo abbr={p.team_abbr} color={p.team_color} size={16} />
                        <span className="font-medium truncate">{p.full_name}</span>
                        <span className="text-[11px] text-[var(--text-muted)] shrink-0">
                          {p.team_abbr}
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
