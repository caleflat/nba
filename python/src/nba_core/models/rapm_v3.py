"""`rapm_v3`: Hybrid Structural-BPM + Learned-SPM + Shot-Making-OE Prior-Informed Bayesian RAPM.

Improves on `rapm_v2` by addressing the two main limitations of a 3-season-only SPM prior:
1. Usage-Efficiency Tradeoff & Shot Making Over Expected (SMOE):
   - Uses `fact_shots` (500k+ real NBA shots) to compute each player's Expected PPS (shot
     difficulty) vs. Actual PPS -> Shot Making Over Expected (`smoe`) and self-creation shot
     share (`tough_shot_rate`).
   - Applies the canonical NBA usage-efficiency curve (~0.42% TS difficulty adjustment per
     +1% USG above 20%) so high-usage primary creators (Tatum, Luka, SGA, Brown, Mitchell)
     aren't penalized relative to low-usage rim-runners or catch-and-shoot connectors.
2. Hybrid Prior (Historically-Grounded Structural BPM + 3-Season Learned SPM):
   - Anchors the prior with NBA-historical per-100-possession box/creation weights (avoiding
     300-player small-sample collinearity shrinkage on primary scorers) blended with the
     modern 3-season data-driven SPM trained on multi-season split O/D RAPM.
   - Adaptive injury-aware multi-season blending: if a player missed most of `lag=1`
     (< 1,000 min), `lag=2` retains higher weight in their prior so injury-shortened seasons
     don't erase an established All-NBA baseline.
3. Exact Empirical-Bayes Prior-Anchored Split O/D RAPM over all 5-on-5 stints in DuckDB.
"""

from __future__ import annotations

from datetime import date

import duckdb
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import lsqr
from scipy.stats import percentileofscore

from nba_core.models.base import PlayerImpactModel
from nba_core.models.rapm_v2 import (
    _build_split_rapm_matrices,
    _extract_box_feature_vector,
    _fit_weighted_ridge,
    _predict_ridge,
    _season_start_year,
)

# 5-season rolling exponential decay for stint matrix (steeper decay for modern accuracy)
FIVE_SEASON_STINT_DECAY = {0: 1.00, 1: 0.55, 2: 0.30, 3: 0.16, 4: 0.08}
MAX_SEASON_LAG = 4


def _empirical_age_drift(age: float | None) -> tuple[float, float]:
    """Gentle 1-year empirical NBA aging drift (pts/100 poss) for forward projections (`proj_v3`)."""
    if age is None:
        return (0.0, 0.0)
    if age < 24.5:
        gain = (24.5 - age) * 0.12
        return (0.65 * gain, 0.35 * gain)
    if age <= 31.0:
        return (0.0, 0.0)
    over = age - 31.0
    # Defense declines faster than offense past age 31
    return (-0.065 * (over**1.20), -0.090 * (over**1.20))

# Canonical NBA efficiency-volume tradeoff slope: ~0.40% TS per +1% USG above 20%
USG_TS_TRADEOFF_SLOPE = 0.0040


