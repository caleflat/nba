"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useAppContext } from "@/components/AppProvider";
import { TeamLogo } from "@/components/TeamLogo";
import { api, fmtPct, formatGameDate, formatStatusText } from "@/lib/api";
import type { GamePrediction } from "@/lib/types";

function formatDateHeading(iso: string): string {
  const label = formatGameDate(iso);
  const parts = iso.split("-").map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return label;
  const d = new Date(parts[0], parts[1] - 1, parts[2]);
  const now = new Date();
  const todayMid = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const diffDays = Math.round((d.getTime() - todayMid) / 86_400_000);
  if (diffDays === 0) return `Today · ${label}`;
  if (diffDays === -1) return `Yesterday · ${label}`;
  if (diffDays === 1) return `Tomorrow · ${label}`;
  return label;
}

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
        broadcast: live.broadcast ?? g.broadcast,
        spread: live.spread ?? g.spread,
        over_under: live.over_under ?? g.over_under,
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
  const statusRank = (s: string) => (s === "live" ? 0 : s === "scheduled" ? 1 : 2);
  Object.values(grouped).forEach((dayGames) => {
    dayGames.sort((a, b) => statusRank(a.status) - statusRank(b.status));
  });
  const dates = Object.keys(grouped);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-2">
        <div className="flex items-center gap-5">
          <h1 className="text-base font-black tracking-tight">{season} NBA Scores</h1>
          <div className="flex items-center gap-4">
            {(
              [
                { id: "all", label: "Today & Recent" },
                { id: "scheduled", label: "Upcoming" },
                { id: "final", label: "Results" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setStatus(tab.id)}
                className={`text-xs font-semibold pb-0.5 border-b-2 cursor-pointer ${
                  status === tab.id
                    ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                    : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <select
          aria-label="Filter games by team"
          value={team}
          onChange={(e) => setTeam(e.target.value)}
          className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
        >
          <option value="">All Teams</option>
          {(meta?.teams ?? []).map((t) => (
            <option key={t.abbr} value={t.abbr}>
              {t.abbr} — {t.nickname}
            </option>
          ))}
        </select>
      </div>

      {error && <div className="text-xs text-rose-600">{error}</div>}

      {loading ? (
        <div className="py-8 text-xs text-[var(--text-muted)]">Loading scores...</div>
      ) : dates.length === 0 ? (
        <div className="py-8 text-xs text-[var(--text-muted)]">No games found.</div>
      ) : (
        <div className="space-y-5">
          {dates.map((dt) => (
            <section key={dt} className="space-y-2">
              <h2 className="text-[11px] font-bold uppercase tracking-wider text-[var(--text-muted)] num">
                {formatDateHeading(dt)} ({grouped[dt].length})
              </h2>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2.5">
                {grouped[dt].map((g) => (
                  <div
                    key={g.game_id}
                    className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 flex flex-col justify-between gap-2"
                  >
                    <div className="flex items-center justify-between gap-2 text-[11px] border-b border-[var(--border-subtle)] pb-1">
                      <span
                        className={`font-bold uppercase truncate ${
                          g.status === "live"
                            ? "text-red-600 dark:text-red-400"
                            : "text-[var(--text-muted)]"
                        }`}
                      >
                        {formatStatusText(g.status_text) || (g.status === "final" ? "Final" : "Scheduled")}
                      </span>
                      <div className="flex items-center gap-2 shrink-0">
                        {g.broadcast && (
                          <span
                            className={`text-[10px] ${
                              g.broadcast === "NBA LP"
                                ? "text-[var(--text-muted)] font-medium"
                                : "text-[var(--text-secondary)] font-bold"
                            }`}
                          >
                            {g.broadcast}
                          </span>
                        )}
                        <Link
                          href={`/games/${g.game_id}`}
                          className="text-[var(--accent)] hover:underline font-semibold"
                        >
                          {g.status === "live"
                            ? "Live Box"
                            : g.status === "final"
                              ? "Box Score"
                              : "Preview"}
                        </Link>
                      </div>
                    </div>

                    <div className="space-y-1.5 text-xs">
                      {[
                        {
                          side: "AWAY",
                          abbr: g.away_abbr,
                          name: g.away_name,
                          color: g.away_color,
                          record: g.away_record,
                          score: g.away_score,
                          prob: g.away_win_prob,
                          won: g.status === "final" && (g.away_score ?? 0) > (g.home_score ?? 0),
                          lost: g.status === "final" && (g.away_score ?? 0) < (g.home_score ?? 0),
                        },
                        {
                          side: "HOME",
                          abbr: g.home_abbr,
                          name: g.home_name,
                          color: g.home_color,
                          record: g.home_record,
                          score: g.home_score,
                          prob: g.home_win_prob,
                          won: g.status === "final" && (g.home_score ?? 0) > (g.away_score ?? 0),
                          lost: g.status === "final" && (g.home_score ?? 0) < (g.away_score ?? 0),
                        },
                      ].map((row) => (
                        <div
                          key={row.side}
                          className={`flex items-center justify-between gap-2 ${
                            row.lost ? "text-[var(--text-muted)]" : ""
                          }`}
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            <TeamLogo abbr={row.abbr} name={row.name} color={row.color} size={20} />
                            <Link
                              href={`/teams/${row.abbr}`}
                              className={`truncate hover:underline ${row.won ? "font-bold" : "font-medium"}`}
                            >
                              {row.name}
                            </Link>
                            <span className="num text-[10px] text-[var(--text-muted)] shrink-0">
                              {row.record}
                            </span>
                          </div>
                          <span
                            className={`num text-sm px-0.5 transition-colors duration-500 ${
                              (row.side === "AWAY" && scoreFlash[g.game_id]?.away) ||
                              (row.side === "HOME" && scoreFlash[g.game_id]?.home)
                                ? "bg-emerald-500/25 font-black"
                                : row.won
                                  ? "font-black"
                                  : "font-semibold"
                            }`}
                          >
                            {row.score !== null ? row.score : fmtPct(row.prob, 0)}
                          </span>
                        </div>
                      ))}
                    </div>

                    {(g.spread || g.over_under != null) && (
                      <div className="pt-1.5 border-t border-[var(--border-subtle)]/60 flex items-center justify-between text-[10.5px] text-[var(--text-muted)] num">
                        <span>{g.spread ? `Line: ${g.spread}` : ""}</span>
                        {g.over_under != null && <span>O/U {g.over_under.toFixed(1)}</span>}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
