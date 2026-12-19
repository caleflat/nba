"""FastAPI application for FiveOnFive — NBA Live Scores, Standings, Stats, Box Scores & Shot Charts."""

from __future__ import annotations

import asyncio
import math
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import duckdb
from fastapi import FastAPI, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from nba_core.api.live_nba import (
    _fetch_espn_scoreboard,
    _fold_accents,
    _norm_name,
    fetch_game_boxscore,
    fetch_live_injuries,
    fetch_live_scoreboard,
)
from nba_core.api.mock_live import get_mock_engine, mock_live_enabled
from nba_core.api.s3_sync import ensure_s3_db_synced
from nba_core.api.schemas import (
    GameBoxScoreOut,
    GameDetailResponse,
    GamePredictionOut,
    GamesResponse,
    InjuriesResponse,
    InjuryEntryOut,
    LeaderCategoryOut,
    LeaderEntryOut,
    LeadersResponse,
    LineupOut,
    LineupsResponse,
    MetaResponse,
    PbpEventOut,
    PlayerMetricRankOut,
    PlayerPercentilesOut,
    PlayerProfileResponse,
    PlayerSeasonSplitOut,
    PlayerStatOut,
    PlayerStatsResponse,
    ScoreboardGameOut,
    ScoreboardLeaderOut,
    ScoreboardResponse,
    SearchPlayerResult,
    SearchResponse,
    SearchTeamResult,
    ShotChartResponse,
    ShotPointOut,
    ShotZoneSummaryOut,
    StandingRowOut,
    StandingsResponse,
    TeamDetailResponse,
    TeamMetaOut,
    VisitIn,
)
from nba_core.api.visits import record_visit
from nba_core.config import settings
from nba_core.db import get_connection

ALLOWED_PLAYER_SORTS = {
    "ppg": "s.pts / GREATEST(s.gp, 1)",
    "rpg": "s.reb / GREATEST(s.gp, 1)",
    "dreb_pg": "s.dreb / GREATEST(s.gp, 1)",
    "apg": "s.ast / GREATEST(s.gp, 1)",
    "spg": "s.stl / GREATEST(s.gp, 1)",
    "bpg": "s.blk / GREATEST(s.gp, 1)",
    "stocks_pg": "(s.stl + s.blk) / GREATEST(s.gp, 1)",
    "pf_pg": "s.pf / GREATEST(s.gp, 1)",
    "tov_pg": "s.tov / GREATEST(s.gp, 1)",
    "mpg": "s.minutes / GREATEST(s.gp, 1)",
    "minutes": "s.minutes",
    "gp": "s.gp",
    "age": "COALESCE(s.age, p.age)",
    "fgm_pg": "s.fgm / GREATEST(s.gp, 1)",
    "fga_pg": "s.fga / GREATEST(s.gp, 1)",
    "fg_pct": "CASE WHEN s.fga > 0 THEN s.fgm / s.fga ELSE 0.0 END",
    "fg3m_pg": "s.fg3m / GREATEST(s.gp, 1)",
    "fg3a_pg": "s.fg3a / GREATEST(s.gp, 1)",
    "fg3_pct": "CASE WHEN s.fg3a > 0 THEN s.fg3m / s.fg3a ELSE 0.0 END",
    "ft_pct": "CASE WHEN s.fta > 0 THEN s.ftm / s.fta ELSE 0.0 END",
    "ts_pct": "COALESCE(s.ts_pct, 0.0)",
    "efg_pct": "COALESCE(s.efg_pct, 0.0)",
    "usg_pct": "COALESCE(s.usg_pct, 0.0)",
    "ast_pct": "s.ast_pct",
    "reb_pct": "s.reb_pct",
    "plus_minus_pg": "s.plus_minus / GREATEST(s.gp, 1)",
    "off_rating": "s.off_rating",
    "def_rating": "s.def_rating",
    "net_rating": "s.net_rating",
    "def_on_off": "di.def_on_off",
    "pts_total": "s.pts",
    "reb_total": "s.reb",
    "ast_total": "s.ast",
    "fg3m_total": "s.fg3m",
}

# Box-count sort keys that scale with per_mode (per_game / totals / per_36)
_SCALED_SORT_TOTAL_EXPR: dict[str, str] = {
    "ppg": "s.pts",
    "rpg": "s.reb",
    "dreb_pg": "s.dreb",
    "apg": "s.ast",
    "spg": "s.stl",
    "bpg": "s.blk",
    "stocks_pg": "(s.stl + s.blk)",
    "pf_pg": "s.pf",
    "tov_pg": "s.tov",
    "fgm_pg": "s.fgm",
    "fga_pg": "s.fga",
    "fg3m_pg": "s.fg3m",
    "fg3a_pg": "s.fg3a",
}


def _resolve_player_sort(sort_by: str, per_mode: str) -> str:
    """Resolve SQL sort expression matching the displayed values for the active per_mode."""
    if sort_by == "mpg" and per_mode == "totals":
        return "s.minutes"
    tot_expr = _SCALED_SORT_TOTAL_EXPR.get(sort_by)
    if tot_expr:
        if per_mode == "totals":
            return tot_expr
        if per_mode == "per_36":
            return f"({tot_expr} * 36.0) / GREATEST(s.minutes, 1.0)"
    return ALLOWED_PLAYER_SORTS.get(sort_by, ALLOWED_PLAYER_SORTS["ppg"])


# Whitelisted custom filter definitions: key -> (SQL expression, is_percentage_0_to_1)
ALLOWED_CUSTOM_FILTERS: dict[str, tuple[str, bool]] = {
    "ppg": ("s.pts / GREATEST(s.gp, 1)", False),
    "rpg": ("s.reb / GREATEST(s.gp, 1)", False),
    "dreb_pg": ("s.dreb / GREATEST(s.gp, 1)", False),
    "apg": ("s.ast / GREATEST(s.gp, 1)", False),
    "spg": ("s.stl / GREATEST(s.gp, 1)", False),
    "bpg": ("s.blk / GREATEST(s.gp, 1)", False),
    "stocks_pg": ("(s.stl + s.blk) / GREATEST(s.gp, 1)", False),
    "pf_pg": ("s.pf / GREATEST(s.gp, 1)", False),
    "tov_pg": ("s.tov / GREATEST(s.gp, 1)", False),
    "mpg": ("s.minutes / GREATEST(s.gp, 1)", False),
    "gp": ("s.gp", False),
    "age": ("COALESCE(s.age, p.age)", False),
    "fg_pct": ("CASE WHEN s.fga > 0 THEN s.fgm / s.fga ELSE 0.0 END", True),
    "fg3m_pg": ("s.fg3m / GREATEST(s.gp, 1)", False),
    "fg3_pct": ("CASE WHEN s.fg3a > 0 THEN s.fg3m / s.fg3a ELSE 0.0 END", True),
    "ft_pct": ("CASE WHEN s.fta > 0 THEN s.ftm / s.fta ELSE 0.0 END", True),
    "ts_pct": ("COALESCE(s.ts_pct, 0.0)", True),
    "efg_pct": ("COALESCE(s.efg_pct, 0.0)", True),
    "usg_pct": ("COALESCE(s.usg_pct, 0.0)", True),
    "ast_pct": ("s.ast_pct", True),
    "reb_pct": ("s.reb_pct", True),
    "plus_minus_pg": ("s.plus_minus / GREATEST(s.gp, 1)", False),
    "off_rating": ("s.off_rating", False),
    "def_rating": ("s.def_rating", False),
    "net_rating": ("s.net_rating", False),
    "def_on_off": ("di.def_on_off", False),
}

_CUSTOM_FILTER_OPS = {"gte": ">=", "lte": "<=", "gt": ">", "lt": "<", "eq": "="}

_DEF_ON_OFF_CTE = """
WITH team_stint_totals AS (
    SELECT team_id, SUM(opp_pts) AS tot_opp_pts, SUM(poss) AS tot_poss
    FROM (
        SELECT home_team_id AS team_id, away_pts AS opp_pts, possessions AS poss
        FROM fact_lineup_stints WHERE season = ?
        UNION ALL
        SELECT away_team_id AS team_id, home_pts AS opp_pts, possessions AS poss
        FROM fact_lineup_stints WHERE season = ?
    )
    GROUP BY team_id
),
player_stint_on AS (
    SELECT CAST(pid AS BIGINT) AS player_id, team_id, SUM(opp_pts) AS on_opp_pts, SUM(poss) AS on_poss
    FROM (
        SELECT unnest(string_split(home_player_ids, ',')) AS pid,
               home_team_id AS team_id, away_pts AS opp_pts, possessions AS poss
        FROM fact_lineup_stints
        WHERE season = ? AND home_player_ids IS NOT NULL AND home_player_ids != ''
        UNION ALL
        SELECT unnest(string_split(away_player_ids, ',')) AS pid,
               away_team_id AS team_id, home_pts AS opp_pts, possessions AS poss
        FROM fact_lineup_stints
        WHERE season = ? AND away_player_ids IS NOT NULL AND away_player_ids != ''
    )
    WHERE pid != ''
    GROUP BY 1, 2
),
def_impact AS (
    SELECT
        po.player_id,
        CASE
            WHEN po.on_poss >= 50 AND (tt.tot_poss - po.on_poss) >= 50
            THEN ROUND(
                (100.0 * po.on_opp_pts / po.on_poss)
                - (100.0 * (tt.tot_opp_pts - po.on_opp_pts) / (tt.tot_poss - po.on_poss)),
                1
            )
            ELSE NULL
        END AS def_on_off
    FROM player_stint_on po
    JOIN team_stint_totals tt ON tt.team_id = po.team_id
    QUALIFY ROW_NUMBER() OVER (PARTITION BY po.player_id ORDER BY po.on_poss DESC) = 1
)
"""


def _parse_custom_filters(raw: str | None) -> list[tuple[str, float]]:
    """Parse whitelisted `metric:op:value` comma-separated custom filter SQL predicates."""
    if not raw:
        return []
    parsed: list[tuple[str, float]] = []
    for chunk in raw.split(",")[:12]:
        parts = [p.strip() for p in chunk.split(":")]
        if len(parts) != 3:
            continue
        metric, op_key, val_str = parts
        spec = ALLOWED_CUSTOM_FILTERS.get(metric)
        sql_op = _CUSTOM_FILTER_OPS.get(op_key)
        if not spec or not sql_op:
            continue
        try:
            val = float(val_str)
        except ValueError:
            continue
        if not math.isfinite(val):
            continue
        expr, is_pct = spec
        if is_pct and abs(val) > 1.0:
            val = val / 100.0
        if op_key == "eq":
            if metric == "age" and val == int(val):
                parsed.append((f"FLOOR({expr}) = ?", float(int(val))))
            elif metric == "gp":
                parsed.append((f"({expr}) = ?", val))
            elif is_pct:
                parsed.append((f"ROUND(({expr}), 3) = ROUND(?, 3)", val))
            else:
                parsed.append((f"ROUND(({expr}), 1) = ROUND(?, 1)", val))
        else:
            parsed.append((f"({expr}) {sql_op} ?", val))
    return parsed

