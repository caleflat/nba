"use client";

import React, { use, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { PlayerAvatar } from "@/components/PlayerAvatar";
import { ShotChartSVG } from "@/components/ShotChartSVG";
import { TeamLogo } from "@/components/TeamLogo";
import { api, fmtPct, fmtSigned, formatGameDate, formatStatusText, getTodayEtIso } from "@/lib/api";
import type {
  InjuriesResponse,
  InjuryEntry,
  Lineup,
  PlayerStat,
  ShotChartResponse,
  StandingRow,
  StandingsResponse,
  TeamDetailResponse,
} from "@/lib/types";

type RosterMode = "per_game" | "totals" | "per_36";
type RosterSortKey =
  | "mpg"
  | "gp"
  | "ppg"
  | "rpg"
  | "apg"
  | "spg"
  | "bpg"
  | "fg3m_pg"
  | "fg_pct"
  | "fg3_pct"
  | "ft_pct"
  | "ts_pct"
  | "usg_pct"
  | "plus_minus_pg";
type LineupSortKey = "minutes" | "possessions" | "off_rating" | "def_rating" | "net_rating";

function rankInLeague(
  rows: StandingRow[],
  teamId: number,
  getVal: (r: StandingRow) => number,
  desc: boolean
): number | null {
  if (!rows.length) return null;
  const sorted = [...rows].sort((a, b) =>
    desc ? getVal(b) - getVal(a) : getVal(a) - getVal(b)
  );
  let prev: number | null = null;
  let rk = 1;
  for (let i = 0; i < sorted.length; i++) {
    const v = getVal(sorted[i]);
    if (prev === null || v !== prev) {
      rk = i + 1;
      prev = v;
    }
    if (sorted[i].team_id === teamId) return rk;
  }
  return null;
}

export default function TeamHubPage({
  params,
}: {
  params: Promise<{ abbr: string }>;
}) {
  const { abbr } = use(params);
  const router = useRouter();
  const { season, meta, scoreboard } = useAppContext();
  const upperAbbr = abbr.toUpperCase();

  const initialCached = api.peekTeamDetail(abbr, { season });
  const [data, setData] = useState<TeamDetailResponse | null>(() => initialCached);
  const [standings, setStandings] = useState<StandingsResponse | null>(() =>
    api.peekStandings({ season })
  );
  const [teamInjuries, setTeamInjuries] = useState<InjuryEntry[]>(() =>
    api.peekInjuries({ team: upperAbbr })?.injuries ?? []
  );
  const [shots, setShots] = useState<ShotChartResponse | null>(() =>
    api.peekShots({ season, team: upperAbbr, limit: 2500 })
  );
  const [tab, setTab] = useState<"roster" | "schedule" | "shots" | "lineups">("roster");
  const [rosterMode, setRosterMode] = useState<RosterMode>("per_game");
  const [rosterSort, setRosterSort] = useState<RosterSortKey>("ppg");
  const [rosterDesc, setRosterDesc] = useState(true);
  const [shotMode, setShotMode] = useState<"heatmap" | "scatter">("heatmap");
  const [shotPlayerId, setShotPlayerId] = useState<string>("");
  const [shotPeriod, setShotPeriod] = useState<string>("");
  const [lineupSort, setLineupSort] = useState<LineupSortKey>("possessions");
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

    const cachedStandings = api.peekStandings({ season });
    if (cachedStandings) {
      setStandings(cachedStandings);
    } else {
      api
        .getStandings({ season })
        .then((st) => {
          if (!cancelled) setStandings(st);
        })
        .catch(() => {});
    }

    api
      .getInjuries({ team: upperAbbr })
      .then((res: InjuriesResponse) => {
        if (!cancelled) setTeamInjuries(res.injuries);
      })
      .catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [abbr, upperAbbr, season]);

  useEffect(() => {
    setShotPlayerId("");
    setShotPeriod("");
  }, [upperAbbr, season]);

  useEffect(() => {
    if (tab !== "shots") return;
    let cancelled = false;
    api
      .getShots({
        season,
        team: upperAbbr,
        player_id: shotPlayerId ? Number(shotPlayerId) : undefined,
        period: shotPeriod ? Number(shotPeriod) : undefined,
        limit: 2500,
      })
      .then((res) => {
        if (!cancelled) setShots(res);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [tab, upperAbbr, season, shotPlayerId, shotPeriod]);

  const leagueRanks = useMemo(() => {
    if (!standings || !data) return null;
    const all = [...standings.east, ...standings.west];
    const tid = data.standing.team_id;
    return {
      ppg: rankInLeague(all, tid, (r) => r.ppg, true),
      oppg: rankInLeague(all, tid, (r) => r.oppg, false),
      diff: rankInLeague(all, tid, (r) => r.diff, true),
      off: rankInLeague(all, tid, (r) => r.off_rtg, true),
      def: rankInLeague(all, tid, (r) => r.def_rtg, false),
      net: rankInLeague(all, tid, (r) => r.net_rtg, true),
      pace: rankInLeague(all, tid, (r) => r.pace, true),
    };
  }, [standings, data]);

  const liveGame = useMemo(() => {
    if (!scoreboard || season !== (meta?.current_season ?? "2026-27")) return null;
    return (
      scoreboard.games.find(
        (g) => g.home_abbr === upperAbbr || g.away_abbr === upperAbbr
      ) ?? null
    );
  }, [scoreboard, upperAbbr, season, meta?.current_season]);

  const teamLeaders = useMemo(() => {
    if (!data || data.roster.length === 0) return [];
    const qualified = data.roster.filter((p) => p.gp >= Math.min(5, Math.max(1, Math.floor(data.standing.gp * 0.25))));
    const pool = qualified.length > 0 ? qualified : data.roster;
    const pick = (fn: (p: PlayerStat) => number) =>
      [...pool].sort((a, b) => fn(b) - fn(a))[0];

    const ptsL = pick((p) => p.ppg);
    const rebL = pick((p) => p.rpg);
    const astL = pick((p) => p.apg);
    const stlL = pick((p) => p.spg);
    const blkL = pick((p) => p.bpg);

    return [
      { label: "Points", player: ptsL, val: `${ptsL.ppg.toFixed(1)}`, unit: "PPG", sub: `${fmtPct(ptsL.ts_pct)} TS` },
      { label: "Rebounds", player: rebL, val: `${rebL.rpg.toFixed(1)}`, unit: "RPG", sub: `${rebL.oreb_pg.toFixed(1)} OREB` },
      { label: "Assists", player: astL, val: `${astL.apg.toFixed(1)}`, unit: "APG", sub: `${astL.tov_pg.toFixed(1)} TOV` },
      { label: "Steals", player: stlL, val: `${stlL.spg.toFixed(1)}`, unit: "SPG", sub: `${stlL.mpg.toFixed(1)} MPG` },
      { label: "Blocks", player: blkL, val: `${blkL.bpg.toFixed(1)}`, unit: "BPG", sub: `${blkL.mpg.toFixed(1)} MPG` },
    ];
  }, [data]);

  const injuryByPlayerId = useMemo(() => {
    const map = new Map<number, InjuryEntry>();
    for (const inj of teamInjuries) {
      if (inj.player_id) map.set(inj.player_id, inj);
    }
    return map;
  }, [teamInjuries]);

  const sortedRoster = useMemo(() => {
    if (!data) return [];
    const scale = (p: PlayerStat, key: RosterSortKey): number => {
      if (rosterMode === "totals") {
        if (key === "mpg") return p.minutes;
        if (key === "ppg") return p.pts_total;
        if (key === "rpg") return p.reb_total;
        if (key === "apg") return p.ast_total;
        if (key === "spg") return p.stl_total;
        if (key === "bpg") return p.blk_total;
        if (key === "fg3m_pg") return p.fg3m_total;
      } else if (rosterMode === "per_36") {
        const factor = p.mpg > 0 ? 36 / p.mpg : 0;
        if (key === "ppg" || key === "rpg" || key === "apg" || key === "spg" || key === "bpg" || key === "fg3m_pg") {
          return (p[key] as number) * factor;
        }
      }
      return Number(p[key] ?? 0);
    };

    return [...data.roster].sort((a, b) => {
      const av = scale(a, rosterSort);
      const bv = scale(b, rosterSort);
      return rosterDesc ? bv - av : av - bv;
    });
  }, [data, rosterMode, rosterSort, rosterDesc]);

  const sortedLineups = useMemo(() => {
    if (!data) return [];
    return [...data.top_lineups].sort((a: Lineup, b: Lineup) => {
      if (lineupSort === "def_rating") return a.def_rating - b.def_rating;
      return b[lineupSort] - a[lineupSort];
    });
  }, [data, lineupSort]);

  const toggleRosterSort = (key: RosterSortKey) => {
    if (rosterSort === key) {
      setRosterDesc((d) => !d);
    } else {
      setRosterSort(key);
      setRosterDesc(true);
    }
  };

  const fmtRosterNum = (p: PlayerStat, pgVal: number, totalVal: number) => {
    if (rosterMode === "totals") return String(totalVal);
    if (rosterMode === "per_36") {
      return p.mpg > 0 ? ((pgVal * 36) / p.mpg).toFixed(1) : "0.0";
    }
    return pgVal.toFixed(1);
  };

  if (loading) {
    return <div className="py-8 text-xs text-[var(--text-muted)]">Loading team...</div>;
  }
  if (error || !data) {
    return (
      <div className="space-y-2">
        <Link
          href="/standings"
          className="inline-flex items-center gap-1 text-xs text-[var(--accent)] hover:underline"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Standings
        </Link>
        <div className="text-xs text-rose-600">{error}</div>
      </div>
    );
  }

  const s = data.standing;
  const recentForm = [...data.recent_games]
    .slice(0, 10)
    .reverse()
    .map((g) => {
      const isHome = g.home_abbr === s.abbr;
      const my = isHome ? g.home_score : g.away_score;
      const opp = isHome ? g.away_score : g.home_score;
      const won = my !== null && opp !== null && my > opp;
      return { game_id: g.game_id, won, opp: isHome ? `vs ${g.away_abbr}` : `@ ${g.home_abbr}`, score: `${my}-${opp}` };
    });

  return (
    <div className="space-y-4">
      {/* Top Bar: Back + 30-Team Quick Switcher */}
      <div className="flex items-center justify-between gap-3">
        <Link
          href="/standings"
          className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Standings
        </Link>

        {meta && meta.teams.length > 0 && (
          <select
            aria-label="Switch team"
            value={s.abbr}
            onChange={(e) => router.push(`/teams/${e.target.value}`)}
            className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-xs font-medium"
          >
            {meta.teams.map((tm) => (
              <option key={tm.abbr} value={tm.abbr}>
                {tm.abbr} — {tm.name}
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Team Header with League Ranks + Live/Tonight Strip */}
      <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div className="p-4 flex flex-col xl:flex-row xl:items-center justify-between gap-4">
          <div className="flex items-start sm:items-center gap-4">
            <TeamLogo abbr={s.abbr} name={s.name} color={s.primary_color} size={56} />
            <div>
              <div className="flex flex-wrap items-baseline gap-2.5">
                <h1 className="text-xl sm:text-2xl font-black tracking-tight">
                  {season} {s.name}
                </h1>
                <span className="text-xs font-semibold text-[var(--text-muted)]">
                  {s.division} Division
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-xs text-[var(--text-secondary)] mt-1 num">
                <strong className="text-[var(--text-primary)]">
                  {s.wins}-{s.losses}
                </strong>
                <span>
                  #{s.seed} {s.conference}
                </span>
                <span>· Home {s.home_record}</span>
                <span>· Away {s.away_record}</span>
                <span>· Conf {s.conf_record}</span>
                <span>· L10 {s.last_10}</span>
                <span>· STRK {s.streak}</span>
              </div>

              {recentForm.length > 0 && (
                <div className="flex items-center gap-1 mt-2">
                  <span className="text-[10px] font-bold uppercase text-[var(--text-muted)] mr-1">
                    Form
                  </span>
                  {recentForm.map((f) => (
                    <Link
                      key={f.game_id}
                      href={`/games/${f.game_id}`}
                      title={`${f.won ? "W" : "L"} ${f.score} (${f.opp})`}
                      className={`w-4 h-4 text-[10px] font-bold flex items-center justify-center ${
                        f.won
                          ? "bg-emerald-700 text-white dark:bg-emerald-600"
                          : "bg-rose-700 text-white dark:bg-rose-600"
                      }`}
                    >
                      {f.won ? "W" : "L"}
                    </Link>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="overflow-x-auto shrink-0">
            <table className="border border-[var(--border-subtle)] text-center text-xs border-collapse">
              <thead>
                <tr className="bg-[var(--bg-subtle)] border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  <th className="px-2.5 py-1">PS/G</th>
                  <th className="px-2.5 py-1">PA/G</th>
                  <th className="px-2.5 py-1">DIFF</th>
                  <th className="px-2.5 py-1">ORtg</th>
                  <th className="px-2.5 py-1">DRtg</th>
                  <th className="px-2.5 py-1">Net</th>
                  <th className="px-2.5 py-1">Pace</th>
                </tr>
              </thead>
              <tbody className="num">
                <tr className="font-black text-sm">
                  <td className="px-2.5 pt-1.5 pb-0.5">{s.ppg.toFixed(1)}</td>
                  <td className="px-2.5 pt-1.5 pb-0.5">{s.oppg.toFixed(1)}</td>
                  <td
                    className={`px-2.5 pt-1.5 pb-0.5 ${
                      s.diff > 0
                        ? "text-emerald-700 dark:text-emerald-400"
                        : s.diff < 0
                          ? "text-rose-700 dark:text-rose-400"
                          : ""
                    }`}
                  >
                    {fmtSigned(s.diff)}
                  </td>
                  <td className="px-2.5 pt-1.5 pb-0.5">{s.off_rtg.toFixed(1)}</td>
                  <td className="px-2.5 pt-1.5 pb-0.5">{s.def_rtg.toFixed(1)}</td>
                  <td
                    className={`px-2.5 pt-1.5 pb-0.5 ${
                      s.net_rtg > 0
                        ? "text-emerald-700 dark:text-emerald-400"
                        : s.net_rtg < 0
                          ? "text-rose-700 dark:text-rose-400"
                          : ""
                    }`}
                  >
                    {fmtSigned(s.net_rtg)}
                  </td>
                  <td className="px-2.5 pt-1.5 pb-0.5">{s.pace.toFixed(1)}</td>
                </tr>
                {leagueRanks && (
                  <tr className="text-[10px] text-[var(--text-muted)] font-semibold">
                    <td className="px-2.5 pb-1.5">#{leagueRanks.ppg}</td>
                    <td className="px-2.5 pb-1.5">#{leagueRanks.oppg}</td>
                    <td className="px-2.5 pb-1.5">#{leagueRanks.diff}</td>
                    <td className="px-2.5 pb-1.5">#{leagueRanks.off}</td>
                    <td className="px-2.5 pb-1.5">#{leagueRanks.def}</td>
                    <td className="px-2.5 pb-1.5">#{leagueRanks.net}</td>
                    <td className="px-2.5 pb-1.5">#{leagueRanks.pace}</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Live / Tonight Matchup Strip */}
        {liveGame && (
          <div className="px-4 py-1.5 border-t border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-2 num">
              {liveGame.status === "live" ? (
                <span className="inline-flex items-center gap-1 font-bold text-red-600 dark:text-red-400 uppercase text-[11px]">
                  <span className="h-1.5 w-1.5 rounded-full bg-red-600 animate-pulse" />
                  LIVE · {liveGame.status_text}
                </span>
              ) : (
                <span className="font-bold uppercase text-[11px] text-[var(--text-muted)]">
                  {formatStatusText(liveGame.status_text).startsWith("Today")
                    ? formatStatusText(liveGame.status_text)
                    : `Today · ${formatStatusText(liveGame.status_text)}`}
                </span>
              )}
              <span className="font-bold">
                {liveGame.away_abbr}{" "}
                {liveGame.away_score !== null ? liveGame.away_score : `(${liveGame.away_record})`} @{" "}
                {liveGame.home_abbr}{" "}
                {liveGame.home_score !== null ? liveGame.home_score : `(${liveGame.home_record})`}
              </span>
              {liveGame.broadcast && (
                <span className="text-[11px] text-[var(--text-muted)]">· {liveGame.broadcast}</span>
              )}
            </div>
            <Link
              href={`/games/${liveGame.game_id}`}
              className="font-semibold text-[var(--accent)] hover:underline"
            >
              {liveGame.status === "live"
                ? "Open Live GameCast →"
                : liveGame.status === "final"
                  ? "Box Score →"
                  : "Game Preview →"}
            </Link>
          </div>
        )}
      </div>

      {/* Team Leaders Strip */}
      {teamLeaders.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 border border-[var(--border-subtle)] bg-[var(--bg-surface)] divide-y sm:divide-y-0 sm:divide-x divide-[var(--border-subtle)]">
          {teamLeaders.map((ld) => (
            <Link
              key={ld.label}
              href={`/players/${ld.player.player_id}`}
              className="px-3 py-2 hover:bg-[var(--bg-subtle)]/70 flex items-center gap-2.5 min-w-0"
            >
              <PlayerAvatar
                playerId={ld.player.player_id}
                name={ld.player.full_name}
                teamColor={s.primary_color}
                size={34}
              />
              <div className="min-w-0">
                <div className="text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                  {ld.label}
                </div>
                <div className="text-xs font-semibold text-[var(--accent)] truncate">
                  {ld.player.full_name}
                </div>
                <div className="text-[11px] num">
                  <strong className="text-[var(--text-primary)]">{ld.val}</strong>{" "}
                  <span className="text-[var(--text-muted)]">{ld.unit} · {ld.sub}</span>
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}

      {/* Underline Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)]">
        <div className="flex items-center gap-5">
          {(
            [
              { id: "roster", label: "Roster & Overview" },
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
          <div className="flex items-center gap-1 pb-1.5 text-[11px]">
            {(
              [
                { id: "per_game", label: "Per Game" },
                { id: "per_36", label: "Per 36" },
                { id: "totals", label: "Totals" },
              ] as const
            ).map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setRosterMode(m.id)}
                className={`px-2 py-0.5 border font-semibold cursor-pointer ${
                  rosterMode === m.id
                    ? "border-[var(--text-primary)] bg-[var(--text-primary)] text-[var(--bg-canvas)]"
                    : "border-[var(--border-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* TAB 1: ROSTER + SIDEBAR OVERVIEW */}
      {tab === "roster" && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
          <div className="xl:col-span-9 border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-x-auto">
            <table className="w-full border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  <th className="px-2.5 py-1.5">Player</th>
                  <th className="px-1.5 py-1.5">Pos</th>
                  <th className="px-1.5 py-1.5 text-right">Age</th>
                  {(
                    [
                      { key: "gp", label: "G" },
                      { key: "mpg", label: rosterMode === "totals" ? "MIN" : "MP" },
                      { key: "ppg", label: "PTS" },
                      { key: "rpg", label: "TRB" },
                      { key: "apg", label: "AST" },
                      { key: "spg", label: "STL" },
                      { key: "bpg", label: "BLK" },
                      { key: "fg3m_pg", label: "3PM" },
                      { key: "fg_pct", label: "FG%" },
                      { key: "fg3_pct", label: "3P%" },
                      { key: "ft_pct", label: "FT%" },
                      { key: "ts_pct", label: "TS%" },
                      { key: "usg_pct", label: "USG%" },
                      { key: "plus_minus_pg", label: "+/-" },
                    ] as const
                  ).map((col) => (
                    <th
                      key={col.key}
                      onClick={() => toggleRosterSort(col.key)}
                      className={`px-1.5 py-1.5 text-right cursor-pointer select-none hover:text-[var(--text-primary)] ${
                        rosterSort === col.key ? "text-[var(--text-primary)] underline" : ""
                      }`}
                    >
                      {col.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
                {sortedRoster.map((p) => (
                  <tr
                    key={p.player_id}
                    className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
                  >
                    <td className="px-2.5 py-1 whitespace-nowrap">
                      <div className="inline-flex items-center gap-2">
                        <Link
                          href={`/players/${p.player_id}`}
                          className="inline-flex items-center gap-2 font-semibold text-[var(--accent)] hover:underline"
                        >
                          <PlayerAvatar
                            playerId={p.player_id}
                            name={p.full_name}
                            teamColor={s.primary_color}
                            size={20}
                          />
                          <span>{p.full_name}</span>
                        </Link>
                        {season === (meta?.current_season ?? "2026-27") &&
                          injuryByPlayerId.has(p.player_id) && (() => {
                            const inj = injuryByPlayerId.get(p.player_id)!;
                            const isOut = inj.status.toLowerCase() === "out";
                            return (
                              <span
                                title={`${inj.status}: ${inj.injury}${inj.comment ? ` — ${inj.comment}` : ""}`}
                                className={`text-[9.5px] font-bold uppercase px-1 border ${
                                  isOut
                                    ? "border-rose-500/40 text-rose-700 dark:text-rose-400"
                                    : "border-amber-500/40 text-amber-700 dark:text-amber-400"
                                }`}
                              >
                                {isOut ? "OUT" : "DTD"}
                              </span>
                            );
                          })()}
                      </div>
                    </td>
                    <td className="px-1.5 py-1 text-[var(--text-secondary)]">{p.position}</td>
                    <td className="px-1.5 py-1 text-right text-[var(--text-muted)]">
                      {p.age ? Math.floor(p.age) : "—"}
                    </td>
                    <td className="px-1.5 py-1 text-right">{p.gp}</td>
                    <td className="px-1.5 py-1 text-right">
                      {rosterMode === "totals" ? Math.round(p.minutes) : p.mpg.toFixed(1)}
                    </td>
                    <td className="px-1.5 py-1 text-right font-bold">
                      {fmtRosterNum(p, p.ppg, p.pts_total)}
                    </td>
                    <td className="px-1.5 py-1 text-right">
                      {fmtRosterNum(p, p.rpg, p.reb_total)}
                    </td>
                    <td className="px-1.5 py-1 text-right">
                      {fmtRosterNum(p, p.apg, p.ast_total)}
                    </td>
                    <td className="px-1.5 py-1 text-right">
                      {fmtRosterNum(p, p.spg, p.stl_total)}
                    </td>
                    <td className="px-1.5 py-1 text-right">
                      {fmtRosterNum(p, p.bpg, p.blk_total)}
                    </td>
                    <td className="px-1.5 py-1 text-right">
                      {fmtRosterNum(p, p.fg3m_pg, p.fg3m_total)}
                    </td>
                    <td className="px-1.5 py-1 text-right">{fmtPct(p.fg_pct)}</td>
                    <td className="px-1.5 py-1 text-right">{fmtPct(p.fg3_pct)}</td>
                    <td className="px-1.5 py-1 text-right">{fmtPct(p.ft_pct)}</td>
                    <td className="px-1.5 py-1 text-right font-semibold">{fmtPct(p.ts_pct)}</td>
                    <td className="px-1.5 py-1 text-right text-[var(--text-secondary)]">
                      {(p.usg_pct * 100).toFixed(1)}%
                    </td>
                    <td
                      className={`px-2 py-1 text-right font-semibold ${
                        p.plus_minus_pg > 0
                          ? "text-emerald-700 dark:text-emerald-400"
                          : p.plus_minus_pg < 0
                            ? "text-rose-700 dark:text-rose-400"
                            : ""
                      }`}
                    >
                      {fmtSigned(p.plus_minus_pg)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Right Sidebar: Team Injury Report + Recent 5 + Upcoming 5 */}
          <div className="xl:col-span-3 space-y-4">
            {season === (meta?.current_season ?? "2026-27") && teamInjuries.length > 0 && (
              <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
                <div className="px-2.5 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between">
                  <h2 className="text-[11px] font-bold uppercase tracking-wider">
                    Injury Report ({teamInjuries.length})
                  </h2>
                  <Link
                    href="/injuries"
                    className="text-[10px] font-semibold text-[var(--accent)] hover:underline"
                  >
                    League →
                  </Link>
                </div>
                <div className="divide-y divide-[var(--border-subtle)]/60 text-[11.5px]">
                  {teamInjuries.map((inj) => {
                    const isOut = inj.status.toLowerCase() === "out";
                    return (
                      <div key={inj.injury_id} className="px-2.5 py-1.5">
                        <div className="flex items-center justify-between gap-2">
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
                        <div className="text-[10.5px] text-[var(--text-muted)] mt-0.5 flex items-center justify-between gap-2">
                          <span className="truncate">{inj.injury}</span>
                          {inj.return_date && (
                            <span className="num shrink-0">Ret {inj.return_date.slice(5)}</span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {[
              { title: "Last 5 Games", rows: data.recent_games.slice(0, 5) },
              { title: "Next 5 Games", rows: data.upcoming_games.slice(0, 5) },
            ].map((block) => (
              <div
                key={block.title}
                className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]"
              >
                <div className="px-2.5 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between">
                  <h2 className="text-[11px] font-bold uppercase tracking-wider">{block.title}</h2>
                  <button
                    type="button"
                    onClick={() => setTab("schedule")}
                    className="text-[10px] font-semibold text-[var(--accent)] hover:underline cursor-pointer"
                  >
                    Full →
                  </button>
                </div>
                <div className="divide-y divide-[var(--border-subtle)]/60 text-[11.5px]">
                  {block.rows.length === 0 ? (
                    <div className="p-3 text-[var(--text-muted)]">No games.</div>
                  ) : (
                    block.rows.map((g) => {
                      const isHome = g.home_abbr === s.abbr;
                      const oppAbbr = isHome ? g.away_abbr : g.home_abbr;
                      const oppColor = isHome ? g.away_color : g.home_color;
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
                          className="px-2.5 py-1.5 flex items-center justify-between gap-2 hover:bg-[var(--bg-subtle)]/70"
                        >
                          <div className="flex items-center gap-1.5 min-w-0">
                            <span className="num text-[10px] text-[var(--text-muted)] w-11 shrink-0">
                              {g.game_date === getTodayEtIso() ? "Today" : g.game_date.slice(5)}
                            </span>
                            <span className="text-[10px] text-[var(--text-muted)] w-3">
                              {isHome ? "vs" : "@"}
                            </span>
                            <TeamLogo abbr={oppAbbr} color={oppColor} size={15} />
                            <span className="font-bold text-[var(--accent)]">{oppAbbr}</span>
                          </div>
                          <span className="num whitespace-nowrap">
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
                              <span className="text-[10.5px] text-[var(--text-muted)]">
                                {fmtPct(isHome ? g.home_win_prob : g.away_win_prob, 0)}
                              </span>
                            )}
                          </span>
                        </Link>
                      );
                    })
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 2: FULL SCHEDULE */}
      {tab === "schedule" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {[
            { title: "Recent Results", games: data.recent_games },
            { title: "Upcoming Schedule", games: data.upcoming_games },
          ].map((sec) => (
            <div
              key={sec.title}
              className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]"
            >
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
                      const oppColor = isHome ? g.away_color : g.home_color;
                      const myScore = isHome ? g.home_score : g.away_score;
                      const oppScore = isHome ? g.away_score : g.home_score;
                      const won =
                        g.status === "final" &&
                        myScore !== null &&
                        oppScore !== null &&
                        myScore > oppScore;

                      return (
                        <tr
                          key={g.game_id}
                          className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
                        >
                          <td className="px-2.5 py-1.5 num text-[11px] text-[var(--text-muted)] whitespace-nowrap">
                            {formatGameDate(g.game_date).replace(`, ${g.game_date.slice(0, 4)}`, "")}
                          </td>
                          <td className="px-2 py-1.5">
                            <Link
                              href={`/games/${g.game_id}`}
                              className="inline-flex items-center gap-1.5 font-semibold text-[var(--accent)] hover:underline"
                            >
                              <span className="text-[11px] text-[var(--text-muted)] font-normal w-4">
                                {isHome ? "vs" : "@"}
                              </span>
                              <TeamLogo abbr={oppAbbr} name={oppName} color={oppColor} size={16} />
                              <span>{oppName}</span>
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
                                Win Prob {fmtPct(isHome ? g.home_win_prob : g.away_win_prob, 0)}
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

      {/* TAB 3: SHOT CHART */}
      {tab === "shots" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 mb-2 border-b border-[var(--border-subtle)]">
              <div className="text-xs num text-[var(--text-secondary)]">
                {shots ? (
                  <>
                    <strong>{shots.total_fga.toLocaleString()}</strong> FGA ·{" "}
                    <strong>{fmtPct(shots.fg_pct)}</strong> FG% ·{" "}
                    <strong>{fmtPct(shots.efg_pct)}</strong> eFG%
                  </>
                ) : (
                  "Team Shot Chart"
                )}
              </div>
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <select
                  aria-label="Filter team shot chart by player"
                  value={shotPlayerId}
                  onChange={(e) => setShotPlayerId(e.target.value)}
                  className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[11px]"
                >
                  <option value="">All Players ({s.abbr})</option>
                  {data.roster.map((p) => (
                    <option key={p.player_id} value={String(p.player_id)}>
                      {p.full_name} ({p.ppg.toFixed(1)} PPG)
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Filter team shot chart by quarter"
                  value={shotPeriod}
                  onChange={(e) => setShotPeriod(e.target.value)}
                  className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[11px]"
                >
                  <option value="">All Q</option>
                  <option value="1">Q1</option>
                  <option value="2">Q2</option>
                  <option value="3">Q3</option>
                  <option value="4">Q4</option>
                </select>
                {(["heatmap", "scatter"] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setShotMode(m)}
                    className={`px-2 py-0.5 border font-semibold cursor-pointer ${
                      shotMode === m
                        ? "border-[var(--text-primary)] bg-[var(--text-primary)] text-[var(--bg-canvas)]"
                        : "border-[var(--border-subtle)] text-[var(--text-secondary)]"
                    }`}
                  >
                    {m === "heatmap" ? "Heatmap" : "Make / Miss"}
                  </button>
                ))}
              </div>
            </div>
            {shots ? (
              <ShotChartSVG shots={shots.shots} zones={shots.zones} mode={shotMode} />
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
                  <th className="px-2 py-1.5 text-right">FGA</th>
                  <th className="px-2 py-1.5 text-right">Freq</th>
                  <th className="px-2 py-1.5 text-right">FG%</th>
                  <th className="px-2.5 py-1.5 text-right">vs Lg</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
                {(shots?.zones ?? []).map((z) => (
                  <tr key={z.zone} className="even:bg-[var(--bg-zebra)]">
                    <td className="px-2.5 py-1 font-medium">{z.zone}</td>
                    <td className="px-2 py-1 text-right text-[var(--text-secondary)]">{z.fga}</td>
                    <td className="px-2 py-1 text-right">{fmtPct(z.freq, 0)}</td>
                    <td className="px-2 py-1 text-right font-bold">{fmtPct(z.fg_pct)}</td>
                    <td
                      className={`px-2.5 py-1 text-right font-semibold ${
                        z.diff_vs_league > 0
                          ? "text-emerald-700 dark:text-emerald-400"
                          : z.diff_vs_league < 0
                            ? "text-rose-700 dark:text-rose-400"
                            : ""
                      }`}
                    >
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

      {/* TAB 4: 5-MAN LINEUPS */}
      {tab === "lineups" && (
        <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-x-auto">
          <table className="w-full border-collapse text-left text-[12px]">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                <th className="px-2.5 py-1.5">5-Man Unit</th>
                {(
                  [
                    { key: "minutes", label: "MP" },
                    { key: "possessions", label: "Poss" },
                    { key: "off_rating", label: "ORtg" },
                    { key: "def_rating", label: "DRtg" },
                    { key: "net_rating", label: "Net" },
                  ] as const
                ).map((col) => (
                  <th
                    key={col.key}
                    onClick={() => setLineupSort(col.key)}
                    className={`px-2 py-1.5 text-right cursor-pointer select-none hover:text-[var(--text-primary)] ${
                      lineupSort === col.key ? "text-[var(--text-primary)] underline" : ""
                    }`}
                  >
                    {col.label}
                  </th>
                ))}
                <th className="px-2 py-1.5 text-right">eFG%</th>
                <th className="px-2 py-1.5 text-right">TS%</th>
                <th className="px-2.5 py-1.5 text-right">Pace</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
              {sortedLineups.map((l) => (
                <tr key={l.lineup_id} className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70">
                  <td className="px-2.5 py-1.5 font-medium">{l.player_names}</td>
                  <td className="px-2 py-1.5 text-right">{l.minutes.toFixed(0)}</td>
                  <td className="px-2 py-1.5 text-right">{Math.round(l.possessions)}</td>
                  <td className="px-2 py-1.5 text-right">{l.off_rating.toFixed(1)}</td>
                  <td className="px-2 py-1.5 text-right">{l.def_rating.toFixed(1)}</td>
                  <td
                    className={`px-2 py-1.5 text-right font-bold ${
                      l.net_rating > 0
                        ? "text-emerald-700 dark:text-emerald-400"
                        : "text-rose-700 dark:text-rose-400"
                    }`}
                  >
                    {fmtSigned(l.net_rating)}
                  </td>
                  <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">
                    {l.efg_pct !== null ? fmtPct(l.efg_pct) : "—"}
                  </td>
                  <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">
                    {l.ts_pct !== null ? fmtPct(l.ts_pct) : "—"}
                  </td>
                  <td className="px-2.5 py-1.5 text-right text-[var(--text-muted)]">
                    {l.pace !== null ? l.pace.toFixed(1) : "—"}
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
