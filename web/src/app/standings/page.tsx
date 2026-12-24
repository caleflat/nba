"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAppContext } from "@/components/AppProvider";
import { TeamLogo } from "@/components/TeamLogo";
import { api, fmtSigned, fmtWinPct } from "@/lib/api";
import type { StandingRow, StandingsResponse } from "@/lib/types";

function ConferenceTable({ title, rows }: { title: string; rows: StandingRow[] }) {
  return (
    <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
      <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex flex-wrap items-center justify-between gap-1">
        <h2 className="text-xs font-bold uppercase tracking-wider">{title}</h2>
        <span className="text-[10px] text-[var(--text-muted)]">
          Solid: Top 6 Playoffs · Dashed: 7–10 Play-In
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-0 text-left text-[12px]">
          <thead>
            <tr className="text-[10px] font-bold uppercase text-[var(--text-muted)]">
              <th className="hidden sm:table-cell px-2 py-1.5 w-7 border-b border-[var(--border-subtle)]">#</th>
              <th className="px-2 py-1.5 sticky left-0 z-10 bg-[var(--bg-surface)] border-b border-[var(--border-subtle)] border-r border-r-[var(--border-subtle)]/70 sm:border-r-0">
                Team
              </th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">W</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">L</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">W/L%</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">GB</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">Home</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">Away</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">Conf</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">PS/G</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">PA/G</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">DIFF</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">ORtg</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">DRtg</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">Net</th>
              <th className="px-2 py-1.5 text-right border-b border-[var(--border-subtle)]">STRK</th>
              <th className="px-2.5 py-1.5 text-right border-b border-[var(--border-subtle)]">L10</th>
            </tr>
          </thead>
          <tbody className="num">
            {rows.map((t) => {
              const rowBorder =
                t.seed === 6
                  ? "border-b-2 border-b-[var(--border-strong)]"
                  : t.seed === 10
                    ? "border-b-2 border-b-dashed border-b-[var(--border-strong)]"
                    : "border-b border-b-[var(--border-subtle)]/60";
              return (
              <tr
                key={t.team_id}
                className="group even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
              >
                <td className={`hidden sm:table-cell px-2 py-1.5 text-[11px] text-[var(--text-muted)] ${rowBorder}`}>
                  {t.seed}
                </td>
                <td className={`px-2 py-1.5 whitespace-nowrap sticky left-0 z-10 bg-[var(--bg-surface)] group-even:bg-[var(--bg-zebra)] group-hover:bg-[var(--bg-subtle)] border-r border-r-[var(--border-subtle)]/70 sm:border-r-0 ${rowBorder}`}>
                  <Link
                    href={`/teams/${t.abbr}`}
                    className="flex items-center gap-1.5 sm:gap-2 font-semibold text-[var(--accent)] hover:underline"
                  >
                    <span className="sm:hidden text-[10px] text-[var(--text-muted)] w-4 shrink-0">
                      {t.seed}
                    </span>
                    <TeamLogo abbr={t.abbr} name={t.name} color={t.primary_color} size={18} />
                    <span className="hidden sm:inline">{t.name}</span>
                    <span className="sm:hidden font-bold">{t.abbr}</span>
                  </Link>
                </td>
                <td className={`px-2 py-1.5 text-right font-bold ${rowBorder}`}>{t.wins}</td>
                <td className={`px-2 py-1.5 text-right ${rowBorder}`}>{t.losses}</td>
                <td className={`px-2 py-1.5 text-right font-semibold ${rowBorder}`}>{fmtWinPct(t.win_pct)}</td>
                <td className={`px-2 py-1.5 text-right text-[var(--text-muted)] ${rowBorder}`}>{t.gb}</td>
                <td className={`px-2 py-1.5 text-right text-[var(--text-secondary)] whitespace-nowrap ${rowBorder}`}>{t.home_record}</td>
                <td className={`px-2 py-1.5 text-right text-[var(--text-secondary)] whitespace-nowrap ${rowBorder}`}>{t.away_record}</td>
                <td className={`px-2 py-1.5 text-right text-[var(--text-secondary)] whitespace-nowrap ${rowBorder}`}>{t.conf_record}</td>
                <td className={`px-2 py-1.5 text-right ${rowBorder}`}>{t.ppg.toFixed(1)}</td>
                <td className={`px-2 py-1.5 text-right ${rowBorder}`}>{t.oppg.toFixed(1)}</td>
                <td
                  className={`px-2 py-1.5 text-right font-bold ${rowBorder} ${
                    t.diff > 0
                      ? "text-emerald-700 dark:text-emerald-400"
                      : t.diff < 0
                        ? "text-rose-700 dark:text-rose-400"
                        : ""
                  }`}
                >
                  {fmtSigned(t.diff)}
                </td>
                <td className={`px-2 py-1.5 text-right text-[var(--text-secondary)] ${rowBorder}`}>{t.off_rtg.toFixed(1)}</td>
                <td className={`px-2 py-1.5 text-right text-[var(--text-secondary)] ${rowBorder}`}>{t.def_rtg.toFixed(1)}</td>
                <td
                  className={`px-2 py-1.5 text-right font-semibold ${rowBorder} ${
                    t.net_rtg > 0
                      ? "text-emerald-700 dark:text-emerald-400"
                      : "text-rose-700 dark:text-rose-400"
                  }`}
                >
                  {fmtSigned(t.net_rtg)}
                </td>
                <td className={`px-2 py-1.5 text-right whitespace-nowrap ${rowBorder}`}>{t.streak}</td>
                <td className={`px-2.5 py-1.5 text-right text-[var(--text-secondary)] whitespace-nowrap ${rowBorder}`}>{t.last_10}</td>
              </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

interface RankedTeam extends StandingRow {
  offRank: number;
  defRank: number;
  netRank: number;
}

type EffSortKey = "net_rtg" | "off_rtg" | "def_rtg" | "win_pct";

function computeRanks(
  items: StandingRow[],
  getVal: (item: StandingRow) => number,
  desc: boolean
): Map<number, number> {
  const sorted = [...items].sort((a, b) =>
    desc ? getVal(b) - getVal(a) : getVal(a) - getVal(b)
  );
  const ranks = new Map<number, number>();
  let prevVal: number | null = null;
  let currentRank = 1;
  sorted.forEach((item, idx) => {
    const val = getVal(item);
    if (prevVal === null || val !== prevVal) {
      currentRank = idx + 1;
      prevVal = val;
    }
    ranks.set(item.team_id, currentRank);
  });
  return ranks;
}

export default function StandingsPage() {
  const router = useRouter();
  const { season } = useAppContext();
  const [data, setData] = useState<StandingsResponse | null>(() =>
    api.peekStandings({ season })
  );
  const [view, setView] = useState<"standings" | "efficiency">("standings");
  const [hoveredId, setHoveredId] = useState<number | null>(null);
  const [effSort, setEffSort] = useState<EffSortKey>("net_rtg");
  const [loading, setLoading] = useState(() => !api.peekStandings({ season }));
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const cached = api.peekStandings({ season });
    if (cached) {
      setData(cached);
      setLoading(false);
    } else {
      setLoading(true);
    }
    setError(null);
    api
      .getStandings({ season })
      .then((res) => {
        if (!cancelled) setData(res);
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
  }, [season]);

  const rankedTeams = useMemo<RankedTeam[]>(() => {
    if (!data) return [];
    const combined = [...data.east, ...data.west];
    const offRanks = computeRanks(combined, (t) => t.off_rtg, true);
    const defRanks = computeRanks(combined, (t) => t.def_rtg, false);
    const netRanks = computeRanks(combined, (t) => t.net_rtg, true);
    return combined.map((t) => ({
      ...t,
      offRank: offRanks.get(t.team_id) ?? 0,
      defRank: defRanks.get(t.team_id) ?? 0,
      netRank: netRanks.get(t.team_id) ?? 0,
    }));
  }, [data]);

  const hovered = useMemo(
    () => (hoveredId !== null ? rankedTeams.find((t) => t.team_id === hoveredId) ?? null : null),
    [hoveredId, rankedTeams]
  );

  const sortedEfficiency = useMemo(() => {
    const list = [...rankedTeams];
    list.sort((a, b) => {
      if (effSort === "def_rtg") return a.def_rtg - b.def_rtg;
      if (effSort === "off_rtg") return b.off_rtg - a.off_rtg;
      if (effSort === "win_pct") return b.win_pct - a.win_pct || b.net_rtg - a.net_rtg;
      return b.net_rtg - a.net_rtg;
    });
    return list;
  }, [rankedTeams, effSort]);

  const scatter = useMemo(() => {
    const w = 800;
    const h = 420;
    const pad = { top: 28, right: 32, bottom: 44, left: 54 };
    const avgOff = data?.league_avg_off ?? 114;
    const avgDef = data?.league_avg_def ?? 114;
    const offs = rankedTeams.map((t) => t.off_rtg);
    const defs = rankedTeams.map((t) => t.def_rtg);
    const minOff = Math.floor(Math.min(avgOff - 7, ...(offs.length ? offs : [106])) - 1);
    const maxOff = Math.ceil(Math.max(avgOff + 7, ...(offs.length ? offs : [122])) + 1);
    const minDef = Math.floor(Math.min(avgDef - 7, ...(defs.length ? defs : [106])) - 1);
    const maxDef = Math.ceil(Math.max(avgDef + 7, ...(defs.length ? defs : [122])) + 1);
    const xScale = (v: number) =>
      pad.left + ((v - minOff) / Math.max(1, maxOff - minOff)) * (w - pad.left - pad.right);
    const yScale = (v: number) =>
      pad.top + ((v - minDef) / Math.max(1, maxDef - minDef)) * (h - pad.top - pad.bottom);
    return { w, h, pad, avgOff, avgDef, minOff, maxOff, minDef, maxDef, xScale, yScale };
  }, [rankedTeams, data]);

  const renderRankHalf = (rows: RankedTeam[], startIdx: number) => (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-[12px]">
        <thead>
          <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
            <th className="px-2.5 py-1.5 w-7">#</th>
            <th className="px-2 py-1.5">Team</th>
            <th
              onClick={() => setEffSort("win_pct")}
              className={`px-2 py-1.5 text-right cursor-pointer hover:text-[var(--text-primary)] ${
                effSort === "win_pct" ? "text-[var(--text-primary)] underline" : ""
              }`}
            >
              W-L
            </th>
            <th
              onClick={() => setEffSort("off_rtg")}
              className={`px-2 py-1.5 text-right cursor-pointer hover:text-[var(--text-primary)] ${
                effSort === "off_rtg" ? "text-[var(--text-primary)] underline" : ""
              }`}
            >
              ORtg (Rk)
            </th>
            <th
              onClick={() => setEffSort("def_rtg")}
              className={`px-2 py-1.5 text-right cursor-pointer hover:text-[var(--text-primary)] ${
                effSort === "def_rtg" ? "text-[var(--text-primary)] underline" : ""
              }`}
            >
              DRtg (Rk)
            </th>
            <th
              onClick={() => setEffSort("net_rtg")}
              className={`px-2.5 py-1.5 text-right cursor-pointer hover:text-[var(--text-primary)] ${
                effSort === "net_rtg" ? "text-[var(--text-primary)] underline" : ""
              }`}
            >
              Net (Rk)
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
          {rows.map((t, idx) => {
            const isHov = hoveredId === t.team_id;
            return (
              <tr
                key={t.team_id}
                onMouseEnter={() => setHoveredId(t.team_id)}
                onMouseLeave={() => setHoveredId(null)}
                onClick={() => router.push(`/teams/${t.abbr}`)}
                className={`cursor-pointer ${
                  isHov
                    ? "bg-[var(--accent)]/12"
                    : "even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
                }`}
              >
                <td className="px-2.5 py-1 text-[11px] text-[var(--text-muted)]">
                  {startIdx + idx + 1}
                </td>
                <td className="px-2 py-1 whitespace-nowrap">
                  <Link
                    href={`/teams/${t.abbr}`}
                    className="inline-flex items-center gap-1.5 font-semibold text-[var(--accent)] hover:underline"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <TeamLogo abbr={t.abbr} name={t.name} color={t.primary_color} size={16} />
                    <span>{t.name}</span>
                  </Link>
                </td>
                <td className="px-2 py-1 text-right text-[var(--text-secondary)]">
                  {t.wins}-{t.losses}
                </td>
                <td className="px-2 py-1 text-right whitespace-nowrap">
                  <span className={effSort === "off_rtg" ? "font-bold" : ""}>
                    {t.off_rtg.toFixed(1)}
                  </span>
                  <span className="ml-1 text-[10px] text-[var(--text-muted)]">#{t.offRank}</span>
                </td>
                <td className="px-2 py-1 text-right whitespace-nowrap">
                  <span className={effSort === "def_rtg" ? "font-bold" : ""}>
                    {t.def_rtg.toFixed(1)}
                  </span>
                  <span className="ml-1 text-[10px] text-[var(--text-muted)]">#{t.defRank}</span>
                </td>
                <td className="px-2.5 py-1 text-right whitespace-nowrap">
                  <span
                    className={`font-semibold ${
                      t.net_rtg > 0
                        ? "text-emerald-700 dark:text-emerald-400"
                        : t.net_rtg < 0
                          ? "text-rose-700 dark:text-rose-400"
                          : ""
                    }`}
                  >
                    {fmtSigned(t.net_rtg)}
                  </span>
                  <span className="ml-1 text-[10px] text-[var(--text-muted)]">#{t.netRank}</span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-2">
        <div className="flex items-center gap-5">
          <h1 className="text-base font-black tracking-tight">{season} NBA Standings</h1>
          <div className="flex items-center gap-4">
            {(
              [
                { id: "standings", label: "Conference Tables" },
                { id: "efficiency", label: "ORtg vs. DRtg Chart" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setView(tab.id)}
                className={`text-xs font-semibold pb-0.5 border-b-2 cursor-pointer ${
                  view === tab.id
                    ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                    : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {error && <div className="text-xs text-rose-600">{error}</div>}

      {loading || !data ? (
        <div className="py-8 text-xs text-[var(--text-muted)]">Loading standings...</div>
      ) : view === "standings" ? (
        <div className="space-y-4">
          <ConferenceTable title="Eastern Conference" rows={data.east} />
          <ConferenceTable title="Western Conference" rows={data.west} />
        </div>
      ) : (
        <div className="space-y-4">
          <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3 text-xs">
              <span className="font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                Offensive Rating vs. Defensive Rating ({season})
              </span>
              {hovered ? (
                <span className="num font-semibold">
                  {hovered.name} ({hovered.wins}-{hovered.losses}) · ORtg {hovered.off_rtg.toFixed(1)}{" "}
                  <span className="text-[var(--text-muted)]">(#{hovered.offRank})</span> · DRtg{" "}
                  {hovered.def_rtg.toFixed(1)}{" "}
                  <span className="text-[var(--text-muted)]">(#{hovered.defRank})</span> · Net{" "}
                  {fmtSigned(hovered.net_rtg)}{" "}
                  <span className="text-[var(--text-muted)]">(#{hovered.netRank})</span>
                </span>
              ) : (
                <span className="text-[var(--text-muted)]">
                  Hover a dot or row below to inspect league ranks · Click to open team page
                </span>
              )}
            </div>

            <div className="w-full overflow-x-auto">
              <svg
                viewBox={`0 0 ${scatter.w} ${scatter.h}`}
                className="w-full h-auto max-h-[440px] select-none"
              >
                {[0, 0.25, 0.5, 0.75, 1].map((f) => {
                  const xv = scatter.minOff + f * (scatter.maxOff - scatter.minOff);
                  const yv = scatter.minDef + f * (scatter.maxDef - scatter.minDef);
                  return (
                    <g key={f}>
                      <line
                        x1={scatter.xScale(xv)}
                        y1={scatter.pad.top}
                        x2={scatter.xScale(xv)}
                        y2={scatter.h - scatter.pad.bottom}
                        stroke="currentColor"
                        className="text-[var(--border-subtle)]"
                      />
                      <line
                        x1={scatter.pad.left}
                        y1={scatter.yScale(yv)}
                        x2={scatter.w - scatter.pad.right}
                        y2={scatter.yScale(yv)}
                        stroke="currentColor"
                        className="text-[var(--border-subtle)]"
                      />
                      <text
                        x={scatter.xScale(xv)}
                        y={scatter.h - scatter.pad.bottom + 16}
                        textAnchor="middle"
                        className="fill-[var(--text-muted)] text-[10px] num"
                      >
                        {xv.toFixed(0)}
                      </text>
                      <text
                        x={scatter.pad.left - 10}
                        y={scatter.yScale(yv) + 3}
                        textAnchor="end"
                        className="fill-[var(--text-muted)] text-[10px] num"
                      >
                        {yv.toFixed(0)}
                      </text>
                    </g>
                  );
                })}

                <line
                  x1={scatter.xScale(scatter.avgOff)}
                  y1={scatter.pad.top}
                  x2={scatter.xScale(scatter.avgOff)}
                  y2={scatter.h - scatter.pad.bottom}
                  stroke="currentColor"
                  strokeDasharray="3 3"
                  className="text-[var(--text-muted)]"
                />
                <line
                  x1={scatter.pad.left}
                  y1={scatter.yScale(scatter.avgDef)}
                  x2={scatter.w - scatter.pad.right}
                  y2={scatter.yScale(scatter.avgDef)}
                  stroke="currentColor"
                  strokeDasharray="3 3"
                  className="text-[var(--text-muted)]"
                />

                <text
                  x={scatter.w - scatter.pad.right - 6}
                  y={scatter.pad.top + 13}
                  textAnchor="end"
                  className="fill-[var(--text-muted)] text-[9px] uppercase tracking-wider opacity-70"
                >
                  Good Off · Good Def
                </text>
                <text
                  x={scatter.pad.left + 6}
                  y={scatter.pad.top + 13}
                  textAnchor="start"
                  className="fill-[var(--text-muted)] text-[9px] uppercase tracking-wider opacity-70"
                >
                  Poor Off · Good Def
                </text>
                <text
                  x={scatter.w - scatter.pad.right - 6}
                  y={scatter.h - scatter.pad.bottom - 6}
                  textAnchor="end"
                  className="fill-[var(--text-muted)] text-[9px] uppercase tracking-wider opacity-70"
                >
                  Good Off · Poor Def
                </text>
                <text
                  x={scatter.pad.left + 6}
                  y={scatter.h - scatter.pad.bottom - 6}
                  textAnchor="start"
                  className="fill-[var(--text-muted)] text-[9px] uppercase tracking-wider opacity-70"
                >
                  Poor Off · Poor Def
                </text>

                <text
                  x={(scatter.pad.left + scatter.w - scatter.pad.right) / 2}
                  y={scatter.h - 6}
                  textAnchor="middle"
                  className="fill-[var(--text-secondary)] text-[11px] font-medium"
                >
                  Offensive Rating (pts / 100 poss →)
                </text>
                <text
                  x={14}
                  y={(scatter.pad.top + scatter.h - scatter.pad.bottom) / 2}
                  textAnchor="middle"
                  transform={`rotate(-90 14 ${(scatter.pad.top + scatter.h - scatter.pad.bottom) / 2})`}
                  className="fill-[var(--text-secondary)] text-[11px] font-medium"
                >
                  Defensive Rating (↑ Better)
                </text>

                {hovered && (
                  <g className="pointer-events-none">
                    <line
                      x1={scatter.xScale(hovered.off_rtg)}
                      y1={scatter.pad.top}
                      x2={scatter.xScale(hovered.off_rtg)}
                      y2={scatter.h - scatter.pad.bottom}
                      stroke="currentColor"
                      strokeDasharray="2 2"
                      className="text-[var(--text-primary)] opacity-45"
                    />
                    <line
                      x1={scatter.pad.left}
                      y1={scatter.yScale(hovered.def_rtg)}
                      x2={scatter.w - scatter.pad.right}
                      y2={scatter.yScale(hovered.def_rtg)}
                      stroke="currentColor"
                      strokeDasharray="2 2"
                      className="text-[var(--text-primary)] opacity-45"
                    />
                  </g>
                )}

                {rankedTeams
                  .filter((t) => t.team_id !== hoveredId)
                  .map((t) => {
                    const cx = scatter.xScale(t.off_rtg);
                    const cy = scatter.yScale(t.def_rtg);
                    return (
                      <g
                        key={t.team_id}
                        onMouseEnter={() => setHoveredId(t.team_id)}
                        onMouseLeave={() => setHoveredId(null)}
                        onClick={() => router.push(`/teams/${t.abbr}`)}
                        className={`cursor-pointer transition-opacity ${
                          hoveredId !== null ? "opacity-35" : "opacity-100"
                        }`}
                      >
                        <circle
                          cx={cx}
                          cy={cy}
                          r={6.5}
                          fill={t.primary_color}
                          stroke="var(--bg-surface)"
                          strokeWidth={1.5}
                        />
                        <text
                          x={cx}
                          y={cy - 9}
                          textAnchor="middle"
                          className="fill-[var(--text-primary)] text-[9.5px] font-bold"
                        >
                          {t.abbr}
                        </text>
                      </g>
                    );
                  })}

                {hovered && (() => {
                  const cx = scatter.xScale(hovered.off_rtg);
                  const cy = scatter.yScale(hovered.def_rtg);
                  const boxW = 216;
                  const boxH = 38;
                  const flipX = cx + boxW + 18 > scatter.w - scatter.pad.right;
                  const flipY = cy - boxH / 2 < scatter.pad.top + 4;
                  const bx = Math.max(
                    scatter.pad.left + 4,
                    Math.min(
                      flipX ? cx - boxW - 14 : cx + 14,
                      scatter.w - scatter.pad.right - boxW - 4
                    )
                  );
                  const by = flipY ? cy + 12 : Math.min(cy - boxH / 2, scatter.h - scatter.pad.bottom - boxH - 4);
                  return (
                    <g
                      onMouseEnter={() => setHoveredId(hovered.team_id)}
                      onMouseLeave={() => setHoveredId(null)}
                      onClick={() => router.push(`/teams/${hovered.abbr}`)}
                      className="cursor-pointer"
                    >
                      <circle
                        cx={cx}
                        cy={cy}
                        r={10}
                        fill={hovered.primary_color}
                        stroke="var(--text-primary)"
                        strokeWidth={2}
                      />
                      <g className="pointer-events-none">
                        <rect
                          x={bx}
                          y={by}
                          width={boxW}
                          height={boxH}
                          fill="var(--bg-surface)"
                          stroke="var(--border-strong)"
                          strokeWidth={1}
                        />
                        <text
                          x={bx + 8}
                          y={by + 15}
                          className="fill-[var(--text-primary)] text-[10.5px] font-bold num"
                        >
                          {hovered.abbr} ({hovered.wins}-{hovered.losses}) · Net #{hovered.netRank} (
                          {fmtSigned(hovered.net_rtg)})
                        </text>
                        <text
                          x={bx + 8}
                          y={by + 30}
                          className="fill-[var(--text-secondary)] text-[10px] num"
                        >
                          ORtg #{hovered.offRank} ({hovered.off_rtg.toFixed(1)}) · DRtg #
                          {hovered.defRank} ({hovered.def_rtg.toFixed(1)})
                        </text>
                      </g>
                    </g>
                  );
                })()}
              </svg>
            </div>
          </div>

          <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
            <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-xs font-bold uppercase tracking-wider">
                League Efficiency Rankings ({season})
              </h2>
              <span className="text-[10px] text-[var(--text-muted)]">
                Click ORtg, DRtg, Net, or W-L to sort · League Avg: {scatter.avgOff.toFixed(1)}
              </span>
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-2 lg:divide-x divide-[var(--border-subtle)]">
              {renderRankHalf(sortedEfficiency.slice(0, 15), 0)}
              {renderRankHalf(sortedEfficiency.slice(15), 15)}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
