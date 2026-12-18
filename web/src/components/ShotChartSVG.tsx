"use client";

import React, { useMemo, useState } from "react";
import type { ShotPoint, ShotZoneSummary } from "@/lib/types";
import { fmtPct } from "@/lib/api";

interface ShotChartSVGProps {
  shots: ShotPoint[];
  zones: ShotZoneSummary[];
  mode: "hexbin" | "scatter";
}

interface HexCell {
  key: string;
  cx: number;
  cy: number;
  fga: number;
  fgm: number;
  fgPct: number;
  diffVsLg: number;
  zone: string;
}

function hexPoints(cx: number, cy: number, r: number): string {
  const pts: string[] = [];
  for (let i = 0; i < 6; i++) {
    const angle = (Math.PI / 180) * (60 * i - 30);
    pts.push(`${(cx + r * Math.cos(angle)).toFixed(1)},${(cy + r * Math.sin(angle)).toFixed(1)}`);
  }
  return pts.join(" ");
}

function diffColor(diff: number): string {
  if (diff >= 0.07) return "#0d9488"; // elite teal
  if (diff >= 0.03) return "#10b981"; // above avg emerald
  if (diff >= -0.025) return "#64748b"; // league avg neutral
  if (diff >= -0.065) return "#f59e0b"; // below avg amber
  return "#e11d48"; // cold rose
}

/**
 * Regulation NBA half-court SVG in NBA coordinate system:
 * X in [-250, 250] (50 ft wide, 10 units = 1 ft), Y in [-52.5, 417.5] (hoop at 0,0).
 */
