"""v1 Baseline Player Impact Model (box-score prior + empirical-Bayes shrunk on/off)."""

from __future__ import annotations

from datetime import date

import duckdb
import numpy as np
from scipy.stats import percentileofscore

from nba_core.models.base import PlayerImpactModel


def _zscore(values: np.ndarray, weights: np.ndarray) -> np.ndarray:
    w = np.maximum(weights, 1e-6)
    mean = float(np.average(values, weights=w))
    var = float(np.average((values - mean) ** 2, weights=w))
    std = max(1e-6, float(np.sqrt(var)))
    return (values - mean) / std


class BaselineImpactModel(PlayerImpactModel):
    """Box-score + shrunk on/off composite scaled to pts/100 possessions above league average.

    Designed as a transparent, well-calibrated v1 baseline while Phase 3 develops a full
    possession-level RAPM + Kalman-decay model under the same `PlayerImpactModel` contract.
    """

    model_version = "baseline_v1"

    def fit_and_write(self, conn: duckdb.DuckDBPyConnection, season: str) -> int:
        rows = conn.execute(
            """
            SELECT
                p.player_id,
                p.team_id,
                COALESCE(p.position, dp.position, 'G-F') AS position,
                COALESCE(p.age, dp.age) AS age,
                p.gp,
                p.minutes,
                p.pts,
                p.reb,
                p.oreb,
                p.dreb,
                p.ast,
                p.stl,
                p.blk,
                p.tov,
                p.pf,
                p.fga,
                p.fg3a,
                p.fta,
                COALESCE(p.ts_pct, CASE WHEN (p.fga + 0.44 * p.fta) > 0 THEN p.pts / (2.0 * (p.fga + 0.44 * p.fta)) ELSE 0.55 END) AS ts_pct,
                COALESCE(p.usg_pct, 0.20) AS usg_pct,
                COALESCE(p.off_rating, t.off_rating, 114.0) AS p_off_rtg,
                COALESCE(p.def_rating, t.def_rating, 114.0) AS p_def_rtg,
                COALESCE(t.off_rating, 114.0) AS t_off_rtg,
                COALESCE(t.def_rating, 114.0) AS t_def_rtg,
                COALESCE(t.pace, 99.5) AS team_pace
            FROM fact_player_season_stats p
            LEFT JOIN dim_players dp ON dp.player_id = p.player_id
            LEFT JOIN fact_team_season_stats t ON t.season = p.season AND t.team_id = p.team_id
            WHERE p.season = ? AND p.minutes > 0 AND p.gp > 0
            """,
            [season],
        ).fetchall()

        if not rows:
            return 0

        n = len(rows)
        minutes = np.array([float(r[5]) for r in rows], dtype=float)
        gp = np.array([int(r[4]) for r in rows], dtype=float)
        mpg = minutes / np.maximum(gp, 1.0)
        scale36 = 36.0 / np.maximum(minutes, 1.0)

        pts36 = np.array([float(r[6]) for r in rows]) * scale36
        reb36 = np.array([float(r[7]) for r in rows]) * scale36
        oreb36 = np.array([float(r[8]) for r in rows]) * scale36
        dreb36 = np.array([float(r[9]) for r in rows]) * scale36
        ast36 = np.array([float(r[10]) for r in rows]) * scale36
        stl36 = np.array([float(r[11]) for r in rows]) * scale36
        blk36 = np.array([float(r[12]) for r in rows]) * scale36
        tov36 = np.array([float(r[13]) for r in rows]) * scale36
        pf36 = np.array([float(r[14]) for r in rows]) * scale36
        fga = np.array([float(r[15]) for r in rows])
        fg3a = np.array([float(r[16]) for r in rows])
        ts_pct = np.clip(np.array([float(r[18]) for r in rows]), 0.35, 0.78)
        usg_pct = np.clip(np.array([float(r[19]) for r in rows]), 0.06, 0.42)
        fg3a_rate = np.where(fga > 0, fg3a / np.maximum(fga, 1.0), 0.0)

        p_off = np.array([float(r[20]) for r in rows])
        p_def = np.array([float(r[21]) for r in rows])
        t_off = np.array([float(r[22]) for r in rows])
        t_def = np.array([float(r[23]) for r in rows])
        team_pace = np.array([float(r[24]) for r in rows])

        # League-average True Shooting weighted by minutes
        lg_ts = float(np.average(ts_pct, weights=minutes))
        # Points added above average efficiency per 36
        tsa36 = (fga + 0.44 * np.array([float(r[17]) for r in rows])) * scale36
        scoring_efficiency = (ts_pct - lg_ts) * tsa36 * 2.0

        # Box-score offensive & defensive priors (weighted z-scores scaled to pts/100 poss)
        z_pts = _zscore(pts36, minutes)
        z_eff = _zscore(scoring_efficiency, minutes)
        z_ast = _zscore(ast36, minutes)
        z_oreb = _zscore(oreb36, minutes)
        z_tov = _zscore(tov36, minutes)
        z_usg = _zscore(usg_pct, minutes)

        z_stl = _zscore(stl36, minutes)
        z_blk = _zscore(blk36, minutes)
        z_dreb = _zscore(dreb36, minutes)
        z_pf = _zscore(pf36, minutes)

        off_box = (
            1.05 * z_eff
            + 0.85 * z_pts
            + 0.72 * z_ast
            + 0.25 * z_oreb
            + 0.18 * z_usg
            - 0.42 * z_tov
        )
        def_box = 0.68 * z_stl + 0.62 * z_blk + 0.42 * z_dreb - 0.18 * z_pf

        # Sample-size shrinkage for box prior (light prior toward -1.5 replacement for tiny samples)
        box_shrink = minutes / (minutes + 120.0)
        off_box = off_box * box_shrink - 0.6 * (1.0 - box_shrink)
        def_box = def_box * box_shrink - 0.3 * (1.0 - box_shrink)
        box_prior = off_box + def_box

        # Team-relative on/off differential shrunk heavily by minutes played
        rel_off = p_off - t_off
        rel_def = t_def - p_def  # positive = better defense than team baseline
        on_off_weight = minutes / (minutes + 750.0)
        off_on_off = rel_off * on_off_weight * 0.55
        def_on_off = rel_def * on_off_weight * 0.55

        # Blend box prior + shrunk on/off and center weighted mean near 0.0
        raw_off = 0.62 * off_box + 0.38 * off_on_off
        raw_def = 0.52 * def_box + 0.48 * def_on_off
        off_impact = raw_off - float(np.average(raw_off, weights=minutes))
        def_impact = raw_def - float(np.average(raw_def, weights=minutes))
        total_impact = off_impact + def_impact
        on_off_component = off_on_off + def_on_off

        # Estimated Wins above replacement (-2.2 pts/100 poss replacement level; ~27.5 net pts per win)
        poss_played = minutes * team_pace / 48.0
        ewins = ((total_impact - (-2.2)) * poss_played / 100.0) / 27.5

        # Build reference distribution from rotation players (top 80% by minutes or >=120 min)
        min_thresh = min(150.0, float(np.percentile(minutes, 25)))
        ref_mask = minutes >= min_thresh
        if int(np.sum(ref_mask)) < 20:
            ref_mask = np.ones(n, dtype=bool)

        ref_total = total_impact[ref_mask]
        ref_off = off_impact[ref_mask]
        ref_def = def_impact[ref_mask]
        ref_ts = ts_pct[ref_mask]
        ref_usg = usg_pct[ref_mask]

        as_of = date.today().isoformat()
        out_rows = []
        for i, r in enumerate(rows):
            out_rows.append(
                (
                    season,
                    self.model_version,
                    as_of,
                    int(r[0]),
                    int(r[1]),
                    str(r[2]),
                    round(float(r[3]), 1) if r[3] is not None else None,
                    int(r[4]),
                    round(float(minutes[i]), 1),
                    round(float(mpg[i]), 1),
                    round(float(off_impact[i]), 2),
                    round(float(def_impact[i]), 2),
                    round(float(total_impact[i]), 2),
                    round(float(ewins[i]), 2),
                    round(float(box_prior[i]), 2),
                    round(float(on_off_component[i]), 2),
                    round(float(pts36[i]), 1),
                    round(float(reb36[i]), 1),
                    round(float(ast36[i]), 1),
                    round(float(stl36[i]), 1),
                    round(float(blk36[i]), 1),
                    round(float(tov36[i]), 1),
                    round(float(ts_pct[i]), 4),
                    round(float(usg_pct[i]), 4),
                    round(float(fg3a_rate[i]), 4),
                    round(float(percentileofscore(ref_total, total_impact[i], kind="rank")), 1),
                    round(float(percentileofscore(ref_off, off_impact[i], kind="rank")), 1),
                    round(float(percentileofscore(ref_def, def_impact[i], kind="rank")), 1),
                    round(float(percentileofscore(ref_ts, ts_pct[i], kind="rank")), 1),
                    round(float(percentileofscore(ref_usg, usg_pct[i], kind="rank")), 1),
                )
            )

        conn.execute(
            "DELETE FROM mart_player_ratings WHERE season = ? AND model_version = ?",
            [season, self.model_version],
        )
        conn.executemany(
            "INSERT INTO mart_player_ratings VALUES (" + ",".join(["?"] * 30) + ")",
            out_rows,
        )
        return len(out_rows)