def _load_shot_making_metrics(
    conn: duckdb.DuckDBPyConnection,
    valid_seasons: list[str],
) -> dict[tuple[str, int], dict[str, float]]:
    """Compute per-(season, player_id) Shot Making Over Expected (SMOE) & self-creation rate."""
    if not valid_seasons:
        return {}
    placeholders = ",".join(["?"] * len(valid_seasons))
    rows = conn.execute(
        f"""
        WITH zone_lg AS (
            SELECT
                season,
                shot_zone_basic,
                shot_zone_area,
                AVG(CASE WHEN shot_made THEN CAST(shot_value AS DOUBLE) ELSE 0.0 END) AS lg_pps
            FROM fact_shots
            WHERE season IN ({placeholders})
            GROUP BY season, shot_zone_basic, shot_zone_area
        )
        SELECT
            s.season,
            s.player_id,
            COUNT(*) AS fga,
            AVG(CASE WHEN s.shot_made THEN CAST(s.shot_value AS DOUBLE) ELSE 0.0 END) AS actual_pps,
            AVG(z.lg_pps) AS expected_pps,
            AVG(
                CASE
                    WHEN LOWER(COALESCE(s.action_type, '')) LIKE '%pullup%'
                      OR LOWER(COALESCE(s.action_type, '')) LIKE '%step back%'
                      OR LOWER(COALESCE(s.action_type, '')) LIKE '%fadeaway%'
                      OR LOWER(COALESCE(s.action_type, '')) LIKE '%turnaround%'
                      OR LOWER(COALESCE(s.action_type, '')) LIKE '%floating%'
                      OR LOWER(COALESCE(s.action_type, '')) LIKE '%driving%'
                    THEN 1.0 ELSE 0.0
                END
            ) AS tough_rate
        FROM fact_shots s
        JOIN zone_lg z
          ON z.season = s.season
         AND z.shot_zone_basic = s.shot_zone_basic
         AND z.shot_zone_area = s.shot_zone_area
        WHERE s.season IN ({placeholders})
        GROUP BY s.season, s.player_id
        """,
        [*valid_seasons, *valid_seasons],
    ).fetchall()

    out: dict[tuple[str, int], dict[str, float]] = {}
    for s, pid, fga, act_pps, exp_pps, tough_r in rows:
        fga_f = float(fga or 0)
        act_f = float(act_pps or 1.05)
        exp_f = float(exp_pps or 1.05)
        # Shrink SMOE by shot sample size (k = 120 FGA) so tiny samples don't explode
        shrink = fga_f / (fga_f + 120.0)
        out[(str(s), int(pid))] = {
            "fga": fga_f,
            "actual_pps": act_f,
            "expected_pps": exp_f,
            "smoe": (act_f - exp_f) * shrink,
            "tough_rate": float(tough_r or 0.35),
        }
    return out


