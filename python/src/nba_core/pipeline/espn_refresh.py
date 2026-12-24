"""Incremental NBA daily refresh powered by ESPN public JSON feeds.

Used automatically as a fallback when `cdn.nba.com` returns 403 Forbidden from
cloud datacenter IPs (e.g., GitHub Actions Azure runners). Box scores are counted
only for newly finalized games (`fact_games.status != 'final'` and
`game_date <= today_et`) so every update is strictly idempotent and preserves
historical seasons intact.

On-court ratings, usage, AST%/REB% and lineups are rebuilt from play-by-play (see
`espn_advanced`). Final games still missing stints or per-stint counts are caught up
in the same run, without counting their box scores again.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import duckdb
import httpx

from nba_core.api.live_nba import (
    ESPN_SCOREBOARD_URL,
    ESPN_SUMMARY_URL,
    _fetch_espn_boxscore,
    _norm_abbr,
    _norm_name,
    _safe_int,
)
from nba_core.db import get_connection, init_schema
from nba_core.pipeline.cdn_ingest import _classify_shot_zone
from nba_core.pipeline.espn_advanced import AdvancedGame, apply_advanced_games, build_advanced_game
from nba_core.pipeline.player_bios import sync_player_bios_in_db

logger = logging.getLogger(__name__)

# How far back to look for final games that have no stints at all
ADVANCED_BACKFILL_DAYS = 45


def _parse_clock_min_sec(clock_str: str) -> tuple[int, int]:
    s = str(clock_str or "0:00").strip()
    try:
        if ":" in s:
            m_str, s_str = s.split(":", 1)
            return int(m_str), int(float(s_str))
        return 0, int(float(s))
    except ValueError:
        return 0, 0


def _extract_espn_shots(
    raw_summary: dict[str, Any],
    *,
    season: str,
    game_id: str,
    game_date: str,
    team_id_by_abbr: dict[str, int],
    player_id_by_norm: dict[str, int],
    espn_ath_name_by_id: dict[str, str],
) -> list[tuple]:
    """Extract shooting plays with (x, y) court coordinates from an ESPN summary payload."""
    header = raw_summary.get("header") or {}
    h_comp = (header.get("competitions") or [{}])[0]
    espn_tid_to_abbr: dict[str, str] = {}
    for c in h_comp.get("competitors") or []:
        t_info = c.get("team") or {}
        if t_info.get("id"):
            espn_tid_to_abbr[str(t_info["id"])] = _norm_abbr(t_info.get("abbreviation", ""))

    shot_rows: list[tuple] = []
    for idx, pl in enumerate(raw_summary.get("plays") or [], start=1):
        if not pl.get("shootingPlay"):
            continue
        text = " ".join(str(pl.get("text") or "").split())
        if not text or "free throw" in text.lower():
            continue
        coord = pl.get("coordinate") or {}
        raw_x = coord.get("x")
        raw_y = coord.get("y")
        if raw_x is None or raw_y is None:
            continue
        try:
            fx = float(raw_x)
            fy = float(raw_y)
        except (TypeError, ValueError):
            continue
        if fx < 0.0 or fx > 50.0 or fy < -5.0 or fy > 47.0:
            continue

        # Convert ESPN court feet (x in [0, 50], y in [0, 47] from hoop) to NBA tenths-of-ft
        loc_x = round((fx - 25.0) * 10.0, 1)
        loc_y = round(fy * 10.0, 1)

        parts = pl.get("participants") or []
        espn_pid = str((parts[0].get("athlete") or {}).get("id") or "") if parts else ""
        p_name = espn_ath_name_by_id.get(espn_pid) or text.split(" makes ")[0].split(" misses ")[0].strip()
        if not p_name:
            continue
        nba_pid = player_id_by_norm.get(_norm_name(p_name)) or _safe_int(espn_pid)
        if not nba_pid:
            continue

        t_abbr = espn_tid_to_abbr.get(str((pl.get("team") or {}).get("id") or ""), "")
        team_id = team_id_by_abbr.get(t_abbr, 0)
        if not team_id:
            continue

        made = bool(pl.get("scoringPlay"))
        score_val = _safe_int(pl.get("scoreValue"))
        is_three = score_val == 3 or "three point" in text.lower() or "3-pt" in text.lower()
        shot_val = 3 if is_three else 2
        zone_basic, zone_area, zone_range, dist = _classify_shot_zone(loc_x, loc_y, is_three)

        p_num = int((pl.get("period") or {}).get("number") or 1)
        clk = str((pl.get("clock") or {}).get("displayValue") or "0:00")
        m_rem, s_rem = _parse_clock_min_sec(clk)
        action_type = str((pl.get("type") or {}).get("text") or "Jump Shot")
        play_seq = str(pl.get("sequenceNumber") or pl.get("id") or idx)

        shot_rows.append(
            (
                f"{game_id}_{play_seq}",
                season,
                game_id,
                game_date,
                nba_pid,
                p_name,
                team_id,
                p_num,
                m_rem,
                s_rem,
                action_type,
                "3PT Field Goal" if is_three else "2PT Field Goal",
                zone_basic,
                zone_area,
                zone_range,
                round(dist, 1),
                loc_x,
                loc_y,
                made,
                shot_val,
            )
        )
    return shot_rows


def _fetch_espn_summary(client: httpx.Client, event_id: str) -> dict[str, Any] | None:
    try:
        resp = client.get(ESPN_SUMMARY_URL, params={"event": event_id})
        if resp.status_code == 200:
            return resp.json()
        logger.warning("ESPN summary for event %s returned HTTP %s", event_id, resp.status_code)
    except Exception as exc:
        logger.warning("ESPN summary fetch failed for event %s: %s", event_id, exc)
    return None


def _possessions_from_box(ts: dict[str, Any]) -> float:
    fga = float(ts.get("fga") or 0)
    fta = float(ts.get("fta") or 0)
    oreb = float(ts.get("oreb") or 0)
    tov = float(ts.get("tov") or 0)
    return max(1.0, fga + 0.44 * fta - oreb + tov)


def _increment_player_season_stats(
    conn: duckdb.DuckDBPyConnection,
    *,
    season: str,
    team_id: int,
    players: list[dict[str, Any]],
) -> int:
    """Incrementally add one completed game's boxscore lines into fact_player_season_stats."""
    updated = 0
    for pl in players:
        mins_sec = int(pl.get("minutes_sec") or 0)
        if mins_sec <= 0:
            continue
        pid = int(pl["player_id"])
        name = str(pl["name"])
        pos = str(pl.get("position") or "G-F")
        mins = round(mins_sec / 60.0, 2)

        # Ensure player exists in dim_players
        exists_dim = conn.execute(
            "SELECT 1 FROM dim_players WHERE player_id = ?", [pid]
        ).fetchone()
        if not exists_dim:
            conn.execute(
                "INSERT INTO dim_players (player_id, full_name, team_id, position) VALUES (?, ?, ?, ?)",
                [pid, name, team_id, pos],
            )

        existing = conn.execute(
            """
            SELECT gp, minutes, pts, reb, oreb, dreb, ast, stl, blk, tov, pf,
                   fgm, fga, fg3m, fg3a, ftm, fta, plus_minus,
                   age, off_rating, def_rating, net_rating, usg_pct, ast_pct, reb_pct, pace, pie
            FROM fact_player_season_stats
            WHERE season = ? AND player_id = ?
            """,
            [season, pid],
        ).fetchone()

        if existing:
            gp = int(existing[0]) + 1
            tot_min = float(existing[1]) + mins
            pts = float(existing[2]) + float(pl["pts"])
            reb = float(existing[3]) + float(pl["reb"])
            oreb = float(existing[4]) + float(pl["oreb"])
            dreb = float(existing[5]) + float(pl["dreb"])
            ast = float(existing[6]) + float(pl["ast"])
            stl = float(existing[7]) + float(pl["stl"])
            blk = float(existing[8]) + float(pl["blk"])
            tov = float(existing[9]) + float(pl["tov"])
            pf = float(existing[10]) + float(pl["pf"])
            fgm = float(existing[11]) + float(pl["fgm"])
            fga = float(existing[12]) + float(pl["fga"])
            fg3m = float(existing[13]) + float(pl["fg3m"])
            fg3a = float(existing[14]) + float(pl["fg3a"])
            ftm = float(existing[15]) + float(pl["ftm"])
            fta = float(existing[16]) + float(pl["fta"])
            pm = float(existing[17]) + float(pl["plus_minus"])
            ts_denom = 2.0 * (fga + 0.44 * fta)
            ts_pct = round(pts / ts_denom, 4) if ts_denom > 0 else 0.0
            efg_pct = round((fgm + 0.5 * fg3m) / fga, 4) if fga > 0 else 0.0

            conn.execute(
                """
                UPDATE fact_player_season_stats
                SET team_id = ?, gp = ?, minutes = ?, pts = ?, reb = ?, oreb = ?, dreb = ?,
                    ast = ?, stl = ?, blk = ?, tov = ?, pf = ?,
                    fgm = ?, fga = ?, fg3m = ?, fg3a = ?, ftm = ?, fta = ?,
                    plus_minus = ?, ts_pct = ?, efg_pct = ?
                WHERE season = ? AND player_id = ?
                """,
                [
                    team_id, gp, tot_min, pts, reb, oreb, dreb,
                    ast, stl, blk, tov, pf,
                    fgm, fga, fg3m, fg3a, ftm, fta,
                    pm, ts_pct, efg_pct,
                    season, pid,
                ],
            )
        else:
            pts = float(pl["pts"])
            fga = float(pl["fga"])
            fgm = float(pl["fgm"])
            fg3m = float(pl["fg3m"])
            fta = float(pl["fta"])
            ts_denom = 2.0 * (fga + 0.44 * fta)
            ts_pct = round(pts / ts_denom, 4) if ts_denom > 0 else 0.0
            efg_pct = round((fgm + 0.5 * fg3m) / fga, 4) if fga > 0 else 0.0
            conn.execute(
                """
                INSERT INTO fact_player_season_stats (
                    season, player_id, team_id, position, age, gp, minutes,
                    pts, reb, oreb, dreb, ast, stl, blk, tov, pf,
                    fgm, fga, fg3m, fg3a, ftm, fta, plus_minus,
                    off_rating, def_rating, net_rating, usg_pct, ts_pct, efg_pct,
                    ast_pct, reb_pct, pace, pie
                ) VALUES (?, ?, ?, ?, NULL, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, ?, ?, NULL, NULL, NULL, NULL)
                """,
                [
                    season, pid, team_id, pos, mins,
                    pts, float(pl["reb"]), float(pl["oreb"]), float(pl["dreb"]),
                    float(pl["ast"]), float(pl["stl"]), float(pl["blk"]),
                    float(pl["tov"]), float(pl["pf"]),
                    fgm, fga, fg3m, float(pl["fg3a"]), float(pl["ftm"]), fta,
                    float(pl["plus_minus"]), ts_pct, efg_pct,
                ],
            )
        updated += 1
    return updated


