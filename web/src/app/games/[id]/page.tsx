"use client";

import React, { use, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { ShotChartSVG } from "@/components/ShotChartSVG";
import { TeamLogo } from "@/components/TeamLogo";
import { api, fmtPct, fmtSigned, formatGameDate, formatStatusText, getTodayEtIso } from "@/lib/api";
import { filterMonotonicWinProb } from "@/lib/gameUtils";
import type { BoxScoreTeam, GameDetailResponse, PbpEvent } from "@/lib/types";

function BoxScoreTable({ team, color }: { team: BoxScoreTeam; color: string }) {
  const starters = team.players.filter((p) => p.starter);
  const bench = team.players.filter((p) => !p.starter);
  const ts = team.team_stats;

  const renderGroup = (label: string, list: typeof team.players) => (
    <>
      <tr className="bg-[var(--bg-subtle)] border-y border-[var(--border-subtle)]">
        <td
          colSpan={14}
          className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]"
        >
          {label}
        </td>
      </tr>
      {list.map((p) => (
        <tr
          key={p.player_id}
          className="group even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
        >
          <td className="px-2 py-1 whitespace-nowrap sticky left-0 z-10 bg-[var(--bg-surface)] group-even:bg-[var(--bg-zebra)] group-hover:bg-[var(--bg-subtle)] border-r border-[var(--border-subtle)]/70 sm:border-r-0 max-w-[136px] sm:max-w-none truncate">
            <Link
              href={`/players/${p.player_id}`}
              className="font-semibold text-[var(--accent)] hover:underline"
            >
              {p.name}
            </Link>
            {p.position && (
              <span className="ml-1.5 text-[10px] text-[var(--text-muted)]">{p.position}</span>
            )}
          </td>
          <td className="px-1.5 py-1 text-right num text-[var(--text-secondary)]">{p.minutes}</td>
          <td className="px-1.5 py-1 text-right num font-bold">{p.pts}</td>
          <td className="px-1.5 py-1 text-right num">{p.reb}</td>
          <td className="px-1.5 py-1 text-right num">{p.ast}</td>
          <td className="px-1.5 py-1 text-right num">{p.stl}</td>
          <td className="px-1.5 py-1 text-right num">{p.blk}</td>
          <td className="px-1.5 py-1 text-right num text-[var(--text-secondary)]">
            {p.fgm}-{p.fga}
          </td>
          <td className="px-1.5 py-1 text-right num text-[var(--text-secondary)]">
            {p.fg3m}-{p.fg3a}
          </td>
          <td className="px-1.5 py-1 text-right num text-[var(--text-secondary)]">
            {p.ftm}-{p.fta}
          </td>
          <td className="px-1.5 py-1 text-right num text-[var(--text-muted)]">{p.oreb}</td>
          <td className="px-1.5 py-1 text-right num text-[var(--text-muted)]">{p.tov}</td>
          <td className="px-1.5 py-1 text-right num text-[var(--text-muted)]">{p.pf}</td>
          <td
            className={`px-2 py-1 text-right num font-semibold ${
              p.plus_minus > 0
                ? "text-emerald-700 dark:text-emerald-400"
                : p.plus_minus < 0
                  ? "text-rose-700 dark:text-rose-400"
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
    <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
      <div className="px-3 py-2 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between">
        <Link
          href={`/teams/${team.abbr}`}
          className="text-xs font-bold hover:underline flex items-center gap-2"
        >
          <TeamLogo abbr={team.abbr} name={team.name} color={color} size={18} />
          <span>{team.name}</span>
          <span className="text-[var(--text-muted)] font-normal">({team.abbr})</span>
        </Link>
        <span className="num text-sm font-black">{team.score}</span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-0 text-left text-[12px]">
          <thead>
            <tr className="text-[10px] font-bold uppercase text-[var(--text-muted)] bg-[var(--bg-surface)] [&>th]:border-b [&>th]:border-[var(--border-subtle)]">
              <th className="px-2 py-1.5 sticky left-0 z-10 bg-[var(--bg-surface)] border-r border-r-[var(--border-subtle)]/70 sm:border-r-0">
                Player
              </th>
              <th className="px-1.5 py-1.5 text-right">MP</th>
              <th className="px-1.5 py-1.5 text-right">PTS</th>
              <th className="px-1.5 py-1.5 text-right">TRB</th>
              <th className="px-1.5 py-1.5 text-right">AST</th>
              <th className="px-1.5 py-1.5 text-right">STL</th>
              <th className="px-1.5 py-1.5 text-right">BLK</th>
              <th className="px-1.5 py-1.5 text-right">FG</th>
              <th className="px-1.5 py-1.5 text-right">3P</th>
              <th className="px-1.5 py-1.5 text-right">FT</th>
              <th className="px-1.5 py-1.5 text-right">ORB</th>
              <th className="px-1.5 py-1.5 text-right">TOV</th>
              <th className="px-1.5 py-1.5 text-right">PF</th>
              <th className="px-2 py-1.5 text-right">+/-</th>
            </tr>
          </thead>
          <tbody className="[&>tr>td]:border-b [&>tr>td]:border-[var(--border-subtle)]/60">
            {starters.length > 0 && renderGroup("Starters", starters)}
            {bench.length > 0 && renderGroup("Reserves", bench)}
            <tr className="bg-[var(--bg-subtle)] font-bold border-t border-[var(--border-strong)]">
              <td className="px-2 py-1.5 sticky left-0 z-10 bg-[var(--bg-subtle)] border-r border-[var(--border-subtle)]/70 sm:border-r-0">
                Team Totals
              </td>
              <td className="px-1.5 py-1.5 text-right num">240</td>
              <td className="px-1.5 py-1.5 text-right num">{team.score}</td>
              <td className="px-1.5 py-1.5 text-right num">{ts.reb}</td>
              <td className="px-1.5 py-1.5 text-right num">{ts.ast}</td>
              <td className="px-1.5 py-1.5 text-right num">{ts.stl}</td>
              <td className="px-1.5 py-1.5 text-right num">{ts.blk}</td>
              <td className="px-1.5 py-1.5 text-right num">
                {ts.fgm}-{ts.fga} ({fmtPct(ts.fg_pct, 0)})
              </td>
              <td className="px-1.5 py-1.5 text-right num">
                {ts.fg3m}-{ts.fg3a} ({fmtPct(ts.fg3_pct, 0)})
              </td>
              <td className="px-1.5 py-1.5 text-right num">
                {ts.ftm}-{ts.fta}
              </td>
              <td className="px-1.5 py-1.5 text-right num">{ts.oreb}</td>
              <td className="px-1.5 py-1.5 text-right num">{ts.tov}</td>
              <td className="px-1.5 py-1.5 text-right num">{ts.pf}</td>
              <td className="px-2 py-1.5 text-right num">—</td>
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
  const [shotPlayerFilter, setShotPlayerFilter] = useState<string>("ALL");
  const [shotPeriodFilter, setShotPeriodFilter] = useState<string>("ALL");
  const [shotMode, setShotMode] = useState<"scatter" | "heatmap">("scatter");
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
        window.setTimeout(() => setNewEventNums(new Set()), 2800);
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
        if (!res.boxscore && res.pbp.length > 0) setTab("winprob");
        else if (!res.boxscore && res.shots) setTab("shots");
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
          if (!res.boxscore && res.pbp.length > 0) setTab("winprob");
          else if (!res.boxscore && res.shots) setTab("shots");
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
    return <div className="py-8 text-xs text-[var(--text-muted)]">Loading box score...</div>;
  }
  if (error || !data) {
    return (
      <div className="space-y-2">
        <Link href="/games" className="inline-flex items-center gap-1 text-xs text-[var(--accent)] hover:underline">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Scores
        </Link>
        <div className="text-xs text-rose-600">Could not load game {id}: {error}</div>
      </div>
    );
  }

  const { game, boxscore, pbp, shots } = data;
  const maxSec = Math.max(2880, ...pbp.map((e) => e.seconds_elapsed));
  const w = 820;
  const h = 230;
  const pad = { top: 18, right: 18, bottom: 28, left: 42 };
  const xScale = (s: number) => pad.left + (s / maxSec) * (w - pad.left - pad.right);
  const yScale = (wp: number) => pad.top + (1 - wp) * (h - pad.top - pad.bottom);

  // Filter out retroactive scorekeeper edits with backward timestamps so the WP curve stays strictly monotonic
  const wpSeries = filterMonotonicWinProb(pbp);

  const pathD = wpSeries
    .map(
      (e, i) =>
        `${i === 0 ? "M" : "L"}${xScale(e.seconds_elapsed).toFixed(1)},${yScale(e.home_win_prob).toFixed(1)}`
    )
    .join(" ");

  const visiblePbp = pbp
    .filter((e) => periodFilter === "ALL" || e.period === periodFilter)
    .slice()
    .reverse();

  const shotPlayers = (() => {
    const base =
      shots && shotTeamFilter !== "ALL"
        ? shots.shots.filter((s) => s.team_abbr === shotTeamFilter)
        : shots?.shots ?? [];
    const byPlayer = new Map<number, { id: number; name: string; team: string; fgm: number; fga: number }>();
    for (const s of base) {
      const cur = byPlayer.get(s.player_id) ?? {
        id: s.player_id,
        name: s.player_name,
        team: s.team_abbr,
        fgm: 0,
        fga: 0,
      };
      cur.fga += 1;
      if (s.shot_made) cur.fgm += 1;
      byPlayer.set(s.player_id, cur);
    }
    return Array.from(byPlayer.values()).sort((a, b) => b.fga - a.fga || a.name.localeCompare(b.name));
  })();

  const filteredShots = (shots?.shots ?? []).filter((s) => {
    if (shotTeamFilter !== "ALL" && s.team_abbr !== shotTeamFilter) return false;
    if (shotPlayerFilter !== "ALL" && String(s.player_id) !== shotPlayerFilter) return false;
    if (shotPeriodFilter !== "ALL" && String(s.period) !== shotPeriodFilter) return false;
    return true;
  });
  const filteredFgm = filteredShots.filter((s) => s.shot_made).length;

  return (
    <div className="space-y-4">
      {/* Top breadcrumb & refresh */}
      <div className="flex items-center justify-between text-xs">
        <Link
          href="/games"
          className="inline-flex items-center gap-1 text-[var(--accent)] hover:underline font-medium"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Scores
        </Link>

        <div className="flex items-center gap-3">
          {game.status === "live" && (
            <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase text-red-600 dark:text-red-400">
              <span className="h-1.5 w-1.5 rounded-full bg-red-600 animate-pulse" />
              Live
            </span>
          )}
          <button
            type="button"
            onClick={() => void fetchLatest(true)}
            disabled={refreshing}
            className="inline-flex items-center gap-1 px-2 py-0.5 border border-[var(--border-subtle)] text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3 h-3 ${refreshing ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Compact Classic Scoreboard Header */}
      <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 sm:px-4 py-3">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 sm:gap-4">
          {/* Matchup & Scores */}
          <div className="grid grid-cols-[1fr_auto_1fr] sm:flex sm:flex-wrap items-center gap-2 sm:gap-8">
            <Link
              href={`/teams/${game.away_abbr}`}
              className="flex flex-col sm:flex-row items-center gap-1 sm:gap-2.5 group text-center sm:text-left"
            >
              <TeamLogo abbr={game.away_abbr} name={game.away_name} color={game.away_color} size={36} />
              <div>
                <div className="text-xs sm:text-sm font-bold leading-tight group-hover:underline">
                  <span className="hidden sm:inline">{game.away_name}</span>
                  <span className="sm:hidden">{game.away_abbr}</span>
                </div>
                <div className="text-[10px] sm:text-[11px] text-[var(--text-muted)] num">
                  {game.away_record}
                </div>
              </div>
              <span
                className={`num text-2xl sm:text-3xl font-black sm:ml-2 px-1 transition-colors duration-500 ${
                  scoreFlash[id]?.away ? "bg-emerald-500/25 text-emerald-700 dark:text-emerald-300" : ""
                }`}
              >
                {game.away_score !== null ? game.away_score : fmtPct(game.away_win_prob, 0)}
              </span>
            </Link>

            <div className="text-center border-x border-[var(--border-subtle)] px-2.5 sm:px-4">
              <div
                className={`text-[11px] sm:text-xs font-extrabold uppercase ${
                  game.status === "live"
                    ? "text-red-600 dark:text-red-400"
                    : "text-[var(--text-primary)]"
                }`}
              >
                {formatStatusText(boxscore?.status_text) || game.status.toUpperCase()}
              </div>
              <div className="text-[10px] sm:text-[11px] text-[var(--text-muted)] num">
                {game.game_date === getTodayEtIso()
                  ? `Today · ${formatGameDate(game.game_date)}`
                  : formatGameDate(game.game_date)}
              </div>
              {(game.spread || game.over_under != null) && (
                <div className="text-[10px] sm:text-[10.5px] text-[var(--text-secondary)] num font-semibold mt-0.5">
                  {game.spread ?? ""}
                  {game.spread && game.over_under != null ? " · " : ""}
                  {game.over_under != null ? `O/U ${game.over_under.toFixed(1)}` : ""}
                </div>
              )}
            </div>

            <Link
              href={`/teams/${game.home_abbr}`}
              className="flex flex-col-reverse sm:flex-row items-center gap-1 sm:gap-2.5 group text-center sm:text-left"
            >
              <span
                className={`num text-2xl sm:text-3xl font-black sm:mr-2 px-1 transition-colors duration-500 ${
                  scoreFlash[id]?.home ? "bg-emerald-500/25 text-emerald-700 dark:text-emerald-300" : ""
                }`}
              >
                {game.home_score !== null ? game.home_score : fmtPct(game.home_win_prob, 0)}
              </span>
              <div>
                <div className="text-xs sm:text-sm font-bold leading-tight group-hover:underline">
                  <span className="hidden sm:inline">{game.home_name}</span>
                  <span className="sm:hidden">{game.home_abbr}</span>
                </div>
                <div className="text-[10px] sm:text-[11px] text-[var(--text-muted)] num">
                  {game.home_record}
                </div>
              </div>
              <TeamLogo abbr={game.home_abbr} name={game.home_name} color={game.home_color} size={36} />
            </Link>
          </div>

          {/* Inline Quarter Linescore */}
          {boxscore && boxscore.away.periods.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full sm:w-auto border border-[var(--border-subtle)] text-[11px] text-center border-collapse shrink-0">
              <thead>
                <tr className="bg-[var(--bg-subtle)] border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  <th className="px-2.5 py-1 text-left">Team</th>
                  {boxscore.away.periods.map((p) => (
                    <th key={p.period} className="px-2 py-1 num">
                      {p.period <= 4 ? `Q${p.period}` : `OT${p.period - 4}`}
                    </th>
                  ))}
                  <th className="px-2.5 py-1 text-[var(--text-primary)]">T</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)] num">
                <tr>
                  <td className="px-2.5 py-1 text-left font-bold">{game.away_abbr}</td>
                  {boxscore.away.periods.map((p) => (
                    <td key={p.period} className="px-2 py-1 text-[var(--text-secondary)]">
                      {p.score}
                    </td>
                  ))}
                  <td className="px-2.5 py-1 font-black">{boxscore.away.score}</td>
                </tr>
                <tr>
                  <td className="px-2.5 py-1 text-left font-bold">{game.home_abbr}</td>
                  {boxscore.home.periods.map((p) => (
                    <td key={p.period} className="px-2 py-1 text-[var(--text-secondary)]">
                      {p.score}
                    </td>
                  ))}
                  <td className="px-2.5 py-1 font-black">{boxscore.home.score}</td>
                </tr>
              </tbody>
            </table>
            </div>
          )}
        </div>
      </div>

      {/* Split Layout: Main (8 cols) | Sticky Live Play-by-Play (4 cols) */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        <div className="xl:col-span-8 space-y-4 min-w-0">
          {/* Underline Tabs */}
          <div className="flex items-center gap-5 border-b border-[var(--border-subtle)]">
            {(
              [
                { id: "boxscore", label: "Box Score" },
                { id: "winprob", label: "Win Probability" },
                { id: "shots", label: "Shot Chart" },
              ] as const
            ).map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`pb-2 text-xs font-bold border-b-2 transition-colors cursor-pointer ${
                  tab === t.id
                    ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                    : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {tab === "boxscore" && (
            <div className="space-y-4">
              {!boxscore ? (
                <div className="border border-[var(--border-subtle)] p-6 text-xs text-[var(--text-muted)]">
                  Box score populates at tip-off.
                </div>
              ) : (
                <>
                  <BoxScoreTable team={boxscore.away} color={game.away_color} />
                  <BoxScoreTable team={boxscore.home} color={game.home_color} />

                  {/* Compact Classic Team Comparison Table */}
                  <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
                    <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[11px] font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                      Team Comparison
                    </div>
                    <table className="w-full border-collapse text-[12px]">
                      <thead>
                        <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                          <th className="px-3 py-1.5 text-left">Category</th>
                          <th className="px-3 py-1.5 text-right">{game.away_abbr}</th>
                          <th className="px-3 py-1.5 text-right">{game.home_abbr}</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
                        {[
                          {
                            label: "Field Goals",
                            a: `${boxscore.away.team_stats.fgm}-${boxscore.away.team_stats.fga} (${fmtPct(boxscore.away.team_stats.fg_pct)})`,
                            h: `${boxscore.home.team_stats.fgm}-${boxscore.home.team_stats.fga} (${fmtPct(boxscore.home.team_stats.fg_pct)})`,
                            aWin: boxscore.away.team_stats.fg_pct > boxscore.home.team_stats.fg_pct,
                            hWin: boxscore.home.team_stats.fg_pct > boxscore.away.team_stats.fg_pct,
                          },
                          {
                            label: "3-Pointers",
                            a: `${boxscore.away.team_stats.fg3m}-${boxscore.away.team_stats.fg3a} (${fmtPct(boxscore.away.team_stats.fg3_pct)})`,
                            h: `${boxscore.home.team_stats.fg3m}-${boxscore.home.team_stats.fg3a} (${fmtPct(boxscore.home.team_stats.fg3_pct)})`,
                            aWin: boxscore.away.team_stats.fg3_pct > boxscore.home.team_stats.fg3_pct,
                            hWin: boxscore.home.team_stats.fg3_pct > boxscore.away.team_stats.fg3_pct,
                          },
                          {
                            label: "Free Throws",
                            a: `${boxscore.away.team_stats.ftm}-${boxscore.away.team_stats.fta} (${fmtPct(boxscore.away.team_stats.ft_pct)})`,
                            h: `${boxscore.home.team_stats.ftm}-${boxscore.home.team_stats.fta} (${fmtPct(boxscore.home.team_stats.ft_pct)})`,
                            aWin: boxscore.away.team_stats.ft_pct > boxscore.home.team_stats.ft_pct,
                            hWin: boxscore.home.team_stats.ft_pct > boxscore.away.team_stats.ft_pct,
                          },
                          {
                            label: "Rebounds (ORB)",
                            a: `${boxscore.away.team_stats.reb} (${boxscore.away.team_stats.oreb})`,
                            h: `${boxscore.home.team_stats.reb} (${boxscore.home.team_stats.oreb})`,
                            aWin: boxscore.away.team_stats.reb > boxscore.home.team_stats.reb,
                            hWin: boxscore.home.team_stats.reb > boxscore.away.team_stats.reb,
                          },
                          {
                            label: "Assists",
                            a: String(boxscore.away.team_stats.ast),
                            h: String(boxscore.home.team_stats.ast),
                            aWin: boxscore.away.team_stats.ast > boxscore.home.team_stats.ast,
                            hWin: boxscore.home.team_stats.ast > boxscore.away.team_stats.ast,
                          },
                          {
                            label: "Turnovers",
                            a: String(boxscore.away.team_stats.tov),
                            h: String(boxscore.home.team_stats.tov),
                            aWin: boxscore.away.team_stats.tov < boxscore.home.team_stats.tov,
                            hWin: boxscore.home.team_stats.tov < boxscore.away.team_stats.tov,
                          },
                          {
                            label: "Points in Paint",
                            a: String(boxscore.away.team_stats.pts_in_paint),
                            h: String(boxscore.home.team_stats.pts_in_paint),
                            aWin: boxscore.away.team_stats.pts_in_paint > boxscore.home.team_stats.pts_in_paint,
                            hWin: boxscore.home.team_stats.pts_in_paint > boxscore.away.team_stats.pts_in_paint,
                          },
                          {
                            label: "Bench Points",
                            a: String(boxscore.away.team_stats.bench_pts),
                            h: String(boxscore.home.team_stats.bench_pts),
                            aWin: boxscore.away.team_stats.bench_pts > boxscore.home.team_stats.bench_pts,
                            hWin: boxscore.home.team_stats.bench_pts > boxscore.away.team_stats.bench_pts,
                          },
                        ].map((row) => (
                          <tr key={row.label} className="even:bg-[var(--bg-zebra)]">
                            <td className="px-3 py-1 text-[var(--text-secondary)]">{row.label}</td>
                            <td className={`px-3 py-1 text-right ${row.aWin ? "font-bold" : ""}`}>
                              {row.a}
                            </td>
                            <td className={`px-3 py-1 text-right ${row.hWin ? "font-bold" : ""}`}>
                              {row.h}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </div>
          )}

          {tab === "winprob" && (
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                <div className="text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                  Win Probability ({game.home_abbr} Home)
                </div>
                {hoveredEv && (
                  <div className="text-xs num text-[var(--text-secondary)]">
                    Q{hoveredEv.period} {hoveredEv.clock} · {game.away_abbr} {hoveredEv.away_score}-
                    {hoveredEv.home_score} {game.home_abbr} ·{" "}
                    <strong>
                      {game.home_abbr} {fmtPct(hoveredEv.home_win_prob, 1)}
                    </strong>
                  </div>
                )}
              </div>

              {pbp.length === 0 ? (
                <div className="py-10 text-center text-xs text-[var(--text-muted)]">
                  Available once play-by-play begins.
                </div>
              ) : (
                <div className="w-full overflow-x-auto">
                  <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-auto max-h-[260px]">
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
                            className="fill-[var(--text-muted)] text-[10px]"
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
                      strokeDasharray="3 3"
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
                      strokeWidth={2}
                      strokeLinejoin="round"
                    />
                    {wpSeries.map((ev) => (
                      <circle
                        key={ev.event_num}
                        cx={xScale(ev.seconds_elapsed)}
                        cy={yScale(ev.home_win_prob)}
                        r={hoveredEv?.event_num === ev.event_num ? 4.5 : 2.5}
                        fill={hoveredEv?.event_num === ev.event_num ? "var(--accent)" : "transparent"}
                        onMouseEnter={() => setHoveredEv(ev)}
                        className="cursor-pointer"
                      />
                    ))}
                  </svg>
                </div>
              )}
            </div>
          )}

          {tab === "shots" && (
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
              {!shots || shots.shots.length === 0 ? (
                <div className="py-8 text-center text-xs text-[var(--text-muted)]">
                  Shot coordinates available for ingested games.
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-bold uppercase tracking-wider text-[var(--text-secondary)] num">
                      {filteredFgm}/{filteredShots.length} FG (
                      {filteredShots.length > 0
                        ? fmtPct(filteredFgm / filteredShots.length)
                        : "0.0%"}
                      )
                    </span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {["ALL", game.away_abbr, game.home_abbr].map((tm) => (
                        <button
                          key={tm}
                          type="button"
                          onClick={() => {
                            setShotTeamFilter(tm);
                            setShotPlayerFilter("ALL");
                          }}
                          className={`px-2 py-0.5 border text-[11px] font-semibold cursor-pointer ${
                            shotTeamFilter === tm
                              ? "border-[var(--text-primary)] bg-[var(--text-primary)] text-[var(--bg-canvas)]"
                              : "border-[var(--border-subtle)] text-[var(--text-secondary)]"
                          }`}
                        >
                          {tm === "ALL" ? "Both" : tm}
                        </button>
                      ))}

                      <select
                        aria-label="Filter game shots by player"
                        value={shotPlayerFilter}
                        onChange={(e) => setShotPlayerFilter(e.target.value)}
                        className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[11px]"
                      >
                        <option value="ALL">All Players</option>
                        {shotPlayers.map((p) => (
                          <option key={p.id} value={String(p.id)}>
                            {p.name} ({p.team} · {p.fgm}/{p.fga})
                          </option>
                        ))}
                      </select>

                      <select
                        aria-label="Filter game shots by quarter"
                        value={shotPeriodFilter}
                        onChange={(e) => setShotPeriodFilter(e.target.value)}
                        className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[11px]"
                      >
                        <option value="ALL">All Q</option>
                        <option value="1">Q1</option>
                        <option value="2">Q2</option>
                        <option value="3">Q3</option>
                        <option value="4">Q4</option>
                      </select>

                      {(["scatter", "heatmap"] as const).map((m) => (
                        <button
                          key={m}
                          type="button"
                          onClick={() => setShotMode(m)}
                          className={`px-2 py-0.5 border text-[11px] font-semibold cursor-pointer ${
                            shotMode === m
                              ? "border-[var(--text-primary)] bg-[var(--text-primary)] text-[var(--bg-canvas)]"
                              : "border-[var(--border-subtle)] text-[var(--text-secondary)]"
                          }`}
                        >
                          {m === "scatter" ? "Make / Miss" : "Heatmap"}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div className="max-w-xl mx-auto">
                    <ShotChartSVG shots={filteredShots} zones={shots.zones} mode={shotMode} />
                  </div>
                </>
              )}
            </div>
          )}
        </div>

        {/* Right Sticky Dense Play-by-Play Table */}
        <aside className="xl:col-span-4 xl:sticky xl:top-14 border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
          <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              {game.status === "live" && (
                <span className="h-1.5 w-1.5 rounded-full bg-red-600 animate-pulse" />
              )}
              <h2 className="text-[11px] font-bold uppercase tracking-wider">
                Play-by-Play ({visiblePbp.length})
              </h2>
            </div>

            <div className="flex items-center gap-0.5 text-[10px]">
              {(["ALL", 1, 2, 3, 4] as const).map((q) => (
                <button
                  key={String(q)}
                  type="button"
                  onClick={() => setPeriodFilter(q)}
                  className={`px-1.5 py-0.5 border font-bold cursor-pointer ${
                    periodFilter === q
                      ? "border-[var(--text-primary)] bg-[var(--text-primary)] text-[var(--bg-canvas)]"
                      : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {q === "ALL" ? "All" : `Q${q}`}
                </button>
              ))}
            </div>
          </div>

          {visiblePbp.length === 0 ? (
            <div className="p-6 text-center text-xs text-[var(--text-muted)]">
              No plays yet.
            </div>
          ) : (
            <div className="max-h-[680px] overflow-y-auto">
              <table className="w-full border-collapse text-[11.5px]">
                <thead>
                  <tr className="sticky top-0 bg-[var(--bg-surface)] border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                    <th className="px-2 py-1 text-left">Time</th>
                    <th className="px-1 py-1 text-left">Play</th>
                    <th className="px-2 py-1 text-right">Score</th>
                  </tr>
                </thead>
                <tbody className="[&>tr>td]:border-b [&>tr>td]:border-[var(--border-subtle)]/60">
                  {visiblePbp.map((ev) => {
                    const isNew = newEventNums.has(ev.event_num);
                    return (
                      <tr
                        key={ev.event_num}
                        className={`transition-colors duration-700 ${
                          isNew
                            ? "bg-emerald-500/20"
                            : "even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
                        }`}
                      >
                        <td className="px-2 py-1.5 align-top whitespace-nowrap num text-[11px] text-[var(--text-muted)]">
                          Q{ev.period} {ev.clock}
                        </td>
                        <td className="px-1.5 py-1.5 align-top leading-snug">
                          {ev.team_abbr && (
                            <>
                              <span className="inline-block font-bold text-[10.5px] text-[var(--text-secondary)] mr-1.5">
                                {ev.team_abbr}
                              </span>{" "}
                            </>
                          )}
                          <span>{ev.description}</span>
                        </td>
                        <td className="px-2 py-1.5 align-top text-right whitespace-nowrap num font-bold">
                          {ev.away_score}-{ev.home_score}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
