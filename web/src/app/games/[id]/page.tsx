"use client";

import React, { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { api, fmtPct, fmtSigned } from "@/lib/api";
import type { GameDetailResponse, PbpEvent } from "@/lib/types";

export default function GameDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [data, setData] = useState<GameDetailResponse | null>(null);
  const [hoveredEv, setHoveredEv] = useState<PbpEvent | null>(null);
  const [periodFilter, setPeriodFilter] = useState<number | "ALL">("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api
      .getGameDetail(id)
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
  }, [id]);

  if (loading) {
    return <div className="p-8 text-center text-xs text-[var(--text-muted)]">Loading game details...</div>;
  }
  if (error || !data) {
    return (
      <div className="space-y-3">
        <Link href="/games" className="inline-flex items-center gap-1 text-xs text-teal-500">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Games
        </Link>
        <div className="text-sm text-rose-500">Could not load game {id}: {error}</div>
      </div>
    );
  }

  const { game, pbp } = data;
  const maxSec = Math.max(2880, ...pbp.map((e) => e.seconds_elapsed));
  const w = 820;
  const h = 240;
  const pad = { top: 20, right: 20, bottom: 30, left: 44 };
  const xScale = (s: number) => pad.left + (s / maxSec) * (w - pad.left - pad.right);
  const yScale = (wp: number) => pad.top + (1 - wp) * (h - pad.top - pad.bottom);

  const pathD = pbp
    .map((e, i) => `${i === 0 ? "M" : "L"}${xScale(e.seconds_elapsed).toFixed(1)},${yScale(e.home_win_prob).toFixed(1)}`)
    .join(" ");

  const visiblePbp = pbp
    .filter((e) => periodFilter === "ALL" || e.period === periodFilter)
    .slice()
    .reverse();

  return (
    <div className="space-y-6">
      <Link
        href="/games"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
      >
        <ArrowLeft className="w-3.5 h-3.5" /> Back to Games
      </Link>

      {/* Matchup Header */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
        <div className="flex flex-col md:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="text-right">
              <div className="text-xs text-[var(--text-muted)]">AWAY · Pwr {fmtSigned(game.away_power)}</div>
              <div className="text-lg font-bold">{game.away_name}</div>
            </div>
            <div className="num text-3xl font-extrabold">
              {game.away_score !== null ? game.away_score : fmtPct(game.away_win_prob, 0)}
            </div>
          </div>

          <div className="text-center">
            <div className="text-[11px] uppercase tracking-wider text-[var(--text-muted)] num">
              {game.game_date} · {game.status}
            </div>
            <div className="text-xs font-medium mt-1 num">
              Pre-game: {game.home_abbr} {fmtPct(game.home_win_prob, 0)} ({fmtSigned(-game.pred_home_margin)} spread · O/U{" "}
              {game.pred_total.toFixed(1)})
            </div>
          </div>

          <div className="flex items-center gap-4">
            <div className="num text-3xl font-extrabold">
              {game.home_score !== null ? game.home_score : fmtPct(game.home_win_prob, 0)}
            </div>
            <div className="text-left">
              <div className="text-xs text-[var(--text-muted)]">HOME · Pwr {fmtSigned(game.home_power)}</div>
              <div className="text-lg font-bold">{game.home_name}</div>
            </div>
          </div>
        </div>
      </div>

      {/* Win Probability Chart */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
          <div>
            <h2 className="text-sm font-semibold">In-Game Win Probability ({game.home_abbr} Home)</h2>
            <p className="text-[11px] text-[var(--text-muted)]">
              Above 50% favors {game.home_abbr}; below 50% favors {game.away_abbr}.
            </p>
          </div>
          {hoveredEv && (
            <div className="text-xs px-3 py-1 rounded-md bg-[var(--bg-subtle)] border border-[var(--border-subtle)] num">
              Q{hoveredEv.period} {hoveredEv.clock} · {game.away_abbr} {hoveredEv.away_score} - {hoveredEv.home_score}{" "}
              {game.home_abbr} · <strong>{game.home_abbr} {fmtPct(hoveredEv.home_win_prob, 1)}</strong>
            </div>
          )}
        </div>

        {pbp.length === 0 ? (
          <div className="py-10 text-center text-xs text-[var(--text-muted)]">
            Play-by-play timeline is available for completed games with ingested PBP events.
          </div>
        ) : (
          <div className="w-full overflow-x-auto">
            <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-auto max-h-[260px]">
              {/* Quarter dividers */}
              {[0, 720, 1440, 2160, 2880].map((sec, idx) => (
                <g key={sec}>
                  <line
                    x1={xScale(sec)}
                    y1={pad.top}
                    x2={xScale(sec)}
                    y2={h - pad.bottom}
                    stroke="currentColor"
                    className="text-[var(--border-subtle)]"
                  />
                  {idx < 4 && (
                    <text
                      x={xScale(sec + 360)}
                      y={h - 10}
                      textAnchor="middle"
                      className="fill-[var(--text-muted)] text-[10px] font-medium"
                    >
                      Q{idx + 1}
                    </text>
                  )}
                </g>
              ))}

              {/* 50% reference line */}
              <line
                x1={pad.left}
                y1={yScale(0.5)}
                x2={w - pad.right}
                y2={yScale(0.5)}
                stroke="currentColor"
                strokeDasharray="4 4"
                className="text-[var(--text-muted)]"
              />
              {[1, 0.75, 0.5, 0.25, 0].map((p) => (
                <text
                  key={p}
                  x={pad.left - 8}
                  y={yScale(p) + 3}
                  textAnchor="end"
                  className="fill-[var(--text-muted)] text-[10px] num"
                >
                  {Math.round(p * 100)}%
                </text>
              ))}

              {/* Curve */}
              <path
                d={pathD}
                fill="none"
                stroke="var(--accent)"
                strokeWidth={2.25}
                strokeLinejoin="round"
              />

              {/* Hover targets */}
              {pbp.map((ev) => (
                <circle
                  key={ev.event_num}
                  cx={xScale(ev.seconds_elapsed)}
                  cy={yScale(ev.home_win_prob)}
                  r={hoveredEv?.event_num === ev.event_num ? 5 : 2.5}
                  fill={hoveredEv?.event_num === ev.event_num ? "var(--accent)" : "transparent"}
                  onMouseEnter={() => setHoveredEv(ev)}
                  className="cursor-pointer"
                />
              ))}
            </svg>
          </div>
        )}
      </div>

      {/* Play-by-Play Log */}
      {pbp.length > 0 && (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
            <h2 className="text-sm font-semibold">Play-by-Play Log ({visiblePbp.length} events)</h2>
            <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5 text-xs">
              {(["ALL", 1, 2, 3, 4] as const).map((q) => (
                <button
                  key={String(q)}
                  type="button"
                  onClick={() => setPeriodFilter(q)}
                  className={`px-2 py-0.5 rounded cursor-pointer ${
                    periodFilter === q
                      ? "bg-teal-600 text-white dark:bg-teal-500 dark:text-slate-950 font-medium"
                      : "text-[var(--text-secondary)]"
                  }`}
                >
                  {q === "ALL" ? "All" : `Q${q}`}
                </button>
              ))}
            </div>
          </div>

          <div className="max-h-[420px] overflow-y-auto divide-y divide-[var(--border-subtle)] text-xs">
            {visiblePbp.map((ev) => (
              <div key={ev.event_num} className="px-4 py-2 flex items-center justify-between gap-4 hover:bg-[var(--bg-subtle)]/40">
                <div className="flex items-center gap-3 min-w-0">
                  <span className="num text-[11px] text-[var(--text-muted)] w-14 shrink-0">
                    Q{ev.period} {ev.clock}
                  </span>
                  <span className="num text-[11px] font-semibold w-9 shrink-0 text-[var(--text-secondary)]">
                    {ev.team_abbr || "—"}
                  </span>
                  <span className="truncate">{ev.description}</span>
                </div>
                <div className="flex items-center gap-4 shrink-0 num">
                  <span className="font-semibold">
                    {ev.away_score}-{ev.home_score}
                  </span>
                  <span className="text-[11px] text-[var(--text-muted)] w-12 text-right">
                    {fmtPct(ev.home_win_prob, 0)}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
