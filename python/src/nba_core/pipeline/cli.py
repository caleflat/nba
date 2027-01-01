"""CLI entry point for live NBA data ingestion."""

from __future__ import annotations

import argparse
import logging

import httpx

from nba_core.config import settings
from nba_core.models.runner import run_all_models
from nba_core.pipeline.cdn_ingest import IncompleteIngestError, run_cdn_ingestion
from nba_core.pipeline.espn_refresh import run_espn_incremental_refresh

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest live NBA data into DuckDB (NBA CDN with ESPN fallback).")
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
    parser.add_argument(
        "--source",
        choices=("auto", "cdn", "espn"),
        default="auto",
        help="Data source: 'auto' tries NBA CDN first and falls back to incremental ESPN refresh on 403",
    )
    parser.add_argument("--no-model", action="store_true", help="Skip recomputing ratings and predictions")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.source == "espn":
        summary = run_espn_incremental_refresh(seasons=args.seasons)
    else:
        try:
            summary = run_cdn_ingestion(
                seasons=args.seasons,
                prior_pbp_games=args.prior_pbp_games,
                full_pbp=args.full_pbp,
            )
        except (httpx.HTTPStatusError, httpx.RequestError) as exc:
            if args.source == "cdn":
                raise
            logger.warning("NBA CDN ingestion unavailable (%s); falling back to ESPN incremental refresh.", exc)
            summary = run_espn_incremental_refresh(seasons=args.seasons)
        except IncompleteIngestError as exc:
            if args.source == "cdn":
                raise
            logger.warning("%s; refreshing those from ESPN instead.", exc)
            summary = {**exc.summary, "espn": run_espn_incremental_refresh(seasons=list(exc.missing))}
    print("Ingestion summary:", summary)

    if not args.no_model:
        model_summary = run_all_models(seasons=args.seasons)
        print("Modeling summary:", model_summary)


if __name__ == "__main__":
    main()
