"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowDown, ArrowUp, Plus, RotateCcw, SlidersHorizontal, X } from "lucide-react";
import { useAppContext } from "@/components/AppProvider";
import { TeamLogo } from "@/components/TeamLogo";
import { api, fmtPct, fmtSigned } from "@/lib/api";
import type { PlayerStat } from "@/lib/types";

type ViewTab = "standard" | "defense" | "advanced";

type SortKey =
  | "ppg"
  | "rpg"
  | "dreb_pg"
  | "apg"
  | "spg"
  | "bpg"
  | "stocks_pg"
  | "pf_pg"
  | "mpg"
  | "gp"
  | "age"
  | "fg_pct"
  | "fg3m_pg"
  | "fg3_pct"
  | "ft_pct"
  | "ts_pct"
  | "efg_pct"
  | "usg_pct"
  | "ast_pct"
  | "reb_pct"
  | "off_rating"
  | "def_rating"
  | "net_rating"
  | "def_on_off"
  | "plus_minus_pg";

interface ColumnDef {
  key: SortKey;
  label: string;
  title?: string;
  defaultDir?: "asc" | "desc";
}

const VIEW_COLUMNS: Record<ViewTab, ColumnDef[]> = {
  standard: [
    { key: "gp", label: "G", title: "Games Played" },
    { key: "mpg", label: "MP", title: "Minutes" },
    { key: "ppg", label: "PTS", title: "Points" },
    { key: "rpg", label: "TRB", title: "Total Rebounds" },
    { key: "apg", label: "AST", title: "Assists" },
    { key: "spg", label: "STL", title: "Steals" },
    { key: "bpg", label: "BLK", title: "Blocks" },
    { key: "fg_pct", label: "FG%", title: "Field Goal Percentage" },
    { key: "fg3m_pg", label: "3P", title: "3-Pointers Made" },
    { key: "fg3_pct", label: "3P%", title: "3-Point Percentage" },
    { key: "ft_pct", label: "FT%", title: "Free Throw Percentage" },
    { key: "ts_pct", label: "TS%", title: "True Shooting Percentage" },
    { key: "plus_minus_pg", label: "+/-", title: "Plus/Minus per Game" },
  ],
  defense: [
    { key: "gp", label: "G", title: "Games Played" },
    { key: "mpg", label: "MP", title: "Minutes" },
    {
      key: "def_rating",
      label: "DRtg",
      title: "On-Court Defensive Rating (opponent pts allowed per 100 poss; lower is better)",
      defaultDir: "asc",
    },
    {
      key: "def_on_off",
      label: "Def On/Off",
      title: "Team DRtg with player ON minus OFF from PBP stints (negative = team defends better with player on court)",
      defaultDir: "asc",
    },
    { key: "spg", label: "STL", title: "Steals" },
    { key: "bpg", label: "BLK", title: "Blocks" },
    { key: "stocks_pg", label: "STK", title: "Stocks (Steals + Blocks)" },
    { key: "dreb_pg", label: "DRB", title: "Defensive Rebounds" },
    { key: "pf_pg", label: "PF", title: "Personal Fouls (lower is cleaner)", defaultDir: "asc" },
    { key: "net_rating", label: "NetRtg", title: "On-Court Net Rating (ORtg - DRtg)" },
    { key: "plus_minus_pg", label: "+/-", title: "Plus/Minus per Game" },
  ],
  advanced: [
    { key: "gp", label: "G", title: "Games Played" },
    { key: "mpg", label: "MP", title: "Minutes" },
    { key: "off_rating", label: "ORtg", title: "On-Court Offensive Rating (pts scored per 100 poss)" },
    {
      key: "def_rating",
      label: "DRtg",
      title: "On-Court Defensive Rating (pts allowed per 100 poss; lower is better)",
      defaultDir: "asc",
    },
    { key: "net_rating", label: "NetRtg", title: "On-Court Net Rating (ORtg - DRtg)" },
    {
      key: "def_on_off",
      label: "Def On/Off",
      title: "Defensive On/Off impact per 100 possessions (negative = better defense)",
      defaultDir: "asc",
    },
    { key: "usg_pct", label: "USG%", title: "Usage Rate" },
    { key: "ts_pct", label: "TS%", title: "True Shooting Percentage" },
    { key: "efg_pct", label: "eFG%", title: "Effective Field Goal Percentage" },
    { key: "ast_pct", label: "AST%", title: "Assist Percentage" },
    { key: "reb_pct", label: "TRB%", title: "Total Rebound Percentage" },
    { key: "plus_minus_pg", label: "+/-", title: "Plus/Minus per Game" },
  ],
};

interface CustomFilterMetric {
  key: string;
  label: string;
  group: "Scoring & Box" | "Shooting" | "Defense & Impact";
  isPct?: boolean;
  defaultOp?: "gte" | "lte" | "eq";
  placeholder: string;
}

