"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, ChevronRight } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { api, fmtPct, fmtSigned } from "@/lib/api";
import type { GamePrediction } from "@/lib/types";

function formatGameDate(isoDate: string): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  if (!y || !m || !d) return isoDate;
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.toLocaleDateString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
}

export default function GamesPage() {
  const { season, modelVersion, meta } = useAppContext();
  const [status, setStatus] = useState<"scheduled" | "final" | "all">("scheduled");
  const [team, setTeam] = useState("");
  const [games, setGames] = useState<GamePrediction[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setStatus(season === (meta?.current_season ?? "2026-27") ? "scheduled" : "final");
  }, [season, meta?.current_season]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getGames({
        season,
        model_version: modelVersion,
        status,
        team: team || undefined,
        limit: 80,
      })
      .then((res) => {
        if (!cancelled) setGames(res.games);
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
  }, [season, modelVersion, status, team]);

  // Group games by date
  const grouped = games.reduce<Record<string, GamePrediction[]>>((acc, g) => {
    (acc[g.game_date] ||= []).push(g);
    return acc;
  }, {});
  const dates = Object.keys(grouped);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Games & Win Probability Predictions</h1>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            Pre-game win probabilities, predicted spreads, rest/B2B adjustments, and play-by-play win curves ({season}).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5">
            {(
              [
                { id: "scheduled", label: "Upcoming" },
                { id: "final", label: "Finals" },
                { id: "all", label: "All" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setStatus(tab.id)}
                className={`px-3 py-1 rounded text-xs font-medium transition-colors cursor-pointer ${
                  status === tab.id
                    ? "bg-teal-600 text-white dark:bg-teal-500 dark:text-slate-950"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <select
            aria-label="Filter games by team"
            value={team}
            onChange={(e) => setTeam(e.target.value)}
            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
          >
            <option value="">All Teams</option>
            {(meta?.teams ?? []).map((t) => (
              <option key={t.abbr} value={t.abbr}>
                {t.abbr} — {t.nickname}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && <div className="text-sm text-rose-500">Error loading games: {error}</div>}

      {loading ? (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-10 text-center text-xs text-[var(--text-muted)]">
          Loading game slate and win probabilities...
        </div>
      ) : dates.length === 0 ? (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-10 text-center text-xs text-[var(--text-muted)]">
          No games found for this filter.
        </div>
      ) : (
        <div className="space-y-6">
          {dates.map((dt) => (
            <section key={dt} className="space-y-3">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)] num">
                {formatGameDate(dt)} · {grouped[dt].length} {grouped[dt].length === 1 ? "Game" : "Games"}
              </h2>

              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5">
                {grouped[dt].map((g) => {
                  const awayPct = Math.round(g.away_win_prob * 100);
                  const homePct = 100 - awayPct;
                  const favAbbr = g.pred_home_margin >= 0 ? g.home_abbr : g.away_abbr;
                  const favSpread = -Math.abs(g.pred_home_margin);

                  return (
                    <div
                      key={g.game_id}
                      className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 flex flex-col justify-between gap-3"
                    >
                      <div className="flex items-center justify-between text-[11px] text-[var(--text-muted)]">
                        <span className="uppercase tracking-wider font-medium">
                          {g.status === "final" ? "Final" : "Projected"}
                        </span>
                        <span className="num">
                          Line: <strong className="text-[var(--text-primary)]">{favAbbr} {favSpread.toFixed(1)}</strong> · O/U{" "}
                          {g.pred_total.toFixed(1)}
                        </span>
                      </div>

                      {/* Away & Home rows */}
                      <div className="space-y-2">
                        {[
                          {
                            side: "AWAY",
                            abbr: g.away_abbr,
                            name: g.away_name,
                            color: g.away_color,
                            power: g.away_power,
                            score: g.away_score,
                            b2b: g.away_b2b,
                            prob: g.away_win_prob,
                            won: g.status === "final" && (g.away_score ?? 0) > (g.home_score ?? 0),
                          },
                          {
                            side: "HOME",
                            abbr: g.home_abbr,
                            name: g.home_name,
                            color: g.home_color,
                            power: g.home_power,
                            score: g.home_score,
                            b2b: g.home_b2b,
                            prob: g.home_win_prob,
                            won: g.status === "final" && (g.home_score ?? 0) > (g.away_score ?? 0),
                          },
                        ].map((row) => (
                          <div key={row.side} className="flex items-center justify-between gap-2">
                            <div className="flex items-center gap-2 min-w-0">
                              <span
                                className="h-3 w-1.5 rounded-full shrink-0"
                                style={{ backgroundColor: row.color }}
                              />
                              <span className="text-xs font-bold w-8">{row.abbr}</span>
                              <span className="text-xs text-[var(--text-secondary)] truncate">
                                {row.name}
                              </span>
                              {row.b2b && (
                                <span className="px-1.5 py-0.5 rounded text-[10px] font-medium bg-amber-500/15 text-amber-600 dark:text-amber-400">
                                  B2B
                                </span>
                              )}
                            </div>
                            <div className="flex items-center gap-2.5 shrink-0">
                              <span className="num text-[11px] text-[var(--text-muted)]">
                                {fmtSigned(row.power)}
                              </span>
                              {row.score !== null ? (
                                <span
                                  className={`num text-sm font-bold w-8 text-right ${
                                    row.won ? "text-[var(--text-primary)]" : "text-[var(--text-muted)]"
                                  }`}
                                >
                                  {row.score}
                                </span>
                              ) : (
                                <span className="num text-xs font-semibold w-10 text-right">
                                  {fmtPct(row.prob, 0)}
                                </span>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>

                      {/* Win Prob Bar */}
                      <div className="space-y-1">
                        <div className="flex justify-between text-[11px] num text-[var(--text-secondary)]">
                          <span>
                            {g.away_abbr} {awayPct}%
                          </span>
                          <span>
                            {g.home_abbr} {homePct}%
                          </span>
                        </div>
                        <div className="h-2 w-full rounded-full overflow-hidden flex bg-[var(--bg-subtle)]">
                          <div
                            style={{ width: `${awayPct}%`, backgroundColor: g.away_color }}
                            className="h-full opacity-85"
                          />
                          <div
                            style={{ width: `${homePct}%`, backgroundColor: g.home_color }}
                            className="h-full opacity-85"
                          />
                        </div>
                      </div>

                      <div className="pt-1 border-t border-[var(--border-subtle)] flex items-center justify-between text-[11px]">
                        <span className="text-[var(--text-muted)] num">ID {g.game_id}</span>
                        <Link
                          href={`/games/${g.game_id}`}
                          className="inline-flex items-center gap-1 font-medium text-teal-600 dark:text-teal-400 hover:underline"
                        >
                          {g.has_pbp ? (
                            <>
                              <Activity className="w-3 h-3" /> PBP & Win Curve
                            </>
                          ) : (
                            <>Matchup Detail</>
                          )}
                          <ChevronRight className="w-3 h-3" />
                        </Link>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
