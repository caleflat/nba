"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowDown, ArrowUp, Search } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { api, fmtPct, fmtSigned } from "@/lib/api";
import type { Lineup } from "@/lib/types";

export default function LineupsPage() {
  const { season, meta } = useAppContext();
  const [groupSize, setGroupSize] = useState<2 | 3 | 5>(5);
  const [team, setTeam] = useState("");
  const [search, setSearch] = useState("");
  const [minPoss, setMinPoss] = useState(season === "2026-27" ? 60 : 150);
  const [sortBy, setSortBy] = useState("net_rating");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const initialLineups = api.peekLineups({
    season,
    group_size: groupSize,
    team: team || undefined,
    min_poss: minPoss,
    search: search || undefined,
    sort_by: sortBy,
    sort_dir: sortDir,
    limit: 120,
  });
  const [lineups, setLineups] = useState<Lineup[]>(() => initialLineups?.lineups ?? []);
  const [totalCount, setTotalCount] = useState(() => initialLineups?.total_count ?? 0);
  const [loading, setLoading] = useState(() => !initialLineups);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setMinPoss(season === "2026-27" ? 60 : 150);
  }, [season]);

  useEffect(() => {
    let cancelled = false;
    const params = {
      season,
      group_size: groupSize,
      team: team || undefined,
      min_poss: minPoss,
      search: search || undefined,
      sort_by: sortBy,
      sort_dir: sortDir,
      limit: 120,
    };
    const cached = api.peekLineups(params);
    if (cached) {
      setLineups(cached.lineups);
      setTotalCount(cached.total_count);
      setLoading(false);
    } else if (lineups.length === 0) {
      setLoading(true);
    }
    setError(null);
    api
      .getLineups(params)
      .then((res) => {
        if (!cancelled) {
          setLineups(res.lineups);
          setTotalCount(res.total_count);
        }
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [season, groupSize, team, minPoss, search, sortBy, sortDir]);

  const toggleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortBy(col);
      setSortDir(col === "def_rating" ? "asc" : "desc");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold tracking-tight">
            {season} NBA Lineup Combinations
          </h1>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            2-man, 3-man, and 5-man unit efficiency, four factors, and possession volume.
          </p>
        </div>
        <div className="text-xs text-[var(--text-muted)] num">
          Showing <span className="font-bold text-[var(--text-primary)]">{lineups.length}</span> of{" "}
          {totalCount} units
        </div>
      </div>

      {/* Controls */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5">
          {([5, 3, 2] as const).map((sz) => (
            <button
              key={sz}
              type="button"
              onClick={() => setGroupSize(sz)}
              className={`px-3 py-1 rounded text-xs font-semibold transition-colors cursor-pointer ${
                groupSize === sz
                  ? "bg-red-600 text-white"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {sz}-Man
            </button>
          ))}
        </div>

        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by player in lineup..."
            className="w-full pl-8 pr-3 py-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs focus:outline-none focus:ring-2 focus:ring-red-500/35"
          />
        </div>

        <select
          aria-label="Filter lineups by team"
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

        <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
          <span>Min Poss:</span>
          <input
            type="range"
            min={0}
            max={season === "2026-27" ? 400 : 1000}
            step={25}
            value={minPoss}
            onChange={(e) => setMinPoss(Number(e.target.value))}
            className="w-24 accent-red-600"
          />
          <span className="num font-semibold text-[var(--text-primary)] w-10">{minPoss}</span>
        </label>
      </div>

      {/* Table */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
        {error ? (
          <div className="p-6 text-sm text-rose-500">Error loading lineups: {error}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/70 text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                  <th className="px-3 py-2.5">Team</th>
                  <th className="px-3 py-2.5">Lineup</th>
                  {[
                    { id: "possessions", label: "Poss" },
                    { id: "minutes", label: "Min" },
                    { id: "off_rating", label: "ORtg" },
                    { id: "def_rating", label: "DRtg" },
                    { id: "net_rating", label: "Net" },
                    { id: "efg_pct", label: "eFG%" },
                    { id: "plus_minus", label: "+/-" },
                  ].map((col) => (
                    <th
                      key={col.id}
                      onClick={() => toggleSort(col.id)}
                      className="px-3 py-2.5 cursor-pointer hover:text-[var(--text-primary)] whitespace-nowrap select-none"
                    >
                      <span className="inline-flex items-center gap-1">
                        {col.label}
                        {sortBy === col.id &&
                          (sortDir === "desc" ? (
                            <ArrowDown className="w-3 h-3 text-red-600 dark:text-red-400" />
                          ) : (
                            <ArrowUp className="w-3 h-3 text-red-600 dark:text-red-400" />
                          ))}
                      </span>
                    </th>
                  ))}
                  <th className="px-3 py-2.5">TOV%</th>
                  <th className="px-3 py-2.5">OREB%</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)] text-xs">
                {loading ? (
                  <tr>
                    <td colSpan={11} className="px-4 py-10 text-center text-[var(--text-muted)]">
                      Loading lineups...
                    </td>
                  </tr>
                ) : lineups.length === 0 ? (
                  <tr>
                    <td colSpan={11} className="px-4 py-10 text-center text-[var(--text-muted)]">
                      No lineups match the current possession threshold.
                    </td>
                  </tr>
                ) : (
                  lineups.map((l) => (
                    <tr key={l.lineup_id} className="hover:bg-[var(--bg-subtle)]/55 transition-colors">
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <Link
                          href={`/teams/${l.team_abbr}`}
                          className="inline-flex items-center gap-1.5 font-bold hover:text-red-600 dark:hover:text-red-400"
                        >
                          <span
                            className="h-2 w-2 rounded-full"
                            style={{ backgroundColor: l.team_color }}
                          />
                          {l.team_abbr}
                        </Link>
                      </td>
                      <td className="px-3 py-2.5 font-medium max-w-[360px] truncate" title={l.player_names}>
                        {l.player_names}
                      </td>
                      <td className="px-3 py-2.5 num">{Math.round(l.possessions)}</td>
                      <td className="px-3 py-2.5 num text-[var(--text-secondary)]">
                        {l.minutes.toFixed(0)}
                      </td>
                      <td className="px-3 py-2.5 num">{l.off_rating.toFixed(1)}</td>
                      <td className="px-3 py-2.5 num">{l.def_rating.toFixed(1)}</td>
                      <td className="px-3 py-2.5 num">
                        <span
                          className={`inline-block px-2 py-0.5 rounded font-bold ${
                            l.net_rating >= 6
                              ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                              : l.net_rating >= 0
                                ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                                : l.net_rating <= -6
                                  ? "bg-rose-500/15 text-rose-700 dark:text-rose-300"
                                  : "bg-amber-500/10 text-amber-700 dark:text-amber-300"
                          }`}
                        >
                          {fmtSigned(l.net_rating)}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 num">{fmtPct(l.efg_pct)}</td>
                      <td className="px-3 py-2.5 num text-[var(--text-secondary)]">
                        {l.plus_minus !== null ? fmtSigned(l.plus_minus, 0) : "—"}
                      </td>
                      <td className="px-3 py-2.5 num text-[var(--text-secondary)]">
                        {fmtPct(l.tov_pct)}
                      </td>
                      <td className="px-3 py-2.5 num text-[var(--text-secondary)]">
                        {fmtPct(l.oreb_pct)}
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