ALLOWED_LINEUP_SORTS = {
    "net_rating": "l.net_rating",
    "off_rating": "l.off_rating",
    "def_rating": "l.def_rating",
    "possessions": "l.possessions",
    "minutes": "l.minutes",
    "efg_pct": "l.efg_pct",
    "plus_minus": "l.plus_minus",
}


def _compute_standings(conn: duckdb.DuckDBPyConnection, season: str) -> StandingsResponse:
    """Compute official NBA East/West standings (W-L, PCT, GB, Home/Away, Conf, L10, Streak, Ratings)."""
    team_rows = conn.execute(
        """
        SELECT
            t.team_id, t.abbr, t.name, t.city, t.nickname,
            t.conference, t.division, t.primary_color, t.secondary_color,
            COALESCE(ts.gp, 0), COALESCE(ts.wins, 0), COALESCE(ts.losses, 0),
            COALESCE(ts.pts_per_game, 0.0), COALESCE(ts.opp_pts_per_game, 0.0),
            COALESCE(ts.off_rating, 114.0), COALESCE(ts.def_rating, 114.0),
            COALESCE(ts.net_rating, 0.0), COALESCE(ts.pace, 99.0)
        FROM dim_teams t
        LEFT JOIN fact_team_season_stats ts
            ON ts.team_id = t.team_id AND ts.season = ?
        """,
        [season],
    ).fetchall()

    conf_by_id = {int(r[0]): str(r[5]) for r in team_rows}

    # Gather completed games for the season in chronological order for splits, L10, and streak
    game_rows = conn.execute(
        """
        SELECT game_date, game_id, home_team_id, away_team_id, home_score, away_score
        FROM fact_games
        WHERE season = ? AND status = 'final'
          AND home_score IS NOT NULL AND away_score IS NOT NULL
        ORDER BY game_date ASC, game_id ASC
        """,
        [season],
    ).fetchall()

    splits: dict[int, dict[str, list | int]] = defaultdict(
        lambda: {
            "hw": 0,
            "hl": 0,
            "aw": 0,
            "al": 0,
            "cw": 0,
            "cl": 0,
            "results": [],
        }
    )

    for _, _, h_tid, a_tid, h_sc, a_sc in game_rows:
        h_id = int(h_tid)
        a_id = int(a_tid)
        h_won = int(h_sc) > int(a_sc)
        same_conf = conf_by_id.get(h_id) == conf_by_id.get(a_id)

        if h_won:
            splits[h_id]["hw"] = int(splits[h_id]["hw"]) + 1
            splits[a_id]["al"] = int(splits[a_id]["al"]) + 1
            splits[h_id]["results"].append("W")
            splits[a_id]["results"].append("L")
            if same_conf:
                splits[h_id]["cw"] = int(splits[h_id]["cw"]) + 1
                splits[a_id]["cl"] = int(splits[a_id]["cl"]) + 1
        else:
            splits[h_id]["hl"] = int(splits[h_id]["hl"]) + 1
            splits[a_id]["aw"] = int(splits[a_id]["aw"]) + 1
            splits[h_id]["results"].append("L")
            splits[a_id]["results"].append("W")
            if same_conf:
                splits[h_id]["cl"] = int(splits[h_id]["cl"]) + 1
                splits[a_id]["cw"] = int(splits[a_id]["cw"]) + 1

    def _streak(results: list[str]) -> str:
        if not results:
            return "-"
        last = results[-1]
        cnt = 0
        for r in reversed(results):
            if r == last:
                cnt += 1
            else:
                break
        return f"{last}{cnt}"

    def _l10(results: list[str]) -> str:
        if not results:
            return "0-0"
        tail = results[-10:]
        w = sum(1 for r in tail if r == "W")
        return f"{w}-{len(tail) - w}"

    raw_rows: list[dict] = []
    offs: list[float] = []
    defs: list[float] = []
    for r in team_rows:
        tid = int(r[0])
        gp = int(r[9])
        wins = int(r[10])
        losses = int(r[11])
        win_pct = wins / max(1, wins + losses)
        ppg = float(r[12])
        oppg = float(r[13])
        off_rtg = float(r[14])
        def_rtg = float(r[15])
        net_rtg = float(r[16])
        pace = float(r[17])
        if gp > 0:
            offs.append(off_rtg)
            defs.append(def_rtg)
        sp = splits[tid]
        results = sp["results"]
        raw_rows.append(
            {
                "team_id": tid,
                "abbr": str(r[1]),
                "name": str(r[2]),
                "city": str(r[3]),
                "nickname": str(r[4]),
                "conference": str(r[5]),
                "division": str(r[6]),
                "primary_color": str(r[7]),
                "secondary_color": str(r[8]),
                "gp": gp,
                "wins": wins,
                "losses": losses,
                "win_pct": round(win_pct, 3),
                "home_record": f"{sp['hw']}-{sp['hl']}",
                "away_record": f"{sp['aw']}-{sp['al']}",
                "conf_record": f"{sp['cw']}-{sp['cl']}",
                "last_10": _l10(results),
                "streak": _streak(results),
                "ppg": round(ppg, 1),
                "oppg": round(oppg, 1),
                "diff": round(ppg - oppg, 1),
                "off_rtg": round(off_rtg, 1),
                "def_rtg": round(def_rtg, 1),
                "net_rtg": round(net_rtg, 1),
                "pace": round(pace, 1),
            }
        )

    def _rank_conf(conf_name: str) -> list[StandingRowOut]:
        items = [x for x in raw_rows if x["conference"].lower() == conf_name.lower()]
        items.sort(key=lambda x: (-x["win_pct"], -x["wins"], -x["diff"], x["abbr"]))
        if not items:
            return []
        lead_w = items[0]["wins"]
        lead_l = items[0]["losses"]
        out: list[StandingRowOut] = []
        for idx, item in enumerate(items, start=1):
            gb_val = ((lead_w - item["wins"]) + (item["losses"] - lead_l)) / 2.0
            if gb_val <= 0.0:
                gb_str = "-"
            elif gb_val == int(gb_val):
                gb_str = str(int(gb_val))
            else:
                gb_str = f"{gb_val:.1f}"
            out.append(StandingRowOut(seed=idx, gb=gb_str, **item))
        return out

    lg_off = round(sum(offs) / len(offs), 1) if offs else 114.0
    lg_def = round(sum(defs) / len(defs), 1) if defs else 114.0
    return StandingsResponse(
        season=season,
        league_avg_off=lg_off,
        league_avg_def=lg_def,
        east=_rank_conf("East"),
        west=_rank_conf("West"),
    )


def _row_to_player_stat(r: tuple, rank: int, per_mode: str = "per_game") -> PlayerStatOut:
    gp = max(1, int(r[9]))
    minutes = float(r[10])
    scale = (
        1.0 / gp
        if per_mode == "per_game"
        else (36.0 / max(1.0, minutes) if per_mode == "per_36" else 1.0)
    )
    pts = float(r[11])
    reb = float(r[12])
    oreb = float(r[13])
    dreb = float(r[14])
    ast = float(r[15])
    stl = float(r[16])
    blk = float(r[17])
    tov = float(r[18])
    pf = float(r[19])
    fgm = float(r[20])
    fga = float(r[21])
    fg3m = float(r[22])
    fg3a = float(r[23])
    ftm = float(r[24])
    fta = float(r[25])
    pm = float(r[26])
    ts = float(r[27]) if r[27] is not None else (pts / max(1.0, 2.0 * (fga + 0.44 * fta)))
    efg = float(r[28]) if r[28] is not None else ((fgm + 0.5 * fg3m) / max(1.0, fga))
    usg = float(r[29]) if r[29] is not None else 0.0
    off_rtg = round(float(r[31]), 1) if len(r) > 31 and r[31] is not None else None
    def_rtg = round(float(r[32]), 1) if len(r) > 32 and r[32] is not None else None
    net_rtg = round(float(r[33]), 1) if len(r) > 33 and r[33] is not None else None
    ast_pct = round(float(r[34]), 4) if len(r) > 34 and r[34] is not None else None
    reb_pct = round(float(r[35]), 4) if len(r) > 35 and r[35] is not None else None
    def_on_off = round(float(r[36]), 1) if len(r) > 36 and r[36] is not None else None

    return PlayerStatOut(
        rank=rank,
        season=str(r[0]),
        player_id=int(r[1]),
        full_name=str(r[2]),
        team_id=int(r[3]),
        team_abbr=str(r[4]),
        team_color=str(r[5]),
        position=str(r[6] or "G-F"),
        age=round(float(r[7]), 1) if r[7] is not None else None,
        height=str(r[8]) if r[8] else None,
        weight=int(r[30]) if r[30] is not None else None,
        gp=int(r[9]),
        minutes=round(minutes, 1),
        mpg=round(minutes / gp, 1),
        ppg=round(pts * scale, 1),
        rpg=round(reb * scale, 1),
        oreb_pg=round(oreb * scale, 1),
        dreb_pg=round(dreb * scale, 1),
        apg=round(ast * scale, 1),
        spg=round(stl * scale, 1),
        bpg=round(blk * scale, 1),
        tov_pg=round(tov * scale, 1),
        pf_pg=round(pf * scale, 1),
        fgm_pg=round(fgm * scale, 1),
        fga_pg=round(fga * scale, 1),
        fg_pct=round(fgm / fga, 4) if fga > 0 else 0.0,
        fg3m_pg=round(fg3m * scale, 1),
        fg3a_pg=round(fg3a * scale, 1),
        fg3_pct=round(fg3m / fg3a, 4) if fg3a > 0 else 0.0,
        ftm_pg=round(ftm * scale, 1),
        fta_pg=round(fta * scale, 1),
        ft_pct=round(ftm / fta, 4) if fta > 0 else 0.0,
        ts_pct=round(ts, 4),
        efg_pct=round(efg, 4),
        usg_pct=round(usg, 4),
        plus_minus_pg=round(pm / gp, 1),
        pts_total=int(round(pts)),
        reb_total=int(round(reb)),
        dreb_total=int(round(dreb)),
        ast_total=int(round(ast)),
        stl_total=int(round(stl)),
        blk_total=int(round(blk)),
        stocks_pg=round((stl + blk) * scale, 1),
        stocks_total=int(round(stl + blk)),
        pf_total=int(round(pf)),
        fg3m_total=int(round(fg3m)),
        off_rating=off_rtg,
        def_rating=def_rtg,
        net_rating=net_rtg,
        def_on_off=def_on_off,
        ast_pct=ast_pct,
        reb_pct=reb_pct,
    )


