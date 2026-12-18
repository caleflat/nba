"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  type SortingState,
  useReactTable,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, Search, Target } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { PercentileBar } from "@/components/PercentileBar";
import { api, fmtPct, fmtSigned } from "@/lib/api";
import type { PlayerRating } from "@/lib/types";

const col = createColumnHelper<PlayerRating>();

export default function PlayersLeaderboardPage() {
  const { season, modelVersion, meta } = useAppContext();
  const [players, setPlayers] = useState<PlayerRating[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [team, setTeam] = useState("");
  const [position, setPosition] = useState("ALL");
  const [minMinutes, setMinMinutes] = useState(season === "2025-26" ? 500 : 200);
  const [sorting, setSorting] = useState<SortingState>([{ id: "total_impact", desc: true }]);

  useEffect(() => {
    setMinMinutes(season === "2025-26" ? 500 : 200);
  }, [season]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getPlayers({
        season,
        model_version: modelVersion,
        team: team || undefined,
        position: position !== "ALL" ? position : undefined,
        min_minutes: minMinutes,
        search: search || undefined,
        limit: 300,
      })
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
    return () => {
      cancelled = true;
    };
  }, [season, modelVersion, team, position, minMinutes, search]);

  const kpis = useMemo(() => {
    if (!players.length) return null;
    const byTotal = [...players].sort((a, b) => b.total_impact - a.total_impact)[0];
    const byOff = [...players].sort((a, b) => b.off_impact - a.off_impact)[0];
    const byDef = [...players].sort((a, b) => b.def_impact - a.def_impact)[0];
    const byWins = [...players].sort((a, b) => b.ewins - a.ewins)[0];
    return { byTotal, byOff, byDef, byWins };
  }, [players]);

  const columns = useMemo(
    () => [
      col.accessor("rank", {
        header: "#",
        cell: (info) => <span className="num text-xs text-[var(--text-muted)]">{info.row.index + 1}</span>,
        enableSorting: false,
      }),
      col.accessor("full_name", {
        header: "Player",
        cell: (info) => {
          const p = info.row.original;
          return (
            <div className="flex items-center justify-between gap-2 min-w-[190px]">
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className="h-2.5 w-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: p.team_color }}
                />
                <div className="truncate">
                  <div className="text-xs font-semibold text-[var(--text-primary)] truncate">
                    {p.full_name}
                  </div>
                  <div className="text-[11px] text-[var(--text-muted)]">
                    <span className="font-medium text-[var(--text-secondary)]">{p.team_abbr}</span> ·{" "}
                    {p.position}
                    {p.age ? ` · Age ${Math.floor(p.age)}` : ""}
                  </div>
                </div>
              </div>
              <Link
                href={`/shots?player_id=${p.player_id}&team=${p.team_abbr}`}
                title={`View ${p.full_name} shot chart`}
                className="p-1 rounded text-[var(--text-muted)] hover:text-teal-600 dark:hover:text-teal-400 hover:bg-[var(--bg-subtle)] transition-colors"
              >
                <Target className="w-3.5 h-3.5" />
              </Link>
            </div>
          );
        },
      }),
      col.accessor("total_impact", {
        header: "IMPACT",
        cell: (info) => (
          <PercentileBar value={info.getValue()} percentile={info.row.original.pct_total} />
        ),
      }),
      col.accessor("off_impact", {
        header: "OFF",
        cell: (info) => (
          <PercentileBar value={info.getValue()} percentile={info.row.original.pct_off} />
        ),
      }),
      col.accessor("def_impact", {
        header: "DEF",
        cell: (info) => (
          <PercentileBar value={info.getValue()} percentile={info.row.original.pct_def} />
        ),
      }),
      col.accessor("ewins", {
        header: "eWINS",
        cell: (info) => <span className="num text-xs font-semibold">{info.getValue().toFixed(1)}</span>,
      }),
      col.accessor("box_prior", {
        header: modelVersion.startsWith("rapm_") ? "PRIOR" : "BOX",
        cell: (info) => (
          <span className="num text-xs text-[var(--text-secondary)]">{fmtSigned(info.getValue())}</span>
        ),
      }),
      col.accessor("on_off_component", {
        header: modelVersion.startsWith("rapm_") ? "RAPM Δ" : "ON/OFF",
        cell: (info) => (
          <span className="num text-xs text-[var(--text-secondary)]">{fmtSigned(info.getValue())}</span>
        ),
      }),
      col.accessor("gp", {
        header: "GP",
        cell: (info) => <span className="num text-xs">{info.getValue()}</span>,
      }),
      col.accessor("mpg", {
        header: "MPG",
        cell: (info) => <span className="num text-xs">{info.getValue().toFixed(1)}</span>,
      }),
      col.accessor("pts_per_36", {
        header: "PTS/36",
        cell: (info) => <span className="num text-xs">{info.getValue().toFixed(1)}</span>,
      }),
      col.accessor("reb_per_36", {
        header: "REB/36",
        cell: (info) => <span className="num text-xs">{info.getValue().toFixed(1)}</span>,
      }),
      col.accessor("ast_per_36", {
        header: "AST/36",
        cell: (info) => <span className="num text-xs">{info.getValue().toFixed(1)}</span>,
      }),
      col.accessor("ts_pct", {
        header: "TS%",
        cell: (info) => (
          <PercentileBar
            value={info.getValue() * 100}
            percentile={info.row.original.pct_ts}
            signed={false}
            suffix="%"
          />
        ),
      }),
      col.accessor("usg_pct", {
        header: "USG%",
        cell: (info) => <span className="num text-xs">{fmtPct(info.getValue())}</span>,
      }),
    ],
    [modelVersion]
  );

  const table = useReactTable({
    data: players,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Player Impact Leaderboard</h1>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            Points per 100 possessions above league average ({season} · model{" "}
            <span className="num font-medium">{modelVersion}</span>) with league percentile bars.
          </p>
        </div>
        <div className="text-xs text-[var(--text-muted)] num">
          Showing <span className="font-semibold text-[var(--text-primary)]">{players.length}</span> of{" "}
          {totalCount} qualified players
        </div>
      </div>

      {/* KPI Strip */}
      {kpis && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            {
              label: "Overall Leader",
              player: kpis.byTotal.full_name,
              sub: `${kpis.byTotal.team_abbr} · ${kpis.byTotal.position}`,
              stat: fmtSigned(kpis.byTotal.total_impact),
              accent: "text-teal-600 dark:text-teal-400",
            },
            {
              label: "Top Offense",
              player: kpis.byOff.full_name,
              sub: `${kpis.byOff.team_abbr} · ${kpis.byOff.pts_per_36.toFixed(1)} PTS/36`,
              stat: fmtSigned(kpis.byOff.off_impact),
              accent: "text-emerald-600 dark:text-emerald-400",
            },
            {
              label: "Top Defense",
              player: kpis.byDef.full_name,
              sub: `${kpis.byDef.team_abbr} · ${kpis.byDef.blk_per_36.toFixed(1)} BLK/36`,
              stat: fmtSigned(kpis.byDef.def_impact),
              accent: "text-sky-600 dark:text-sky-400",
            },
            {
              label: "Estimated Wins Leader",
              player: kpis.byWins.full_name,
              sub: `${kpis.byWins.team_abbr} · ${Math.round(kpis.byWins.minutes)} MIN`,
              stat: `${kpis.byWins.ewins.toFixed(1)} W`,
              accent: "text-indigo-600 dark:text-indigo-400",
            },
          ].map((card) => (
            <div
              key={card.label}
              className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-3"
            >
              <div className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
                {card.label}
              </div>
              <div className="mt-1 flex items-baseline justify-between gap-2">
                <div className="text-sm font-semibold truncate">{card.player}</div>
                <div className={`num text-base font-bold shrink-0 ${card.accent}`}>{card.stat}</div>
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-0.5">{card.sub}</div>
            </div>
          ))}
        </div>
      )}

      {/* Filter Bar */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search player name..."
            className="w-full pl-8 pr-3 py-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>

        <select
          aria-label="Filter by team"
          value={team}
          onChange={(e) => setTeam(e.target.value)}
          className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
        >
          <option value="">All Teams</option>
          {(meta?.teams ?? []).map((t) => (
            <option key={t.abbr} value={t.abbr}>
              {t.abbr} — {t.nickname}
            </option>
          ))}
        </select>

        <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5">
          {["ALL", "G", "F", "C"].map((pos) => (
            <button
              key={pos}
              type="button"
              onClick={() => setPosition(pos)}
              className={`px-2.5 py-1 rounded text-xs font-medium transition-colors cursor-pointer ${
                position === pos
                  ? "bg-teal-600 text-white dark:bg-teal-500 dark:text-slate-950"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {pos}
            </button>
          ))}
        </div>

        <label className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
          <span>Min MIN:</span>
          <input
            type="range"
            min={0}
            max={season === "2025-26" ? 1800 : 750}
            step={50}
            value={minMinutes}
            onChange={(e) => setMinMinutes(Number(e.target.value))}
            className="w-24 accent-teal-600"
          />
          <span className="num font-medium text-[var(--text-primary)] w-10">{minMinutes}</span>
        </label>
      </div>

      {/* Leaderboard Table */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
        {error ? (
          <div className="p-6 text-sm text-rose-500">
            Could not load player ratings: {error}. Ensure the FastAPI server is running (`make dev`).
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead>
                {table.getHeaderGroups().map((hg) => (
                  <tr
                    key={hg.id}
                    className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/70"
                  >
                    {hg.headers.map((header) => {
                      const canSort = header.column.getCanSort();
                      const sorted = header.column.getIsSorted();
                      return (
                        <th
                          key={header.id}
                          onClick={canSort ? header.column.getToggleSortingHandler() : undefined}
                          className={`px-3 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)] whitespace-nowrap select-none ${
                            canSort ? "cursor-pointer hover:text-[var(--text-primary)]" : ""
                          }`}
                        >
                          <div className="inline-flex items-center gap-1">
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            {canSort &&
                              (sorted === "desc" ? (
                                <ArrowDown className="w-3 h-3 text-teal-500" />
                              ) : sorted === "asc" ? (
                                <ArrowUp className="w-3 h-3 text-teal-500" />
                              ) : (
                                <ArrowUpDown className="w-3 h-3 opacity-35" />
                              ))}
                          </div>
                        </th>
                      );
                    })}
                  </tr>
                ))}
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {loading ? (
                  <tr>
                    <td colSpan={columns.length} className="px-4 py-10 text-center text-xs text-[var(--text-muted)]">
                      Loading player impact ratings...
                    </td>
                  </tr>
                ) : table.getRowModel().rows.length === 0 ? (
                  <tr>
                    <td colSpan={columns.length} className="px-4 py-10 text-center text-xs text-[var(--text-muted)]">
                      No players match your current filters.
                    </td>
                  </tr>
                ) : (
                  table.getRowModel().rows.map((row) => (
                    <tr
                      key={row.id}
                      className="hover:bg-[var(--bg-subtle)]/55 transition-colors"
                    >
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-3 py-2 whitespace-nowrap">
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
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
