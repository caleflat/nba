"""Unit tests for the FiveOnFive WebSocket + 5-second diff broadcaster Lambda."""

from __future__ import annotations

import json

import pytest

from nba_core.ws import handler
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


def _scoreboard(status: str, home_score: int) -> dict:
    return {"games": [{"game_id": "1", "status": status, "home_score": home_score}]}


class FakeAws:
    """Connections table and API Gateway client in one; records what each client was sent."""

    def __init__(self) -> None:
        self.connections = ["first"]
        self.sent: list[tuple[str, str]] = []

    def scan(self, **_) -> dict:
        return {"Items": [{"connectionId": c, "ttl": 0} for c in self.connections]}

    def post_to_connection(self, *, ConnectionId: str, Data: bytes) -> None:
        self.sent.append((ConnectionId, json.loads(Data)["payload"]["games"][0]["status"]))


@pytest.fixture
def aws(monkeypatch: pytest.MonkeyPatch) -> FakeAws:
    fake = FakeAws()
    monkeypatch.delenv("NBA_ALERTS_TABLE", raising=False)
    monkeypatch.setattr(handler, "_get_table", lambda: fake)
    monkeypatch.setattr(handler, "_get_apigw_client", lambda *_: fake)
    monkeypatch.setattr(handler, "_LAST_HASH", None)
    monkeypatch.setattr(handler, "_UP_TO_DATE", set())
    monkeypatch.setattr(handler, "_LAST_PAYLOAD", None)
    monkeypatch.setattr(handler, "_LAST_PAYLOAD_AT", 0.0)
    return fake


def _sync(connection_id: str) -> None:
    ctx = {"routeKey": "$default", "connectionId": connection_id, "domainName": "d", "stage": "s"}
    handler.lambda_handler({"requestContext": ctx, "body": '{"action":"sync"}'})


def test_sync_refetches_an_old_scoreboard(aws: FakeAws, monkeypatch: pytest.MonkeyPatch) -> None:
    now = [1000.0]
    monkeypatch.setattr(handler.time, "time", lambda: now[0])
    monkeypatch.setattr(handler, "fetch_espn_scoreboard", lambda: _scoreboard("live", 50))
    _sync("first")
    monkeypatch.setattr(handler, "fetch_espn_scoreboard", lambda: _scoreboard("final", 110))
    now[0] += 2
    _sync("first")  # Still recent enough to reuse
    now[0] += 3600
    _sync("first")
    assert [status for _, status in aws.sent] == ["live", "live", "final"]


def test_sync_does_not_hide_a_change_from_other_clients(aws: FakeAws, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(handler, "fetch_espn_scoreboard", lambda: _scoreboard("final", 110))
    _sync("second")
    handler.lambda_handler({"tick": True})
    assert ("first", "final") in aws.sent


def test_tick_catches_up_new_clients_once(aws: FakeAws, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(handler, "fetch_espn_scoreboard", lambda: _scoreboard("final", 110))
    handler.lambda_handler({"tick": True})
    aws.connections.append("second")
    handler.lambda_handler({"tick": True})
    handler.lambda_handler({"tick": True})
    assert aws.sent == [("first", "final"), ("second", "final")]
