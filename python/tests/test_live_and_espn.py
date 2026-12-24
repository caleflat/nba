"""Unit and integration tests for ESPN live parsing, incremental refresh idempotency, and S3 sync."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest

from nba_core.api import live_nba, s3_sync
from nba_core.db import get_connection, init_schema
from nba_core.pipeline import espn_refresh


class _MockResponse:
    def __init__(self, payload: dict[str, Any], status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def json(self) -> dict[str, Any]:
        return self._payload


def test_extract_espn_broadcast_and_odds() -> None:
    assert (
        live_nba._extract_espn_broadcast(
            {
                "broadcasts": [
                    {"market": "home", "names": ["NBC Sports Boston"]},
                    {"market": "national", "names": ["ESPN", "Prime Video", "ABC"]},
                ]
            }
        )
        == "ESPN / Prime Video"
    )
    assert (
        live_nba._extract_espn_broadcast(
            {"broadcasts": [{"market": "other", "names": ["NBA League Pass"]}]}
        )
        == "NBA LP"
    )
    assert live_nba._extract_espn_broadcast({"broadcast": "TNT"}) == "TNT"
    assert live_nba._extract_espn_broadcast({}) is None

    spread, ou = live_nba._extract_espn_odds({"odds": [{"details": "GS -4.5", "overUnder": 228.5}]})
    assert spread == "GSW -4.5"
    assert ou == 228.5

    assert live_nba._extract_espn_odds({"odds": [{"details": "EVEN", "overUnder": "bad"}]}) == (
        "EVEN",
        None,
    )
    assert live_nba._extract_espn_odds({}) == (None, None)


def test_fetch_espn_scoreboard_normalizes_and_resolves_nba_game_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    live_nba._CACHE.clear()
    payload = {
        "day": {"date": "2026-12-20"},
        "events": [
            {
                "id": "401910999",
                "competitions": [
                    {
                        "status": {
                            "period": 0,
                            "displayClock": "0:00",
                            "type": {"state": "pre", "shortDetail": "12/20 - 7:30 PM EST"},
                        },
                        "broadcasts": [{"market": "national", "names": ["Prime Video"]}],
                        "odds": [{"details": "WSH +8.5", "overUnder": 221.5}],
                        "competitors": [
                            {
                                "homeAway": "home",
                                "score": "0",
                                "team": {"abbreviation": "GS", "displayName": "Golden State Warriors"},
                                "records": [{"summary": "18-9"}],
                            },
                            {
                                "homeAway": "away",
                                "score": "0",
                                "team": {"abbreviation": "WSH", "displayName": "Washington Wizards"},
                                "records": [{"summary": "7-20"}],
                            },
                        ],
                    }
                ],
            }
        ],
    }

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get(self, url: str, params=None):
            return _MockResponse(payload)

    monkeypatch.setattr(httpx, "Client", _FakeClient)

    sb = live_nba._fetch_espn_scoreboard(
        "2026-12-20",
        nba_game_lookup={("2026-12-20", "GSW", "WAS"): "0022600412"},
        team_id_by_abbr={"GSW": 1610612744, "WAS": 1610612764},
    )
    assert sb is not None
    assert sb["game_date"] == "2026-12-20"
    assert len(sb["games"]) == 1
    g = sb["games"][0]
    assert g["game_id"] == "0022600412"
    assert g["espn_event_id"] == "401910999"
    assert g["home_abbr"] == "GSW"
    assert g["away_abbr"] == "WAS"
    assert g["home_score"] is None
    assert g["away_score"] is None
    assert g["broadcast"] == "Prime Video"
    assert g["spread"] == "WAS +8.5"
    assert g["over_under"] == 221.5


def test_fetch_espn_boxscore_enriches_pbp_stats_and_extracts_live_shots(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    live_nba._CACHE.clear()
    sb_payload = {
        "events": [
            {
                "id": "401910888",
                "competitions": [
                    {
                        "competitors": [
                            {"homeAway": "home", "team": {"abbreviation": "BOS"}},
                            {"homeAway": "away", "team": {"abbreviation": "LAL"}},
                        ]
                    }
                ],
            }
        ]
    }
    summary_payload = {
        "header": {
            "competitions": [
                {
                    "status": {
                        "period": 4,
                        "displayClock": "0:00",
                        "type": {"state": "post", "shortDetail": "Final"},
                    },
                    "competitors": [
                        {
                            "homeAway": "home",
                            "score": "110",
                            "team": {"id": "2", "abbreviation": "BOS", "displayName": "Boston Celtics"},
                            "linescores": [{"displayValue": "28"}, {"displayValue": "27"}, {"displayValue": "25"}, {"displayValue": "30"}],
                        },
                        {
                            "homeAway": "away",
                            "score": "102",
                            "team": {"id": "13", "abbreviation": "LAL", "displayName": "Los Angeles Lakers"},
                            "linescores": [{"displayValue": "24"}, {"displayValue": "26"}, {"displayValue": "25"}, {"displayValue": "27"}],
                        },
                    ],
                }
            ]
        },
        "gameInfo": {"venue": {"fullName": "TD Garden", "address": {"city": "Boston"}}, "attendance": 19156},
        "boxscore": {
            "teams": [
                {
                    "team": {"abbreviation": "BOS"},
                    "statistics": [
                        {"name": "fieldGoalsMade-fieldGoalsAttempted", "displayValue": "40-82"},
                        {"name": "threePointFieldGoalsMade-threePointFieldGoalsAttempted", "displayValue": "14-35"},
                        {"name": "freeThrowsMade-freeThrowsAttempted", "displayValue": "16-20"},
                        {"name": "totalRebounds", "displayValue": "44"},
                        {"name": "offensiveRebounds", "displayValue": "10"},
                        {"name": "defensiveRebounds", "displayValue": "34"},
                        {"name": "assists", "displayValue": "25"},
                        {"name": "steals", "displayValue": "8"},
                        {"name": "blocks", "displayValue": "6"},
                        {"name": "turnovers", "displayValue": "11"},
                        {"name": "fouls", "displayValue": "18"},
                    ],
                },
                {
                    "team": {"abbreviation": "LAL"},
                    "statistics": [
                        {"name": "fieldGoalsMade-fieldGoalsAttempted", "displayValue": "38-85"},
                        {"name": "threePointFieldGoalsMade-threePointFieldGoalsAttempted", "displayValue": "10-30"},
                        {"name": "freeThrowsMade-freeThrowsAttempted", "displayValue": "16-22"},
                        {"name": "totalRebounds", "displayValue": "40"},
                        {"name": "offensiveRebounds", "displayValue": "9"},
                        {"name": "defensiveRebounds", "displayValue": "31"},
                        {"name": "assists", "displayValue": "22"},
                        {"name": "steals", "displayValue": "6"},
                        {"name": "blocks", "displayValue": "4"},
                        {"name": "turnovers", "displayValue": "13"},
                        {"name": "fouls", "displayValue": "19"},
                    ],
                },
            ],
            "players": [
                {
                    "team": {"abbreviation": "BOS"},
                    "statistics": [
                        {
                            "names": ["MIN", "FG", "3PT", "FT", "OREB", "DREB", "REB", "AST", "STL", "BLK", "TO", "PF", "+/-", "PTS"],
                            "athletes": [
                                {
                                    "starter": True,
                                    "athlete": {"id": "5175647", "displayName": "Hugo Gonzalez", "position": {"abbreviation": "G"}},
                                    "stats": ["28", "5-10", "2-5", "0-0", "1", "3", "4", "2", "1", "1", "1", "2", "+8", "12"],
                                }
                            ],
                        }
                    ],
                },
                {"team": {"abbreviation": "LAL"}, "statistics": [{"names": [], "athletes": []}]},
            ],
        },
        "winprobability": [{"playId": "101", "homeWinPercentage": 0.64}],
        "plays": [
            {
                "id": "101",
                "sequenceNumber": "1",
                "period": {"number": 1},
                "clock": {"displayValue": "11:20"},
                "team": {"id": "2"},
                "type": {"text": "Jump Shot"},
                "text": "Hugo Gonzalez makes 25-foot three point jumper (Jayson Tatum assists)",
                "scoringPlay": True,
                "shootingPlay": True,
                "scoreValue": 3,
                "homeScore": 3,
                "awayScore": 0,
                "coordinate": {"x": 25, "y": 25},
                "participants": [{"athlete": {"id": "5175647"}}, {"athlete": {"id": "4065648"}}],
            },
            {
                "id": "102",
                "sequenceNumber": "2",
                "period": {"number": 1},
                "clock": {"displayValue": "10:55"},
                "team": {"id": "13"},
                "type": {"text": "Free Throw - 1 of 1"},
                "text": "LeBron James makes free throw 1 of 1",
                "scoringPlay": True,
                "shootingPlay": True,
                "scoreValue": 1,
                "homeScore": 3,
                "awayScore": 1,
                "coordinate": {"x": 25, "y": 15},
                "participants": [{"athlete": {"id": "1966"}}],
            },
            {
                "id": "103",
                "sequenceNumber": "3",
                "period": {"number": 1},
                "clock": {"displayValue": "10:40"},
                "team": {"id": "2"},
                "type": {"text": "Defensive Rebound"},
                "text": "Hugo Gonzalez defensive rebound",
                "scoringPlay": False,
                "shootingPlay": False,
                "scoreValue": 0,
                "homeScore": 3,
                "awayScore": 1,
                "participants": [{"athlete": {"id": "5175647"}}],
            },
            {
                "id": "104",
                "sequenceNumber": "4",
                "period": {"number": 1},
                "clock": {"displayValue": "10:15"},
                "team": {"id": "13"},
                "type": {"text": "Bad Pass Turnover"},
                "text": "LeBron James bad pass (Derrick White steals)",
                "scoringPlay": False,
                "shootingPlay": False,
                "scoreValue": 0,
                "homeScore": 3,
                "awayScore": 1,
                "participants": [{"athlete": {"id": "1966"}}, {"athlete": {"id": "3078576"}}],
            },
            {
                "id": "105",
                "sequenceNumber": "5",
                "period": {"number": 1},
                "clock": {"displayValue": "10:02"},
                "team": {"id": "2"},
                "type": {"text": "Personal Foul"},
                "text": "Hugo Gonzalez personal foul",
                "scoringPlay": False,
                "shootingPlay": False,
                "scoreValue": 0,
                "homeScore": 3,
                "awayScore": 1,
                "participants": [{"athlete": {"id": "5175647"}}],
            },
        ],
    }

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get(self, url: str, params=None):
            if "scoreboard" in url:
                return _MockResponse(sb_payload)
            return _MockResponse(summary_payload)

    monkeypatch.setattr(httpx, "Client", _FakeClient)

    box = live_nba._fetch_espn_boxscore(
        game_id="0022600888",
        game_date="2026-12-19",
        home_abbr="BOS",
        away_abbr="LAL",
        player_id_by_norm_name={"hugogonzalez": 1642864},
    )
    assert box is not None
    assert box["status"] == "final"
    assert box["home"]["score"] == 110
    assert box["home"]["players"][0]["player_id"] == 1642864  # Mapped accented NBA ID

    pbp = box["live_pbp"]
    assert "(3 PTS · Jayson Tatum 1 AST)" in pbp[0]["description"]
    assert pbp[0]["home_win_prob"] == 0.64
    assert "(1 REB)" in pbp[2]["description"]
    assert "(1 TOV · Derrick White 1 STL)" in pbp[3]["description"]
    assert "(1 PF)" in pbp[4]["description"]

    # Live shots exclude free throws and map ESPN coords to NBA tenths-of-ft
    shots = box["live_shots"]
    assert len(shots) == 1
    assert shots[0]["player_id"] == 1642864
    assert shots[0]["loc_x"] == 0.0
    assert shots[0]["loc_y"] == 250.0
    assert shots[0]["shot_value"] == 3
    assert shots[0]["shot_made"] is True


def test_fetch_live_injuries_dedupes_details_and_respects_disable_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    live_nba._CACHE.clear()
    monkeypatch.setenv("NBA_DISABLE_LIVE_CDN", "1")
    assert live_nba.fetch_live_injuries() == []

    monkeypatch.delenv("NBA_DISABLE_LIVE_CDN", raising=False)
    inj_payload = {
        "injuries": [
            {
                "displayName": "Boston Celtics",
                "injuries": [
                    {
                        "id": "inj-1",
                        "status": "Out",
                        "date": "2026-12-20T14:00Z",
                        "shortComment": "Resting   left knee.",
                        "details": {"side": "Left", "type": "Knee", "detail": "Not Specified", "returnDate": "2026-12-23"},
                        "athlete": {
                            "displayName": "Hugo Gonzalez",
                            "position": {"abbreviation": "SG"},
                            "team": {"abbreviation": "BOS"},
                        },
                    }
                ],
            }
        ]
    }

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get(self, url: str, params=None):
            return _MockResponse(inj_payload)

    monkeypatch.setattr(httpx, "Client", _FakeClient)

    items = live_nba.fetch_live_injuries(
        player_id_by_norm_name={"hugogonzalez": 1642864},
        team_meta_by_abbr={"BOS": ("Boston Celtics", "#007A33")},
    )
    assert len(items) == 1
    assert items[0]["player_id"] == 1642864
    assert items[0]["injury"] == "Left Knee"
    assert items[0]["comment"] == "Resting left knee."
    assert items[0]["team_color"] == "#007A33"


def test_espn_incremental_refresh_is_idempotent_and_preserves_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "refresh.duckdb"
    init_schema(db_path)

    with get_connection(db_path, read_only=False) as conn:
        conn.execute(
            """
            INSERT INTO dim_teams VALUES
            (1610612738, 'BOS', 'Boston Celtics', 'Celtics', 'Boston', 'East', 'Atlantic', '#007A33', '#BA9653'),
            (1610612747, 'LAL', 'Los Angeles Lakers', 'Lakers', 'Los Angeles', 'West', 'Pacific', '#552583', '#FDB927')
            """
        )
        conn.execute(
            "INSERT INTO dim_players VALUES (1642864, 'Hugo González', 1610612738, 'SG', 20.9, '6'' 6\"', 205)"
        )
        # Historical season row + current season scheduled game
        conn.execute(
            """
            INSERT INTO fact_games VALUES
            ('0022500001', '2025-26', '2025-11-01', 1610612738, 1610612747, 112, 100, 'final', FALSE, FALSE, 2, 2),
            ('0022600100', '2026-27', '2026-12-18', 1610612738, 1610612747, NULL, NULL, 'scheduled', FALSE, FALSE, 2, 2)
            """
        )
        conn.execute(
            """
            INSERT INTO fact_team_season_stats (
                season, team_id, gp, wins, losses, win_pct,
                off_rating, def_rating, net_rating, pace,
                efg_pct, ts_pct, tov_pct, oreb_pct, ft_rate,
                pts_per_game, opp_pts_per_game
            ) VALUES
            ('2026-27', 1610612738, 0, 0, 0, 0.0, 115.0, 110.0, 5.0, 99.0, 0.55, 0.58, 0.12, 0.25, 0.20, 115.0, 110.0),
            ('2026-27', 1610612747, 0, 0, 0, 0.0, 112.0, 112.0, 0.0, 99.0, 0.54, 0.57, 0.13, 0.24, 0.21, 112.0, 112.0)
            """
        )
        conn.execute(
            """
            INSERT INTO fact_player_season_stats VALUES
            ('2026-27', 1642864, 1610612738, 'SG', 20.9, 10, 150.0, 50, 20, 4, 16, 10, 5, 2, 6, 12, 18, 40, 8, 20, 6, 8, 5, 112, 108, 4, 0.16, 0.57, 0.55, 0.10, 0.08, 99, 0.08)
            """
        )

    sb_payload = {
        "events": [
            {
                "id": "401910100",
                "competitions": [
                    {
                        "status": {"type": {"state": "post"}},
                        "competitors": [
                            {"homeAway": "home", "team": {"abbreviation": "BOS"}},
                            {"homeAway": "away", "team": {"abbreviation": "LAL"}},
                        ],
                    }
                ],
            }
        ]
    }
    summary_payload = {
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
        "boxscore": {
            "players": [
                {
                    "statistics": [
                        {"athletes": [{"athlete": {"id": "5175647", "displayName": "Hugo Gonzalez"}}]}
                    ]
                }
            ]
        },
        "plays": [
            {
                "id": "p1",
                "sequenceNumber": "1",
                "shootingPlay": True,
                "scoringPlay": True,
                "scoreValue": 3,
                "text": "Hugo Gonzalez makes 25-foot three point jumper",
                "coordinate": {"x": 25, "y": 25},
                "period": {"number": 1},
                "clock": {"displayValue": "10:00"},
                "team": {"id": "2"},
                "type": {"text": "Jump Shot"},
                "participants": [{"athlete": {"id": "5175647"}}],
            }
        ],
    }

    fake_box = {
        "status": "final",
        "home": {
            "score": 118,
            "team_stats": {"fga": 85, "fta": 20, "oreb": 10, "tov": 12},
            "players": [
                {
                    "player_id": 1642864,
                    "name": "Hugo Gonzalez",
                    "position": "SG",
                    "minutes_sec": 1200,
                    "pts": 15,
                    "reb": 4,
                    "oreb": 1,
                    "dreb": 3,
                    "ast": 2,
                    "stl": 1,
                    "blk": 0,
                    "tov": 1,
                    "pf": 2,
                    "fgm": 6,
                    "fga": 10,
                    "fg3m": 3,
                    "fg3a": 5,
                    "ftm": 0,
                    "fta": 0,
                    "plus_minus": 9,
                }
            ],
        },
        "away": {
            "score": 104,
            "team_stats": {"fga": 84, "fta": 18, "oreb": 8, "tov": 14},
            "players": [],
        },
        "live_pbp": [
            {
                "event_num": 1,
                "period": 1,
                "clock": "10:00",
                "seconds_elapsed": 120.0,
                "event_type": "Jump Shot",
                "team_abbr": "BOS",
                "player_id": 1642864,
                "description": "Hugo Gonzalez makes 3PT (3 PTS)",
                "home_score": 3,
                "away_score": 0,
                "home_win_prob": 0.6,
            }
        ],
    }

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            pass

        def get(self, url: str, params=None):
            if "scoreboard" in url:
                return _MockResponse(sb_payload)
            return _MockResponse(summary_payload)

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    monkeypatch.setattr(espn_refresh, "_fetch_espn_boxscore", lambda **kwargs: fake_box)
    monkeypatch.setattr(espn_refresh, "sync_player_bios_in_db", lambda conn: {"matched_players": 1})

    # First run finalizes the game & increments stats
    s1 = espn_refresh.run_espn_incremental_refresh(seasons=["2026-27"], db_path=db_path)
    assert s1["games_finalized"] == 1
    assert s1["shots_added"] == 1
    assert s1["pbp_events_added"] == 1
    assert s1["players_updated"] == 1

    # Second run is strictly idempotent (no double-counting)
    s2 = espn_refresh.run_espn_incremental_refresh(seasons=["2026-27"], db_path=db_path)
    assert s2["games_finalized"] == 0
    assert s2["players_updated"] == 0

    with get_connection(db_path, read_only=True) as conn:
        # Prior season intact
        assert conn.execute("SELECT COUNT(*) FROM fact_games WHERE season = '2025-26'").fetchone()[0] == 1
        # Player incremented exactly once (10+1=11 GP, 50+15=65 PTS)
        gp, pts = conn.execute(
            "SELECT gp, pts FROM fact_player_season_stats WHERE player_id = 1642864 AND season = '2026-27'"
        ).fetchone()
        assert gp == 11
        assert pts == 65.0
        # Team standings updated (BOS 1-0, LAL 0-1)
        bos_w, bos_l = conn.execute(
            "SELECT wins, losses FROM fact_team_season_stats WHERE team_id = 1610612738 AND season = '2026-27'"
        ).fetchone()
        assert (bos_w, bos_l) == (1, 0)


def test_s3_sync_etag_caching_atomic_swap_and_error_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "nba.duckdb"
    downloads: list[str] = []
    state = {"etag": '"v1"', "fail": False}

    class _FakeS3:
        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            if state["fail"]:
                raise RuntimeError("S3 unavailable")
            return {"ETag": state["etag"], "ContentLength": 12}

        def download_file(self, bucket: str, key: str, dest: str) -> None:
            downloads.append(state["etag"])
            Path(dest).write_bytes(f"db-{state['etag']}".encode())

    class _FakeBoto3:
        @staticmethod
        def client(name: str):
            assert name == "s3"
            return _FakeS3()

    monkeypatch.setenv("NBA_S3_BUCKET", "test-bucket")
    monkeypatch.setenv("NBA_S3_KEY", "nba.duckdb")
    monkeypatch.setitem(__import__("sys").modules, "boto3", _FakeBoto3)
    monkeypatch.setattr(s3_sync, "_last_etag", None)
    monkeypatch.setattr(s3_sync, "_last_check_ts", None)
    # Simulate a freshly booted CI/Lambda container where monotonic clock < 900s
    monkeypatch.setattr(s3_sync.time, "monotonic", lambda: 15.0)

    # 1. Initial download writes target atomically (no leftover temp file)
    s3_sync.ensure_s3_db_synced(target)
    assert target.read_bytes() == b'db-"v1"'
    assert not target.with_suffix(".duckdb.downloading").exists()
    assert len(downloads) == 1

    # 2. Same ETag after check interval expires skips download
    monkeypatch.setattr(s3_sync, "_last_check_ts", None)
    s3_sync.ensure_s3_db_synced(target)
    assert len(downloads) == 1

    # 3. New ETag triggers atomic update
    state["etag"] = '"v2"'
    monkeypatch.setattr(s3_sync, "_last_check_ts", None)
    s3_sync.ensure_s3_db_synced(target)
    assert target.read_bytes() == b'db-"v2"'
    assert len(downloads) == 2

    # 4. S3 failure with existing local DB degrades gracefully
    state["fail"] = True
    monkeypatch.setattr(s3_sync, "_last_check_ts", None)
    s3_sync.ensure_s3_db_synced(target)
    assert target.read_bytes() == b'db-"v2"'

    # 5. S3 failure with NO local DB raises
    missing = tmp_path / "missing.duckdb"
    monkeypatch.setattr(s3_sync, "_last_check_ts", None)
    with pytest.raises(RuntimeError, match="S3 unavailable"):
        s3_sync.ensure_s3_db_synced(missing)