const CUSTOM_FILTER_METRICS: CustomFilterMetric[] = [
  { key: "ppg", label: "PPG", group: "Scoring & Box", defaultOp: "gte", placeholder: "20" },
  { key: "rpg", label: "TRB/G", group: "Scoring & Box", defaultOp: "gte", placeholder: "8" },
  { key: "apg", label: "AST/G", group: "Scoring & Box", defaultOp: "gte", placeholder: "6" },
  { key: "mpg", label: "MPG", group: "Scoring & Box", defaultOp: "gte", placeholder: "25" },
  { key: "gp", label: "GP", group: "Scoring & Box", defaultOp: "gte", placeholder: "20" },
  { key: "tov_pg", label: "TOV/G", group: "Scoring & Box", defaultOp: "lte", placeholder: "2.5" },
  { key: "age", label: "Age", group: "Scoring & Box", defaultOp: "eq", placeholder: "22" },
  { key: "fg_pct", label: "FG%", group: "Shooting", isPct: true, defaultOp: "gte", placeholder: "50" },
  { key: "fg3_pct", label: "3P%", group: "Shooting", isPct: true, defaultOp: "gte", placeholder: "40" },
  { key: "fg3m_pg", label: "3PM/G", group: "Shooting", defaultOp: "gte", placeholder: "2.5" },
  { key: "ft_pct", label: "FT%", group: "Shooting", isPct: true, defaultOp: "gte", placeholder: "85" },
  { key: "ts_pct", label: "TS%", group: "Shooting", isPct: true, defaultOp: "gte", placeholder: "60" },
  { key: "efg_pct", label: "eFG%", group: "Shooting", isPct: true, defaultOp: "gte", placeholder: "55" },
  { key: "usg_pct", label: "USG%", group: "Shooting", isPct: true, defaultOp: "gte", placeholder: "25" },
  { key: "def_rating", label: "DRtg", group: "Defense & Impact", defaultOp: "lte", placeholder: "108" },
  { key: "def_on_off", label: "Def On/Off", group: "Defense & Impact", defaultOp: "lte", placeholder: "-4" },
  { key: "off_rating", label: "ORtg", group: "Defense & Impact", defaultOp: "gte", placeholder: "118" },
  { key: "net_rating", label: "NetRtg", group: "Defense & Impact", defaultOp: "gte", placeholder: "5" },
  { key: "stocks_pg", label: "Stocks/G", group: "Defense & Impact", defaultOp: "gte", placeholder: "2.0" },
  { key: "spg", label: "STL/G", group: "Defense & Impact", defaultOp: "gte", placeholder: "1.5" },
  { key: "bpg", label: "BLK/G", group: "Defense & Impact", defaultOp: "gte", placeholder: "1.5" },
  { key: "dreb_pg", label: "DRB/G", group: "Defense & Impact", defaultOp: "gte", placeholder: "6" },
  { key: "pf_pg", label: "PF/G", group: "Defense & Impact", defaultOp: "lte", placeholder: "2.5" },
  { key: "plus_minus_pg", label: "+/-/G", group: "Defense & Impact", defaultOp: "gte", placeholder: "3" },
];

const METRIC_META = new Map(CUSTOM_FILTER_METRICS.map((m) => [m.key, m]));

interface CustomFilterRule {
  id: string;
  metric: string;
  op: "gte" | "lte" | "eq";
  value: number;
}

type AgeBucket = "ALL" | "U23" | "U25" | "PRIME" | "VET";

function ageBucketBounds(bucket: AgeBucket): { min_age?: number; max_age?: number } {
  if (bucket === "U23") return { max_age: 22.99 };
  if (bucket === "U25") return { max_age: 24.99 };
  if (bucket === "PRIME") return { min_age: 25, max_age: 30.99 };
  if (bucket === "VET") return { min_age: 31 };
  return {};
}

function fmtOptNum(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toFixed(digits);
}

function fmtOptSigned(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return fmtSigned(v);
}

function fmtOptPct(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return `${(v * 100).toFixed(1)}%`;
}