def _recompute_team_season_standings(
    conn: duckdb.DuckDBPyConnection,
    *,
    season: str,
    game_team_deltas: dict[int, list[tuple[float, float, float]]],
) -> None:
    """Recompute exact W/L/PPG/OPPG from fact_games and update ORtg/DRtg/Net/Pace incrementally."""
    agg_rows = conn.execute(
        """
        WITH team_games AS (
            SELECT home_team_id AS team_id, home_score AS pts, away_score AS opp_pts,
                   CASE WHEN home_score > away_score THEN 1 ELSE 0 END AS win
            FROM fact_games
            WHERE season = ? AND status = 'final' AND home_score IS NOT NULL AND away_score IS NOT NULL
            UNION ALL
            SELECT away_team_id AS team_id, away_score AS pts, home_score AS opp_pts,
                   CASE WHEN away_score > home_score THEN 1 ELSE 0 END AS win
            FROM fact_games
            WHERE season = ? AND status = 'final' AND home_score IS NOT NULL AND away_score IS NOT NULL
        )
        SELECT team_id, COUNT(*) AS gp, SUM(win) AS wins,
               COUNT(*) - SUM(win) AS losses,
               AVG(pts) AS ppg, AVG(opp_pts) AS oppg
        FROM team_games
        GROUP BY team_id
        """,
        [season, season],
    ).fetchall()

    for tid, gp, wins, losses, ppg, oppg in agg_rows:
        tid_i = int(tid)
        gp_i = int(gp)
        wins_i = int(wins)
        losses_i = int(losses)
        win_pct = round(wins_i / max(1, gp_i), 4)
        ppg_f = round(float(ppg), 2)
        oppg_f = round(float(oppg), 2)

        cur = conn.execute(
            "SELECT gp, off_rating, def_rating, pace FROM fact_team_season_stats WHERE season = ? AND team_id = ?",
            [season, tid_i],
        ).fetchone()
        if not cur:
            continue

        old_gp = int(cur[0])
        old_off = float(cur[1])
        old_def = float(cur[2])
        old_pace = float(cur[3])

        deltas = game_team_deltas.get(tid_i) or []
        if deltas and gp_i > 0:
            prev_n = max(0, gp_i - len(deltas))
            new_off = (old_off * prev_n + sum(d[0] for d in deltas)) / gp_i
            new_def = (old_def * prev_n + sum(d[1] for d in deltas)) / gp_i
            new_pace = (old_pace * prev_n + sum(d[2] for d in deltas)) / gp_i
        else:
            new_off, new_def, new_pace = old_off, old_def, old_pace

        if gp_i != old_gp or deltas:
            conn.execute(
                """
                UPDATE fact_team_season_stats
                SET gp = ?, wins = ?, losses = ?, win_pct = ?,
                    pts_per_game = ?, opp_pts_per_game = ?,
                    off_rating = ?, def_rating = ?, net_rating = ?, pace = ?
                WHERE season = ? AND team_id = ?
                """,
                [
                    gp_i, wins_i, losses_i, win_pct,
                    ppg_f, oppg_f,
                    round(new_off, 2), round(new_def, 2),
                    round(new_off - new_def, 2), round(new_pace, 2),
                    season, tid_i,
                ],
            )


