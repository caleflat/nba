"""Opponent-adjusted team power ratings and game win-probability predictions."""

from __future__ import annotations

from datetime import date

import duckdb
import numpy as np
from scipy.stats import norm

HOME_COURT_ADVANTAGE = 2.3  # points per game
B2B_PENALTY = 1.35  # points penalty for playing on second night of a back-to-back
GAME_MARGIN_STD = 11.8  # typical spread (std dev, in points) of game results around the predicted margin


def update_rest_days(conn: duckdb.DuckDBPyConnection, season: str) -> None:
    """Set each team's rest days and back-to-back flags from the season's schedule.

    Ingestion stores scheduled games with placeholder values. Days are full days off,
    capped at 5, and a team's first game counts as 2. Unplayed games dated before the
    latest final (postponements) don't count as a team's previous game.
    """
    conn.execute(
        """
        WITH played AS (
            SELECT game_id, game_date, home_team_id, away_team_id
            FROM fact_games
            WHERE season = $season
              AND (
                  status = 'final'
                  OR game_date >= COALESCE(
                      (SELECT MAX(game_date) FROM fact_games WHERE season = $season AND status = 'final'),
                      game_date
                  )
              )
        ),
        team_games AS (
            SELECT game_id, game_date, home_team_id AS team_id FROM played
            UNION ALL
            SELECT game_id, game_date, away_team_id FROM played
        ),
        gaps AS (
            SELECT game_id, team_id,
                   game_date - LAG(game_date) OVER (
                       PARTITION BY team_id ORDER BY game_date, game_id
                   ) - 1 AS days_off
            FROM team_games
        ),
        rest AS (
            -- LEAST and GREATEST skip NULLs, so handle the first game separately
            SELECT game_id, team_id,
                   CASE WHEN days_off IS NULL THEN 2 ELSE LEAST(5, GREATEST(0, days_off)) END AS days
            FROM gaps
        )
        UPDATE fact_games AS g
        SET home_rest_days = h.days, home_b2b = h.days = 0,
            away_rest_days = a.days, away_b2b = a.days = 0
        FROM rest h, rest a
        WHERE h.game_id = g.game_id AND h.team_id = g.home_team_id
          AND a.game_id = g.game_id AND a.team_id = g.away_team_id
        """,
        {"season": season},
    )


