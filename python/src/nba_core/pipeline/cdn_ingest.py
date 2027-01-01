"""Fast, reliable live NBA ingestion using official NBA CDN JSON feeds.

Pulls schedule, box scores, play-by-play, shot coordinates (`xLegacy`, `yLegacy`),
5-on-5 lineup stints, and 2/3/5-man lineup aggregates directly from `cdn.nba.com`
with local JSON caching under `data/raw/cdn/` for fast incremental refreshes.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path

import duckdb
import httpx
import pandas as pd

from nba_core.config import settings
from nba_core.db import export_parquet_snapshots, get_connection, init_schema
from nba_core.pipeline.ingest import upsert_teams
from nba_core.pipeline.nba_feed import NBA_HEADERS, classify_shot_zone
from nba_core.pipeline.pbp_stints import (
    in_game_home_win_prob,
    parse_clock_to_seconds_remaining,
    period_and_clock_to_elapsed,
)
from nba_core.pipeline.player_bios import sync_player_bios_in_db
from nba_core.pipeline.teams_meta import TEAM_BY_ID

logger = logging.getLogger(__name__)

CDN_SCHEDULE_URL = "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"
CDN_BOX_URL = "https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{game_id}.json"
CDN_PBP_URL = "https://cdn.nba.com/static/json/liveData/playbyplay/playbyplay_{game_id}.json"

FETCH_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 0.5


def _team_possessions(stats: dict) -> float:
    fga = float(stats.get("fieldGoalsAttempted") or 0.0)
    fta = float(stats.get("freeThrowsAttempted") or 0.0)
    oreb = float(stats.get("reboundsOffensive") or 0.0)
    tov = float(stats.get("turnovers") or stats.get("turnoversTotal") or 0.0)
    return max(1.0, fga + 0.44 * fta - oreb + tov)


class IncompleteIngestError(RuntimeError):
    """Some finished games couldn't be loaded, so their seasons were left as they were."""

    def __init__(self, missing: dict[str, list[str]], summary: dict[str, dict[str, int]] | None = None) -> None:
        self.missing = missing
        self.summary = summary or {}
        detail = "; ".join(f"{s}: {len(ids)} (e.g. {', '.join(ids[:3])})" for s, ids in missing.items())
        super().__init__(f"NBA CDN data is missing for finished games, seasons not updated: {detail}")


def _is_final_box(payload: dict) -> bool:
    return (payload.get("game") or {}).get("gameStatus") == 3


def _is_finished_pbp(payload: dict) -> bool:
    actions = (payload.get("game") or {}).get("actions") or []
    return any(a.get("actionType") == "game" and a.get("subType") == "end" for a in actions[-5:])


def _fetch_json_cached(
    client: httpx.Client,
    url: str,
    cache_file: Path,
    is_complete: Callable[[dict], bool],
) -> dict | None:
    """Fetch a game file, caching it only once `is_complete`. Failures are never cached."""
    if cache_file.exists():
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and is_complete(data):
                return data
        except ValueError:
            pass  # Cut-off file: fetch it again

    for attempt in range(FETCH_ATTEMPTS):
        if attempt:
            time.sleep(RETRY_DELAY_SECONDS * attempt)
        try:
            resp = client.get(url, headers=NBA_HEADERS, timeout=15.0)
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.debug("Fetch failed for %s: %s", url, exc)
            continue
        if is_complete(data):
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            tmp_file = cache_file.with_suffix(".tmp")
            tmp_file.write_text(json.dumps(data), encoding="utf-8")
            tmp_file.replace(cache_file)
        return data
    return None


def _finalize_box_from_pbp(box: dict, pbp: dict) -> dict | None:
    """Repair a finished game whose box score never left "pregame" (e.g. 0022301104).

    Its player lines are complete but the status and score are not. The play-by-play has the
    final score, which is trusted only if it matches the points in the player lines.
    """
    if not _is_finished_pbp(pbp):
        return None
    last = pbp["game"]["actions"][-1]
    teams = {}
    for side, score_key in (("homeTeam", "scoreHome"), ("awayTeam", "scoreAway")):
        team = box.get(side) or {}
        score = int(last.get(score_key) or 0)
        points = sum(int((p.get("statistics") or {}).get("points") or 0) for p in team.get("players") or [])
        if score <= 0 or points != score:
            return None
        teams[side] = {**team, "score": score}
    return {**box, **teams, "gameStatus": 3}


def _reconstruct_period_starters(
    actions: list[dict],
    period: int,
    team_id: int,
    game_starters: list[int],
    all_played: list[int],
) -> set[int]:
    """Infer the 5 players on the floor at the start of `period` for `team_id`."""
    if period == 1 and len(game_starters) == 5:
        return set(game_starters)

    in_before_sub: set[int] = set()
    subbed_in: set[int] = set()
    for act in actions:
        if int(act.get("period") or 0) != period:
            continue
        if int(act.get("teamId") or 0) != team_id:
            continue
        pid = int(act.get("personId") or 0)
        if not pid:
            continue
        if act.get("actionType") == "substitution":
            sub = str(act.get("subType") or "").lower()
            if sub == "out" and pid not in subbed_in:
                in_before_sub.add(pid)
            elif sub == "in":
                subbed_in.add(pid)
        else:
            if pid not in subbed_in:
                in_before_sub.add(pid)

    # Pad to 5 using starters / players who played if someone had 0 events & 0 subs in period
    if len(in_before_sub) < 5:
        for pid in game_starters + all_played:
            if pid not in in_before_sub and pid not in subbed_in:
                in_before_sub.add(pid)
            if len(in_before_sub) == 5:
                break
    return set(list(in_before_sub)[:5])


