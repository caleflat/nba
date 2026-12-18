"""Orchestrates player impact models (`rapm_v2` + `baseline_v1`), team ratings, and game predictions."""

from __future__ import annotations

from pathlib import Path

from nba_core.config import settings
from nba_core.db import export_parquet_snapshots, get_connection, init_schema
from nba_core.models.baseline_impact import BaselineImpactModel
from nba_core.models.rapm_v2 import PriorInformedRAPMModel
from nba_core.models.rapm_v3 import HybridRAPMv3Model, ProjectedRAPMv3Model
from nba_core.models.team_and_games import compute_team_ratings_and_predictions


def run_all_models(
    seasons: list[str] | None = None,
    db_path: Path | None = None,
) -> dict[str, dict[str, int]]:
    init_schema(db_path)
    models = [BaselineImpactModel(), PriorInformedRAPMModel(), HybridRAPMv3Model(), ProjectedRAPMv3Model()]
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
            season_summary: dict[str, int] = {}
            for model in models:
                count = model.fit_and_write(conn, season)
                season_summary[f"players_{model.model_version}"] = count
                tg_counts = compute_team_ratings_and_predictions(
                    conn, season, model_version=model.model_version
                )
                season_summary["team_ratings"] = tg_counts["teams"]
                season_summary["game_predictions"] = tg_counts["games"]
            # Backward-compatible summary key
            season_summary["player_ratings"] = season_summary.get(
                f"players_{settings.default_model_version}",
                season_summary.get("players_baseline_v1", 0),
            )
            summary[season] = season_summary

    export_parquet_snapshots(db_path)
    return summary
