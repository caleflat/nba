"""Unit tests for PBP stint parsing, win probability, team ratings, and game predictions."""

from __future__ import annotations

from pathlib import Path

from nba_core.db import get_connection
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


def test_seed_team_ratings_and_predictions(tmp_path: Path) -> None:
    db_file = tmp_path / "test_nba.duckdb"
    counts = seed_database(db_path=db_file, seed=7)
    assert counts["teams"] == 30
    assert counts["players"] == 300

    model_summary = run_all_models(seasons=["2025-26", "2026-27"], db_path=db_file)
    assert model_summary["2025-26"]["team_ratings"] == 30
    assert model_summary["2026-27"]["team_ratings"] == 30
    assert model_summary["2026-27"]["game_predictions"] > 0

    with get_connection(db_file, read_only=True) as conn:
        # Game win probabilities strictly in (0, 1) and sum to 1
        bad_probs = conn.execute(
            """
            SELECT COUNT(*) FROM mart_game_predictions
            WHERE home_win_prob <= 0 OR home_win_prob >= 1
               OR ABS((home_win_prob + away_win_prob) - 1.0) > 0.001
            """
        ).fetchone()[0]
        assert bad_probs == 0


def test_espn_shot_coordinate_extraction() -> None:
    from nba_core.pipeline.espn_refresh import _extract_espn_shots

    summary = {
        "header": {
            "competitions": [
                {
                    "competitors": [
                        {"team": {"id": "2", "abbreviation": "BOS"}},
                        {"team": {"id": "13", "abbreviation": "LAL"}},
                    ]
                }
            ]
        },
        "plays": [
            {
                "id": "1",
                "sequenceNumber": "10",
                "shootingPlay": True,
                "scoringPlay": True,
                "scoreValue": 3,
                "text": "Jayson Tatum makes 23-foot three point jumper",
                "period": {"number": 1},
                "clock": {"displayValue": "10:12"},
                "type": {"text": "Jump Shot"},
                "team": {"id": "2"},
                "participants": [{"athlete": {"id": "4065648"}}],
                "coordinate": {"x": 49, "y": 1},
            },
            {
                "id": "2",
                "sequenceNumber": "11",
                "shootingPlay": True,
                "scoringPlay": True,
                "scoreValue": 1,
                "text": "Jayson Tatum makes free throw 1 of 1",
                "period": {"number": 1},
                "clock": {"displayValue": "9:55"},
                "type": {"text": "Free Throw"},
                "team": {"id": "2"},
                "participants": [{"athlete": {"id": "4065648"}}],
                "coordinate": {"x": 25, "y": 15},
            },
        ],
    }

    rows = _extract_espn_shots(
        summary,
        season="2026-27",
        game_id="0022600001",
        game_date="2026-12-18",
        team_id_by_abbr={"BOS": 1610612738, "LAL": 1610612747},
        player_id_by_norm={"jaysontatum": 1628369},
        espn_ath_name_by_id={"4065648": "Jayson Tatum"},
    )
    assert len(rows) == 1  # free throw filtered out
    shot = rows[0]
    assert shot[4] == 1628369
    assert shot[12] == "Right Corner 3"
    assert shot[16] == 240.0
    assert shot[17] == 10.0
    assert shot[18] is True
    assert shot[19] == 3

