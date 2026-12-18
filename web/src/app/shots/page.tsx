"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useAppContext } from "@/components/AppProvider";
import { ShotChartSVG } from "@/components/ShotChartSVG";
import { api, fmtPct } from "@/lib/api";
import type { PlayerStat, ShotChartResponse } from "@/lib/types";

function ShotChartContent() {
  const searchParams = useSearchParams();
  const { season, meta } = useAppContext();

  const [team, setTeam] = useState(searchParams.get("team") || "");
  const [playerId, setPlayerId] = useState<string>(searchParams.get("player_id") || "");
  const [period, setPeriod] = useState<string>("");
  const [mode, setMode] = useState<"hexbin" | "scatter">("hexbin");

  const initialRoster = api.peekPlayers({ season, team: team || undefined, limit: 300 });
  const initialShots = api.peekShots({
    season,
    team: team || undefined,
    player_id: playerId ? Number(playerId) : undefined,
    period: period ? Number(period) : undefined,
    limit: 2500,
  });

  const [roster, setRoster] = useState<PlayerStat[]>(() => initialRoster?.players ?? []);
  const [data, setData] = useState<ShotChartResponse | null>(() => initialShots);
  const [loading, setLoading] = useState(() => !initialShots);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getPlayers({
        season,
        team: team || undefined,
        limit: 300,
      })
      .then((res) => setRoster(res.players))
      .catch(() => setRoster([]));
  }, [season, team]);

  useEffect(() => {
    let cancelled = false;
    const params = {
      season,
      team: team || undefined,
      player_id: playerId ? Number(playerId) : undefined,
      period: period ? Number(period) : undefined,
      limit: 2500,
    };
    const cached = api.peekShots(params);
    if (cached) {
      setData(cached);
      setLoading(false);
    } else if (!data) {
      setLoading(true);
    }
    setError(null);
    api
      .getShots(params)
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [season, team, playerId, period]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold tracking-tight">
            {season} NBA Interactive Shot Charts
          </h1>
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">
            Official NBA spatial shooting volume and efficiency relative to league averages by court zone.
          </p>
        </div>

        <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5 self-start">
          {(
            [
              { id: "hexbin", label: "Hexbin Efficiency" },
              { id: "scatter", label: "Make / Miss" },
            ] as const
          ).map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setMode(m.id)}
              className={`px-3 py-1 rounded text-xs font-semibold transition-colors cursor-pointer ${
                mode === m.id
                  ? "bg-red-600 text-white"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      {/* Filters */}
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 flex flex-wrap items-center gap-3">
        <select
          aria-label="Filter shot chart by team"
          value={team}
          onChange={(e) => {
            setTeam(e.target.value);
            setPlayerId("");
          }}
          className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs"
        >
          <option value="">All Teams (League Sample)</option>
          {(meta?.teams ?? []).map((t) => (
            <option key={t.abbr} value={t.abbr}>
              {t.abbr} — {t.name}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter shot chart by player"
          value={playerId}
          onChange={(e) => setPlayerId(e.target.value)}
          className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs min-w-[200px]"
        >
          <option value="">All Players</option>
          {roster.map((p) => (
            <option key={p.player_id} value={String(p.player_id)}>
              {p.full_name} ({p.team_abbr}) — {p.ppg.toFixed(1)} PPG
            </option>
          ))}
        </select>

        <select
          aria-label="Filter shot chart by quarter"
          value={period}
          onChange={(e) => setPeriod(e.target.value)}
          className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs"
        >
          <option value="">All Quarters</option>
          <option value="1">Q1</option>
          <option value="2">Q2</option>
          <option value="3">Q3</option>
          <option value="4">Q4</option>
        </select>

        {playerId && (
          <Link
            href={`/players/${playerId}`}
            className="ml-auto text-xs font-semibold text-red-600 dark:text-red-400 hover:underline"
          >
            View Player Profile →
          </Link>
        )}
      </div>

      {error && <div className="text-sm text-rose-500">Error loading shots: {error}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
          {loading || !data ? (
            <div className="h-[420px] flex items-center justify-center text-xs text-[var(--text-muted)]">
              Rendering shot chart...
            </div>
          ) : (
            <ShotChartSVG shots={data.shots} zones={data.zones} mode={mode} />
          )}
        </div>

        <div className="lg:col-span-5 space-y-4">
          {data && (
            <div className="grid grid-cols-3 gap-3">
              {[
                { label: "FGM / FGA", value: `${data.total_fgm}/${data.total_fga}` },
                { label: "eFG%", value: fmtPct(data.efg_pct) },
                { label: "Pts / Shot", value: data.pps.toFixed(2) },
              ].map((stat) => (
                <div
                  key={stat.label}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-3 text-center"
                >
                  <div className="text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                    {stat.label}
                  </div>
                  <div className="num text-base font-extrabold mt-0.5">{stat.value}</div>
                </div>
              ))}
            </div>
          )}

          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
            <div className="px-4 py-2.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 text-xs font-extrabold">
              Zone Breakdown vs. League Average
            </div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                    <th className="px-3 py-2">Zone</th>
                    <th className="px-2 py-2 text-right">Freq</th>
                    <th className="px-2 py-2 text-right">FG%</th>
                    <th className="px-2 py-2 text-right">vs Lg</th>
                    <th className="px-3 py-2 text-right">PPS</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {(data?.zones ?? []).map((z) => (
                    <tr key={z.zone} className="hover:bg-[var(--bg-subtle)]/40">
                      <td className="px-3 py-2 font-medium">{z.zone}</td>
                      <td className="px-2 py-2 text-right num text-[var(--text-secondary)]">
                        {fmtPct(z.freq, 0)}
                      </td>
                      <td className="px-2 py-2 text-right num font-bold">{fmtPct(z.fg_pct)}</td>
                      <td className="px-2 py-2 text-right num font-semibold">
                        <span
                          className={
                            z.diff_vs_league > 0.015
                              ? "text-emerald-600 dark:text-emerald-400"
                              : z.diff_vs_league < -0.015
                                ? "text-rose-600 dark:text-rose-400"
                                : "text-[var(--text-secondary)]"
                          }
                        >
                          {z.diff_vs_league >= 0 ? "+" : ""}
                          {(z.diff_vs_league * 100).toFixed(1)}%
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right num">{z.pps.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function ShotsPage() {
  return (
    <Suspense
      fallback={
        <div className="p-8 text-center text-xs text-[var(--text-muted)]">
          Loading shot chart...
        </div>
      }
    >
      <ShotChartContent />
    </Suspense>
  );
}
