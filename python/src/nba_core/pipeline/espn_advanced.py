"""Advanced stats (on-court ratings, usage, AST%/REB%, lineups) from ESPN play-by-play.

ESPN's feed lists every substitution, so its plays are translated into the NBA CDN
action shape and run through the same stint parser the CDN ingest uses. That keeps
numbers from both sources on one scale.

A final game counts as covered once it has rows in `fact_lineup_stints`. Everything
for a run is written in a single transaction, so an interrupted run leaves its games
uncovered and the next refresh picks them up again.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from typing import Any

import duckdb

from nba_core.api.live_nba import _norm_abbr, _norm_name, _safe_int
from nba_core.pipeline.cdn_ingest import _extract_pbp_shots_and_stints, stint_count_rows

logger = logging.getLogger(__name__)

# Same thresholds as the CDN ingest
MIN_ON_COURT_POSS = 40.0
MIN_LINEUP_POSS = 15.0
LINEUPS_PER_GROUP_SIZE = 350

# Reject a game's stints unless they account for nearly all of its minutes and points
MIN_STINT_COVERAGE = 0.95


@dataclass
class PlayerGameLine:
    """One player's box counts for a game plus the team totals behind his rate stats."""

    player_id: int
    minutes: float
    usg_num: float
    ast: float
    fgm: float
    reb: float
    usg_denom: float
    team_fgm_on: float
    reb_denom: float


@dataclass
class AdvancedGame:
    game_id: str
    stints: list[tuple]
    segments: list[dict[str, Any]]
    lines: list[PlayerGameLine]
    rates_counted: bool = False  # stored USG%/AST%/REB% already include this game


def _espn_team_ids(raw: dict[str, Any], team_id_by_abbr: dict[str, int]) -> dict[str, int]:
    comp = ((raw.get("header") or {}).get("competitions") or [{}])[0]
    out: dict[str, int] = {}
    for c in comp.get("competitors") or []:
        team = c.get("team") or {}
        tid = team_id_by_abbr.get(_norm_abbr(team.get("abbreviation", "")))
        if team.get("id") and tid:
            out[str(team["id"])] = tid
    return out


def _espn_athlete_ids(raw: dict[str, Any], player_id_by_norm: dict[str, int]) -> dict[str, int]:
    """Map ESPN athlete ids to our player ids, using the same rule as the boxscore parser."""
    out: dict[str, int] = {}
    for block in (raw.get("boxscore") or {}).get("players") or []:
        for stats in block.get("statistics") or []:
            for row in stats.get("athletes") or []:
                ath = row.get("athlete") or {}
                espn_id = str(ath.get("id") or "")
                if espn_id:
                    norm = _norm_name(str(ath.get("displayName") or ""))
                    out[espn_id] = player_id_by_norm.get(norm) or _safe_int(espn_id)
    return out


def _running_scores(
    plays: list[dict[str, Any]],
    team_ids: dict[str, int],
    home_team_id: int,
    away_team_id: int,
    final: tuple[int, int],
) -> list[tuple[int, int]]:
    """Score after each play, summed from scoring plays.

    ESPN's own running score is occasionally off by a basket, so it is only used when
    the scoring plays don't add up to the final score.
    """
    home = away = 0
    out: list[tuple[int, int]] = []
    for play in plays:
        if play.get("scoringPlay"):
            tid = team_ids.get(str((play.get("team") or {}).get("id") or ""))
            value = _safe_int(play.get("scoreValue"))
            if tid == home_team_id:
                home += value
            elif tid == away_team_id:
                away += value
        out.append((home, away))
    if (home, away) == final:
        return out
    return [(_safe_int(p.get("homeScore")), _safe_int(p.get("awayScore"))) for p in plays]


