"""Prior-Informed Multi-Season RAPM + Learned Statistical Plus-Minus (`rapm_v2`).

Implements the core three-stage methodology used by modern NBA impact metrics (EPM / DARKO):
1. Multi-season possession- and recency-weighted split Offensive/Defensive RAPM over
   `fact_lineup_stints` (using only seasons <= target season to avoid future leakage).
2. Data-driven Statistical Plus-Minus (SPM) priors trained via weighted Ridge regression
   against multi-season O-RAPM and D-RAPM using volume, usage x efficiency interactions,
   creation, 3PT gravity, stocks, minutes/role, and position indicators.
3. Prior-Informed Bayesian RAPM: solves
       min_beta || W^(1/2) (X beta - y) ||^2 + lambda || beta - beta_SPM ||^2
   via change of variables delta = beta - beta_SPM, anchoring players returning from injury
   or with smaller stint samples to their learned SPM + decayed multi-season track record
   while letting true 5-on-5 on-court impact shine through cleanly.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

import duckdb
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import lsqr
from scipy.stats import percentileofscore

from nba_core.models.base import PlayerImpactModel

# Exponential season recency weights for 3-season rolling window (lag 0, 1, 2)
SEASON_DECAY = {0: 1.0, 1: 0.55, 2: 0.30}


def _season_start_year(season: str) -> int:
    try:
        return int(season.split("-")[0])
    except Exception:
        return 0


def _build_split_rapm_matrices(
    stints: list[tuple],
    target_year: int,
    *,
    max_lag: int = 2,
    season_decay: dict[int, float] | None = None,
) -> tuple[list[int], dict[int, int], sparse.csr_matrix, np.ndarray, np.ndarray, dict[int, float]]:
    """Construct split Offensive/Defensive RAPM sparse matrix and possession-weighted target.

    Columns layout:
      [0 .. n_players-1]           -> Offensive impact per 100 poss (+ = better offense)
      [n_players .. 2*n_players-1] -> Defensive impact per 100 poss (+ = better defense, fewer pts allowed)
      [2*n_players]                -> Home offense intercept
      [2*n_players + 1]            -> Away offense intercept
    """
    decay_map = season_decay or SEASON_DECAY
    parsed: list[tuple[list[int], list[int], float, float, float, float]] = []
    player_set: set[int] = set()
    total_pts = 0.0
    total_poss_both = 0.0

    for s_season, h_str, a_str, poss, h_pts, a_pts in stints:
        lag = target_year - _season_start_year(str(s_season))
        if lag < 0 or lag > max_lag:
            continue
        w_season = decay_map.get(lag, 0.15)
        h_ids = [int(x) for x in str(h_str).split(",") if x]
        a_ids = [int(x) for x in str(a_str).split(",") if x]
        if len(h_ids) != 5 or len(a_ids) != 5:
            continue
        p_val = float(poss)
        if p_val <= 0.0:
            continue
        player_set.update(h_ids)
        player_set.update(a_ids)
        hp = float(h_pts)
        ap = float(a_pts)
        total_pts += hp + ap
        total_poss_both += 2.0 * p_val
        parsed.append((h_ids, a_ids, p_val, w_season, hp, ap))

    if not parsed:
        return [], {}, sparse.csr_matrix((0, 0)), np.array([]), np.array([]), {}

    lg_ortg = 100.0 * total_pts / max(1.0, total_poss_both)
    players = sorted(player_set)
    n_p = len(players)
    p_idx = {pid: i for i, pid in enumerate(players)}
    eff_poss: dict[int, float] = defaultdict(float)

    n_rows = 2 * len(parsed)
    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    y = np.zeros(n_rows, dtype=float)
    sqrt_w = np.zeros(n_rows, dtype=float)

    home_int_col = 2 * n_p
    away_int_col = 2 * n_p + 1

    for i, (h_ids, a_ids, poss, w_season, h_pts, a_pts) in enumerate(parsed):
        w_eff = poss * w_season
        sw = float(np.sqrt(w_eff))

        for pid in h_ids:
            eff_poss[pid] += w_eff
        for pid in a_ids:
            eff_poss[pid] += w_eff

        # Row 2*i: Home Offense vs Away Defense
        r_h = 2 * i
        sqrt_w[r_h] = sw
        # Clamp extreme 1-possession outlier rates slightly for stability
        y_h = float(np.clip(100.0 * h_pts / poss, 0.0, 300.0)) - lg_ortg
        y[r_h] = y_h

        rows.append(r_h)
        cols.append(home_int_col)
        vals.append(1.0)
        for pid in h_ids:
            rows.append(r_h)
            cols.append(p_idx[pid])
            vals.append(1.0)
        for pid in a_ids:
            rows.append(r_h)
            cols.append(n_p + p_idx[pid])
            vals.append(-1.0)

        # Row 2*i + 1: Away Offense vs Home Defense
        r_a = 2 * i + 1
        sqrt_w[r_a] = sw
        y_a = float(np.clip(100.0 * a_pts / poss, 0.0, 300.0)) - lg_ortg
        y[r_a] = y_a

        rows.append(r_a)
        cols.append(away_int_col)
        vals.append(1.0)
        for pid in a_ids:
            rows.append(r_a)
            cols.append(p_idx[pid])
            vals.append(1.0)
        for pid in h_ids:
            rows.append(r_a)
            cols.append(n_p + p_idx[pid])
            vals.append(-1.0)

    x_unweighted = sparse.csr_matrix((vals, (rows, cols)), shape=(n_rows, 2 * n_p + 2))
    return players, p_idx, x_unweighted, y, sqrt_w, dict(eff_poss)


def _extract_box_feature_vector(row: dict, lg_ts: float) -> np.ndarray:
    """Build rich basketball feature vector for Statistical Plus-Minus (SPM) regression."""
    mins = max(1.0, row["minutes"])
    gp = max(1, row["gp"])
    mpg = mins / gp
    s36 = 36.0 / mins

    pts36 = row["pts"] * s36
    oreb36 = row["oreb"] * s36
    dreb36 = row["dreb"] * s36
    ast36 = row["ast"] * s36
    stl36 = row["stl"] * s36
    blk36 = row["blk"] * s36
    tov36 = row["tov"] * s36
    pf36 = row["pf"] * s36
    fga36 = row["fga"] * s36
    fg3m36 = row["fg3m"] * s36
    fta36 = row["fta"] * s36

    ts = float(np.clip(row["ts_pct"], 0.38, 0.76))
    usg = float(np.clip(row["usg_pct"], 0.07, 0.42))
    fg3a_rate = row["fg3a"] / max(1.0, row["fga"])
    fta_rate = row["fta"] / max(1.0, row["fga"])
    tsa36 = fga36 + 0.44 * fta36

    # Key non-linear basketball interactions:
    # 1. Points added above average efficiency (volume x TS delta)
    pts_above_avg = (ts - lg_ts) * tsa36 * 2.0
    # 2. High-usage creation efficiency (prevents low-usage rim runners from dominating stars)
    usg_x_ts = usg * (ts - lg_ts) * 100.0
    # 3. Creation volume (USG x AST/36)
    creation = usg * ast36
    # 4. Ball security (AST / (TOV + 1))
    ast_to_tov = ast36 / (tov36 + 1.0)

    pos = str(row["position"] or "F").upper()
    is_g = 1.0 if "G" in pos else 0.0
    is_c = 1.0 if "C" in pos else 0.0
    # Position-adjusted stocks (blocks mean more on wings; assists mean more on bigs)
    big_ast = ast36 * is_c
    wing_blk = blk36 * (1.0 - is_c)

    return np.array(
        [
            mpg,
            usg * 100.0,
            pts36,
            pts_above_avg,
            usg_x_ts,
            ast36,
            creation,
            ast_to_tov,
            tov36,
            fg3m36,
            fg3a_rate * 100.0,
            fta_rate * 100.0,
            oreb36,
            dreb36,
            stl36,
            blk36,
            pf36,
            is_g,
            is_c,
            big_ast,
            wing_blk,
        ],
        dtype=float,
    )


def _fit_weighted_ridge(x: np.ndarray, y: np.ndarray, weights: np.ndarray, alpha: float) -> tuple[np.ndarray, float, np.ndarray, np.ndarray]:
    """Standardize X (weighted), fit weighted ridge regression, and return (coef, intercept, mean, std)."""
    w = np.maximum(weights, 1e-6)
    w_norm = w / np.sum(w)
    mean = np.sum(x * w_norm[:, None], axis=0)
    var = np.sum(((x - mean) ** 2) * w_norm[:, None], axis=0)
    std = np.maximum(np.sqrt(var), 1e-6)
    xz = (x - mean) / std

    y_mean = float(np.sum(y * w_norm))
    yc = y - y_mean

    sw = np.sqrt(w)
    xw = xz * sw[:, None]
    yw = yc * sw

    n_feat = xz.shape[1]
    a_mat = xw.T @ xw + alpha * np.sum(w) * np.eye(n_feat)
    b_vec = xw.T @ yw
    coef = np.linalg.solve(a_mat, b_vec)
    return coef, y_mean, mean, std


def _predict_ridge(x: np.ndarray, coef: np.ndarray, intercept: float, mean: np.ndarray, std: np.ndarray) -> np.ndarray:
    return intercept + ((x - mean) / std) @ coef


class PriorInformedRAPMModel(PlayerImpactModel):
    """3-Season Prior-Informed Bayesian RAPM + Learned Statistical Plus-Minus (`rapm_v2`)."""

    model_version = "rapm_v2"

    def fit_and_write(self, conn: duckdb.DuckDBPyConnection, season: str) -> int:
        target_year = _season_start_year(season)
        valid_seasons = [
            str(r[0])
            for r in conn.execute(
                "SELECT DISTINCT season FROM fact_player_season_stats ORDER BY season"
            ).fetchall()
            if 0 <= (target_year - _season_start_year(str(r[0]))) <= 2
        ]
        if season not in valid_seasons:
            return 0

        # 1. Load player season box stats across the rolling 3-season window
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

        # Organize per-season and multi-season decayed aggregates
        cur_season_rows: dict[int, dict] = {}
        multi_agg: dict[int, dict] = {}
        lg_ts_num = 0.0
        lg_ts_den = 0.0

        for r in stat_rows:
            s = str(r[0])
            pid = int(r[1])
            lag = target_year - _season_start_year(s)
            w_s = SEASON_DECAY.get(lag, 0.25)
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
            if s == season:
                cur_season_rows[pid] = rec
                lg_ts_num += rec["ts_pct"] * rec["minutes"]
                lg_ts_den += rec["minutes"]

            ma = multi_agg.get(pid)
            if ma is None:
                ma = {
                    "player_id": pid,
                    "position": rec["position"],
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
                multi_agg[pid] = ma

            if s == season:
                ma["position"] = rec["position"]
            ma["gp"] += rec["gp"] * w_s
            ma["minutes"] += rec["minutes"] * w_s
            for k in ("pts", "reb", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf", "fga", "fg3m", "fg3a", "fta"):
                ma[k] += rec[k] * w_s
            ma["usg_weighted"] += rec["usg_pct"] * rec["minutes"] * w_s

        if not cur_season_rows:
            return 0

        lg_ts = lg_ts_num / max(1.0, lg_ts_den)

        # Finalize multi-season decayed feature dicts
        for ma in multi_agg.values():
            tsa = ma["fga"] + 0.44 * ma["fta"]
            ma["ts_pct"] = ma["pts"] / (2.0 * tsa) if tsa > 0 else lg_ts
            ma["usg_pct"] = ma["usg_weighted"] / max(1.0, ma["minutes"])

        # 2. Load 5-on-5 stints across the rolling 3-season window and fit uninformed O/D RAPM
        stint_rows = conn.execute(
            f"""
            SELECT season, home_player_ids, away_player_ids, possessions, home_pts, away_pts
            FROM fact_lineup_stints
            WHERE season IN ({placeholders}) AND possessions > 0
            """,
            valid_seasons,
        ).fetchall()

        players_rapm, p_idx, x_unw, y_raw, sqrt_w, eff_poss = _build_split_rapm_matrices(
            stint_rows, target_year
        )

        # Fallback if stints are too sparse (e.g. tiny synthetic test fixture)
        has_rich_stints = len(players_rapm) >= 40 and x_unw.shape[0] >= 200
        spm_off_map: dict[int, float] = {}
        spm_def_map: dict[int, float] = {}
        rapm_off_adj: dict[int, float] = {}
        rapm_def_adj: dict[int, float] = {}

        if has_rich_stints:
            n_p = len(players_rapm)
            w_diag = sparse.diags(sqrt_w)
            xw = w_diag @ x_unw
            yw = sqrt_w * y_raw

            # Stage 1: Uninformed split O/D RAPM (heavily regularized so SPM learns clean signal)
            sol_uninf = lsqr(xw, yw, damp=float(np.sqrt(4000.0)), atol=1e-7, btol=1e-7)[0]
            uninf_off = sol_uninf[:n_p]
            uninf_def = sol_uninf[n_p : 2 * n_p]

            # Center uninformed RAPM by possession weight
            p_weights = np.array([eff_poss.get(pid, 1.0) for pid in players_rapm], dtype=float)
            uninf_off = uninf_off - float(np.average(uninf_off, weights=p_weights))
            uninf_def = uninf_def - float(np.average(uninf_def, weights=p_weights))

            # Stage 2: Fit Data-Driven SPM (O-SPM & D-SPM) predicting uninformed RAPM
            train_x = []
            train_yo = []
            train_yd = []
            train_w = []
            for i, pid in enumerate(players_rapm):
                ma = multi_agg.get(pid)
                if not ma or ma["minutes"] < 150.0 or eff_poss.get(pid, 0.0) < 200.0:
                    continue
                train_x.append(_extract_box_feature_vector(ma, lg_ts))
                train_yo.append(uninf_off[i])
                train_yd.append(uninf_def[i])
                train_w.append(min(eff_poss[pid], 5000.0))

            if len(train_x) >= 35:
                x_tr = np.vstack(train_x)
                yo_tr = np.array(train_yo, dtype=float)
                yd_tr = np.array(train_yd, dtype=float)
                w_tr = np.array(train_w, dtype=float)

                # Fit regularized linear SPM models (learned weights, not hand-guessed!)
                o_coef, o_int, o_mean, o_std = _fit_weighted_ridge(x_tr, yo_tr, w_tr, alpha=0.35)
                d_coef, d_int, d_mean, d_std = _fit_weighted_ridge(x_tr, yd_tr, w_tr, alpha=0.55)

                # Predict blended SPM for every player in the stint matrix + current season
                all_pids = sorted(set(players_rapm) | set(cur_season_rows.keys()))
                for pid in all_pids:
                    ma = multi_agg.get(pid)
                    cur = cur_season_rows.get(pid)
                    if cur and ma:
                        x_cur = _extract_box_feature_vector(cur, lg_ts)[None, :]
                        x_multi = _extract_box_feature_vector(ma, lg_ts)[None, :]
                        o_cur = float(_predict_ridge(x_cur, o_coef, o_int, o_mean, o_std)[0])
                        d_cur = float(_predict_ridge(x_cur, d_coef, d_int, d_mean, d_std)[0])
                        o_mul = float(_predict_ridge(x_multi, o_coef, o_int, o_mean, o_std)[0])
                        d_mul = float(_predict_ridge(x_multi, d_coef, d_int, d_mean, d_std)[0])

                        # Blend current-season SPM with multi-season decayed SPM:
                        # High current minutes -> leans toward current form; small sample -> stabilizes via multi-season!
                        cur_w = cur["minutes"] / (cur["minutes"] + 450.0)
                        o_raw = cur_w * o_cur + (1.0 - cur_w) * o_mul
                        d_raw = cur_w * d_cur + (1.0 - cur_w) * d_mul
                        # Gentle replacement shrinkage for very tiny total career/window samples (< 150 min)
                        sample_shrink = ma["minutes"] / (ma["minutes"] + 120.0)
                        spm_off_map[pid] = o_raw * sample_shrink - 0.9 * (1.0 - sample_shrink)
                        spm_def_map[pid] = d_raw * sample_shrink - 0.5 * (1.0 - sample_shrink)
                    elif ma:
                        x_multi = _extract_box_feature_vector(ma, lg_ts)[None, :]
                        sample_shrink = ma["minutes"] / (ma["minutes"] + 120.0)
                        spm_off_map[pid] = (
                            float(_predict_ridge(x_multi, o_coef, o_int, o_mean, o_std)[0]) * sample_shrink
                            - 0.9 * (1.0 - sample_shrink)
                        )
                        spm_def_map[pid] = (
                            float(_predict_ridge(x_multi, d_coef, d_int, d_mean, d_std)[0]) * sample_shrink
                            - 0.5 * (1.0 - sample_shrink)
                        )
                    else:
                        spm_off_map[pid] = -0.9
                        spm_def_map[pid] = -0.5

                # Scale SPM spread smoothly to standard NBA impact scale (so top stars land ~+6 to +9)
                cur_pids_list = list(cur_season_rows.keys())
                cur_mins_arr = np.array([cur_season_rows[pid]["minutes"] for pid in cur_pids_list])
                o_cur_arr = np.array([spm_off_map[pid] for pid in cur_pids_list])
                d_cur_arr = np.array([spm_def_map[pid] for pid in cur_pids_list])
                o_cur_std = max(0.35, float(np.sqrt(np.average((o_cur_arr - np.average(o_cur_arr, weights=cur_mins_arr)) ** 2, weights=cur_mins_arr))))
                d_cur_std = max(0.25, float(np.sqrt(np.average((d_cur_arr - np.average(d_cur_arr, weights=cur_mins_arr)) ** 2, weights=cur_mins_arr))))
                # Empirical NBA rotation O-impact std ~ 1.75, D-impact std ~ 1.15 pts/100
                o_scale = min(1.85, max(0.85, 1.70 / o_cur_std))
                d_scale = min(1.65, max(0.80, 1.15 / d_cur_std))
                for pid in all_pids:
                    spm_off_map[pid] *= o_scale
                    spm_def_map[pid] *= d_scale

                # Stage 3: Prior-Informed Bayesian RAPM via delta = beta - beta_prior
                beta_prior = np.zeros(2 * n_p + 2, dtype=float)
                for i, pid in enumerate(players_rapm):
                    beta_prior[i] = spm_off_map.get(pid, 0.0)
                    beta_prior[n_p + i] = spm_def_map.get(pid, 0.0)
                beta_prior[2 * n_p] = sol_uninf[2 * n_p]
                beta_prior[2 * n_p + 1] = sol_uninf[2 * n_p + 1]

                # Residual stint outcomes after accounting for all 10 players' SPM priors
                y_resid = y_raw - (x_unw @ beta_prior)
                yw_resid = sqrt_w * y_resid

                # Solve Bayesian ridge update (exact empirical Bayes: sigma_noise^2 / sigma_delta^2;
                # defense regularized tighter than offense since single-player D-RAPM has higher noise)
                lam_off = 7500.0
                lam_def = 12000.0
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

        off_raw = np.array([spm_off_map.get(pid, 0.0) + rapm_off_adj.get(pid, 0.0) for pid in pids], dtype=float)
        def_raw = np.array([spm_def_map.get(pid, 0.0) + rapm_def_adj.get(pid, 0.0) for pid in pids], dtype=float)
        box_prior = np.array([spm_off_map.get(pid, 0.0) + spm_def_map.get(pid, 0.0) for pid in pids], dtype=float)
        rapm_delta = np.array([rapm_off_adj.get(pid, 0.0) + rapm_def_adj.get(pid, 0.0) for pid in pids], dtype=float)

        # Center minutes-weighted mean at 0.0 so 0.0 = average NBA minute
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
