import type { PbpEvent, ScoreboardGame, ScoreboardResponse } from "./types";

export type ScoreFlashMap = Record<string, { home?: boolean; away?: boolean }>;

/**
 * Merge an incoming WebSocket/polled scoreboard snapshot into the previous state,
 * preserving official DuckDB NBA `00...` game IDs and flagging score changes for flash cues.
 */
export function mergeScoreboards(
  prev: ScoreboardResponse | null,
  incoming: ScoreboardResponse
): { merged: ScoreboardResponse; flashes: ScoreFlashMap } {
  if (!prev || prev.games.length === 0) {
    return { merged: incoming, flashes: {} };
  }

  const prevByMatchup = new Map<string, ScoreboardGame>();
  for (const g of prev.games) {
    prevByMatchup.set(`${g.away_abbr}@${g.home_abbr}`, g);
  }

  const flashes: ScoreFlashMap = {};
  const mergedGames = incoming.games.map((g) => {
    const key = `${g.away_abbr}@${g.home_abbr}`;
    const old = prevByMatchup.get(key);
    // Preserve official NBA game_id from DuckDB/HTTP scoreboard so /games/{id} resolves cleanly
    const resolvedId = old?.game_id && old.game_id.startsWith("00") ? old.game_id : g.game_id;

    if (old) {
      const homeChanged =
        g.home_score !== null && old.home_score !== null && g.home_score !== old.home_score;
      const awayChanged =
        g.away_score !== null && old.away_score !== null && g.away_score !== old.away_score;
      if (homeChanged || awayChanged) {
        flashes[resolvedId] = { home: homeChanged, away: awayChanged };
      }
    }

    return {
      ...g,
      game_id: resolvedId,
      home_team_id: old?.home_team_id || g.home_team_id,
      away_team_id: old?.away_team_id || g.away_team_id,
      home_leader: g.home_leader ?? old?.home_leader ?? null,
      away_leader: g.away_leader ?? old?.away_leader ?? null,
    };
  });

  return {
    merged: {
      game_date: incoming.game_date || prev.game_date,
      source: incoming.source,
      games: mergedGames,
    },
    flashes,
  };
}

/**
 * Filter out retroactive scorekeeper PBP edits whose timestamp jumps backwards,
 * preventing diagonal zig-zag lines on the win probability chart.
 */
export function filterMonotonicWinProb(pbp: PbpEvent[]): PbpEvent[] {
  const series: PbpEvent[] = [];
  let maxElapsedSeen = -1;
  for (const ev of pbp) {
    if (ev.seconds_elapsed < maxElapsedSeen) continue;
    maxElapsedSeen = ev.seconds_elapsed;
    series.push(ev);
  }
  return series;
}
