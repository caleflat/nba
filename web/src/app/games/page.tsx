"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, ChevronRight, Target } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { api, fmtPct, formatGameDate } from "@/lib/api";
import type { GamePrediction } from "@/lib/types";

export default function GamesPage() {
  const { season, meta, scoreboard, scoreFlash } = useAppContext();
  const defaultStatus: "all" | "final" =
    season === (meta?.current_season ?? "2026-27") ? "all" : "final";
  const [status, setStatus] = useState<"scheduled" | "final" | "all">(defaultStatus);
  const [team, setTeam] = useState("");
  const initialCached = api.peekGames({
    season,
    status,
    team: team || undefined,
    limit: 80,
  });
  const [games, setGames] = useState<GamePrediction[]>(() => initialCached?.games ?? []);
  const [loading, setLoading] = useState(() => !initialCached);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setStatus(season === (meta?.current_season ?? "2026-27") ? "all" : "final");
  }, [season, meta?.current_season]);

  useEffect(() => {
    let cancelled = false;
    const params = {
      season,
      status,
      team: team || undefined,
      limit: 80,
    };
    const cached = api.peekGames(params);
    if (cached) {
      setGames(cached.games);
      setLoading(false);
    } else if (games.length === 0) {
      setLoading(true);
    }
    setError(null);
    api
      .getGames(params)
      .then((res) => {
        if (!cancelled) setGames(res.games);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    // Auto-refresh Scores page every 30s when viewing the current season
    const timer =
      season === (meta?.current_season ?? "2026-27")
        ? window.setInterval(() => {
            api
              .getGames(params, true)
              .then((res) => {
                if (!cancelled) setGames(res.games);
              })
              .catch(() => {});
          }, 30_000)
        : null;

    return () => {
      cancelled = true;
      if (timer !== null) window.clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [season, status, team]);

  // Merge live WebSocket scoreboard updates straight into tonight's games on /games
  const liveGames = React.useMemo(() => {
    if (!scoreboard || scoreboard.games.length === 0) return games;
    const byId = new Map(scoreboard.games.map((g) => [g.game_id, g]));
    const byMatchup = new Map(
      scoreboard.games.map((g) => [`${scoreboard.game_date}:${g.away_abbr}@${g.home_abbr}`, g])
    );
    return games.map((g) => {
      const live =
        byId.get(g.game_id) || byMatchup.get(`${g.game_date}:${g.away_abbr}@${g.home_abbr}`);
      if (!live) return g;
      return {
        ...g,
        status: live.status,
        status_text: live.status_text,
        home_score: live.home_score ?? g.home_score,
        away_score: live.away_score ?? g.away_score,
        home_record: live.home_record || g.home_record,
        away_record: live.away_record || g.away_record,
      };
    });
  }, [games, scoreboard]);

  const grouped = liveGames.reduce<Record<string, GamePrediction[]>>((acc, g) => {
    (acc[g.game_date] ||= []).push(g);
    return acc;
  }, {});
  const dates = Object.keys(grouped);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold tracking-tight">
            {season} NBA Scores &amp; Schedule
          </h1>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            Final box scores, upcoming matchups, win probabilities, and interactive game shot charts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5">
            {(
              [
                { id: "all", label: "Around Today" },
                { id: "final", label: "Finals" },
                { id: "scheduled", label: "Upcoming" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setStatus(tab.id)}
                className={`px-3 py-1 rounded text-xs font-semibold transition-colors cursor-pointer ${
                  status === tab.id
                    ? "bg-red-600 text-white"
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
          Loading NBA scoreboard...
        </div>
      ) : dates.length === 0 ? (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-10 text-center text-xs text-[var(--text-muted)]">
          No games found for this filter.
        </div>
      ) : (
        <div className="space-y-6">
          {dates.map((dt) => (
            <section key={dt} className="space-y-3">
              <h2 className="text-xs font-extrabold uppercase tracking-wider text-[var(--text-muted)] num">
                {formatGameDate(dt)} · {grouped[dt].length}{" "}
                {grouped[dt].length === 1 ? "Game" : "Games"}
              </h2>

              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5">
                {grouped[dt].map((g) => {
                  const awayPct = Math.round(g.away_win_prob * 100);
                  const homePct = 100 - awayPct;

                  return (
                    <div
                      key={g.game_id}
                      className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 flex flex-col justify-between gap-3 hover:border-red-500/40 transition-colors"
                    >
                      <div className="flex items-center justify-between text-[11px] text-[var(--text-muted)]">
                        <span
                          className={`uppercase tracking-wider font-bold ${
                            g.status === "live" ? "text-red-600 dark:text-red-400" : ""
                          }`}
                        >
                          {g.status === "live" ? (
                            <span className="inline-flex items-center gap-1.5">
                              <span className="h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse" />
                              {g.status_text || "LIVE"}
                            </span>
                          ) : (
                            g.status_text || (g.status === "final" ? "Final" : "Scheduled")
                          )}
                        </span>
                        <span className="num">
                          O/U {g.pred_total.toFixed(1)}
                        </span>
                      </div>

                      <div className="space-y-2">
                        {[
                          {
                            side: "AWAY",
                            abbr: g.away_abbr,
                            name: g.away_name,
                            color: g.away_color,
                            record: g.away_record,
                            score: g.away_score,
                            b2b: g.away_b2b,
                            prob: g.away_win_prob,
                            won:
                              g.status === "final" &&
                              (g.away_score ?? 0) > (g.home_score ?? 0),
                          },
                          {
                            side: "HOME",
                            abbr: g.home_abbr,
                            name: g.home_name,
                            color: g.home_color,
                            record: g.home_record,
                            score: g.home_score,
                            b2b: g.home_b2b,
                            prob: g.home_win_prob,
                            won:
                              g.status === "final" &&
                              (g.home_score ?? 0) > (g.away_score ?? 0),
                          },
                        ].map((row) => (
                          <div
                            key={row.side}
                            className="flex items-center justify-between gap-2"
                          >
                            <div className="flex items-center gap-2 min-w-0">
                              <span
                                className="h-4 w-1.5 rounded-full shrink-0"
                                style={{ backgroundColor: row.color }}
                              />
                              <Link
                                href={`/teams/${row.abbr}`}
                                className="text-xs font-extrabold w-8 hover:text-red-600 dark:hover:text-red-400"
                              >
                                {row.abbr}
                              </Link>
                              <Link
                                href={`/teams/${row.abbr}`}
                                className="text-xs text-[var(--text-secondary)] truncate hover:underline"
                              >
                                {row.name}
                              </Link>
                              <span className="num text-[10px] text-[var(--text-muted)] shrink-0">
                                ({row.record})
                              </span>
                              {row.b2b && (
                                <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-amber-500/15 text-amber-600 dark:text-amber-400">
                                  B2B
                                </span>
                              )}
                            </div>
                            <div className="shrink-0">
                              {row.score !== null ? (
                                <span
                                  className={`num text-base font-extrabold px-1 rounded transition-colors duration-500 ${
                                    (row.side === "AWAY" && scoreFlash[g.game_id]?.away) ||
                                    (row.side === "HOME" && scoreFlash[g.game_id]?.home)
                                      ? "bg-emerald-500/25 text-emerald-600 dark:text-emerald-300"
                                      : row.won
                                        ? "text-[var(--text-primary)]"
                                        : "text-[var(--text-muted)]"
                                  }`}
                                >
                                  {row.score}
                                </span>
                              ) : (
                                <span className="num text-xs font-semibold text-[var(--text-secondary)]">
                                  {fmtPct(row.prob, 0)}
                                </span>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>

                      {g.status !== "final" && (
                        <div className="space-y-1">
                          <div className="flex justify-between text-[10px] num font-semibold text-[var(--text-muted)]">
                            <span>
                              {g.away_abbr} {awayPct}%
                            </span>
                            <span>
                              {g.home_abbr} {homePct}%
                            </span>
                          </div>
                          <div className="h-1.5 w-full rounded-full overflow-hidden flex bg-[var(--bg-subtle)]">
                            <div
                              style={{
                                width: `${awayPct}%`,
                                backgroundColor: g.away_color,
                              }}
                              className="h-full"
                            />
                            <div
                              style={{
                                width: `${homePct}%`,
                                backgroundColor: g.home_color,
                              }}
                              className="h-full"
                            />
                          </div>
                        </div>
                      )}

                      <div className="pt-2 border-t border-[var(--border-subtle)] flex items-center justify-between text-[11px]">
                        <div className="flex items-center gap-2 text-[var(--text-muted)]">
                          {g.has_shots && (
                            <span className="inline-flex items-center gap-1">
                              <Target className="w-3 h-3" /> Shots
                            </span>
                          )}
                          {g.has_pbp && (
                            <span className="inline-flex items-center gap-1">
                              <Activity className="w-3 h-3" /> PBP
                            </span>
                          )}
                        </div>
                        <Link
                          href={`/games/${g.game_id}`}
                          className="inline-flex items-center gap-1 font-bold text-red-600 dark:text-red-400 hover:underline"
                        >
                          {g.status === "live"
                            ? "Live Box Score & PBP"
                            : g.status === "final"
                              ? "Box Score & Game Center"
                              : "Matchup Preview"}
                          <ChevronRight className="w-3.5 h-3.5" />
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
