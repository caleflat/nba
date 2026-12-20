import { describe, expect, it } from "vitest";
import { filterMonotonicWinProb, mergeScoreboards } from "../gameUtils";
import type { PbpEvent, ScoreboardGame, ScoreboardResponse } from "../types";

function makeGame(overrides: Partial<ScoreboardGame> = {}): ScoreboardGame {
  return {
    game_id: "0022600384",
    status: "live",
    status_text: "Q3 5:00",
    period: 3,
    game_clock: "5:00",
    broadcast: "ESPN",
    spread: "BOS -4.5",
    over_under: 224.5,
    home_team_id: 1610612738,
    home_abbr: "BOS",
    home_name: "Boston Celtics",
    home_color: "#007A33",
    home_record: "20-6",
    home_score: 75,
    away_team_id: 1610612747,
    away_abbr: "LAL",
    away_name: "Los Angeles Lakers",
    away_color: "#552583",
    away_record: "17-9",
    away_score: 72,
    home_leader: { player_id: 1628369, name: "Jayson Tatum", points: 24, rebounds: 7, assists: 5 },
    away_leader: { player_id: 2544, name: "LeBron James", points: 21, rebounds: 6, assists: 8 },
    ...overrides,
  };
}

describe("mergeScoreboards", () => {
  it("preserves official NBA 00... game_id across WebSocket ESPN updates and detects score flashes", () => {
    const prev: ScoreboardResponse = {
      game_date: "2026-12-20",
      source: "live_espn",
      games: [makeGame({ game_id: "0022600384", home_score: 75, away_score: 72 })],
    };

    const incoming: ScoreboardResponse = {
      game_date: "2026-12-20",
      source: "live_ws",
      games: [
        makeGame({
          game_id: "401910133", // ESPN numeric event ID from WebSocket
          home_score: 78,
          away_score: 72,
          home_leader: null,
          away_leader: null,
        }),
      ],
    };

    const { merged, flashes } = mergeScoreboards(prev, incoming);
    expect(merged.games[0].game_id).toBe("0022600384");
    expect(merged.games[0].home_score).toBe(78);
    expect(merged.games[0].home_leader?.name).toBe("Jayson Tatum");
    expect(flashes["0022600384"]).toEqual({ home: true, away: false });
  });

  it("returns incoming directly when previous scoreboard is empty", () => {
    const incoming: ScoreboardResponse = {
      game_date: "2026-12-20",
      source: "live_ws",
      games: [makeGame()],
    };
    const { merged, flashes } = mergeScoreboards(null, incoming);
    expect(merged).toEqual(incoming);
    expect(flashes).toEqual({});
  });
});

describe("filterMonotonicWinProb", () => {
  it("drops backward-timestamp scorekeeper edits while preserving monotonic and equal timestamps", () => {
    const mk = (event_num: number, seconds_elapsed: number, wp: number): PbpEvent => ({
      event_num,
      period: 1,
      clock: "10:00",
      seconds_elapsed,
      event_type: "play",
      team_id: null,
      team_abbr: "BOS",
      player_id: null,
      description: `play ${event_num}`,
      home_score: 10,
      away_score: 10,
      home_win_prob: wp,
    });

    const raw = [
      mk(1, 100, 0.52),
      mk(2, 100, 0.54), // equal timestamp kept
      mk(3, 1637, 0.57),
      mk(4, 497, 0.12), // retroactive Q1 block edit inserted during Q3 -> dropped
      mk(5, 1650, 0.61),
    ];

    const filtered = filterMonotonicWinProb(raw);
    expect(filtered.map((e) => e.event_num)).toEqual([1, 2, 3, 5]);
  });
});
