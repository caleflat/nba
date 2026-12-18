"use client";

import React, { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { ShotChartSVG } from "@/components/ShotChartSVG";
import { TeamLogo } from "@/components/TeamLogo";
import { api, fmtPct, fmtSigned, formatGameDate } from "@/lib/api";
import type { ShotChartResponse, TeamDetailResponse } from "@/lib/types";

export default function TeamHubPage({
  params,
}: {
  params: Promise<{ abbr: string }>;
}) {
  const { abbr } = use(params);
  const { season } = useAppContext();
  const initialCached = api.peekTeamDetail(abbr, { season });
  const [data, setData] = useState<TeamDetailResponse | null>(() => initialCached);
  const [shots, setShots] = useState<ShotChartResponse | null>(() =>
    api.peekShots({ season, team: abbr.toUpperCase(), limit: 2500 })
  );
  const [tab, setTab] = useState<"roster" | "schedule" | "shots" | "lineups">("roster");
  const [loading, setLoading] = useState(() => !initialCached);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const cached = api.peekTeamDetail(abbr, { season });
    if (cached) {
      setData(cached);
      setLoading(false);
    } else {
      setLoading(true);
    }
    setError(null);
    api
      .getTeamDetail(abbr, { season })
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
  }, [abbr, season]);

  useEffect(() => {
    if (tab !== "shots") return;
    let cancelled = false;
    api
      .getShots({ season, team: abbr.toUpperCase(), limit: 2500 })
      .then((res) => {
        if (!cancelled) setShots(res);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [tab, abbr, season]);

  if (loading) {
    return (
      <div className="p-10 text-center text-xs text-[var(--text-muted)]">
        Loading {abbr.toUpperCase()} team hub...
      </div>
    );
  }
  if (error || !data) {
    return (
      <div className="space-y-3">
        <Link href="/standings" className="inline-flex items-center gap-1 text-xs text-red-600 dark:text-red-400">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Standings
        </Link>
        <div className="text-sm text-rose-500">Could not load team: {error}</div>
      </div>
    );
  }

  const s = data.standing;

  return (
    <div className="space-y-5">
      <Link
        href="/standings"
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
      >
        <ArrowLeft className="w-3.5 h-3.5" /> Conference Standings
      </Link>

      {/* Team Hero Header */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
        <div className="h-2.5 w-full" style={{ backgroundColor: s.primary_color }} />
        <div className="p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <div className="flex items-center gap-4">
            <TeamLogo abbr={s.abbr} name={s.name} color={s.primary_color} size={64} />
            <div>
              <div className="text-xs font-bold uppercase tracking-wider text-[var(--text-muted)]">
                #{s.seed} in {s.conference}ern Conference · {s.division} Division · {season}
              </div>
              <h1 className="text-2xl sm:text-3xl font-black tracking-tight mt-0.5">
                {s.name}
              </h1>
              <div className="flex flex-wrap items-center gap-3 text-xs text-[var(--text-secondary)] mt-1.5 num">
                <strong className="text-[var(--text-primary)] text-sm">
                  {s.wins}-{s.losses}
                </strong>
                <span>Home {s.home_record}</span>
                <span>Away {s.away_record}</span>
                <span>L10 {s.last_10}</span>
                <span>Streak {s.streak}</span>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-3 sm:grid-cols-6 gap-2.5">
            {[
              { label: "PPG", value: s.ppg.toFixed(1) },
              { label: "OPPG", value: s.oppg.toFixed(1) },
              { label: "DIFF", value: fmtSigned(s.diff) },
              { label: "ORtg", value: s.off_rtg.toFixed(1) },
              { label: "DRtg", value: s.def_rtg.toFixed(1) },
              { label: "Net", value: fmtSigned(s.net_rtg) },
            ].map((k) => (
              <div
                key={k.label}
                className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-center min-w-[74px]"
              >
                <div className="text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                  {k.label}
                </div>
                <div className="num text-base font-extrabold mt-0.5">{k.value}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5">
        {(
          [
            { id: "roster", label: "Roster & Stats" },
            { id: "schedule", label: "Schedule & Results" },
            { id: "shots", label: "Team Shot Chart" },
            { id: "lineups", label: "Top Lineups" },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`px-3.5 py-1.5 rounded text-xs font-semibold transition-colors cursor-pointer ${
              tab === t.id
                ? "bg-red-600 text-white"
                : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "roster" && (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/70 text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                  <th className="px-3 py-2.5">Player</th>
                  <th className="px-2 py-2.5">POS</th>
                  <th className="px-2 py-2.5">HT / WT</th>
                  <th className="px-2 py-2.5 text-right">AGE</th>
                  <th className="px-2 py-2.5 text-right">GP</th>
                  <th className="px-2 py-2.5 text-right">MIN</th>
                  <th className="px-2 py-2.5 text-right">PTS</th>
                  <th className="px-2 py-2.5 text-right">REB</th>
                  <th className="px-2 py-2.5 text-right">AST</th>
                  <th className="px-2 py-2.5 text-right">STL</th>
                  <th className="px-2 py-2.5 text-right">BLK</th>
                  <th className="px-2 py-2.5 text-right">FG%</th>
                  <th className="px-2 py-2.5 text-right">3P%</th>
                  <th className="px-3 py-2.5 text-right">TS%</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {data.roster.map((p) => (
                  <tr key={p.player_id} className="hover:bg-[var(--bg-subtle)]/50">
                    <td className="px-3 py-2 font-semibold whitespace-nowrap">
                      <Link
                        href={`/players/${p.player_id}`}
                        className="hover:text-red-600 dark:hover:text-red-400"
                      >
                        {p.full_name}
                      </Link>
                    </td>
                    <td className="px-2 py-2 text-[var(--text-secondary)]">{p.position}</td>
                    <td className="px-2 py-2 num text-[var(--text-muted)] whitespace-nowrap">
                      {p.height ? `${p.height}${p.weight ? ` · ${p.weight}` : ""}` : "—"}
                    </td>
                    <td className="px-2 py-2 text-right num text-[var(--text-muted)]">
                      {p.age ? Math.floor(p.age) : "—"}
                    </td>
                    <td className="px-2 py-2 text-right num">{p.gp}</td>
                    <td className="px-2 py-2 text-right num">{p.mpg.toFixed(1)}</td>
                    <td className="px-2 py-2 text-right num font-extrabold">{p.ppg.toFixed(1)}</td>
                    <td className="px-2 py-2 text-right num">{p.rpg.toFixed(1)}</td>
                    <td className="px-2 py-2 text-right num">{p.apg.toFixed(1)}</td>
                    <td className="px-2 py-2 text-right num">{p.spg.toFixed(1)}</td>
                    <td className="px-2 py-2 text-right num">{p.bpg.toFixed(1)}</td>
                    <td className="px-2 py-2 text-right num">{fmtPct(p.fg_pct)}</td>
                    <td className="px-2 py-2 text-right num">{fmtPct(p.fg3_pct)}</td>
                    <td className="px-3 py-2 text-right num font-semibold">{fmtPct(p.ts_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "schedule" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {[
            { title: "Recent Results", games: data.recent_games },
            { title: "Upcoming Schedule", games: data.upcoming_games },
          ].map((sec) => (
            <div
              key={sec.title}
              className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden"
            >
              <div className="px-4 py-3 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 text-xs font-extrabold">
                {sec.title}
              </div>
              <div className="divide-y divide-[var(--border-subtle)] text-xs">
                {sec.games.length === 0 ? (
                  <div className="p-6 text-center text-[var(--text-muted)]">No games.</div>
                ) : (
                  sec.games.map((g) => {
                    const isHome = g.home_abbr === s.abbr;
                    const oppAbbr = isHome ? g.away_abbr : g.home_abbr;
                    const oppName = isHome ? g.away_name : g.home_name;
                    const myScore = isHome ? g.home_score : g.away_score;
                    const oppScore = isHome ? g.away_score : g.home_score;
                    const won =
                      g.status === "final" &&
                      myScore !== null &&
                      oppScore !== null &&
                      myScore > oppScore;

                    return (
                      <Link
                        key={g.game_id}
                        href={`/games/${g.game_id}`}
                        className="px-4 py-2.5 flex items-center justify-between gap-3 hover:bg-[var(--bg-subtle)]/50"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <span className="num text-[11px] text-[var(--text-muted)] w-24 shrink-0">
                            {formatGameDate(g.game_date).replace(`, ${g.game_date.slice(0, 4)}`, "")}
                          </span>
                          <span className="font-semibold truncate">
                            {isHome ? "vs" : "@"} {oppName} ({oppAbbr})
                          </span>
                        </div>
                        {g.status === "final" && myScore !== null && oppScore !== null ? (
                          <span
                            className={`num font-extrabold shrink-0 ${
                              won
                                ? "text-emerald-600 dark:text-emerald-400"
                                : "text-rose-600 dark:text-rose-400"
                            }`}
                          >
                            {won ? "W" : "L"} {myScore}-{oppScore}
                          </span>
                        ) : (
                          <span className="num text-[11px] font-semibold text-[var(--text-secondary)] shrink-0">
                            Win Prob {fmtPct(isHome ? g.home_win_prob : g.away_win_prob, 0)}
                          </span>
                        )}
                      </Link>
                    );
                  })
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "shots" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-7 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            {shots ? (
              <ShotChartSVG shots={shots.shots} zones={shots.zones} mode="hexbin" />
            ) : (
              <div className="h-72 flex items-center justify-center text-xs text-[var(--text-muted)]">
                Loading team shot chart...
              </div>
            )}
          </div>
          <div className="lg:col-span-5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden self-start">
            <div className="px-4 py-2.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 text-xs font-extrabold">
              Zone Efficiency vs. League Average
            </div>
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                  <th className="px-3 py-2">Zone</th>
                  <th className="px-2 py-2 text-right">Freq</th>
                  <th className="px-2 py-2 text-right">FG%</th>
                  <th className="px-3 py-2 text-right">vs Lg</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {(shots?.zones ?? []).map((z) => (
                  <tr key={z.zone}>
                    <td className="px-3 py-2 font-medium">{z.zone}</td>
                    <td className="px-2 py-2 text-right num">{fmtPct(z.freq, 0)}</td>
                    <td className="px-2 py-2 text-right num font-bold">{fmtPct(z.fg_pct)}</td>
                    <td className="px-3 py-2 text-right num font-semibold">
                      <span
                        className={
                          z.diff_vs_league > 0.015
                            ? "text-emerald-600 dark:text-emerald-400"
                            : z.diff_vs_league < -0.015
                              ? "text-rose-600 dark:text-rose-400"
                              : "text-[var(--text-muted)]"
                        }
                      >
                        {z.diff_vs_league >= 0 ? "+" : ""}
                        {(z.diff_vs_league * 100).toFixed(1)}%
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "lineups" && (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/70 text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                  <th className="px-3 py-2.5">5-Man Unit</th>
                  <th className="px-2 py-2.5 text-right">MIN</th>
                  <th className="px-2 py-2.5 text-right">POSS</th>
                  <th className="px-2 py-2.5 text-right">ORtg</th>
                  <th className="px-2 py-2.5 text-right">DRtg</th>
                  <th className="px-3 py-2.5 text-right">Net</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {data.top_lineups.map((l) => (
                  <tr key={l.lineup_id} className="hover:bg-[var(--bg-subtle)]/50">
                    <td className="px-3 py-2.5 font-medium">{l.player_names}</td>
                    <td className="px-2 py-2.5 text-right num">{l.minutes.toFixed(0)}</td>
                    <td className="px-2 py-2.5 text-right num">{Math.round(l.possessions)}</td>
                    <td className="px-2 py-2.5 text-right num">{l.off_rating.toFixed(1)}</td>
                    <td className="px-2 py-2.5 text-right num">{l.def_rating.toFixed(1)}</td>
                    <td
                      className={`px-3 py-2.5 text-right num font-extrabold ${
                        l.net_rating > 0
                          ? "text-emerald-600 dark:text-emerald-400"
                          : "text-rose-600 dark:text-rose-400"
                      }`}
                    >
                      {fmtSigned(l.net_rating)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
