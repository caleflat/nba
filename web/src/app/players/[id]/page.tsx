"use client";

import React, { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { ShotChartSVG } from "@/components/ShotChartSVG";
import { TeamLogo } from "@/components/TeamLogo";
import { PlayerAvatar } from "@/components/PlayerAvatar";
import { api, fmtPct, fmtSigned } from "@/lib/api";
import type { PlayerMetricRank, PlayerProfileResponse, ShotChartResponse } from "@/lib/types";

function fmtOrdinal(n: number): string {
  const mod100 = n % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${n}th`;
  switch (n % 10) {
    case 1:
      return `${n}st`;
    case 2:
      return `${n}nd`;
    case 3:
      return `${n}rd`;
    default:
      return `${n}th`;
  }
}

function pctTone(pct: number): string {
  if (pct >= 85) return "text-emerald-700 dark:text-emerald-400";
  if (pct <= 15) return "text-rose-700 dark:text-rose-400";
  return "text-[var(--text-muted)]";
}

function pctTooltip(
  label: string,
  metric: PlayerMetricRank | null | undefined,
  qualified: boolean,
  minGp: number,
  minMin: number
): string | undefined {
  if (!metric) return undefined;
  const qualNote =
    minGp > 1 ? ` (≥${minGp} G, ≥${minMin} MP)` : "";
  const sampleNote = qualified ? "" : " · below min sample";
  return `${label}: Rank #${metric.rank} of ${metric.pool_size} qualified${qualNote} · ${fmtOrdinal(metric.percentile)} percentile${sampleNote}`;
}

export default function PlayerProfilePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const initialCached = api.peekPlayerProfile(id);
  const [profile, setProfile] = useState<PlayerProfileResponse | null>(() => initialCached);
  const [shotSeason, setShotSeason] = useState<string>(
    () => initialCached?.seasons?.[0]?.season ?? "2026-27"
  );
  const [shotMode, setShotMode] = useState<"heatmap" | "scatter">("heatmap");
  const [shots, setShots] = useState<ShotChartResponse | null>(() =>
    initialCached
      ? api.peekShots({
          season: initialCached.seasons?.[0]?.season ?? "2026-27",
          player_id: initialCached.player_id,
          limit: 2000,
        })
      : null
  );
  const [loading, setLoading] = useState(() => !initialCached);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const cached = api.peekPlayerProfile(id);
    if (cached) {
      setProfile(cached);
      if (cached.seasons.length > 0) setShotSeason(cached.seasons[0].season);
      setLoading(false);
    } else {
      setLoading(true);
    }
    setError(null);
    api
      .getPlayerProfile(id)
      .then((res) => {
        if (!cancelled) {
          setProfile(res);
          if (res.seasons.length > 0) setShotSeason(res.seasons[0].season);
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

  useEffect(() => {
    if (!profile) return;
    let cancelled = false;
    api
      .getShots({
        season: shotSeason,
        player_id: profile.player_id,
        limit: 2000,
      })
      .then((res) => {
        if (!cancelled) setShots(res);
      })
      .catch(() => {
        if (!cancelled) setShots(null);
      });
    return () => {
      cancelled = true;
    };
  }, [profile, shotSeason]);

  if (loading) {
    return <div className="py-8 text-xs text-[var(--text-muted)]">Loading player...</div>;
  }
  if (error || !profile) {
    return (
      <div className="space-y-2">
        <Link href="/stats" className="inline-flex items-center gap-1 text-xs text-[var(--accent)] hover:underline">
          <ArrowLeft className="w-3.5 h-3.5" /> Player Stats
        </Link>
        <div className="text-xs text-rose-600">{error}</div>
      </div>
    );
  }

  const latest = profile.seasons[0] ?? null;
  const pcts = profile.percentiles ?? null;
  const pctQual = pcts?.qualified ?? true;
  const pctMinGp = pcts?.min_gp ?? 10;
  const pctMinMin = pcts?.min_minutes ?? 100;

  const renderPctSub = (label: string, m: PlayerMetricRank | null | undefined) => {
    if (!m) {
      return <div className="text-[10px] font-medium text-[var(--text-muted)] mt-0.5">—</div>;
    }
    return (
      <div
        title={pctTooltip(label, m, pctQual, pctMinGp, pctMinMin)}
        className={`text-[10px] font-semibold mt-0.5 cursor-help ${pctTone(m.percentile)}`}
      >
        {fmtOrdinal(m.percentile)}
        {!pctQual && "*"}
      </div>
    );
  };

  return (
    <div className="space-y-4">
      <Link
        href="/stats"
        className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent)] hover:underline"
      >
        <ArrowLeft className="w-3.5 h-3.5" /> Player Stats
      </Link>

      {/* Compact Classic Player Bio Header */}
      <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <PlayerAvatar
            playerId={profile.player_id}
            name={profile.full_name}
            teamColor={profile.team_color}
            size={68}
          />
          <div>
            <h1 className="text-xl sm:text-2xl font-black tracking-tight">{profile.full_name}</h1>
            <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--text-secondary)] mt-1">
              <Link
                href={`/teams/${profile.team_abbr}`}
                className="inline-flex items-center gap-1.5 font-semibold text-[var(--accent)] hover:underline"
              >
                <TeamLogo abbr={profile.team_abbr} color={profile.team_color} size={16} />
                {profile.team_name}
              </Link>
              <span>· {profile.position}</span>
              {profile.height && <span>· {profile.height}</span>}
              {profile.weight && <span>· {profile.weight} lb</span>}
              {profile.age && <span className="num">· Age {Math.floor(profile.age)}</span>}
            </div>
          </div>
        </div>

        {latest && (
          <div className="overflow-x-auto w-full lg:w-auto shrink-0">
            <table className="w-full lg:w-auto border border-[var(--border-subtle)] text-center text-xs border-collapse">
            <thead>
              <tr className="bg-[var(--bg-subtle)] border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)] whitespace-nowrap">
                <th className="px-2 sm:px-3 py-1">PTS</th>
                <th className="px-2 sm:px-3 py-1">TRB</th>
                <th className="px-2 sm:px-3 py-1">AST</th>
                <th className="px-2 sm:px-3 py-1">TS%</th>
                <th className="px-2 sm:px-3 py-1" title="On-court Defensive Rating (lower is better)">
                  DRtg
                </th>
                <th
                  className="px-2 sm:px-3 py-1"
                  title="Team DRtg ON minus OFF from PBP stints (negative is better)"
                >
                  <span className="hidden sm:inline">Def On/Off</span>
                  <span className="sm:hidden">On/Off</span>
                </th>
              </tr>
            </thead>
            <tbody className="num font-black text-xs sm:text-sm [&>tr>td]:px-2 sm:[&>tr>td]:px-3">
              <tr>
                <td
                  className="px-3 py-1.5"
                  title={pctTooltip("PTS", pcts?.ppg, pctQual, pctMinGp, pctMinMin)}
                >
                  <div>{latest.ppg.toFixed(1)}</div>
                  {pcts && renderPctSub("PTS", pcts.ppg)}
                </td>
                <td
                  className="px-3 py-1.5"
                  title={pctTooltip("TRB", pcts?.rpg, pctQual, pctMinGp, pctMinMin)}
                >
                  <div>{latest.rpg.toFixed(1)}</div>
                  {pcts && renderPctSub("TRB", pcts.rpg)}
                </td>
                <td
                  className="px-3 py-1.5"
                  title={pctTooltip("AST", pcts?.apg, pctQual, pctMinGp, pctMinMin)}
                >
                  <div>{latest.apg.toFixed(1)}</div>
                  {pcts && renderPctSub("AST", pcts.apg)}
                </td>
                <td
                  className="px-3 py-1.5"
                  title={pctTooltip("TS%", pcts?.ts_pct, pctQual, pctMinGp, pctMinMin)}
                >
                  <div>{fmtPct(latest.ts_pct)}</div>
                  {pcts && renderPctSub("TS%", pcts.ts_pct)}
                </td>
                <td
                  className="px-3 py-1.5"
                  title={pctTooltip("DRtg", pcts?.def_rating, pctQual, pctMinGp, pctMinMin)}
                >
                  <div
                    className={
                      latest.def_rating != null && latest.def_rating <= 108
                        ? "text-emerald-700 dark:text-emerald-400"
                        : latest.def_rating != null && latest.def_rating >= 117
                          ? "text-rose-700 dark:text-rose-400"
                          : ""
                    }
                  >
                    {latest.def_rating != null ? latest.def_rating.toFixed(1) : "—"}
                  </div>
                  {pcts && renderPctSub("DRtg", pcts.def_rating)}
                </td>
                <td
                  className="px-3 py-1.5"
                  title={pctTooltip("Def On/Off", pcts?.def_on_off, pctQual, pctMinGp, pctMinMin)}
                >
                  <div
                    className={
                      latest.def_on_off != null && latest.def_on_off <= -2
                        ? "text-emerald-700 dark:text-emerald-400"
                        : latest.def_on_off != null && latest.def_on_off >= 2
                          ? "text-rose-700 dark:text-rose-400"
                          : ""
                    }
                  >
                    {latest.def_on_off != null ? fmtSigned(latest.def_on_off) : "—"}
                  </div>
                  {pcts && renderPctSub("Def On/Off", pcts.def_on_off)}
                </td>
              </tr>
            </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Per Game Career Table */}
      <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[11px] font-bold uppercase tracking-wider">
          Per Game ({profile.seasons.length} Seasons)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-[12px]">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                <th className="px-2.5 py-1.5">Season</th>
                <th className="px-2 py-1.5">Tm</th>
                <th className="px-1.5 py-1.5 text-right">G</th>
                <th className="px-1.5 py-1.5 text-right">MP</th>
                <th className="px-1.5 py-1.5 text-right">PTS</th>
                <th className="px-1.5 py-1.5 text-right">TRB</th>
                <th className="px-1.5 py-1.5 text-right">AST</th>
                <th className="px-1.5 py-1.5 text-right">STL</th>
                <th className="px-1.5 py-1.5 text-right">BLK</th>
                <th className="px-1.5 py-1.5 text-right">TOV</th>
                <th className="px-1.5 py-1.5 text-right">FG</th>
                <th className="px-1.5 py-1.5 text-right">FG%</th>
                <th className="px-1.5 py-1.5 text-right">3P</th>
                <th className="px-1.5 py-1.5 text-right">3P%</th>
                <th className="px-1.5 py-1.5 text-right">FT%</th>
                <th className="px-1.5 py-1.5 text-right">TS%</th>
                <th className="px-1.5 py-1.5 text-right" title="Offensive Rating">ORtg</th>
                <th className="px-1.5 py-1.5 text-right" title="Defensive Rating (lower is better)">DRtg</th>
                <th className="px-1.5 py-1.5 text-right" title="Defensive On/Off (negative is better)">Def On/Off</th>
                <th className="px-2.5 py-1.5 text-right">+/-</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
              {profile.seasons.map((s) => (
                <tr key={s.season} className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70">
                  <td className="px-2.5 py-1 font-bold">{s.season}</td>
                  <td className="px-2 py-1">
                    <Link
                      href={`/teams/${s.team_abbr}`}
                      className="inline-flex items-center gap-1 font-semibold text-[var(--accent)] hover:underline"
                    >
                      <TeamLogo abbr={s.team_abbr} color={s.team_color} size={14} />
                      {s.team_abbr}
                    </Link>
                  </td>
                  <td className="px-1.5 py-1 text-right">{s.gp}</td>
                  <td className="px-1.5 py-1 text-right">{s.mpg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right font-bold">{s.ppg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right">{s.rpg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right">{s.apg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right">{s.spg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right">{s.bpg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right text-[var(--text-muted)]">{s.tov_pg.toFixed(1)}</td>
                  <td className="px-1.5 py-1 text-right text-[var(--text-secondary)]">
                    {s.fgm_pg.toFixed(1)}-{s.fga_pg.toFixed(1)}
                  </td>
                  <td className="px-1.5 py-1 text-right">{fmtPct(s.fg_pct)}</td>
                  <td className="px-1.5 py-1 text-right text-[var(--text-secondary)]">
                    {s.fg3m_pg.toFixed(1)}-{s.fg3a_pg.toFixed(1)}
                  </td>
                  <td className="px-1.5 py-1 text-right">{fmtPct(s.fg3_pct)}</td>
                  <td className="px-1.5 py-1 text-right">{fmtPct(s.ft_pct)}</td>
                  <td className="px-1.5 py-1 text-right font-semibold">{fmtPct(s.ts_pct)}</td>
                  <td className="px-1.5 py-1 text-right">
                    {s.off_rating != null ? s.off_rating.toFixed(1) : "—"}
                  </td>
                  <td
                    className={`px-1.5 py-1 text-right font-semibold ${
                      s.def_rating != null && s.def_rating <= 108
                        ? "text-emerald-700 dark:text-emerald-400"
                        : s.def_rating != null && s.def_rating >= 117
                          ? "text-rose-700 dark:text-rose-400"
                          : ""
                    }`}
                  >
                    {s.def_rating != null ? s.def_rating.toFixed(1) : "—"}
                  </td>
                  <td
                    className={`px-1.5 py-1 text-right font-semibold ${
                      s.def_on_off != null && s.def_on_off <= -2
                        ? "text-emerald-700 dark:text-emerald-400"
                        : s.def_on_off != null && s.def_on_off >= 2
                          ? "text-rose-700 dark:text-rose-400"
                          : "text-[var(--text-muted)]"
                    }`}
                  >
                    {s.def_on_off != null ? fmtSigned(s.def_on_off) : "—"}
                  </td>
                  <td className="px-2.5 py-1 text-right font-semibold">{fmtSigned(s.plus_minus_pg)}</td>
                </tr>
              ))}
              {profile.career && (
                <tr className="bg-[var(--bg-subtle)] font-bold border-t border-[var(--border-strong)]">
                  <td className="px-2.5 py-1.5">{profile.career.season}</td>
                  <td className="px-2 py-1.5 text-[var(--text-muted)]">—</td>
                  <td className="px-1.5 py-1.5 text-right">{profile.career.gp}</td>
                  <td className="px-1.5 py-1.5 text-right">{profile.career.mpg.toFixed(1)}</td>
                  <td className="px-1.5 py-1.5 text-right">{profile.career.ppg.toFixed(1)}</td>
                  <td className="px-1.5 py-1.5 text-right">{profile.career.rpg.toFixed(1)}</td>
                  <td className="px-1.5 py-1.5 text-right">{profile.career.apg.toFixed(1)}</td>
                  <td className="px-1.5 py-1.5 text-right">{profile.career.spg.toFixed(1)}</td>
                  <td className="px-1.5 py-1.5 text-right">{profile.career.bpg.toFixed(1)}</td>
                  <td className="px-1.5 py-1.5 text-right">{profile.career.tov_pg.toFixed(1)}</td>
                  <td className="px-1.5 py-1.5 text-right">
                    {profile.career.fgm_pg.toFixed(1)}-{profile.career.fga_pg.toFixed(1)}
                  </td>
                  <td className="px-1.5 py-1.5 text-right">{fmtPct(profile.career.fg_pct)}</td>
                  <td className="px-1.5 py-1.5 text-right">
                    {profile.career.fg3m_pg.toFixed(1)}-{profile.career.fg3a_pg.toFixed(1)}
                  </td>
                  <td className="px-1.5 py-1.5 text-right">{fmtPct(profile.career.fg3_pct)}</td>
                  <td className="px-1.5 py-1.5 text-right">{fmtPct(profile.career.ft_pct)}</td>
                  <td className="px-1.5 py-1.5 text-right">{fmtPct(profile.career.ts_pct)}</td>
                  <td className="px-1.5 py-1.5 text-right">
                    {profile.career.off_rating != null ? profile.career.off_rating.toFixed(1) : "—"}
                  </td>
                  <td
                    className={`px-1.5 py-1.5 text-right ${
                      profile.career.def_rating != null && profile.career.def_rating <= 108
                        ? "text-emerald-700 dark:text-emerald-400"
                        : profile.career.def_rating != null && profile.career.def_rating >= 117
                          ? "text-rose-700 dark:text-rose-400"
                          : ""
                    }`}
                  >
                    {profile.career.def_rating != null ? profile.career.def_rating.toFixed(1) : "—"}
                  </td>
                  <td
                    className={`px-1.5 py-1.5 text-right ${
                      profile.career.def_on_off != null && profile.career.def_on_off <= -2
                        ? "text-emerald-700 dark:text-emerald-400"
                        : profile.career.def_on_off != null && profile.career.def_on_off >= 2
                          ? "text-rose-700 dark:text-rose-400"
                          : "text-[var(--text-muted)]"
                    }`}
                  >
                    {profile.career.def_on_off != null ? fmtSigned(profile.career.def_on_off) : "—"}
                  </td>
                  <td className="px-2.5 py-1.5 text-right">{fmtSigned(profile.career.plus_minus_pg)}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Shot Chart + Zones & Top Lineups */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2">
            <div className="text-xs font-bold uppercase tracking-wider">
              Shot Chart ({shotSeason})
              {shots && (
                <span className="ml-2 font-normal text-[var(--text-muted)] num">
                  {shots.total_fgm}/{shots.total_fga} ({fmtPct(shots.fg_pct)}) · {fmtPct(shots.efg_pct)} eFG%
                </span>
              )}
            </div>
            <div className="flex items-center gap-2 text-xs">
              <select
                value={shotSeason}
                onChange={(e) => setShotSeason(e.target.value)}
                className="num border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-0.5 text-xs"
              >
                {profile.seasons.map((s) => (
                  <option key={s.season} value={s.season}>
                    {s.season}
                  </option>
                ))}
              </select>
              {(["heatmap", "scatter"] as const).map((m) => (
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
                  {m === "heatmap" ? "Heatmap" : "Make / Miss"}
                </button>
              ))}
            </div>
          </div>

          {shots && shots.shots.length > 0 ? (
            <ShotChartSVG shots={shots.shots} zones={shots.zones} mode={shotMode} />
          ) : (
            <div className="h-64 flex items-center justify-center text-xs text-[var(--text-muted)]">
              No shots recorded for {shotSeason}.
            </div>
          )}
        </div>

        <div className="lg:col-span-5 space-y-4">
          <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
            <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[11px] font-bold uppercase tracking-wider">
              Shooting by Zone
            </div>
            <table className="w-full border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  <th className="px-2.5 py-1.5">Zone</th>
                  <th className="px-2 py-1.5 text-right">FGM-A</th>
                  <th className="px-2 py-1.5 text-right">FG%</th>
                  <th className="px-2.5 py-1.5 text-right">vs Lg</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
                {(shots?.zones ?? []).map((z) => (
                  <tr key={z.zone} className="even:bg-[var(--bg-zebra)]">
                    <td className="px-2.5 py-1 font-medium">{z.zone}</td>
                    <td className="px-2 py-1 text-right text-[var(--text-secondary)]">
                      {z.fgm}-{z.fga}
                    </td>
                    <td className="px-2 py-1 text-right font-bold">{fmtPct(z.fg_pct)}</td>
                    <td className="px-2.5 py-1 text-right font-semibold">
                      <span
                        className={
                          z.diff_vs_league > 0.015
                            ? "text-emerald-700 dark:text-emerald-400"
                            : z.diff_vs_league < -0.015
                              ? "text-rose-700 dark:text-rose-400"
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

          {profile.top_lineups.length > 0 && (
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
              <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[11px] font-bold uppercase tracking-wider">
                Most-Played 5-Man Lineups
              </div>
              <table className="w-full border-collapse text-left text-[11.5px]">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                    <th className="px-2.5 py-1">Lineup</th>
                    <th className="px-1.5 py-1 text-right">Poss</th>
                    <th className="px-2.5 py-1 text-right">Net</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]/60">
                  {profile.top_lineups.slice(0, 6).map((l) => (
                    <tr key={l.lineup_id} className="even:bg-[var(--bg-zebra)]">
                      <td className="px-2.5 py-1.5 max-w-[260px] truncate" title={l.player_names}>
                        {l.player_names}
                      </td>
                      <td className="px-1.5 py-1.5 text-right num text-[var(--text-muted)]">
                        {Math.round(l.possessions)}
                      </td>
                      <td
                        className={`px-2.5 py-1.5 text-right num font-bold ${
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
      </div>
    </div>
  );
}
