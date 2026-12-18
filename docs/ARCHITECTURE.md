# Architecture & Modeling Notes

## Data & Serving Flow

1. **Ingestion (`python/src/nba_core/pipeline/`)**
   - `make ingest` pulls regular-season player stats, team stats, completed games, upcoming schedule (via NBA CDN), 2/3/5-man lineups, shot coordinates, and recent play-by-play into `data/nba.duckdb` and exports portable Parquet snapshots to `data/processed/`.
   - `make seed` generates a deterministic two-season dataset (`2025-26` + `2026-27`) with all 30 teams, 300 players, 1,600+ games (including upcoming schedule), 900 lineups, ~24k shot chart coordinates, and PBP/stints for instant offline development and automated tests.

2. **Modeling Engine (`python/src/nba_core/models/`)**
   - **`baseline_v1` (`baseline_impact.py`)**: Blends a minutes-weighted per-36 box-score prior (efficiency-adjusted scoring, playmaking, rebounding, stocks, turnovers) with team-relative on/off differential shrunk via empirical Bayes (`minutes / (minutes + 750)`). Writes league-wide percentiles (`pct_total`, `pct_off`, `pct_def`, `pct_ts`, `pct_usg`) and `ewins` into `mart_player_ratings`.
   - **Team Ratings & Game Predictions (`team_and_games.py`)**: Fits a ridge-regularized least-squares model over completed game margins to compute true Strength of Schedule (`sos`) and opponent-adjusted efficiency (`adj_off_rtg`, `adj_def_rtg`, `adj_net_rtg`). Predicts spreads, O/U totals, and win probabilities with home-court advantage (+2.3 pts) and back-to-back rest adjustments (-1.35 pts).

3. **Adding Your Custom Impact Model (Phase 3)**
   - Implement `PlayerImpactModel` from `nba_core.models.base` with a new `model_version` (e.g., `"custom_rapm_v2"`).
   - Start from `fit_stint_rapm()` in `python/src/nba_core/models/rapm_stub.py`, which builds a possession-weighted sparse design matrix directly from `fact_lineup_stints` and solves ridge regression via `scipy.sparse.linalg.lsqr`.
   - Write outputs into `mart_player_ratings` under the new `model_version` to compare against `baseline_v1` directly in the UI and backtest against `fact_games` outcomes.

4. **API & Web App**
   - FastAPI (`python/src/nba_core/api/main.py`) queries `data/nba.duckdb` in read-only mode on `:8000`.
   - Next.js (`web/`) proxies `/api/*` to `:8000` in development and serves the five analytics views (`/`, `/teams`, `/games`, `/lineups`, `/shots`) with first-class light and dark modes.
