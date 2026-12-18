"""Unit tests for PBP stint parsing, baseline impact ratings, team ratings, and RAPM starter."""

from __future__ import annotations

from pathlib import Path

from nba_core.db import get_connection
from nba_core.models.rapm_stub import fit_stint_rapm
from nba_core.models.runner import run_all_models
from nba_core.pipeline.pbp_stints import (
    build_stints_from_lineup_events,
    in_game_home_win_prob,
    parse_clock_to_seconds_remaining,
    period_and_clock_to_elapsed,
)
from nba_core.pipeline.seed import seed_database


def test_clock_and_win_prob_behavior() -> None:
    assert parse_clock_to_seconds_remaining("PT10M30.00S") == 630.0
    assert parse_clock_to_seconds_remaining("02:15") == 135.0
    assert period_and_clock_to_elapsed(1, "12:00") == 0.0
    assert period_and_clock_to_elapsed(4, "00:00") == 2880.0

    wp_tie = in_game_home_win_prob(50, 50, 1440.0, pregame_home_margin=0.0)
    wp_big_lead = in_game_home_win_prob(108, 92, 2760.0, pregame_home_margin=0.0)
    wp_big_deficit = in_game_home_win_prob(88, 106, 2760.0, pregame_home_margin=0.0)

    assert 0.49 <= wp_tie <= 0.51
    assert wp_big_lead > 0.95
    assert wp_big_deficit < 0.05


def test_stint_builder_conserves_points_and_possessions() -> None:
    events = [
        {"seconds_elapsed": 0.0, "home_lineup": [1, 2, 3, 4, 5], "away_lineup": [6, 7, 8, 9, 10], "home_score": 0, "away_score": 0, "ends_possession": False},
        {"seconds_elapsed": 24.0, "home_lineup": [1, 2, 3, 4, 5], "away_lineup": [6, 7, 8, 9, 10], "home_score": 3, "away_score": 0, "ends_possession": True},
        {"seconds_elapsed": 48.0, "home_lineup": [1, 2, 3, 4, 5], "away_lineup": [6, 7, 8, 9, 10], "home_score": 3, "away_score": 2, "ends_possession": True},
        {"seconds_elapsed": 72.0, "home_lineup": [1, 2, 3, 4, 11], "away_lineup": [6, 7, 8, 9, 10], "home_score": 5, "away_score": 2, "ends_possession": True},
        {"seconds_elapsed": 96.0, "home_lineup": [1, 2, 3, 4, 11], "away_lineup": [6, 7, 8, 9, 10], "home_score": 5, "away_score": 5, "ends_possession": True},
    ]
    stints = build_stints_from_lineup_events(
        season="2026-27",
        game_id="0022600001",
        game_date="2026-12-18",
        home_team_id=1610612760,
        away_team_id=1610612738,
        events=events,
    )
    assert len(stints) == 2
    assert sum(s.home_pts for s in stints) == 5
    assert sum(s.away_pts for s in stints) == 5
    assert sum(s.seconds for s in stints) == 96.0


def test_seed_models_and_rapm_solver(tmp_path: Path) -> None:
    db_file = tmp_path / "test_nba.duckdb"
    counts = seed_database(db_path=db_file, seed=7)
    assert counts["teams"] == 30
    assert counts["players"] == 300

    model_summary = run_all_models(seasons=["2025-26", "2026-27"], db_path=db_file)
    assert model_summary["2025-26"]["team_ratings"] == 30
    assert model_summary["2026-27"]["player_ratings"] == 300

    with get_connection(db_file, read_only=True) as conn:
        # Percentiles bounded [0, 100]
        bounds = conn.execute(
            "SELECT MIN(pct_total), MAX(pct_total), MIN(total_impact), MAX(total_impact) FROM mart_player_ratings"
        ).fetchone()
        assert 0.0 <= bounds[0] <= 100.0
        assert 0.0 <= bounds[1] <= 100.0
        assert bounds[3] > 3.0

        # Game win probabilities strictly in (0, 1) and sum to 1
        bad_probs = conn.execute(
            """
            SELECT COUNT(*) FROM mart_game_predictions
            WHERE home_win_prob <= 0 OR home_win_prob >= 1
               OR ABS((home_win_prob + away_win_prob) - 1.0) > 0.001
            """
        ).fetchone()[0]
        assert bad_probs == 0

        # Phase 3 sparse RAPM solver runs cleanly on fact_lineup_stints
        rapm = fit_stint_rapm(conn, "2026-27")
        assert len(rapm) > 0
