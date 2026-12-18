"use client";

import React, { useState } from "react";

const NBA_TO_ESPN_LOGO: Record<string, string> = {
  GSW: "gs",
  NOP: "no",
  NYK: "ny",
  SAS: "sa",
  UTA: "utah",
  WAS: "wsh",
};

export function getTeamLogoUrl(abbr: string): string {
  const up = (abbr || "").trim().toUpperCase();
  const code = NBA_TO_ESPN_LOGO[up] || up.toLowerCase();
  return `https://a.espncdn.com/i/teamlogos/nba/500/${code}.png`;
}

export function TeamLogo({
  abbr,
  name,
  color = "#475569",
  size = 24,
  className = "",
}: {
  abbr: string;
  name?: string;
  color?: string;
  size?: number;
  className?: string;
}) {
  const [failed, setFailed] = useState(false);

  if (!abbr || failed) {
    return (
      <span
        style={{ width: size, height: size, backgroundColor: color, fontSize: Math.max(8, Math.round(size * 0.34)) }}
        className={`inline-flex items-center justify-center rounded-full text-white font-black tracking-tighter shrink-0 select-none ${className}`}
      >
        {(abbr || "NBA").slice(0, 3)}
      </span>
    );
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={getTeamLogoUrl(abbr)}
      alt={name ? `${name} logo` : `${abbr} logo`}
      width={size}
      height={size}
      loading="lazy"
      decoding="async"
      onError={() => setFailed(true)}
      style={{ width: size, height: size }}
      className={`object-contain shrink-0 select-none ${className}`}
    />
  );
}
