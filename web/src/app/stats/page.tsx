"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowDown, ArrowUp } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { TeamLogo } from "@/components/TeamLogo";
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
  { key: "gp", label: "G" },
  { key: "mpg", label: "MP" },
  { key: "ppg", label: "PTS" },
  { key: "rpg", label: "TRB" },
  { key: "apg", label: "AST" },
  { key: "spg", label: "STL" },
  { key: "bpg", label: "BLK" },
  { key: "fg_pct", label: "FG%" },
  { key: "fg3m_pg", label: "3P" },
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
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-2">
        <div className="flex items-center gap-5">
          <h1 className="text-base font-black tracking-tight">
            {season} Player Stats <span className="font-normal text-xs text-[var(--text-muted)] num">({totalCount})</span>
          </h1>
          <div className="flex items-center gap-4">
            {(
              [
                { id: "per_game", label: "Per Game" },
                { id: "totals", label: "Totals" },
                { id: "per_36", label: "Per 36" },
              ] as const
            ).map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setPerMode(m.id)}
                className={`text-xs font-semibold pb-0.5 border-b-2 cursor-pointer ${
                  perMode === m.id
                    ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                    : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter player..."
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs w-40 focus:outline-none focus:border-[var(--accent)]"
          />

          <select
            aria-label="Filter players by team"
            value={team}
            onChange={(e) => setTeam(e.target.value)}
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
          >
            <option value="">All Teams</option>
            {(meta?.teams ?? []).map((t) => (
              <option key={t.abbr} value={t.abbr}>
                {t.abbr} — {t.nickname}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter players by position"
            value={position}
            onChange={(e) => setPosition(e.target.value)}
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
          >
            <option value="ALL">All Pos</option>
            <option value="G">Guard</option>
            <option value="F">Forward</option>
            <option value="C">Center</option>
          </select>

          <select
            aria-label="Minimum games played"
            value={minGp}
            onChange={(e) => setMinGp(Number(e.target.value))}
            className="num border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
          >
            <option value={1}>Min 1 G</option>
            <option value={5}>Min 5 G</option>
            <option value={10}>Min 10 G</option>
            <option value={20}>Min 20 G</option>
            <option value={40}>Min 40 G</option>
          </select>
        </div>
      </div>

      <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        {error ? (
          <div className="p-4 text-xs text-rose-600">{error}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  <th className="px-2 py-1.5 w-8">Rk</th>
                  <th className="px-2 py-1.5">Player</th>
                  <th className="px-1.5 py-1.5">Pos</th>
                  <th className="px-1.5 py-1.5">Age</th>
                  <th className="px-1.5 py-1.5">Tm</th>
                  {COLUMNS.map((col) => {
                    const active = sortBy === col.key;
                    return (
                      <th
                        key={col.key}
                        onClick={() => toggleSort(col.key)}
                        className={`px-1.5 py-1.5 text-right cursor-pointer select-none whitespace-nowrap hover:text-[var(--text-primary)] ${
                          active ? "text-[var(--text-primary)] underline" : ""
                        }`}
                      >
                        <span className="inline-flex items-center justify-end gap-0.5">
                          {col.label}
                          {active &&
                            (sortDir === "desc" ? (
                              <ArrowDown className="w-2.5 h-2.5" />
                            ) : (
                              <ArrowUp className="w-2.5 h-2.5" />
                            ))}
                        </span>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
                {loading ? (
                  <tr>
                    <td colSpan={18} className="px-4 py-8 text-center text-[var(--text-muted)]">
                      Loading stats...
                    </td>
                  </tr>
                ) : players.length === 0 ? (
                  <tr>
                    <td colSpan={18} className="px-4 py-8 text-center text-[var(--text-muted)]">
                      No players matched.
                    </td>
                  </tr>
                ) : (
                  players.map((p) => (
                    <tr
                      key={p.player_id}
                      className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
                    >
                      <td className="px-2 py-1 text-[11px] text-[var(--text-muted)]">{p.rank}</td>
                      <td className="px-2 py-1 whitespace-nowrap">
                        <Link
                          href={`/players/${p.player_id}`}
                          className="font-semibold text-[var(--accent)] hover:underline"
                        >
                          {p.full_name}
                        </Link>
                      </td>
                      <td className="px-1.5 py-1 text-[var(--text-secondary)]">{p.position}</td>
                      <td className="px-1.5 py-1 text-[var(--text-muted)]">
                        {p.age ? Math.floor(p.age) : "—"}
                      </td>
                      <td className="px-1.5 py-1 whitespace-nowrap">
                        <Link
                          href={`/teams/${p.team_abbr}`}
                          className="inline-flex items-center gap-1 font-semibold hover:underline"
                        >
                          <TeamLogo abbr={p.team_abbr} color={p.team_color} size={14} />
                          {p.team_abbr}
                        </Link>
                      </td>
                      <td className="px-1.5 py-1 text-right text-[var(--text-secondary)]">{p.gp}</td>
                      <td className="px-1.5 py-1 text-right text-[var(--text-secondary)]">
                        {perMode === "totals" ? Math.round(p.minutes) : p.mpg.toFixed(1)}
                      </td>
                      <td className="px-1.5 py-1 text-right font-bold">
                        {perMode === "totals" ? p.pts_total : p.ppg.toFixed(1)}
                      </td>
                      <td className="px-1.5 py-1 text-right">
                        {perMode === "totals" ? p.reb_total : p.rpg.toFixed(1)}
                      </td>
                      <td className="px-1.5 py-1 text-right">
                        {perMode === "totals" ? p.ast_total : p.apg.toFixed(1)}
                      </td>
                      <td className="px-1.5 py-1 text-right">
                        {perMode === "totals" ? p.stl_total : p.spg.toFixed(1)}
                      </td>
                      <td className="px-1.5 py-1 text-right">
                        {perMode === "totals" ? p.blk_total : p.bpg.toFixed(1)}
                      </td>
                      <td className="px-1.5 py-1 text-right">{fmtPct(p.fg_pct)}</td>
                      <td className="px-1.5 py-1 text-right">
                        {perMode === "totals" ? p.fg3m_total : p.fg3m_pg.toFixed(1)}
                      </td>
                      <td className="px-1.5 py-1 text-right">{fmtPct(p.fg3_pct)}</td>
                      <td className="px-1.5 py-1 text-right">{fmtPct(p.ft_pct)}</td>
                      <td className="px-1.5 py-1 text-right font-semibold">{fmtPct(p.ts_pct)}</td>
                      <td
                        className={`px-2 py-1 text-right font-semibold ${
                          p.plus_minus_pg > 0
                            ? "text-emerald-700 dark:text-emerald-400"
                            : p.plus_minus_pg < 0
                              ? "text-rose-700 dark:text-rose-400"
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
    <Suspense fallback={<div className="py-8 text-xs text-[var(--text-muted)]">Loading...</div>}>
      <StatsContent />
    </Suspense>
  );
}
