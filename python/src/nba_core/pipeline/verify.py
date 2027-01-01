"""Check a refreshed DuckDB before it replaces the published one.

    python -m nba_core.pipeline.verify data/nba.duckdb --previous data/nba.previous.duckdb

Exits with an error if the new database looks incomplete or has lost data in any season.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

# Rebuilding a season from another source shifts these counts a little
MIN_KEPT = 0.95
SEASON_TABLES = (
    "fact_games",
    "fact_shots",
    "fact_lineup_stints",
    "fact_lineups",
    "fact_player_season_stats",
    "fact_team_season_stats",
    "mart_team_ratings",
    "mart_game_predictions",
)
FINAL_GAMES = "final games"


def season_counts(db_path: Path) -> dict[str, dict[str, int]]:
    """Rows per season for each table, plus the number of final games."""
    with duckdb.connect(str(db_path), read_only=True) as conn:
        counts = {
            table: {
                str(season): int(n)
                for season, n in conn.execute(f"SELECT season, COUNT(*) FROM {table} GROUP BY season").fetchall()
            }
            for table in SEASON_TABLES
        }
        counts[FINAL_GAMES] = {
            str(season): int(n)
            for season, n in conn.execute(
                "SELECT season, COUNT(*) FROM fact_games WHERE status = 'final' GROUP BY season"
            ).fetchall()
        }
    return counts


def find_problems(new: dict[str, dict[str, int]], old: dict[str, dict[str, int]] | None = None) -> list[str]:
    problems = []
    if len(new["fact_games"]) < 5:
        problems.append(f"expected at least 5 seasons, got {sorted(new['fact_games'])}")
    for season in new["fact_games"]:
        for table in ("fact_team_season_stats", "mart_team_ratings"):
            if new[table].get(season, 0) != 30:
                problems.append(f"{season}: {table} has {new[table].get(season, 0)} teams, expected 30")

    for table, seasons in (old or {}).items():
        for season, before in seasons.items():
            after = new[table].get(season, 0)
            # A finished game never becomes unfinished
            needed = before if table == FINAL_GAMES else before * MIN_KEPT
            if after < needed:
                problems.append(f"{season}: {table} dropped from {before} to {after}")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("database", type=Path)
    parser.add_argument("--previous", type=Path, help="Database being replaced")
    args = parser.parse_args()

    new = season_counts(args.database)
    for table, seasons in new.items():
        print(f"{table}: {dict(sorted(seasons.items()))}")
    problems = find_problems(new, season_counts(args.previous) if args.previous else None)
    if problems:
        raise SystemExit("Not safe to publish:\n  " + "\n  ".join(problems))
    print("OK to publish")


if __name__ == "__main__":
    main()
