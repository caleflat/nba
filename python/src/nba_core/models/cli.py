"""CLI entry point for recomputing ratings and game predictions."""

from __future__ import annotations

import argparse

from nba_core.models.runner import run_all_models


def main() -> None:
    parser = argparse.ArgumentParser(description="Run NBA analytics models and update DuckDB marts.")
    parser.add_argument("--seasons", nargs="+", default=None, help="Seasons to model (default: all ingested)")
    args = parser.parse_args()
    summary = run_all_models(seasons=args.seasons)
    print("Model run summary:", summary)


if __name__ == "__main__":
    main()
