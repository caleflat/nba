"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useAppContext } from "@/components/AppProvider";
import { PlayerAvatar } from "@/components/PlayerAvatar";
import { TeamLogo } from "@/components/TeamLogo";
import { api } from "@/lib/api";
import type { InjuriesResponse, InjuryEntry } from "@/lib/types";

function fmtShortDate(iso: string | null): string {
  if (!iso) return "—";
  const parts = iso.slice(0, 10).split("-").map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return iso;
  const d = new Date(parts[0], parts[1] - 1, parts[2]);
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export default function InjuriesPage() {
  const { meta } = useAppContext();
  const [data, setData] = useState<InjuriesResponse | null>(() => api.peekInjuries());
  const [statusFilter, setStatusFilter] = useState<"all" | "out" | "dtd">("all");
  const [teamFilter, setTeamFilter] = useState("");
  const [search, setSearch] = useState("");
  const [viewMode, setViewMode] = useState<"by_team" | "latest">("by_team");
  const [loading, setLoading] = useState(() => !api.peekInjuries());
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const cached = api.peekInjuries();
    if (cached) {
      setData(cached);
      setLoading(false);
    } else {
      setLoading(true);
    }
    setError(null);
    api
      .getInjuries()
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
  }, []);

  const filtered = useMemo(() => {
    const fold = (s: string) =>
      s
        .normalize("NFKD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase();
    const list = data?.injuries ?? [];
    const q = fold(search.trim());
    return list.filter((item) => {
      if (teamFilter && item.team_abbr !== teamFilter) return false;
      if (statusFilter === "out" && item.status.toLowerCase() !== "out") return false;
      if (statusFilter === "dtd" && !item.status.toLowerCase().includes("day")) return false;
      if (
        q &&
        !fold(item.full_name).includes(q) &&
        !fold(item.team_name).includes(q) &&
        !item.team_abbr.toLowerCase().includes(q) &&
        !fold(item.injury).includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [data, teamFilter, statusFilter, search]);

  const groupedByTeam = useMemo(() => {
    const map = new Map<string, { abbr: string; name: string; color: string; rows: InjuryEntry[] }>();
    for (const item of filtered) {
      const existing = map.get(item.team_abbr);
      if (existing) {
        existing.rows.push(item);
      } else {
        map.set(item.team_abbr, {
          abbr: item.team_abbr,
          name: item.team_name,
          color: item.team_color,
          rows: [item],
        });
      }
    }
    return Array.from(map.values()).sort((a, b) => a.name.localeCompare(b.name));
  }, [filtered]);

  const sortedLatest = useMemo(() => {
    return [...filtered].sort((a, b) =>
      String(b.updated_at ?? "").localeCompare(String(a.updated_at ?? ""))
    );
  }, [filtered]);

  const renderStatus = (status: string) => {
    const isOut = status.toLowerCase() === "out";
    return (
      <span
        className={`text-[10px] font-bold uppercase tracking-wide ${
          isOut
            ? "text-rose-700 dark:text-rose-400"
            : "text-amber-700 dark:text-amber-400"
        }`}
      >
        {isOut ? "OUT" : status}
      </span>
    );
  };

  return (
    <div className="space-y-4">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-2">
        <div className="flex flex-wrap items-center gap-5">
          <div className="flex items-baseline gap-2.5">
            <h1 className="text-base font-black tracking-tight">NBA Injury Report</h1>
            {data && (
              <span className="text-[11px] text-[var(--text-muted)] num">
                {data.total_count} listed ·{" "}
                <strong className="text-rose-700 dark:text-rose-400">{data.out_count} Out</strong> ·{" "}
                <strong className="text-amber-700 dark:text-amber-400">
                  {data.dtd_count} Day-To-Day
                </strong>
              </span>
            )}
          </div>

          <div className="flex items-center gap-4">
            {(
              [
                { id: "by_team", label: "By Team" },
                { id: "latest", label: "Latest Updates" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setViewMode(tab.id)}
                className={`text-xs font-semibold pb-0.5 border-b-2 cursor-pointer ${
                  viewMode === tab.id
                    ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                    : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="flex items-center gap-1">
            {(
              [
                { id: "all", label: "All" },
                { id: "out", label: "Out" },
                { id: "dtd", label: "Day-To-Day" },
              ] as const
            ).map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setStatusFilter(s.id)}
                className={`px-2 py-0.5 border text-[11px] font-semibold cursor-pointer ${
                  statusFilter === s.id
                    ? "border-[var(--text-primary)] bg-[var(--text-primary)] text-[var(--bg-canvas)]"
                    : "border-[var(--border-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>

          <select
            aria-label="Filter injuries by team"
            value={teamFilter}
            onChange={(e) => setTeamFilter(e.target.value)}
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
          >
            <option value="">All Teams</option>
            {(meta?.teams ?? []).map((t) => (
              <option key={t.abbr} value={t.abbr}>
                {t.abbr} — {t.nickname}
              </option>
            ))}
          </select>

          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter player or injury..."
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs w-44 focus:outline-none focus:border-[var(--accent)]"
          />
        </div>
      </div>

      {error && <div className="text-xs text-rose-600">{error}</div>}

      {loading ? (
        <div className="py-8 text-xs text-[var(--text-muted)]">Loading injury report...</div>
      ) : filtered.length === 0 ? (
        <div className="py-8 text-xs text-[var(--text-muted)]">
          No injury entries match the current filters.
        </div>
      ) : viewMode === "latest" ? (
        <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-x-auto">
          <table className="w-full border-collapse text-left text-[12px]">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                <th className="px-2.5 py-1.5">Updated</th>
                <th className="px-2 py-1.5">Team</th>
                <th className="px-2 py-1.5">Player</th>
                <th className="px-1.5 py-1.5">Pos</th>
                <th className="px-2 py-1.5">Status</th>
                <th className="px-2 py-1.5">Injury</th>
                <th className="px-2 py-1.5 whitespace-nowrap">Est. Return</th>
                <th className="px-2.5 py-1.5">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]/60">
              {sortedLatest.map((item) => (
                <tr
                  key={item.injury_id}
                  className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
                >
                  <td className="px-2.5 py-1.5 num text-[11px] text-[var(--text-muted)] whitespace-nowrap">
                    {fmtShortDate(item.updated_at)}
                  </td>
                  <td className="px-2 py-1.5 whitespace-nowrap">
                    <Link
                      href={`/teams/${item.team_abbr}`}
                      className="inline-flex items-center gap-1.5 font-bold text-[var(--accent)] hover:underline"
                    >
                      <TeamLogo abbr={item.team_abbr} color={item.team_color} size={16} />
                      <span>{item.team_abbr}</span>
                    </Link>
                  </td>
                  <td className="px-2 py-1.5 whitespace-nowrap">
                    {item.player_id ? (
                      <Link
                        href={`/players/${item.player_id}`}
                        className="inline-flex items-center gap-1.5 font-semibold text-[var(--accent)] hover:underline"
                      >
                        <PlayerAvatar
                          playerId={item.player_id}
                          name={item.full_name}
                          teamColor={item.team_color}
                          size={18}
                        />
                        <span>{item.full_name}</span>
                      </Link>
                    ) : (
                      <span className="font-semibold">{item.full_name}</span>
                    )}
                  </td>
                  <td className="px-1.5 py-1.5 text-[var(--text-secondary)]">{item.position || "—"}</td>
                  <td className="px-2 py-1.5 whitespace-nowrap">{renderStatus(item.status)}</td>
                  <td className="px-2 py-1.5 whitespace-nowrap font-medium">{item.injury}</td>
                  <td className="px-2 py-1.5 num text-[11px] text-[var(--text-secondary)] whitespace-nowrap">
                    {fmtShortDate(item.return_date)}
                  </td>
                  <td className="px-2.5 py-1.5 text-[11.5px] text-[var(--text-secondary)] leading-snug max-w-xl">
                    {item.comment || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="space-y-3">
          {groupedByTeam.map((group) => (
            <div
              key={group.abbr}
              className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]"
            >
              <div className="px-3 py-1.5 border-b border-[var(--border-subtle)] bg-[var(--bg-subtle)] flex items-center justify-between">
                <Link
                  href={`/teams/${group.abbr}`}
                  className="inline-flex items-center gap-2 text-xs font-bold text-[var(--accent)] hover:underline"
                >
                  <TeamLogo abbr={group.abbr} name={group.name} color={group.color} size={18} />
                  <span>{group.name}</span>
                </Link>
                <span className="text-[10px] font-semibold text-[var(--text-muted)] num">
                  {group.rows.length} {group.rows.length === 1 ? "player" : "players"}
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                      <th className="px-2.5 py-1 w-48">Player</th>
                      <th className="px-1.5 py-1 w-10">Pos</th>
                      <th className="px-2 py-1 w-24">Status</th>
                      <th className="px-2 py-1 w-44">Injury</th>
                      <th className="px-2 py-1 w-24 whitespace-nowrap">Est. Return</th>
                      <th className="px-2.5 py-1">Update</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]/60">
                    {group.rows.map((item) => (
                      <tr
                        key={item.injury_id}
                        className="even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
                      >
                        <td className="px-2.5 py-1.5 whitespace-nowrap">
                          {item.player_id ? (
                            <Link
                              href={`/players/${item.player_id}`}
                              className="inline-flex items-center gap-1.5 font-semibold text-[var(--accent)] hover:underline"
                            >
                              <PlayerAvatar
                                playerId={item.player_id}
                                name={item.full_name}
                                teamColor={item.team_color}
                                size={18}
                              />
                              <span>{item.full_name}</span>
                            </Link>
                          ) : (
                            <span className="font-semibold">{item.full_name}</span>
                          )}
                        </td>
                        <td className="px-1.5 py-1.5 text-[var(--text-secondary)]">
                          {item.position || "—"}
                        </td>
                        <td className="px-2 py-1.5 whitespace-nowrap">
                          {renderStatus(item.status)}
                        </td>
                        <td className="px-2 py-1.5 whitespace-nowrap font-medium">
                          {item.injury}
                        </td>
                        <td className="px-2 py-1.5 num text-[11px] text-[var(--text-secondary)] whitespace-nowrap">
                          {fmtShortDate(item.return_date)}
                        </td>
                        <td className="px-2.5 py-1.5 text-[11.5px] text-[var(--text-secondary)] leading-snug">
                          {item.comment || "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