_ESPN_ID_THRESHOLD = 3_000_000


def deduplicate_espn_players(conn: duckdb.DuckDBPyConnection) -> int:
    """Merge duplicate ESPN-ID player rows into their canonical NBA player_id rows.

    Returns the number of duplicate player records merged and removed.
    """
    rows = conn.execute("SELECT player_id, full_name FROM dim_players ORDER BY player_id ASC").fetchall()
    canonical_by_norm: dict[str, tuple[int, str]] = {}
    duplicates: list[tuple[int, int, str]] = []

    for pid_raw, name_raw in rows:
        pid = int(pid_raw)
        name = str(name_raw)
        key = _norm_name(name)
        if not key:
            continue
        if pid < _ESPN_ID_THRESHOLD:
            canonical_by_norm.setdefault(key, (pid, name))
        elif key in canonical_by_norm:
            canon_pid, canon_name = canonical_by_norm[key]
            duplicates.append((pid, canon_pid, canon_name))

    if not duplicates:
        return 0

    existing_tables = {
        str(r[0])
        for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
        ).fetchall()
    }
    has_player_ratings = "mart_player_ratings" in existing_tables

    for dup_pid, canon_pid, canon_name in duplicates:
        dup_seasons = conn.execute(
            """
            SELECT season, team_id, gp, minutes, pts, reb, oreb, dreb, ast, stl, blk, tov, pf,
                   fgm, fga, fg3m, fg3a, ftm, fta, plus_minus
            FROM fact_player_season_stats
            WHERE player_id = ?
            """,
            [dup_pid],
        ).fetchall()

        for row in dup_seasons:
            (
                season, team_id, d_gp, d_min, d_pts, d_reb, d_oreb, d_dreb,
                d_ast, d_stl, d_blk, d_tov, d_pf,
                d_fgm, d_fga, d_fg3m, d_fg3a, d_ftm, d_fta, d_pm,
            ) = row
            canon_row = conn.execute(
                """
                SELECT gp, minutes, pts, reb, oreb, dreb, ast, stl, blk, tov, pf,
                       fgm, fga, fg3m, fg3a, ftm, fta, plus_minus
                FROM fact_player_season_stats
                WHERE season = ? AND player_id = ?
                """,
                [season, canon_pid],
            ).fetchone()

            if canon_row:
                gp = int(canon_row[0]) + int(d_gp)
                tot_min = float(canon_row[1]) + float(d_min)
                pts = float(canon_row[2]) + float(d_pts)
                reb = float(canon_row[3]) + float(d_reb)
                oreb = float(canon_row[4]) + float(d_oreb)
                dreb = float(canon_row[5]) + float(d_dreb)
                ast = float(canon_row[6]) + float(d_ast)
                stl = float(canon_row[7]) + float(d_stl)
                blk = float(canon_row[8]) + float(d_blk)
                tov = float(canon_row[9]) + float(d_tov)
                pf = float(canon_row[10]) + float(d_pf)
                fgm = float(canon_row[11]) + float(d_fgm)
                fga = float(canon_row[12]) + float(d_fga)
                fg3m = float(canon_row[13]) + float(d_fg3m)
                fg3a = float(canon_row[14]) + float(d_fg3a)
                ftm = float(canon_row[15]) + float(d_ftm)
                fta = float(canon_row[16]) + float(d_fta)
                pm = float(canon_row[17]) + float(d_pm)
                ts_denom = 2.0 * (fga + 0.44 * fta)
                ts_pct = round(pts / ts_denom, 4) if ts_denom > 0 else 0.0
                efg_pct = round((fgm + 0.5 * fg3m) / fga, 4) if fga > 0 else 0.0
                conn.execute(
                    """
                    UPDATE fact_player_season_stats
                    SET team_id = ?, gp = ?, minutes = ?, pts = ?, reb = ?, oreb = ?, dreb = ?,
                        ast = ?, stl = ?, blk = ?, tov = ?, pf = ?,
                        fgm = ?, fga = ?, fg3m = ?, fg3a = ?, ftm = ?, fta = ?,
                        plus_minus = ?, ts_pct = ?, efg_pct = ?
                    WHERE season = ? AND player_id = ?
                    """,
                    [
                        int(team_id), gp, tot_min, pts, reb, oreb, dreb,
                        ast, stl, blk, tov, pf,
                        fgm, fga, fg3m, fg3a, ftm, fta,
                        pm, ts_pct, efg_pct,
                        season, canon_pid,
                    ],
                )
                conn.execute(
                    "DELETE FROM fact_player_season_stats WHERE season = ? AND player_id = ?",
                    [season, dup_pid],
                )
            else:
                conn.execute(
                    "UPDATE fact_player_season_stats SET player_id = ? WHERE season = ? AND player_id = ?",
                    [canon_pid, season, dup_pid],
                )

        conn.execute(
            "UPDATE fact_shots SET player_id = ?, player_name = ? WHERE player_id = ?",
            [canon_pid, canon_name, dup_pid],
        )
        conn.execute(
            "UPDATE fact_pbp SET player_id = ? WHERE player_id = ?",
            [canon_pid, dup_pid],
        )
        if has_player_ratings:
            conn.execute("DELETE FROM mart_player_ratings WHERE player_id = ?", [dup_pid])
        conn.execute("DELETE FROM dim_players WHERE player_id = ?", [dup_pid])

    logger.info("Merged %d duplicate ESPN player row(s) into canonical NBA player_ids.", len(duplicates))
    return len(duplicates)