def _query_shots(
    conn: duckdb.DuckDBPyConnection,
    *,
    season: str,
    player_id: int | None = None,
    team: str | None = None,
    game_id: str | None = None,
    period: int | None = None,
    limit: int = 1500,
) -> ShotChartResponse:
    where = ["s.season = ?"]
    params: list = [season]
    if player_id is not None:
        where.append("s.player_id = ?")
        params.append(player_id)
    if team:
        where.append("t.abbr = ?")
        params.append(team.upper())
    if game_id:
        where.append("s.game_id = ?")
        params.append(game_id)
    if period is not None:
        where.append("s.period = ?")
        params.append(period)

    where_sql = " AND ".join(where)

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
        home_record=str(r[9]),
        home_b2b=bool(r[10]),
        home_rest_days=int(r[11]),
        away_team_id=int(r[12]),
        away_abbr=str(r[13]),
        away_name=str(r[14]),
        away_color=str(r[15]),
        away_score=int(r[16]) if r[16] is not None else None,
        away_record=str(r[17]),
        away_b2b=bool(r[18]),
        away_rest_days=int(r[19]),
        home_win_prob=float(r[20]),
        away_win_prob=float(r[21]),
        pred_home_margin=float(r[22]),
        pred_total=float(r[23]),
        has_pbp=bool(r[24]),
        has_shots=bool(r[25]),
    )


