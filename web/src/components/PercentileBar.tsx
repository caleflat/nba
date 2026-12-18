"use client";

import React from "react";
import { fmtSigned } from "@/lib/api";

interface PercentileBarProps {
  value: number;
  percentile: number; // 0..100
  signed?: boolean;
  suffix?: string;
  digits?: number;
}

export function percentileColor(pct: number): { bar: string; text: string } {
  if (pct >= 92) return { bar: "bg-teal-500 dark:bg-teal-400", text: "text-teal-700 dark:text-teal-300" };
  if (pct >= 75) return { bar: "bg-emerald-500 dark:bg-emerald-400", text: "text-emerald-700 dark:text-emerald-300" };
  if (pct >= 55) return { bar: "bg-sky-500/80 dark:bg-sky-400/80", text: "text-sky-700 dark:text-sky-300" };
  if (pct >= 35) return { bar: "bg-slate-400 dark:bg-slate-500", text: "text-[var(--text-secondary)]" };
  if (pct >= 15) return { bar: "bg-amber-500 dark:bg-amber-400", text: "text-amber-700 dark:text-amber-300" };
  return { bar: "bg-rose-500 dark:bg-rose-400", text: "text-rose-700 dark:text-rose-300" };
}

export function PercentileBar({
  value,
  percentile,
  signed = true,
  suffix = "",
  digits = 1,
}: PercentileBarProps) {
  const clamped = Math.max(2, Math.min(100, percentile));
  const { bar, text } = percentileColor(percentile);
  const label = signed ? fmtSigned(value, digits) : value.toFixed(digits);

  return (
    <div
      className="flex flex-col gap-0.5 min-w-[66px]"
      title={`${Math.round(percentile)}th percentile`}
    >
      <div className="flex items-baseline justify-between gap-1.5">
        <span className={`num text-xs font-semibold ${text}`}>
          {label}
          {suffix}
        </span>
        <span className="num text-[10px] text-[var(--text-muted)]">{Math.round(percentile)}</span>
      </div>
      <div className="h-1.5 w-full rounded-full bg-[var(--bg-subtle)] overflow-hidden">
        <div className={`h-full rounded-full ${bar}`} style={{ width: `${clamped}%` }} />
      </div>
    </div>
  );
}
