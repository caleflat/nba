"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowDown, ArrowUp, Search } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { api, fmtPct, fmtSigned } from "@/lib/api";
import type { PlayerStat } from "@/lib/types";

type SortKey =
  | "ppg"
  | "rpg"
  | "apg"
  | "spg"
  | "bpg"
  | "mpg"
  | "gp"
  | "fg_pct"
  | "fg3m_pg"
  | "fg3_pct"
  | "ft_pct"
  | "ts_pct"
  | "efg_pct"
  | "plus_minus_pg";

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "gp", label: "GP" },
  { key: "mpg", label: "MIN" },
  { key: "ppg", label: "PTS" },
  { key: "rpg", label: "REB" },
  { key: "apg", label: "AST" },
  { key: "spg", label: "STL" },
  { key: "bpg", label: "BLK" },
  { key: "fg_pct", label: "FG%" },
  { key: "fg3m_pg", label: "3PM" },
  { key: "fg3_pct", label: "3P%" },
  { key: "ft_pct", label: "FT%" },
  { key: "ts_pct", label: "TS%" },
  { key: "plus_minus_pg", label: "+/-" },
];

function StatsContent() {
  const searchParams = useSearchParams();
  const { season, meta } = useAppContext();

  const initialSort = (searchParams.get("sort") as SortKey) || "ppg";
  const [perMode, setPerMode] = useState<"per_game" | "totals" | "per_36">("per_game");
  const [sortBy, setSortBy] = useState<SortKey>(initialSort);
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");
  const [team, setTeam] = useState("");
  const [position, setPosition] = useState("ALL");
  const [minGp, setMinGp] = useState(10);
  const [search, setSearch] = useState("");

  const queryParams = {
    season,
    per_mode: perMode,
    team: team || undefined,
    position: position === "ALL" ? undefined : position,
    min_gp: minGp,
    search: search.trim() || undefined,
    sort_by: sortBy,
    sort_dir: sortDir,
    limit: 120,
  };

  const initialCached = api.peekPlayers(queryParams);
  const [players, setPlayers] = useState<PlayerStat[]>(() => initialCached?.players ?? []);
  const [totalCount, setTotalCount] = useState(() => initialCached?.total_count ?? 0);
  const [loading, setLoading] = useState(() => !initialCached);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const params = {
      season,
      per_mode: perMode,
      team: team || undefined,
      position: position === "ALL" ? undefined : position,
      min_gp: minGp,
      search: search.trim() || undefined,
      sort_by: sortBy,
      sort_dir: sortDir,
      limit: 120,
    };
    const cached = api.peekPlayers(params);
    if (cached) {
      setPlayers(cached.players);
      setTotalCount(cached.total_count);
      setLoading(false);
      return;
    }

    setError(null);
    const delay = search.trim() ? 140 : 0;
    const timer = window.setTimeout(() => {
      if (players.length === 0) setLoading(true);
      api
        .getPlayers(params)
        .then((res) => {
          if (!cancelled) {
            setPlayers(res.players);
            setTotalCount(res.total_count);
          }
        })
        .catch((err: Error) => {
          if (!cancelled) setError(err.message);
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }, delay);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [season, perMode, team, position, minGp, search, sortBy, sortDir]);

  const toggleSort = (key: SortKey) => {
    if (sortBy === key) {
      setSortDir((prev) => (prev === "desc" ? "asc" : "desc"));
    } else {
      setSortBy(key);
      setSortDir("desc");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold tracking-tight">
            {season} NBA Player Statistics
          </h1>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            Official box-score leaders and shooting splits across {totalCount} players. Click any player for career stats &amp; shot charts.
          </p>
        </div>

        <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5 self-start">
          {(
            [
              { id: "per_game", label: "Per Game" },
              { id: "totals", label: "Totals" },
              { id: "per_36", label: "Per 36 Min" },
            ] as const
          ).map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setPerMode(m.id)}
              className={`px-3 py-1 rounded text-xs font-semibold transition-colors cursor-pointer ${
                perMode === m.id
                  ? "bg-red-600 text-white"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      {/* Filters */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[180px] max-w-xs">
          <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter player name..."
            className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] pl-8 pr-3 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-red-500/35"
          />
        </div>

        <select
          aria-label="Filter players by team"
          value={team}
          onChange={(e) => setTeam(e.target.value)}
          className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs"
        >
          <option value="">All Teams</option>
          {(meta?.teams ?? []).map((t) => (
            <option key={t.abbr} value={t.abbr}>
              {t.abbr} — {t.nickname}
            </option>
          ))}
        </select>

        <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5 text-xs">
          {(["ALL", "G", "F", "C"] as const).map((pos) => (
            <button
              key={pos}
              type="button"
              onClick={() => setPosition(pos)}
              className={`px-2.5 py-1 rounded font-semibold cursor-pointer ${
                position === pos
                  ? "bg-red-600 text-white"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {pos}
            </button>
          ))}
        </div>

        <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)] ml-auto">
          <span>Min GP:</span>
          <select
            value={minGp}
            onChange={(e) => setMinGp(Number(e.target.value))}
            className="num rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs font-semibold"
          >
            <option value={1}>1+</option>
            <option value={5}>5+</option>
            <option value={10}>10+</option>
            <option value={20}>20+</option>
            <option value={40}>40+</option>
          </select>
        </label>
      </div>

      {/* Table */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
        {error ? (
          <div className="p-6 text-sm text-rose-500">Error loading player stats: {error}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/70 text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                  <th className="px-3 py-2.5 w-9">RK</th>
                  <th className="px-3 py-2.5">Player</th>
                  <th className="px-2 py-2.5">POS</th>
                  <th className="px-2 py-2.5">AGE</th>
                  {COLUMNS.map((col) => {
                    const active = sortBy === col.key;
                    return (
                      <th
                        key={col.key}
                        onClick={() => toggleSort(col.key)}
                        className={`px-2 py-2.5 text-right cursor-pointer select-none whitespace-nowrap hover:text-[var(--text-primary)] ${
                          active ? "text-red-600 dark:text-red-400" : ""
                        }`}
                      >
                        <span className="inline-flex items-center justify-end gap-0.5">
                          {col.label}
                          {active &&
                            (sortDir === "desc" ? (
                              <ArrowDown className="w-3 h-3" />
                            ) : (
                              <ArrowUp className="w-3 h-3" />
                            ))}
                        </span>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {loading ? (
                  <tr>
                    <td colSpan={17} className="px-4 py-10 text-center text-[var(--text-muted)]">
                      Loading {season} player statistics...
                    </td>
                  </tr>
                ) : players.length === 0 ? (
                  <tr>
                    <td colSpan={17} className="px-4 py-10 text-center text-[var(--text-muted)]">
                      No players matched your filters.
                    </td>
                  </tr>
                ) : (
                  players.map((p) => (
                    <tr
                      key={p.player_id}
                      className="hover:bg-[var(--bg-subtle)]/50 transition-colors"
                    >
                      <td className="px-3 py-2 num font-semibold text-[var(--text-muted)]">
                        {p.rank}
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          <span
                            className="h-3.5 w-1 rounded-full shrink-0"
                            style={{ backgroundColor: p.team_color }}
                          />
                          <Link
                            href={`/players/${p.player_id}`}
                            className="font-semibold hover:text-red-600 dark:hover:text-red-400"
                          >
                            {p.full_name}
                          </Link>
                          <Link
                            href={`/teams/${p.team_abbr}`}
                            className="text-[11px] font-bold text-[var(--text-muted)] hover:underline"
                          >
                            {p.team_abbr}
                          </Link>
                        </div>
                      </td>
                      <td className="px-2 py-2 text-[var(--text-secondary)]">{p.position}</td>
                      <td className="px-2 py-2 num text-[var(--text-muted)]">
                        {p.age ? Math.floor(p.age) : "—"}
                      </td>
                      <td className="px-2 py-2 text-right num text-[var(--text-secondary)]">
                        {p.gp}
                      </td>
                      <td className="px-2 py-2 text-right num text-[var(--text-secondary)]">
                        {perMode === "totals" ? Math.round(p.minutes) : p.mpg.toFixed(1)}
                      </td>
                      <td className="px-2 py-2 text-right num font-extrabold">
                        {perMode === "totals" ? p.pts_total : p.ppg.toFixed(1)}
                      </td>
                      <td className="px-2 py-2 text-right num">
                        {perMode === "totals" ? p.reb_total : p.rpg.toFixed(1)}
                      </td>
                      <td className="px-2 py-2 text-right num">
                        {perMode === "totals" ? p.ast_total : p.apg.toFixed(1)}
                      </td>
                      <td className="px-2 py-2 text-right num">
                        {perMode === "totals" ? p.stl_total : p.spg.toFixed(1)}
                      </td>
                      <td className="px-2 py-2 text-right num">
                        {perMode === "totals" ? p.blk_total : p.bpg.toFixed(1)}
                      </td>
                      <td className="px-2 py-2 text-right num">{fmtPct(p.fg_pct)}</td>
                      <td className="px-2 py-2 text-right num">
                        {perMode === "totals" ? p.fg3m_total : p.fg3m_pg.toFixed(1)}
                      </td>
                      <td className="px-2 py-2 text-right num">{fmtPct(p.fg3_pct)}</td>
                      <td className="px-2 py-2 text-right num">{fmtPct(p.ft_pct)}</td>
                      <td className="px-2 py-2 text-right num font-semibold">
                        {fmtPct(p.ts_pct)}
                      </td>
                      <td
                        className={`px-2 py-2 text-right num font-semibold ${
                          p.plus_minus_pg > 0
                            ? "text-emerald-600 dark:text-emerald-400"
                            : p.plus_minus_pg < 0
                              ? "text-rose-600 dark:text-rose-400"
                              : "text-[var(--text-muted)]"
                        }`}
                      >
                        {fmtSigned(p.plus_minus_pg)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export default function StatsPage() {
  return (
    <Suspense
      fallback={
        <div className="p-8 text-center text-xs text-[var(--text-muted)]">
          Loading player statistics...
        </div>
      }
    >
      <StatsContent />
    </Suspense>
  );
}
