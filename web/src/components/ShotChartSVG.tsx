"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import type { ShotPoint, ShotZoneSummary } from "@/lib/types";
import { fmtPct } from "@/lib/api";

export type ShotChartMode = "heatmap" | "scatter";

interface ShotChartSVGProps {
  shots: ShotPoint[];
  zones: ShotZoneSummary[];
  mode: ShotChartMode;
}

interface HoverSpot {
  x: number;
  y: number;
  fga: number;
  fgm: number;
  zone: string;
}

const W = 500;
const H = 420;
const sx = (x: number) => x + 250;
const sy = (y: number) => 372 - y;

/**
 * Regulation NBA half-court visualization in NBA coordinate system:
 * X in [-250, 250] (50 ft wide, 10 units = 1 ft), Y in [-47.5, 372.5] (hoop at 0,0).
 *
 * Modes:
 *  - `heatmap`: Smooth Gaussian KDE shot-density heatmap under crisp court lines
 *  - `scatter`: Classic Basketball-Reference style ○ (made) / × (missed) markers
 */
export function ShotChartSVG({ shots, mode }: ShotChartSVGProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [hoveredShot, setHoveredShot] = useState<ShotPoint | null>(null);
  const [hoverSpot, setHoverSpot] = useState<HoverSpot | null>(null);

  const validShots = useMemo(
    () => shots.filter((s) => s.loc_y <= 372 && s.loc_y >= -52 && Math.abs(s.loc_x) <= 252),
    [shots]
  );

  // Fast O(N * K) splat-based Gaussian KDE heatmap on a 125x105 grid (runs in <2ms for 2,500 shots)
  useEffect(() => {
    if (mode !== "heatmap") return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.clearRect(0, 0, W, H);
    if (validShots.length === 0) return;

    const gw = 125;
    const gh = 105;
    const scaleX = gw / W;
    const scaleY = gh / H;
    const sigma = 5.4; // ~2.1 ft bandwidth in grid units
    const radius = Math.ceil(sigma * 3);
    const inv2s2 = 1 / (2 * sigma * sigma);

    // Precompute separable 1D Gaussian kernel
    const kLen = radius * 2 + 1;
    const kernel = new Float32Array(kLen);
    for (let i = -radius; i <= radius; i++) {
      kernel[i + radius] = Math.exp(-(i * i) * inv2s2);
    }

    const dens = new Float32Array(gw * gh);
    for (let i = 0; i < validShots.length; i++) {
      const gx = Math.round(sx(validShots[i].loc_x) * scaleX);
      const gy = Math.round(sy(validShots[i].loc_y) * scaleY);
      const x0 = Math.max(0, gx - radius);
      const x1 = Math.min(gw - 1, gx + radius);
      const y0 = Math.max(0, gy - radius);
      const y1 = Math.min(gh - 1, gy + radius);
      for (let y = y0; y <= y1; y++) {
        const wy = kernel[y - gy + radius];
        const rowOff = y * gw;
        for (let x = x0; x <= x1; x++) {
          dens[rowOff + x] += wy * kernel[x - gx + radius];
        }
      }
    }

    let maxDens = 0;
    for (let i = 0; i < dens.length; i++) {
      if (dens[i] > maxDens) maxDens = dens[i];
    }
    if (maxDens <= 0) return;

    const off = document.createElement("canvas");
    off.width = gw;
    off.height = gh;
    const octx = off.getContext("2d");
    if (!octx) return;
    const img = octx.createImageData(gw, gh);
    const isDark = document.documentElement.classList.contains("dark");

    for (let i = 0; i < dens.length; i++) {
      const norm = Math.pow(dens[i] / maxDens, 0.55);
      if (norm < 0.08) continue;

      let r: number;
      let g: number;
      let b: number;
      if (norm < 0.4) {
        const t = (norm - 0.08) / 0.32;
        r = Math.round(59 + t * (245 - 59));
        g = Math.round(130 + t * (158 - 130));
        b = Math.round(246 + t * (11 - 246));
      } else if (norm < 0.72) {
        const t = (norm - 0.4) / 0.32;
        r = Math.round(245 + t * (239 - 245));
        g = Math.round(158 + t * (68 - 158));
        b = Math.round(11 + t * (38 - 11));
      } else {
        const t = Math.min(1, (norm - 0.72) / 0.28);
        r = Math.round(239 + t * (185 - 239));
        g = Math.round(68 - t * 40);
        b = Math.round(38 - t * 10);
      }

      const a = Math.round(Math.min(1, norm * 1.1) * (isDark ? 225 : 205));
      img.data[i * 4] = r;
      img.data[i * 4 + 1] = g;
      img.data[i * 4 + 2] = b;
      img.data[i * 4 + 3] = a;
    }

    octx.putImageData(img, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(off, 0, 0, W, H);
  }, [validShots, mode]);

  const handleHeatmapMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (mode !== "heatmap" || validShots.length === 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * W;
    const py = ((e.clientY - rect.top) / rect.height) * H;
    const r2 = 25 * 25; // 2.5 ft inspection radius
    let fga = 0;
    let fgm = 0;
    const zoneCounts: Record<string, number> = {};
    for (let i = 0; i < validShots.length; i++) {
      const dx = sx(validShots[i].loc_x) - px;
      const dy = sy(validShots[i].loc_y) - py;
      if (dx * dx + dy * dy <= r2) {
        fga += 1;
        if (validShots[i].shot_made) fgm += 1;
        const z = validShots[i].shot_zone_basic;
        zoneCounts[z] = (zoneCounts[z] || 0) + 1;
      }
    }
    if (fga === 0) {
      setHoverSpot(null);
      return;
    }
    const topZone = Object.entries(zoneCounts).sort((a, b) => b[1] - a[1])[0]?.[0] ?? "Area";
    setHoverSpot({ x: px, y: py, fga, fgm, zone: topZone });
  };

  return (
    <div className="relative flex flex-col items-center">
      <div className="relative w-full max-w-[540px] aspect-[500/420] border border-[var(--border-subtle)] bg-[var(--bg-canvas)] overflow-hidden">
        {/* Smooth Gaussian Heatmap Canvas */}
        <canvas
          ref={canvasRef}
          width={W}
          height={H}
          className={`absolute inset-0 w-full h-full pointer-events-none ${
            mode === "heatmap" ? "block" : "hidden"
          }`}
        />

        {/* Regulation NBA Half-Court SVG + Interactive Layer */}
        <svg
          viewBox={`0 0 ${W} ${H}`}
          onMouseMove={handleHeatmapMove}
          onMouseLeave={() => {
            setHoverSpot(null);
            setHoveredShot(null);
          }}
          className="absolute inset-0 w-full h-full select-none"
        >
          {/* Paint / Key (16 ft wide x 19 ft tall) */}
          <rect
            x={sx(-80)}
            y={sy(142.5)}
            width={160}
            height={190}
            fill="none"
            stroke="currentColor"
            className="text-[var(--text-primary)] opacity-35"
            strokeWidth={1.5}
          />

          {/* Free-throw circle (6 ft radius) */}
          <circle
            cx={sx(0)}
            cy={sy(142.5)}
            r={60}
            fill="none"
            stroke="currentColor"
            className="text-[var(--text-primary)] opacity-28"
            strokeWidth={1.5}
          />

          {/* Corner 3 lines (22 ft from center, up to y = 92.5) */}
          <line
            x1={sx(-220)}
            y1={sy(-47.5)}
            x2={sx(-220)}
            y2={sy(92.5)}
            stroke="currentColor"
            className="text-[var(--text-primary)] opacity-50"
            strokeWidth={1.7}
          />
          <line
            x1={sx(220)}
            y1={sy(-47.5)}
            x2={sx(220)}
            y2={sy(92.5)}
            stroke="currentColor"
            className="text-[var(--text-primary)] opacity-50"
            strokeWidth={1.7}
          />

          {/* 3-Point Arc (23.75 ft radius = 237.5 units) */}
          <path
            d={`M ${sx(-220)} ${sy(92.5)} A 237.5 237.5 0 0 1 ${sx(220)} ${sy(92.5)}`}
            fill="none"
            stroke="currentColor"
            className="text-[var(--text-primary)] opacity-50"
            strokeWidth={1.7}
          />

          {/* Restricted Area Arc (4 ft radius) */}
          <path
            d={`M ${sx(-40)} ${sy(0)} A 40 40 0 0 1 ${sx(40)} ${sy(0)}`}
            fill="none"
            stroke="currentColor"
            className="text-[var(--text-primary)] opacity-45"
            strokeWidth={1.4}
          />

          {/* Backboard & Rim */}
          <line
            x1={sx(-30)}
            y1={sy(-7.5)}
            x2={sx(30)}
            y2={sy(-7.5)}
            stroke="currentColor"
            className="text-[var(--text-primary)] opacity-70"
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

          {/* Heatmap local-area inspection ring */}
          {mode === "heatmap" && hoverSpot && (
            <circle
              cx={hoverSpot.x}
              cy={hoverSpot.y}
              r={25}
              fill="none"
              stroke="currentColor"
              strokeDasharray="3 2"
              className="text-[var(--text-primary)] opacity-60 pointer-events-none"
              strokeWidth={1.2}
            />
          )}

          {/* Crisp Make / Miss Scatter Layer (○ = made, × = missed) */}
          {mode === "scatter" && (
            <g>
              {validShots.map((s) => {
                const cx = sx(s.loc_x);
                const cy = sy(s.loc_y);
                const isHov = hoveredShot?.shot_id === s.shot_id;
                if (s.shot_made) {
                  return (
                    <circle
                      key={s.shot_id}
                      cx={cx}
                      cy={cy}
                      r={isHov ? 5.2 : 3.3}
                      fill={isHov ? "#10b981" : "none"}
                      fillOpacity={0.35}
                      stroke="#10b981"
                      strokeOpacity={isHov ? 1 : 0.85}
                      strokeWidth={isHov ? 2.2 : 1.5}
                      onMouseEnter={() => setHoveredShot(s)}
                      onMouseLeave={() => setHoveredShot(null)}
                      className="cursor-pointer"
                    />
                  );
                }
                const d = isHov ? 4.2 : 2.7;
                return (
                  <g
                    key={s.shot_id}
                    onMouseEnter={() => setHoveredShot(s)}
                    onMouseLeave={() => setHoveredShot(null)}
                    className="cursor-pointer"
                  >
                    <circle cx={cx} cy={cy} r={5} fill="transparent" />
                    <path
                      d={`M ${(cx - d).toFixed(1)} ${(cy - d).toFixed(1)} L ${(cx + d).toFixed(1)} ${(cy + d).toFixed(1)} M ${(cx + d).toFixed(1)} ${(cy - d).toFixed(1)} L ${(cx - d).toFixed(1)} ${(cy + d).toFixed(1)}`}
                      stroke="#f43f5e"
                      strokeOpacity={isHov ? 1 : 0.62}
                      strokeWidth={isHov ? 2 : 1.35}
                    />
                  </g>
                );
              })}
            </g>
          )}
        </svg>
      </div>

      {/* Legend / Hover Inspector */}
      <div className="mt-2.5 w-full max-w-[540px] flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-secondary)]">
        {mode === "heatmap" ? (
          hoverSpot ? (
            <div className="num font-semibold text-[var(--text-primary)]">
              {hoverSpot.zone} (spot): {hoverSpot.fgm}/{hoverSpot.fga} (
              {fmtPct(hoverSpot.fgm / hoverSpot.fga)})
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <span>Shot Volume Density:</span>
              <span
                className="w-24 h-2.5 inline-block border border-[var(--border-subtle)]"
                style={{
                  background:
                    "linear-gradient(90deg, rgba(59,130,246,0.65), rgba(245,158,11,0.85), rgba(220,38,38,0.95))",
                }}
              />
              <span>Low → High</span>
            </div>
          )
        ) : hoveredShot ? (
          <div className="num font-semibold text-[var(--text-primary)]">
            {hoveredShot.player_name} ({hoveredShot.team_abbr}) · {hoveredShot.shot_zone_basic} ·{" "}
            {hoveredShot.shot_distance} ft ·{" "}
            <span
              className={
                hoveredShot.shot_made
                  ? "text-emerald-700 dark:text-emerald-400"
                  : "text-rose-700 dark:text-rose-400"
              }
            >
              {hoveredShot.shot_made ? "Made" : "Missed"}
            </span>
          </div>
        ) : (
          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1">
              <span className="h-2.5 w-2.5 rounded-full border-2 border-emerald-500 inline-block" />{" "}
              Made FG
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="text-rose-500 font-bold leading-none">×</span> Missed FG
            </span>
          </div>
        )}
        <span className="text-[var(--text-muted)] num">
          {mode === "heatmap"
            ? "Hover court to inspect spot FG%"
            : `${validShots.length.toLocaleString()} shots plotted`}
        </span>
      </div>
    </div>
  );
}
