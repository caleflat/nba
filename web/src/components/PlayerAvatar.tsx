"use client";

import React, { useState } from "react";

export function PlayerAvatar({
  playerId,
  name,
  teamColor = "#475569",
  size = 64,
  className = "",
}: {
  playerId: number;
  name: string;
  teamColor?: string;
  size?: number;
  className?: string;
}) {
  const [failed, setFailed] = useState(false);
  const initials = name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? "")
    .join("");

  if (!playerId || failed) {
    return (
      <div
        style={{ width: size, height: size, backgroundColor: teamColor }}
        className={`rounded-full flex items-center justify-center text-white font-black tracking-tight shrink-0 select-none ${className}`}
      >
        <span style={{ fontSize: Math.max(12, Math.round(size * 0.34)) }}>{initials || "NBA"}</span>
      </div>
    );
  }

  return (
    <div
      style={{ width: size, height: size, borderColor: teamColor }}
      className={`rounded-full overflow-hidden border-2 bg-[var(--bg-subtle)] shrink-0 flex items-end justify-center ${className}`}
    >
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={`https://cdn.nba.com/headshots/nba/latest/260x190/${playerId}.png`}
        alt={name}
        width={size}
        height={size}
        loading="lazy"
        decoding="async"
        onError={() => setFailed(true)}
        className="w-full h-full object-cover object-top scale-110"
      />
    </div>
  );
}
