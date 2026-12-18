"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowDown, ArrowUp } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { TeamLogo } from "@/components/TeamLogo";
import { api, fmtPct, fmtSigned } from "@/lib/api";
import type { Lineup } from "@/lib/types";

export default function LineupsPage() {
  const { season, meta } = useAppContext();
  const [groupSize, setGroupSize] = useState<2 | 3 | 5>(5);
  const [team, setTeam] = useState("");
  const [search, setSearch] = useState("");
  const [minPoss, setMinPoss] = useState(season === "2026-27" ? 60 : 150);
  const [sortBy, setSortBy] = useState("net_rating");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const initialLineups = api.peekLineups({
    season,
    group_size: groupSize,
    team: team || undefined,
    min_poss: minPoss,
    search: search || undefined,
    sort_by: sortBy,
    sort_dir: sortDir,
    limit: 120,
  });
  const [lineups, setLineups] = useState<Lineup[]>(() => initialLineups?.lineups ?? []);
  const [totalCount, setTotalCount] = useState(() => initialLineups?.total_count ?? 0);
  const [loading, setLoading] = useState(() => !initialLineups);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setMinPoss(season === "2026-27" ? 60 : 150);
  }, [season]);

  useEffect(() => {
    let cancelled = false;
    const params = {
      season,
      group_size: groupSize,
      team: team || undefined,
      min_poss: minPoss,
      search: search || undefined,
      sort_by: sortBy,
      sort_dir: sortDir,
      limit: 120,
    };
    const cached = api.peekLineups(params);
    if (cached) {
      setLineups(cached.lineups);
      setTotalCount(cached.total_count);
      setLoading(false);
    } else if (lineups.length === 0) {
      setLoading(true);
    }
    setError(null);
    api
      .getLineups(params)
      .then((res) => {
        if (!cancelled) {
          setLineups(res.lineups);
          setTotalCount(res.total_count);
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [season, groupSize, team, minPoss, search, sortBy, sortDir]);

  const toggleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortBy(col);
      setSortDir(col === "def_rating" ? "asc" : "desc");
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-2">
        <div className="flex items-center gap-5">
          <h1 className="text-base font-black tracking-tight">
            {season} Lineups <span className="font-normal text-xs text-[var(--text-muted)] num">({totalCount})</span>
          </h1>
          <div className="flex items-center gap-4">
            {([5, 3, 2] as const).map((sz) => (
              <button
                key={sz}
                type="button"
                onClick={() => setGroupSize(sz)}
                className={`text-xs font-semibold pb-0.5 border-b-2 cursor-pointer ${
                  groupSize === sz
                    ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                    : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {sz}-Man
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter player..."
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs w-40 focus:outline-none focus:border-[var(--accent)]"
          />

          <select
            aria-label="Filter lineups by team"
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

          <select
            aria-label="Minimum possessions"
            value={minPoss}
            onChange={(e) => setMinPoss(Number(e.target.value))}
            className="num border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
          >
            <option value={0}>Min 0 Poss</option>
            <option value={30}>Min 30 Poss</option>
            <option value={60}>Min 60 Poss</option>
            <option value={150}>Min 150 Poss</option>
            <option value={300}>Min 300 Poss</option>
          </select>
        </div>
      </div>

      <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        {error ? (
          <div className="p-4 text-xs text-rose-600">{error}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  <th className="px-2.5 py-1.5">Tm</th>
                  <th className="px-2 py-1.5">Lineup</th>
                  {[
                    { id: "possessions", label: "Poss" },
                    { id: "minutes", label: "MP" },
                    { id: "off_rating", label: "ORtg" },
                    { id: "def_rating", label: "DRtg" },
                    { id: "net_rating", label: "Net" },
                    { id: "efg_pct", label: "eFG%" },
                    { id: "plus_minus", label: "+/-" },
                  ].map((col) => (
                    <th
                      key={col.id}
                      onClick={() => toggleSort(col.id)}
                      className={`px-2 py-1.5 text-right cursor-pointer select-none whitespace-nowrap hover:text-[var(--text-primary)] ${
                        sortBy === col.id ? "text-[var(--text-primary)] underline" : ""
                      }`}
                    >
                      <span className="inline-flex items-center justify-end gap-0.5">
                        {col.label}
                        {sortBy === col.id &&
                          (sortDir === "desc" ? (
                            <ArrowDown className="w-2.5 h-2.5" />
                          ) : (
                            <ArrowUp className="w-2.5 h-2.5" />
                          ))}
                      </span>
                    </th>
                  ))}
                  <th className="px-2 py-1.5 text-right">TOV%</th>
                  <th className="px-2.5 py-1.5 text-right">ORB%</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]/60 num">
                {loading ? (
                  <tr>
                    <td colSpan={11} className="px-4 py-8 text-center text-[var(--text-muted)]">
                      Loading lineups...
                    </td>
                  </tr>
                ) : lineups.length === 0 ? (
                  <tr>
                    <td colSpan={11} className="px-4 py-8 text-center text-[var(--text-muted)]">
                      No lineups matched.
                    </td>
                  </tr>
                ) : (
                  lineups.map((l) => (
                    <tr key={l.lineup_id} className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70">
                      <td className="px-2.5 py-1.5 whitespace-nowrap">
                        <Link
                          href={`/teams/${l.team_abbr}`}
                          className="inline-flex items-center gap-1.5 font-semibold text-[var(--accent)] hover:underline"
                        >
                          <TeamLogo abbr={l.team_abbr} color={l.team_color} size={15} />
                          {l.team_abbr}
                        </Link>
                      </td>
                      <td className="px-2 py-1.5 font-medium max-w-[380px] truncate" title={l.player_names}>
                        {l.player_names}
                      </td>
                      <td className="px-2 py-1.5 text-right">{Math.round(l.possessions)}</td>
                      <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">
                        {l.minutes.toFixed(0)}
                      </td>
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
                      <td className="px-2 py-1.5 text-right">{fmtPct(l.efg_pct)}</td>
                      <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">
                        {l.plus_minus !== null ? fmtSigned(l.plus_minus, 0) : "—"}
                      </td>
                      <td className="px-2 py-1.5 text-right text-[var(--text-secondary)]">
                        {fmtPct(l.tov_pct)}
                      </td>
                      <td className="px-2.5 py-1.5 text-right text-[var(--text-secondary)]">
                        {fmtPct(l.oreb_pct)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
