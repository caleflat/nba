"use client";

import React from "react";
import Link from "next/link";
import { useAppContext } from "./AppProvider";

export function ScoreboardTicker() {
  const { scoreboard } = useAppContext();
  if (!scoreboard || scoreboard.games.length === 0) return null;

  const hasLive = scoreboard.games.some((g) => g.status === "live");

  return (
    <div
      className="border-b text-slate-100 select-none"
      style={{
        backgroundColor: "var(--ticker-bg)",
        borderColor: "var(--ticker-border)",
      }}
    >
      <div className="max-w-[1440px] mx-auto flex items-stretch">
        <div
          className="hidden sm:flex flex-col justify-center px-3.5 py-1.5 border-r shrink-0"
          style={{ borderColor: "var(--ticker-border)" }}
        >
          <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-300">
            {hasLive && (
              <span className="h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse" />
            )}
            NBA Scores
          </div>
          <div className="text-[10px] text-slate-400 num mt-0.5">
            {scoreboard.game_date}
          </div>
        </div>

        <div className="flex-1 flex items-stretch overflow-x-auto ticker-scroll divide-x divide-[#232734]">
          {scoreboard.games.map((g) => {
            const awayWon =
              g.status === "final" && (g.away_score ?? 0) > (g.home_score ?? 0);
            const homeWon =
              g.status === "final" && (g.home_score ?? 0) > (g.away_score ?? 0);

            return (
              <Link
                key={g.game_id}
                href={`/games/${g.game_id}`}
                className="min-w-[138px] px-3 py-1.5 hover:bg-white/[0.06] transition-colors flex flex-col justify-between shrink-0"
              >
                <div className="flex items-center justify-between gap-2 text-[10px] mb-1">
                  <span
                    className={`font-semibold uppercase tracking-wide truncate ${
                      g.status === "live"
                        ? "text-red-400"
                        : g.status === "final"
                          ? "text-slate-400"
                          : "text-slate-300"
                    }`}
                  >
                    {g.status === "live" ? (
                      <span className="inline-flex items-center gap-1">
                        <span className="h-1.5 w-1.5 rounded-full bg-red-500 animate-pulse" />
                        {g.status_text}
                      </span>
                    ) : (
                      g.status_text
                    )}
                  </span>
                </div>

                <div className="space-y-0.5 text-[11px] leading-tight">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5">
                      <span
                        className="h-2 w-1 rounded-full shrink-0"
                        style={{ backgroundColor: g.away_color }}
                      />
                      <span
                        className={`font-bold ${
                          homeWon ? "text-slate-400" : "text-white"
                        }`}
                      >
                        {g.away_abbr}
                      </span>
                    </span>
                    <span
                      className={`num font-bold ${
                        homeWon ? "text-slate-400" : "text-white"
                      }`}
                    >
                      {g.away_score !== null ? g.away_score : g.away_record}
                    </span>
                  </div>

                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5">
                      <span
                        className="h-2 w-1 rounded-full shrink-0"
                        style={{ backgroundColor: g.home_color }}
                      />
                      <span
                        className={`font-bold ${
                          awayWon ? "text-slate-400" : "text-white"
                        }`}
                      >
                        {g.home_abbr}
                      </span>
                    </span>
                    <span
                      className={`num font-bold ${
                        awayWon ? "text-slate-400" : "text-white"
                      }`}
                    >
                      {g.home_score !== null ? g.home_score : g.home_record}
                    </span>
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      </div>
    </div>
  );
}
