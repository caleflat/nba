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
    return <div className="py-8 text-xs text-[var(--text-muted)]">Loading team...</div>;
  }
  if (error || !data) {
    return (
      <div className="space-y-2">
        <Link href="/standings" className="inline-flex items-center gap-1 text-xs text-[var(--accent)] hover:underline">
          <ArrowLeft className="w-3.5 h-3.5" /> Standings
        </Link>
        <div className="text-xs text-rose-600">{error}</div>
      </div>
    );
  }

  const s = data.standing;

  return (
    <div className="space-y-4">
      <Link
        href="/standings"
        className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
      >
        <ArrowLeft className="w-3.5 h-3.5" /> Standings
      </Link>

      {/* Compact Classic Team Header */}
      <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <TeamLogo abbr={s.abbr} name={s.name} color={s.primary_color} size={56} />
          <div>
            <h1 className="text-xl sm:text-2xl font-black tracking-tight">
              {season} {s.name}
            </h1>
            <div className="flex flex-wrap items-center gap-2.5 text-xs text-[var(--text-secondary)] mt-1 num">
              <strong className="text-[var(--text-primary)]">{s.wins}-{s.losses}</strong>
              <span>#{s.seed} {s.conference}</span>
              <span>· Home {s.home_record}</span>
              <span>· Away {s.away_record}</span>
              <span>· L10 {s.last_10}</span>
              <span>· Streak {s.streak}</span>
            </div>
          </div>
        </div>

        <table className="border border-[var(--border-subtle)] text-center text-xs border-collapse shrink-0">
          <thead>
            <tr className="bg-[var(--bg-subtle)] border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
              <th className="px-2.5 py-1">PS/G</th>
              <th className="px-2.5 py-1">PA/G</th>
              <th className="px-2.5 py-1">DIFF</th>
              <th className="px-2.5 py-1">ORtg</th>
              <th className="px-2.5 py-1">DRtg</th>
              <th className="px-2.5 py-1">Net</th>
            </tr>
          </thead>
          <tbody className="num font-black text-sm">
            <tr>
              <td className="px-2.5 py-1.5">{s.ppg.toFixed(1)}</td>
              <td className="px-2.5 py-1.5">{s.oppg.toFixed(1)}</td>
              <td className="px-2.5 py-1.5">{fmtSigned(s.diff)}</td>
              <td className="px-2.5 py-1.5">{s.off_rtg.toFixed(1)}</td>
              <td className="px-2.5 py-1.5">{s.def_rtg.toFixed(1)}</td>
              <td className="px-2.5 py-1.5">{fmtSigned(s.net_rtg)}</td>
            </tr>
          </tbody>
        </table>
      </div>

      {/* Underline Tabs */}
      <div className="flex items-center gap-5 border-b border-[var(--border-subtle)]">
        {(
          [
            { id: "roster", label: "Roster & Stats" },
            { id: "schedule", label: "Schedule" },
            { id: "shots", label: "Shot Chart" },
            { id: "lineups", label: "Lineups" },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`pb-2 text-xs font-bold border-b-2 cursor-pointer ${
              tab === t.id
                ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "roster" && (
        <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-x-auto">
          <table className="w-full border-collapse text-left text-[12px]">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                <th className="px-2.5 py-1.5">Player</th>
                <th className="px-1.5 py-1.5">Pos</th>
                <th className="px-1.5 py-1.5">Ht / Wt</th>
                <th className="px-1.5 py-1.5 text-right">Age</th>
                <th className="px-1.5 py-1.5 text-right">G</th>
                <th className="px-1.5 py-1.5 text-right">MP</th>
                <th className="px-1.5 py-1.5 text-right">PTS</th>
                <th className="px-1.5 py-1.5 text-right">TRB</th>
                <th className="px-1.5 py-1.5 text-right">AST</th>
                <th className="px-1.5 py-1.5 text-right">STL</th>
                <th className="px-1.5 py-1.5 text-right">BLK</th>
                <th className="px-1.5 py-1.5 text-right">FG%</th>
                <th className="px-1.5 py-1.5 text-right">3P%</th>
                <th className="px-2.5 py-1.5 text-right">TS%</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
              {data.roster.map((p) => (
                <tr key={p.player_id} className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70">
                  <td className="px-2.5 py-1 whitespace-nowrap">
                    <Link
                      href={`/players/${p.player_id}`}
                      className="font-semibold text-[var(--accent)] hover:underline"
                    >
                      {p.full_name}
                    </Link>
                  </td>
                  <td className="px-1.5 py-1 text-[var(--text-secondary)]">{p.position}</td>
                  <td className="px-1.5 py-1 text-[var(--text-muted)] whitespace-nowrap">
                    {p.height ? `${p.height}${p.weight ? ` · ${p.weight}` : ""}` : "—"}
                  </td>
                  <td className="px-1.5 py-1 text-right text-[var(--text-muted)]">
                    {p.age ? Math.floor(p.age) : "—"}
                  </td>
                  <td className="px-1.5 py-1 text-right">{p.gp}</td>
                  <td className="px-1.5 py-1 text-right">{p.mpg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right font-bold">{p.ppg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right">{p.rpg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right">{p.apg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right">{p.spg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right">{p.bpg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right">{fmtPct(p.fg_pct)}</td>
                  <td className="px-1.5 py-1 text-right">{fmtPct(p.fg3_pct)}</td>
                  <td className="px-2.5 py-1 text-right font-semibold">{fmtPct(p.ts_pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "schedule" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {[
            { title: "Recent Results", games: data.recent_games },
            { title: "Upcoming Schedule", games: data.upcoming_games },
          ].map((sec) => (
            <div key={sec.title} className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
              <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[11px] font-bold uppercase tracking-wider">
                {sec.title}
              </div>
              <table className="w-full border-collapse text-[12px]">
                <tbody className="divide-y divide-[var(--border-subtle)]/60">
                  {sec.games.length === 0 ? (
                    <tr>
                      <td className="p-4 text-[var(--text-muted)]">No games.</td>
                    </tr>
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
                        <tr key={g.game_id} className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70">
                          <td className="px-2.5 py-1.5 num text-[11px] text-[var(--text-muted)] whitespace-nowrap">
                            {formatGameDate(g.game_date).replace(`, ${g.game_date.slice(0, 4)}`, "")}
                          </td>
                          <td className="px-2 py-1.5">
                            <Link
                              href={`/games/${g.game_id}`}
                              className="font-semibold text-[var(--accent)] hover:underline"
                            >
                              {isHome ? "vs" : "@"} {oppName} ({oppAbbr})
                            </Link>
                          </td>
                          <td className="px-2.5 py-1.5 text-right num whitespace-nowrap">
                            {g.status === "final" && myScore !== null && oppScore !== null ? (
                              <span
                                className={`font-bold ${
                                  won
                                    ? "text-emerald-700 dark:text-emerald-400"
                                    : "text-rose-700 dark:text-rose-400"
                                }`}
                              >
                                {won ? "W" : "L"} {myScore}-{oppScore}
                              </span>
                            ) : (
                              <span className="text-[11px] text-[var(--text-muted)]">
                                {fmtPct(isHome ? g.home_win_prob : g.away_win_prob, 0)}
                              </span>
                            )}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}

      {tab === "shots" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3">
            {shots ? (
              <ShotChartSVG shots={shots.shots} zones={shots.zones} mode="hexbin" />
            ) : (
              <div className="h-64 flex items-center justify-center text-xs text-[var(--text-muted)]">
                Loading shot chart...
              </div>
            )}
          </div>
          <div className="lg:col-span-5 border border-[var(--border-subtle)] bg-[var(--bg-surface)] self-start">
            <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[11px] font-bold uppercase tracking-wider">
              Zone Breakdown
            </div>
            <table className="w-full border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  <th className="px-2.5 py-1.5">Zone</th>
                  <th className="px-2 py-1.5 text-right">Freq</th>
                  <th className="px-2 py-1.5 text-right">FG%</th>
                  <th className="px-2.5 py-1.5 text-right">vs Lg</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
                {(shots?.zones ?? []).map((z) => (
                  <tr key={z.zone} className="even:bg-[var(--bg-zebra)]">
                    <td className="px-2.5 py-1 font-medium">{z.zone}</td>
                    <td className="px-2 py-1 text-right">{fmtPct(z.freq, 0)}</td>
                    <td className="px-2 py-1 text-right font-bold">{fmtPct(z.fg_pct)}</td>
                    <td className="px-2.5 py-1 text-right font-semibold">
                      {z.diff_vs_league >= 0 ? "+" : ""}
                      {(z.diff_vs_league * 100).toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "lineups" && (
        <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-x-auto">
          <table className="w-full border-collapse text-left text-[12px]">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                <th className="px-2.5 py-1.5">5-Man Unit</th>
                <th className="px-2 py-1.5 text-right">MP</th>
                <th className="px-2 py-1.5 text-right">Poss</th>
                <th className="px-2 py-1.5 text-right">ORtg</th>
                <th className="px-2 py-1.5 text-right">DRtg</th>
                <th className="px-2.5 py-1.5 text-right">Net</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
              {data.top_lineups.map((l) => (
                <tr key={l.lineup_id} className="even:bg-[var(--bg-zebra)]">
                  <td className="px-2.5 py-1.5 font-medium">{l.player_names}</td>
                  <td className="px-2 py-1.5 text-right">{l.minutes.toFixed(0)}</td>
                  <td className="px-2 py-1.5 text-right">{Math.round(l.possessions)}</td>
                  <td className="px-2 py-1.5 text-right">{l.off_rating.toFixed(1)}</td>
                  <td className="px-2 py-1.5 text-right">{l.def_rating.toFixed(1)}</td>
                  <td
                    className={`px-2.5 py-1.5 text-right font-bold ${
                      l.net_rating > 0
                        ? "text-emerald-700 dark:text-emerald-400"
                        : "text-rose-700 dark:text-rose-400"
                    }`}
                  >
                    {fmtSigned(l.net_rating)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
