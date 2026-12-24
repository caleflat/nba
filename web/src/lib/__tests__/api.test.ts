import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  __clearApiCacheForTests,
  api,
  fmtPct,
  fmtSigned,
  fmtWinPct,
  formatGameDate,
  formatScoreboardDate,
  formatStatusText,
} from "../api";

describe("formatting helpers", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("formats signed numbers, percentages, and winning percentages", () => {
    expect(fmtSigned(4.25)).toBe("+4.3");
    expect(fmtSigned(-3.1)).toBe("-3.1");
    expect(fmtSigned(0)).toBe("0.0");

    expect(fmtPct(0.5954)).toBe("59.5%");
    expect(fmtPct(null)).toBe("—");
    expect(fmtPct(undefined)).toBe("—");

    expect(fmtWinPct(0.7142)).toBe(".714");
    expect(fmtWinPct(1)).toBe("1.000");
  });

  it("formats ISO game dates cleanly in UTC", () => {
    expect(formatGameDate("2026-12-20")).toContain("Dec 20, 2026");
  });

  it("replaces today's ET date in status_text and leaves other dates untouched", () => {
    // 2026-12-20 17:00 UTC = 2026-12-20 12:00 PM EST
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-20T17:00:00Z"));

    expect(formatStatusText("12/20 - 7:00 PM EST")).toBe("Today · 7:00 PM EST");
    expect(formatStatusText("12/21 - 7:30 PM EST")).toBe("12/21 - 7:30 PM EST");
    expect(formatStatusText("2026-12-20")).toBe("Today");
    expect(formatStatusText("Q4 3:15")).toBe("Q4 3:15");
    expect(formatStatusText("Final")).toBe("Final");
    expect(formatStatusText(null)).toBe("");

    expect(formatScoreboardDate("2026-12-20", true)).toBe("Today");
    expect(formatScoreboardDate("2026-12-20", false)).toBe("Today · Dec 20");
    expect(formatScoreboardDate("2026-12-19", true)).toBe("Dec 19");
    expect(formatScoreboardDate("2026-12-19", false)).toContain("Dec 19");
  });
});

describe("api client caching, deduplication, and cold-start retry", () => {
  beforeEach(() => {
    __clearApiCacheForTests();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("caches responses and deduplicates concurrent in-flight requests", async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        seasons: ["2026-27"],
        current_season: "2026-27",
        data_source: "live_espn",
        last_updated: null,
        teams: [],
      }),
    });
    vi.stubGlobal("fetch", mockFetch);

    // Parallel calls share a single fetch
    const [a, b] = await Promise.all([api.getMeta(), api.getMeta()]);
    expect(a.current_season).toBe("2026-27");
    expect(b.current_season).toBe("2026-27");
    expect(mockFetch).toHaveBeenCalledTimes(1);

    // Subsequent call hits TTL cache
    const c = await api.getMeta();
    expect(c.data_source).toBe("live_espn");
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });

  it("retries once on transient 503 cold-start error and recovers", async () => {
    vi.useFakeTimers();
    const mockFetch = vi
      .fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 503,
        statusText: "Service Unavailable",
        text: async () => '{"message":"Service Unavailable"}',
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          seasons: ["2026-27"],
          current_season: "2026-27",
          data_source: "live_espn",
          last_updated: null,
          teams: [],
        }),
      });
    vi.stubGlobal("fetch", mockFetch);

    const pending = api.getMeta();
    await vi.advanceTimersByTimeAsync(1600);
    const res = await pending;

    expect(res.data_source).toBe("live_espn");
    expect(mockFetch).toHaveBeenCalledTimes(2);
  });

  it("does not retry 404 responses and throws with status details", async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      statusText: "Not Found",
      text: async () => "Player not found",
    });
    vi.stubGlobal("fetch", mockFetch);

    await expect(api.getPlayerProfile(999999)).rejects.toThrow("API error 404: Player not found");
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });

  it("getHome hydrates meta, standings, and leaders caches from a single fetch", async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        meta: {
          seasons: ["2026-27"],
          current_season: "2026-27",
          data_source: "live_espn",
          last_updated: null,
          teams: [],
        },
        standings: {
          season: "2026-27",
          league_avg_off: 114.0,
          league_avg_def: 114.0,
          east: [],
          west: [],
        },
        leaders: {
          season: "2026-27",
          min_gp: 10,
          categories: [],
        },
      }),
    });
    vi.stubGlobal("fetch", mockFetch);

    await api.getHome({ season: "2026-27" });
    expect(mockFetch).toHaveBeenCalledTimes(1);
    expect(api.peekMeta()?.current_season).toBe("2026-27");
    expect(api.peekStandings({ season: "2026-27" })?.season).toBe("2026-27");
    expect(api.peekLeaders({ season: "2026-27" })?.min_gp).toBe(10);

    // Subsequent individual calls hit hydrated cache with zero extra fetches
    await Promise.all([
      api.getMeta(),
      api.getStandings({ season: "2026-27" }),
      api.getLeaders({ season: "2026-27" }),
    ]);
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });
});