def _extract_pbp_shots_and_stints(
    *,
    season: str,
    game_id: str,
    game_date: str,
    home_team_id: int,
    away_team_id: int,
    home_starters: list[int],
    away_starters: list[int],
    home_played: list[int],
    away_played: list[int],
    player_names: dict[int, str],
    pbp_payload: dict,
    keep_pbp_rows: bool,
) -> tuple[list[tuple], list[tuple], list[tuple], list[dict]]:
    """Parse one game's CDN play-by-play into shots, PBP events, 5-on-5 stints, and lineup segments."""
    actions = pbp_payload.get("game", {}).get("actions", [])
    if not actions:
        return [], [], [], []

    shots: list[tuple] = []
    pbp_rows: list[tuple] = []
    stint_rows: list[tuple] = []
    lineup_segments: list[dict] = []

    current_period = 0
    home_on: set[int] = set(home_starters[:5])
    away_on: set[int] = set(away_starters[:5])
    seg_start_sec = 0.0
    seg_start_h = 0
    seg_start_a = 0
    seg_poss_h = 0.0
    seg_poss_a = 0.0
    seg_fgm_h = 0
    seg_fga_h = 0
    seg_fg3m_h = 0
    seg_tov_h = 0
    seg_oreb_h = 0
    seg_fgm_a = 0
    seg_fga_a = 0
    seg_fg3m_a = 0
    seg_tov_a = 0
    seg_oreb_a = 0
    stint_idx = 0

    def _flush_segment(end_sec: float, cur_h: int, cur_a: int) -> None:
        nonlocal stint_idx, seg_start_sec, seg_start_h, seg_start_a
        nonlocal seg_poss_h, seg_poss_a, seg_fgm_h, seg_fga_h, seg_fg3m_h, seg_tov_h, seg_oreb_h
        nonlocal seg_fgm_a, seg_fga_a, seg_fg3m_a, seg_tov_a, seg_oreb_a
        elapsed = max(0.0, end_sec - seg_start_sec)
        poss = 0.5 * (seg_poss_h + seg_poss_a) if (seg_poss_h > 0 and seg_poss_a > 0) else max(seg_poss_h, seg_poss_a)
        if len(home_on) == 5 and len(away_on) == 5 and (elapsed >= 2.0 or poss > 0):
            h_pts = max(0, cur_h - seg_start_h)
            a_pts = max(0, cur_a - seg_start_a)
            eff_poss = max(0.5, poss) if elapsed >= 6.0 else poss
            if eff_poss > 0:
                stint_idx += 1
                h_sorted = sorted(home_on)
                a_sorted = sorted(away_on)
                stint_rows.append(
                    (
                        f"{game_id}_s{stint_idx:03d}",
                        season,
                        game_id,
                        game_date,
                        home_team_id,
                        away_team_id,
                        ",".join(str(x) for x in h_sorted),
                        ",".join(str(x) for x in a_sorted),
                        round(eff_poss, 2),
                        round(elapsed, 1),
                        h_pts,
                        a_pts,
                    )
                )
                lineup_segments.append(
                    {
                        "team_id": home_team_id,
                        "players": h_sorted,
                        "seconds": elapsed,
                        "poss": eff_poss,
                        "pts_for": h_pts,
                        "pts_against": a_pts,
                        "fgm": seg_fgm_h,
                        "fga": seg_fga_h,
                        "fg3m": seg_fg3m_h,
                        "tov": seg_tov_h,
                        "oreb": seg_oreb_h,
                    }
                )
                lineup_segments.append(
                    {
                        "team_id": away_team_id,
                        "players": a_sorted,
                        "seconds": elapsed,
                        "poss": eff_poss,
                        "pts_for": a_pts,
                        "pts_against": h_pts,
                        "fgm": seg_fgm_a,
                        "fga": seg_fga_a,
                        "fg3m": seg_fg3m_a,
                        "tov": seg_tov_a,
                        "oreb": seg_oreb_a,
                    }
                )

        seg_start_sec = end_sec
        seg_start_h = cur_h
        seg_start_a = cur_a
        seg_poss_h = 0.0
        seg_poss_a = 0.0
        seg_fgm_h = seg_fga_h = seg_fg3m_h = seg_tov_h = seg_oreb_h = 0
        seg_fgm_a = seg_fga_a = seg_fg3m_a = seg_tov_a = seg_oreb_a = 0

    last_h = 0
    last_a = 0
    last_sec = 0.0

    for act in actions:
        period = int(act.get("period") or 1)
        clock = str(act.get("clock") or "PT12M00.00S")
        sec_elapsed = period_and_clock_to_elapsed(period, clock)
        h_score = int(act.get("scoreHome") or last_h)
        a_score = int(act.get("scoreAway") or last_a)
        action_type = str(act.get("actionType") or "event")
        sub_type = str(act.get("subType") or "")
        tid = int(act.get("teamId") or 0) or None
        pid = int(act.get("personId") or 0) or None

        if period != current_period:
            if current_period > 0:
                _flush_segment(last_sec, last_h, last_a)
            current_period = period
            home_on = _reconstruct_period_starters(actions, period, home_team_id, home_starters, home_played)
            away_on = _reconstruct_period_starters(actions, period, away_team_id, away_starters, away_played)
            seg_start_sec = (period - 1) * 720.0 if period <= 4 else 2880.0 + (period - 5) * 300.0
            seg_start_h = h_score
            seg_start_a = a_score

        if action_type == "substitution" and tid and pid:
            _flush_segment(sec_elapsed, h_score, a_score)
            target_set = home_on if tid == home_team_id else (away_on if tid == away_team_id else None)
            if target_set is not None:
                if sub_type.lower() == "out":
                    target_set.discard(pid)
                elif sub_type.lower() == "in":
                    target_set.add(pid)

        # Track shooting & possessions
        if act.get("isFieldGoal") == 1 and tid and pid:
            is_three = action_type == "3pt"
            made = str(act.get("shotResult") or "").lower() == "made"
            if tid == home_team_id:
                seg_fga_h += 1
                if made:
                    seg_fgm_h += 1
                    seg_poss_h += 1.0
                    if is_three:
                        seg_fg3m_h += 1
            elif tid == away_team_id:
                seg_fga_a += 1
                if made:
                    seg_fgm_a += 1
                    seg_poss_a += 1.0
                    if is_three:
                        seg_fg3m_a += 1

            x_leg = act.get("xLegacy")
            y_leg = act.get("yLegacy")
            if x_leg is not None and y_leg is not None and tid in TEAM_BY_ID:
                xf = float(x_leg)
                yf = float(y_leg)
                zone_b, zone_a, zone_r, dist = classify_shot_zone(xf, yf, is_three)
                rem_sec = parse_clock_to_seconds_remaining(clock)
                shots.append(
                    (
                        f"{game_id}_{int(act.get('actionNumber') or 0)}",
                        season,
                        game_id,
                        game_date,
                        pid,
                        player_names.get(pid, str(act.get("playerNameI") or f"Player {pid}")),
                        tid,
                        period,
                        int(rem_sec // 60),
                        int(rem_sec % 60),
                        sub_type or action_type,
                        "3PT Field Goal" if is_three else "2PT Field Goal",
                        zone_b,
                        zone_a,
                        zone_r,
                        round(float(act.get("shotDistance") or dist), 1),
                        round(xf, 1),
                        round(yf, 1),
                        made,
                        3 if is_three else 2,
                    )
                )
        elif action_type == "freethrow" and tid:
            made_ft = str(act.get("shotResult") or "").lower() == "made"
            if made_ft and ("2 of 2" in sub_type or "3 of 3" in sub_type):
                if tid == home_team_id:
                    seg_poss_h += 1.0
                elif tid == away_team_id:
                    seg_poss_a += 1.0
        elif action_type == "turnover" and tid:
            if tid == home_team_id:
                seg_tov_h += 1
                seg_poss_h += 1.0
            elif tid == away_team_id:
                seg_tov_a += 1
                seg_poss_a += 1.0
        elif action_type == "rebound" and tid:
            if sub_type.lower() == "defensive":
                if tid == home_team_id:
                    seg_poss_a += 1.0
                elif tid == away_team_id:
                    seg_poss_h += 1.0
            elif sub_type.lower() == "offensive":
                if tid == home_team_id:
                    seg_oreb_h += 1
                elif tid == away_team_id:
                    seg_oreb_a += 1

        if keep_pbp_rows:
            desc = str(act.get("description") or "").strip()
            if desc:
                rem = parse_clock_to_seconds_remaining(clock)
                fmt_clock = f"{int(rem // 60):02d}:{int(rem % 60):02d}"
                wp = in_game_home_win_prob(h_score, a_score, sec_elapsed, pregame_home_margin=2.0)
                pbp_rows.append(
                    (
                        game_id,
                        int(act.get("actionNumber") or 0),
                        period,
                        fmt_clock,
                        round(sec_elapsed, 1),
                        action_type,
                        tid,
                        pid,
                        desc,
                        h_score,
                        a_score,
                        round(wp, 4),
                    )
                )

        last_h = h_score
        last_a = a_score
        last_sec = sec_elapsed

    _flush_segment(last_sec, last_h, last_a)
    return shots, pbp_rows, stint_rows, lineup_segments


def stint_count_rows(stints: list[tuple], segments: list[dict]) -> list[tuple]:
    """Build `fact_stint_counts` rows; the parser emits a home then an away segment per stint."""
    fields = ("fgm", "fga", "fg3m", "tov", "oreb")
    return [
        (stint[0], stint[1], stint[2], *(home[f] for f in fields), *(away[f] for f in fields))
        for stint, home, away in zip(stints, segments[::2], segments[1::2], strict=True)
    ]


def _ingest_season_from_cdn(
    conn: duckdb.DuckDBPyConnection,
    client: httpx.Client,
    season: str,
    game_ids: list[str],
    scheduled_games: list[tuple],
    *,
    max_pbp_games: int | None = None,
    workers: int = 20,
) -> dict[str, int]:
    """Fetch boxscores (+ PBP for shots/lineups/stints) for `season` and upsert into DuckDB."""
    cache_dir = settings.raw_dir / "cdn" / season
    cache_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Fetching %d candidate boxscores for %s from cdn.nba.com...", len(game_ids), season)
    boxscores: dict[str, dict] = {}
    unfinished: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {
            pool.submit(
                _fetch_json_cached,
                client,
                CDN_BOX_URL.format(game_id=gid),
                cache_dir / f"box_{gid}.json",
                _is_final_box,
            ): gid
            for gid in game_ids
        }
        for fut in as_completed(futs):
            gid = futs[fut]
            payload = fut.result()
            if payload and _is_final_box(payload):
                boxscores[gid] = payload["game"]
            elif payload and payload.get("game"):
                unfinished[gid] = payload["game"]

    for gid, box in unfinished.items():
        pbp = _fetch_json_cached(
            client, CDN_PBP_URL.format(game_id=gid), cache_dir / f"pbp_{gid}.json", _is_finished_pbp
        )
        repaired = _finalize_box_from_pbp(box, pbp) if pbp else None
        if repaired:
            logger.info("Box score for %s isn't marked final; took its score from the play-by-play.", gid)
            boxscores[gid] = repaired

    logger.info("Loaded %d completed official games for %s.", len(boxscores), season)
    # The season is rewritten from these games, so a missing one would be deleted
    missing = sorted(set(game_ids) - set(boxscores))
    if missing:
        raise IncompleteIngestError({season: missing})
    if not boxscores:
        return {"games_final": 0, "players": 0, "teams": 0}

    # Sort games chronologically
    ordered_games = sorted(
        boxscores.values(),
        key=lambda g: (str(g.get("gameTimeUTC") or ""), str(g.get("gameId") or "")),
    )

    # Aggregate team season stats, player season stats, and game records
    team_agg: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    player_agg: dict[int, dict] = {}
    player_names: dict[int, str] = {}
    game_rows: list[tuple] = []
    game_meta_for_pbp: list[dict] = []
    last_played: dict[int, datetime] = {}

    for g in ordered_games:
        gid = str(g["gameId"])
        raw_dt = str(g.get("gameEt") or g.get("gameTimeUTC") or "")[:10]
        if not raw_dt:
            continue
        dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d")

        ht = g["homeTeam"]
        at = g["awayTeam"]
        h_tid = int(ht["teamId"])
        a_tid = int(at["teamId"])
        if h_tid not in TEAM_BY_ID or a_tid not in TEAM_BY_ID:
            continue

        h_score = int(ht.get("score") or 0)
        a_score = int(at.get("score") or 0)
        h_stats = ht.get("statistics") or {}
        a_stats = at.get("statistics") or {}
        game_poss = 0.5 * (_team_possessions(h_stats) + _team_possessions(a_stats))

        h_rest = min(5, max(0, (dt_obj - last_played[h_tid]).days - 1)) if h_tid in last_played else 2
        a_rest = min(5, max(0, (dt_obj - last_played[a_tid]).days - 1)) if a_tid in last_played else 2
        last_played[h_tid] = dt_obj
        last_played[a_tid] = dt_obj

        game_rows.append(
            (
                gid,
                season,
                raw_dt,
                h_tid,
                a_tid,
                h_score,
                a_score,
                "final",
                h_rest,
                a_rest,
                h_rest == 0,
                a_rest == 0,
            )
        )

        # Team accumulation
        for tid, ts, opp_ts, pts_f, pts_a in (
            (h_tid, h_stats, a_stats, h_score, a_score),
            (a_tid, a_stats, h_stats, a_score, h_score),
        ):
            ta = team_agg[tid]
            ta["gp"] += 1
            ta["wins"] += 1 if pts_f > pts_a else 0
            ta["losses"] += 1 if pts_f < pts_a else 0
            ta["pts"] += pts_f
            ta["opp_pts"] += pts_a
            ta["poss"] += game_poss
            ta["fgm"] += float(ts.get("fieldGoalsMade") or 0)
            ta["fga"] += float(ts.get("fieldGoalsAttempted") or 0)
            ta["fg3m"] += float(ts.get("threePointersMade") or 0)
            ta["fta"] += float(ts.get("freeThrowsAttempted") or 0)
            ta["tov"] += float(ts.get("turnovers") or ts.get("turnoversTotal") or 0)
            ta["oreb"] += float(ts.get("reboundsOffensive") or 0)
            ta["opp_dreb"] += float(opp_ts.get("reboundsDefensive") or 0)

        # Player accumulation
        home_starters: list[int] = []
        away_starters: list[int] = []
        home_played: list[int] = []
        away_played: list[int] = []

        for side_tid, side_obj, starters_out, played_out, team_stats, opp_stats in (
            (h_tid, ht, home_starters, home_played, h_stats, a_stats),
            (a_tid, at, away_starters, away_played, a_stats, h_stats),
        ):
            team_fga = float(team_stats.get("fieldGoalsAttempted") or 1.0)
            team_fta = float(team_stats.get("freeThrowsAttempted") or 0.0)
            team_tov = float(team_stats.get("turnovers") or team_stats.get("turnoversTotal") or 0.0)
            team_fgm = float(team_stats.get("fieldGoalsMade") or 1.0)
            team_reb = float(team_stats.get("reboundsTotal") or 40.0)
            opp_reb = float(opp_stats.get("reboundsTotal") or 40.0)

            for pl in side_obj.get("players", []):
                pid = int(pl.get("personId") or 0)
                if not pid:
                    continue
                full_name = str(pl.get("name") or pl.get("nameI") or f"Player {pid}")
                player_names[pid] = full_name
                pstats = pl.get("statistics") or {}
                mins_sec = parse_clock_to_seconds_remaining(str(pstats.get("minutes") or "PT00M00.00S"))
                mins = mins_sec / 60.0
                if str(pl.get("starter") or "0") == "1":
                    starters_out.append(pid)
                if mins <= 0.0:
                    continue
                played_out.append(pid)

                pa = player_agg.get(pid)
                if pa is None:
                    pa = {
                        "player_id": pid,
                        "full_name": full_name,
                        "team_id": side_tid,
                        "position": str(pl.get("position") or "").strip(),
                        "gp": 0,
                        "minutes": 0.0,
                        "pts": 0.0,
                        "reb": 0.0,
                        "oreb": 0.0,
                        "dreb": 0.0,
                        "ast": 0.0,
                        "stl": 0.0,
                        "blk": 0.0,
                        "tov": 0.0,
                        "pf": 0.0,
                        "fgm": 0.0,
                        "fga": 0.0,
                        "fg3m": 0.0,
                        "fg3a": 0.0,
                        "ftm": 0.0,
                        "fta": 0.0,
                        "plus_minus": 0.0,
                        "est_poss": 0.0,
                        "team_usg_denom": 0.0,
                        "team_fgm_on": 0.0,
                        "total_reb_on": 0.0,
                        "pos_counts": defaultdict(int),
                    }
                    player_agg[pid] = pa

                # Track most recent team (handles mid-season trades cleanly)
                pa["team_id"] = side_tid
                pos_val = str(pl.get("position") or "").strip()
                if pos_val:
                    pa["pos_counts"][pos_val] += 1
                pa["gp"] += 1
                pa["minutes"] += mins
                pa["pts"] += float(pstats.get("points") or 0)
                pa["reb"] += float(pstats.get("reboundsTotal") or 0)
                pa["oreb"] += float(pstats.get("reboundsOffensive") or 0)
                pa["dreb"] += float(pstats.get("reboundsDefensive") or 0)
                pa["ast"] += float(pstats.get("assists") or 0)
                pa["stl"] += float(pstats.get("steals") or 0)
                pa["blk"] += float(pstats.get("blocks") or 0)
                pa["tov"] += float(pstats.get("turnovers") or 0)
                pa["pf"] += float(pstats.get("foulsPersonal") or 0)
                pa["fgm"] += float(pstats.get("fieldGoalsMade") or 0)
                pa["fga"] += float(pstats.get("fieldGoalsAttempted") or 0)
                pa["fg3m"] += float(pstats.get("threePointersMade") or 0)
                pa["fg3a"] += float(pstats.get("threePointersAttempted") or 0)
                pa["ftm"] += float(pstats.get("freeThrowsMade") or 0)
                pa["fta"] += float(pstats.get("freeThrowsAttempted") or 0)
                pa["plus_minus"] += float(pstats.get("plusMinusPoints") or 0)
                pa["est_poss"] += game_poss * (mins / 48.0)
                pa["team_usg_denom"] += (team_fga + 0.44 * team_fta + team_tov) * (mins / 48.0)
                pa["team_fgm_on"] += team_fgm * (mins / 48.0)
                pa["total_reb_on"] += (team_reb + opp_reb) * (mins / 48.0)

        game_meta_for_pbp.append(
            {
                "game_id": gid,
                "game_date": raw_dt,
                "home_team_id": h_tid,
                "away_team_id": a_tid,
                "home_starters": home_starters,
                "away_starters": away_starters,
                "home_played": home_played,
                "away_played": away_played,
            }
        )

    # Pull PBP files concurrently for shot charts, real 5-on-5 stints, and lineups
    pbp_targets = game_meta_for_pbp if max_pbp_games is None else game_meta_for_pbp[-max_pbp_games:]
    recent_pbp_ids = {m["game_id"] for m in pbp_targets[-25:]}
    logger.info("Fetching %d official play-by-play files for %s...", len(pbp_targets), season)

    all_shots: list[tuple] = []
    all_pbp_rows: list[tuple] = []
    all_stints: list[tuple] = []
    all_segments: list[dict] = []
    missing_pbp: list[str] = []

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {
            pool.submit(
                _fetch_json_cached,
                client,
                CDN_PBP_URL.format(game_id=m["game_id"]),
                cache_dir / f"pbp_{m['game_id']}.json",
                _is_finished_pbp,
            ): m
            for m in pbp_targets
        }
        for fut in as_completed(futs):
            m = futs[fut]
            payload = fut.result()
            if not payload:
                missing_pbp.append(m["game_id"])
                continue
            shots, pbp_r, stints, segs = _extract_pbp_shots_and_stints(
                season=season,
                game_id=m["game_id"],
                game_date=m["game_date"],
                home_team_id=m["home_team_id"],
                away_team_id=m["away_team_id"],
                home_starters=m["home_starters"],
                away_starters=m["away_starters"],
                home_played=m["home_played"],
                away_played=m["away_played"],
                player_names=player_names,
                pbp_payload=payload,
                keep_pbp_rows=m["game_id"] in recent_pbp_ids,
            )
            all_shots.extend(shots)
            all_pbp_rows.extend(pbp_r)
            all_stints.extend(stints)
            all_segments.extend(segs)

    if missing_pbp:
        raise IncompleteIngestError({season: sorted(missing_pbp)})

    # Compute exact on-court ORtg & DRtg per player from real PBP segments!
    player_on_off: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    lineup_agg: dict[tuple[int, int, tuple[int, ...]], dict[str, float]] = defaultdict(lambda: defaultdict(float))

    for seg in all_segments:
        tid = seg["team_id"]
        plist = seg["players"]
        for pid in plist:
            po = player_on_off[pid]
            po["poss"] += seg["poss"]
            po["pts_for"] += seg["pts_for"]
            po["pts_against"] += seg["pts_against"]

        for gsize in (5, 3, 2):
            for combo in combinations(plist, gsize):
                key = (gsize, tid, combo)
                la = lineup_agg[key]
                la["seconds"] += seg["seconds"]
                la["poss"] += seg["poss"]
                la["pts_for"] += seg["pts_for"]
                la["pts_against"] += seg["pts_against"]
                la["fgm"] += seg["fgm"]
                la["fga"] += seg["fga"]
                la["fg3m"] += seg["fg3m"]
                la["tov"] += seg["tov"]
                la["oreb"] += seg["oreb"]
                la["segments"] += 1

    # Build fact_team_season_stats rows
    team_rows: list[tuple] = []
    team_ratings_map: dict[int, tuple[float, float, float]] = {}
    for tid, ta in team_agg.items():
        gp = max(1, int(ta["gp"]))
        poss = max(1.0, ta["poss"])
        off_r = 100.0 * ta["pts"] / poss
        def_r = 100.0 * ta["opp_pts"] / poss
        pace = poss / gp
        fga = max(1.0, ta["fga"])
        efg = (ta["fgm"] + 0.5 * ta["fg3m"]) / fga
        ts = ta["pts"] / max(1.0, 2.0 * (fga + 0.44 * ta["fta"]))
        tov_pct = ta["tov"] / poss
        oreb_pct = ta["oreb"] / max(1.0, ta["oreb"] + ta["opp_dreb"])
        ft_rate = ta["fta"] / fga
        team_ratings_map[tid] = (off_r, def_r, pace)
        team_rows.append(
            (
                season,
                tid,
                gp,
                int(ta["wins"]),
                int(ta["losses"]),
                ta["wins"] / gp,
                round(off_r, 2),
                round(def_r, 2),
                round(off_r - def_r, 2),
                round(pace, 2),
                round(efg, 4),
                round(ts, 4),
                round(tov_pct, 4),
                round(oreb_pct, 4),
                round(ft_rate, 4),
                round(ta["pts"] / gp, 2),
                round(ta["opp_pts"] / gp, 2),
            )
        )

    # Build dim_players & fact_player_season_stats rows
    dim_player_rows: list[tuple] = []
    player_fact_rows: list[tuple] = []
    for pid, pa in player_agg.items():
        mins = pa["minutes"]
        if mins <= 0.0:
            continue
        gp = pa["gp"]
        tid = pa["team_id"]
        t_off, t_def, t_pace = team_ratings_map.get(tid, (114.0, 114.0, 99.5))

        # Position from official boxscore or box-stat fallback
        if pa["pos_counts"]:
            pos = max(pa["pos_counts"].items(), key=lambda kv: kv[1])[0]
        else:
            reb_36 = pa["reb"] * 36.0 / mins
            ast_36 = pa["ast"] * 36.0 / mins
            blk_36 = pa["blk"] * 36.0 / mins
            pos = "C" if (reb_36 >= 9.0 or blk_36 >= 1.5) else ("G" if ast_36 >= 4.5 else "F")

        fga = pa["fga"]
        fta = pa["fta"]
        ts_pct = pa["pts"] / (2.0 * (fga + 0.44 * fta)) if (fga + 0.44 * fta) > 0 else 0.50
        efg_pct = (pa["fgm"] + 0.5 * pa["fg3m"]) / fga if fga > 0 else 0.48
        usg_pct = (fga + 0.44 * fta + pa["tov"]) / max(1.0, pa["team_usg_denom"])
        ast_pct = pa["ast"] / max(1.0, pa["team_fgm_on"] - pa["fgm"])
        reb_pct = pa["reb"] / max(1.0, pa["total_reb_on"])

        # True on-court ORtg/DRtg from PBP stints if available; fallback to real box +/- per 100 poss
        po = player_on_off.get(pid)
        if po and po["poss"] >= 40.0:
            p_off = 100.0 * po["pts_for"] / po["poss"]
            p_def = 100.0 * po["pts_against"] / po["poss"]
            p_net = p_off - p_def
        else:
            p_net = 100.0 * pa["plus_minus"] / max(10.0, pa["est_poss"])
            p_off = t_off + 0.5 * (p_net - (t_off - t_def))
            p_def = t_def - 0.5 * (p_net - (t_off - t_def))

        dim_player_rows.append((pid, pa["full_name"], tid, pos, None, None, None))
        player_fact_rows.append(
            (
                season,
                pid,
                tid,
                pos,
                None,
                gp,
                round(mins, 1),
                pa["pts"],
                pa["reb"],
                pa["oreb"],
                pa["dreb"],
                pa["ast"],
                pa["stl"],
                pa["blk"],
                pa["tov"],
                pa["pf"],
                pa["fgm"],
                pa["fga"],
                pa["fg3m"],
                pa["fg3a"],
                pa["ftm"],
                pa["fta"],
                pa["plus_minus"],
                round(p_off, 2),
                round(p_def, 2),
                round(p_net, 2),
                round(min(0.45, max(0.05, usg_pct)), 4),
                round(min(0.80, max(0.25, ts_pct)), 4),
                round(min(0.80, max(0.20, efg_pct)), 4),
                round(min(0.60, max(0.0, ast_pct)), 4),
                round(min(0.30, max(0.0, reb_pct)), 4),
                round(t_pace, 2),
                None,
            )
        )

    # Build top 350 lineups per group size (5, 3, 2)
    lineup_rows: list[tuple] = []
    for gsize in (5, 3, 2):
        candidates = [(k, v) for k, v in lineup_agg.items() if k[0] == gsize and v["poss"] >= 15.0]
        candidates.sort(key=lambda kv: kv[1]["poss"], reverse=True)
        for (_gs, tid, combo), la in candidates[:350]:
            poss = max(1.0, la["poss"])
            mins = la["seconds"] / 60.0
            off_r = 100.0 * la["pts_for"] / poss
            def_r = 100.0 * la["pts_against"] / poss
            net_r = off_r - def_r
            fga = la["fga"]
            efg = (la["fgm"] + 0.5 * la["fg3m"]) / fga if fga > 0 else None
            tov_p = la["tov"] / poss
            oreb_p = la["oreb"] / max(1.0, fga - la["fgm"]) if fga > la["fgm"] else None
            pace = (poss / mins * 48.0) if mins > 1.0 else None
            pids_str = ",".join(str(x) for x in combo)
            names_str = " - ".join(
                player_names.get(x, str(x)).split()[-1] if gsize == 5 else player_names.get(x, str(x))
                for x in combo
            )
            lineup_rows.append(
                (
                    season,
                    gsize,
                    f"{tid}_{pids_str}",
                    tid,
                    pids_str,
                    names_str,
                    max(1, int(la["segments"] // 2 + 1)),
                    round(mins, 1),
                    round(poss, 1),
                    round(off_r, 1),
                    round(def_r, 1),
                    round(net_r, 1),
                    round(efg, 3) if efg is not None else None,
                    round(efg + 0.03, 3) if efg is not None else None,
                    round(tov_p, 3),
                    round(min(0.55, oreb_p), 3) if oreb_p is not None else None,
                    round(pace, 1) if pace is not None else None,
                    round(la["pts_for"] - la["pts_against"], 1),
                )
            )

    # Combine final games + upcoming scheduled games (if any)
    all_games = game_rows + scheduled_games

    # Write the season using vectorized DataFrame bulk inserts (1000x faster than executemany)
    def _bulk_upsert(table: str, rows: list[tuple], *, delete_season: bool = True) -> None:
        if delete_season:
            conn.execute(f"DELETE FROM {table} WHERE season = ?", [season])
        if not rows:
            return
        cols = [r[0] for r in conn.execute(f"DESCRIBE {table}").fetchall()]
        df = pd.DataFrame(rows, columns=cols)
        conn.register("_tmp_bulk_df", df)
        conn.execute(f"INSERT OR REPLACE INTO {table} SELECT * FROM _tmp_bulk_df")
        conn.unregister("_tmp_bulk_df")

    # All or nothing, so an interrupted run keeps the old season
    conn.execute("BEGIN TRANSACTION")
    try:
        _bulk_upsert("dim_players", dim_player_rows, delete_season=False)
        _bulk_upsert("fact_team_season_stats", team_rows)
        _bulk_upsert("fact_player_season_stats", player_fact_rows)
        _bulk_upsert("fact_games", all_games)
        _bulk_upsert("fact_lineups", lineup_rows)
        _bulk_upsert("fact_shots", all_shots)
        _bulk_upsert("fact_lineup_stints", all_stints)
        _bulk_upsert("fact_stint_counts", stint_count_rows(all_stints, all_segments))
        if all_pbp_rows:
            for gid in recent_pbp_ids:
                conn.execute("DELETE FROM fact_pbp WHERE game_id = ?", [gid])
            _bulk_upsert("fact_pbp", all_pbp_rows, delete_season=False)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise

    return {
        "games_final": len(game_rows),
        "games_scheduled": len(scheduled_games),
        "teams": len(team_rows),
        "players": len(player_fact_rows),
        "lineups": len(lineup_rows),
        "shots": len(all_shots),
        "stints": len(all_stints),
        "pbp_events": len(all_pbp_rows),
    }


def run_cdn_ingestion(
    seasons: list[str] | None = None,
    *,
    prior_pbp_games: int = 200,
    full_pbp: bool = False,
    db_path: Path | None = None,
) -> dict[str, dict[str, int]]:
    """Ingest live official NBA seasons directly from cdn.nba.com."""
    target_seasons = seasons or settings.default_seasons
    init_schema(db_path)
    run_id = str(uuid.uuid4())
    started = datetime.now(UTC).replace(tzinfo=None)
    summary: dict[str, dict[str, int]] = {}
    missing: dict[str, list[str]] = {}

    with httpx.Client(http2=False, limits=httpx.Limits(max_connections=30, max_keepalive_connections=20)) as client:
        # Pull current-season schedule JSON from NBA CDN
        sched_resp = client.get(CDN_SCHEDULE_URL, headers=NBA_HEADERS, timeout=20.0)
        sched_resp.raise_for_status()
        sched_json = sched_resp.json().get("leagueSchedule", {})
        cdn_season = str(sched_json.get("seasonYear") or settings.current_season)

        current_final_ids: list[str] = []
        current_scheduled_rows: list[tuple] = []
        for gd in sched_json.get("gameDates", []):
            for g in gd.get("games", []):
                gid = str(g.get("gameId") or "")
                if not gid.startswith("002"):
                    continue
                status_code = int(g.get("gameStatus") or 1)
                if status_code == 3:
                    current_final_ids.append(gid)
                else:
                    h_id = int((g.get("homeTeam") or {}).get("teamId") or 0)
                    a_id = int((g.get("awayTeam") or {}).get("teamId") or 0)
                    raw_date = str(g.get("gameDateEst") or "")[:10]
                    if h_id in TEAM_BY_ID and a_id in TEAM_BY_ID and raw_date:
                        current_scheduled_rows.append(
                            (
                                gid,
                                cdn_season,
                                raw_date,
                                h_id,
                                a_id,
                                None,
                                None,
                                "live" if status_code == 2 else "scheduled",
                                1,
                                1,
                                False,
                                False,
                            )
                        )

        with get_connection(db_path, read_only=False) as conn:
            # Always clear synthetic seed rows when switching to live data
            last_src = conn.execute(
                "SELECT source FROM meta_pipeline_runs ORDER BY started_at DESC LIMIT 1"
            ).fetchone()
            if last_src and last_src[0] == "seed":
                logger.info("Purging synthetic seed dataset before live NBA CDN ingestion...")
                for tbl in (
                    "fact_pbp",
                    "fact_lineup_stints",
                    "fact_stint_counts",
                    "fact_shots",
                    "fact_lineups",
                    "fact_games",
                    "fact_player_season_stats",
                    "fact_team_season_stats",
                    "mart_team_ratings",
                    "mart_game_predictions",
                    "dim_players",
                ):
                    conn.execute(f"DELETE FROM {tbl}")

            conn.execute(
                """
                INSERT INTO meta_pipeline_runs (run_id, started_at, source, seasons, status)
                VALUES (?, ?, 'live_nba_api', ?, 'running')
                """,
                [run_id, started, ",".join(target_seasons)],
            )
            upsert_teams(conn)

            for season in target_seasons:
                if season == cdn_season:
                    gids = sorted(set(current_final_ids))
                    sched_rows = current_scheduled_rows
                    pbp_cap = None  # Pull 100% of current-season PBP, shots, stints, and lineups!
                else:
                    # Regular season game IDs follow 002{YY}00001..002{YY}01230
                    yy = season[2:4]
                    gids = [f"002{yy}{i:05d}" for i in range(1, 1231)]
                    sched_rows = []
                    pbp_cap = None if full_pbp else prior_pbp_games

                try:
                    summary[season] = _ingest_season_from_cdn(
                        conn,
                        client,
                        season,
                        gids,
                        sched_rows,
                        max_pbp_games=pbp_cap,
                    )
                except IncompleteIngestError as exc:
                    logger.error("%s", exc)
                    missing.update(exc.missing)

            try:
                bio_counts = sync_player_bios_in_db(conn)
                logger.info("Synced real player bios: %s", bio_counts)
            except Exception as exc:
                logger.warning("Could not sync ESPN player bios: %s", exc)

            conn.execute(
                """
                UPDATE meta_pipeline_runs
                SET finished_at = ?, status = ?, notes = ?
                WHERE run_id = ?
                """,
                [
                    datetime.now(UTC).replace(tzinfo=None),
                    "incomplete" if missing else "completed",
                    str(summary),
                    run_id,
                ],
            )

    export_parquet_snapshots(db_path)
    if missing:
        raise IncompleteIngestError(missing, summary)
    return summary