def espn_plays_to_cdn_actions(
    raw: dict[str, Any],
    *,
    home_team_id: int,
    away_team_id: int,
    final_score: tuple[int, int],
    team_ids: dict[str, int],
    athlete_ids: dict[str, int],
) -> list[dict[str, Any]]:
    """Translate ESPN plays into the subset of CDN action fields the stint parser reads."""
    plays = raw.get("plays") or []
    scores = _running_scores(plays, team_ids, home_team_id, away_team_id, final_score)
    actions: list[dict[str, Any]] = []
    period = 0
    prev_score = (0, 0)
    for play, score in zip(plays, scores, strict=True):
        play_period = int((play.get("period") or {}).get("number") or 1)
        if play_period != period:
            # The parser takes a period's opening score from its first action, so a basket
            # there would go uncounted without an explicit period start.
            period = play_period
            actions.append(
                {
                    "period": period,
                    "clock": "12:00" if period <= 4 else "5:00",
                    "scoreHome": prev_score[0],
                    "scoreAway": prev_score[1],
                    "teamId": 0,
                    "personId": 0,
                    "actionType": "period",
                }
            )
        prev_score = score
        clock = str((play.get("clock") or {}).get("displayValue") or "0:00")
        if ":" not in clock:  # ESPN drops the minutes in the last minute ("45.3")
            clock = f"0:{clock}"
        parts = [
            str((p.get("athlete") or {}).get("id") or "") for p in (play.get("participants") or [])
        ]
        pids = [athlete_ids.get(p, 0) for p in parts]
        base = {
            "period": period,
            "clock": clock,
            "scoreHome": score[0],
            "scoreAway": score[1],
            "teamId": team_ids.get(str((play.get("team") or {}).get("id") or ""), 0),
            "personId": pids[0] if pids else 0,
        }
        kind = " ".join(str((play.get("type") or {}).get("text") or "").split()).lower()
        text = str(play.get("text") or "").lower()

        if kind == "substitution":
            # "<in> enters the game for <out>"
            if len(pids) >= 2 and pids[0] and pids[1]:
                actions.append({**base, "actionType": "substitution", "subType": "out", "personId": pids[1]})
                actions.append({**base, "actionType": "substitution", "subType": "in"})
        elif "free throw" in kind:
            result = "Made" if play.get("scoringPlay") else "Missed"
            sub = kind.replace("free throw - ", "")
            actions.append({**base, "actionType": "freethrow", "subType": sub, "shotResult": result})
        elif play.get("shootingPlay"):
            is_three = _safe_int(play.get("pointsAttempted")) == 3 or "three point" in text
            actions.append(
                {
                    **base,
                    "actionType": "3pt" if is_three else "2pt",
                    "isFieldGoal": 1,
                    "shotResult": "Made" if play.get("scoringPlay") else "Missed",
                }
            )
        elif play.get("shortDescription") == "Turnover" or "turnover" in kind or kind == "traveling":
            actions.append({**base, "actionType": "turnover"})
        elif kind in ("offensive rebound", "defensive rebound"):
            actions.append({**base, "actionType": "rebound", "subType": kind.split()[0]})
        else:
            # Technicals and ejections can name someone on the bench, so they must not be
            # read as proof that the player started the period.
            on_floor = "foul" in kind and "technical" not in kind
            actions.append({**base, "actionType": "event", "personId": base["personId"] if on_floor else 0})
    return actions


def _player_lines(
    box: dict[str, Any], turnovers: dict[str, int], team_rebounds: dict[str, int]
) -> list[PlayerGameLine]:
    """Build rate-stat numerators and denominators as the CDN ingest defines them.

    CDN team totals include team turnovers and team rebounds, which ESPN boxscore totals
    leave out, so both are counted from the play-by-play.
    """
    total_reb = sum(float(box[s]["team_stats"]["reb"]) + team_rebounds[s] for s in ("home", "away"))
    lines: list[PlayerGameLine] = []
    for side in ("home", "away"):
        ts = box[side]["team_stats"]
        team_usg = float(ts["fga"]) + 0.44 * float(ts["fta"]) + turnovers[side]
        for pl in box[side]["players"]:
            mins = int(pl.get("minutes_sec") or 0) / 60.0
            if mins <= 0:
                continue
            share = mins / 48.0
            lines.append(
                PlayerGameLine(
                    player_id=int(pl["player_id"]),
                    minutes=mins,
                    usg_num=float(pl["fga"]) + 0.44 * float(pl["fta"]) + float(pl["tov"]),
                    ast=float(pl["ast"]),
                    fgm=float(pl["fgm"]),
                    reb=float(pl["reb"]),
                    usg_denom=team_usg * share,
                    team_fgm_on=float(ts["fgm"]) * share,
                    reb_denom=total_reb * share,
                )
            )
    return lines


