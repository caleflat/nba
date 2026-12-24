"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useAppContext } from "@/components/AppProvider";
import { TeamLogo } from "@/components/TeamLogo";
import { api, fmtSigned, fmtWinPct, formatScoreboardDate, formatStatusText } from "@/lib/api";
import type {
  InjuriesResponse,
  LeadersResponse,
  StandingsResponse,
  StandingRow,
} from "@/lib/types";

export default function HomeHubPage() {
  const { season, scoreboard, scoreFlash } = useAppContext();
  const [standings, setStandings] = useState<StandingsResponse | null>(() =>
    api.peekStandings({ season })
  );
  const [leaders, setLeaders] = useState<LeadersResponse | null>(() =>
    api.peekLeaders({ season })
  );
  const [injuries, setInjuries] = useState<InjuriesResponse | null>(() => api.peekInjuries());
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

    api
      .getHome({ season })
      .then((res) => {
        if (!cancelled) {
          setStandings(res.standings);
          setLeaders(res.leaders);
        }
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
        // Fetch injuries after Home resolves so cold visits hit 1 warm Lambda instead of spawning parallel ones
        if (!cancelled) {
          api
            .getInjuries()
            .then((inj) => {
              if (!cancelled) setInjuries(inj);
            })
            .catch(() => {});
        }
      });

    return () => {
      cancelled = true;
    };
  }, [season]);

  const featuredGames = scoreboard?.games?.slice(0, 8) ?? [];
  const confRows: StandingRow[] =
    standingsConf === "East" ? standings?.east ?? [] : standings?.west ?? [];
  const latestInjuries = [...(injuries?.injuries ?? [])]
    .sort((a, b) => String(b.updated_at ?? "").localeCompare(String(a.updated_at ?? "")))
    .slice(0, 6);

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
      {/* Left 8 columns: Scoreboard + League Leaders */}
      <div className="xl:col-span-8 space-y-5">
        {/* Today's Scoreboard */}
        <section className="space-y-2">
          <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-1.5">
            <h1 className="text-sm font-black uppercase tracking-wider">
              Scoreboard {scoreboard?.game_date ? `· ${formatScoreboardDate(scoreboard.game_date)}` : ""}
            </h1>
            <Link
              href="/games"
              className="text-xs font-semibold text-[var(--accent)] hover:underline"
            >
              All Games →
            </Link>
          </div>

          {featuredGames.length === 0 ? (
            <div className="border border-[var(--border-subtle)] p-4 text-xs text-[var(--text-muted)]">
              Loading games...
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
              {featuredGames.map((g) => {
                const awayLost =
                  g.status === "final" && (g.away_score ?? 0) < (g.home_score ?? 0);
                const homeLost =
                  g.status === "final" && (g.home_score ?? 0) < (g.away_score ?? 0);
                return (
                  <Link
                    key={g.game_id}
                    href={`/games/${g.game_id}`}
                    className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--border-strong)] px-2.5 py-2 flex flex-col justify-between gap-1.5"
                  >
                    <div className="flex items-center justify-between gap-2 text-[10px]">
                      <span
                        className={`font-bold uppercase truncate ${
                          g.status === "live"
                            ? "text-red-600 dark:text-red-400"
                            : "text-[var(--text-muted)]"
                        }`}
                      >
                        {formatStatusText(g.status_text)}
                      </span>
                      {g.broadcast && (
                        <span
                          className={`shrink-0 truncate max-w-[96px] ${
                            g.broadcast === "NBA LP"
                              ? "text-[var(--text-muted)] font-medium"
                              : "text-[var(--text-secondary)] font-bold"
                          }`}
                        >
                          {g.broadcast}
                        </span>
                      )}
                    </div>

                    <div className="space-y-1 text-xs">
                      {[
                        {
                          abbr: g.away_abbr,
                          name: g.away_name,
                          color: g.away_color,
                          record: g.away_record,
                          score: g.away_score,
                          dim: awayLost,
                          flashed: scoreFlash[g.game_id]?.away,
                        },
                        {
                          abbr: g.home_abbr,
                          name: g.home_name,
                          color: g.home_color,
                          record: g.home_record,
                          score: g.home_score,
                          dim: homeLost,
                          flashed: scoreFlash[g.game_id]?.home,
                        },
                      ].map((row) => (
                        <div
                          key={row.abbr}
                          className={`flex items-center justify-between gap-1.5 ${
                            row.dim ? "text-[var(--text-muted)]" : ""
                          }`}
                        >
                          <span className="flex items-center gap-1.5 min-w-0">
                            <TeamLogo abbr={row.abbr} color={row.color} size={16} />
                            <span className="font-bold">{row.abbr}</span>
                            <span className="text-[10px] text-[var(--text-muted)] num">
                              {row.record}
                            </span>
                          </span>
                          <span
                            className={`num font-bold px-0.5 transition-colors duration-500 ${
                              row.flashed ? "bg-emerald-500/25" : ""
                            }`}
                          >
                            {row.score !== null ? row.score : "—"}
                          </span>
                        </div>
                      ))}
                    </div>

                    {(g.spread || g.over_under !== undefined && g.over_under !== null) && (
                      <div className="pt-1 border-t border-[var(--border-subtle)]/60 flex items-center justify-between text-[10px] text-[var(--text-muted)] num">
                        <span>{g.spread ?? ""}</span>
                        {g.over_under != null && <span>O/U {g.over_under.toFixed(1)}</span>}
                      </div>
                    )}
                  </Link>
                );
              })}
            </div>
          )}
        </section>

        {/* League Leaders */}
        <section className="space-y-2">
          <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-1.5">
            <div className="flex items-baseline gap-2">
              <h2 className="text-sm font-black uppercase tracking-wider">
                {season} League Leaders
              </h2>
              {leaders && (
                <span className="text-[11px] text-[var(--text-muted)] num">
                  Min {leaders.min_gp} GP
                </span>
              )}
            </div>
            <Link
              href="/stats"
              className="text-xs font-semibold text-[var(--accent)] hover:underline"
            >
              Full Player Stats →
            </Link>
          </div>

          {loading || !leaders ? (
            <div className="border border-[var(--border-subtle)] p-6 text-xs text-[var(--text-muted)]">
              Loading leaders...
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {leaders.categories.slice(0, 6).map((cat) => (
                <div
                  key={cat.key}
                  className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]"
                >
                  <div className="px-2.5 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between">
                    <span className="text-[11px] font-bold uppercase tracking-wider">
                      {cat.label}
                    </span>
                    <Link
                      href={`/stats?sort=${cat.key}`}
                      className="text-[10px] font-semibold text-[var(--accent)] hover:underline"
                    >
                      All
                    </Link>
                  </div>

                  <table className="w-full border-collapse text-[12px]">
                    <tbody className="divide-y divide-[var(--border-subtle)]/60">
                      {cat.leaders.map((p) => (
                        <tr
                          key={p.player_id}
                          className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
                        >
                          <td className="px-2 py-1 num text-[11px] text-[var(--text-muted)] w-6">
                            {p.rank}.
                          </td>
                          <td className="py-1 pr-2">
                            <div className="flex items-center gap-1.5 min-w-0">
                              <TeamLogo abbr={p.team_abbr} color={p.team_color} size={15} />
                              <Link
                                href={`/players/${p.player_id}`}
                                className="font-semibold text-[var(--accent)] hover:underline truncate"
                              >
                                {p.full_name}
                              </Link>
                              <span className="text-[10px] text-[var(--text-muted)] shrink-0">
                                {p.team_abbr}
                              </span>
                            </div>
                          </td>
                          <td className="px-2 py-1 text-right num font-bold">
                            {p.display_value}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Right 4 columns: Dense Conference Standings + Injury Report */}
      <aside className="xl:col-span-4 space-y-4">
        <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between">
          <h2 className="text-[11px] font-bold uppercase tracking-wider">
            {season} Standings
          </h2>
          <div className="flex items-center gap-1 text-[11px]">
            {(["East", "West"] as const).map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setStandingsConf(c)}
                className={`px-2 py-0.5 border font-bold cursor-pointer ${
                  standingsConf === c
                    ? "border-[var(--text-primary)] bg-[var(--text-primary)] text-[var(--bg-canvas)]"
                    : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {c}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse text-[12px]">
          <thead>
            <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
              <th className="px-2 py-1.5 w-6">#</th>
              <th className="px-1.5 py-1.5">Team</th>
              <th className="px-1.5 py-1.5 text-right">W</th>
              <th className="px-1.5 py-1.5 text-right">L</th>
              <th className="px-1.5 py-1.5 text-right">PCT</th>
              <th className="px-1.5 py-1.5 text-right">GB</th>
              <th className="px-2 py-1.5 text-right">DIFF</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
            {confRows.map((t) => (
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
                <td className="px-2 py-1 text-[11px] text-[var(--text-muted)]">{t.seed}</td>
                <td className="px-1.5 py-1 whitespace-nowrap">
                  <Link
                    href={`/teams/${t.abbr}`}
                    className="flex items-center gap-1.5 font-semibold text-[var(--accent)] hover:underline"
                  >
                    <TeamLogo abbr={t.abbr} name={t.name} color={t.primary_color} size={16} />
                    <span className="truncate">{t.nickname}</span>
                  </Link>
                </td>
                <td className="px-1.5 py-1 text-right font-bold">{t.wins}</td>
                <td className="px-1.5 py-1 text-right">{t.losses}</td>
                <td className="px-1.5 py-1 text-right">{fmtWinPct(t.win_pct)}</td>
                <td className="px-1.5 py-1 text-right text-[var(--text-muted)]">{t.gb}</td>
                <td
                  className={`px-2 py-1 text-right font-semibold ${
                    t.diff > 0
                      ? "text-emerald-700 dark:text-emerald-400"
                      : t.diff < 0
                        ? "text-rose-700 dark:text-rose-400"
                        : ""
                  }`}
                >
                  {fmtSigned(t.diff)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>

        <div className="px-3 py-1.5 border-t border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between text-[11px]">
          <span className="text-[var(--text-muted)]">1–6 Playoffs · 7–10 Play-In</span>
          <Link
            href="/standings"
            className="font-semibold text-[var(--accent)] hover:underline"
          >
            Expanded →
          </Link>
        </div>
        </div>

        {/* Latest Injury Updates */}
        {latestInjuries.length > 0 && (
          <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
            <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between">
              <h2 className="text-[11px] font-bold uppercase tracking-wider">Injury Report</h2>
              <Link
                href="/injuries"
                className="text-[11px] font-semibold text-[var(--accent)] hover:underline"
              >
                All ({injuries?.total_count}) →
              </Link>
            </div>
            <div className="divide-y divide-[var(--border-subtle)]/60 text-[11.5px]">
              {latestInjuries.map((inj) => {
                const isOut = inj.status.toLowerCase() === "out";
                return (
                  <div
                    key={inj.injury_id}
                    className="px-3 py-1.5 flex items-start justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <TeamLogo abbr={inj.team_abbr} color={inj.team_color} size={14} />
                        {inj.player_id ? (
                          <Link
                            href={`/players/${inj.player_id}`}
                            className="font-semibold text-[var(--accent)] hover:underline truncate"
                          >
                            {inj.full_name}
                          </Link>
                        ) : (
                          <span className="font-semibold truncate">{inj.full_name}</span>
                        )}
                      </div>
                      <div className="text-[10.5px] text-[var(--text-muted)] truncate mt-0.5">
                        {inj.injury}
                      </div>
                    </div>
                    <span
                      className={`text-[10px] font-bold uppercase shrink-0 ${
                        isOut
                          ? "text-rose-700 dark:text-rose-400"
                          : "text-amber-700 dark:text-amber-400"
                      }`}
                    >
                      {isOut ? "OUT" : "DTD"}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
