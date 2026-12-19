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
  const [playerQuery, setPlayerQuery] = useState("");
  const [period, setPeriod] = useState<string>("");
  const [mode, setMode] = useState<"heatmap" | "scatter">("heatmap");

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
      .getPlayers({ season, team: team || undefined, min_gp: 1, limit: 500 })
      .then((res) => setRoster(res.players))
      .catch(() => setRoster([]));
  }, [season, team]);

  const fold = (s: string) =>
    s
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();

  const filteredRoster = playerQuery.trim()
    ? roster.filter(
        (p) =>
          fold(p.full_name).includes(fold(playerQuery.trim())) ||
          p.team_abbr.toLowerCase().includes(playerQuery.trim().toLowerCase())
      )
    : roster;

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
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-2">
        <div className="flex items-center gap-5">
          <h1 className="text-base font-black tracking-tight">{season} Shot Charts</h1>
          <div className="flex items-center gap-4">
            {(
              [
                { id: "heatmap", label: "Heatmap" },
                { id: "scatter", label: "Make / Miss" },
              ] as const
            ).map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setMode(m.id)}
                className={`text-xs font-semibold pb-0.5 border-b-2 cursor-pointer ${
                  mode === m.id
                    ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                    : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            aria-label="Filter shot chart by team"
            value={team}
            onChange={(e) => {
              setTeam(e.target.value);
              setPlayerId("");
            }}
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
          >
            <option value="">All Teams</option>
            {(meta?.teams ?? []).map((t) => (
              <option key={t.abbr} value={t.abbr}>
                {t.abbr} — {t.name}
              </option>
            ))}
          </select>

          <input
            type="text"
            aria-label="Search player for shot chart"
            value={playerQuery}
            onChange={(e) => {
              const q = e.target.value;
              setPlayerQuery(q);
              if (q.trim()) {
                const fq = fold(q.trim());
                const matches = roster.filter((p) => fold(p.full_name).includes(fq));
                if (matches.length === 1) {
                  setPlayerId(String(matches[0].player_id));
                }
              }
            }}
            placeholder="Find player..."
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs w-36 focus:outline-none focus:border-[var(--accent)]"
          />

          <select
            aria-label="Filter shot chart by player"
            value={playerId}
            onChange={(e) => setPlayerId(e.target.value)}
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs min-w-[180px]"
          >
            <option value="">All Players ({filteredRoster.length})</option>
            {filteredRoster.map((p) => (
              <option key={p.player_id} value={String(p.player_id)}>
                {p.full_name} ({p.team_abbr})
              </option>
            ))}
          </select>

          <select
            aria-label="Filter shot chart by quarter"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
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
              className="text-xs font-semibold text-[var(--accent)] hover:underline"
            >
              Profile →
            </Link>
          )}
        </div>
      </div>

      {error && <div className="text-xs text-rose-600">{error}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3">
          {loading || !data ? (
            <div className="h-[400px] flex items-center justify-center text-xs text-[var(--text-muted)]">
              Loading shots...
            </div>
          ) : (
            <ShotChartSVG shots={data.shots} zones={data.zones} mode={mode} />
          )}
        </div>

        <div className="lg:col-span-5 space-y-3">
          {data && (
            <table className="w-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-center text-xs border-collapse">
              <thead>
                <tr className="bg-[var(--bg-subtle)] border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  <th className="py-1.5">FGM / FGA</th>
                  <th className="py-1.5">FG%</th>
                  <th className="py-1.5">eFG%</th>
                  <th className="py-1.5">PPS</th>
                </tr>
              </thead>
              <tbody className="num font-black text-sm">
                <tr>
                  <td className="py-2">{data.total_fgm}/{data.total_fga}</td>
                  <td className="py-2">{fmtPct(data.fg_pct)}</td>
                  <td className="py-2">{fmtPct(data.efg_pct)}</td>
                  <td className="py-2">{data.pps.toFixed(2)}</td>
                </tr>
              </tbody>
            </table>
          )}

          <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
            <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[11px] font-bold uppercase tracking-wider">
              Zone Breakdown vs. League Average
            </div>
            <table className="w-full border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  <th className="px-2.5 py-1.5">Zone</th>
                  <th className="px-2 py-1.5 text-right">Freq</th>
                  <th className="px-2 py-1.5 text-right">FG%</th>
                  <th className="px-2 py-1.5 text-right">vs Lg</th>
                  <th className="px-2.5 py-1.5 text-right">PPS</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
                {(data?.zones ?? []).map((z) => (
                  <tr key={z.zone} className="even:bg-[var(--bg-zebra)]">
                    <td className="px-2.5 py-1.5 font-medium">{z.zone}</td>
                    <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">
                      {fmtPct(z.freq, 0)}
                    </td>
                    <td className="px-2 py-1.5 text-right font-bold">{fmtPct(z.fg_pct)}</td>
                    <td className="px-2 py-1.5 text-right font-semibold">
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
                    <td className="px-2.5 py-1.5 text-right">{z.pps.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function ShotsPage() {
  return (
    <Suspense fallback={<div className="py-8 text-xs text-[var(--text-muted)]">Loading...</div>}>
      <ShotChartContent />
    </Suspense>
  );
}