export function ShotChartSVG({ shots, zones, mode }: ShotChartSVGProps) {
  const [hoveredHex, setHoveredHex] = useState<HexCell | null>(null);

  const lgByZone = useMemo(() => {
    const m: Record<string, number> = {};
    for (const z of zones) m[z.zone] = z.league_fg_pct;
    return m;
  }, [zones]);

  // Bin shots into a crisp hexagonal grid in court coordinates
  const hexes = useMemo<HexCell[]>(() => {
    const radius = 16; // 1.6 ft hex grid pitch
    const dx = Math.sqrt(3) * radius;
    const dy = 1.5 * radius;
    const buckets = new Map<
      string,
      { cx: number; cy: number; fga: number; fgm: number; zoneCounts: Record<string, number> }
    >();

    for (const s of shots) {
      if (s.loc_y > 380) continue; // ignore full-court heaves
      const row = Math.round(s.loc_y / dy);
      const offset = row % 2 === 0 ? 0 : dx / 2;
      const col = Math.round((s.loc_x - offset) / dx);
      const cx = col * dx + offset;
      const cy = row * dy;
      const key = `${col}_${row}`;
      let cell = buckets.get(key);
      if (!cell) {
        cell = { cx, cy, fga: 0, fgm: 0, zoneCounts: {} };
        buckets.set(key, cell);
      }
      cell.fga += 1;
      if (s.shot_made) cell.fgm += 1;
      cell.zoneCounts[s.shot_zone_basic] = (cell.zoneCounts[s.shot_zone_basic] || 0) + 1;
    }

    const out: HexCell[] = [];
    for (const [key, b] of buckets.entries()) {
      const topZone = Object.entries(b.zoneCounts).sort((a, c) => c[1] - a[1])[0]?.[0] ?? "Mid-Range";
      const fgPct = b.fgm / b.fga;
      const lgFg = lgByZone[topZone] ?? 0.45;
      out.push({
        key,
        cx: b.cx,
        cy: b.cy,
        fga: b.fga,
        fgm: b.fgm,
        fgPct,
        diffVsLg: fgPct - lgFg,
        zone: topZone,
      });
    }
    return out;
  }, [shots, lgByZone]);

  const maxFga = Math.max(1, ...hexes.map((h) => h.fga));

  // Map NBA court coords (x in [-250, 250], y in [-52, 360]) -> SVG coords (500 x 430)
  // Baseline at bottom (SVG y = 410 corresponds to court y = -47.5)
  const sx = (x: number) => x + 250;
  const sy = (y: number) => 372 - y;

  return (
    <div className="relative flex flex-col items-center">
      <svg
        viewBox="0 0 500 430"
        className="w-full max-w-[560px] h-auto rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] select-none"
      >
        {/* Outer court boundary */}
        <rect
          x={0}
          y={0}
          width={500}
          height={420}
          fill="none"
          stroke="currentColor"
          className="text-[var(--border-subtle)]"
          strokeWidth={2}
        />

        {/* Paint / Key (16 ft wide x 19 ft tall) */}
        <rect
          x={sx(-80)}
          y={sy(142.5)}
          width={160}
          height={190}
          fill="none"
          stroke="currentColor"
          className="text-[var(--text-muted)] opacity-45"
          strokeWidth={1.5}
        />

        {/* Free-throw circle (6 ft radius) */}
        <circle
          cx={sx(0)}
          cy={sy(142.5)}
          r={60}
          fill="none"
          stroke="currentColor"
          className="text-[var(--text-muted)] opacity-40"
          strokeWidth={1.5}
        />

        {/* Corner 3 lines (22 ft from center, up to y = 92) */}
        <line
          x1={sx(-220)}
          y1={sy(-47.5)}
          x2={sx(-220)}
          y2={sy(92.5)}
          stroke="currentColor"
          className="text-[var(--text-muted)] opacity-55"
          strokeWidth={1.6}
        />
        <line
          x1={sx(220)}
          y1={sy(-47.5)}
          x2={sx(220)}
          y2={sy(92.5)}
          stroke="currentColor"
          className="text-[var(--text-muted)] opacity-55"
          strokeWidth={1.6}
        />

        {/* 3-Point Arc (23.75 ft radius = 237.5 units) */}
        <path
          d={`M ${sx(-220)} ${sy(92.5)} A 237.5 237.5 0 0 1 ${sx(220)} ${sy(92.5)}`}
          fill="none"
          stroke="currentColor"
          className="text-[var(--text-muted)] opacity-55"
          strokeWidth={1.6}
        />

        {/* Restricted Area Arc (4 ft radius) */}
        <path
          d={`M ${sx(-40)} ${sy(0)} A 40 40 0 0 1 ${sx(40)} ${sy(0)}`}
          fill="none"
          stroke="currentColor"
          className="text-[var(--text-muted)] opacity-50"
          strokeWidth={1.4}
        />

        {/* Backboard & Rim */}
        <line
          x1={sx(-30)}
          y1={sy(-7.5)}
          x2={sx(30)}
          y2={sy(-7.5)}
          stroke="currentColor"
          className="text-[var(--text-secondary)]"
          strokeWidth={2.5}
        />
        <circle
          cx={sx(0)}
          cy={sy(0)}
          r={7.5}
          fill="none"
          stroke="#f97316"
          strokeWidth={2}
        />

        {/* Shot Layer */}
        {mode === "hexbin" ? (
          <g>
            {hexes.map((h) => {
              const r = 4.5 + Math.sqrt(h.fga / maxFga) * 11.5;
              const isHov = hoveredHex?.key === h.key;
              return (
                <polygon
                  key={h.key}
                  points={hexPoints(sx(h.cx), sy(h.cy), r)}
                  fill={diffColor(h.diffVsLg)}
                  fillOpacity={isHov ? 0.98 : 0.78}
                  stroke="var(--bg-surface)"
                  strokeWidth={isHov ? 1.8 : 0.7}
                  onMouseEnter={() => setHoveredHex(h)}
                  onMouseLeave={() => setHoveredHex(null)}
                  className="cursor-pointer transition-opacity"
                />
              );
            })}
          </g>
        ) : (
          <g>
            {shots
              .filter((s) => s.loc_y <= 380)
              .map((s) =>
                s.shot_made ? (
                  <circle
                    key={s.shot_id}
                    cx={sx(s.loc_x)}
                    cy={sy(s.loc_y)}
                    r={3.2}
                    fill="#10b981"
                    fillOpacity={0.72}
                  />
                ) : (
                  <circle
                    key={s.shot_id}
                    cx={sx(s.loc_x)}
                    cy={sy(s.loc_y)}
                    r={2.8}
                    fill="none"
                    stroke="#f43f5e"
                    strokeOpacity={0.62}
                    strokeWidth={1.25}
                  />
                )
              )}
          </g>
        )}
      </svg>

      {/* Legend / Hover Inspector */}
      <div className="mt-3 w-full max-w-[560px] flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-secondary)]">
        {mode === "hexbin" ? (
          hoveredHex ? (
            <div className="num font-medium text-[var(--text-primary)]">
              {hoveredHex.zone}: {hoveredHex.fgm}/{hoveredHex.fga} ({fmtPct(hoveredHex.fgPct)} ·{" "}
              {hoveredHex.diffVsLg >= 0 ? "+" : ""}
              {(hoveredHex.diffVsLg * 100).toFixed(1)}% vs Lg)
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <span>Efficiency vs Lg Avg:</span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#e11d48]" /> Cold
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#64748b]" /> Avg
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#10b981]" /> Hot
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#0d9488]" /> Elite
              </span>
            </div>
          )
        ) : (
          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1">
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Made FG
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="h-2.5 w-2.5 rounded-full border-2 border-rose-500" /> Missed FG
            </span>
          </div>
        )}
        <span className="text-[var(--text-muted)]">Hex size = shot volume</span>
      </div>
    </div>
  );
}
