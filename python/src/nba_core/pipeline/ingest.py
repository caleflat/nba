"""Live NBA data ingestion using nba_api and public NBA CDN endpoints."""

from __future__ import annotations

import logging
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx
import pandas as pd
from nba_api.stats.endpoints import (
    leaguedashlineups,
    leaguedashplayerstats,
    leaguedashteamstats,
    leaguegamefinder,
    shotchartdetail,
)

from nba_core.config import settings
from nba_core.db import export_parquet_snapshots, get_connection, init_schema
from nba_core.pipeline.pbp_stints import in_game_home_win_prob, period_and_clock_to_elapsed
from nba_core.pipeline.teams_meta import NBA_TEAMS, TEAM_BY_ID

logger = logging.getLogger(__name__)

NBA_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://www.nba.com/",
    "Origin": "https://www.nba.com",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "x-nba-stats-origin": "stats",
    "x-nba-stats-token": "true",
}


def _sleep() -> None:
    time.sleep(settings.nba_api_delay_seconds)


def upsert_teams(conn: duckdb.DuckDBPyConnection) -> int:
    rows = [
        (
            t.team_id,
            t.abbr,
            t.name,
            t.city,
            t.nickname,
            t.conference,
            t.division,
            t.primary_color,
            t.secondary_color,
        )
        for t in NBA_TEAMS
    ]
    conn.executemany(
        """
        INSERT OR REPLACE INTO dim_teams
        (team_id, abbr, name, city, nickname, conference, division, primary_color, secondary_color)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return len(rows)


def ingest_players_for_season(conn: duckdb.DuckDBPyConnection, season: str) -> int:
    logger.info("Fetching player stats (Base + Advanced) for %s...", season)
    base_df = leaguedashplayerstats.LeagueDashPlayerStats(
        season=season,
        season_type_all_star="Regular Season",
        per_mode_detailed="Totals",
        measure_type_detailed_defense="Base",
        timeout=settings.nba_api_timeout,
        headers=NBA_HEADERS,
    ).get_data_frames()[0]
    _sleep()

    adv_df = leaguedashplayerstats.LeagueDashPlayerStats(
        season=season,
        season_type_all_star="Regular Season",
        per_mode_detailed="Totals",
        measure_type_detailed_defense="Advanced",
        timeout=settings.nba_api_timeout,
        headers=NBA_HEADERS,
    ).get_data_frames()[0]
    _sleep()

    if base_df.empty:
        logger.warning("No player stats returned for season %s", season)
        return 0

    adv_cols = [
        "PLAYER_ID",
        "OFF_RATING",
        "DEF_RATING",
        "NET_RATING",
        "USG_PCT",
        "TS_PCT",
        "EFG_PCT",
        "AST_PCT",
        "REB_PCT",
        "PACE",
        "PIE",
    ]
    adv_subset = adv_df[[c for c in adv_cols if c in adv_df.columns]].drop_duplicates("PLAYER_ID")
    merged = base_df.merge(adv_subset, on="PLAYER_ID", how="left", suffixes=("", "_ADV"))

    # Infer rough position bucket if missing from dashboard endpoint
    dim_rows = []
    fact_rows = []
    for row in merged.itertuples(index=False):
        pid = int(row.PLAYER_ID)
        tid = int(row.TEAM_ID)
        name = str(row.PLAYER_NAME)
        age = float(row.AGE) if pd.notna(getattr(row, "AGE", None)) else None
        mins = float(row.MIN or 0.0)
        gp = int(row.GP or 0)
        ast_pg = float(row.AST or 0.0) / max(1, gp)
        reb_pg = float(row.REB or 0.0) / max(1, gp)
        blk_pg = float(row.BLK or 0.0) / max(1, gp)
        if reb_pg >= 7.2 or blk_pg >= 1.2:
            pos = "C" if reb_pg >= 8.5 or blk_pg >= 1.5 else "F-C"
        elif ast_pg >= 4.2:
            pos = "G"
        elif reb_pg >= 4.8:
            pos = "F"
        else:
            pos = "G-F"

        dim_rows.append((pid, name, tid, pos, age, None, None))
        fact_rows.append(
            (
                season,
                pid,
                tid,
                pos,
                age,
                gp,
                mins,
                float(row.PTS or 0.0),
                float(row.REB or 0.0),
                float(row.OREB or 0.0),
                float(row.DREB or 0.0),
                float(row.AST or 0.0),
                float(row.STL or 0.0),
                float(row.BLK or 0.0),
                float(row.TOV or 0.0),
                float(row.PF or 0.0),
                float(row.FGM or 0.0),
                float(row.FGA or 0.0),
                float(row.FG3M or 0.0),
                float(row.FG3A or 0.0),
                float(row.FTM or 0.0),
                float(row.FTA or 0.0),
                float(row.PLUS_MINUS or 0.0),
                float(row.OFF_RATING) if pd.notna(getattr(row, "OFF_RATING", None)) else None,
                float(row.DEF_RATING) if pd.notna(getattr(row, "DEF_RATING", None)) else None,
                float(row.NET_RATING) if pd.notna(getattr(row, "NET_RATING", None)) else None,
                float(row.USG_PCT) if pd.notna(getattr(row, "USG_PCT", None)) else None,
                float(row.TS_PCT) if pd.notna(getattr(row, "TS_PCT", None)) else None,
                float(row.EFG_PCT) if pd.notna(getattr(row, "EFG_PCT", None)) else None,
                float(row.AST_PCT) if pd.notna(getattr(row, "AST_PCT", None)) else None,
                float(row.REB_PCT) if pd.notna(getattr(row, "REB_PCT", None)) else None,
                float(row.PACE) if pd.notna(getattr(row, "PACE", None)) else None,
                float(row.PIE) if pd.notna(getattr(row, "PIE", None)) else None,
            )
        )

    conn.executemany(
        """
        INSERT OR REPLACE INTO dim_players
        (player_id, full_name, team_id, position, age, height, weight)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        dim_rows,
    )
    conn.execute("DELETE FROM fact_player_season_stats WHERE season = ?", [season])
    conn.executemany(
        """
        INSERT INTO fact_player_season_stats VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        fact_rows,
    )
    return len(fact_rows)


def ingest_teams_for_season(conn: duckdb.DuckDBPyConnection, season: str) -> int:
    logger.info("Fetching team stats (Base + Advanced) for %s...", season)
    base_df = leaguedashteamstats.LeagueDashTeamStats(
        season=season,
        season_type_all_star="Regular Season",
        per_mode_detailed="PerGame",
        measure_type_detailed_defense="Base",
        timeout=settings.nba_api_timeout,
        headers=NBA_HEADERS,
    ).get_data_frames()[0]
    _sleep()

    adv_df = leaguedashteamstats.LeagueDashTeamStats(
        season=season,
        season_type_all_star="Regular Season",
        measure_type_detailed_defense="Advanced",
        timeout=settings.nba_api_timeout,
        headers=NBA_HEADERS,
    ).get_data_frames()[0]
    _sleep()

    if base_df.empty or adv_df.empty:
        return 0

    merged = adv_df.merge(
        base_df[["TEAM_ID", "PTS", "PLUS_MINUS", "FTA", "FGA"]],
        on="TEAM_ID",
        how="left",
        suffixes=("", "_BASE"),
    )

    rows = []
    for row in merged.itertuples(index=False):
        tid = int(row.TEAM_ID)
        if tid not in TEAM_BY_ID:
            continue
        pts_pg = float(row.PTS or 0.0)
        pm = float(row.PLUS_MINUS or 0.0)
        opp_pts = pts_pg - pm
        fga = float(row.FGA or 1.0)
        fta = float(row.FTA or 0.0)
        rows.append(
            (
                season,
                tid,
                int(row.GP or 0),
                int(row.W or 0),
                int(row.L or 0),
                float(row.W_PCT or 0.0),
                float(row.OFF_RATING or 110.0),
                float(row.DEF_RATING or 110.0),
                float(row.NET_RATING or 0.0),
                float(row.PACE or 99.0),
                float(row.EFG_PCT) if pd.notna(getattr(row, "EFG_PCT", None)) else None,
                float(row.TS_PCT) if pd.notna(getattr(row, "TS_PCT", None)) else None,
                float(row.TM_TOV_PCT) if pd.notna(getattr(row, "TM_TOV_PCT", None)) else None,
                float(row.OREB_PCT) if pd.notna(getattr(row, "OREB_PCT", None)) else None,
                fta / max(1.0, fga),
                pts_pg,
                opp_pts,
            )
        )

    conn.execute("DELETE FROM fact_team_season_stats WHERE season = ?", [season])
    conn.executemany(
        """
        INSERT INTO fact_team_season_stats VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        rows,
    )
    return len(rows)


