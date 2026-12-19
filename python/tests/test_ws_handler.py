"""Unit tests for the FiveOnFive WebSocket + 5-second diff broadcaster Lambda."""

from __future__ import annotations

from nba_core.ws.handler import parse_espn_scoreboard, payload_digest


def test_parse_espn_scoreboard_and_digest_diff() -> None:
    sample = {
        "day": {"date": "2026-12-18"},
        "events": [
            {
                "id": "401910150",
                "competitions": [
                    {
                        "broadcasts": [{"market": "national", "names": ["Prime Video"]}],
                        "status": {
                            "period": 3,
                            "displayClock": "4:12",
                            "type": {"state": "in", "shortDetail": "4:12 - 3rd"},
                        },
                        "competitors": [
                            {
                                "homeAway": "home",
                                "team": {"abbreviation": "GS", "displayName": "Golden State Warriors"},
                                "score": "82",
                                "records": [{"summary": "18-9"}],
                            },
                            {
                                "homeAway": "away",
                                "team": {"abbreviation": "NY", "displayName": "New York Knicks"},
                                "score": "79",
                                "records": [{"summary": "19-8"}],
                            },
                        ],
                    }
                ],
            }
        ],
    }

    parsed = parse_espn_scoreboard(sample)
    assert parsed["game_date"] == "2026-12-18"
    assert parsed["source"] == "live_ws"
    assert len(parsed["games"]) == 1
    g = parsed["games"][0]
    assert g["status"] == "live"
    assert g["home_abbr"] == "GSW"
    assert g["away_abbr"] == "NYK"
    assert g["home_score"] == 82
    assert g["away_score"] == 79
    assert g["broadcast"] == "Prime Video"

    d1 = payload_digest(parsed)
    assert d1 == payload_digest(parsed)

    # Updating score changes SHA-256 diff digest
    parsed["games"][0]["home_score"] = 85
    assert payload_digest(parsed) != d1