def run_espn_incremental_refresh(
    seasons: list[str] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Incrementally ingest newly completed NBA games from ESPN public APIs into DuckDB."""
    init_schema(db_path)
    target_seasons = seasons or ["2026-27"]
    today = datetime.now(ZoneInfo("America/New_York")).date()
    today_et = today.isoformat()
    backfill_from = (today - timedelta(days=ADVANCED_BACKFILL_DAYS)).isoformat()
    run_id = str(uuid.uuid4())
    started_at = datetime.now(UTC).isoformat()

    summary: dict[str, Any] = {
        "source": "live_espn_incremental",
        "seasons": target_seasons,
        "games_finalized": 0,
        "pbp_events_added": 0,
        "shots_added": 0,
        "players_updated": 0,
        "advanced_games": 0,
        "advanced_players": 0,
        "lineups": 0,
    }

    with get_connection(db_path, read_only=False) as conn:
        merged_dups = deduplicate_espn_players(conn)
        if merged_dups:
            summary["players_deduplicated"] = merged_dups
        team_rows = conn.execute("SELECT team_id, abbr FROM dim_teams").fetchall()
        team_id_by_abbr = {str(r[1]): int(r[0]) for r in team_rows}
        player_id_by_norm = {
            _norm_name(str(r[1])): int(r[0])
            for r in conn.execute(
                "SELECT player_id, full_name FROM dim_players ORDER BY player_id DESC"
            ).fetchall()
        }

        conn.execute(
            """
            INSERT INTO meta_pipeline_runs (run_id, started_at, source, seasons, status)
            VALUES (?, ?, 'live_espn_incremental', ?, 'running')
            """,
            [run_id, started_at, ",".join(target_seasons)],
        )

        with httpx.Client(timeout=10.0, follow_redirects=True) as client:
            for season in target_seasons:
                pending = conn.execute(
                    """
                    SELECT g.game_id, CAST(g.game_date AS VARCHAR), ht.abbr, awt.abbr,
                           g.home_team_id, g.away_team_id, g.status = 'final' AS already_final,
                           EXISTS (
                               SELECT 1 FROM fact_lineup_stints s WHERE s.game_id = g.game_id
                           ) AS has_stints
                    FROM fact_games g
                    JOIN dim_teams ht ON ht.team_id = g.home_team_id
                    JOIN dim_teams awt ON awt.team_id = g.away_team_id
                    WHERE g.season = ?
                      AND g.game_date <= CAST(? AS DATE)
                      AND (
                          g.status != 'final'
                          OR (g.game_date >= CAST(? AS DATE) AND NOT has_stints)
                          -- Stints from before counts were stored (latest season only)
                          OR (
                              has_stints
                              AND g.season = (SELECT MAX(season) FROM fact_games)
                              AND NOT EXISTS (
                                  SELECT 1 FROM fact_stint_counts c WHERE c.game_id = g.game_id
                              )
                          )
                      )
                    ORDER BY g.game_date ASC, g.game_id ASC
                    """,
                    [season, today_et, backfill_from],
                ).fetchall()

                if not pending:
                    logger.info("No pending games for %s through %s.", season, today_et)
                    continue

                by_date: dict[str, list[tuple]] = {}
                for row in pending:
                    by_date.setdefault(str(row[1]), []).append(row)

                game_team_deltas: dict[int, list[tuple[float, float, float]]] = {}
                advanced_games: list[AdvancedGame] = []
                unusable_ids: list[str] = []

                for g_date, date_games in sorted(by_date.items()):
                    try:
                        sb_resp = client.get(
                            ESPN_SCOREBOARD_URL, params={"dates": g_date.replace("-", "")}
                        )
                        if sb_resp.status_code != 200:
                            continue
                        sb_raw = sb_resp.json()
                    except Exception as exc:
                        logger.warning("ESPN scoreboard fetch failed for %s: %s", g_date, exc)
                        continue

                    espn_finals: dict[tuple[str, str], str] = {}
                    for ev in sb_raw.get("events") or []:
                        comp = (ev.get("competitions") or [{}])[0]
                        state = str(((comp.get("status") or {}).get("type") or {}).get("state") or "")
                        if state != "post":
                            continue
                        comps = comp.get("competitors") or []
                        hc = next((c for c in comps if c.get("homeAway") == "home"), None)
                        ac = next((c for c in comps if c.get("homeAway") == "away"), None)
                        if not hc or not ac:
                            continue
                        hab = _norm_abbr((hc.get("team") or {}).get("abbreviation", ""))
                        aab = _norm_abbr((ac.get("team") or {}).get("abbreviation", ""))
                        espn_finals[(hab, aab)] = str(ev.get("id") or "")

                    for gid, _, h_abbr, a_abbr, h_tid, a_tid, already_final, has_stints in date_games:
                        espn_eid = espn_finals.get((str(h_abbr), str(a_abbr)))
                        if not espn_eid:
                            continue

                        sm_raw = _fetch_espn_summary(client, espn_eid)
                        if not sm_raw:
                            continue
                        box = _fetch_espn_boxscore(
                            game_id=str(gid),
                            game_date=g_date,
                            home_abbr=str(h_abbr),
                            away_abbr=str(a_abbr),
                            player_id_by_norm_name=player_id_by_norm,
                            raw_summary=sm_raw,
                        )
                        if not box or box.get("status") != "final":
                            continue

                        h_score = int(box["home"]["score"])
                        a_score = int(box["away"]["score"])
                        if h_score <= 0 and a_score <= 0:
                            continue

                        # Stints feed ratings, usage and lineups, applied once per season below
                        try:
                            adv = build_advanced_game(
                                sm_raw,
                                box,
                                season=season,
                                game_id=str(gid),
                                game_date=g_date,
                                home_team_id=int(h_tid),
                                away_team_id=int(a_tid),
                                team_id_by_abbr=team_id_by_abbr,
                                player_id_by_norm=player_id_by_norm,
                            )
                        except Exception as exc:
                            logger.warning("ESPN stint parsing failed for %s: %s", gid, exc)
                            adv = None
                        if adv:
                            # Usage, AST% and REB% already cover games that had stints
                            adv.rates_counted = bool(has_stints)
                            advanced_games.append(adv)
                        elif has_stints:
                            unusable_ids.append(str(gid))

                        if already_final:
                            continue

                        # 1. Mark game final with scores
                        conn.execute(
                            "UPDATE fact_games SET status = 'final', home_score = ?, away_score = ? WHERE game_id = ?",
                            [h_score, a_score, str(gid)],
                        )
                        summary["games_finalized"] += 1

                        # 2. Store enriched PBP + Win Probability
                        pbp_events = box.get("live_pbp") or []
                        if pbp_events:
                            conn.execute("DELETE FROM fact_pbp WHERE game_id = ?", [str(gid)])
                            pbp_rows = [
                                (
                                    str(gid),
                                    int(ev["event_num"]),
                                    int(ev["period"]),
                                    str(ev["clock"]),
                                    float(ev["seconds_elapsed"]),
                                    str(ev["event_type"]),
                                    team_id_by_abbr.get(str(ev.get("team_abbr") or "")) or None,
                                    ev.get("player_id"),
                                    str(ev["description"]),
                                    int(ev["home_score"]),
                                    int(ev["away_score"]),
                                    float(ev["home_win_prob"]),
                                )
                                for ev in pbp_events
                            ]
                            conn.executemany(
                                "INSERT OR REPLACE INTO fact_pbp VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                pbp_rows,
                            )
                            summary["pbp_events_added"] += len(pbp_rows)

                        # 3. Extract & store shot coordinates from ESPN summary
                        try:
                            ath_names: dict[str, str] = {}
                            for p_blk in (sm_raw.get("boxscore") or {}).get("players") or []:
                                for st_blk in p_blk.get("statistics") or []:
                                    for a_row in st_blk.get("athletes") or []:
                                        ao = a_row.get("athlete") or {}
                                        if ao.get("id") and ao.get("displayName"):
                                            ath_names[str(ao["id"])] = str(ao["displayName"])
                            shot_rows = _extract_espn_shots(
                                sm_raw,
                                season=season,
                                game_id=str(gid),
                                game_date=g_date,
                                team_id_by_abbr=team_id_by_abbr,
                                player_id_by_norm=player_id_by_norm,
                                espn_ath_name_by_id=ath_names,
                            )
                            if shot_rows:
                                conn.execute("DELETE FROM fact_shots WHERE game_id = ?", [str(gid)])
                                conn.executemany(
                                    "INSERT OR REPLACE INTO fact_shots VALUES ("
                                    + ",".join(["?"] * 20)
                                    + ")",
                                    shot_rows,
                                )
                                summary["shots_added"] += len(shot_rows)
                        except Exception as exc:
                            logger.debug("ESPN shots extraction skipped for %s: %s", gid, exc)

                        # 4. Increment player season stats
                        summary["players_updated"] += _increment_player_season_stats(
                            conn, season=season, team_id=int(h_tid), players=box["home"]["players"]
                        )
                        summary["players_updated"] += _increment_player_season_stats(
                            conn, season=season, team_id=int(a_tid), players=box["away"]["players"]
                        )

                        # 5. Track game possessions & ratings for team season averages
                        h_poss = _possessions_from_box(box["home"]["team_stats"])
                        a_poss = _possessions_from_box(box["away"]["team_stats"])
                        avg_poss = 0.5 * (h_poss + a_poss)
                        h_ortg = 100.0 * h_score / avg_poss
                        a_ortg = 100.0 * a_score / avg_poss
                        game_team_deltas.setdefault(int(h_tid), []).append((h_ortg, a_ortg, avg_poss))
                        game_team_deltas.setdefault(int(a_tid), []).append((a_ortg, h_ortg, avg_poss))

                # Recompute team W/L/PPG/OPPG/ORtg/DRtg/Net/Pace for this season
                _recompute_team_season_standings(
                    conn, season=season, game_team_deltas=game_team_deltas
                )

                # Bring on-court ratings, usage, AST%/REB% and lineups up to date
                adv_counts = apply_advanced_games(
                    conn, season=season, games=advanced_games, unusable_ids=unusable_ids
                )
                summary["advanced_games"] += len(advanced_games)
                summary["advanced_players"] += adv_counts["players"]
                summary["lineups"] += adv_counts["lineups"]

        # Keep player bios/ages up to date via ESPN rosters
        try:
            bio_res = sync_player_bios_in_db(conn)
            summary["bios_matched"] = bio_res.get("matched_players", 0)
        except Exception as exc:
            logger.warning("Player bios sync skipped: %s", exc)

        conn.execute(
            "UPDATE meta_pipeline_runs SET finished_at = ?, status = 'success' WHERE run_id = ?",
            [datetime.now(UTC).isoformat(), run_id],
        )

    logger.info("ESPN incremental refresh complete: %s", summary)
    return summary
