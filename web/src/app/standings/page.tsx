"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAppContext } from "@/components/AppProvider";
import { api, fmtSigned, fmtWinPct } from "@/lib/api";
import type { StandingRow, StandingsResponse } from "@/lib/types";

function ConferenceTable({
  title,
  rows,
}: {
  title: string;
  rows: StandingRow[];
}) {
  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
      <div className="px-4 py-3 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 flex items-center justify-between">
        <h2 className="text-sm font-extrabold tracking-tight">{title}</h2>
        <div className="flex items-center gap-3 text-[10px] font-semibold text-[var(--text-muted)]">
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-emerald-500" /> 1–6 Playoffs
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full bg-amber-500" /> 7–10 Play-In
          </span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
              <th className="px-3 py-2.5 w-8">#</th>
              <th className="px-3 py-2.5">Team</th>
              <th className="px-2 py-2.5 text-right">W</th>
              <th className="px-2 py-2.5 text-right">L</th>
              <th className="px-2 py-2.5 text-right">PCT</th>
              <th className="px-2 py-2.5 text-right">GB</th>
              <th className="px-2 py-2.5 text-right">HOME</th>
              <th className="px-2 py-2.5 text-right">AWAY</th>
              <th className="px-2 py-2.5 text-right">CONF</th>
              <th className="px-2 py-2.5 text-right">PPG</th>
              <th className="px-2 py-2.5 text-right">OPPG</th>
              <th className="px-2 py-2.5 text-right">DIFF</th>
              <th className="px-2 py-2.5 text-right">NET</th>
              <th className="px-2 py-2.5 text-right">STRK</th>
              <th className="px-3 py-2.5 text-right">L10</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border-subtle)]">
            {rows.map((t) => (
              <tr
                key={t.team_id}
                className={`hover:bg-[var(--bg-subtle)]/55 transition-colors ${
                  t.seed === 6
                    ? "border-b-2 border-b-emerald-500/50"
                    : t.seed === 10
                      ? "border-b-2 border-b-amber-500/50"
                      : ""
                }`}
              >
                <td className="px-3 py-2.5 num font-bold text-[var(--text-muted)]">
                  {t.seed}
                </td>
                <td className="px-3 py-2.5 whitespace-nowrap">
                  <Link
                    href={`/teams/${t.abbr}`}
                    className="flex items-center gap-2 font-semibold hover:text-red-600 dark:hover:text-red-400"
                  >
                    <span
                      className="h-2.5 w-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: t.primary_color }}
                    />
                    <span>{t.name}</span>
                    <span className="text-[11px] font-bold text-[var(--text-muted)]">
                      {t.abbr}
                    </span>
                  </Link>
                </td>
                <td className="px-2 py-2.5 text-right num font-bold">{t.wins}</td>
                <td className="px-2 py-2.5 text-right num">{t.losses}</td>
                <td className="px-2 py-2.5 text-right num font-semibold">
                  {fmtWinPct(t.win_pct)}
                </td>
                <td className="px-2 py-2.5 text-right num text-[var(--text-muted)]">
                  {t.gb}
                </td>
                <td className="px-2 py-2.5 text-right num text-[var(--text-secondary)]">
                  {t.home_record}
                </td>
                <td className="px-2 py-2.5 text-right num text-[var(--text-secondary)]">
                  {t.away_record}
                </td>
                <td className="px-2 py-2.5 text-right num text-[var(--text-secondary)]">
                  {t.conf_record}
                </td>
                <td className="px-2 py-2.5 text-right num">{t.ppg.toFixed(1)}</td>
                <td className="px-2 py-2.5 text-right num">{t.oppg.toFixed(1)}</td>
                <td
                  className={`px-2 py-2.5 text-right num font-bold ${
                    t.diff > 0
                      ? "text-emerald-600 dark:text-emerald-400"
                      : t.diff < 0
                        ? "text-rose-600 dark:text-rose-400"
                        : "text-[var(--text-muted)]"
                  }`}
                >
                  {fmtSigned(t.diff)}
                </td>
                <td
                  className={`px-2 py-2.5 text-right num font-semibold ${
                    t.net_rtg > 0
                      ? "text-emerald-600 dark:text-emerald-400"
                      : "text-rose-600 dark:text-rose-400"
                  }`}
                >
                  {fmtSigned(t.net_rtg)}
                </td>
                <td className="px-2 py-2.5 text-right num font-medium">
                  <span
                    className={
                      t.streak.startsWith("W")
                        ? "text-emerald-600 dark:text-emerald-400"
                        : t.streak.startsWith("L")
                          ? "text-rose-600 dark:text-rose-400"
                          : "text-[var(--text-muted)]"
                    }
                  >
                    {t.streak}
                  </span>
                </td>
                <td className="px-3 py-2.5 text-right num text-[var(--text-secondary)]">
                  {t.last_10}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function StandingsPage() {
  const router = useRouter();
  const { season } = useAppContext();
  const [data, setData] = useState<StandingsResponse | null>(() =>
    api.peekStandings({ season })
  );
  const [view, setView] = useState<"standings" | "efficiency">("standings");
  const [hovered, setHovered] = useState<StandingRow | null>(null);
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

  const allTeams = useMemo(
    () => (data ? [...data.east, ...data.west] : []),
    [data]
  );

  const scatter = useMemo(() => {
    const w = 800;
    const h = 420;
    const pad = { top: 28, right: 32, bottom: 44, left: 54 };
    const avgOff = data?.league_avg_off ?? 114;
    const avgDef = data?.league_avg_def ?? 114;
    const offs = allTeams.map((t) => t.off_rtg);
    const defs = allTeams.map((t) => t.def_rtg);
    const minOff = Math.floor(Math.min(avgOff - 7, ...(offs.length ? offs : [106])) - 1);
    const maxOff = Math.ceil(Math.max(avgOff + 7, ...(offs.length ? offs : [122])) + 1);
    const minDef = Math.floor(Math.min(avgDef - 7, ...(defs.length ? defs : [106])) - 1);
    const maxDef = Math.ceil(Math.max(avgDef + 7, ...(defs.length ? defs : [122])) + 1);

    const xScale = (v: number) =>
      pad.left + ((v - minOff) / Math.max(1, maxOff - minOff)) * (w - pad.left - pad.right);
    const yScale = (v: number) =>
      pad.top + ((v - minDef) / Math.max(1, maxDef - minDef)) * (h - pad.top - pad.bottom);

    return { w, h, pad, avgOff, avgDef, minOff, maxOff, minDef, maxDef, xScale, yScale };
  }, [allTeams, data]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold tracking-tight">
            {season} NBA Standings &amp; Team Efficiency
          </h1>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            Official Eastern &amp; Western Conference records, home/road splits, streaks, and team efficiency. Click any team for its full hub.
          </p>
        </div>

        <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5 self-start">
          {(
            [
              { id: "standings", label: "Conference Standings" },
              { id: "efficiency", label: "Team Efficiency Chart" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setView(tab.id)}
              className={`px-3 py-1 rounded text-xs font-semibold transition-colors cursor-pointer ${
                view === tab.id
                  ? "bg-red-600 text-white"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="text-sm text-rose-500">Error loading standings: {error}</div>}

      {loading || !data ? (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-10 text-center text-xs text-[var(--text-muted)]">
          Loading {season} standings...
        </div>
      ) : view === "standings" ? (
        <div className="space-y-6">
          <ConferenceTable title="Eastern Conference" rows={data.east} />
          <ConferenceTable title="Western Conference" rows={data.west} />
        </div>
      ) : (
        <div className="space-y-5">
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div>
                <h2 className="text-sm font-extrabold">
                  Offensive Rating vs. Defensive Rating ({season})
                </h2>
                <p className="text-[11px] text-[var(--text-muted)]">
                  Top-right = elite offense + elite defense (Y-axis inverted so lower DRtg is higher). Click a team to open its hub.
                </p>
              </div>
              {hovered ? (
                <div className="text-xs px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center gap-3">
                  <span className="font-bold flex items-center gap-1.5">
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: hovered.primary_color }}
                    />
                    {hovered.name} ({hovered.wins}-{hovered.losses})
                  </span>
                  <span className="num text-emerald-600 dark:text-emerald-400">
                    ORtg {hovered.off_rtg.toFixed(1)}
                  </span>
                  <span className="num text-sky-600 dark:text-sky-400">
                    DRtg {hovered.def_rtg.toFixed(1)}
                  </span>
                  <span className="num font-bold">
                    Net {fmtSigned(hovered.net_rtg)}
                  </span>
                </div>
              ) : (
                <div className="text-[11px] text-[var(--text-muted)]">
                  Hover or click any team dot
                </div>
              )}
            </div>

            <div className="w-full overflow-x-auto">
              <svg
                viewBox={`0 0 ${scatter.w} ${scatter.h}`}
                className="w-full h-auto max-h-[440px] select-none"
              >
                <text
                  x={scatter.w - scatter.pad.right - 8}
                  y={scatter.pad.top + 16}
                  textAnchor="end"
                  className="fill-emerald-600 dark:fill-emerald-400 text-[10px] font-bold uppercase tracking-wider opacity-75"
                >
                  Contenders (+Off / +Def)
                </text>
                <text
                  x={scatter.pad.left + 8}
                  y={scatter.pad.top + 16}
                  textAnchor="start"
                  className="fill-sky-600 dark:fill-sky-400 text-[10px] font-bold uppercase tracking-wider opacity-70"
                >
                  Defense-First
                </text>
                <text
                  x={scatter.w - scatter.pad.right - 8}
                  y={scatter.h - scatter.pad.bottom - 10}
                  textAnchor="end"
                  className="fill-amber-600 dark:fill-amber-400 text-[10px] font-bold uppercase tracking-wider opacity-70"
                >
                  Offense-First
                </text>
                <text
                  x={scatter.pad.left + 8}
                  y={scatter.h - scatter.pad.bottom - 10}
                  textAnchor="start"
                  className="fill-rose-500 text-[10px] font-bold uppercase tracking-wider opacity-65"
                >
                  Rebuilding
                </text>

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
                  strokeDasharray="4 4"
                  className="text-[var(--text-muted)] opacity-60"
                />
                <line
                  x1={scatter.pad.left}
                  y1={scatter.yScale(scatter.avgDef)}
                  x2={scatter.w - scatter.pad.right}
                  y2={scatter.yScale(scatter.avgDef)}
                  stroke="currentColor"
                  strokeDasharray="4 4"
                  className="text-[var(--text-muted)] opacity-60"
                />

                <text
                  x={(scatter.pad.left + scatter.w - scatter.pad.right) / 2}
                  y={scatter.h - 6}
                  textAnchor="middle"
                  className="fill-[var(--text-secondary)] text-[11px] font-medium"
                >
                  Offensive Rating (pts / 100 poss → Better)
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

                {allTeams.map((t) => {
                  const cx = scatter.xScale(t.off_rtg);
                  const cy = scatter.yScale(t.def_rtg);
                  const isHov = hovered?.team_id === t.team_id;
                  return (
                    <g
                      key={t.team_id}
                      onMouseEnter={() => setHovered(t)}
                      onMouseLeave={() => setHovered(null)}
                      onClick={() => router.push(`/teams/${t.abbr}`)}
                      className="cursor-pointer"
                    >
                      <circle
                        cx={cx}
                        cy={cy}
                        r={isHov ? 11 : 8}
                        fill={t.primary_color}
                        fillOpacity={isHov ? 0.96 : 0.84}
                        stroke="var(--bg-surface)"
                        strokeWidth={2}
                      />
                      <text
                        x={cx}
                        y={cy - 11}
                        textAnchor="middle"
                        className="fill-[var(--text-primary)] text-[9.5px] font-bold"
                      >
                        {t.abbr}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