def build_advanced_game(
    raw: dict[str, Any],
    box: dict[str, Any],
    *,
    season: str,
    game_id: str,
    game_date: str,
    home_team_id: int,
    away_team_id: int,
    team_id_by_abbr: dict[str, int],
    player_id_by_norm: dict[str, int],
) -> AdvancedGame | None:
    """Rebuild one final game's stints from its ESPN summary, or None if the feed is unusable."""
    team_ids = _espn_team_ids(raw, team_id_by_abbr)
    final_score = (int(box["home"]["score"]), int(box["away"]["score"]))
    actions = espn_plays_to_cdn_actions(
        raw,
        home_team_id=home_team_id,
        away_team_id=away_team_id,
        final_score=final_score,
        team_ids=team_ids,
        athlete_ids=_espn_athlete_ids(raw, player_id_by_norm),
    )
    if not actions:
        return None

    starters: dict[str, list[int]] = {}
    played: dict[str, list[int]] = {}
    for side in ("home", "away"):
        players = box[side]["players"]
        starters[side] = [int(p["player_id"]) for p in players if p.get("starter")]
        played[side] = [int(p["player_id"]) for p in players if int(p.get("minutes_sec") or 0) > 0]

    _, _, stints, segments = _extract_pbp_shots_and_stints(
        season=season,
        game_id=game_id,
        game_date=game_date,
        home_team_id=home_team_id,
        away_team_id=away_team_id,
        home_starters=starters["home"],
        away_starters=starters["away"],
        home_played=played["home"],
        away_played=played["away"],
        player_names={},
        pbp_payload={"game": {"actions": actions}},
        keep_pbp_rows=False,
    )

    periods = max(int(a["period"]) for a in actions)
    game_seconds = 2880.0 + 300.0 * max(0, periods - 4)
    final_points = sum(final_score)
    seconds = sum(s[9] for s in stints)
    points = sum(s[10] + s[11] for s in stints)
    if (
        periods < 4
        or seconds < MIN_STINT_COVERAGE * game_seconds
        or not MIN_STINT_COVERAGE * final_points <= points <= final_points
    ):
        logger.warning(
            "ESPN play-by-play for %s is incomplete (%.0f of %.0f seconds, %d of %d points); "
            "advanced stats skipped.",
            game_id, seconds, game_seconds, points, final_points,
        )
        return None

    turnovers = {"home": 0, "away": 0}
    team_rebounds = {"home": 0, "away": 0}
    sides = {home_team_id: "home", away_team_id: "away"}
    for act in actions:
        side = sides.get(act["teamId"])
        if side and act["actionType"] == "turnover":
            turnovers[side] += 1
        elif side and act["actionType"] == "rebound" and not act["personId"]:
            team_rebounds[side] += 1

    return AdvancedGame(game_id, stints, segments, _player_lines(box, turnovers, team_rebounds))


def _prior_denominator(
    rate: float | None,
    numerator: float,
    minutes: float,
    *,
    bounds: tuple[float, float],
    per_minute: float,
) -> float:
    """Recover a stored season rate's denominator from the counts it was computed on.

    A zero numerator or a rate sitting on its clamp says nothing about the denominator,
    so those cases are estimated from minutes instead.
    """
    if minutes <= 0.5:
        return 0.0
    low, high = bounds
    if rate is not None and numerator > 0 and low < rate < high:
        return numerator / rate
    return per_minute * minutes


