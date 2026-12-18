"""CLI entry point for live NBA data ingestion."""

from __future__ import annotations

import argparse
import logging

from nba_core.config import settings
from nba_core.models.runner import run_all_models
from nba_core.pipeline.ingest import run_live_ingestion


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest NBA data from nba_api & NBA CDN into DuckDB.")
    parser.add_argument(
        "--seasons",
        nargs="+",
        default=settings.default_seasons,
        help="Seasons to ingest, e.g. 2025-26 2026-27",
    )
    parser.add_argument("--no-shots", action="store_true", help="Skip shot chart ingestion")
    parser.add_argument("--pbp-games", type=int, default=10, help="Number of recent games per season to pull PBP")
    parser.add_argument("--no-model", action="store_true", help="Skip recomputing ratings and predictions")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    summary = run_live_ingestion(
        seasons=args.seasons,
        include_shots=not args.no_shots,
        pbp_games=args.pbp_games,
    )
    print("Ingestion summary:", summary)

    if not args.no_model:
        model_summary = run_all_models(seasons=args.seasons)
        print("Modeling summary:", model_summary)


if __name__ == "__main__":
    main()