function StatsContent() {
  const searchParams = useSearchParams();
  const { season, meta } = useAppContext();

  const initialSort = (searchParams.get("sort") as SortKey) || "ppg";
  const initialView: ViewTab =
    searchParams.get("view") === "defense"
      ? "defense"
      : searchParams.get("view") === "advanced"
        ? "advanced"
        : "standard";

  const [viewTab, setViewTab] = useState<ViewTab>(initialView);
  const [perMode, setPerMode] = useState<"per_game" | "totals" | "per_36">("per_game");
  const [sortBy, setSortBy] = useState<SortKey>(initialSort);
  const [sortDir, setSortDir] = useState<"desc" | "asc">(
    initialSort === "def_rating" || initialSort === "def_on_off" || initialSort === "pf_pg"
      ? "asc"
      : "desc"
  );
  const [team, setTeam] = useState("");
  const [conference, setConference] = useState<"" | "East" | "West">("");
  const [position, setPosition] = useState("ALL");
  const [minGp, setMinGp] = useState(10);
  const [minMpg, setMinMpg] = useState(0);
  const [ageBucket, setAgeBucket] = useState<AgeBucket>("ALL");
  const [search, setSearch] = useState("");

  // Custom filter builder & mobile filter drawer state
  const [showMobileFilters, setShowMobileFilters] = useState(false);
  const [showCustomBuilder, setShowCustomBuilder] = useState(false);
  const [customFilters, setCustomFilters] = useState<CustomFilterRule[]>([]);
  const [draftMetric, setDraftMetric] = useState("ppg");
  const [draftOp, setDraftOp] = useState<"gte" | "lte" | "eq">("gte");
  const [draftValue, setDraftValue] = useState("");

  const serializedFilters = useMemo(() => {
    if (customFilters.length === 0) return undefined;
    return customFilters.map((f) => `${f.metric}:${f.op}:${f.value}`).join(",");
  }, [customFilters]);

  const ageBounds = ageBucketBounds(ageBucket);

  const queryParams = {
    season,
    per_mode: perMode,
    team: team || undefined,
    conference: conference || undefined,
    position: position === "ALL" ? undefined : position,
    min_gp: minGp,
    min_mpg: minMpg > 0 ? minMpg : undefined,
    min_age: ageBounds.min_age,
    max_age: ageBounds.max_age,
    filters: serializedFilters,
    search: search.trim() || undefined,
    sort_by: sortBy,
    sort_dir: sortDir,
    limit: 120,
  };

  const initialCached = api.peekPlayers(queryParams);
  const [players, setPlayers] = useState<PlayerStat[]>(() => initialCached?.players ?? []);
  const [totalCount, setTotalCount] = useState(() => initialCached?.total_count ?? 0);
  const [loading, setLoading] = useState(() => !initialCached);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const params = {
      season,
      per_mode: perMode,
      team: team || undefined,
      conference: conference || undefined,
      position: position === "ALL" ? undefined : position,
      min_gp: minGp,
      min_mpg: minMpg > 0 ? minMpg : undefined,
      min_age: ageBounds.min_age,
      max_age: ageBounds.max_age,
      filters: serializedFilters,
      search: search.trim() || undefined,
      sort_by: sortBy,
      sort_dir: sortDir,
      limit: 120,
    };
    const cached = api.peekPlayers(params);
    if (cached) {
      setPlayers(cached.players);
      setTotalCount(cached.total_count);
      setLoading(false);
      return;
    }

    setError(null);
    const delay = search.trim() ? 140 : 0;
    const timer = window.setTimeout(() => {
      if (players.length === 0) setLoading(true);
      api
        .getPlayers(params)
        .then((res) => {
          if (!cancelled) {
            setPlayers(res.players);
            setTotalCount(res.total_count);
          }
        })
        .catch((err: Error) => {
          if (!cancelled) setError(err.message);
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }, delay);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    season,
    perMode,
    team,
    conference,
    position,
    minGp,
    minMpg,
    ageBucket,
    serializedFilters,
    search,
    sortBy,
    sortDir,
  ]);

  const columns = VIEW_COLUMNS[viewTab];

  const handleViewChange = (next: ViewTab) => {
    setViewTab(next);
    const nextKeys = new Set(VIEW_COLUMNS[next].map((c) => c.key));
    if (!nextKeys.has(sortBy)) {
      if (next === "defense") {
        setSortBy("def_rating");
        setSortDir("asc");
      } else if (next === "advanced") {
        setSortBy("net_rating");
        setSortDir("desc");
      } else {
        setSortBy("ppg");
        setSortDir("desc");
      }
    }
  };

  const toggleSort = (col: ColumnDef) => {
    if (sortBy === col.key) {
      setSortDir((prev) => (prev === "desc" ? "asc" : "desc"));
    } else {
      setSortBy(col.key);
      setSortDir(col.defaultDir ?? "desc");
    }
  };

  const addCustomFilter = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const num = Number(draftValue);
    if (draftValue.trim() === "" || Number.isNaN(num)) return;
    setCustomFilters((prev) => {
      // Replace existing rule for same metric + op so chips stay clean
      const filtered = prev.filter((r) => !(r.metric === draftMetric && r.op === draftOp));
      return [
        ...filtered,
        {
          id: `${draftMetric}:${draftOp}:${Date.now()}`,
          metric: draftMetric,
          op: draftOp,
          value: num,
        },
      ];
    });
    setDraftValue("");
  };

  const removeCustomFilter = (id: string) => {
    setCustomFilters((prev) => prev.filter((r) => r.id !== id));
  };

  const hasNonDefaultFilters =
    team !== "" ||
    conference !== "" ||
    position !== "ALL" ||
    minGp !== 10 ||
    minMpg !== 0 ||
    ageBucket !== "ALL" ||
    search.trim() !== "" ||
    customFilters.length > 0;

  const resetAllFilters = () => {
    setTeam("");
    setConference("");
    setPosition("ALL");
    setMinGp(10);
    setMinMpg(0);
    setAgeBucket("ALL");
    setSearch("");
    setCustomFilters([]);
  };

  const applyPreset = (
    preset: "scorers20" | "eliteDefense" | "stocks2" | "club504090" | "u23"
  ) => {
    setTeam("");
    setConference("");
    setPosition("ALL");
    setSearch("");
    if (preset === "scorers20") {
      setViewTab("standard");
      setPerMode("per_game");
      setMinGp(10);
      setMinMpg(0);
      setAgeBucket("ALL");
      setCustomFilters([{ id: "p-ppg", metric: "ppg", op: "gte", value: 20 }]);
      setSortBy("ppg");
      setSortDir("desc");
    } else if (preset === "eliteDefense") {
      setViewTab("defense");
      setPerMode("per_game");
      setMinGp(10);
      setMinMpg(20);
      setAgeBucket("ALL");
      setCustomFilters([{ id: "p-drtg", metric: "def_rating", op: "lte", value: 108 }]);
      setSortBy("def_rating");
      setSortDir("asc");
    } else if (preset === "stocks2") {
      setViewTab("defense");
      setPerMode("per_game");
      setMinGp(10);
      setMinMpg(15);
      setAgeBucket("ALL");
      setCustomFilters([{ id: "p-stk", metric: "stocks_pg", op: "gte", value: 2 }]);
      setSortBy("stocks_pg");
      setSortDir("desc");
    } else if (preset === "club504090") {
      setViewTab("standard");
      setPerMode("per_game");
      setMinGp(10);
      setMinMpg(15);
      setAgeBucket("ALL");
      setCustomFilters([
        { id: "p-fg", metric: "fg_pct", op: "gte", value: 50 },
        { id: "p-3p", metric: "fg3_pct", op: "gte", value: 40 },
        { id: "p-ft", metric: "ft_pct", op: "gte", value: 90 },
      ]);
      setSortBy("ts_pct");
      setSortDir("desc");
    } else if (preset === "u23") {
      setViewTab("standard");
      setPerMode("per_game");
      setMinGp(10);
      setMinMpg(15);
      setAgeBucket("U23");
      setCustomFilters([]);
      setSortBy("ppg");
      setSortDir("desc");
    }
  };

  const renderCell = (p: PlayerStat, key: SortKey) => {
    const stocksPg = p.stocks_pg ?? Number((p.spg + p.bpg).toFixed(1));
    const stocksTot = p.stocks_total ?? p.stl_total + p.blk_total;
    const drebTot = p.dreb_total ?? Math.round(p.dreb_pg * p.gp);
    const pfTot = p.pf_total ?? Math.round(p.pf_pg * p.gp);

    switch (key) {
      case "gp":
        return (
          <td key={key} className="px-1.5 py-1 text-right text-[var(--text-secondary)]">
            {p.gp}
          </td>
        );
      case "mpg":
        return (
          <td key={key} className="px-1.5 py-1 text-right text-[var(--text-secondary)]">
            {perMode === "totals" ? Math.round(p.minutes) : p.mpg.toFixed(1)}
          </td>
        );
      case "ppg":
        return (
          <td key={key} className="px-1.5 py-1 text-right font-bold">
            {perMode === "totals" ? p.pts_total : p.ppg.toFixed(1)}
          </td>
        );
      case "rpg":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {perMode === "totals" ? p.reb_total : p.rpg.toFixed(1)}
          </td>
        );
      case "dreb_pg":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {perMode === "totals" ? drebTot : p.dreb_pg.toFixed(1)}
          </td>
        );
      case "apg":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {perMode === "totals" ? p.ast_total : p.apg.toFixed(1)}
          </td>
        );
      case "spg":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {perMode === "totals" ? p.stl_total : p.spg.toFixed(1)}
          </td>
        );
      case "bpg":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {perMode === "totals" ? p.blk_total : p.bpg.toFixed(1)}
          </td>
        );
      case "stocks_pg":
        return (
          <td key={key} className="px-1.5 py-1 text-right font-bold">
            {perMode === "totals" ? stocksTot : stocksPg.toFixed(1)}
          </td>
        );
      case "pf_pg":
        return (
          <td key={key} className="px-1.5 py-1 text-right text-[var(--text-secondary)]">
            {perMode === "totals" ? pfTot : p.pf_pg.toFixed(1)}
          </td>
        );
      case "fg_pct":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {fmtPct(p.fg_pct)}
          </td>
        );
      case "fg3m_pg":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {perMode === "totals" ? p.fg3m_total : p.fg3m_pg.toFixed(1)}
          </td>
        );
      case "fg3_pct":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {fmtPct(p.fg3_pct)}
          </td>
        );
      case "ft_pct":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {fmtPct(p.ft_pct)}
          </td>
        );
      case "ts_pct":
        return (
          <td key={key} className="px-1.5 py-1 text-right font-semibold">
            {fmtPct(p.ts_pct)}
          </td>
        );
      case "efg_pct":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {fmtPct(p.efg_pct)}
          </td>
        );
      case "usg_pct":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {fmtOptPct(p.usg_pct)}
          </td>
        );
      case "ast_pct":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {fmtOptPct(p.ast_pct)}
          </td>
        );
      case "reb_pct":
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            {fmtOptPct(p.reb_pct)}
          </td>
        );
      case "off_rating":
        return (
          <td key={key} className="px-1.5 py-1 text-right font-semibold">
            {fmtOptNum(p.off_rating)}
          </td>
        );
      case "def_rating": {
        const drtg = p.def_rating;
        const tone =
          drtg === null || drtg === undefined
            ? "text-[var(--text-muted)]"
            : drtg <= 108
              ? "text-emerald-700 dark:text-emerald-400"
              : drtg >= 117
                ? "text-rose-700 dark:text-rose-400"
                : "";
        return (
          <td key={key} className={`px-1.5 py-1 text-right font-bold ${tone}`}>
            {fmtOptNum(drtg)}
          </td>
        );
      }
      case "def_on_off": {
        const val = p.def_on_off;
        const tone =
          val === null || val === undefined
            ? "text-[var(--text-muted)]"
            : val <= -2.0
              ? "text-emerald-700 dark:text-emerald-400"
              : val >= 2.0
                ? "text-rose-700 dark:text-rose-400"
                : "text-[var(--text-secondary)]";
        return (
          <td key={key} className={`px-1.5 py-1 text-right font-semibold ${tone}`}>
            {fmtOptSigned(val)}
          </td>
        );
      }
      case "net_rating": {
        const net = p.net_rating;
        const tone =
          net === null || net === undefined
            ? "text-[var(--text-muted)]"
            : net > 0
              ? "text-emerald-700 dark:text-emerald-400"
              : net < 0
                ? "text-rose-700 dark:text-rose-400"
                : "text-[var(--text-muted)]";
        return (
          <td key={key} className={`px-1.5 py-1 text-right font-semibold ${tone}`}>
            {fmtOptSigned(net)}
          </td>
        );
      }
      case "plus_minus_pg":
        return (
          <td
            key={key}
            className={`px-2 py-1 text-right font-semibold ${
              p.plus_minus_pg > 0
                ? "text-emerald-700 dark:text-emerald-400"
                : p.plus_minus_pg < 0
                  ? "text-rose-700 dark:text-rose-400"
                  : "text-[var(--text-muted)]"
            }`}
          >
            {fmtSigned(p.plus_minus_pg)}
          </td>
        );
      default:
        return (
          <td key={key} className="px-1.5 py-1 text-right">
            —
          </td>
        );
    }
  };

  const draftMeta = METRIC_META.get(draftMetric);

  return (
    <div className="space-y-3">
      {/* Header Row: Title + View Tabs + Per-Mode Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-2">
        <div className="flex flex-wrap items-center gap-5">
          <h1 className="text-base font-black tracking-tight">
            {season} Player Stats{" "}
            <span className="font-normal text-xs text-[var(--text-muted)] num">({totalCount})</span>
          </h1>

          {/* Stat Category View Tabs */}
          <div className="flex items-center gap-4">
            {(
              [
                { id: "standard", label: "Standard" },
                { id: "defense", label: "Defense" },
                { id: "advanced", label: "Advanced" },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => handleViewChange(tab.id)}
                className={`text-xs font-semibold pb-0.5 border-b-2 cursor-pointer ${
                  viewTab === tab.id
                    ? "border-[var(--accent)] text-[var(--text-primary)]"
                    : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {/* Per-Mode Switcher (relevant for box stats in Standard & Defense) */}
          {viewTab !== "advanced" && (
            <div className="flex items-center gap-3 border-l border-[var(--border-subtle)] pl-4">
              {(
                [
                  { id: "per_game", label: "Per Game" },
                  { id: "totals", label: "Totals" },
                  { id: "per_36", label: "Per 36" },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setPerMode(m.id)}
                  className={`text-[11px] font-semibold pb-0.5 border-b cursor-pointer ${
                    perMode === m.id
                      ? "border-[var(--text-primary)] text-[var(--text-primary)]"
                      : "border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Quick Presets */}
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="text-[10px] font-bold uppercase text-[var(--text-muted)] mr-0.5">
            Presets:
          </span>
          <button
            type="button"
            onClick={() => applyPreset("scorers20")}
            className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 hover:bg-[var(--bg-subtle)] cursor-pointer"
          >
            20+ PPG
          </button>
          <button
            type="button"
            onClick={() => applyPreset("eliteDefense")}
            className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 hover:bg-[var(--bg-subtle)] cursor-pointer"
          >
            Elite Defense
          </button>
          <button
            type="button"
            onClick={() => applyPreset("stocks2")}
            className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 hover:bg-[var(--bg-subtle)] cursor-pointer"
          >
            2+ Stocks
          </button>
          <button
            type="button"
            onClick={() => applyPreset("club504090")}
            className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 hover:bg-[var(--bg-subtle)] cursor-pointer"
          >
            50/40/90
          </button>
          <button
            type="button"
            onClick={() => applyPreset("u23")}
            className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 hover:bg-[var(--bg-subtle)] cursor-pointer"
          >
            U23
          </button>
        </div>
      </div>

      {/* Primary Filter Bar */}
      <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 space-y-2">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search player..."
            className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-[16px] sm:text-xs flex-1 min-w-[140px] sm:flex-none sm:w-40 focus:outline-none focus:border-[var(--accent)]"
          />

          {/* Mobile Filters drawer toggle */}
          <button
            type="button"
            onClick={() => setShowMobileFilters((v) => !v)}
            className={`md:hidden inline-flex items-center gap-1 border px-2 py-1 text-xs font-semibold cursor-pointer ${
              showMobileFilters ||
              team !== "" ||
              conference !== "" ||
              position !== "ALL" ||
              minGp !== 10 ||
              minMpg !== 0 ||
              ageBucket !== "ALL"
                ? "border-[var(--accent)] bg-[var(--bg-subtle)] text-[var(--accent)]"
                : "border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)]"
            }`}
          >
            Filters
            {(() => {
              const cnt =
                (team ? 1 : 0) +
                (conference ? 1 : 0) +
                (position !== "ALL" ? 1 : 0) +
                (minGp !== 10 ? 1 : 0) +
                (minMpg > 0 ? 1 : 0) +
                (ageBucket !== "ALL" ? 1 : 0);
              return cnt > 0 ? (
                <span className="num px-1 bg-[var(--accent)] text-white text-[10px]">{cnt}</span>
              ) : null;
            })()}
          </button>

          <div
            className={`${
              showMobileFilters ? "grid grid-cols-2 w-full" : "hidden"
            } md:contents gap-2`}
          >
            <select
              aria-label="Filter players by team"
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
              aria-label="Filter players by conference"
              value={conference}
              onChange={(e) => setConference(e.target.value as "" | "East" | "West")}
              className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
            >
              <option value="">All Conf</option>
              <option value="East">East</option>
              <option value="West">West</option>
            </select>

            <select
              aria-label="Filter players by position"
              value={position}
              onChange={(e) => setPosition(e.target.value)}
              className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
            >
              <option value="ALL">All Pos</option>
              <option value="G">All Guards (G)</option>
              <option value="PG">PG</option>
              <option value="SG">SG</option>
              <option value="F">All Forwards (F)</option>
              <option value="SF">SF</option>
              <option value="PF">PF</option>
              <option value="C">Center (C)</option>
            </select>

            <select
              aria-label="Minimum games played"
              value={minGp}
              onChange={(e) => setMinGp(Number(e.target.value))}
              className="num border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
            >
              <option value={1}>Min 1 G</option>
              <option value={5}>Min 5 G</option>
              <option value={10}>Min 10 G</option>
              <option value={20}>Min 20 G</option>
              <option value={40}>Min 40 G</option>
            </select>

            <select
              aria-label="Minimum minutes per game"
              value={minMpg}
              onChange={(e) => setMinMpg(Number(e.target.value))}
              className="num border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
            >
              <option value={0}>Any MPG</option>
              <option value={15}>15+ MPG</option>
              <option value={20}>20+ MPG</option>
              <option value={25}>25+ MPG</option>
              <option value={30}>30+ MPG</option>
            </select>

            <select
              aria-label="Filter players by age"
              value={ageBucket}
              onChange={(e) => setAgeBucket(e.target.value as AgeBucket)}
              className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
            >
              <option value="ALL">All Ages</option>
              <option value="U23">U23 (≤22)</option>
              <option value="U25">U25 (≤24)</option>
              <option value="PRIME">Prime (25–30)</option>
              <option value="VET">Vet (31+)</option>
            </select>
          </div>

          <button
            type="button"
            onClick={() => setShowCustomBuilder((v) => !v)}
            className={`inline-flex items-center gap-1 border px-2 py-1 text-xs font-semibold cursor-pointer ${
              showCustomBuilder || customFilters.length > 0
                ? "border-[var(--accent)] bg-[var(--bg-subtle)] text-[var(--accent)]"
                : "border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            }`}
          >
            <SlidersHorizontal className="w-3 h-3" />
            Custom Filters
            {customFilters.length > 0 && (
              <span className="num ml-0.5 px-1 bg-[var(--accent)] text-white text-[10px]">
                {customFilters.length}
              </span>
            )}
          </button>

          {hasNonDefaultFilters && (
            <button
              type="button"
              onClick={resetAllFilters}
              className="inline-flex items-center gap-1 border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <RotateCcw className="w-3 h-3" />
              Reset
            </button>
          )}
        </div>

        {/* Custom Filter Builder + Active Filter Chips */}
        {(showCustomBuilder || customFilters.length > 0) && (
          <div className="border-t border-[var(--border-subtle)] pt-2 space-y-2">
            {showCustomBuilder && (
              <form
                onSubmit={addCustomFilter}
                className="flex flex-wrap items-center gap-2 text-xs"
              >
                <span className="text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  Add Rule:
                </span>
                <select
                  aria-label="Custom filter stat"
                  value={draftMetric}
                  onChange={(e) => {
                    const nextKey = e.target.value;
                    setDraftMetric(nextKey);
                    const metaDef = METRIC_META.get(nextKey);
                    if (metaDef?.defaultOp) setDraftOp(metaDef.defaultOp);
                  }}
                  className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs"
                >
                  {(["Scoring & Box", "Shooting", "Defense & Impact"] as const).map((group) => (
                    <optgroup key={group} label={group}>
                      {CUSTOM_FILTER_METRICS.filter((m) => m.group === group).map((m) => (
                        <option key={m.key} value={m.key}>
                          {m.label}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>

                <select
                  aria-label="Custom filter operator"
                  value={draftOp}
                  onChange={(e) => setDraftOp(e.target.value as "gte" | "lte" | "eq")}
                  className="border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs font-semibold"
                >
                  <option value="gte">≥ (at least)</option>
                  <option value="lte">≤ (at most)</option>
                  <option value="eq">= (equals)</option>
                </select>

                <div className="inline-flex items-center">
                  <input
                    type="number"
                    step="any"
                    aria-label="Custom filter value"
                    value={draftValue}
                    onChange={(e) => setDraftValue(e.target.value)}
                    placeholder={draftMeta?.placeholder ?? "0"}
                    className="num border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-[16px] sm:text-xs w-20 focus:outline-none focus:border-[var(--accent)]"
                  />
                  {draftMeta?.isPct && (
                    <span className="ml-1 text-[11px] text-[var(--text-muted)]">%</span>
                  )}
                </div>

                <button
                  type="submit"
                  disabled={draftValue.trim() === ""}
                  className="inline-flex items-center gap-1 border border-[var(--accent)] bg-[var(--accent)] text-white px-2.5 py-1 text-xs font-semibold disabled:opacity-40 cursor-pointer"
                >
                  <Plus className="w-3 h-3" />
                  Add
                </button>
              </form>
            )}

            {customFilters.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="text-[10px] font-bold uppercase text-[var(--text-muted)] mr-0.5">
                  Active:
                </span>
                {customFilters.map((rule) => {
                  const m = METRIC_META.get(rule.metric);
                  const opSymbol = rule.op === "gte" ? "≥" : rule.op === "lte" ? "≤" : "=";
                  const suffix = m?.isPct ? "%" : "";
                  return (
                    <span
                      key={rule.id}
                      className="inline-flex items-center gap-1 border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-2 py-0.5 font-semibold num"
                    >
                      {m?.label ?? rule.metric} {opSymbol} {rule.value}
                      {suffix}
                      <button
                        type="button"
                        aria-label={`Remove ${m?.label ?? rule.metric} filter`}
                        onClick={() => removeCustomFilter(rule.id)}
                        className="text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </span>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Defense Legend Hint */}
      {viewTab === "defense" && (
        <div className="text-[11px] text-[var(--text-muted)] flex flex-wrap items-center justify-between gap-2 px-0.5">
          <span>
            <strong className="text-[var(--text-secondary)]">DRtg</strong>: opponent pts/100 poss
            on-court (lower = better) ·{" "}
            <strong className="text-[var(--text-secondary)]">Def On/Off</strong>: team DRtg ON
            minus OFF from PBP stints (negative = better) ·{" "}
            <strong className="text-[var(--text-secondary)]">STK</strong>: STL + BLK.
          </span>
        </div>
      )}

      {/* Stats Table */}
      <div className="border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        {error ? (
          <div className="p-4 text-xs text-rose-600">{error}</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-separate border-spacing-0 text-left text-[12px]">
              <thead>
                <tr className="bg-[var(--bg-subtle)] text-[10px] font-bold uppercase text-[var(--text-muted)]">
                  <th className="hidden sm:table-cell px-2 py-1.5 w-8 border-b border-[var(--border-subtle)]">
                    Rk
                  </th>
                  <th className="px-2 py-1.5 sticky left-0 z-10 bg-[var(--bg-subtle)] border-b border-[var(--border-subtle)] border-r border-r-[var(--border-subtle)]/70 sm:border-r-0">
                    Player
                  </th>
                  <th className="px-1.5 py-1.5 border-b border-[var(--border-subtle)]">Pos</th>
                  <th
                    onClick={() => toggleSort({ key: "age", label: "Age", defaultDir: "asc" })}
                    className={`px-1.5 py-1.5 border-b border-[var(--border-subtle)] cursor-pointer select-none hover:text-[var(--text-primary)] ${
                      sortBy === "age" ? "text-[var(--text-primary)] underline" : ""
                    }`}
                  >
                    Age
                  </th>
                  <th className="px-1.5 py-1.5 border-b border-[var(--border-subtle)]">Tm</th>
                  {columns.map((col) => {
                    const active = sortBy === col.key;
                    return (
                      <th
                        key={col.key}
                        title={col.title}
                        onClick={() => toggleSort(col)}
                        className={`px-1.5 py-1.5 text-right border-b border-[var(--border-subtle)] cursor-pointer select-none whitespace-nowrap hover:text-[var(--text-primary)] ${
                          active ? "text-[var(--text-primary)] underline" : ""
                        }`}
                      >
                        <span className="inline-flex items-center justify-end gap-0.5">
                          {col.label}
                          {active &&
                            (sortDir === "desc" ? (
                              <ArrowDown className="w-2.5 h-2.5" />
                            ) : (
                              <ArrowUp className="w-2.5 h-2.5" />
                            ))}
                        </span>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="num [&>tr>td]:border-b [&>tr>td]:border-[var(--border-subtle)]/60">
                {loading ? (
                  <tr>
                    <td
                      colSpan={columns.length + 5}
                      className="px-4 py-8 text-center text-[var(--text-muted)]"
                    >
                      Loading stats...
                    </td>
                  </tr>
                ) : players.length === 0 ? (
                  <tr>
                    <td
                      colSpan={columns.length + 5}
                      className="px-4 py-8 text-center text-[var(--text-muted)]"
                    >
                      No players matched those filters.
                    </td>
                  </tr>
                ) : (
                  players.map((p) => (
                    <tr
                      key={p.player_id}
                      className="group even:bg-[var(--bg-zebra)] hover:bg-[var(--bg-subtle)]/70"
                    >
                      <td className="hidden sm:table-cell px-2 py-1 text-[11px] text-[var(--text-muted)]">
                        {p.rank}
                      </td>
                      <td className="px-2 py-1 whitespace-nowrap sticky left-0 z-10 bg-[var(--bg-surface)] group-even:bg-[var(--bg-zebra)] group-hover:bg-[var(--bg-subtle)] border-r border-r-[var(--border-subtle)]/70 sm:border-r-0 max-w-[144px] sm:max-w-none truncate">
                        <span className="sm:hidden inline-block w-5 text-[10px] text-[var(--text-muted)]">
                          {p.rank}
                        </span>
                        <Link
                          href={`/players/${p.player_id}`}
                          className="font-semibold text-[var(--accent)] hover:underline"
                        >
                          {p.full_name}
                        </Link>
                      </td>
                      <td className="px-1.5 py-1 text-[var(--text-secondary)]">{p.position}</td>
                      <td className="px-1.5 py-1 text-[var(--text-muted)]">
                        {p.age ? Math.floor(p.age) : "—"}
                      </td>
                      <td className="px-1.5 py-1 whitespace-nowrap">
                        <Link
                          href={`/teams/${p.team_abbr}`}
                          className="inline-flex items-center gap-1 font-semibold hover:underline"
                        >
                          <TeamLogo abbr={p.team_abbr} color={p.team_color} size={14} />
                          {p.team_abbr}
                        </Link>
                      </td>
                      {columns.map((col) => renderCell(p, col.key))}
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

export default function StatsPage() {
  return (
    <Suspense fallback={<div className="py-8 text-xs text-[var(--text-muted)]">Loading...</div>}>
      <StatsContent />
    </Suspense>
  );
}