def _update_player_rates(
    conn: duckdb.DuckDBPyConnection, season: str, games: list[AdvancedGame]
) -> int:
    """Update on-court ratings and pace for the season, plus USG%, AST% and REB% for new games."""
    lines_by_player: dict[int, list[PlayerGameLine]] = defaultdict(list)
    for game in games:
        for line in game.lines:
            played = lines_by_player[line.player_id]
            if not game.rates_counted:
                played.append(line)

    on_court = {
        int(r[0]): (float(r[1]), float(r[2]), float(r[3]))
        for r in conn.execute(
            """
            WITH sides AS (
                SELECT home_player_ids AS ids, possessions AS poss, home_pts AS pf, away_pts AS pa
                FROM fact_lineup_stints WHERE season = ?
                UNION ALL
                SELECT away_player_ids, possessions, away_pts, home_pts
                FROM fact_lineup_stints WHERE season = ?
            ),
            on_floor AS (
                SELECT CAST(unnest(string_split(ids, ',')) AS BIGINT) AS pid, poss, pf, pa FROM sides
            )
            SELECT pid, SUM(poss), SUM(pf), SUM(pa) FROM on_floor GROUP BY pid
            """,
            [season, season],
        ).fetchall()
    }
    teams = {
        int(r[0]): (float(r[1]), float(r[2]), float(r[3]))
        for r in conn.execute(
            "SELECT team_id, off_rating, def_rating, pace FROM fact_team_season_stats WHERE season = ?",
            [season],
        ).fetchall()
    }

    updates: list[list[Any]] = []
    for pid, lines in lines_by_player.items():
        row = conn.execute(
            """
            SELECT team_id, minutes, fga, fta, tov, ast, reb, plus_minus,
                   off_rating, def_rating, usg_pct, ast_pct, reb_pct
            FROM fact_player_season_stats WHERE season = ? AND player_id = ?
            """,
            [season, pid],
        ).fetchone()
        if not row:
            continue
        team_id = int(row[0])
        minutes, fga, fta, tov, ast, reb, plus_minus = (float(v) for v in row[1:8])
        old_usg, old_ast, old_reb = row[10], row[11], row[12]
        if row[8] == 112.0 and row[9] == 112.0 and old_usg == 0.18:
            # Constants an earlier version of the refresh gave to new players
            old_usg = old_ast = old_reb = None

        usg, ast_rate, reb_rate = old_usg, old_ast, old_reb
        if lines:
            # Season counts already include these games, so the rest is what the old rates cover
            new_min = sum(ln.minutes for ln in lines)
            prior_min = minutes - new_min
            usg_num = fga + 0.44 * fta + tov

            new_usg_denom = sum(ln.usg_denom for ln in lines)
            usg_denom = new_usg_denom + _prior_denominator(
                old_usg, usg_num - sum(ln.usg_num for ln in lines), prior_min,
                bounds=(0.05, 0.45), per_minute=new_usg_denom / new_min,
            )
            new_ast_denom = sum(ln.team_fgm_on - ln.fgm for ln in lines)
            ast_denom = new_ast_denom + _prior_denominator(
                old_ast, ast - sum(ln.ast for ln in lines), prior_min,
                bounds=(0.0, 0.60), per_minute=max(0.0, new_ast_denom / new_min),
            )
            new_reb_denom = sum(ln.reb_denom for ln in lines)
            reb_denom = new_reb_denom + _prior_denominator(
                old_reb, reb - sum(ln.reb for ln in lines), prior_min,
                bounds=(0.0, 0.30), per_minute=new_reb_denom / new_min,
            )
            usg = round(min(0.45, max(0.05, usg_num / max(1.0, usg_denom))), 4)
            ast_rate = round(min(0.60, max(0.0, ast / max(1.0, ast_denom))), 4)
            reb_rate = round(min(0.30, max(0.0, reb / max(1.0, reb_denom))), 4)

        t_off, t_def, t_pace = teams.get(team_id, (114.0, 114.0, 99.5))
        poss, pts_for, pts_against = on_court.get(pid, (0.0, 0.0, 0.0))
        if poss >= MIN_ON_COURT_POSS:
            off = 100.0 * pts_for / poss
            dfn = 100.0 * pts_against / poss
            net = off - dfn
        else:
            net = 100.0 * plus_minus / max(10.0, t_pace * minutes / 48.0)
            off = t_off + 0.5 * (net - (t_off - t_def))
            dfn = t_def - 0.5 * (net - (t_off - t_def))

        updates.append(
            [
                round(off, 2),
                round(dfn, 2),
                round(net, 2),
                usg,
                ast_rate,
                reb_rate,
                round(t_pace, 2),
                season,
                pid,
            ]
        )

    if updates:
        conn.executemany(
            """
            UPDATE fact_player_season_stats
            SET off_rating = ?, def_rating = ?, net_rating = ?,
                usg_pct = ?, ast_pct = ?, reb_pct = ?, pace = ?
            WHERE season = ? AND player_id = ?
            """,
            updates,
        )
    return len(updates)