def _row_to_lineup(r: tuple) -> LineupOut:
    return LineupOut(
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


def create_app(db_path: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if db_path is None:
            ensure_s3_db_synced(settings.db_path)
        yield

    app = FastAPI(
        title="FiveOnFive NBA API",
        version="2.0.0",
        description="Live NBA scoreboard, official standings, player stats, box scores, and shot charts backed by DuckDB & NBA CDN.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _add_cache_headers(request: Request, call_next):
        response = await call_next(request)
        if request.method == "GET" and response.status_code == 200:
            path = request.url.path
            if path == "/api/scoreboard":
                response.headers.setdefault(
                    "Cache-Control", "public, max-age=15, s-maxage=20, stale-while-revalidate=30"
                )
            elif path.startswith("/api/games/") and path != "/api/games/":
                response.headers.setdefault(
                    "Cache-Control", "public, max-age=15, s-maxage=15, stale-while-revalidate=20"
                )
            elif path == "/api/games":
                response.headers.setdefault(
                    "Cache-Control", "public, max-age=20, s-maxage=20, stale-while-revalidate=30"
                )
            elif path.startswith("/api/") and path != "/api/health":
                response.headers.setdefault(
                    "Cache-Control", "public, max-age=120, s-maxage=300, stale-while-revalidate=600"
                )
        return response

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
            players = conn.execute("SELECT COUNT(*) FROM fact_player_season_stats").fetchone()[0]
            teams = conn.execute("SELECT COUNT(*) FROM fact_team_season_stats").fetchone()[0]
            games = conn.execute("SELECT COUNT(*) FROM fact_games").fetchone()[0]
            shots = conn.execute("SELECT COUNT(*) FROM fact_shots").fetchone()[0]
            lineups = conn.execute("SELECT COUNT(*) FROM fact_lineups").fetchone()[0]
        return {
            "status": "ok",
            "db_exists": True,
            "counts": {
                "player_seasons": players,
                "team_seasons": teams,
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
                    "SELECT DISTINCT season FROM fact_team_season_stats ORDER BY season DESC"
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

    @app.get("/api/scoreboard", response_model=ScoreboardResponse)
    def get_scoreboard() -> ScoreboardResponse:
        if mock_live_enabled():
            return ScoreboardResponse(**get_mock_engine().get_scoreboard())
        conn = _conn()
        try:
            team_meta = conn.execute(
                "SELECT team_id, abbr, primary_color FROM dim_teams"
            ).fetchall()
            team_colors = {int(r[0]): str(r[2]) for r in team_meta}
            team_id_by_abbr = {str(r[1]): int(r[0]) for r in team_meta}

            # Map recent/upcoming (date, home_abbr, away_abbr) -> NBA game_id so ESPN links resolve to DuckDB games
            recent_games_rows = conn.execute(
                """
                SELECT CAST(g.game_date AS VARCHAR), ht.abbr, awt.abbr, g.game_id
                FROM fact_games g
                JOIN dim_teams ht ON ht.team_id = g.home_team_id
                JOIN dim_teams awt ON awt.team_id = g.away_team_id
                WHERE g.season = (SELECT MAX(season) FROM fact_games)
                """
            ).fetchall()
            nba_game_lookup = {
                (str(r[0]), str(r[1]), str(r[2])): str(r[3]) for r in recent_games_rows
            }

            live = fetch_live_scoreboard(
                nba_game_lookup=nba_game_lookup,
                team_id_by_abbr=team_id_by_abbr,
            )
            if live and live["games"]:
                live_day = str(live.get("game_date") or "")
                games_out = []
                for g in live["games"]:
                    h_tid = g["home_team_id"] or team_id_by_abbr.get(g["home_abbr"], 0)
                    a_tid = g["away_team_id"] or team_id_by_abbr.get(g["away_abbr"], 0)
                    mapped_gid = (
                        nba_game_lookup.get((live_day, g["home_abbr"], g["away_abbr"]))
                        or g["game_id"]
                    )
                    games_out.append(
                        ScoreboardGameOut(
                            game_id=mapped_gid,
                            status=g["status"],
                            status_text=g["status_text"],
                            period=g["period"],
                            game_clock=g["game_clock"],
                            home_team_id=h_tid,
                            home_abbr=g["home_abbr"],
                            home_name=g["home_name"],
                            home_color=team_colors.get(h_tid, "#64748b"),
                            home_record=g["home_record"],
                            home_score=g["home_score"],
                            away_team_id=a_tid,
                            away_abbr=g["away_abbr"],
                            away_name=g["away_name"],
                            away_color=team_colors.get(a_tid, "#64748b"),
                            away_record=g["away_record"],
                            away_score=g["away_score"],
                            broadcast=g.get("broadcast"),
                            spread=g.get("spread"),
                            over_under=g.get("over_under"),
                            home_leader=ScoreboardLeaderOut(**g["home_leader"]) if g["home_leader"] else None,
                            away_leader=ScoreboardLeaderOut(**g["away_leader"]) if g["away_leader"] else None,
                        )
                    )
                return ScoreboardResponse(
                    game_date=live["game_date"],
                    source=str(live.get("source") or "live_cdn"),
                    games=games_out,
                )

            # Fallback to nearest active date in DuckDB so the ticker is always populated
            date_row = conn.execute(
                """
                SELECT CAST(game_date AS VARCHAR)
                FROM fact_games
                WHERE season = (SELECT MAX(season) FROM fact_games)
                ORDER BY ABS(DATE_DIFF('day', game_date, CURRENT_DATE)) ASC, game_date DESC
                LIMIT 1
                """
            ).fetchone()
            target_date = str(date_row[0]) if date_row else ""
            if not target_date:
                return ScoreboardResponse(game_date="", source="duckdb_fallback", games=[])

            rows = conn.execute(
                """
                SELECT
                    g.game_id, g.status,
                    g.home_team_id, ht.abbr, ht.name, ht.primary_color,
                    COALESCE(CAST(hts.wins AS VARCHAR) || '-' || CAST(hts.losses AS VARCHAR), '0-0'),
                    g.home_score,
                    g.away_team_id, awt.abbr, awt.name, awt.primary_color,
                    COALESCE(CAST(ats.wins AS VARCHAR) || '-' || CAST(ats.losses AS VARCHAR), '0-0'),
                    g.away_score
                FROM fact_games g
                JOIN dim_teams ht ON ht.team_id = g.home_team_id
                JOIN dim_teams awt ON awt.team_id = g.away_team_id
                LEFT JOIN fact_team_season_stats hts ON hts.team_id = g.home_team_id AND hts.season = g.season
                LEFT JOIN fact_team_season_stats ats ON ats.team_id = g.away_team_id AND ats.season = g.season
                WHERE CAST(g.game_date AS VARCHAR) = ?
                ORDER BY g.game_id ASC
                """,
                [target_date],
            ).fetchall()

            return ScoreboardResponse(
                game_date=target_date,
                source="duckdb_fallback",
                games=[
                    ScoreboardGameOut(
                        game_id=str(r[0]),
                        status=str(r[1]),
                        status_text="Final" if r[1] == "final" else target_date,
                        period=4 if r[1] == "final" else 0,
                        game_clock="",
                        home_team_id=int(r[2]),
                        home_abbr=str(r[3]),
                        home_name=str(r[4]),
                        home_color=str(r[5]),
                        home_record=str(r[6]),
                        home_score=int(r[7]) if r[7] is not None else None,
                        away_team_id=int(r[8]),
                        away_abbr=str(r[9]),
                        away_name=str(r[10]),
                        away_color=str(r[11]),
                        away_record=str(r[12]),
                        away_score=int(r[13]) if r[13] is not None else None,
                    )
                    for r in rows
                ],
            )
        finally:
            conn.close()

    @app.get("/api/standings", response_model=StandingsResponse)
    def get_standings(
        season: str = Query(default=settings.current_season),
    ) -> StandingsResponse:
        conn = _conn()
        try:
            return _compute_standings(conn, season)
        finally:
            conn.close()

    @app.get("/api/leaders", response_model=LeadersResponse)
    def get_leaders(
        season: str = Query(default=settings.current_season),
    ) -> LeadersResponse:
        conn = _conn()
        try:
            max_gp_row = conn.execute(
                "SELECT COALESCE(MAX(gp), 20) FROM fact_team_season_stats WHERE season = ?",
                [season],
            ).fetchone()
            max_team_gp = int(max_gp_row[0]) if max_gp_row else 20
            min_gp = max(3, int(round(max_team_gp * 0.55)))

            rows = conn.execute(
                """
                SELECT
                    s.player_id, p.full_name, t.abbr, t.primary_color,
                    COALESCE(s.position, p.position, 'G-F'),
                    s.gp, s.minutes, s.pts, s.reb, s.ast, s.stl, s.blk,
                    s.fgm, s.fga, s.fg3m, s.fg3a, s.ftm, s.fta,
                    COALESCE(s.ts_pct, 0.0)
                FROM fact_player_season_stats s
                JOIN dim_players p ON p.player_id = s.player_id
                JOIN dim_teams t ON t.team_id = s.team_id
                WHERE s.season = ? AND s.gp >= ?
                """,
                [season, min_gp],
            ).fetchall()

            # Fallback if min_gp is too strict for small sample
            if len(rows) < 5:
                min_gp = 1
                rows = conn.execute(
                    """
                    SELECT
                        s.player_id, p.full_name, t.abbr, t.primary_color,
                        COALESCE(s.position, p.position, 'G-F'),
                        s.gp, s.minutes, s.pts, s.reb, s.ast, s.stl, s.blk,
                        s.fgm, s.fga, s.fg3m, s.fg3a, s.ftm, s.fta,
                        COALESCE(s.ts_pct, 0.0)
                    FROM fact_player_season_stats s
                    JOIN dim_players p ON p.player_id = s.player_id
                    JOIN dim_teams t ON t.team_id = s.team_id
                    WHERE s.season = ? AND s.gp >= 1
                    """,
                    [season],
                ).fetchall()

            parsed = []
            for r in rows:
                gp = max(1, int(r[5]))
                fgm, fga = float(r[12]), float(r[13])
                fg3m, fg3a = float(r[14]), float(r[15])
                pts = float(r[7])
                parsed.append(
                    {
                        "player_id": int(r[0]),
                        "full_name": str(r[1]),
                        "team_abbr": str(r[2]),
                        "team_color": str(r[3]),
                        "position": str(r[4]),
                        "gp": gp,
                        "ppg": pts / gp,
                        "rpg": float(r[8]) / gp,
                        "apg": float(r[9]) / gp,
                        "spg": float(r[10]) / gp,
                        "bpg": float(r[11]) / gp,
                        "fg3m_pg": fg3m / gp,
                        "fga_pg": fga / gp,
                        "fg_pct": fgm / fga if fga > 0 else 0.0,
                        "fg3_pct": fg3m / fg3a if fg3a > 0 else 0.0,
                        "ts_pct": float(r[18]),
                    }
                )

            def _top(
                items: list[dict],
                key: str,
                fmt_fn,
                sec_fn,
            ) -> list[LeaderEntryOut]:
                ordered = sorted(items, key=lambda x: (-x[key], -x["gp"]))[:5]
                return [
                    LeaderEntryOut(
                        rank=i,
                        player_id=x["player_id"],
                        full_name=x["full_name"],
                        team_abbr=x["team_abbr"],
                        team_color=x["team_color"],
                        position=x["position"],
                        gp=x["gp"],
                        value=round(x[key], 4),
                        display_value=fmt_fn(x[key]),
                        secondary=sec_fn(x),
                    )
                    for i, x in enumerate(ordered, start=1)
                ]

            fg_qual = [x for x in parsed if x["fga_pg"] >= 4.0] or parsed
            ts_qual = [x for x in parsed if x["ppg"] >= 10.0] or parsed

            categories = [
                LeaderCategoryOut(
                    key="ppg",
                    label="Points Per Game",
                    short_label="PPG",
                    leaders=_top(
                        parsed,
                        "ppg",
                        lambda v: f"{v:.1f}",
                        lambda x: f"{x['fg_pct'] * 100:.1f}% FG",
                    ),
                ),
                LeaderCategoryOut(
                    key="rpg",
                    label="Rebounds Per Game",
                    short_label="RPG",
                    leaders=_top(
                        parsed,
                        "rpg",
                        lambda v: f"{v:.1f}",
                        lambda x: f"{x['ppg']:.1f} PPG",
                    ),
                ),
                LeaderCategoryOut(
                    key="apg",
                    label="Assists Per Game",
                    short_label="APG",
                    leaders=_top(
                        parsed,
                        "apg",
                        lambda v: f"{v:.1f}",
                        lambda x: f"{x['ppg']:.1f} PPG",
                    ),
                ),
                LeaderCategoryOut(
                    key="spg",
                    label="Steals Per Game",
                    short_label="SPG",
                    leaders=_top(
                        parsed,
                        "spg",
                        lambda v: f"{v:.1f}",
                        lambda x: f"{x['gp']} GP",
                    ),
                ),
                LeaderCategoryOut(
                    key="bpg",
                    label="Blocks Per Game",
                    short_label="BPG",
                    leaders=_top(
                        parsed,
                        "bpg",
                        lambda v: f"{v:.1f}",
                        lambda x: f"{x['rpg']:.1f} RPG",
                    ),
                ),
                LeaderCategoryOut(
                    key="fg3m_pg",
                    label="3-Pointers Made / G",
                    short_label="3PM",
                    leaders=_top(
                        parsed,
                        "fg3m_pg",
                        lambda v: f"{v:.1f}",
                        lambda x: f"{x['fg3_pct'] * 100:.1f}% 3P",
                    ),
                ),
                LeaderCategoryOut(
                    key="fg_pct",
                    label="Field Goal %",
                    short_label="FG%",
                    leaders=_top(
                        fg_qual,
                        "fg_pct",
                        lambda v: f"{v * 100:.1f}%",
                        lambda x: f"{x['ppg']:.1f} PPG",
                    ),
                ),
                LeaderCategoryOut(
                    key="ts_pct",
                    label="True Shooting %",
                    short_label="TS%",
                    leaders=_top(
                        ts_qual,
                        "ts_pct",
                        lambda v: f"{v * 100:.1f}%",
                        lambda x: f"{x['ppg']:.1f} PPG",
                    ),
                ),
            ]
            return LeadersResponse(season=season, min_gp=min_gp, categories=categories)
        finally:
            conn.close()

    @app.get("/api/players", response_model=PlayerStatsResponse)
    def get_players(
        season: str = Query(default=settings.current_season),
        per_mode: Literal["per_game", "totals", "per_36"] = Query(default="per_game"),
        team: str | None = Query(default=None, description="Team abbreviation, e.g. BOS"),
        conference: Literal["East", "West"] | None = Query(default=None),
        position: str | None = Query(default=None, description="Position filter: G, PG, SG, F, SF, PF, C"),
        min_gp: int = Query(default=1, ge=0),
        min_minutes: float = Query(default=0.0, ge=0.0),
        min_mpg: float | None = Query(default=None, ge=0.0, le=48.0),
        min_age: float | None = Query(default=None, ge=15.0, le=50.0),
        max_age: float | None = Query(default=None, ge=15.0, le=50.0),
        filters: str | None = Query(
            default=None,
            description="Comma-separated metric:op:value custom rules, e.g. ppg:gte:20,def_rating:lte:108",
        ),
        search: str | None = Query(default=None),
        sort_by: str = Query(default="ppg"),
        sort_dir: Literal["asc", "desc"] = Query(default="desc"),
        limit: int = Query(default=100, ge=1, le=600),
        offset: int = Query(default=0, ge=0),
    ) -> PlayerStatsResponse:
        sort_col = _resolve_player_sort(sort_by, per_mode)
        direction = "ASC" if sort_dir == "asc" else "DESC"

        where = ["s.season = ?", "s.gp >= ?", "s.minutes >= ?"]
        params: list = [season, min_gp, min_minutes]

        if team:
            where.append("t.abbr = ?")
            params.append(team.upper())
        if conference:
            where.append("LOWER(t.conference) = ?")
            params.append(conference.lower())
        if position and position.upper() != "ALL":
            pos_up = position.upper()
            if pos_up in ("PG", "SG", "SF", "PF"):
                where.append("UPPER(COALESCE(s.position, p.position, '')) = ?")
                params.append(pos_up)
            else:
                where.append("UPPER(COALESCE(s.position, p.position, '')) LIKE ?")
                params.append(f"%{pos_up}%")
        if min_mpg is not None:
            where.append("(s.minutes / GREATEST(s.gp, 1)) >= ?")
            params.append(min_mpg)
        if min_age is not None:
            where.append("COALESCE(s.age, p.age) >= ?")
            params.append(min_age)
        if max_age is not None:
            where.append("COALESCE(s.age, p.age) <= ?")
            params.append(max_age)
        if search:
            where.append("LOWER(strip_accents(p.full_name)) LIKE ?")
            params.append(f"%{_fold_accents(search.strip())}%")

        for clause_sql, val in _parse_custom_filters(filters):
            where.append(clause_sql)
            params.append(val)

        where_sql = " AND ".join(where)
        cte_params = [season, season, season, season]
        conn = _conn()
        try:
            rows = conn.execute(
                f"""
                {_DEF_ON_OFF_CTE}
                SELECT
                    s.season, s.player_id, p.full_name,
                    s.team_id, t.abbr, t.primary_color,
                    COALESCE(s.position, p.position), COALESCE(s.age, p.age), p.height,
                    s.gp, s.minutes,
                    s.pts, s.reb, s.oreb, s.dreb, s.ast, s.stl, s.blk, s.tov, s.pf,
                    s.fgm, s.fga, s.fg3m, s.fg3a, s.ftm, s.fta, s.plus_minus,
                    s.ts_pct, s.efg_pct, s.usg_pct, p.weight,
                    s.off_rating, s.def_rating, s.net_rating, s.ast_pct, s.reb_pct,
                    di.def_on_off,
                    COUNT(*) OVER() AS _total_count
                FROM fact_player_season_stats s
                JOIN dim_players p ON p.player_id = s.player_id
                JOIN dim_teams t ON t.team_id = s.team_id
                LEFT JOIN def_impact di ON di.player_id = s.player_id
                WHERE {where_sql}
                ORDER BY {sort_col} {direction} NULLS LAST, s.minutes DESC
                LIMIT ? OFFSET ?
                """,
                [*cte_params, *params, limit, offset],
            ).fetchall()

            if rows:
                total_count = int(rows[0][-1])
            elif offset > 0:
                total_count = int(
                    conn.execute(
                        f"""
                        {_DEF_ON_OFF_CTE}
                        SELECT COUNT(*)
                        FROM fact_player_season_stats s
                        JOIN dim_players p ON p.player_id = s.player_id
                        JOIN dim_teams t ON t.team_id = s.team_id
                        LEFT JOIN def_impact di ON di.player_id = s.player_id
                        WHERE {where_sql}
                        """,
                        [*cte_params, *params],
                    ).fetchone()[0]
                )
            else:
                total_count = 0

            players = [
                _row_to_player_stat(r[:-1], rank=offset + idx + 1, per_mode=per_mode)
                for idx, r in enumerate(rows)
            ]
            return PlayerStatsResponse(
                season=season,
                per_mode=per_mode,
                total_count=total_count,
                players=players,
            )
        finally:
            conn.close()

    @app.get("/api/players/{player_id}", response_model=PlayerProfileResponse)
    def get_player_profile(player_id: int) -> PlayerProfileResponse:
        conn = _conn()
        try:
            bio = conn.execute(
                """
                SELECT
                    p.player_id, p.full_name, p.team_id,
                    t.abbr, t.name, t.primary_color, t.secondary_color,
                    p.position, p.age, p.height, p.weight
                FROM dim_players p
                LEFT JOIN dim_teams t ON t.team_id = p.team_id
                WHERE p.player_id = ?
                """,
                [player_id],
            ).fetchone()
            if not bio:
                raise HTTPException(status_code=404, detail=f"Player {player_id} not found")

            season_rows = conn.execute(
                """
                SELECT
                    s.season, s.team_id, t.abbr, t.primary_color,
                    s.age, s.gp, s.minutes,
                    s.pts, s.reb, s.ast, s.stl, s.blk, s.tov,
                    s.fgm, s.fga, s.fg3m, s.fg3a, s.ftm, s.fta,
                    s.ts_pct, s.efg_pct, s.plus_minus,
                    s.dreb, s.pf, s.off_rating, s.def_rating, s.net_rating
                FROM fact_player_season_stats s
                JOIN dim_teams t ON t.team_id = s.team_id
                WHERE s.player_id = ?
                ORDER BY s.season DESC
                """,
                [player_id],
            ).fetchall()

            # Compute per-season Defensive On/Off from lineup stints for this player
            on_off_by_season: dict[str, float] = {}
            pid_needle = f"%,{player_id},%"
            stint_seasons = conn.execute(
                """
                WITH player_on AS (
                    SELECT season, team_id, SUM(opp_pts) AS on_opp_pts, SUM(poss) AS on_poss
                    FROM (
                        SELECT season, home_team_id AS team_id, away_pts AS opp_pts, possessions AS poss
                        FROM fact_lineup_stints
                        WHERE (',' || home_player_ids || ',') LIKE ?
                        UNION ALL
                        SELECT season, away_team_id AS team_id, home_pts AS opp_pts, possessions AS poss
                        FROM fact_lineup_stints
                        WHERE (',' || away_player_ids || ',') LIKE ?
                    )
                    GROUP BY season, team_id
                ),
                team_tot AS (
                    SELECT s.season, s.team_id, SUM(s.opp_pts) AS tot_opp_pts, SUM(s.poss) AS tot_poss
                    FROM (
                        SELECT season, home_team_id AS team_id, away_pts AS opp_pts, possessions AS poss
                        FROM fact_lineup_stints
                        UNION ALL
                        SELECT season, away_team_id AS team_id, home_pts AS opp_pts, possessions AS poss
                        FROM fact_lineup_stints
                    ) s
                    JOIN player_on po ON po.season = s.season AND po.team_id = s.team_id
                    GROUP BY s.season, s.team_id
                )
                SELECT
                    po.season,
                    ROUND(
                        (100.0 * po.on_opp_pts / po.on_poss)
                        - (100.0 * (tt.tot_opp_pts - po.on_opp_pts) / (tt.tot_poss - po.on_poss)),
                        1
                    ) AS def_on_off
                FROM player_on po
                JOIN team_tot tt ON tt.season = po.season AND tt.team_id = po.team_id
                WHERE po.on_poss >= 50 AND (tt.tot_poss - po.on_poss) >= 50
                QUALIFY ROW_NUMBER() OVER (PARTITION BY po.season ORDER BY po.on_poss DESC) = 1
                """,
                [pid_needle, pid_needle],
            ).fetchall()
            for s_key, val in stint_seasons:
                if val is not None:
                    on_off_by_season[str(s_key)] = round(float(val), 1)

            splits: list[PlayerSeasonSplitOut] = []
            tot_gp = 0
            tot_min = tot_pts = tot_reb = tot_dreb = tot_ast = tot_stl = tot_blk = tot_tov = tot_pf = 0.0
            tot_fgm = tot_fga = tot_fg3m = tot_fg3a = tot_ftm = tot_fta = tot_pm = 0.0
            ortg_w_sum = drtg_w_sum = on_off_w_sum = 0.0
            ortg_w_min = drtg_w_min = on_off_w_min = 0.0

            for r in season_rows:
                gp = max(1, int(r[5]))
                mins = float(r[6])
                pts, reb, ast = float(r[7]), float(r[8]), float(r[9])
                stl, blk, tov = float(r[10]), float(r[11]), float(r[12])
                fgm, fga = float(r[13]), float(r[14])
                fg3m, fg3a = float(r[15]), float(r[16])
                ftm, fta = float(r[17]), float(r[18])
                ts = float(r[19]) if r[19] is not None else (pts / max(1.0, 2.0 * (fga + 0.44 * fta)))
                efg = float(r[20]) if r[20] is not None else ((fgm + 0.5 * fg3m) / max(1.0, fga))
                pm = float(r[21])
                dreb = float(r[22]) if r[22] is not None else 0.0
                pf = float(r[23]) if r[23] is not None else 0.0
                off_rtg = round(float(r[24]), 1) if r[24] is not None else None
                def_rtg = round(float(r[25]), 1) if r[25] is not None else None
                net_rtg = round(float(r[26]), 1) if r[26] is not None else None
                s_str = str(r[0])
                def_on_off = on_off_by_season.get(s_str)

                tot_gp += int(r[5])
                tot_min += mins
                tot_pts += pts
                tot_reb += reb
                tot_dreb += dreb
                tot_ast += ast
                tot_stl += stl
                tot_blk += blk
                tot_tov += tov
                tot_pf += pf
                tot_fgm += fgm
                tot_fga += fga
                tot_fg3m += fg3m
                tot_fg3a += fg3a
                tot_ftm += ftm
                tot_fta += fta
                tot_pm += pm
                if off_rtg is not None and mins > 0:
                    ortg_w_sum += off_rtg * mins
                    ortg_w_min += mins
                if def_rtg is not None and mins > 0:
                    drtg_w_sum += def_rtg * mins
                    drtg_w_min += mins
                if def_on_off is not None and mins > 0:
                    on_off_w_sum += def_on_off * mins
                    on_off_w_min += mins

                splits.append(
                    PlayerSeasonSplitOut(
                        season=s_str,
                        team_id=int(r[1]),
                        team_abbr=str(r[2]),
                        team_color=str(r[3]),
                        age=round(float(r[4]), 1) if r[4] is not None else None,
                        gp=int(r[5]),
                        mpg=round(mins / gp, 1),
                        ppg=round(pts / gp, 1),
                        rpg=round(reb / gp, 1),
                        dreb_pg=round(dreb / gp, 1),
                        apg=round(ast / gp, 1),
                        spg=round(stl / gp, 1),
                        bpg=round(blk / gp, 1),
                        stocks_pg=round((stl + blk) / gp, 1),
                        pf_pg=round(pf / gp, 1),
                        tov_pg=round(tov / gp, 1),
                        fgm_pg=round(fgm / gp, 1),
                        fga_pg=round(fga / gp, 1),
                        fg_pct=round(fgm / fga, 4) if fga > 0 else 0.0,
                        fg3m_pg=round(fg3m / gp, 1),
                        fg3a_pg=round(fg3a / gp, 1),
                        fg3_pct=round(fg3m / fg3a, 4) if fg3a > 0 else 0.0,
                        ftm_pg=round(ftm / gp, 1),
                        fta_pg=round(fta / gp, 1),
                        ft_pct=round(ftm / fta, 4) if fta > 0 else 0.0,
                        ts_pct=round(ts, 4),
                        efg_pct=round(efg, 4),
                        plus_minus_pg=round(pm / gp, 1),
                        off_rating=off_rtg,
                        def_rating=def_rtg,
                        net_rating=net_rtg,
                        def_on_off=def_on_off,
                    )
                )

            career = None
            if tot_gp > 0:
                c_ortg = round(ortg_w_sum / ortg_w_min, 1) if ortg_w_min > 0 else None
                c_drtg = round(drtg_w_sum / drtg_w_min, 1) if drtg_w_min > 0 else None
                c_net = (
                    round(c_ortg - c_drtg, 1)
                    if c_ortg is not None and c_drtg is not None
                    else None
                )
                c_on_off = round(on_off_w_sum / on_off_w_min, 1) if on_off_w_min > 0 else None
                career = PlayerSeasonSplitOut(
                    season="Career (5 Yr)",
                    team_id=int(splits[0].team_id) if splits else int(bio[2] or 0),
                    team_abbr=splits[0].team_abbr if splits else str(bio[3] or "NBA"),
                    team_color=splits[0].team_color if splits else str(bio[5] or "#64748b"),
                    age=None,
                    gp=tot_gp,
                    mpg=round(tot_min / tot_gp, 1),
                    ppg=round(tot_pts / tot_gp, 1),
                    rpg=round(tot_reb / tot_gp, 1),
                    dreb_pg=round(tot_dreb / tot_gp, 1),
                    apg=round(tot_ast / tot_gp, 1),
                    spg=round(tot_stl / tot_gp, 1),
                    bpg=round(tot_blk / tot_gp, 1),
                    stocks_pg=round((tot_stl + tot_blk) / tot_gp, 1),
                    pf_pg=round(tot_pf / tot_gp, 1),
                    tov_pg=round(tot_tov / tot_gp, 1),
                    fgm_pg=round(tot_fgm / tot_gp, 1),
                    fga_pg=round(tot_fga / tot_gp, 1),
                    fg_pct=round(tot_fgm / tot_fga, 4) if tot_fga > 0 else 0.0,
                    fg3m_pg=round(tot_fg3m / tot_gp, 1),
                    fg3a_pg=round(tot_fg3a / tot_gp, 1),
                    fg3_pct=round(tot_fg3m / tot_fg3a, 4) if tot_fg3a > 0 else 0.0,
                    ftm_pg=round(tot_ftm / tot_gp, 1),
                    fta_pg=round(tot_fta / tot_gp, 1),
                    ft_pct=round(tot_ftm / tot_fta, 4) if tot_fta > 0 else 0.0,
                    ts_pct=round(tot_pts / max(1.0, 2.0 * (tot_fga + 0.44 * tot_fta)), 4),
                    efg_pct=round((tot_fgm + 0.5 * tot_fg3m) / max(1.0, tot_fga), 4),
                    plus_minus_pg=round(tot_pm / tot_gp, 1),
                    off_rating=c_ortg,
                    def_rating=c_drtg,
                    net_rating=c_net,
                    def_on_off=c_on_off,
                )

            latest_season = splits[0].season if splits else settings.current_season

            # Compute league percentiles & exact ranks for the player's latest season
            percentiles_out: PlayerPercentilesOut | None = None
            if splits:
                latest_split = splits[0]
                pool_rows = conn.execute(
                    f"""
                    {_DEF_ON_OFF_CTE}
                    SELECT
                        s.player_id,
                        s.gp,
                        s.minutes,
                        s.pts / GREATEST(s.gp, 1) AS ppg,
                        s.reb / GREATEST(s.gp, 1) AS rpg,
                        s.ast / GREATEST(s.gp, 1) AS apg,
                        COALESCE(s.ts_pct, s.pts / GREATEST(2.0 * (s.fga + 0.44 * s.fta), 1.0)) AS ts_pct,
                        s.def_rating,
                        di.def_on_off
                    FROM fact_player_season_stats s
                    LEFT JOIN def_impact di ON di.player_id = s.player_id
                    WHERE s.season = ? AND s.gp >= 1
                    """,
                    [latest_season, latest_season, latest_season, latest_season, latest_season],
                ).fetchall()

                min_gp_req, min_min_req = 10, 100
                qual_rows = [
                    r for r in pool_rows if int(r[1]) >= min_gp_req and float(r[2]) >= min_min_req
                ]
                if len(qual_rows) < 20:
                    min_gp_req, min_min_req = 1, 0
                    qual_rows = list(pool_rows)

                is_qualified = any(int(r[0]) == player_id for r in qual_rows)
                target_row = next((r for r in pool_rows if int(r[0]) == player_id), None)

                def _target_val(col_idx: int, fallback: float | None) -> float | None:
                    if target_row is not None and target_row[col_idx] is not None:
                        return float(target_row[col_idx])
                    return fallback

                def _rank_metric(
                    val: float | None, col_idx: int, *, lower_is_better: bool = False
                ) -> PlayerMetricRankOut | None:
                    if val is None:
                        return None
                    vals = [float(r[col_idx]) for r in qual_rows if r[col_idx] is not None]
                    if not vals:
                        return None
                    if not is_qualified:
                        vals = [*vals, float(val)]
                    n = len(vals)
                    if lower_is_better:
                        better = sum(1 for v in vals if v < val)
                        worse = sum(1 for v in vals if v > val)
                    else:
                        better = sum(1 for v in vals if v > val)
                        worse = sum(1 for v in vals if v < val)
                    pct = (
                        99
                        if n <= 1
                        else max(1, min(99, int(round(100.0 * worse / max(1, n - 1)))))
                    )
                    return PlayerMetricRankOut(percentile=pct, rank=better + 1, pool_size=n)

                percentiles_out = PlayerPercentilesOut(
                    season=latest_season,
                    qualified=is_qualified,
                    pool_size=len(qual_rows),
                    min_gp=min_gp_req,
                    min_minutes=min_min_req,
                    ppg=_rank_metric(_target_val(3, latest_split.ppg), 3),
                    rpg=_rank_metric(_target_val(4, latest_split.rpg), 4),
                    apg=_rank_metric(_target_val(5, latest_split.apg), 5),
                    ts_pct=_rank_metric(_target_val(6, latest_split.ts_pct), 6),
                    def_rating=_rank_metric(
                        _target_val(7, latest_split.def_rating), 7, lower_is_better=True
                    ),
                    def_on_off=_rank_metric(
                        _target_val(8, latest_split.def_on_off), 8, lower_is_better=True
                    ),
                )

            lineup_rows = conn.execute(
                """
                SELECT
                    l.season, l.group_size, l.lineup_id, l.team_id,
                    t.abbr, t.primary_color,
                    l.player_ids, l.player_names, l.gp, l.minutes, l.possessions,
                    l.off_rating, l.def_rating, l.net_rating,
                    l.efg_pct, l.ts_pct, l.tov_pct, l.oreb_pct, l.pace, l.plus_minus
                FROM fact_lineups l
                JOIN dim_teams t ON t.team_id = l.team_id
                WHERE l.season = ? AND l.group_size = 5
                  AND (',' || l.player_ids || ',') LIKE ?
                ORDER BY l.possessions DESC
                LIMIT 8
                """,
                [latest_season, f"%,{player_id},%"],
            ).fetchall()

            return PlayerProfileResponse(
                player_id=int(bio[0]),
                full_name=str(bio[1]),
                team_id=int(bio[2] or (splits[0].team_id if splits else 0)),
                team_abbr=str(bio[3] or (splits[0].team_abbr if splits else "NBA")),
                team_name=str(bio[4] or "NBA"),
                team_color=str(bio[5] or "#dc2626"),
                team_secondary_color=str(bio[6] or "#1e293b"),
                position=str(bio[7] or "G-F"),
                age=round(float(bio[8]), 1) if bio[8] is not None else (splits[0].age if splits else None),
                height=str(bio[9]) if bio[9] else None,
                weight=int(bio[10]) if bio[10] is not None else None,
                seasons=splits,
                career=career,
                percentiles=percentiles_out,
                top_lineups=[_row_to_lineup(r) for r in lineup_rows],
            )
        finally:
            conn.close()

    @app.get("/api/teams/{abbr}", response_model=TeamDetailResponse)
    def get_team_detail(
        abbr: str,
        season: str = Query(default=settings.current_season),
    ) -> TeamDetailResponse:
        conn = _conn()
        try:
            standings = _compute_standings(conn, season)
            target_abbr = abbr.upper()
            standing = next(
                (t for t in [*standings.east, *standings.west] if t.abbr == target_abbr),
                None,
            )
            if not standing:
                raise HTTPException(status_code=404, detail=f"Team {abbr} not found")

            roster_rows = conn.execute(
                f"""
                {_DEF_ON_OFF_CTE}
                SELECT
                    s.season, s.player_id, p.full_name,
                    s.team_id, t.abbr, t.primary_color,
                    COALESCE(s.position, p.position), COALESCE(s.age, p.age), p.height,
                    s.gp, s.minutes,
                    s.pts, s.reb, s.oreb, s.dreb, s.ast, s.stl, s.blk, s.tov, s.pf,
                    s.fgm, s.fga, s.fg3m, s.fg3a, s.ftm, s.fta, s.plus_minus,
                    s.ts_pct, s.efg_pct, s.usg_pct, p.weight,
                    s.off_rating, s.def_rating, s.net_rating, s.ast_pct, s.reb_pct,
                    di.def_on_off
                FROM fact_player_season_stats s
                JOIN dim_players p ON p.player_id = s.player_id
                JOIN dim_teams t ON t.team_id = s.team_id
                LEFT JOIN def_impact di ON di.player_id = s.player_id
                WHERE s.season = ? AND t.abbr = ?
                ORDER BY (s.pts / GREATEST(s.gp, 1)) DESC, s.minutes DESC
                """,
                [season, season, season, season, season, target_abbr],
            ).fetchall()
            roster = [_row_to_player_stat(r, rank=i + 1) for i, r in enumerate(roster_rows)]

            game_select = """
                SELECT
                    g.game_id, g.season, CAST(g.game_date AS VARCHAR), g.status,
                    g.home_team_id, ht.abbr, ht.name, ht.primary_color, g.home_score,
                    COALESCE(CAST(hts.wins AS VARCHAR) || '-' || CAST(hts.losses AS VARCHAR), '0-0'),
                    COALESCE(g.home_b2b, FALSE), COALESCE(g.home_rest_days, 1),
                    g.away_team_id, awt.abbr, awt.name, awt.primary_color, g.away_score,
                    COALESCE(CAST(ats.wins AS VARCHAR) || '-' || CAST(ats.losses AS VARCHAR), '0-0'),
                    COALESCE(g.away_b2b, FALSE), COALESCE(g.away_rest_days, 1),
                    COALESCE(p.home_win_prob, 0.5), COALESCE(p.away_win_prob, 0.5),
                    COALESCE(p.pred_home_margin, 0.0), COALESCE(p.pred_total, 224.0),
                    EXISTS(SELECT 1 FROM fact_pbp pbp WHERE pbp.game_id = g.game_id) AS has_pbp,
                    EXISTS(SELECT 1 FROM fact_shots sh WHERE sh.game_id = g.game_id) AS has_shots
                FROM fact_games g
                JOIN dim_teams ht ON ht.team_id = g.home_team_id
                JOIN dim_teams awt ON awt.team_id = g.away_team_id
                LEFT JOIN fact_team_season_stats hts ON hts.team_id = g.home_team_id AND hts.season = g.season
                LEFT JOIN fact_team_season_stats ats ON ats.team_id = g.away_team_id AND ats.season = g.season
                LEFT JOIN (
                    SELECT
                        game_id, home_win_prob, away_win_prob, pred_home_margin, pred_total,
                        ROW_NUMBER() OVER (
                            PARTITION BY game_id
                            ORDER BY CASE model_version WHEN ? THEN 0 WHEN 'rapm_v3' THEN 1 ELSE 2 END
                        ) AS rn
                    FROM mart_game_predictions
                ) p ON p.game_id = g.game_id AND p.rn = 1
            """
            recent_rows = conn.execute(
                f"{game_select} WHERE g.season = ? AND g.status = 'final' AND (ht.abbr = ? OR awt.abbr = ?) ORDER BY g.game_date DESC LIMIT 10",
                [settings.default_model_version, season, target_abbr, target_abbr],
            ).fetchall()
            upcoming_rows = conn.execute(
                f"{game_select} WHERE g.season = ? AND g.status = 'scheduled' AND (ht.abbr = ? OR awt.abbr = ?) ORDER BY g.game_date ASC LIMIT 10",
                [settings.default_model_version, season, target_abbr, target_abbr],
            ).fetchall()

            lineup_rows = conn.execute(
                """
                SELECT
                    l.season, l.group_size, l.lineup_id, l.team_id,
                    t.abbr, t.primary_color,
                    l.player_ids, l.player_names, l.gp, l.minutes, l.possessions,
                    l.off_rating, l.def_rating, l.net_rating,
                    l.efg_pct, l.ts_pct, l.tov_pct, l.oreb_pct, l.pace, l.plus_minus
                FROM fact_lineups l
                JOIN dim_teams t ON t.team_id = l.team_id
                WHERE l.season = ? AND l.group_size = 5 AND t.abbr = ?
                ORDER BY l.possessions DESC
                LIMIT 10
                """,
                [season, target_abbr],
            ).fetchall()

            return TeamDetailResponse(
                season=season,
                standing=standing,
                roster=roster,
                recent_games=[_row_to_game(r) for r in recent_rows],
                upcoming_games=[_row_to_game(r) for r in upcoming_rows],
                top_lineups=[_row_to_lineup(r) for r in lineup_rows],
            )
        finally:
            conn.close()

    @app.get("/api/games", response_model=GamesResponse)
    def get_games(
        season: str = Query(default=settings.current_season),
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
        today_et = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
        order_params: list = []
        if status == "scheduled":
            order_sql = (
                "CASE WHEN g.game_date >= CAST(? AS DATE) THEN 0 ELSE 1 END ASC, "
                "g.game_date ASC, g.game_id ASC"
            )
            order_params = [today_et]
        elif status == "final":
            order_sql = "g.game_date DESC, g.game_id DESC"
        else:
            order_sql = (
                "CASE WHEN g.game_date <= CAST(? AS DATE) THEN 0 ELSE 1 END ASC, "
                "CASE WHEN g.game_date <= CAST(? AS DATE) "
                "THEN -DATE_DIFF('day', DATE '2000-01-01', g.game_date) "
                "ELSE DATE_DIFF('day', DATE '2000-01-01', g.game_date) END ASC, "
                "g.game_id ASC"
            )
            order_params = [today_et, today_et]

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
                    COALESCE(CAST(hts.wins AS VARCHAR) || '-' || CAST(hts.losses AS VARCHAR), '0-0'),
                    COALESCE(g.home_b2b, FALSE), COALESCE(g.home_rest_days, 1),
                    g.away_team_id, awt.abbr, awt.name, awt.primary_color, g.away_score,
                    COALESCE(CAST(ats.wins AS VARCHAR) || '-' || CAST(ats.losses AS VARCHAR), '0-0'),
                    COALESCE(g.away_b2b, FALSE), COALESCE(g.away_rest_days, 1),
                    COALESCE(p.home_win_prob, 0.5), COALESCE(p.away_win_prob, 0.5),
                    COALESCE(p.pred_home_margin, 0.0), COALESCE(p.pred_total, 224.0),
                    EXISTS(SELECT 1 FROM fact_pbp pbp WHERE pbp.game_id = g.game_id) AS has_pbp,
                    EXISTS(SELECT 1 FROM fact_shots sh WHERE sh.game_id = g.game_id) AS has_shots
                FROM fact_games g
                JOIN dim_teams ht ON ht.team_id = g.home_team_id
                JOIN dim_teams awt ON awt.team_id = g.away_team_id
                LEFT JOIN fact_team_season_stats hts ON hts.team_id = g.home_team_id AND hts.season = g.season
                LEFT JOIN fact_team_season_stats ats ON ats.team_id = g.away_team_id AND ats.season = g.season
                LEFT JOIN (
                    SELECT
                        game_id, home_win_prob, away_win_prob, pred_home_margin, pred_total,
                        ROW_NUMBER() OVER (
                            PARTITION BY game_id
                            ORDER BY CASE model_version WHEN ? THEN 0 WHEN 'rapm_v3' THEN 1 ELSE 2 END
                        ) AS rn
                    FROM mart_game_predictions
                ) p ON p.game_id = g.game_id AND p.rn = 1
                WHERE {where_sql}
                ORDER BY {order_sql}
                LIMIT ?
                """,
                [settings.default_model_version, *params, *order_params, limit],
            ).fetchall()

            games_out = [_row_to_game(r) for r in rows]

            # Dev-only mock live games (never enabled in production / AWS Lambda)
            if mock_live_enabled() and season == settings.current_season and status != "final":
                mock_games = [
                    GamePredictionOut(**mg)
                    for mg in get_mock_engine().get_games_list(season)
                    if not team or team.upper() in (mg["home_abbr"], mg["away_abbr"])
                ]
                games_out = [*mock_games, *games_out]
                total_count += len(mock_games)

            # Overlay live scoreboard status/clock/scores/odds onto today's games in current season
            if season == settings.current_season and games_out:
                sb_sources = [fetch_live_scoreboard()]
                today_espn = _fetch_espn_scoreboard(date_iso=today_et)
                if today_espn:
                    sb_sources.append(today_espn)

                by_gid: dict[str, dict] = {}
                by_matchup: dict[tuple[str, str, str], dict] = {}
                for sb_src in sb_sources:
                    if not sb_src or not sb_src.get("games"):
                        continue
                    sb_day = str(sb_src.get("game_date") or today_et)
                    for g_item in sb_src["games"]:
                        if g_item.get("game_id"):
                            by_gid.setdefault(g_item["game_id"], g_item)
                        by_matchup.setdefault((sb_day, g_item["home_abbr"], g_item["away_abbr"]), g_item)

                for gm in games_out:
                    lg = by_gid.get(gm.game_id) or by_matchup.get(
                        (gm.game_date, gm.home_abbr, gm.away_abbr)
                    )
                    if lg:
                        gm.status = lg["status"]
                        gm.status_text = lg["status_text"]
                        if lg.get("broadcast"):
                            gm.broadcast = lg["broadcast"]
                        if lg.get("spread"):
                            gm.spread = lg["spread"]
                        if lg.get("over_under") is not None:
                            gm.over_under = lg["over_under"]
                        if lg.get("home_score") is not None:
                            gm.home_score = lg["home_score"]
                        if lg.get("away_score") is not None:
                            gm.away_score = lg["away_score"]
                        if lg.get("home_record"):
                            gm.home_record = lg["home_record"]
                        if lg.get("away_record"):
                            gm.away_record = lg["away_record"]

            return GamesResponse(season=season, total_count=total_count, games=games_out)
        finally:
            conn.close()

    @app.get("/api/games/{game_id}", response_model=GameDetailResponse)
    def get_game_detail(game_id: str) -> GameDetailResponse:
        if mock_live_enabled() and game_id.startswith("mock_"):
            mock_detail = get_mock_engine().get_game_detail(game_id, settings.current_season)
            if mock_detail:
                return GameDetailResponse(**mock_detail)
            raise HTTPException(status_code=404, detail=f"Mock game {game_id} not found")
        conn = _conn()
        try:
            row = conn.execute(
                """
                SELECT
                    g.game_id, g.season, CAST(g.game_date AS VARCHAR), g.status,
                    g.home_team_id, ht.abbr, ht.name, ht.primary_color, g.home_score,
                    COALESCE(CAST(hts.wins AS VARCHAR) || '-' || CAST(hts.losses AS VARCHAR), '0-0'),
                    COALESCE(g.home_b2b, FALSE), COALESCE(g.home_rest_days, 1),
                    g.away_team_id, awt.abbr, awt.name, awt.primary_color, g.away_score,
                    COALESCE(CAST(ats.wins AS VARCHAR) || '-' || CAST(ats.losses AS VARCHAR), '0-0'),
                    COALESCE(g.away_b2b, FALSE), COALESCE(g.away_rest_days, 1),
                    COALESCE(p.home_win_prob, 0.5), COALESCE(p.away_win_prob, 0.5),
                    COALESCE(p.pred_home_margin, 0.0), COALESCE(p.pred_total, 224.0),
                    EXISTS(SELECT 1 FROM fact_pbp pbp WHERE pbp.game_id = g.game_id) AS has_pbp,
                    EXISTS(SELECT 1 FROM fact_shots sh WHERE sh.game_id = g.game_id) AS has_shots
                FROM fact_games g
                JOIN dim_teams ht ON ht.team_id = g.home_team_id
                JOIN dim_teams awt ON awt.team_id = g.away_team_id
                LEFT JOIN fact_team_season_stats hts ON hts.team_id = g.home_team_id AND hts.season = g.season
                LEFT JOIN fact_team_season_stats ats ON ats.team_id = g.away_team_id AND ats.season = g.season
                LEFT JOIN (
                    SELECT
                        game_id, home_win_prob, away_win_prob, pred_home_margin, pred_total,
                        ROW_NUMBER() OVER (
                            PARTITION BY game_id
                            ORDER BY CASE model_version WHEN ? THEN 0 WHEN 'rapm_v3' THEN 1 ELSE 2 END
                        ) AS rn
                    FROM mart_game_predictions
                ) p ON p.game_id = g.game_id AND p.rn = 1
                WHERE g.game_id = ?
                """,
                [settings.default_model_version, game_id],
            ).fetchone()
            if not row:
                # Resolve ESPN event IDs (e.g. from live WebSocket ticks) back to DuckDB NBA game_id
                match_live = None
                live_day_str = ""
                for sb_candidate in (fetch_live_scoreboard(), _fetch_espn_scoreboard()):
                    if not sb_candidate or not sb_candidate.get("games"):
                        continue
                    found = next(
                        (
                            lg
                            for lg in sb_candidate["games"]
                            if str(lg.get("espn_event_id") or "") == game_id
                            or str(lg.get("game_id") or "") == game_id
                        ),
                        None,
                    )
                    if found:
                        match_live = found
                        live_day_str = str(sb_candidate.get("game_date") or "")
                        break
                if match_live:
                    resolved_row = conn.execute(
                        """
                        SELECT g.game_id
                        FROM fact_games g
                        JOIN dim_teams ht ON ht.team_id = g.home_team_id
                        JOIN dim_teams awt ON awt.team_id = g.away_team_id
                        WHERE CAST(g.game_date AS VARCHAR) = ?
                          AND ht.abbr = ? AND awt.abbr = ?
                        LIMIT 1
                        """,
                        [
                            live_day_str,
                            match_live["home_abbr"],
                            match_live["away_abbr"],
                        ],
                    ).fetchone()
                    if resolved_row:
                        game_id = str(resolved_row[0])
                        row = conn.execute(
                            """
                            SELECT
                                g.game_id, g.season, CAST(g.game_date AS VARCHAR), g.status,
                                g.home_team_id, ht.abbr, ht.name, ht.primary_color, g.home_score,
                                COALESCE(CAST(hts.wins AS VARCHAR) || '-' || CAST(hts.losses AS VARCHAR), '0-0'),
                                COALESCE(g.home_b2b, FALSE), COALESCE(g.home_rest_days, 1),
                                g.away_team_id, awt.abbr, awt.name, awt.primary_color, g.away_score,
                                COALESCE(CAST(ats.wins AS VARCHAR) || '-' || CAST(ats.losses AS VARCHAR), '0-0'),
                                COALESCE(g.away_b2b, FALSE), COALESCE(g.away_rest_days, 1),
                                COALESCE(p.home_win_prob, 0.5), COALESCE(p.away_win_prob, 0.5),
                                COALESCE(p.pred_home_margin, 0.0), COALESCE(p.pred_total, 224.0),
                                EXISTS(SELECT 1 FROM fact_pbp pbp WHERE pbp.game_id = g.game_id) AS has_pbp,
                                EXISTS(SELECT 1 FROM fact_shots sh WHERE sh.game_id = g.game_id) AS has_shots
                            FROM fact_games g
                            JOIN dim_teams ht ON ht.team_id = g.home_team_id
                            JOIN dim_teams awt ON awt.team_id = g.away_team_id
                            LEFT JOIN fact_team_season_stats hts ON hts.team_id = g.home_team_id AND hts.season = g.season
                            LEFT JOIN fact_team_season_stats ats ON ats.team_id = g.away_team_id AND ats.season = g.season
                            LEFT JOIN (
                                SELECT
                                    game_id, home_win_prob, away_win_prob, pred_home_margin, pred_total,
                                    ROW_NUMBER() OVER (
                                        PARTITION BY game_id
                                        ORDER BY CASE model_version WHEN ? THEN 0 WHEN 'rapm_v3' THEN 1 ELSE 2 END
                                    ) AS rn
                                FROM mart_game_predictions
                            ) p ON p.game_id = g.game_id AND p.rn = 1
                            WHERE g.game_id = ?
                            """,
                            [settings.default_model_version, game_id],
                        ).fetchone()

            if not row:
                raise HTTPException(status_code=404, detail=f"Game {game_id} not found")

            game_out = _row_to_game(row)

            # Live / cached box score (NBA CDN primary, ESPN fallback for AWS Lambda)
            player_name_map = {
                _norm_name(str(r[1])): int(r[0])
                for r in conn.execute(
                    "SELECT player_id, full_name FROM dim_players ORDER BY player_id DESC"
                ).fetchall()
            }
            box_raw = fetch_game_boxscore(
                game_id,
                game_date=game_out.game_date,
                home_abbr=game_out.home_abbr,
                away_abbr=game_out.away_abbr,
                player_id_by_norm_name=player_name_map,
            )
            live_pbp_raw = box_raw.get("live_pbp") if box_raw else None
            live_shots_raw = box_raw.get("live_shots") if box_raw else None
            boxscore_out = (
                GameBoxScoreOut(
                    **{k: v for k, v in box_raw.items() if k not in ("live_pbp", "live_shots")}
                )
                if box_raw
                else None
            )
            if boxscore_out and boxscore_out.status in ("live", "final"):
                game_out.status = boxscore_out.status
                game_out.status_text = boxscore_out.status_text
                game_out.home_score = boxscore_out.home.score
                game_out.away_score = boxscore_out.away.score

            # Attach Vegas spread, O/U & broadcast when ESPN has odds for this game date
            if game_out.season == settings.current_season:
                odds_sb = _fetch_espn_scoreboard(date_iso=game_out.game_date)
                if odds_sb and odds_sb.get("games"):
                    odds_match = next(
                        (
                            og
                            for og in odds_sb["games"]
                            if og["home_abbr"] == game_out.home_abbr
                            and og["away_abbr"] == game_out.away_abbr
                        ),
                        None,
                    )
                    if odds_match:
                        if odds_match.get("spread"):
                            game_out.spread = odds_match["spread"]
                        if odds_match.get("over_under") is not None:
                            game_out.over_under = odds_match["over_under"]
                        if odds_match.get("broadcast"):
                            game_out.broadcast = odds_match["broadcast"]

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

            # Prefer live ESPN PBP + Win Probability when game is LIVE or DuckDB PBP isn't ingested yet
            if live_pbp_raw and (game_out.status == "live" or not pbp_rows):
                pbp_out = [PbpEventOut(**ev) for ev in live_pbp_raw]
                game_out.has_pbp = len(pbp_out) > 0
            else:
                pbp_out = [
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
                ]

            shots_out = None
            if live_shots_raw and (game_out.status == "live" or not game_out.has_shots):
                total_fga = len(live_shots_raw)
                total_fgm = sum(1 for s in live_shots_raw if s["shot_made"])
                total_fg3m = sum(
                    1 for s in live_shots_raw if s["shot_made"] and s["shot_value"] == 3
                )
                total_pts = sum(s["shot_value"] for s in live_shots_raw if s["shot_made"])
                zone_buckets: dict[str, list[int]] = {}
                for s in live_shots_raw:
                    zb = zone_buckets.setdefault(s["shot_zone_basic"], [0, 0, 0])
                    zb[0] += 1
                    if s["shot_made"]:
                        zb[1] += 1
                        zb[2] += s["shot_value"]
                lg_defaults = {
                    "Restricted Area": 0.65,
                    "In The Paint (Non-RA)": 0.44,
                    "Mid-Range": 0.42,
                    "Left Corner 3": 0.39,
                    "Right Corner 3": 0.39,
                    "Above the Break 3": 0.36,
                }
                zone_summaries = [
                    ShotZoneSummaryOut(
                        zone=z_name,
                        fga=vals[0],
                        fgm=vals[1],
                        fg_pct=round(vals[1] / max(1, vals[0]), 4),
                        league_fg_pct=lg_defaults.get(z_name, 0.45),
                        diff_vs_league=round(
                            (vals[1] / max(1, vals[0])) - lg_defaults.get(z_name, 0.45), 4
                        ),
                        pps=round(vals[2] / max(1, vals[0]), 3),
                        freq=round(vals[0] / max(1, total_fga), 4),
                    )
                    for z_name, vals in sorted(
                        zone_buckets.items(), key=lambda kv: -kv[1][0]
                    )
                ]
                shots_out = ShotChartResponse(
                    season=game_out.season,
                    total_fga=total_fga,
                    total_fgm=total_fgm,
                    fg_pct=round(total_fgm / max(1, total_fga), 4),
                    efg_pct=round((total_fgm + 0.5 * total_fg3m) / max(1, total_fga), 4),
                    pps=round(total_pts / max(1, total_fga), 3),
                    zones=zone_summaries,
                    shots=[ShotPointOut(**s) for s in live_shots_raw],
                )
                game_out.has_shots = True
            elif game_out.has_shots:
                shots_out = _query_shots(conn, season=game_out.season, game_id=game_id, limit=500)

            return GameDetailResponse(
                game=game_out,
                boxscore=boxscore_out,
                pbp=pbp_out,
                shots=shots_out,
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

            return LineupsResponse(
                season=season,
                group_size=group_size,
                total_count=total_count,
                lineups=[_row_to_lineup(r) for r in rows],
            )
        finally:
            conn.close()

    @app.get("/api/shots", response_model=ShotChartResponse)
    def get_shots(
        season: str = Query(default=settings.current_season),
        player_id: int | None = Query(default=None),
        team: str | None = Query(default=None),
        game_id: str | None = Query(default=None),
        period: int | None = Query(default=None, ge=1, le=6),
        limit: int = Query(default=1500, ge=50, le=5000),
    ) -> ShotChartResponse:
        conn = _conn()
        try:
            return _query_shots(
                conn,
                season=season,
                player_id=player_id,
                team=team,
                game_id=game_id,
                period=period,
                limit=limit,
            )
        finally:
            conn.close()

    @app.get("/api/search", response_model=SearchResponse)
    def search_entities(
        q: str = Query(default="", min_length=1, max_length=60),
        season: str = Query(default=settings.current_season),
    ) -> SearchResponse:
        needle = f"%{_fold_accents(q.strip())}%"
        conn = _conn()
        try:
            team_rows = conn.execute(
                """
                SELECT team_id, abbr, name, conference, primary_color
                FROM dim_teams
                WHERE LOWER(name) LIKE ? OR LOWER(abbr) LIKE ? OR LOWER(nickname) LIKE ?
                ORDER BY abbr ASC
                LIMIT 6
                """,
                [needle, needle, needle],
            ).fetchall()

            player_rows = conn.execute(
                """
                SELECT
                    s.player_id, p.full_name, t.abbr, t.primary_color,
                    COALESCE(s.position, p.position, 'G-F'),
                    s.pts / GREATEST(s.gp, 1) AS ppg
                FROM fact_player_season_stats s
                JOIN dim_players p ON p.player_id = s.player_id
                JOIN dim_teams t ON t.team_id = s.team_id
                WHERE s.season = ? AND LOWER(strip_accents(p.full_name)) LIKE ?
                ORDER BY ppg DESC, s.minutes DESC
                LIMIT 8
                """,
                [season, needle],
            ).fetchall()

            return SearchResponse(
                query=q.strip(),
                teams=[
                    SearchTeamResult(
                        team_id=int(r[0]),
                        abbr=str(r[1]),
                        name=str(r[2]),
                        conference=str(r[3]),
                        primary_color=str(r[4]),
                    )
                    for r in team_rows
                ],
                players=[
                    SearchPlayerResult(
                        player_id=int(r[0]),
                        full_name=str(r[1]),
                        team_abbr=str(r[2]),
                        team_color=str(r[3]),
                        position=str(r[4]),
                        ppg=round(float(r[5]), 1),
                    )
                    for r in player_rows
                ],
            )
        finally:
            conn.close()

    @app.get("/api/injuries", response_model=InjuriesResponse)
    def get_injuries(
        team: str | None = Query(default=None),
        status: str | None = Query(default=None),
    ) -> InjuriesResponse:
        conn = _conn()
        try:
            player_name_map = {
                _norm_name(str(r[1])): int(r[0])
                for r in conn.execute(
                    "SELECT player_id, full_name FROM dim_players ORDER BY player_id DESC"
                ).fetchall()
            }
            team_meta_map = {
                str(r[0]): (str(r[1]), str(r[2]))
                for r in conn.execute("SELECT abbr, name, primary_color FROM dim_teams").fetchall()
            }
        finally:
            conn.close()

        items = fetch_live_injuries(
            player_id_by_norm_name=player_name_map,
            team_meta_by_abbr=team_meta_map,
        )
        if team:
            t_up = team.upper()
            items = [i for i in items if i["team_abbr"] == t_up]

        out_count = sum(1 for i in items if i["status"].lower() == "out")
        dtd_count = sum(1 for i in items if "day" in i["status"].lower())

        if status and status.lower() != "all":
            st_l = status.lower()
            if st_l == "dtd":
                items = [i for i in items if "day" in i["status"].lower()]
            else:
                items = [i for i in items if i["status"].lower() == st_l]

        items.sort(
            key=lambda x: (
                x["team_name"],
                0 if x["status"].lower() == "out" else 1,
                x["full_name"],
            )
        )

        return InjuriesResponse(
            total_count=len(items),
            out_count=out_count,
            dtd_count=dtd_count,
            injuries=[InjuryEntryOut(**i) for i in items],
        )

    @app.post("/api/visit", status_code=204)
    def post_visit(payload: VisitIn, request: Request) -> Response:
        record_visit(
            session_id=payload.session_id,
            path=payload.path,
            referrer=payload.referrer,
            user_agent=request.headers.get("user-agent", ""),
            headers=dict(request.headers),
        )
        return Response(status_code=204)

    # Local dev-only WebSocket simulator route (never registered when NBA_MOCK_LIVE is unset)
    if mock_live_enabled():

        @app.websocket("/api/ws/mock")
        async def mock_scoreboard_ws(websocket: WebSocket) -> None:
            await websocket.accept()
            engine = get_mock_engine()
            try:
                await websocket.send_json({"type": "scoreboard", "payload": engine.get_scoreboard()})
                while True:
                    try:
                        raw = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
                        if "ping" in raw:
                            await websocket.send_json({"type": "pong"})
                        else:
                            await websocket.send_json(
                                {"type": "scoreboard", "payload": engine.get_scoreboard()}
                            )
                    except TimeoutError:
                        engine.maybe_tick(force=True)
                        await websocket.send_json(
                            {"type": "scoreboard", "payload": engine.get_scoreboard()}
                        )
            except WebSocketDisconnect:
                return

    return app


app = create_app()
