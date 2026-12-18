"""Orchestrates player impact, team ratings, and game predictions across seasons."""

from __future__ import annotations

from pathlib import Path

from nba_core.config import settings
from nba_core.db import export_parquet_snapshots, get_connection, init_schema
from nba_core.models.baseline_impact import BaselineImpactModel
from nba_core.models.team_and_games import compute_team_ratings_and_predictions


def run_all_models(
    seasons: list[str] | None = None,
    db_path: Path | None = None,
) -> dict[str, dict[str, int]]:
    init_schema(db_path)
    impact_model = BaselineImpactModel()
    summary: dict[str, dict[str, int]] = {}

    with get_connection(db_path, read_only=False) as conn:
        if seasons is None:
            found = conn.execute(
                "SELECT DISTINCT season FROM fact_team_season_stats ORDER BY season"
            ).fetchall()
            target_seasons = [str(r[0]) for r in found] or settings.default_seasons
        else:
            target_seasons = seasons

        for season in target_seasons:
            p_count = impact_model.fit_and_write(conn, season)
            tg_counts = compute_team_ratings_and_predictions(
                conn, season, model_version=impact_model.model_version
            )
            summary[season] = {
                "player_ratings": p_count,
                "team_ratings": tg_counts["teams"],
                "game_predictions": tg_counts["games"],
            }

    export_parquet_snapshots(db_path)
    return summary