def compute_team_ratings_and_predictions(
    conn: duckdb.DuckDBPyConnection,
    season: str,
    model_version: str = "team_v1",
) -> dict[str, int]:
    """Fit ridge-adjusted team strength ratings and generate pregame win probabilities.

    A finished game keeps the prediction it already has, so later results can't leak into it.
    Finished games that were never predicted get one from the current ratings.
    """
    team_rows = conn.execute(
        """
        SELECT team_id, gp, wins, losses, off_rating, def_rating, net_rating, pace
        FROM fact_team_season_stats
        WHERE season = ?
        ORDER BY team_id
        """,
        [season],
    ).fetchall()

    if not team_rows:
        return {"teams": 0, "games": 0}

    team_ids = [int(r[0]) for r in team_rows]
    tid_to_idx = {tid: i for i, tid in enumerate(team_ids)}
    n_teams = len(team_ids)

    update_rest_days(conn, season)
    games = conn.execute(
        """
        SELECT
            game_id, game_date, home_team_id, away_team_id,
            home_score, away_score, status,
            COALESCE(home_b2b, FALSE), COALESCE(away_b2b, FALSE)
        FROM fact_games
        WHERE season = ?
        ORDER BY game_date, game_id
        """,
        [season],
    ).fetchall()

    # Only completed games between teams that have season stats can inform the ratings
    final_games = [
        g
        for g in games
        if g[6] == "final"
        and g[4] is not None
        and g[5] is not None
        and int(g[2]) in tid_to_idx
        and int(g[3]) in tid_to_idx
    ]

    # Find one rating per team so that, for every game played:
    #     home margin ~ rating[home] - rating[away] + home-court advantage
    # Solving all games together accounts for schedule: beating a strong team by 5 is worth more than
    # beating a weak team by 5. ridge_lambda pulls ratings toward 0 so a few blowouts early in the
    # season can't produce extreme values; a higher value pulls harder.
    ridge_lambda = 4.0
    if len(final_games) >= 10:
        x_mat = np.zeros((len(final_games), n_teams), dtype=float)
        y_vec = np.zeros(len(final_games), dtype=float)
        opp_indices: dict[int, list[int]] = {i: [] for i in range(n_teams)}

        for row_i, g in enumerate(final_games):
            hi = tid_to_idx[int(g[2])]
            ai = tid_to_idx[int(g[3])]
            # One row per game: +1 for the home team, -1 for the away team, 0 for everyone else
            x_mat[row_i, hi] = 1.0
            x_mat[row_i, ai] = -1.0
            # Subtract home-court advantage so ratings describe strength on a neutral court
            y_vec[row_i] = float(g[4] - g[5]) - HOME_COURT_ADVANTAGE
            opp_indices[hi].append(ai)
            opp_indices[ai].append(hi)

        # Closed-form ridge regression: (X'X + lambda*I) * ratings = X'y
        a_mat = x_mat.T @ x_mat + ridge_lambda * np.eye(n_teams)
        b_vec = x_mat.T @ y_vec
        solved = np.linalg.solve(a_mat, b_vec)
        # Center on 0 so a rating reads as points better or worse than an average team
        solved = solved - float(np.mean(solved))

        # Strength of schedule (SOS): average rating of the opponents each team has faced
        sos_vec = np.array(
            [
                float(np.mean([solved[oi] for oi in opp_indices[i]])) if opp_indices[i] else 0.0
                for i in range(n_teams)
            ],
            dtype=float,
        )
    else:
        # Too few games to solve for ratings: use centered net rating and assume equal schedules
        raw_nets = np.array([float(r[6]) for r in team_rows], dtype=float)
        solved = raw_nets - float(np.mean(raw_nets))
        sos_vec = np.zeros(n_teams, dtype=float)

    # Combine season efficiency stats with the game-margin ratings into one power rating per team
    team_info: dict[int, dict[str, float]] = {}
    enriched = []
    for i, r in enumerate(team_rows):
        tid = int(r[0])
        gp = int(r[1])
        wins = int(r[2])
        losses = int(r[3])
        off_r = float(r[4])
        def_r = float(r[5])
        net_r = float(r[6])
        pace = float(r[7])
        sos = float(sos_vec[i])

        # Credit teams with hard schedules, half on each side of the ball. Lower defensive rating is
        # better, so that half is subtracted; the net effect is adj_net = off_r - def_r + sos.
        adj_off = off_r + 0.5 * sos
        adj_def = def_r - 0.5 * sos
        adj_net = adj_off - adj_def

        # Power rating: 55% schedule-adjusted net rating, 45% game-margin rating. It is treated as points
        # per 100 possessions, although the margin part is really points per game. The last factor
        # shrinks ratings toward 0 early on: 65% strength at 0 games, rising to full strength at 20.
        gp_weight = min(1.0, gp / 20.0)
        power_rating = (0.55 * adj_net + 0.45 * float(solved[i])) * (0.65 + 0.35 * gp_weight)

        # Projected wins = wins so far + remaining games * chance of beating an average team on a neutral
        # court. norm.cdf (the normal curve) turns an expected margin into a win probability.
        rem_games = max(0, 82 - gp)
        exp_win_pct = float(norm.cdf(power_rating / GAME_MARGIN_STD))
        proj_wins = wins + rem_games * exp_win_pct
        proj_losses = 82.0 - proj_wins
        # Rough playoff odds from projected wins alone: 41.5 wins is 50%, and 4.5 wins above or below that
        # is about 84% or 16%. Ignores conference standings and the play-in tournament.
        playoff_prob = float(norm.cdf((proj_wins - 41.5) / 4.5))

        enriched.append(
            {
                "team_id": tid,
                "gp": gp,
                "wins": wins,
                "losses": losses,
                "off_rtg": off_r,
                "def_rtg": def_r,
                "net_rtg": net_r,
                "adj_off_rtg": adj_off,
                "adj_def_rtg": adj_def,
                "adj_net_rtg": adj_net,
                "sos": sos,
                "pace": pace,
                "power_rating": power_rating,
                "proj_wins": proj_wins,
                "proj_losses": proj_losses,
                "playoff_prob": playoff_prob,
            }
        )
        team_info[tid] = enriched[-1]

    enriched.sort(key=lambda x: x["power_rating"], reverse=True)
    as_of = date.today().isoformat()
    team_mart_rows = []
    for rank, item in enumerate(enriched, start=1):
        team_mart_rows.append(
            (
                season,
                model_version,
                as_of,
                item["team_id"],
                item["gp"],
                item["wins"],
                item["losses"],
                round(item["off_rtg"], 2),
                round(item["def_rtg"], 2),
                round(item["net_rtg"], 2),
                round(item["adj_off_rtg"], 2),
                round(item["adj_def_rtg"], 2),
                round(item["adj_net_rtg"], 2),
                round(item["sos"], 2),
                round(item["pace"], 2),
                round(item["power_rating"], 2),
                round(item["proj_wins"], 1),
                round(item["proj_losses"], 1),
                round(item["playoff_prob"], 4),
                rank,
            )
        )

    conn.execute(
        "DELETE FROM mart_team_ratings WHERE season = ? AND model_version = ?",
        [season, model_version],
    )
    conn.executemany(
        "INSERT INTO mart_team_ratings VALUES (" + ",".join(["?"] * 20) + ")",
        team_mart_rows,
    )

    # Predict every game on the schedule, except finished games that already have a prediction. Those keep
    # it, so it never "sees" the result. A finished game predicted here for the first time does: ratings
    # use all results to date, so don't judge accuracy on those.
    conn.execute(
        """
        DELETE FROM mart_game_predictions
        WHERE season = ? AND model_version = ?
          AND game_id NOT IN (SELECT game_id FROM fact_games WHERE status = 'final')
        """,
        [season, model_version],
    )
    frozen = {
        str(r[0])
        for r in conn.execute(
            "SELECT game_id FROM mart_game_predictions WHERE season = ? AND model_version = ?",
            [season, model_version],
        ).fetchall()
    }

    lg_avg_off = float(np.mean([t["adj_off_rtg"] for t in enriched]))
    pred_rows = []
    for g in games:
        gid, g_date, h_tid, a_tid, _hs, _as, _status, h_b2b, a_b2b = g
        if str(gid) in frozen:
            continue
        h_tid = int(h_tid)
        a_tid = int(a_tid)
        if h_tid not in team_info or a_tid not in team_info:
            continue
        h = team_info[h_tid]
        a = team_info[a_tid]

        # Predicted home margin: scale the per-100-possession rating gap to this game's expected number of
        # possessions, then add home court and back-to-back fatigue
        exp_pace = (h["pace"] + a["pace"]) / 2.0
        rest_adj = (-B2B_PENALTY if h_b2b else 0.0) + (B2B_PENALTY if a_b2b else 0.0)
        pred_margin = (
            (h["power_rating"] - a["power_rating"]) * (exp_pace / 100.0) + HOME_COURT_ADVANTAGE + rest_adj
        )
        # Cap at 2%-98% so no game is ever shown as a certainty
        h_wp = float(np.clip(norm.cdf(pred_margin / GAME_MARGIN_STD), 0.02, 0.98))

        # Predicted total: adjust each offense by how far the opposing defense is from league average,
        # then scale to expected possessions
        h_exp_ortg = h["adj_off_rtg"] + (a["adj_def_rtg"] - lg_avg_off)
        a_exp_ortg = a["adj_off_rtg"] + (h["adj_def_rtg"] - lg_avg_off)
        pred_total = (h_exp_ortg + a_exp_ortg) * (exp_pace / 100.0)

        pred_rows.append(
            (
                str(gid),
                season,
                model_version,
                g_date,
                h_tid,
                a_tid,
                round(h_wp, 4),
                round(1.0 - h_wp, 4),
                round(pred_margin, 1),
                round(pred_total, 1),
                round(h["power_rating"], 2),
                round(a["power_rating"], 2),
            )
        )

    # Empty once a whole season is frozen, and DuckDB rejects an empty executemany
    if pred_rows:
        conn.executemany(
            "INSERT INTO mart_game_predictions VALUES (" + ",".join(["?"] * 12) + ")",
            pred_rows,
        )

    return {"teams": len(team_mart_rows), "games": len(pred_rows)}
