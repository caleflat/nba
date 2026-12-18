"""CLI entry point for live NBA data ingestion."""

from __future__ import annotations

import argparse
import logging

from nba_core.config import settings
from nba_core.models.runner import run_all_models
from nba_core.pipeline.cdn_ingest import run_cdn_ingestion


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest live NBA data from cdn.nba.com into DuckDB.")
    parser.add_argument(
        "--seasons",
        nargs="+",
        default=settings.default_seasons,
        help="Seasons to ingest, e.g. 2025-26 2026-27",
    )
    parser.add_argument(
        "--prior-pbp-games",
        type=int,
        default=200,
        help="Number of prior-season games to fetch full PBP/shots/stints for (current season always pulls 100%%)",
    )
    parser.add_argument("--full-pbp", action="store_true", help="Pull PBP/shots/stints for every game of prior seasons too")
    parser.add_argument("--no-model", action="store_true", help="Skip recomputing ratings and predictions")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    summary = run_cdn_ingestion(
        seasons=args.seasons,
        prior_pbp_games=args.prior_pbp_games,
        full_pbp=args.full_pbp,
    )
    print("Ingestion summary:", summary)

    if not args.no_model:
        model_summary = run_all_models(seasons=args.seasons)
        print("Modeling summary:", model_summary)


if __name__ == "__main__":
    main()