def _rebuild_lineups(conn: duckdb.DuckDBPyConnection, season: str) -> int:
    """Re-rank and rewrite the season's top 5-, 3- and 2-man lineups from its stored stints."""
    # poss, seconds, pts for, pts against, then counts: poss covered, fgm, fga, fg3m, tov, oreb
    totals: dict[tuple[int, int, tuple[int, ...]], list[float]] = {}
    game_ids: dict[tuple[int, int, tuple[int, ...]], set[str]] = defaultdict(set)
    for row in conn.execute(
        """
        SELECT s.game_id, s.home_team_id, s.away_team_id, s.home_player_ids, s.away_player_ids,
               s.possessions, s.seconds, s.home_pts, s.away_pts,
               c.home_fgm, c.home_fga, c.home_fg3m, c.home_tov, c.home_oreb,
               c.away_fgm, c.away_fga, c.away_fg3m, c.away_tov, c.away_oreb
        FROM fact_lineup_stints s
        LEFT JOIN fact_stint_counts c ON c.stint_id = s.stint_id
        WHERE s.season = ?
        """,
        [season],
    ).fetchall():
        gid, h_tid, a_tid, h_ids, a_ids, poss, secs, h_pts, a_pts = row[:9]
        for tid, ids, pts_for, pts_against, counts in (
            (h_tid, h_ids, h_pts, a_pts, row[9:14]),
            (a_tid, a_ids, a_pts, h_pts, row[14:19]),
        ):
            values = [poss, secs, pts_for, pts_against]
            values += [0.0] * 6 if counts[0] is None else [poss, *counts]
            players = tuple(int(x) for x in ids.split(","))
            for size in (5, 3, 2):
                for combo in combinations(players, size):
                    key = (size, int(tid), combo)
                    agg = totals.setdefault(key, [0.0] * 10)
                    for i, value in enumerate(values):
                        agg[i] += value
                    game_ids[key].add(gid)

    old_rows = {
        (int(r[0]), str(r[1])): r[2:]
        for r in conn.execute(
            """
            SELECT group_size, lineup_id, player_names, efg_pct, tov_pct, oreb_pct
            FROM fact_lineups WHERE season = ?
            """,
            [season],
        ).fetchall()
    }
    names = {
        int(r[0]): str(r[1])
        for r in conn.execute("SELECT player_id, full_name FROM dim_players").fetchall()
    }
    # dim_players can hold an older season's unaccented spelling; keep the one lineups already show
    for ids, listed in conn.execute(
        "SELECT player_ids, player_names FROM fact_lineups WHERE season = ? AND group_size < 5",
        [season],
    ).fetchall():
        pids, spelled = ids.split(","), listed.split(" - ")
        if len(pids) == len(spelled):
            for pid, name in zip(pids, spelled, strict=True):
                if _norm_name(name) == _norm_name(names.get(int(pid), "")):
                    names[int(pid)] = name

    rows: list[tuple] = []
    for size in (5, 3, 2):
        ranked = sorted(
            ((k, v) for k, v in totals.items() if k[0] == size and v[0] >= MIN_LINEUP_POSS),
            key=lambda kv: kv[1][0],
            reverse=True,
        )
        for key, agg in ranked[:LINEUPS_PER_GROUP_SIZE]:
            _, tid, combo = key
            poss, secs, pts_for, pts_against, covered, fgm, fga, fg3m, tov_n, oreb_n = agg
            ids = ",".join(str(x) for x in combo)
            lineup_id = f"{tid}_{ids}"
            old_names, *old_rates = old_rows.get((size, lineup_id), (None, None, None, None))
            if covered >= 0.5 * poss:
                efg = (fgm + 0.5 * fg3m) / fga if fga > 0 else None
                tov = tov_n / covered
                oreb = min(0.55, oreb_n / max(1.0, fga - fgm)) if fga > fgm else None
            else:
                efg, tov, oreb = old_rates

            minutes = secs / 60.0
            off = 100.0 * pts_for / poss
            dfn = 100.0 * pts_against / poss
            full = [names.get(x, str(x)) for x in combo]
            rows.append(
                (
                    season,
                    size,
                    lineup_id,
                    tid,
                    ids,
                    old_names or " - ".join(n.split()[-1] if size == 5 else n for n in full),
                    len(game_ids[key]),
                    round(minutes, 1),
                    round(poss, 1),
                    round(off, 1),
                    round(dfn, 1),
                    round(off - dfn, 1),
                    round(efg, 3) if efg is not None else None,
                    round(efg + 0.03, 3) if efg is not None else None,  # same estimate as the CDN ingest
                    round(tov, 3) if tov is not None else None,
                    round(oreb, 3) if oreb is not None else None,
                    round(poss / minutes * 48.0, 1) if minutes > 1.0 else None,
                    round(pts_for - pts_against, 1),
                )
            )

    conn.execute("DELETE FROM fact_lineups WHERE season = ?", [season])
    if rows:
        conn.executemany(
            "INSERT INTO fact_lineups VALUES (" + ",".join(["?"] * 18) + ")", rows
        )
    return len(rows)