def ingest_games_for_season(conn: duckdb.DuckDBPyConnection, season: str) -> int:
    logger.info("Fetching completed games for %s...", season)
    df = leaguegamefinder.LeagueGameFinder(
        season_nullable=season,
        league_id_nullable="00",
        season_type_nullable="Regular Season",
        timeout=settings.nba_api_timeout,
        headers=NBA_HEADERS,
    ).get_data_frames()[0]
    _sleep()

    if df.empty:
        return 0

    games_map: dict[str, dict] = {}
    for row in df.itertuples(index=False):
        gid = str(row.GAME_ID)
        tid = int(row.TEAM_ID)
        if tid not in TEAM_BY_ID:
            continue
        matchup = str(row.MATCHUP)
        is_home = "vs." in matchup
        entry = games_map.setdefault(
            gid,
            {
                "game_id": gid,
                "season": season,
                "game_date": str(row.GAME_DATE),
                "home_team_id": None,
                "away_team_id": None,
                "home_score": None,
                "away_score": None,
                "status": "final",
            },
        )
        if is_home:
            entry["home_team_id"] = tid
            entry["home_score"] = int(row.PTS) if pd.notna(row.PTS) else None
        else:
            entry["away_team_id"] = tid
            entry["away_score"] = int(row.PTS) if pd.notna(row.PTS) else None

    valid_games = [
        g for g in games_map.values() if g["home_team_id"] is not None and g["away_team_id"] is not None
    ]
    valid_games.sort(key=lambda g: (g["game_date"], g["game_id"]))

    # Compute rest days & back-to-back flags
    last_played: dict[int, datetime] = {}
    rows = []
    for g in valid_games:
        dt = datetime.strptime(g["game_date"], "%Y-%m-%d")
        h_id = g["home_team_id"]
        a_id = g["away_team_id"]
        h_rest = min(5, max(0, (dt - last_played[h_id]).days - 1)) if h_id in last_played else 2
        a_rest = min(5, max(0, (dt - last_played[a_id]).days - 1)) if a_id in last_played else 2
        last_played[h_id] = dt
        last_played[a_id] = dt
        rows.append(
            (
                g["game_id"],
                g["season"],
                g["game_date"],
                h_id,
                a_id,
                g["home_score"],
                g["away_score"],
                g["status"],
                h_rest,
                a_rest,
                h_rest == 0,
                a_rest == 0,
            )
        )

    conn.execute("DELETE FROM fact_games WHERE season = ? AND status = 'final'", [season])
    conn.executemany(
        """
        INSERT OR REPLACE INTO fact_games VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return len(rows)


def ingest_upcoming_schedule(conn: duckdb.DuckDBPyConnection, season: str) -> int:
    """Pull full league schedule JSON from NBA CDN to populate upcoming unplayed games."""
    url = "https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json"
    logger.info("Fetching NBA CDN schedule for upcoming games (%s)...", season)
    try:
        resp = httpx.get(url, headers=NBA_HEADERS, timeout=settings.nba_api_timeout)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        logger.warning("Could not fetch NBA CDN schedule: %s", exc)
        return 0

    league_schedule = payload.get("leagueSchedule", {})
    season_year = str(league_schedule.get("seasonYear", ""))
    if season_year and season_year != season:
        logger.info("CDN schedule is for %s (requested %s); importing matching regular season games.", season_year, season)

    rows = []
    for gd in league_schedule.get("gameDates", []):
        for game in gd.get("games", []):
            gid = str(game.get("gameId", ""))
            # Regular season game IDs start with '002'
            if not gid.startswith("002"):
                continue
            status_code = int(game.get("gameStatus", 1))
            if status_code == 3:
                continue  # Already completed
            home = game.get("homeTeam", {})
            away = game.get("awayTeam", {})
            h_id = int(home.get("teamId") or 0)
            a_id = int(away.get("teamId") or 0)
            if h_id not in TEAM_BY_ID or a_id not in TEAM_BY_ID:
                continue
            raw_date = str(game.get("gameDateEst", ""))[:10]
            if not raw_date:
                continue
            rows.append(
                (
                    gid,
                    season_year or season,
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

    if rows:
        conn.executemany(
            """
            INSERT OR REPLACE INTO fact_games VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
    return len(rows)


def ingest_lineups_for_season(
    conn: duckdb.DuckDBPyConnection,
    season: str,
    group_sizes: tuple[int, ...] = (5, 3, 2),
) -> int:
    total = 0
    for gsize in group_sizes:
        logger.info("Fetching %d-man lineups for %s...", gsize, season)
        try:
            df = leaguedashlineups.LeagueDashLineups(
                season=season,
                season_type_all_star="Regular Season",
                group_quantity=gsize,
                measure_type_detailed_defense="Advanced",
                timeout=settings.nba_api_timeout,
                headers=NBA_HEADERS,
            ).get_data_frames()[0]
            _sleep()
        except Exception as exc:
            logger.warning("Failed fetching %d-man lineups for %s: %s", gsize, season, exc)
            continue

        if df.empty:
            continue

        # Keep top 350 highest-minute lineups per group size for fast local analytics
        df = df.sort_values("MIN", ascending=False).head(350)
        rows = []
        for row in df.itertuples(index=False):
            tid = int(row.TEAM_ID)
            if tid not in TEAM_BY_ID:
                continue
            raw_ids = str(row.GROUP_ID).strip("-").replace("-", ",")
            mins = float(row.MIN or 0.0)
            pace = float(getattr(row, "PACE", 99.0) or 99.0)
            poss = float(getattr(row, "POSS", 0.0) or (mins * pace / 48.0))
            off_r = float(row.OFF_RATING or 110.0)
            def_r = float(row.DEF_RATING or 110.0)
            net_r = float(row.NET_RATING or (off_r - def_r))
            rows.append(
                (
                    season,
                    gsize,
                    f"{tid}_{raw_ids}",
                    tid,
                    raw_ids,
                    str(row.GROUP_NAME),
                    int(row.GP or 0),
                    mins,
                    poss,
                    off_r,
                    def_r,
                    net_r,
                    float(row.EFG_PCT) if pd.notna(getattr(row, "EFG_PCT", None)) else None,
                    float(row.TS_PCT) if pd.notna(getattr(row, "TS_PCT", None)) else None,
                    float(row.TM_TOV_PCT) if pd.notna(getattr(row, "TM_TOV_PCT", None)) else None,
                    float(row.OREB_PCT) if pd.notna(getattr(row, "OREB_PCT", None)) else None,
                    pace,
                    net_r * poss / 100.0,
                )
            )

        conn.execute(
            "DELETE FROM fact_lineups WHERE season = ? AND group_size = ?",
            [season, gsize],
        )
        conn.executemany(
            """
            INSERT OR REPLACE INTO fact_lineups VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            rows,
        )
        total += len(rows)
    return total


def ingest_shots_for_season(
    conn: duckdb.DuckDBPyConnection,
    season: str,
    max_teams: int = 30,
) -> int:
    """Ingest shot chart coordinates for a season (fetching league-wide in one shot or per team)."""
    logger.info("Fetching shot chart data for %s...", season)
    dfs: list[pd.DataFrame] = []
    try:
        df = shotchartdetail.ShotChartDetail(
            team_id=0,
            player_id=0,
            season_nullable=season,
            season_type_all_star="Regular Season",
            context_measure_simple="FGA",
            timeout=settings.nba_api_timeout,
            headers=NBA_HEADERS,
        ).get_data_frames()[0]
        _sleep()
        if not df.empty:
            dfs.append(df)
    except Exception as exc:
        logger.warning("League-wide shot chart failed (%s); falling back to per-team pulls.", exc)
        for team in NBA_TEAMS[:max_teams]:
            try:
                tdf = shotchartdetail.ShotChartDetail(
                    team_id=team.team_id,
                    player_id=0,
                    season_nullable=season,
                    season_type_all_star="Regular Season",
                    context_measure_simple="FGA",
                    timeout=settings.nba_api_timeout,
                    headers=NBA_HEADERS,
                ).get_data_frames()[0]
                _sleep()
                if not tdf.empty:
                    dfs.append(tdf)
            except Exception as team_exc:
                logger.warning("Shot pull failed for %s: %s", team.abbr, team_exc)

    if not dfs:
        return 0

    full_df = pd.concat(dfs, ignore_index=True)
    rows = []
    for row in full_df.itertuples(index=False):
        tid = int(row.TEAM_ID)
        if tid not in TEAM_BY_ID:
            continue
        gid = str(row.GAME_ID)
        geid = int(row.GAME_EVENT_ID)
        raw_date = str(row.GAME_DATE)
        if len(raw_date) == 8 and raw_date.isdigit():
            fmt_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:]}"
        else:
            fmt_date = raw_date
        shot_type = str(getattr(row, "SHOT_TYPE", "2PT Field Goal"))
        shot_val = 3 if "3PT" in shot_type else 2
        rows.append(
            (
                f"{gid}_{geid}",
                season,
                gid,
                fmt_date,
                int(row.PLAYER_ID),
                str(row.PLAYER_NAME),
                tid,
                int(row.PERIOD),
                int(row.MINUTES_REMAINING),
                int(row.SECONDS_REMAINING),
                str(getattr(row, "ACTION_TYPE", "")),
                shot_type,
                str(row.SHOT_ZONE_BASIC),
                str(row.SHOT_ZONE_AREA),
                str(getattr(row, "SHOT_ZONE_RANGE", "")),
                float(row.SHOT_DISTANCE),
                float(row.LOC_X),
                float(row.LOC_Y),
                bool(int(row.SHOT_MADE_FLAG)),
                shot_val,
            )
        )

    conn.execute("DELETE FROM fact_shots WHERE season = ?", [season])
    conn.executemany(
        """
        INSERT OR REPLACE INTO fact_shots VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        rows,
    )
    return len(rows)


def ingest_recent_pbp(conn: duckdb.DuckDBPyConnection, season: str, limit_games: int = 12) -> int:
    """Ingest live/completed play-by-play for the most recent completed games via NBA CDN."""
    game_rows = conn.execute(
        """
        SELECT game_id, home_team_id, away_team_id
        FROM fact_games
        WHERE season = ? AND status = 'final'
        ORDER BY game_date DESC, game_id DESC
        LIMIT ?
        """,
        [season, limit_games],
    ).fetchall()

    total_events = 0
    for game_id, home_tid, away_tid in game_rows:
        url = f"https://cdn.nba.com/static/json/liveData/playbyplay/playbyplay_{game_id}.json"
        try:
            resp = httpx.get(url, headers=NBA_HEADERS, timeout=20)
            if resp.status_code != 200:
                continue
            actions = resp.json().get("game", {}).get("actions", [])
        except Exception:
            continue

        if not actions:
            continue

        pbp_rows = []
        for act in actions:
            enum = int(act.get("actionNumber", 0))
            period = int(act.get("period", 1))
            clock = str(act.get("clock", "PT12M00.00S"))
            sec_elapsed = period_and_clock_to_elapsed(period, clock)
            h_score = int(act.get("scoreHome") or 0)
            a_score = int(act.get("scoreAway") or 0)
            wp = in_game_home_win_prob(h_score, a_score, sec_elapsed, pregame_home_margin=2.5)
            tid_raw = act.get("teamId")
            pid_raw = act.get("personId")
            pbp_rows.append(
                (
                    game_id,
                    enum,
                    period,
                    clock,
                    sec_elapsed,
                    str(act.get("actionType", "event")),
                    int(tid_raw) if tid_raw else None,
                    int(pid_raw) if pid_raw else None,
                    str(act.get("description", "")),
                    h_score,
                    a_score,
                    wp,
                )
            )

        conn.execute("DELETE FROM fact_pbp WHERE game_id = ?", [game_id])
        conn.executemany(
            """
            INSERT OR REPLACE INTO fact_pbp VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            pbp_rows,
        )
        total_events += len(pbp_rows)
        _sleep()

    return total_events


def run_live_ingestion(
    seasons: list[str] | None = None,
    *,
    include_shots: bool = True,
    pbp_games: int = 10,
    db_path: Path | None = None,
) -> dict[str, dict[str, int]]:
    target_seasons = seasons or settings.default_seasons
    init_schema(db_path)
    run_id = str(uuid.uuid4())
    started = datetime.now(UTC).replace(tzinfo=None)
    summary: dict[str, dict[str, int]] = {}

    with get_connection(db_path, read_only=False) as conn:
        # If previous data came from offline seed, purge synthetic rows before live ingest
        last_src = conn.execute(
            "SELECT source FROM meta_pipeline_runs ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        if last_src and last_src[0] == "seed":
            logger.info("Clearing previous synthetic seed dataset before live ingestion...")
            for tbl in (
                "fact_pbp",
                "fact_lineup_stints",
                "fact_shots",
                "fact_lineups",
                "fact_games",
                "fact_player_season_stats",
                "fact_team_season_stats",
                "mart_player_ratings",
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
            season_counts: dict[str, int] = {}
            season_counts["players"] = ingest_players_for_season(conn, season)
            season_counts["teams"] = ingest_teams_for_season(conn, season)
            season_counts["games_final"] = ingest_games_for_season(conn, season)
            season_counts["lineups"] = ingest_lineups_for_season(conn, season)
            if include_shots:
                season_counts["shots"] = ingest_shots_for_season(conn, season)
            if pbp_games > 0:
                season_counts["pbp_events"] = ingest_recent_pbp(conn, season, limit_games=pbp_games)
            summary[season] = season_counts

        if target_seasons:
            upcoming = ingest_upcoming_schedule(conn, target_seasons[-1])
            summary[target_seasons[-1]]["games_upcoming"] = upcoming

        conn.execute(
            """
            UPDATE meta_pipeline_runs
            SET finished_at = ?, status = 'completed', notes = ?
            WHERE run_id = ?
            """,
            [datetime.now(UTC).replace(tzinfo=None), str(summary), run_id],
        )

    export_parquet_snapshots(db_path)
    return summary
