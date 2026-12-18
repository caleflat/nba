"use client";

import React, { use, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft, MapPin, RefreshCw } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { ShotChartSVG } from "@/components/ShotChartSVG";
import { TeamLogo } from "@/components/TeamLogo";
import { api, fmtPct, fmtSigned, formatGameDate } from "@/lib/api";
import type { BoxScoreTeam, GameDetailResponse, PbpEvent } from "@/lib/types";

function BoxScoreTable({
  team,
  color,
}: {
  team: BoxScoreTeam;
  color: string;
}) {
  const starters = team.players.filter((p) => p.starter);
  const bench = team.players.filter((p) => !p.starter);
  const ts = team.team_stats;

  const renderGroup = (label: string, list: typeof team.players) => (
    <>
      <tr className="bg-[var(--bg-subtle)]/50">
        <td
          colSpan={14}
          className="px-3 py-1.5 text-[10px] font-extrabold uppercase tracking-wider text-[var(--text-muted)]"
        >
          {label}
        </td>
      </tr>
      {list.map((p) => (
        <tr key={p.player_id} className="hover:bg-[var(--bg-subtle)]/45 transition-colors">
          <td className="px-3 py-2 whitespace-nowrap">
            <Link
              href={`/players/${p.player_id}`}
              className="font-semibold hover:text-red-600 dark:hover:text-red-400"
            >
              {p.name}
            </Link>
            {p.position && (
              <span className="ml-1.5 text-[10px] text-[var(--text-muted)]">
                {p.position}
              </span>
            )}
          </td>
          <td className="px-2 py-2 text-right num text-[var(--text-secondary)]">
            {p.minutes}
          </td>
          <td className="px-2 py-2 text-right num font-extrabold">{p.pts}</td>
          <td className="px-2 py-2 text-right num">{p.reb}</td>
          <td className="px-2 py-2 text-right num">{p.ast}</td>
          <td className="px-2 py-2 text-right num">{p.stl}</td>
          <td className="px-2 py-2 text-right num">{p.blk}</td>
          <td className="px-2 py-2 text-right num text-[var(--text-secondary)]">
            {p.fgm}-{p.fga}
          </td>
          <td className="px-2 py-2 text-right num text-[var(--text-secondary)]">
            {p.fg3m}-{p.fg3a}
          </td>
          <td className="px-2 py-2 text-right num text-[var(--text-secondary)]">
            {p.ftm}-{p.fta}
          </td>
          <td className="px-2 py-2 text-right num text-[var(--text-muted)]">{p.oreb}</td>
          <td className="px-2 py-2 text-right num text-[var(--text-muted)]">{p.tov}</td>
          <td className="px-2 py-2 text-right num text-[var(--text-muted)]">{p.pf}</td>
          <td
            className={`px-3 py-2 text-right num font-semibold ${
              p.plus_minus > 0
                ? "text-emerald-600 dark:text-emerald-400"
                : p.plus_minus < 0
                  ? "text-rose-600 dark:text-rose-400"
                  : "text-[var(--text-muted)]"
            }`}
          >
            {fmtSigned(p.plus_minus, 0)}
          </td>
        </tr>
      ))}
    </>
  );

  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
      <div className="h-1.5 w-full" style={{ backgroundColor: color }} />
      <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
        <Link
          href={`/teams/${team.abbr}`}
          className="text-sm font-extrabold hover:text-red-600 dark:hover:text-red-400 flex items-center gap-2.5"
        >
          <TeamLogo abbr={team.abbr} name={team.name} color={color} size={24} />
          <span>{team.name}</span>
          <span className="text-xs font-bold text-[var(--text-muted)]">{team.abbr}</span>
        </Link>
        <span className="num text-base font-black">{team.score}</span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
              <th className="px-3 py-2">Player</th>
              <th className="px-2 py-2 text-right">MIN</th>
              <th className="px-2 py-2 text-right">PTS</th>
              <th className="px-2 py-2 text-right">REB</th>
              <th className="px-2 py-2 text-right">AST</th>
              <th className="px-2 py-2 text-right">STL</th>
              <th className="px-2 py-2 text-right">BLK</th>
              <th className="px-2 py-2 text-right">FG</th>
              <th className="px-2 py-2 text-right">3PT</th>
              <th className="px-2 py-2 text-right">FT</th>
              <th className="px-2 py-2 text-right">OREB</th>
              <th className="px-2 py-2 text-right">TO</th>
              <th className="px-2 py-2 text-right">PF</th>
              <th className="px-3 py-2 text-right">+/-</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border-subtle)]">
            {starters.length > 0 && renderGroup("Starters", starters)}
            {bench.length > 0 && renderGroup("Bench", bench)}
            <tr className="bg-[var(--bg-subtle)]/80 font-extrabold">
              <td className="px-3 py-2.5">TEAM TOTALS</td>
              <td className="px-2 py-2.5 text-right num">—</td>
              <td className="px-2 py-2.5 text-right num">{team.score}</td>
              <td className="px-2 py-2.5 text-right num">{ts.reb}</td>
              <td className="px-2 py-2.5 text-right num">{ts.ast}</td>
              <td className="px-2 py-2.5 text-right num">{ts.stl}</td>
              <td className="px-2 py-2.5 text-right num">{ts.blk}</td>
              <td className="px-2 py-2.5 text-right num">
                {ts.fgm}-{ts.fga} ({fmtPct(ts.fg_pct, 0)})
              </td>
              <td className="px-2 py-2.5 text-right num">
                {ts.fg3m}-{ts.fg3a} ({fmtPct(ts.fg3_pct, 0)})
              </td>
              <td className="px-2 py-2.5 text-right num">
                {ts.ftm}-{ts.fta}
              </td>
              <td className="px-2 py-2.5 text-right num">{ts.oreb}</td>
              <td className="px-2 py-2.5 text-right num">{ts.tov}</td>
              <td className="px-2 py-2.5 text-right num">{ts.pf}</td>
              <td className="px-3 py-2.5 text-right num">—</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function GameDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { scoreFlash } = useAppContext();
  const initialCached = api.peekGameDetail(id);
  const [data, setData] = useState<GameDetailResponse | null>(() => initialCached);
  const [tab, setTab] = useState<"boxscore" | "winprob" | "shots">(() =>
    initialCached && !initialCached.boxscore && initialCached.pbp.length > 0
      ? "winprob"
      : "boxscore"
  );
  const [hoveredEv, setHoveredEv] = useState<PbpEvent | null>(null);
  const [periodFilter, setPeriodFilter] = useState<number | "ALL">("ALL");
  const [shotTeamFilter, setShotTeamFilter] = useState<string>("ALL");
  const [newEventNums, setNewEventNums] = useState<Set<number>>(new Set());
  const prevMaxEventRef = useRef<number>(
    initialCached?.pbp?.length ? initialCached.pbp[initialCached.pbp.length - 1].event_num : 0
  );
  const [loading, setLoading] = useState(() => !initialCached);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const applyGameUpdate = (res: GameDetailResponse, highlightNew: boolean) => {
    if (highlightNew && res.pbp.length > 0) {
      const prevMax = prevMaxEventRef.current;
      const incoming = res.pbp.filter((e) => e.event_num > prevMax).map((e) => e.event_num);
      if (incoming.length > 0 && prevMax > 0) {
        setNewEventNums(new Set(incoming));
        window.setTimeout(() => setNewEventNums(new Set()), 3000);
      }
      prevMaxEventRef.current = res.pbp[res.pbp.length - 1].event_num;
    } else if (res.pbp.length > 0) {
      prevMaxEventRef.current = res.pbp[res.pbp.length - 1].event_num;
    }
    setData(res);
  };

  const fetchLatest = (force: boolean) => {
    if (force) setRefreshing(true);
    return api
      .getGameDetail(id, force)
      .then((res) => {
        applyGameUpdate(res, force);
        if (!res.boxscore && res.pbp.length > 0) {
          setTab("winprob");
        } else if (!res.boxscore && res.shots) {
          setTab("shots");
        }
      })
      .catch((err: Error) => {
        if (!force) setError(err.message);
      })
      .finally(() => {
        setLoading(false);
        setRefreshing(false);
      });
  };

  useEffect(() => {
    let cancelled = false;
    const cached = api.peekGameDetail(id);
    if (cached) {
      applyGameUpdate(cached, false);
      setLoading(false);
    } else {
      setLoading(true);
    }
    setError(null);
    api
      .getGameDetail(id, false)
      .then((res) => {
        if (!cancelled) {
          applyGameUpdate(res, false);
          if (!res.boxscore && res.pbp.length > 0) {
            setTab("winprob");
          } else if (!res.boxscore && res.shots) {
            setTab("shots");
          }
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
  }, [id]);

  // Auto-poll live box score, play-by-play, and win probability every 6s while LIVE
  const isLive = data?.game.status === "live";
  useEffect(() => {
    if (!isLive) return;
    let cancelled = false;
    const timer = window.setInterval(() => {
      if (document.visibilityState !== "visible") return;
      api
        .getGameDetail(id, true)
        .then((res) => {
          if (!cancelled) applyGameUpdate(res, true);
        })
        .catch(() => {});
    }, 6_000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [id, isLive]);

  // Also refresh immediately when the global WebSocket flashes a score change for this game
  const thisGameFlashed = Boolean(scoreFlash[id]?.home || scoreFlash[id]?.away);
  useEffect(() => {
    if (!thisGameFlashed || !isLive) return;
    let cancelled = false;
    api
      .getGameDetail(id, true)
      .then((res) => {
        if (!cancelled) applyGameUpdate(res, true);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [id, isLive, thisGameFlashed]);

  if (loading) {
    return (
      <div className="p-10 text-center text-xs text-[var(--text-muted)]">
        Loading Game Center...
      </div>
    );
  }
  if (error || !data) {
    return (
      <div className="space-y-3">
        <Link href="/games" className="inline-flex items-center gap-1 text-xs text-red-600 dark:text-red-400">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Scores
        </Link>
        <div className="text-sm text-rose-500">Could not load game {id}: {error}</div>
      </div>
    );
  }

  const { game, boxscore, pbp, shots } = data;
  const maxSec = Math.max(2880, ...pbp.map((e) => e.seconds_elapsed));
  const w = 820;
  const h = 240;
  const pad = { top: 20, right: 20, bottom: 30, left: 44 };
  const xScale = (s: number) => pad.left + (s / maxSec) * (w - pad.left - pad.right);
  const yScale = (wp: number) => pad.top + (1 - wp) * (h - pad.top - pad.bottom);

  const pathD = pbp
    .map(
      (e, i) =>
        `${i === 0 ? "M" : "L"}${xScale(e.seconds_elapsed).toFixed(1)},${yScale(e.home_win_prob).toFixed(1)}`
    )
    .join(" ");

  const visiblePbp = pbp
    .filter((e) => periodFilter === "ALL" || e.period === periodFilter)
    .slice()
    .reverse();

  const filteredShots =
    shots && shotTeamFilter !== "ALL"
      ? shots.shots.filter((s) => s.team_abbr === shotTeamFilter)
      : shots?.shots ?? [];

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-3">
        <Link
          href="/games"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to NBA Scores
        </Link>

        <div className="flex items-center gap-2">
          {game.status === "live" && (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-bold bg-red-500/15 text-red-600 dark:text-red-400">
              <span className="h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse" />
              Live · Auto-updating
            </span>
          )}
          <button
            type="button"
            onClick={() => void fetchLatest(true)}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3 h-3 ${refreshing ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* ESPN Broadcast Scoreboard Banner */}
      <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden shadow-2xs">
        <div className="flex h-1.5 w-full">
          <div className="flex-1" style={{ backgroundColor: game.away_color }} />
          <div className="flex-1" style={{ backgroundColor: game.home_color }} />
        </div>

        <div className="px-5 py-6 sm:px-8 space-y-5">
          <div className="max-w-4xl mx-auto grid grid-cols-1 md:grid-cols-[1fr_auto_1fr] items-center gap-6">
            {/* Away Team */}
            <Link
              href={`/teams/${game.away_abbr}`}
              className="flex items-center justify-between md:justify-end gap-4 group"
            >
              <div className="flex items-center gap-3.5 min-w-0">
                <TeamLogo
                  abbr={game.away_abbr}
                  name={game.away_name}
                  color={game.away_color}
                  size={52}
                />
                <div className="min-w-0 md:text-right">
                  <div className="text-base sm:text-lg font-black leading-tight truncate group-hover:text-red-600 dark:group-hover:text-red-400">
                    {game.away_name}
                  </div>
                  <div className="text-xs font-semibold text-[var(--text-muted)] num mt-0.5">
                    {game.away_record} · Away
                  </div>
                </div>
              </div>
              <div
                className={`num text-4xl sm:text-5xl font-black tracking-tight shrink-0 px-2 rounded-lg transition-colors duration-500 ${
                  scoreFlash[id]?.away ? "bg-emerald-500/25 text-emerald-600 dark:text-emerald-300" : ""
                }`}
              >
                {game.away_score !== null ? game.away_score : fmtPct(game.away_win_prob, 0)}
              </div>
            </Link>

            {/* Center Status */}
            <div className="flex flex-col items-center justify-center text-center px-4 md:border-x border-[var(--border-subtle)] space-y-1.5 min-w-[170px]">
              <div
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-extrabold uppercase tracking-wider ${
                  game.status === "live"
                    ? "bg-red-500/15 text-red-600 dark:text-red-400"
                    : "bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
                }`}
              >
                {game.status === "live" && (
                  <span className="h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse" />
                )}
                {boxscore?.status_text || game.status.toUpperCase()}
              </div>
              <div className="text-[11px] font-medium text-[var(--text-muted)] num">
                {formatGameDate(game.game_date)}
              </div>
              {boxscore?.arena && (
                <div className="inline-flex items-center gap-1 text-[10px] text-[var(--text-muted)] max-w-[200px] truncate">
                  <MapPin className="w-3 h-3 shrink-0" />
                  <span className="truncate">{boxscore.arena}</span>
                </div>
              )}
            </div>

            {/* Home Team */}
            <Link
              href={`/teams/${game.home_abbr}`}
              className="flex items-center justify-between md:justify-start gap-4 group"
            >
              <div
                className={`num text-4xl sm:text-5xl font-black tracking-tight shrink-0 px-2 rounded-lg transition-colors duration-500 ${
                  scoreFlash[id]?.home ? "bg-emerald-500/25 text-emerald-600 dark:text-emerald-300" : ""
                }`}
              >
                {game.home_score !== null ? game.home_score : fmtPct(game.home_win_prob, 0)}
              </div>
              <div className="flex items-center gap-3.5 min-w-0">
                <div className="min-w-0 text-left">
                  <div className="text-base sm:text-lg font-black leading-tight truncate group-hover:text-red-600 dark:group-hover:text-red-400">
                    {game.home_name}
                  </div>
                  <div className="text-xs font-semibold text-[var(--text-muted)] num mt-0.5">
                    {game.home_record} · Home
                  </div>
                </div>
                <TeamLogo
                  abbr={game.home_abbr}
                  name={game.home_name}
                  color={game.home_color}
                  size={52}
                />
              </div>
            </Link>
          </div>

          {/* Quarter-by-Quarter Linescore */}
          {boxscore && boxscore.away.periods.length > 0 && (
            <div className="max-w-md mx-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] overflow-hidden">
              <table className="w-full text-xs text-center border-collapse">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                    <th className="px-3.5 py-2 text-left">Team</th>
                    {boxscore.away.periods.map((p) => (
                      <th key={p.period} className="px-2.5 py-2 num">
                        {p.period <= 4 ? `Q${p.period}` : `OT${p.period - 4}`}
                      </th>
                    ))}
                    <th className="px-3.5 py-2 font-extrabold text-[var(--text-primary)]">T</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)] num">
                  <tr>
                    <td className="px-3.5 py-2 text-left">
                      <span className="inline-flex items-center gap-2 font-bold">
                        <TeamLogo abbr={game.away_abbr} color={game.away_color} size={18} />
                        {game.away_abbr}
                      </span>
                    </td>
                    {boxscore.away.periods.map((p) => (
                      <td key={p.period} className="px-2.5 py-2 text-[var(--text-secondary)]">
                        {p.score}
                      </td>
                    ))}
                    <td className="px-3.5 py-2 font-black">{boxscore.away.score}</td>
                  </tr>
                  <tr>
                    <td className="px-3.5 py-2 text-left">
                      <span className="inline-flex items-center gap-2 font-bold">
                        <TeamLogo abbr={game.home_abbr} color={game.home_color} size={18} />
                        {game.home_abbr}
                      </span>
                    </td>
                    {boxscore.home.periods.map((p) => (
                      <td key={p.period} className="px-2.5 py-2 text-[var(--text-secondary)]">
                        {p.score}
                      </td>
                    ))}
                    <td className="px-3.5 py-2 font-black">{boxscore.home.score}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Split-Screen GameCast Layout: Left (Box Score / Win Prob / Shot Chart) | Right (Sticky Live Play-by-Play) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Main Left Column */}
        <div className="xl:col-span-8 space-y-5 min-w-0">
          <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5">
            {(
              [
                { id: "boxscore", label: "Box Score & Team Stats" },
                { id: "winprob", label: "Win Probability" },
                { id: "shots", label: "Game Shot Chart" },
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

      {/* TAB 1: Full Box Score & Team Comparison */}
      {tab === "boxscore" && (
        <div className="space-y-5">
          {!boxscore ? (
            <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center text-xs text-[var(--text-muted)]">
              Box score becomes available once tip-off begins on NBA Live Data.
            </div>
          ) : (
            <>
              {/* Team Comparison Card */}
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
                <div className="max-w-3xl mx-auto">
                  <div className="flex items-center justify-between text-xs font-extrabold pb-3 mb-4 border-b border-[var(--border-subtle)]">
                    <span className="inline-flex items-center gap-2">
                      <TeamLogo abbr={game.away_abbr} color={game.away_color} size={24} />
                      <span>{game.away_name}</span>
                    </span>
                    <span className="text-[10px] font-bold uppercase tracking-widest text-[var(--text-muted)]">
                      Team Stats
                    </span>
                    <span className="inline-flex items-center gap-2">
                      <span>{game.home_name}</span>
                      <TeamLogo abbr={game.home_abbr} color={game.home_color} size={24} />
                    </span>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-x-10 gap-y-3.5 text-xs">
                  {[
                    {
                      label: "FG%",
                      a: boxscore.away.team_stats.fg_pct,
                      h: boxscore.home.team_stats.fg_pct,
                      aTxt: `${fmtPct(boxscore.away.team_stats.fg_pct)} (${boxscore.away.team_stats.fgm}/${boxscore.away.team_stats.fga})`,
                      hTxt: `${fmtPct(boxscore.home.team_stats.fg_pct)} (${boxscore.home.team_stats.fgm}/${boxscore.home.team_stats.fga})`,
                    },
                    {
                      label: "3P%",
                      a: boxscore.away.team_stats.fg3_pct,
                      h: boxscore.home.team_stats.fg3_pct,
                      aTxt: `${fmtPct(boxscore.away.team_stats.fg3_pct)} (${boxscore.away.team_stats.fg3m}/${boxscore.away.team_stats.fg3a})`,
                      hTxt: `${fmtPct(boxscore.home.team_stats.fg3_pct)} (${boxscore.home.team_stats.fg3m}/${boxscore.home.team_stats.fg3a})`,
                    },
                    {
                      label: "Rebounds",
                      a: boxscore.away.team_stats.reb,
                      h: boxscore.home.team_stats.reb,
                      aTxt: String(boxscore.away.team_stats.reb),
                      hTxt: String(boxscore.home.team_stats.reb),
                    },
                    {
                      label: "Assists",
                      a: boxscore.away.team_stats.ast,
                      h: boxscore.home.team_stats.ast,
                      aTxt: String(boxscore.away.team_stats.ast),
                      hTxt: String(boxscore.home.team_stats.ast),
                    },
                    {
                      label: "Points in Paint",
                      a: boxscore.away.team_stats.pts_in_paint,
                      h: boxscore.home.team_stats.pts_in_paint,
                      aTxt: String(boxscore.away.team_stats.pts_in_paint),
                      hTxt: String(boxscore.home.team_stats.pts_in_paint),
                    },
                    {
                      label: "Fast Break Pts",
                      a: boxscore.away.team_stats.fast_break_pts,
                      h: boxscore.home.team_stats.fast_break_pts,
                      aTxt: String(boxscore.away.team_stats.fast_break_pts),
                      hTxt: String(boxscore.home.team_stats.fast_break_pts),
                    },
                    {
                      label: "Bench Points",
                      a: boxscore.away.team_stats.bench_pts,
                      h: boxscore.home.team_stats.bench_pts,
                      aTxt: String(boxscore.away.team_stats.bench_pts),
                      hTxt: String(boxscore.home.team_stats.bench_pts),
                    },
                    {
                      label: "Turnovers",
                      a: boxscore.away.team_stats.tov,
                      h: boxscore.home.team_stats.tov,
                      aTxt: String(boxscore.away.team_stats.tov),
                      hTxt: String(boxscore.home.team_stats.tov),
                    },
                  ].map((row) => {
                    const tot = Math.max(0.0001, row.a + row.h);
                    const aPct = Math.round((row.a / tot) * 100);
                    return (
                      <div key={row.label} className="space-y-1">
                        <div className="flex items-center justify-between num">
                          <span className="font-bold">{row.aTxt}</span>
                          <span className="text-[11px] text-[var(--text-muted)]">
                            {row.label}
                          </span>
                          <span className="font-bold">{row.hTxt}</span>
                        </div>
                        <div className="h-1.5 rounded-full overflow-hidden flex bg-[var(--bg-subtle)]">
                          <div
                            style={{ width: `${aPct}%`, backgroundColor: game.away_color }}
                            className="h-full"
                          />
                          <div
                            style={{ width: `${100 - aPct}%`, backgroundColor: game.home_color }}
                            className="h-full"
                          />
                        </div>
                      </div>
                    );
                  })}
                  </div>
                </div>
              </div>

              <BoxScoreTable team={boxscore.away} color={game.away_color} />
              <BoxScoreTable team={boxscore.home} color={game.home_color} />
            </>
          )}
        </div>
      )}

      {/* TAB 2: Win Probability */}
      {tab === "winprob" && (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <div>
              <h2 className="text-sm font-extrabold">
                Win Probability ({game.home_abbr} Home)
              </h2>
              <p className="text-[11px] text-[var(--text-muted)]">
                Above 50% favors {game.home_abbr}; below 50% favors {game.away_abbr}.
              </p>
            </div>
            {hoveredEv && (
              <div className="text-xs px-3 py-1 rounded-md bg-[var(--bg-subtle)] border border-[var(--border-subtle)] num">
                Q{hoveredEv.period} {hoveredEv.clock} · {game.away_abbr}{" "}
                {hoveredEv.away_score} - {hoveredEv.home_score} {game.home_abbr} ·{" "}
                <strong>
                  {game.home_abbr} {fmtPct(hoveredEv.home_win_prob, 1)}
                </strong>
              </div>
            )}
          </div>

          {pbp.length === 0 ? (
            <div className="py-10 text-center text-xs text-[var(--text-muted)]">
              In-game win probability updates automatically once tip-off begins.
            </div>
          ) : (
            <div className="w-full overflow-x-auto">
              <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-auto max-h-[280px]">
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

                <path
                  d={pathD}
                  fill="none"
                  stroke="var(--accent)"
                  strokeWidth={2.25}
                  strokeLinejoin="round"
                />

                {pbp.map((ev) => (
                  <circle
                    key={ev.event_num}
                    cx={xScale(ev.seconds_elapsed)}
                    cy={yScale(ev.home_win_prob)}
                    r={hoveredEv?.event_num === ev.event_num ? 5 : 2.5}
                    fill={
                      hoveredEv?.event_num === ev.event_num
                        ? "var(--accent)"
                        : "transparent"
                    }
                    onMouseEnter={() => setHoveredEv(ev)}
                    className="cursor-pointer"
                  />
                ))}
              </svg>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: Game Shot Chart */}
      {tab === "shots" && (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-4">
          {!shots || shots.shots.length === 0 ? (
            <div className="py-10 text-center text-xs text-[var(--text-muted)]">
              Shot coordinates are available once this game&apos;s play-by-play is ingested.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-extrabold">
                    Game Shot Chart ({filteredShots.length} shots)
                  </h2>
                  <p className="text-[11px] text-[var(--text-muted)]">
                    Toggle between both teams or isolate a single team&apos;s shot locations.
                  </p>
                </div>
                <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5 text-xs">
                  {["ALL", game.away_abbr, game.home_abbr].map((tm) => (
                    <button
                      key={tm}
                      type="button"
                      onClick={() => setShotTeamFilter(tm)}
                      className={`px-3 py-1 rounded font-semibold cursor-pointer ${
                        shotTeamFilter === tm
                          ? "bg-red-600 text-white"
                          : "text-[var(--text-secondary)]"
                      }`}
                    >
                      {tm === "ALL" ? "Both Teams" : tm}
                    </button>
                  ))}
                </div>
              </div>
              <div className="max-w-2xl mx-auto">
                <ShotChartSVG shots={filteredShots} zones={shots.zones} mode="scatter" />
              </div>
            </>
          )}
        </div>
      )}
        </div>

        {/* Sticky Live Play-by-Play Right Column */}
        <aside className="xl:col-span-4 xl:sticky xl:top-20 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              {game.status === "live" && (
                <span className="h-2 w-2 rounded-full bg-red-500 animate-pulse shrink-0" />
              )}
              <h2 className="text-xs font-extrabold uppercase tracking-wider truncate">
                {game.status === "live" ? "Live Play-by-Play" : "Play-by-Play"}
              </h2>
              <span className="num text-[10px] font-semibold text-[var(--text-muted)]">
                ({visiblePbp.length})
              </span>
            </div>

            <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5 text-[10px] shrink-0">
              {(["ALL", 1, 2, 3, 4] as const).map((q) => (
                <button
                  key={String(q)}
                  type="button"
                  onClick={() => setPeriodFilter(q)}
                  className={`px-1.5 py-0.5 rounded font-bold cursor-pointer ${
                    periodFilter === q
                      ? "bg-red-600 text-white"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {q === "ALL" ? "All" : `Q${q}`}
                </button>
              ))}
            </div>
          </div>

          {visiblePbp.length === 0 ? (
            <div className="p-8 text-center text-xs text-[var(--text-muted)]">
              Play-by-play updates stream here live once tip-off begins.
            </div>
          ) : (
            <div className="max-h-[680px] overflow-y-auto divide-y divide-[var(--border-subtle)] text-xs">
              {visiblePbp.map((ev) => {
                const isNew = newEventNums.has(ev.event_num);
                const teamColor =
                  ev.team_abbr === game.home_abbr
                    ? game.home_color
                    : ev.team_abbr === game.away_abbr
                      ? game.away_color
                      : "#64748b";
                return (
                  <div
                    key={ev.event_num}
                    className={`px-3.5 py-2.5 flex items-start justify-between gap-3 transition-colors duration-700 ${
                      isNew
                        ? "bg-emerald-500/15"
                        : "hover:bg-[var(--bg-subtle)]/40"
                    }`}
                  >
                    <div className="flex items-start gap-2.5 min-w-0">
                      <div className="pt-0.5 shrink-0">
                        {ev.team_abbr ? (
                          <TeamLogo abbr={ev.team_abbr} color={teamColor} size={18} />
                        ) : (
                          <span className="inline-block w-[18px] h-[18px]" />
                        )}
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 text-[10px] font-bold text-[var(--text-muted)] num">
                          <span>Q{ev.period} {ev.clock}</span>
                          {ev.team_abbr && <span>· {ev.team_abbr}</span>}
                          {isNew && (
                            <span className="px-1 py-0.2 rounded bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 text-[9px] uppercase">
                              New
                            </span>
                          )}
                        </div>
                        <div className="text-xs leading-snug text-[var(--text-primary)] mt-0.5 break-words">
                          {ev.description}
                        </div>
                      </div>
                    </div>

                    <div className="text-right shrink-0 num">
                      <div className="text-xs font-extrabold">
                        {ev.away_score}-{ev.home_score}
                      </div>
                      <div className="text-[10px] text-[var(--text-muted)]">
                        {game.home_abbr} {fmtPct(ev.home_win_prob, 0)}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
