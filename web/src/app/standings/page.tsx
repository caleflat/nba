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
      <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between">
        <h2 className="text-xs font-bold uppercase tracking-wider">{title}</h2>
        <span className="text-[10px] text-[var(--text-muted)]">
          Solid line: Top 6 Playoffs · Dashed: 7–10 Play-In
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left text-[12px]">
          <thead>
            <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
              <th className="px-2.5 py-1.5 w-7">#</th>
              <th className="px-2 py-1.5">Team</th>
              <th className="px-2 py-1.5 text-right">W</th>
              <th className="px-2 py-1.5 text-right">L</th>
              <th className="px-2 py-1.5 text-right">W/L%</th>
              <th className="px-2 py-1.5 text-right">GB</th>
              <th className="px-2 py-1.5 text-right">Home</th>
              <th className="px-2 py-1.5 text-right">Away</th>
              <th className="px-2 py-1.5 text-right">Conf</th>
              <th className="px-2 py-1.5 text-right">PS/G</th>
              <th className="px-2 py-1.5 text-right">PA/G</th>
              <th className="px-2 py-1.5 text-right">DIFF</th>
              <th className="px-2 py-1.5 text-right">ORtg</th>
              <th className="px-2 py-1.5 text-right">DRtg</th>
              <th className="px-2 py-1.5 text-right">Net</th>
              <th className="px-2 py-1.5 text-right">STRK</th>
              <th className="px-2.5 py-1.5 text-right">L10</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
            {rows.map((t) => (
              <tr
                key={t.team_id}
                className={`even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70 ${
                  t.seed === 6
                    ? "border-b-2 border-b-[var(--border-strong)]"
                    : t.seed === 10
                      ? "border-b-2 border-b-dashed border-b-[var(--border-strong)]"
                      : ""
                }`}
              >
                <td className="px-2.5 py-1.5 text-[11px] text-[var(--text-muted)]">{t.seed}</td>
                <td className="px-2 py-1.5 whitespace-nowrap">
                  <Link
                    href={`/teams/${t.abbr}`}
                    className="flex items-center gap-2 font-semibold text-[var(--accent)] hover:underline"
                  >
                    <TeamLogo abbr={t.abbr} name={t.name} color={t.primary_color} size={18} />
                    <span>{t.name}</span>
                  </Link>
                </td>
                <td className="px-2 py-1.5 text-right font-bold">{t.wins}</td>
                <td className="px-2 py-1.5 text-right">{t.losses}</td>
                <td className="px-2 py-1.5 text-right font-semibold">{fmtWinPct(t.win_pct)}</td>
                <td className="px-2 py-1.5 text-right text-[var(--text-muted)]">{t.gb}</td>
                <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">{t.home_record}</td>
                <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">{t.away_record}</td>
                <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">{t.conf_record}</td>
                <td className="px-2 py-1.5 text-right">{t.ppg.toFixed(1)}</td>
                <td className="px-2 py-1.5 text-right">{t.oppg.toFixed(1)}</td>
                <td
                  className={`px-2 py-1.5 text-right font-bold ${
                    t.diff > 0
                      ? "text-emerald-700 dark:text-emerald-400"
                      : t.diff < 0
                        ? "text-rose-700 dark:text-rose-400"
                        : ""
                  }`}
                >
                  {fmtSigned(t.diff)}
                </td>
                <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">{t.off_rtg.toFixed(1)}</td>
                <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">{t.def_rtg.toFixed(1)}</td>
                <td
                  className={`px-2 py-1.5 text-right font-semibold ${
                    t.net_rtg > 0
                      ? "text-emerald-700 dark:text-emerald-400"
                      : "text-rose-700 dark:text-rose-400"
                  }`}
                >
                  {fmtSigned(t.net_rtg)}
                </td>
                <td className="px-2 py-1.5 text-right">{t.streak}</td>
                <td className="px-2.5 py-1.5 text-right text-[var(--text-secondary)]">{t.last_10}</td>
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

  const allTeams = useMemo(() => (data ? [...data.east, ...data.west] : []), [data]);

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
        <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3 text-xs">
            <span className="font-bold uppercase tracking-wider text-[var(--text-secondary)]">
              Offensive Rating vs. Defensive Rating ({season})
            </span>
            {hovered ? (
              <span className="num font-semibold">
                {hovered.name} ({hovered.wins}-{hovered.losses}) · ORtg {hovered.off_rtg.toFixed(1)} ·
                DRtg {hovered.def_rtg.toFixed(1)} · Net {fmtSigned(hovered.net_rtg)}
              </span>
            ) : (
              <span className="text-[var(--text-muted)]">Hover or click any team</span>
            )}
          </div>

          <div className="w-full overflow-x-auto">
            <svg viewBox={`0 0 ${scatter.w} ${scatter.h}`} className="w-full h-auto max-h-[440px] select-none">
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
                      r={isHov ? 10 : 7}
                      fill={t.primary_color}
                      stroke="var(--bg-surface)"
                      strokeWidth={1.5}
                    />
                    <text
                      x={cx}
                      y={cy - 10}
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
      )}
    </div>
  );
}
