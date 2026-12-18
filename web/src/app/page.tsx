"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BarChart3,
  Calendar,
  Layers,
  Target,
  Trophy,
} from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { api, fmtSigned, fmtWinPct } from "@/lib/api";
import type {
  LeadersResponse,
  StandingsResponse,
  StandingRow,
} from "@/lib/types";

export default function HomeHubPage() {
  const { season, scoreboard, wsStatus, scoreFlash } = useAppContext();
  const [standings, setStandings] = useState<StandingsResponse | null>(() =>
    api.peekStandings({ season })
  );
  const [leaders, setLeaders] = useState<LeadersResponse | null>(() =>
    api.peekLeaders({ season })
  );
  const [standingsConf, setStandingsConf] = useState<"East" | "West">("East");
  const [loading, setLoading] = useState(
    () => !(api.peekStandings({ season }) && api.peekLeaders({ season }))
  );

  useEffect(() => {
    let cancelled = false;
    const cachedSt = api.peekStandings({ season });
    const cachedLd = api.peekLeaders({ season });
    if (cachedSt) setStandings(cachedSt);
    if (cachedLd) setLeaders(cachedLd);
    setLoading(!(cachedSt && cachedLd));

    Promise.all([api.getStandings({ season }), api.getLeaders({ season })])
      .then(([st, ld]) => {
        if (!cancelled) {
          setStandings(st);
          setLeaders(ld);
        }
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [season]);

  const featuredGames = scoreboard?.games?.slice(0, 6) ?? [];
  const confRows: StandingRow[] =
    standingsConf === "East" ? standings?.east ?? [] : standings?.west ?? [];

  return (
    <div className="space-y-6">
      {/* Main Grid: Left (Scoreboard + Leaders) | Right (Standings + Quick Explore) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Left 8 columns */}
        <div className="xl:col-span-8 space-y-6">
          {/* Today's / Active Slate */}
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Calendar className="w-4 h-4 text-red-600 dark:text-red-400" />
                <h1 className="text-base font-extrabold tracking-tight">
                  {scoreboard?.source?.startsWith("live_")
                    ? "Today's NBA Scoreboard"
                    : "Featured NBA Slate"}
                </h1>
                {scoreboard?.game_date && (
                  <span className="text-xs text-[var(--text-muted)] num">
                    {scoreboard.game_date}
                  </span>
                )}
                {wsStatus === "connected" && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/12 text-emerald-600 dark:text-emerald-400">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                    Live Stream
                  </span>
                )}
              </div>
              <Link
                href="/games"
                className="inline-flex items-center gap-1 text-xs font-semibold text-red-600 dark:text-red-400 hover:underline"
              >
                Full Schedule <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>

            {featuredGames.length === 0 ? (
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-xs text-[var(--text-muted)] text-center">
                Loading today&apos;s NBA games...
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {featuredGames.map((g) => {
                  const awayWon =
                    g.status === "final" && (g.away_score ?? 0) > (g.home_score ?? 0);
                  const homeWon =
                    g.status === "final" && (g.home_score ?? 0) > (g.away_score ?? 0);
                  return (
                    <Link
                      key={g.game_id}
                      href={`/games/${g.game_id}`}
                      className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5 hover:border-red-500/50 transition-all shadow-2xs flex flex-col justify-between gap-2.5 group"
                    >
                      <div className="flex items-center justify-between text-[11px]">
                        <span
                          className={`font-bold uppercase tracking-wide ${
                            g.status === "live"
                              ? "text-red-600 dark:text-red-400"
                              : "text-[var(--text-muted)]"
                          }`}
                        >
                          {g.status === "live" ? (
                            <span className="inline-flex items-center gap-1.5">
                              <span className="h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse" />
                              {g.status_text}
                            </span>
                          ) : (
                            g.status_text
                          )}
                        </span>
                        <span className="text-[10px] font-semibold text-[var(--text-muted)] group-hover:text-red-600 dark:group-hover:text-red-400">
                          Game Center →
                        </span>
                      </div>

                      <div className="space-y-1.5">
                        {[
                          {
                            abbr: g.away_abbr,
                            name: g.away_name,
                            color: g.away_color,
                            record: g.away_record,
                            score: g.away_score,
                            dim: homeWon,
                          },
                          {
                            abbr: g.home_abbr,
                            name: g.home_name,
                            color: g.home_color,
                            record: g.home_record,
                            score: g.home_score,
                            dim: awayWon,
                          },
                        ].map((row) => (
                          <div
                            key={row.abbr}
                            className={`flex items-center justify-between gap-2 ${
                              row.dim ? "opacity-55" : ""
                            }`}
                          >
                            <div className="flex items-center gap-2 min-w-0">
                              <span
                                className="h-4 w-1.5 rounded-full shrink-0"
                                style={{ backgroundColor: row.color }}
                              />
                              <span className="text-xs font-extrabold w-8 shrink-0">
                                {row.abbr}
                              </span>
                              <span className="text-[11px] text-[var(--text-muted)] num truncate">
                                {row.record}
                              </span>
                            </div>
                            <span
                              className={`num text-sm font-extrabold px-1 rounded transition-colors duration-500 ${
                                (row.abbr === g.away_abbr && scoreFlash[g.game_id]?.away) ||
                                (row.abbr === g.home_abbr && scoreFlash[g.game_id]?.home)
                                  ? "bg-emerald-500/25 text-emerald-600 dark:text-emerald-300"
                                  : ""
                              }`}
                            >
                              {row.score !== null ? row.score : "—"}
                            </span>
                          </div>
                        ))}
                      </div>

                      {(g.away_leader || g.home_leader) && (
                        <div className="pt-2 border-t border-[var(--border-subtle)] text-[10px] text-[var(--text-secondary)] truncate">
                          {g.home_leader
                            ? `${g.home_leader.name}: ${g.home_leader.points}p ${g.home_leader.rebounds}r ${g.home_leader.assists}a`
                            : g.away_leader
                              ? `${g.away_leader.name}: ${g.away_leader.points}p ${g.away_leader.rebounds}r ${g.away_leader.assists}a`
                              : null}
                        </div>
                      )}
                    </Link>
                  );
                })}
              </div>
            )}
          </section>

          {/* Objective NBA League Leaders */}
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <BarChart3 className="w-4 h-4 text-red-600 dark:text-red-400" />
                <h2 className="text-base font-extrabold tracking-tight">
                  {season} NBA League Leaders
                </h2>
                {leaders && (
                  <span className="text-[11px] text-[var(--text-muted)] num">
                    Min {leaders.min_gp} GP
                  </span>
                )}
              </div>
              <Link
                href="/stats"
                className="inline-flex items-center gap-1 text-xs font-semibold text-red-600 dark:text-red-400 hover:underline"
              >
                All Player Stats <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            </div>

            {loading || !leaders ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                {Array.from({ length: 6 }).map((_, i) => (
                  <div
                    key={i}
                    className="h-52 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] animate-pulse"
                  />
                ))}
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                {leaders.categories.slice(0, 6).map((cat) => (
                  <div
                    key={cat.key}
                    className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden"
                  >
                    <div className="px-4 py-2.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 flex items-center justify-between">
                      <span className="text-xs font-extrabold uppercase tracking-wider">
                        {cat.label}
                      </span>
                      <Link
                        href={`/stats?sort=${cat.key}`}
                        className="text-[11px] font-semibold text-[var(--text-secondary)] hover:text-red-600 dark:hover:text-red-400"
                      >
                        Full List →
                      </Link>
                    </div>

                    <div className="divide-y divide-[var(--border-subtle)]">
                      {cat.leaders.map((p) => (
                        <Link
                          key={p.player_id}
                          href={`/players/${p.player_id}`}
                          className="px-4 py-2 flex items-center justify-between gap-2 hover:bg-[var(--bg-subtle)]/50 transition-colors"
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <span
                              className={`num text-xs font-bold w-4 shrink-0 ${
                                p.rank === 1
                                  ? "text-red-600 dark:text-red-400"
                                  : "text-[var(--text-muted)]"
                              }`}
                            >
                              {p.rank}
                            </span>
                            <span
                              className="h-3.5 w-1 rounded-full shrink-0"
                              style={{ backgroundColor: p.team_color }}
                            />
                            <div className="min-w-0">
                              <div className="text-xs font-semibold truncate">
                                {p.full_name}
                              </div>
                              <div className="text-[10px] text-[var(--text-muted)]">
                                {p.team_abbr} · {p.position} · {p.secondary}
                              </div>
                            </div>
                          </div>
                          <div className="num text-sm font-extrabold shrink-0">
                            {p.display_value}
                          </div>
                        </Link>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* Right 4 columns: Standings Widget + Quick Analytics Tools */}
        <aside className="xl:col-span-4 space-y-5">
          {/* Conference Standings Widget */}
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
            <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Trophy className="w-4 h-4 text-red-600 dark:text-red-400" />
                <h2 className="text-sm font-extrabold tracking-tight">
                  {season} Standings
                </h2>
              </div>
              <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5 text-[11px]">
                {(["East", "West"] as const).map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setStandingsConf(c)}
                    className={`px-2.5 py-0.5 rounded font-semibold cursor-pointer transition-colors ${
                      standingsConf === c
                        ? "bg-red-600 text-white"
                        : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {c}
                  </button>
                ))}
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                    <th className="px-3 py-2">#</th>
                    <th className="px-2 py-2">Team</th>
                    <th className="px-2 py-2 text-right">W-L</th>
                    <th className="px-2 py-2 text-right">GB</th>
                    <th className="px-2 py-2 text-right">DIFF</th>
                    <th className="px-3 py-2 text-right">STRK</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {confRows.slice(0, 10).map((t) => (
                    <tr
                      key={t.team_id}
                      className={`hover:bg-[var(--bg-subtle)]/50 transition-colors ${
                        t.seed === 6
                          ? "border-b-2 border-b-emerald-500/40"
                          : t.seed === 10
                            ? "border-b-2 border-b-amber-500/40"
                            : ""
                      }`}
                    >
                      <td className="px-3 py-2 num text-[11px] font-semibold text-[var(--text-muted)]">
                        {t.seed}
                      </td>
                      <td className="px-2 py-2">
                        <Link
                          href={`/teams/${t.abbr}`}
                          className="flex items-center gap-2 font-semibold hover:text-red-600 dark:hover:text-red-400"
                        >
                          <span
                            className="h-2.5 w-2.5 rounded-full shrink-0"
                            style={{ backgroundColor: t.primary_color }}
                          />
                          <span className="truncate">{t.nickname}</span>
                        </Link>
                      </td>
                      <td className="px-2 py-2 text-right num font-semibold">
                        {t.wins}-{t.losses}
                      </td>
                      <td className="px-2 py-2 text-right num text-[var(--text-muted)]">
                        {t.gb}
                      </td>
                      <td
                        className={`px-2 py-2 text-right num font-semibold ${
                          t.diff > 0
                            ? "text-emerald-600 dark:text-emerald-400"
                            : t.diff < 0
                              ? "text-rose-600 dark:text-rose-400"
                              : "text-[var(--text-muted)]"
                        }`}
                      >
                        {fmtSigned(t.diff)}
                      </td>
                      <td className="px-3 py-2 text-right num text-[11px] text-[var(--text-secondary)]">
                        {t.streak}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="px-4 py-2.5 border-t border-[var(--border-subtle)] flex items-center justify-between text-[11px]">
              <span className="text-[var(--text-muted)]">
                Top 6 Playoffs · 7–10 Play-In
              </span>
              <Link
                href="/standings"
                className="font-semibold text-red-600 dark:text-red-400 hover:underline"
              >
                Full Standings →
              </Link>
            </div>
          </div>

          {/* Efficiency & Spatial Tools */}
          <div className="grid grid-cols-1 gap-3">
            <Link
              href="/shots"
              className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 hover:border-red-500/50 transition-colors flex items-start gap-3 group"
            >
              <span className="h-9 w-9 rounded-lg bg-red-500/10 text-red-600 dark:text-red-400 flex items-center justify-center shrink-0">
                <Target className="w-4 h-4" />
              </span>
              <div className="min-w-0">
                <div className="text-xs font-extrabold group-hover:text-red-600 dark:group-hover:text-red-400">
                  Interactive Shot Charts
                </div>
                <p className="text-[11px] text-[var(--text-secondary)] mt-0.5">
                  Explore 944,000+ official NBA shot locations with hexbin efficiency &amp; zone breakdowns across 5 seasons.
                </p>
              </div>
            </Link>

            <Link
              href="/lineups"
              className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 hover:border-red-500/50 transition-colors flex items-start gap-3 group"
            >
              <span className="h-9 w-9 rounded-lg bg-red-500/10 text-red-600 dark:text-red-400 flex items-center justify-center shrink-0">
                <Layers className="w-4 h-4" />
              </span>
              <div className="min-w-0">
                <div className="text-xs font-extrabold group-hover:text-red-600 dark:group-hover:text-red-400">
                  5-Man Lineup Combinations
                </div>
                <p className="text-[11px] text-[var(--text-secondary)] mt-0.5">
                  Compare 2, 3, and 5-player units by Net Rating, Offensive/Defensive Efficiency, and possessions.
                </p>
              </div>
            </Link>
          </div>
        </aside>
      </div>
    </div>
  );
}
