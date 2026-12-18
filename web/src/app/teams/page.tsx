"use client";

import React, { useEffect, useMemo, useState } from "react";
import { useAppContext } from "@/components/AppProvider";
import { api, fmtPct, fmtSigned } from "@/lib/api";
import type { TeamRating } from "@/lib/types";

export default function TeamsPage() {
  const { season, modelVersion } = useAppContext();
  const [teams, setTeams] = useState<TeamRating[]>([]);
  const [avgOff, setAvgOff] = useState(114.0);
  const [avgDef, setAvgDef] = useState(114.0);
  const [conference, setConference] = useState<"ALL" | "East" | "West">("ALL");
  const [hovered, setHovered] = useState<TeamRating | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getTeams({
        season,
        model_version: modelVersion,
        conference: conference === "ALL" ? undefined : conference,
      })
      .then((res) => {
        if (!cancelled) {
          setTeams(res.teams);
          setAvgOff(res.league_avg_off);
          setAvgDef(res.league_avg_def);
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
  }, [season, modelVersion, conference]);

  // Compute SVG scatter bounds dynamically from team adjusted ratings
  const scatter = useMemo(() => {
    const w = 780;
    const h = 420;
    const pad = { top: 28, right: 32, bottom: 44, left: 54 };
    const offs = teams.map((t) => t.adj_off_rtg);
    const defs = teams.map((t) => t.adj_def_rtg);
    const minOff = Math.floor(Math.min(avgOff - 7, ...(offs.length ? offs : [106])) - 1);
    const maxOff = Math.ceil(Math.max(avgOff + 7, ...(offs.length ? offs : [122])) + 1);
    const minDef = Math.floor(Math.min(avgDef - 7, ...(defs.length ? defs : [106])) - 1);
    const maxDef = Math.ceil(Math.max(avgDef + 7, ...(defs.length ? defs : [122])) + 1);

    const xScale = (v: number) =>
      pad.left + ((v - minOff) / Math.max(1, maxOff - minOff)) * (w - pad.left - pad.right);
    // Invert Y axis so LOWER (better) defensive rating is at the TOP
    const yScale = (v: number) =>
      pad.top + ((v - minDef) / Math.max(1, maxDef - minDef)) * (h - pad.top - pad.bottom);

    return { w, h, pad, minOff, maxOff, minDef, maxDef, xScale, yScale };
  }, [teams, avgOff, avgDef]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Team Power Ratings & Efficiency</h1>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            Strength-of-schedule adjusted offensive/defensive ratings, power rankings, and 82-game projections ({season}).
          </p>
        </div>

        <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5 self-start">
          {(["ALL", "East", "West"] as const).map((conf) => (
            <button
              key={conf}
              type="button"
              onClick={() => setConference(conf)}
              className={`px-3 py-1 rounded text-xs font-medium transition-colors cursor-pointer ${
                conference === conf
                  ? "bg-teal-600 text-white dark:bg-teal-500 dark:text-slate-950"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {conf === "ALL" ? "League" : conf}
            </button>
          ))}
        </div>
      </div>

      {/* Offense vs Defense Scatter Plot */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-sm font-semibold">Adjusted Offense vs. Adjusted Defense</h2>
            <p className="text-[11px] text-[var(--text-muted)]">
              Top-right = elite offense + elite defense (Y-axis inverted so lower DRtg is higher).
            </p>
          </div>
          {hovered ? (
            <div className="text-xs px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center gap-3">
              <span className="font-semibold flex items-center gap-1.5">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: hovered.primary_color }}
                />
                {hovered.name} ({hovered.wins}-{hovered.losses})
              </span>
              <span className="num text-emerald-600 dark:text-emerald-400">
                AdjO {hovered.adj_off_rtg.toFixed(1)}
              </span>
              <span className="num text-sky-600 dark:text-sky-400">
                AdjD {hovered.adj_def_rtg.toFixed(1)}
              </span>
              <span className="num font-semibold">
                Net {fmtSigned(hovered.adj_net_rtg)}
              </span>
            </div>
          ) : (
            <div className="text-[11px] text-[var(--text-muted)]">Hover a team dot to inspect splits</div>
          )}
        </div>

        <div className="w-full overflow-x-auto">
          <svg
            viewBox={`0 0 ${scatter.w} ${scatter.h}`}
            className="w-full h-auto max-h-[420px] select-none"
          >
            {/* Quadrant Labels */}
            <text
              x={scatter.w - scatter.pad.right - 8}
              y={scatter.pad.top + 16}
              textAnchor="end"
              className="fill-teal-600 dark:fill-teal-400 text-[10px] font-semibold uppercase tracking-wider opacity-70"
            >
              Contenders (+Off / +Def)
            </text>
            <text
              x={scatter.pad.left + 8}
              y={scatter.pad.top + 16}
              textAnchor="start"
              className="fill-sky-600 dark:fill-sky-400 text-[10px] font-semibold uppercase tracking-wider opacity-65"
            >
              Defense-First
            </text>
            <text
              x={scatter.w - scatter.pad.right - 8}
              y={scatter.h - scatter.pad.bottom - 10}
              textAnchor="end"
              className="fill-amber-600 dark:fill-amber-400 text-[10px] font-semibold uppercase tracking-wider opacity-65"
            >
              Offense-First
            </text>
            <text
              x={scatter.pad.left + 8}
              y={scatter.h - scatter.pad.bottom - 10}
              textAnchor="start"
              className="fill-rose-500 text-[10px] font-semibold uppercase tracking-wider opacity-60"
            >
              Rebuilding
            </text>

            {/* Gridlines */}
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
                    strokeWidth={1}
                  />
                  <line
                    x1={scatter.pad.left}
                    y1={scatter.yScale(yv)}
                    x2={scatter.w - scatter.pad.right}
                    y2={scatter.yScale(yv)}
                    stroke="currentColor"
                    className="text-[var(--border-subtle)]"
                    strokeWidth={1}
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

            {/* League Average Crosshairs */}
            <line
              x1={scatter.xScale(avgOff)}
              y1={scatter.pad.top}
              x2={scatter.xScale(avgOff)}
              y2={scatter.h - scatter.pad.bottom}
              stroke="currentColor"
              strokeDasharray="4 4"
              className="text-[var(--text-muted)] opacity-60"
              strokeWidth={1.25}
            />
            <line
              x1={scatter.pad.left}
              y1={scatter.yScale(avgDef)}
              x2={scatter.w - scatter.pad.right}
              y2={scatter.yScale(avgDef)}
              stroke="currentColor"
              strokeDasharray="4 4"
              className="text-[var(--text-muted)] opacity-60"
              strokeWidth={1.25}
            />

            {/* Axis Titles */}
            <text
              x={(scatter.pad.left + scatter.w - scatter.pad.right) / 2}
              y={scatter.h - 6}
              textAnchor="middle"
              className="fill-[var(--text-secondary)] text-[11px] font-medium"
            >
              Adjusted Offensive Rating (pts / 100 poss → Better)
            </text>
            <text
              x={14}
              y={(scatter.pad.top + scatter.h - scatter.pad.bottom) / 2}
              textAnchor="middle"
              transform={`rotate(-90 14 ${(scatter.pad.top + scatter.h - scatter.pad.bottom) / 2})`}
              className="fill-[var(--text-secondary)] text-[11px] font-medium"
            >
              Adjusted Defensive Rating (↑ Better)
            </text>

            {/* Team Points */}
            {teams.map((t) => {
              const cx = scatter.xScale(t.adj_off_rtg);
              const cy = scatter.yScale(t.adj_def_rtg);
              const isHov = hovered?.team_id === t.team_id;
              return (
                <g
                  key={t.team_id}
                  onMouseEnter={() => setHovered(t)}
                  onMouseLeave={() => setHovered(null)}
                  className="cursor-pointer"
                >
                  <circle
                    cx={cx}
                    cy={cy}
                    r={isHov ? 11 : 8}
                    fill={t.primary_color}
                    fillOpacity={isHov ? 0.95 : 0.82}
                    stroke="var(--bg-surface)"
                    strokeWidth={2}
                  />
                  <text
                    x={cx}
                    y={cy - 11}
                    textAnchor="middle"
                    className="fill-[var(--text-primary)] text-[9.5px] font-semibold"
                  >
                    {t.abbr}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </div>

      {/* Team Ratings Table */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
        {error ? (
          <div className="p-6 text-sm text-rose-500">Error loading teams: {error}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/70 text-[11px] uppercase tracking-wider text-[var(--text-secondary)]">
                  <th className="px-3 py-2.5">#</th>
                  <th className="px-3 py-2.5">Team</th>
                  <th className="px-3 py-2.5">Conf</th>
                  <th className="px-3 py-2.5">W-L</th>
                  <th className="px-3 py-2.5">Power</th>
                  <th className="px-3 py-2.5">Adj Off</th>
                  <th className="px-3 py-2.5">Adj Def</th>
                  <th className="px-3 py-2.5">Adj Net</th>
                  <th className="px-3 py-2.5">SOS</th>
                  <th className="px-3 py-2.5">Pace</th>
                  <th className="px-3 py-2.5">Proj W-L</th>
                  <th className="px-3 py-2.5">Playoffs</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)] text-xs">
                {loading ? (
                  <tr>
                    <td colSpan={12} className="px-4 py-8 text-center text-[var(--text-muted)]">
                      Loading team ratings...
                    </td>
                  </tr>
                ) : (
                  teams.map((t) => (
                    <tr key={t.team_id} className="hover:bg-[var(--bg-subtle)]/55 transition-colors">
                      <td className="px-3 py-2.5 num text-[var(--text-muted)]">{t.rank}</td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          <span
                            className="h-2.5 w-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: t.primary_color }}
                          />
                          <span className="font-semibold">{t.name}</span>
                          <span className="text-[11px] text-[var(--text-muted)]">{t.abbr}</span>
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-[var(--text-secondary)]">{t.conference}</td>
                      <td className="px-3 py-2.5 num font-medium">
                        {t.wins}-{t.losses}
                      </td>
                      <td className="px-3 py-2.5 num font-bold">
                        <span
                          className={
                            t.power_rating >= 2
                              ? "text-teal-600 dark:text-teal-400"
                              : t.power_rating <= -2
                                ? "text-rose-600 dark:text-rose-400"
                                : "text-[var(--text-primary)]"
                          }
                        >
                          {fmtSigned(t.power_rating)}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 num">{t.adj_off_rtg.toFixed(1)}</td>
                      <td className="px-3 py-2.5 num">{t.adj_def_rtg.toFixed(1)}</td>
                      <td className="px-3 py-2.5 num font-semibold">
                        <span
                          className={
                            t.adj_net_rtg > 0
                              ? "text-emerald-600 dark:text-emerald-400"
                              : "text-rose-600 dark:text-rose-400"
                          }
                        >
                          {fmtSigned(t.adj_net_rtg)}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 num text-[var(--text-secondary)]">
                        {fmtSigned(t.sos, 2)}
                      </td>
                      <td className="px-3 py-2.5 num text-[var(--text-secondary)]">{t.pace.toFixed(1)}</td>
                      <td className="px-3 py-2.5 num">
                        {t.proj_wins.toFixed(1)}-{t.proj_losses.toFixed(1)}
                      </td>
                      <td className="px-3 py-2.5 num font-medium">{fmtPct(t.playoff_prob, 0)}</td>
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
