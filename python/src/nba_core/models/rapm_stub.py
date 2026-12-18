"""Phase 3 starter: Possession-level sparse Ridge RAPM over `fact_lineup_stints`.

This module provides a clean, ready-to-extend foundation for building your custom
Regularized Adjusted Plus-Minus (RAPM) + box-score prior + daily decay model.
"""

from __future__ import annotations

import duckdb
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import lsqr


def fit_stint_rapm(
    conn: duckdb.DuckDBPyConnection,
    season: str,
    *,
    ridge_alpha: float = 2500.0,
) -> dict[int, float]:
    """Fit a possession-weighted ridge regression RAPM over `fact_lineup_stints`.

    Returns a mapping `{player_id: net_rapm_per_100_poss}`.
    """
    stints = conn.execute(
        """
        SELECT home_player_ids, away_player_ids, possessions, home_pts, away_pts
        FROM fact_lineup_stints
        WHERE season = ? AND possessions > 0
        """,
        [season],
    ).fetchall()

    if not stints:
        return {}

    player_set: set[int] = set()
    parsed = []
    for h_str, a_str, poss, h_pts, a_pts in stints:
        h_ids = [int(x) for x in h_str.split(",") if x]
        a_ids = [int(x) for x in a_str.split(",") if x]
        if len(h_ids) != 5 or len(a_ids) != 5:
            continue
        player_set.update(h_ids)
        player_set.update(a_ids)
        parsed.append((h_ids, a_ids, float(poss), float(h_pts - a_pts)))

    if not parsed:
        return {}

    players = sorted(player_set)
    p_idx = {pid: i for i, pid in enumerate(players)}
    n_stints = len(parsed)
    n_players = len(players)

    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    y = np.zeros(n_stints, dtype=float)

    for s_i, (h_ids, a_ids, poss, margin) in enumerate(parsed):
        w = np.sqrt(poss)
        # Home advantage intercept column sits at index n_players
        rows.append(s_i)
        cols.append(n_players)
        vals.append(w)
        for pid in h_ids:
            rows.append(s_i)
            cols.append(p_idx[pid])
            vals.append(w)
        for pid in a_ids:
            rows.append(s_i)
            cols.append(p_idx[pid])
            vals.append(-w)
        y[s_i] = (margin / poss * 100.0) * w

    x_mat = sparse.csr_matrix((vals, (rows, cols)), shape=(n_stints, n_players + 1))
    damp = float(np.sqrt(ridge_alpha))
    sol = lsqr(x_mat, y, damp=damp)[0]
    ratings = sol[:n_players]
    ratings = ratings - float(np.mean(ratings))

    return {pid: round(float(ratings[i]), 3) for i, pid in enumerate(players)}
