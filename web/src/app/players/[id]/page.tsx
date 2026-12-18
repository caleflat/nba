"use client";

import React, { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { ShotChartSVG } from "@/components/ShotChartSVG";
import { TeamLogo } from "@/components/TeamLogo";
import { PlayerAvatar } from "@/components/PlayerAvatar";
import { api, fmtPct, fmtSigned } from "@/lib/api";
import type { PlayerProfileResponse, ShotChartResponse } from "@/lib/types";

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
  const [shotMode, setShotMode] = useState<"hexbin" | "scatter">("hexbin");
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
          if (res.seasons.length > 0) {
            setShotSeason(res.seasons[0].season);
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
    return (
      <div className="p-10 text-center text-xs text-[var(--text-muted)]">
        Loading player profile...
      </div>
    );
  }
  if (error || !profile) {
    return (
      <div className="space-y-3">
        <Link href="/stats" className="inline-flex items-center gap-1 text-xs text-red-600 dark:text-red-400">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Player Stats
        </Link>
        <div className="text-sm text-rose-500">Could not load player: {error}</div>
      </div>
    );
  }

  const latest = profile.seasons[0] ?? null;

  return (
    <div className="space-y-6">
      <Link
        href="/stats"
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
      >
        <ArrowLeft className="w-3.5 h-3.5" /> All Player Stats
      </Link>

      {/* ESPN-Style Player Hero Header */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
        <div className="h-2 w-full" style={{ backgroundColor: profile.team_color }} />
        <div className="p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <div className="flex items-center gap-4">
            <PlayerAvatar
              playerId={profile.player_id}
              name={profile.full_name}
              teamColor={profile.team_color}
              size={76}
            />
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <Link
                  href={`/teams/${profile.team_abbr}`}
                  className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold text-white"
                  style={{ backgroundColor: profile.team_color }}
                >
                  <TeamLogo abbr={profile.team_abbr} color={profile.team_color} size={14} />
                  {profile.team_name}
                </Link>
                <span className="font-semibold text-[var(--text-secondary)]">
                  {profile.position}
                </span>
                {profile.height && (
                  <span className="text-[var(--text-muted)]">· {profile.height}</span>
                )}
                {profile.weight && (
                  <span className="text-[var(--text-muted)]">· {profile.weight} lbs</span>
                )}
                {profile.age && (
                  <span className="text-[var(--text-muted)] num">
                    · Age {Math.floor(profile.age)}
                  </span>
                )}
              </div>
              <h1 className="text-2xl sm:text-3xl font-black tracking-tight">
                {profile.full_name}
              </h1>
            </div>
          </div>

          {latest && (
            <div className="grid grid-cols-3 sm:grid-cols-6 gap-2.5">
              {[
                { label: "PPG", value: latest.ppg.toFixed(1) },
                { label: "RPG", value: latest.rpg.toFixed(1) },
                { label: "APG", value: latest.apg.toFixed(1) },
                { label: "FG%", value: fmtPct(latest.fg_pct) },
                { label: "3P%", value: fmtPct(latest.fg3_pct) },
                { label: "TS%", value: fmtPct(latest.ts_pct) },
              ].map((stat) => (
                <div
                  key={stat.label}
                  className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-center min-w-[74px]"
                >
                  <div className="text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                    {stat.label}
                  </div>
                  <div className="num text-base font-extrabold mt-0.5">{stat.value}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* 5-Season Career Stats Table */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
        <div className="px-4 py-3 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 flex items-center justify-between">
          <h2 className="text-sm font-extrabold tracking-tight">
            Season-by-Season Stats (Per Game)
          </h2>
          <span className="text-[11px] text-[var(--text-muted)]">
            {profile.seasons.length} tracked {profile.seasons.length === 1 ? "season" : "seasons"}
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                <th className="px-3 py-2.5">Season</th>
                <th className="px-2 py-2.5">Team</th>
                <th className="px-2 py-2.5 text-right">GP</th>
                <th className="px-2 py-2.5 text-right">MIN</th>
                <th className="px-2 py-2.5 text-right">PTS</th>
                <th className="px-2 py-2.5 text-right">REB</th>
                <th className="px-2 py-2.5 text-right">AST</th>
                <th className="px-2 py-2.5 text-right">STL</th>
                <th className="px-2 py-2.5 text-right">BLK</th>
                <th className="px-2 py-2.5 text-right">TOV</th>
                <th className="px-2 py-2.5 text-right">FG</th>
                <th className="px-2 py-2.5 text-right">FG%</th>
                <th className="px-2 py-2.5 text-right">3PT</th>
                <th className="px-2 py-2.5 text-right">3P%</th>
                <th className="px-2 py-2.5 text-right">FT%</th>
                <th className="px-2 py-2.5 text-right">TS%</th>
                <th className="px-3 py-2.5 text-right">+/-</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {profile.seasons.map((s) => (
                <tr key={s.season} className="hover:bg-[var(--bg-subtle)]/45">
                  <td className="px-3 py-2 num font-bold">{s.season}</td>
                  <td className="px-2 py-2">
                    <Link
                      href={`/teams/${s.team_abbr}`}
                      className="inline-flex items-center gap-1.5 font-semibold hover:underline"
                    >
                      <TeamLogo abbr={s.team_abbr} color={s.team_color} size={16} />
                      {s.team_abbr}
                    </Link>
                  </td>
                  <td className="px-2 py-2 text-right num">{s.gp}</td>
                  <td className="px-2 py-2 text-right num">{s.mpg.toFixed(1)}</td>
                  <td className="px-2 py-2 text-right num font-extrabold">{s.ppg.toFixed(1)}</td>
                  <td className="px-2 py-2 text-right num">{s.rpg.toFixed(1)}</td>
                  <td className="px-2 py-2 text-right num">{s.apg.toFixed(1)}</td>
                  <td className="px-2 py-2 text-right num">{s.spg.toFixed(1)}</td>
                  <td className="px-2 py-2 text-right num">{s.bpg.toFixed(1)}</td>
                  <td className="px-2 py-2 text-right num text-[var(--text-muted)]">
                    {s.tov_pg.toFixed(1)}
                  </td>
                  <td className="px-2 py-2 text-right num text-[var(--text-secondary)]">
                    {s.fgm_pg.toFixed(1)}-{s.fga_pg.toFixed(1)}
                  </td>
                  <td className="px-2 py-2 text-right num">{fmtPct(s.fg_pct)}</td>
                  <td className="px-2 py-2 text-right num text-[var(--text-secondary)]">
                    {s.fg3m_pg.toFixed(1)}-{s.fg3a_pg.toFixed(1)}
                  </td>
                  <td className="px-2 py-2 text-right num">{fmtPct(s.fg3_pct)}</td>
                  <td className="px-2 py-2 text-right num">{fmtPct(s.ft_pct)}</td>
                  <td className="px-2 py-2 text-right num font-semibold">{fmtPct(s.ts_pct)}</td>
                  <td
                    className={`px-3 py-2 text-right num font-semibold ${
                      s.plus_minus_pg > 0
                        ? "text-emerald-600 dark:text-emerald-400"
                        : s.plus_minus_pg < 0
                          ? "text-rose-600 dark:text-rose-400"
                          : "text-[var(--text-muted)]"
                    }`}
                  >
                    {fmtSigned(s.plus_minus_pg)}
                  </td>
                </tr>
              ))}
              {profile.career && (
                <tr className="bg-[var(--bg-subtle)]/75 font-bold">
                  <td className="px-3 py-2.5">{profile.career.season}</td>
                  <td className="px-2 py-2.5 text-[var(--text-muted)]">—</td>
                  <td className="px-2 py-2.5 text-right num">{profile.career.gp}</td>
                  <td className="px-2 py-2.5 text-right num">{profile.career.mpg.toFixed(1)}</td>
                  <td className="px-2 py-2.5 text-right num font-extrabold">
                    {profile.career.ppg.toFixed(1)}
                  </td>
                  <td className="px-2 py-2.5 text-right num">{profile.career.rpg.toFixed(1)}</td>
                  <td className="px-2 py-2.5 text-right num">{profile.career.apg.toFixed(1)}</td>
                  <td className="px-2 py-2.5 text-right num">{profile.career.spg.toFixed(1)}</td>
                  <td className="px-2 py-2.5 text-right num">{profile.career.bpg.toFixed(1)}</td>
                  <td className="px-2 py-2.5 text-right num">{profile.career.tov_pg.toFixed(1)}</td>
                  <td className="px-2 py-2.5 text-right num">
                    {profile.career.fgm_pg.toFixed(1)}-{profile.career.fga_pg.toFixed(1)}
                  </td>
                  <td className="px-2 py-2.5 text-right num">{fmtPct(profile.career.fg_pct)}</td>
                  <td className="px-2 py-2.5 text-right num">
                    {profile.career.fg3m_pg.toFixed(1)}-{profile.career.fg3a_pg.toFixed(1)}
                  </td>
                  <td className="px-2 py-2.5 text-right num">{fmtPct(profile.career.fg3_pct)}</td>
                  <td className="px-2 py-2.5 text-right num">{fmtPct(profile.career.ft_pct)}</td>
                  <td className="px-2 py-2.5 text-right num">{fmtPct(profile.career.ts_pct)}</td>
                  <td className="px-3 py-2.5 text-right num">
                    {fmtSigned(profile.career.plus_minus_pg)}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Player Shot Chart + Zone Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-extrabold">Shot Chart ({shotSeason})</h2>
              <p className="text-[11px] text-[var(--text-muted)]">
                {shots
                  ? `${shots.total_fgm}/${shots.total_fga} FG (${fmtPct(shots.fg_pct)}) · ${fmtPct(shots.efg_pct)} eFG% · ${shots.pps.toFixed(2)} PPS`
                  : "Spatial shooting breakdown"}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={shotSeason}
                onChange={(e) => setShotSeason(e.target.value)}
                className="num rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs font-semibold"
              >
                {profile.seasons.map((s) => (
                  <option key={s.season} value={s.season}>
                    {s.season}
                  </option>
                ))}
              </select>
              <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5 text-[11px]">
                {(["hexbin", "scatter"] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setShotMode(m)}
                    className={`px-2 py-0.5 rounded font-semibold cursor-pointer ${
                      shotMode === m ? "bg-red-600 text-white" : "text-[var(--text-secondary)]"
                    }`}
                  >
                    {m === "hexbin" ? "Hexbin" : "Make/Miss"}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {shots && shots.shots.length > 0 ? (
            <ShotChartSVG shots={shots.shots} zones={shots.zones} mode={shotMode} />
          ) : (
            <div className="h-72 flex items-center justify-center text-xs text-[var(--text-muted)]">
              No shot coordinates recorded for {shotSeason}.
            </div>
          )}
        </div>

        <div className="lg:col-span-5 space-y-4">
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
            <div className="px-4 py-2.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 text-xs font-extrabold">
              Shooting Zones vs. League Average
            </div>
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                  <th className="px-3 py-2">Zone</th>
                  <th className="px-2 py-2 text-right">FGM-A</th>
                  <th className="px-2 py-2 text-right">FG%</th>
                  <th className="px-3 py-2 text-right">vs Lg</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {(shots?.zones ?? []).map((z) => (
                  <tr key={z.zone}>
                    <td className="px-3 py-2 font-medium">{z.zone}</td>
                    <td className="px-2 py-2 text-right num text-[var(--text-secondary)]">
                      {z.fgm}-{z.fga}
                    </td>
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

          {profile.top_lineups.length > 0 && (
            <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
              <div className="px-4 py-2.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 text-xs font-extrabold">
                Most-Played 5-Man Lineups
              </div>
              <div className="divide-y divide-[var(--border-subtle)] text-xs">
                {profile.top_lineups.slice(0, 5).map((l) => (
                  <div key={l.lineup_id} className="px-4 py-2.5 flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="font-medium truncate">{l.player_names}</div>
                      <div className="text-[10px] text-[var(--text-muted)] num">
                        {Math.round(l.possessions)} poss · {l.minutes.toFixed(0)} min · ORtg{" "}
                        {l.off_rating.toFixed(1)} / DRtg {l.def_rating.toFixed(1)}
                      </div>
                    </div>
                    <span
                      className={`num font-extrabold shrink-0 ${
                        l.net_rating > 0
                          ? "text-emerald-600 dark:text-emerald-400"
                          : "text-rose-600 dark:text-rose-400"
                      }`}
                    >
                      {fmtSigned(l.net_rating)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
