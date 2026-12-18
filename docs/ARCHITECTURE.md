# Architecture & Modeling Notes

## Data & Serving Flow

1. **Ingestion (`python/src/nba_core/pipeline/`)**
   - `make ingest` pulls regular-season player stats, team stats, completed games, upcoming schedule (via NBA CDN), 2/3/5-man lineups, shot coordinates, and recent play-by-play into `data/nba.duckdb` and exports portable Parquet snapshots to `data/processed/`.
   - `make seed` generates a deterministic two-season dataset (`2025-26` + `2026-27`) with all 30 teams, 300 players, 1,600+ games (including upcoming schedule), 900 lineups, ~24k shot chart coordinates, and PBP/stints for instant offline development and automated tests.

2. **Modeling Engine (`python/src/nba_core/models/`)**
   - **`rapm_v3` (Default — `rapm_v3.py`)**: Hybrid Structural-BPM + Learned-SPM + Shot-Making-OE Prior-Informed Bayesian RAPM over `fact_lineup_stints` and `fact_shots`:
     1. Computes **Shot Making Over Expected (SMOE)** and self-creation shot share directly from 500k+ real NBA shots (`fact_shots`), plus the canonical NBA usage-efficiency difficulty curve (~`0.40% TS` per `+1% USG` above 20%).
     2. Blends a historically grounded per-100-possession structural BPM prior (with adaptive injury-aware multi-season decay) with a 3-season data-driven Learned SPM trained on multi-season split O/D RAPM.
     3. Solves the exact empirical-Bayes prior-anchored ridge objective $\min_\beta \|W^{1/2}(X\beta - y)\|^2 + \lambda \|\beta - \beta_{\text{prior}}\|^2$ (`lam_off = 6500`, `lam_def = 10500`).
     4. Out-of-sample `2025-26 → 2026-27` team net-rating backtest: **`r = 0.596` (`R² = 0.356`, RMSE `4.55`)**.
   - **`rapm_v2` (`rapm_v2.py`)**: Pure 3-season Learned-SPM + Prior-Informed Bayesian RAPM (`r = 0.613`, `R² = 0.376`, RMSE `4.48`), selectable in the UI Model switcher for direct comparison.
   - **`baseline_v1` (`baseline_impact.py`)**: Transparent box-score + shrunk team-relative on/off baseline kept alongside `rapm_v2` for live side-by-side comparison in the UI.
   - **Team Ratings & Game Predictions (`team_and_games.py`)**: Fits a ridge-regularized least-squares model over completed game margins to compute true Strength of Schedule (`sos`) and opponent-adjusted efficiency (`adj_off_rtg`, `adj_def_rtg`, `adj_net_rtg`). Predicts spreads, O/U totals, and win probabilities with home-court advantage (+2.3 pts) and back-to-back rest adjustments (-1.35 pts).

3. **Adding Your Custom Impact Model (Phase 3)**
   - Implement `PlayerImpactModel` from `nba_core.models.base` with a new `model_version` (e.g., `"custom_rapm_v2"`).
   - Start from `fit_stint_rapm()` in `python/src/nba_core/models/rapm_stub.py`, which builds a possession-weighted sparse design matrix directly from `fact_lineup_stints` and solves ridge regression via `scipy.sparse.linalg.lsqr`.
   - Write outputs into `mart_player_ratings` under the new `model_version` to compare against `baseline_v1` directly in the UI and backtest against `fact_games` outcomes.

4. **API & Web App**
   - FastAPI (`python/src/nba_core/api/main.py`) queries `data/nba.duckdb` in read-only mode on `:8000`.
   - Next.js (`web/`) proxies `/api/*` to `:8000` in development and serves the five analytics views (`/`, `/teams`, `/games`, `/lineups`, `/shots`) with first-class light and dark modes.