def apply_advanced_games(
    conn: duckdb.DuckDBPyConnection,
    *,
    season: str,
    games: list[AdvancedGame],
    unusable_ids: list[str] | None = None,
) -> dict[str, int]:
    """Store the games' stints and bring player rates and lineups up to date, all or nothing.

    Call after the games' box scores are in `fact_player_season_stats`. `unusable_ids` are
    games that keep their existing stints because ESPN's feed for them can't be parsed;
    they are marked so later runs don't fetch them again.
    """
    unusable_ids = unusable_ids or []
    if not games and not unusable_ids:
        return {"stints": 0, "players": 0, "lineups": 0}
    conn.execute("BEGIN TRANSACTION")
    try:
        stints = [s for g in games for s in g.stints]
        counts = [c for g in games for c in stint_count_rows(g.stints, g.segments)]
        if games:
            ids = [[g.game_id] for g in games]
            conn.executemany("DELETE FROM fact_lineup_stints WHERE game_id = ?", ids)
            conn.executemany("DELETE FROM fact_stint_counts WHERE game_id = ?", ids)
            conn.executemany(
                "INSERT INTO fact_lineup_stints VALUES (" + ",".join(["?"] * 12) + ")", stints
            )
            conn.executemany(
                "INSERT INTO fact_stint_counts VALUES (" + ",".join(["?"] * 13) + ")", counts
            )
        for gid in unusable_ids:
            conn.execute(
                """
                INSERT OR IGNORE INTO fact_stint_counts (stint_id, season, game_id)
                SELECT stint_id, season, game_id FROM fact_lineup_stints WHERE game_id = ?
                """,
                [gid],
            )
        players = _update_player_rates(conn, season, games)
        lineups = _rebuild_lineups(conn, season)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {"stints": len(stints), "players": players, "lineups": lineups}