def _structural_bpm_prior(
    rec: dict,
    lg_ts: float,
    shot_info: dict[str, float] | None,
) -> tuple[float, float]:
    """Compute NBA-historical structural Offensive & Defensive box prior (pts/100 poss).

    Grounded in BPM 2.0 / EPM principles:
    - Usage-adjusted efficiency (TS% credited for offensive load above 20% USG).
    - Non-linear primary creation bonus (USG x AST + 3PT spacing + self-created shot making).
    - Position-adjusted defense (blocks dampened for backup centers, steals/versatility/MPG credited).
    """
    mins = max(1.0, rec["minutes"])
    gp = max(1.0, float(rec["gp"]))
    mpg = mins / gp
    pace = float(rec.get("team_pace", 99.5))
    # Convert totals to per-100-possessions (standard NBA impact scale)
    poss = max(1.0, mins * pace / 48.0)
    s100 = 100.0 / poss

    pts100 = rec["pts"] * s100
    oreb100 = rec["oreb"] * s100
    dreb100 = rec["dreb"] * s100
    ast100 = rec["ast"] * s100
    stl100 = rec["stl"] * s100
    blk100 = rec["blk"] * s100
    tov100 = rec["tov"] * s100
    pf100 = rec["pf"] * s100
    fg3m100 = rec["fg3m"] * s100
    fga100 = rec["fga"] * s100
    fta100 = rec["fta"] * s100

    ts = float(np.clip(rec["ts_pct"], 0.38, 0.76))
    usg = float(np.clip(rec["usg_pct"], 0.08, 0.42))
    pos = str(rec.get("position") or "F").upper()
    is_c = 1.0 if pos == "C" else (0.5 if "C" in pos else 0.0)
    is_g = 1.0 if pos == "G" else (0.5 if "G" in pos else 0.0)

    # Usage-adjusted True Shooting: maintaining efficiency at high usage is dramatically harder
    # Example: 57% TS at 33.6% USG -> +5.4% difficulty credit vs a 20% USG catch-and-shoot player
    expected_ts_for_usg = lg_ts - USG_TS_TRADEOFF_SLOPE * ((usg - 0.20) * 100.0)
    tsa100 = fga100 + 0.44 * fta100
    usage_adj_scoring = (ts - expected_ts_for_usg) * tsa100 * 0.48

    # Raw volume + self-creation synergy (USG x AST/100) + 3PT spacing gravity
    volume_creation = (
        0.135 * (pts100 - 20.0)
        + 0.285 * (ast100 - 4.5)
        + 0.125 * (usg - 0.20) * (ast100 - 3.5) * 10.0
        + 0.165 * (fg3m100 - 2.0)
        + 0.155 * (oreb100 - 1.6)
        + 0.045 * (fta100 - 4.0)
        - 0.265 * (tov100 - 2.6)
    )

    # Shot-Making Over Expected & self-creation gravity from real shot chart data
    smoe_term = 0.0
    if shot_info:
        smoe = shot_info["smoe"]  # pts per shot over zone avg (typically -0.12 to +0.12)
        tough_r = shot_info["tough_rate"]
        # Credit tough-shot making scaled by shot volume
        smoe_term = smoe * min(28.0, fga100) * 0.24 + max(0.0, tough_r - 0.35) * (usg * 10.0) * 0.12

    # Starter / heavy-minutes role indicator (facing starters vs garbage-time bench minutes)
    role_adj = 0.055 * (min(36.0, mpg) - 24.0)

    # Position tweak: centers with high playmaking (Jokic/Sengun/Sabonis) create massive spacing value
    big_playmaking = 0.12 * is_c * max(0.0, ast100 - 4.0)

    off_struct = usage_adj_scoring + volume_creation + smoe_term + role_adj + big_playmaking

    # Defensive structural prior (position-adjusted stocks with diminishing returns on extreme
    # steal rates so high-steal guards don't outpace elite rim protectors like Gobert/Wemby/Chet)
    blk_weight = 0.44 if is_c >= 0.8 else (0.52 if is_c >= 0.4 else 0.58)
    stl_weight = 0.36 if is_g >= 0.5 else 0.44
    dreb_weight = 0.10 if is_c >= 0.8 else 0.14
    # Sublinear compression on steals above 1.8/100 prevents linear extrapolation on steal outliers
    stl_eff = stl100 if stl100 <= 1.8 else 1.8 + 0.55 * float(np.sqrt(max(0.0, stl100 - 1.8)))
    blk_eff = blk100 if blk100 <= 3.0 else 3.0 + 0.65 * float(np.sqrt(max(0.0, blk100 - 3.0)))

    def_struct = (
        stl_weight * (stl_eff - 1.5)
        + blk_weight * (blk_eff - (1.8 if is_c >= 0.8 else 0.7))
        + dreb_weight * (dreb100 - (11.0 if is_c >= 0.8 else 6.0))
        - 0.13 * (pf100 - 3.8)
        + 0.045 * (min(36.0, mpg) - 24.0)
        + 0.45 * is_c  # Baseline rim-protection positional value
    )

    return float(off_struct), float(def_struct)


