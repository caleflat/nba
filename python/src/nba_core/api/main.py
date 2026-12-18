"""FastAPI application serving NBA player impact, team ratings, games, lineups, shots, and PBP."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import duckdb
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from nba_core.api.s3_sync import ensure_s3_db_synced
from nba_core.api.schemas import (
    GameDetailResponse,
    GamePredictionOut,
    GamesResponse,
    LineupOut,
    LineupsResponse,
    MetaResponse,
    PbpEventOut,
    PlayerLeaderboardResponse,
    PlayerRatingOut,
    ShotChartResponse,
    ShotPointOut,
    ShotZoneSummaryOut,
    TeamMetaOut,
    TeamRatingOut,
    TeamRatingsResponse,
)
from nba_core.config import settings
from nba_core.db import get_connection

ALLOWED_PLAYER_SORTS = {
    "total_impact": "r.total_impact",
    "off_impact": "r.off_impact",
    "def_impact": "r.def_impact",
    "ewins": "r.ewins",
    "minutes": "r.minutes",
    "mpg": "r.mpg",
    "pts_per_36": "r.pts_per_36",
    "reb_per_36": "r.reb_per_36",
    "ast_per_36": "r.ast_per_36",
    "ts_pct": "r.ts_pct",
    "usg_pct": "r.usg_pct",
    "box_prior": "r.box_prior",
    "on_off_component": "r.on_off_component",
}

ALLOWED_LINEUP_SORTS = {
    "net_rating": "l.net_rating",
    "off_rating": "l.off_rating",
    "def_rating": "l.def_rating",
    "possessions": "l.possessions",
    "minutes": "l.minutes",
    "efg_pct": "l.efg_pct",
    "plus_minus": "l.plus_minus",
}


def create_app(db_path: Path | None = None) -> FastAPI:
    app = FastAPI(
        title="NBA Analytics API",
        version="0.1.0",
        description="Local-first NBA analytics API backed by DuckDB & Parquet.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    def _startup_sync() -> None:
        if db_path is None:
            ensure_s3_db_synced(settings.db_path)

    def _conn() -> duckdb.DuckDBPyConnection:
        target = db_path or settings.db_path
        if db_path is None:
            ensure_s3_db_synced(target)
        if not target.exists():
            raise HTTPException(
                status_code=503,
                detail=f"DuckDB database not found at {target}. Run `make seed` or `make ingest` first.",
            )
        return duckdb.connect(str(target), read_only=True)

    @app.get("/api/health")
    def health() -> dict:
        target = db_path or settings.db_path
        if not target.exists():
            return {"status": "degraded", "db_exists": False}
        with get_connection(target, read_only=True) as conn:
            players = conn.execute("SELECT COUNT(*) FROM mart_player_ratings").fetchone()[0]
            teams = conn.execute("SELECT COUNT(*) FROM mart_team_ratings").fetchone()[0]
            games = conn.execute("SELECT COUNT(*) FROM fact_games").fetchone()[0]
            shots = conn.execute("SELECT COUNT(*) FROM fact_shots").fetchone()[0]
            lineups = conn.execute("SELECT COUNT(*) FROM fact_lineups").fetchone()[0]
        return {
            "status": "ok",
            "db_exists": True,
            "counts": {
                "player_ratings": players,
                "team_ratings": teams,
                "games": games,
                "shots": shots,
                "lineups": lineups,
            },
        }

    @app.get("/api/meta", response_model=MetaResponse)
    def get_meta() -> MetaResponse:
        conn = _conn()
        try:
            seasons = [
                str(r[0])
                for r in conn.execute(
                    "SELECT DISTINCT season FROM mart_team_ratings ORDER BY season DESC"
                ).fetchall()
            ]
            models = [
                str(r[0])
                for r in conn.execute(
                    "SELECT DISTINCT model_version FROM mart_player_ratings ORDER BY model_version"
                ).fetchall()
            ]
            run_row = conn.execute(
                """
                SELECT source, CAST(finished_at AS VARCHAR)
                FROM meta_pipeline_runs
                ORDER BY started_at DESC
                LIMIT 1
                """
            ).fetchone()
            team_rows = conn.execute(
                """
                SELECT team_id, abbr, name, city, nickname, conference, division, primary_color, secondary_color
                FROM dim_teams
                ORDER BY abbr
                """
            ).fetchall()
            return MetaResponse(
                seasons=seasons or settings.default_seasons,
                current_season=seasons[0] if seasons else settings.current_season,
                model_versions=models or [settings.default_model_version],
                data_source=str(run_row[0]) if run_row else "unknown",
                last_updated=str(run_row[1]) if run_row and run_row[1] else None,
                teams=[
                    TeamMetaOut(
                        team_id=int(r[0]),
                        abbr=str(r[1]),
                        name=str(r[2]),
                        city=str(r[3]),
                        nickname=str(r[4]),
                        conference=str(r[5]),
                        division=str(r[6]),
                        primary_color=str(r[7]),
                        secondary_color=str(r[8]),
                    )
                    for r in team_rows
                ],
            )
        finally:
            conn.close()

    @app.get("/api/players", response_model=PlayerLeaderboardResponse)
    def get_players(
        season: str = Query(default=settings.current_season),
        model_version: str = Query(default=settings.default_model_version),
        team: str | None = Query(default=None, description="Team abbreviation, e.g. OKC"),
        position: str | None = Query(default=None, description="Position filter: G, F, C"),
        min_minutes: float = Query(default=0.0, ge=0.0),
        search: str | None = Query(default=None),
        sort_by: str = Query(default="total_impact"),
        sort_dir: Literal["asc", "desc"] = Query(default="desc"),
        limit: int = Query(default=100, ge=1, le=600),
        offset: int = Query(default=0, ge=0),
    ) -> PlayerLeaderboardResponse:
        sort_col = ALLOWED_PLAYER_SORTS.get(sort_by, "r.total_impact")
        direction = "ASC" if sort_dir == "asc" else "DESC"

        where = ["r.season = ?", "r.model_version = ?", "r.minutes >= ?"]
        params: list = [season, model_version, min_minutes]

        if team:
            where.append("t.abbr = ?")
            params.append(team.upper())
        if position and position.upper() != "ALL":
            where.append("r.position LIKE ?")
            params.append(f"%{position.upper()}%")
        if search:
            where.append("LOWER(p.full_name) LIKE ?")
            params.append(f"%{search.strip().lower()}%")

        where_sql = " AND ".join(where)
        conn = _conn()
        try:
            total_count = int(
                conn.execute(
                    f"""
                    SELECT COUNT(*)
                    FROM mart_player_ratings r
                    JOIN dim_players p ON p.player_id = r.player_id
                    JOIN dim_teams t ON t.team_id = r.team_id
                    WHERE {where_sql}
                    """,
                    params,
                ).fetchone()[0]
            )

            rows = conn.execute(
                f"""
                SELECT
                    r.season, r.model_version, r.player_id, p.full_name,
                    r.team_id, t.abbr, t.primary_color,
                    r.position, r.age, r.gp, r.minutes, r.mpg,
                    r.off_impact, r.def_impact, r.total_impact, r.ewins,
                    r.box_prior, r.on_off_component,
                    r.pts_per_36, r.reb_per_36, r.ast_per_36,
                    r.stl_per_36, r.blk_per_36, r.tov_per_36,
                    r.ts_pct, r.usg_pct, r.fg3a_rate,
                    r.pct_total, r.pct_off, r.pct_def, r.pct_ts, r.pct_usg
                FROM mart_player_ratings r
                JOIN dim_players p ON p.player_id = r.player_id
                JOIN dim_teams t ON t.team_id = r.team_id
                WHERE {where_sql}
                ORDER BY {sort_col} {direction}, r.minutes DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()

            players = [
                PlayerRatingOut(
                    rank=offset + idx + 1,
                    season=str(r[0]),
                    model_version=str(r[1]),
                    player_id=int(r[2]),
                    full_name=str(r[3]),
                    team_id=int(r[4]),
                    team_abbr=str(r[5]),
                    team_color=str(r[6]),
                    position=str(r[7] or "G-F"),
                    age=float(r[8]) if r[8] is not None else None,
                    gp=int(r[9]),
                    minutes=float(r[10]),
                    mpg=float(r[11]),
                    off_impact=float(r[12]),
                    def_impact=float(r[13]),
                    total_impact=float(r[14]),
                    ewins=float(r[15]),
                    box_prior=float(r[16]),
                    on_off_component=float(r[17]),
                    pts_per_36=float(r[18]),
                    reb_per_36=float(r[19]),
                    ast_per_36=float(r[20]),
                    stl_per_36=float(r[21]),
                    blk_per_36=float(r[22]),
                    tov_per_36=float(r[23]),
                    ts_pct=float(r[24]),
                    usg_pct=float(r[25]),
                    fg3a_rate=float(r[26]),
                    pct_total=float(r[27]),
                    pct_off=float(r[28]),
                    pct_def=float(r[29]),
                    pct_ts=float(r[30]),
                    pct_usg=float(r[31]),
                )
                for idx, r in enumerate(rows)
            ]
            return PlayerLeaderboardResponse(
                season=season,
                model_version=model_version,
                total_count=total_count,
                players=players,
            )
        finally:
            conn.close()

    @app.get("/api/teams", response_model=TeamRatingsResponse)
    def get_teams(
        season: str = Query(default=settings.current_season),
        model_version: str = Query(default=settings.default_model_version),
        conference: str | None = Query(default=None),
    ) -> TeamRatingsResponse:
        where = ["r.season = ?", "r.model_version = ?"]
        params: list = [season, model_version]
        if conference and conference.lower() in ("east", "west"):
            where.append("LOWER(t.conference) = ?")
            params.append(conference.lower())

        conn = _conn()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    r.rank, r.season, r.model_version, r.team_id,
                    t.abbr, t.name, t.conference, t.division,
                    t.primary_color, t.secondary_color,
                    r.gp, r.wins, r.losses,
                    r.off_rtg, r.def_rtg, r.net_rtg,
                    r.adj_off_rtg, r.adj_def_rtg, r.adj_net_rtg,
                    r.sos, r.pace, r.power_rating,
                    r.proj_wins, r.proj_losses, r.playoff_prob
                FROM mart_team_ratings r
                JOIN dim_teams t ON t.team_id = r.team_id
                WHERE {" AND ".join(where)}
                ORDER BY r.rank ASC
                """,
                params,
            ).fetchall()

            avg_row = conn.execute(
                """
                SELECT AVG(adj_off_rtg), AVG(adj_def_rtg)
                FROM mart_team_ratings
                WHERE season = ? AND model_version = ?
                """,
                [season, model_version],
            ).fetchone()
            lg_off = float(avg_row[0]) if avg_row and avg_row[0] is not None else 114.0
            lg_def = float(avg_row[1]) if avg_row and avg_row[1] is not None else 114.0

            return TeamRatingsResponse(
                season=season,
                model_version=model_version,
                league_avg_off=round(lg_off, 2),
                league_avg_def=round(lg_def, 2),
                teams=[
                    TeamRatingOut(
                        rank=int(r[0]),
                        season=str(r[1]),
                        model_version=str(r[2]),
                        team_id=int(r[3]),
                        abbr=str(r[4]),
                        name=str(r[5]),
                        conference=str(r[6]),
                        division=str(r[7]),
                        primary_color=str(r[8]),
                        secondary_color=str(r[9]),
                        gp=int(r[10]),
                        wins=int(r[11]),
                        losses=int(r[12]),
                        win_pct=round(int(r[11]) / max(1, int(r[10])), 3),
                        off_rtg=float(r[13]),
                        def_rtg=float(r[14]),
                        net_rtg=float(r[15]),
                        adj_off_rtg=float(r[16]),
                        adj_def_rtg=float(r[17]),
                        adj_net_rtg=float(r[18]),
                        sos=float(r[19]),
                        pace=float(r[20]),
                        power_rating=float(r[21]),
                        proj_wins=float(r[22]),
                        proj_losses=float(r[23]),
                        playoff_prob=float(r[24]),
                    )
                    for r in rows
                ],
            )
        finally:
            conn.close()

    @app.get("/api/games", response_model=GamesResponse)
    def get_games(
        season: str = Query(default=settings.current_season),
        model_version: str = Query(default=settings.default_model_version),
        status: Literal["all", "scheduled", "final"] = Query(default="all"),
        team: str | None = Query(default=None),
        limit: int = Query(default=60, ge=1, le=200),
    ) -> GamesResponse:
        where = ["g.season = ?"]
        params: list = [season]

        if status != "all":
            where.append("g.status = ?")
            params.append(status)
        if team:
            where.append("(ht.abbr = ? OR awt.abbr = ?)")
            params.extend([team.upper(), team.upper()])

        where_sql = " AND ".join(where)
        if status == "scheduled":
            order_sql = "g.game_date ASC, g.game_id ASC"
        elif status == "final":
            order_sql = "g.game_date DESC, g.game_id DESC"
        else:
            order_sql = (
                "ABS(DATE_DIFF('day', g.game_date, CURRENT_DATE)) ASC, "
                "CASE WHEN g.status = 'scheduled' THEN 0 ELSE 1 END, "
                "g.game_date DESC, g.game_id ASC"
            )

        conn = _conn()
        try:
            total_count = int(
                conn.execute(
                    f"""
                    SELECT COUNT(*)
                    FROM fact_games g
                    JOIN dim_teams ht ON ht.team_id = g.home_team_id
                    JOIN dim_teams awt ON awt.team_id = g.away_team_id
                    WHERE {where_sql}
                    """,
                    params,
                ).fetchone()[0]
            )

            rows = conn.execute(
                f"""
                SELECT
                    g.game_id, g.season, CAST(g.game_date AS VARCHAR), g.status,
                    g.home_team_id, ht.abbr, ht.name, ht.primary_color, g.home_score,
                    COALESCE(p.home_power, 0.0), COALESCE(g.home_b2b, FALSE), COALESCE(g.home_rest_days, 1),
                    g.away_team_id, awt.abbr, awt.name, awt.primary_color, g.away_score,
                    COALESCE(p.away_power, 0.0), COALESCE(g.away_b2b, FALSE), COALESCE(g.away_rest_days, 1),
                    COALESCE(p.home_win_prob, 0.5), COALESCE(p.away_win_prob, 0.5),
                    COALESCE(p.pred_home_margin, 0.0), COALESCE(p.pred_total, 224.0),
                    EXISTS(SELECT 1 FROM fact_pbp pbp WHERE pbp.game_id = g.game_id) AS has_pbp
                FROM fact_games g
                JOIN dim_teams ht ON ht.team_id = g.home_team_id
                JOIN dim_teams awt ON awt.team_id = g.away_team_id
                LEFT JOIN mart_game_predictions p
                    ON p.game_id = g.game_id AND p.model_version = ?
                WHERE {where_sql}
                ORDER BY {order_sql}
                LIMIT ?
                """,
                [model_version, *params, limit],
            ).fetchall()

            games = [_row_to_game(r) for r in rows]
            return GamesResponse(season=season, total_count=total_count, games=games)
        finally:
            conn.close()

    @app.get("/api/games/{game_id}", response_model=GameDetailResponse)
    def get_game_detail(
        game_id: str,
        model_version: str = Query(default=settings.default_model_version),
    ) -> GameDetailResponse:
        conn = _conn()
        try:
            row = conn.execute(
                """
                SELECT
                    g.game_id, g.season, CAST(g.game_date AS VARCHAR), g.status,
                    g.home_team_id, ht.abbr, ht.name, ht.primary_color, g.home_score,
                    COALESCE(p.home_power, 0.0), COALESCE(g.home_b2b, FALSE), COALESCE(g.home_rest_days, 1),
                    g.away_team_id, awt.abbr, awt.name, awt.primary_color, g.away_score,
                    COALESCE(p.away_power, 0.0), COALESCE(g.away_b2b, FALSE), COALESCE(g.away_rest_days, 1),
                    COALESCE(p.home_win_prob, 0.5), COALESCE(p.away_win_prob, 0.5),
                    COALESCE(p.pred_home_margin, 0.0), COALESCE(p.pred_total, 224.0),
                    EXISTS(SELECT 1 FROM fact_pbp pbp WHERE pbp.game_id = g.game_id) AS has_pbp
                FROM fact_games g
                JOIN dim_teams ht ON ht.team_id = g.home_team_id
                JOIN dim_teams awt ON awt.team_id = g.away_team_id
                LEFT JOIN mart_game_predictions p
                    ON p.game_id = g.game_id AND p.model_version = ?
                WHERE g.game_id = ?
                """,
                [model_version, game_id],
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail=f"Game {game_id} not found")

            pbp_rows = conn.execute(
                """
                SELECT
                    e.event_num, e.period, e.clock, e.seconds_elapsed,
                    e.event_type, e.team_id, t.abbr, e.player_id,
                    e.description, e.home_score, e.away_score,
                    COALESCE(e.home_win_prob, 0.5)
                FROM fact_pbp e
                LEFT JOIN dim_teams t ON t.team_id = e.team_id
                WHERE e.game_id = ?
                ORDER BY e.event_num ASC
                """,
                [game_id],
            ).fetchall()

            return GameDetailResponse(
                game=_row_to_game(row),
                pbp=[
                    PbpEventOut(
                        event_num=int(r[0]),
                        period=int(r[1]),
                        clock=str(r[2]),
                        seconds_elapsed=float(r[3]),
                        event_type=str(r[4]),
                        team_id=int(r[5]) if r[5] is not None else None,
                        team_abbr=str(r[6]) if r[6] is not None else None,
                        player_id=int(r[7]) if r[7] is not None else None,
                        description=str(r[8]),
                        home_score=int(r[9]),
                        away_score=int(r[10]),
                        home_win_prob=float(r[11]),
                    )
                    for r in pbp_rows
                ],
            )
        finally:
            conn.close()

    @app.get("/api/lineups", response_model=LineupsResponse)
    def get_lineups(
        season: str = Query(default=settings.current_season),
        group_size: int = Query(default=5, ge=2, le=5),
        team: str | None = Query(default=None),
        min_poss: float = Query(default=50.0, ge=0.0),
        search: str | None = Query(default=None),
        sort_by: str = Query(default="net_rating"),
        sort_dir: Literal["asc", "desc"] = Query(default="desc"),
        limit: int = Query(default=100, ge=1, le=350),
    ) -> LineupsResponse:
        if group_size not in (2, 3, 5):
            raise HTTPException(status_code=422, detail="group_size must be 2, 3, or 5")
        sort_col = ALLOWED_LINEUP_SORTS.get(sort_by, "l.net_rating")
        direction = "ASC" if sort_dir == "asc" else "DESC"

        where = ["l.season = ?", "l.group_size = ?", "l.possessions >= ?"]
        params: list = [season, group_size, min_poss]
        if team:
            where.append("t.abbr = ?")
            params.append(team.upper())
        if search:
            where.append("LOWER(l.player_names) LIKE ?")
            params.append(f"%{search.strip().lower()}%")

        where_sql = " AND ".join(where)
        conn = _conn()
        try:
            total_count = int(
                conn.execute(
                    f"""
                    SELECT COUNT(*)
                    FROM fact_lineups l
                    JOIN dim_teams t ON t.team_id = l.team_id
                    WHERE {where_sql}
                    """,
                    params,
                ).fetchone()[0]
            )

            rows = conn.execute(
                f"""
                SELECT
                    l.season, l.group_size, l.lineup_id, l.team_id,
                    t.abbr, t.primary_color,
                    l.player_ids, l.player_names, l.gp, l.minutes, l.possessions,
                    l.off_rating, l.def_rating, l.net_rating,
                    l.efg_pct, l.ts_pct, l.tov_pct, l.oreb_pct, l.pace, l.plus_minus
                FROM fact_lineups l
                JOIN dim_teams t ON t.team_id = l.team_id
                WHERE {where_sql}
                ORDER BY {sort_col} {direction}, l.possessions DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()

            lineups = [
                LineupOut(
                    season=str(r[0]),
                    group_size=int(r[1]),
                    lineup_id=str(r[2]),
                    team_id=int(r[3]),
                    team_abbr=str(r[4]),
                    team_color=str(r[5]),
                    player_ids=[int(x) for x in str(r[6]).split(",") if x.isdigit()],
                    player_names=str(r[7]),
                    gp=int(r[8]),
                    minutes=float(r[9]),
                    possessions=float(r[10]),
                    off_rating=float(r[11]),
                    def_rating=float(r[12]),
                    net_rating=float(r[13]),
                    efg_pct=float(r[14]) if r[14] is not None else None,
                    ts_pct=float(r[15]) if r[15] is not None else None,
                    tov_pct=float(r[16]) if r[16] is not None else None,
                    oreb_pct=float(r[17]) if r[17] is not None else None,
                    pace=float(r[18]) if r[18] is not None else None,
                    plus_minus=float(r[19]) if r[19] is not None else None,
                )
                for r in rows
            ]
            return LineupsResponse(
                season=season,
                group_size=group_size,
                total_count=total_count,
                lineups=lineups,
            )
        finally:
            conn.close()

    @app.get("/api/shots", response_model=ShotChartResponse)
    def get_shots(
        season: str = Query(default=settings.current_season),
        player_id: int | None = Query(default=None),
        team: str | None = Query(default=None),
        period: int | None = Query(default=None, ge=1, le=6),
        limit: int = Query(default=1500, ge=50, le=5000),
    ) -> ShotChartResponse:
        where = ["s.season = ?"]
        params: list = [season]
        if player_id is not None:
            where.append("s.player_id = ?")
            params.append(player_id)
        if team:
            where.append("t.abbr = ?")
            params.append(team.upper())
        if period is not None:
            where.append("s.period = ?")
            params.append(period)

        where_sql = " AND ".join(where)
        conn = _conn()
        try:
            # League baseline FG% per zone for this season
            lg_zone_rows = conn.execute(
                """
                SELECT shot_zone_basic, AVG(CASE WHEN shot_made THEN 1.0 ELSE 0.0 END)
                FROM fact_shots
                WHERE season = ?
                GROUP BY shot_zone_basic
                """,
                [season],
            ).fetchall()
            lg_zone_fg = {str(r[0]): float(r[1]) for r in lg_zone_rows}

            summary_row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS fga,
                    COALESCE(SUM(CASE WHEN s.shot_made THEN 1 ELSE 0 END), 0) AS fgm,
                    COALESCE(SUM(CASE WHEN s.shot_made AND s.shot_value = 3 THEN 1 ELSE 0 END), 0) AS fg3m,
                    COALESCE(SUM(CASE WHEN s.shot_made THEN s.shot_value ELSE 0 END), 0) AS pts
                FROM fact_shots s
                JOIN dim_teams t ON t.team_id = s.team_id
                WHERE {where_sql}
                """,
                params,
            ).fetchone()

            total_fga = int(summary_row[0])
            total_fgm = int(summary_row[1])
            total_fg3m = int(summary_row[2])
            total_pts = int(summary_row[3])
            fg_pct = total_fgm / total_fga if total_fga > 0 else 0.0
            efg_pct = (total_fgm + 0.5 * total_fg3m) / total_fga if total_fga > 0 else 0.0
            pps = total_pts / total_fga if total_fga > 0 else 0.0

            zone_rows = conn.execute(
                f"""
                SELECT
                    s.shot_zone_basic,
                    COUNT(*) AS fga,
                    SUM(CASE WHEN s.shot_made THEN 1 ELSE 0 END) AS fgm,
                    SUM(CASE WHEN s.shot_made THEN s.shot_value ELSE 0 END) AS pts
                FROM fact_shots s
                JOIN dim_teams t ON t.team_id = s.team_id
                WHERE {where_sql}
                GROUP BY s.shot_zone_basic
                ORDER BY fga DESC
                """,
                params,
            ).fetchall()

            zones = []
            for z_name, z_fga, z_fgm, z_pts in zone_rows:
                z_fga_i = int(z_fga)
                z_fgm_i = int(z_fgm)
                z_fg = z_fgm_i / max(1, z_fga_i)
                lg_fg = lg_zone_fg.get(str(z_name), z_fg)
                zones.append(
                    ShotZoneSummaryOut(
                        zone=str(z_name),
                        fga=z_fga_i,
                        fgm=z_fgm_i,
                        fg_pct=round(z_fg, 4),
                        league_fg_pct=round(lg_fg, 4),
                        diff_vs_league=round(z_fg - lg_fg, 4),
                        pps=round(float(z_pts) / max(1, z_fga_i), 3),
                        freq=round(z_fga_i / max(1, total_fga), 4),
                    )
                )

            shot_rows = conn.execute(
                f"""
                SELECT
                    s.shot_id, s.player_id, s.player_name, t.abbr,
                    s.period, s.shot_zone_basic, s.shot_zone_area,
                    s.shot_distance, s.loc_x, s.loc_y,
                    s.shot_made, s.shot_value, s.action_type
                FROM fact_shots s
                JOIN dim_teams t ON t.team_id = s.team_id
                WHERE {where_sql}
                ORDER BY s.game_date DESC, s.shot_id
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()

            shots = [
                ShotPointOut(
                    shot_id=str(r[0]),
                    player_id=int(r[1]),
                    player_name=str(r[2]),
                    team_abbr=str(r[3]),
                    period=int(r[4]),
                    shot_zone_basic=str(r[5]),
                    shot_zone_area=str(r[6]),
                    shot_distance=float(r[7]),
                    loc_x=float(r[8]),
                    loc_y=float(r[9]),
                    shot_made=bool(r[10]),
                    shot_value=int(r[11]),
                    action_type=str(r[12]) if r[12] else None,
                )
                for r in shot_rows
            ]

            return ShotChartResponse(
                season=season,
                total_fga=total_fga,
                total_fgm=total_fgm,
                fg_pct=round(fg_pct, 4),
                efg_pct=round(efg_pct, 4),
                pps=round(pps, 3),
                zones=zones,
                shots=shots,
            )
        finally:
            conn.close()

    return app


def _row_to_game(r: tuple) -> GamePredictionOut:
    return GamePredictionOut(
        game_id=str(r[0]),
        season=str(r[1]),
        game_date=str(r[2]),
        status=str(r[3]),
        home_team_id=int(r[4]),
        home_abbr=str(r[5]),
        home_name=str(r[6]),
        home_color=str(r[7]),
        home_score=int(r[8]) if r[8] is not None else None,
        home_power=float(r[9]),
        home_b2b=bool(r[10]),
        home_rest_days=int(r[11]),
        away_team_id=int(r[12]),
        away_abbr=str(r[13]),
        away_name=str(r[14]),
        away_color=str(r[15]),
        away_score=int(r[16]) if r[16] is not None else None,
        away_power=float(r[17]),
        away_b2b=bool(r[18]),
        away_rest_days=int(r[19]),
        home_win_prob=float(r[20]),
        away_win_prob=float(r[21]),
        pred_home_margin=float(r[22]),
        pred_total=float(r[23]),
        has_pbp=bool(r[24]),
    )


app = create_app()
