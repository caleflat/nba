"""Unit tests for PBP stint parsing, win probability, team ratings, and game predictions."""

from __future__ import annotations

from pathlib import Path

from nba_core.db import get_connection, init_schema
from nba_core.models.runner import run_all_models
from nba_core.models.team_and_games import B2B_PENALTY, compute_team_ratings_and_predictions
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


def test_back_to_backs_come_from_the_schedule(tmp_path: Path) -> None:
    db_file = tmp_path / "t.duckdb"
    init_schema(db_file)
    a, b, c, d = 1, 2, 3, 4
    # Scheduled games arrive with one day's rest and no back-to-backs
    games = [
        ("g1", "2026-12-01", a, b, 100, 100, "final"),
        ("g2", "2026-12-03", c, d, None, None, "scheduled"),  # postponed
        ("g3", "2026-12-04", a, c, 100, 100, "final"),
        ("g4", "2026-12-05", b, a, None, None, "scheduled"),
        ("g5", "2026-12-06", b, d, None, None, "scheduled"),
        ("g6", "2026-12-20", c, d, None, None, "scheduled"),
    ]
    with get_connection(db_file) as conn:
        conn.executemany(
            "INSERT INTO fact_games VALUES (?, '2026-27', ?, ?, ?, ?, ?, ?, 1, 1, FALSE, FALSE)", games
        )
        conn.execute("INSERT INTO fact_games VALUES ('old', '2025-26', '2026-11-30', 1, 2, 9, 8, 'final', 4, 4, FALSE, FALSE)")
        conn.executemany(
            """
            INSERT INTO fact_team_season_stats
                (season, team_id, gp, wins, losses, win_pct, off_rating, def_rating, net_rating, pace)
            VALUES ('2026-27', ?, 1, 0, 1, 0, 110, 110, 0, 100)
            """,
            [[t] for t in (a, b, c, d)],
        )
        compute_team_ratings_and_predictions(conn, "2026-27")
        rest = {
            r[0]: r[1:]
            for r in conn.execute(
                "SELECT game_id, home_rest_days, away_rest_days, home_b2b, away_b2b FROM fact_games"
            ).fetchall()
        }
        margins = dict(
            conn.execute("SELECT game_id, pred_home_margin FROM mart_game_predictions").fetchall()
        )

    assert rest["g1"] == (2, 2, False, False)  # season openers
    assert rest["g3"] == (2, 2, False, False)  # C's postponed game the day before doesn't count
    assert rest["g4"] == (3, 0, False, True)
    assert rest["g5"] == (0, 2, True, False)
    assert rest["g6"] == (5, 5, False, False)  # capped
    assert rest["old"] == (4, 4, False, False)  # other seasons untouched
    # Even teams: B gains when A is on a back-to-back and loses on its own
    assert round(margins["g4"] - margins["g5"], 1) == round(2 * B2B_PENALTY, 1)


def test_predictions_freeze_once_a_game_is_final(tmp_path: Path) -> None:
    db_file = tmp_path / "t.duckdb"
    init_schema(db_file)
    a, b = 1, 2

    def predictions(conn) -> dict[str, tuple]:
        rows = conn.execute("SELECT * FROM mart_game_predictions ORDER BY game_id").fetchall()
        return {r[0]: r[1:] for r in rows}

    with get_connection(db_file) as conn:
        conn.executemany(
            "INSERT INTO fact_games VALUES (?, '2026-27', ?, ?, ?, NULL, NULL, 'scheduled', 1, 1, FALSE, FALSE)",
            [("g1", "2026-12-01", a, b), ("g2", "2026-12-04", b, a)],
        )
        conn.executemany(
            """
            INSERT INTO fact_team_season_stats
                (season, team_id, gp, wins, losses, win_pct, off_rating, def_rating, net_rating, pace)
            VALUES ('2026-27', ?, 1, 0, 1, 0, 110, 110, 0, 100)
            """,
            [[a], [b]],
        )
        compute_team_ratings_and_predictions(conn, "2026-27")
        pregame = predictions(conn)

        # A wins big, so its rating climbs before the next run
        conn.execute("UPDATE fact_games SET status = 'final', home_score = 140, away_score = 90 WHERE game_id = 'g1'")
        conn.execute("UPDATE fact_team_season_stats SET off_rating = 130, net_rating = 20 WHERE team_id = ?", [a])
        # Never predicted before it was played: filled in once
        conn.execute(
            "INSERT INTO fact_games VALUES ('g0', '2026-27', '2026-11-28', 1, 2, 99, 98, 'final', 1, 1, FALSE, FALSE)"
        )
        compute_team_ratings_and_predictions(conn, "2026-27")
        after = predictions(conn)

        # Season over: every game is frozen
        conn.execute("UPDATE fact_games SET status = 'final', home_score = 100, away_score = 99 WHERE game_id = 'g2'")
        conn.execute("UPDATE fact_team_season_stats SET off_rating = 90, net_rating = -20 WHERE team_id = ?", [a])
        compute_team_ratings_and_predictions(conn, "2026-27")
        season_over = predictions(conn)

    assert after["g1"] == pregame["g1"]
    assert after["g2"] != pregame["g2"]
    assert after.keys() == {"g0", "g1", "g2"}
    assert season_over == after