class HybridRAPMv3Model(PlayerImpactModel):
    """`rapm_v3`: 5-Season Age-Aware-Decay Hybrid BPM + Learned-SPM + SMOE Bayesian RAPM."""

    model_version = "rapm_v3"
    apply_age_drift = False

    def fit_and_write(self, conn: duckdb.DuckDBPyConnection, season: str) -> int:
        target_year = _season_start_year(season)
        valid_seasons = [
            str(r[0])
            for r in conn.execute(
                "SELECT DISTINCT season FROM fact_player_season_stats ORDER BY season"
            ).fetchall()
            if 0 <= (target_year - _season_start_year(str(r[0]))) <= MAX_SEASON_LAG
        ]
        if season not in valid_seasons:
            return 0

        placeholders = ",".join(["?"] * len(valid_seasons))
        stat_rows = conn.execute(
            f"""
            SELECT
                p.season, p.player_id, p.team_id,
                COALESCE(p.position, dp.position, 'F') AS position,
                COALESCE(p.age, dp.age) AS age,
                p.gp, p.minutes, p.pts, p.reb, p.oreb, p.dreb,
                p.ast, p.stl, p.blk, p.tov, p.pf,
                p.fga, p.fg3m, p.fg3a, p.fta,
                COALESCE(p.ts_pct, CASE WHEN (p.fga + 0.44 * p.fta) > 0 THEN p.pts / (2.0 * (p.fga + 0.44 * p.fta)) ELSE 0.55 END) AS ts_pct,
                COALESCE(p.usg_pct, 0.20) AS usg_pct,
                COALESCE(t.pace, 99.5) AS team_pace
            FROM fact_player_season_stats p
            LEFT JOIN dim_players dp ON dp.player_id = p.player_id
            LEFT JOIN fact_team_season_stats t ON t.season = p.season AND t.team_id = p.team_id
            WHERE p.season IN ({placeholders}) AND p.minutes > 0 AND p.gp > 0
            """,
            valid_seasons,
        ).fetchall()

        if not stat_rows:
            return 0

        # Load real Shot Making Over Expected (SMOE) from `fact_shots`
        shot_metrics = _load_shot_making_metrics(conn, valid_seasons)

        # Organize per-player season records across the 3-season window
        per_player_seasons: dict[int, dict[int, dict]] = {}
        cur_season_rows: dict[int, dict] = {}
        season_lg_ts: dict[str, tuple[float, float]] = {}

        for r in stat_rows:
            s = str(r[0])
            pid = int(r[1])
            lag = target_year - _season_start_year(s)
            rec = {
                "season": s,
                "player_id": pid,
                "team_id": int(r[2]),
                "position": str(r[3]),
                "age": float(r[4]) if r[4] is not None else None,
                "gp": int(r[5]),
                "minutes": float(r[6]),
                "pts": float(r[7]),
                "reb": float(r[8]),
                "oreb": float(r[9]),
                "dreb": float(r[10]),
                "ast": float(r[11]),
                "stl": float(r[12]),
                "blk": float(r[13]),
                "tov": float(r[14]),
                "pf": float(r[15]),
                "fga": float(r[16]),
                "fg3m": float(r[17]),
                "fg3a": float(r[18]),
                "fta": float(r[19]),
                "ts_pct": float(r[20]),
                "usg_pct": float(r[21]),
                "team_pace": float(r[22]),
            }
            per_player_seasons.setdefault(pid, {})[lag] = rec
            if s == season:
                cur_season_rows[pid] = rec
            num, den = season_lg_ts.get(s, (0.0, 0.0))
            season_lg_ts[s] = (num + rec["ts_pct"] * rec["minutes"], den + rec["minutes"])

        if not cur_season_rows:
            return 0

        lg_ts_by_season = {s: num / max(1.0, den) for s, (num, den) in season_lg_ts.items()}
        lg_ts_cur = lg_ts_by_season.get(season, 0.575)

        # Build injury-aware multi-season decayed box aggregates & structural BPM priors
        multi_agg: dict[int, dict] = {}
        struct_off_map: dict[int, float] = {}
        struct_def_map: dict[int, float] = {}

        for pid, lag_map in per_player_seasons.items():
            # Age-aware decay: young (<=22.5) and veteran (>=33.5) players evolve faster, so
            # older seasons decay quicker while prime-age stars (24-31) retain full 5-season memory.
            cur_age = lag_map[0]["age"] if (0 in lag_map and lag_map[0]["age"] is not None) else None
            if cur_age is not None and (cur_age <= 22.5 or cur_age >= 33.5):
                base_r = 0.42
            elif cur_age is not None and (cur_age <= 24.0 or cur_age >= 31.5):
                base_r = 0.54
            else:
                base_r = 0.65

            lag1_mins = lag_map[1]["minutes"] if 1 in lag_map else 0.0
            injured_lag1 = 1 in lag_map and lag1_mins < 1000.0
            eff_decay = {k: (base_r**k) for k in range(MAX_SEASON_LAG + 1)}
            if injured_lag1 and (cur_age is None or cur_age < 33.0):
                eff_decay[2] = max(eff_decay[2], 0.56)
                eff_decay[3] = max(eff_decay[3], 0.36)

            ma = {
                "player_id": pid,
                "position": lag_map[0]["position"] if 0 in lag_map else next(iter(lag_map.values()))["position"],
                "gp": 0.0,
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
                "fga": 0.0,
                "fg3m": 0.0,
                "fg3a": 0.0,
                "fta": 0.0,
                "usg_weighted": 0.0,
            }
            s_off_num = 0.0
            s_def_num = 0.0
            s_den = 0.0

            for lag, rec in lag_map.items():
                w_lag = eff_decay.get(lag, 0.25)
                ma["gp"] += rec["gp"] * w_lag
                ma["minutes"] += rec["minutes"] * w_lag
                for k in ("pts", "reb", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf", "fga", "fg3m", "fg3a", "fta"):
                    ma[k] += rec[k] * w_lag
                ma["usg_weighted"] += rec["usg_pct"] * rec["minutes"] * w_lag

                o_s, d_s = _structural_bpm_prior(
                    rec,
                    lg_ts_by_season.get(rec["season"], lg_ts_cur),
                    shot_metrics.get((rec["season"], pid)),
                )
                # Weight structural prior by effective minutes (recency * minutes, capped per season)
                w_m = min(rec["minutes"], 2400.0) * w_lag
                s_off_num += o_s * w_m
                s_def_num += d_s * w_m
                s_den += w_m

            tsa = ma["fga"] + 0.44 * ma["fta"]
            ma["ts_pct"] = ma["pts"] / (2.0 * tsa) if tsa > 0 else lg_ts_cur
            ma["usg_pct"] = ma["usg_weighted"] / max(1.0, ma["minutes"])
            multi_agg[pid] = ma

            # Shrink very low-minute career/window players gently toward replacement level
            sample_shrink = ma["minutes"] / (ma["minutes"] + 260.0)
            struct_off_map[pid] = (s_off_num / max(1.0, s_den)) * sample_shrink - 0.85 * (1.0 - sample_shrink)
            struct_def_map[pid] = (s_def_num / max(1.0, s_den)) * sample_shrink - 0.40 * (1.0 - sample_shrink)

        # Calibrate structural prior spread so final (Prior + Bayesian RAPM) lands at NBA impact scale
        # (rotation total std ~ 1.75 pts/100, matching DARKO/EPM tail calibration)
        cur_pids_list = list(cur_season_rows.keys())
        cur_mins_arr = np.array([cur_season_rows[pid]["minutes"] for pid in cur_pids_list])
        so_cur = np.array([struct_off_map[pid] for pid in cur_pids_list])
        sd_cur = np.array([struct_def_map[pid] for pid in cur_pids_list])
        so_mean = float(np.average(so_cur, weights=cur_mins_arr))
        sd_mean = float(np.average(sd_cur, weights=cur_mins_arr))
        so_std = max(0.5, float(np.sqrt(np.average((so_cur - so_mean) ** 2, weights=cur_mins_arr))))
        sd_std = max(0.35, float(np.sqrt(np.average((sd_cur - sd_mean) ** 2, weights=cur_mins_arr))))
        so_scale = 1.28 / so_std
        sd_scale = 0.78 / sd_std
        for pid in struct_off_map:
            struct_off_map[pid] = (struct_off_map[pid] - so_mean) * so_scale
            struct_def_map[pid] = (struct_def_map[pid] - sd_mean) * sd_scale

        # 2. Load 5-on-5 stints across the 5-season rolling window
        stint_rows = conn.execute(
            f"""
            SELECT season, home_player_ids, away_player_ids, possessions, home_pts, away_pts
            FROM fact_lineup_stints
            WHERE season IN ({placeholders}) AND possessions > 0
            """,
            valid_seasons,
        ).fetchall()

        players_rapm, _p_idx, x_unw, y_raw, sqrt_w, eff_poss = _build_split_rapm_matrices(
            stint_rows,
            target_year,
            max_lag=MAX_SEASON_LAG,
            season_decay=FIVE_SEASON_STINT_DECAY,
        )
        has_rich_stints = len(players_rapm) >= 40 and x_unw.shape[0] >= 200

        hybrid_off_prior: dict[int, float] = dict(struct_off_map)
        hybrid_def_prior: dict[int, float] = dict(struct_def_map)
        rapm_off_adj: dict[int, float] = {}
        rapm_def_adj: dict[int, float] = {}

        if has_rich_stints:
            n_p = len(players_rapm)
            xw = sparse.diags(sqrt_w) @ x_unw
            yw = sqrt_w * y_raw

            # Uninformed split O/D RAPM (target for modern 3-season SPM component)
            sol_uninf = lsqr(xw, yw, damp=float(np.sqrt(4500.0)), atol=1e-7, btol=1e-7)[0]
            uninf_off = sol_uninf[:n_p]
            uninf_def = sol_uninf[n_p : 2 * n_p]
            p_weights = np.array([eff_poss.get(pid, 1.0) for pid in players_rapm], dtype=float)
            uninf_off = uninf_off - float(np.average(uninf_off, weights=p_weights))
            uninf_def = uninf_def - float(np.average(uninf_def, weights=p_weights))

            # Fit 3-season learned SPM (augmenting box features with Shot Making OE & tough_rate)
            train_x, train_yo, train_yd, train_w = [], [], [], []
            for i, pid in enumerate(players_rapm):
                ma = multi_agg.get(pid)
                if not ma or ma["minutes"] < 180.0 or eff_poss.get(pid, 0.0) < 250.0:
                    continue
                base_fv = _extract_box_feature_vector(ma, lg_ts_cur)
                sm = shot_metrics.get((season, pid)) or shot_metrics.get((valid_seasons[-1], pid))
                smoe_val = sm["smoe"] if sm else 0.0
                tough_val = sm["tough_rate"] if sm else 0.35
                train_x.append(np.append(base_fv, [smoe_val, tough_val]))
                train_yo.append(uninf_off[i])
                train_yd.append(uninf_def[i])
                train_w.append(min(eff_poss[pid], 5000.0))

            if len(train_x) >= 35:
                x_tr = np.vstack(train_x)
                o_coef, o_int, o_mean, o_std = _fit_weighted_ridge(x_tr, np.array(train_yo), np.array(train_w), alpha=0.45)
                d_coef, d_int, d_mean, d_std = _fit_weighted_ridge(x_tr, np.array(train_yd), np.array(train_w), alpha=0.65)

                all_pids = sorted(set(players_rapm) | set(cur_season_rows.keys()))
                spm_o_raw: dict[int, float] = {}
                spm_d_raw: dict[int, float] = {}
                for pid in all_pids:
                    ma = multi_agg.get(pid)
                    if not ma:
                        spm_o_raw[pid] = -1.0
                        spm_d_raw[pid] = -0.5
                        continue
                    sm = shot_metrics.get((season, pid))
                    fv = np.append(_extract_box_feature_vector(ma, lg_ts_cur), [sm["smoe"] if sm else 0.0, sm["tough_rate"] if sm else 0.35])[None, :]
                    shrink = ma["minutes"] / (ma["minutes"] + 200.0)
                    spm_o_raw[pid] = float(_predict_ridge(fv, o_coef, o_int, o_mean, o_std)[0]) * shrink - 1.0 * (1.0 - shrink)
                    spm_d_raw[pid] = float(_predict_ridge(fv, d_coef, d_int, d_mean, d_std)[0]) * shrink - 0.5 * (1.0 - shrink)

                # Standardize learned SPM to match structural prior scale before blending
                lo_arr = np.array([spm_o_raw[pid] for pid in cur_pids_list])
                ld_arr = np.array([spm_d_raw[pid] for pid in cur_pids_list])
                lo_mean = float(np.average(lo_arr, weights=cur_mins_arr))
                ld_mean = float(np.average(ld_arr, weights=cur_mins_arr))
                lo_std = max(0.35, float(np.sqrt(np.average((lo_arr - lo_mean) ** 2, weights=cur_mins_arr))))
                ld_std = max(0.25, float(np.sqrt(np.average((ld_arr - ld_mean) ** 2, weights=cur_mins_arr))))
                lo_scale = 1.28 / lo_std
                ld_scale = 0.78 / ld_std

                # Blend 40% Structural BPM (Usage-Efficiency & SMOE) + 60% 5-Season Learned SPM
                for pid in all_pids:
                    l_o = (spm_o_raw[pid] - lo_mean) * lo_scale
                    l_d = (spm_d_raw[pid] - ld_mean) * ld_scale
                    s_o = struct_off_map.get(pid, -0.8)
                    s_d = struct_def_map.get(pid, -0.4)
                    hybrid_off_prior[pid] = 0.40 * s_o + 0.60 * l_o
                    hybrid_def_prior[pid] = 0.35 * s_d + 0.65 * l_d

            # Stage 3: Exact Empirical-Bayes Prior-Anchored Split O/D RAPM over 5 seasons
            beta_prior = np.zeros(2 * n_p + 2, dtype=float)
            for i, pid in enumerate(players_rapm):
                beta_prior[i] = hybrid_off_prior.get(pid, 0.0)
                beta_prior[n_p + i] = hybrid_def_prior.get(pid, 0.0)
            beta_prior[2 * n_p] = sol_uninf[2 * n_p]
            beta_prior[2 * n_p + 1] = sol_uninf[2 * n_p + 1]

            y_resid = y_raw - (x_unw @ beta_prior)
            yw_resid = sqrt_w * y_resid

            # Scale empirical-Bayes ridge penalties for 5-season cumulative weighted possessions
            lam_off = 8500.0
            lam_def = 11500.0
            def_scale = float(np.sqrt(lam_off / lam_def))
            col_scales = np.ones(2 * n_p + 2, dtype=float)
            col_scales[n_p : 2 * n_p] = def_scale
            xw_scaled = xw @ sparse.diags(col_scales)

            delta_scaled = lsqr(xw_scaled, yw_resid, damp=float(np.sqrt(lam_off)), atol=1e-7, btol=1e-7)[0]
            delta = delta_scaled * col_scales

            for i, pid in enumerate(players_rapm):
                rapm_off_adj[pid] = float(delta[i])
                rapm_def_adj[pid] = float(delta[n_p + i])

        # Assemble final current-season ratings
        pids = sorted(cur_season_rows.keys())
        n = len(pids)
        minutes = np.array([cur_season_rows[pid]["minutes"] for pid in pids], dtype=float)
        gp = np.array([cur_season_rows[pid]["gp"] for pid in pids], dtype=float)
        mpg = minutes / np.maximum(gp, 1.0)
        s36 = 36.0 / np.maximum(minutes, 1.0)

        off_raw = np.array(
            [
                hybrid_off_prior.get(pid, 0.0)
                + rapm_off_adj.get(pid, 0.0)
                + (_empirical_age_drift(cur_season_rows[pid]["age"])[0] if self.apply_age_drift else 0.0)
                for pid in pids
            ],
            dtype=float,
        )
        def_raw = np.array(
            [
                hybrid_def_prior.get(pid, 0.0)
                + rapm_def_adj.get(pid, 0.0)
                + (_empirical_age_drift(cur_season_rows[pid]["age"])[1] if self.apply_age_drift else 0.0)
                for pid in pids
            ],
            dtype=float,
        )
        box_prior = np.array([hybrid_off_prior.get(pid, 0.0) + hybrid_def_prior.get(pid, 0.0) for pid in pids], dtype=float)
        rapm_delta = np.array([rapm_off_adj.get(pid, 0.0) + rapm_def_adj.get(pid, 0.0) for pid in pids], dtype=float)

        off_impact = off_raw - float(np.average(off_raw, weights=minutes))
        def_impact = def_raw - float(np.average(def_raw, weights=minutes))
        total_impact = off_impact + def_impact

        ts_arr = np.array([cur_season_rows[pid]["ts_pct"] for pid in pids], dtype=float)
        usg_arr = np.array([cur_season_rows[pid]["usg_pct"] for pid in pids], dtype=float)
        pace_arr = np.array([cur_season_rows[pid]["team_pace"] for pid in pids], dtype=float)
        poss_played = minutes * pace_arr / 48.0
        ewins = ((total_impact - (-2.2)) * poss_played / 100.0) / 27.5

        min_thresh = min(150.0, float(np.percentile(minutes, 25)))
        ref_mask = minutes >= min_thresh
        if int(np.sum(ref_mask)) < 20:
            ref_mask = np.ones(n, dtype=bool)

        ref_total = total_impact[ref_mask]
        ref_off = off_impact[ref_mask]
        ref_def = def_impact[ref_mask]
        ref_ts = ts_arr[ref_mask]
        ref_usg = usg_arr[ref_mask]

        as_of = date.today().isoformat()
        out_rows = []
        for i, pid in enumerate(pids):
            rec = cur_season_rows[pid]
            fg3a_rate = rec["fg3a"] / max(1.0, rec["fga"])
            out_rows.append(
                (
                    season,
                    self.model_version,
                    as_of,
                    pid,
                    rec["team_id"],
                    rec["position"],
                    round(rec["age"], 1) if rec["age"] is not None else None,
                    rec["gp"],
                    round(float(minutes[i]), 1),
                    round(float(mpg[i]), 1),
                    round(float(off_impact[i]), 2),
                    round(float(def_impact[i]), 2),
                    round(float(total_impact[i]), 2),
                    round(float(ewins[i]), 2),
                    round(float(box_prior[i]), 2),
                    round(float(rapm_delta[i]), 2),
                    round(float(rec["pts"] * s36[i]), 1),
                    round(float(rec["reb"] * s36[i]), 1),
                    round(float(rec["ast"] * s36[i]), 1),
                    round(float(rec["stl"] * s36[i]), 1),
                    round(float(rec["blk"] * s36[i]), 1),
                    round(float(rec["tov"] * s36[i]), 1),
                    round(float(ts_arr[i]), 4),
                    round(float(usg_arr[i]), 4),
                    round(float(fg3a_rate), 4),
                    round(float(percentileofscore(ref_total, total_impact[i], kind="rank")), 1),
                    round(float(percentileofscore(ref_off, off_impact[i], kind="rank")), 1),
                    round(float(percentileofscore(ref_def, def_impact[i], kind="rank")), 1),
                    round(float(percentileofscore(ref_ts, ts_arr[i], kind="rank")), 1),
                    round(float(percentileofscore(ref_usg, usg_arr[i], kind="rank")), 1),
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


class ProjectedRAPMv3Model(HybridRAPMv3Model):
    """`proj_v3`: Forward-looking impact projection adding empirical NBA aging-curve drift."""

    model_version = "proj_v3"
    apply_age_drift = True
