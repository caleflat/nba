"""The publish check must notice any season losing data."""

from __future__ import annotations

from pathlib import Path

from nba_core.db import init_schema
from nba_core.pipeline.verify import FINAL_GAMES, SEASON_TABLES, find_problems, season_counts


def test_verify_compares_each_season_with_the_previous_database() -> None:
    seasons = [f"20{y}-{y + 1}" for y in range(22, 27)]
    old = {t: dict.fromkeys(seasons, 1000) for t in (*SEASON_TABLES, FINAL_GAMES)}
    for table in ("fact_team_season_stats", "mart_team_ratings"):
        old[table] = dict.fromkeys(seasons, 30)
    assert find_problems(old, old) == []

    new = {t: dict(c) for t, c in old.items()}
    new["fact_shots"]["2023-24"] = 960  # Small shifts are fine
    new[FINAL_GAMES]["2026-27"] = 999  # A lost final is not
    assert find_problems(new, old) == ["2026-27: final games dropped from 1000 to 999"]

    new["fact_shots"]["2023-24"] = 100
    assert len(find_problems(new, old)) == 2


def test_season_counts_reads_every_table(tmp_path: Path) -> None:
    init_schema(tmp_path / "t.duckdb")
    assert set(season_counts(tmp_path / "t.duckdb")) == {*SEASON_TABLES, FINAL_GAMES}
