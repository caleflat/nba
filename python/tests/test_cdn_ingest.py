"""The CDN ingest must never replace a season with less than it had."""

from __future__ import annotations

from pathlib import Path

import duckdb
import httpx
import pytest

from nba_core.db import get_connection, init_schema
from nba_core.pipeline import cdn_ingest
from nba_core.pipeline.cdn_ingest import IncompleteIngestError, _ingest_season_from_cdn
from nba_core.pipeline.teams_meta import NBA_TEAMS

SEASON = "2026-27"
GAME_IDS = [f"00226{i:05d}" for i in range(1, 7)]


def _box(game_id: str, *, final: bool = True) -> dict:
    def team(idx: int, points: int) -> dict:
        return {
            "teamId": NBA_TEAMS[idx].team_id,
            "score": points if final else 0,
            "statistics": {"fieldGoalsAttempted": 80, "fieldGoalsMade": 40},
            "players": [
                {
                    "personId": idx * 10 + n,
                    "name": f"Player {idx}{n}",
                    "starter": "1",
                    "statistics": {"minutes": "PT48M00.00S", "points": points // 5},
                }
                for n in range(1, 6)
            ],
        }

    return {
        "game": {
            "gameId": game_id,
            "gameStatus": 3 if final else 1,
            "gameEt": "2026-11-01T19:00:00-05:00",
            "gameTimeUTC": "2026-11-02T00:00:00Z",
            "homeTeam": team(0, 100),
            "awayTeam": team(1, 90),
        }
    }


def _pbp(*, ended: bool = True) -> dict:
    last = {"actionType": "game", "subType": "end"} if ended else {"actionType": "timeout"}
    return {
        "game": {
            "actions": [
                {"period": 1, "clock": "PT12M00.00S", "actionType": "period", "subType": "start"},
                {"period": 4, "clock": "PT00M00.00S", "scoreHome": "100", "scoreAway": "90", **last},
            ]
        }
    }


class FakeCdn:
    """Serves every game correctly except for the overrides, keyed by file name."""

    def __init__(self) -> None:
        self.overrides: dict[str, httpx.Response] = {}
        self.requests: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1].removesuffix(".json")
        self.requests.append(name)
        if name in self.overrides:
            return self.overrides[name]
        kind, game_id = name.split("_")
        return httpx.Response(200, json=_box(game_id) if kind == "boxscore" else _pbp())


@pytest.fixture
def cdn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(cdn_ingest.settings, "raw_dir", tmp_path / "raw")
    monkeypatch.setattr(cdn_ingest, "RETRY_DELAY_SECONDS", 0)
    init_schema(tmp_path / "t.duckdb")
    fake = FakeCdn()
    with (
        get_connection(tmp_path / "t.duckdb") as conn,
        httpx.Client(transport=httpx.MockTransport(fake)) as client,
    ):
        fake.conn = conn
        fake.ingest = lambda: _ingest_season_from_cdn(conn, client, SEASON, GAME_IDS, [])
        yield fake


def _games(conn: duckdb.DuckDBPyConnection) -> int:
    return conn.execute("SELECT COUNT(*) FROM fact_games WHERE status = 'final'").fetchone()[0]


@pytest.mark.parametrize("status", [403, 404, 500])
@pytest.mark.parametrize("kind", ["boxscore", "playbyplay"])
def test_failed_fetch_keeps_season_and_is_retried_next_run(cdn: FakeCdn, kind: str, status: int) -> None:
    cdn.overrides[f"{kind}_{GAME_IDS[0]}"] = httpx.Response(status)
    with pytest.raises(IncompleteIngestError) as err:
        cdn.ingest()
    assert err.value.missing == {SEASON: [GAME_IDS[0]]}
    assert _games(cdn.conn) == 0

    cdn.overrides.clear()
    assert cdn.ingest()["games_final"] == len(GAME_IDS)

    # Everything is cached now, so a third run is offline and rewrites the same rows
    cdn.requests.clear()
    assert cdn.ingest()["games_final"] == len(GAME_IDS)
    assert cdn.requests == []
    assert _games(cdn.conn) == len(GAME_IDS)


def test_unfinished_box_is_not_cached(cdn: FakeCdn) -> None:
    name = GAME_IDS[0]
    cdn.overrides = {
        f"boxscore_{name}": httpx.Response(200, json=_box(name, final=False)),
        f"playbyplay_{name}": httpx.Response(200, json=_pbp(ended=False)),
    }
    with pytest.raises(IncompleteIngestError):
        cdn.ingest()
    cdn.overrides.clear()
    assert cdn.ingest()["games_final"] == len(GAME_IDS)


def test_finished_game_stuck_on_pregame_is_repaired(cdn: FakeCdn) -> None:
    name = GAME_IDS[0]
    cdn.overrides[f"boxscore_{name}"] = httpx.Response(200, json=_box(name, final=False))
    assert cdn.ingest()["games_final"] == len(GAME_IDS)
    row = cdn.conn.execute("SELECT home_score, away_score FROM fact_games WHERE game_id = ?", [name]).fetchone()
    assert row == (100, 90)


def test_old_404_cache_marker_is_ignored(cdn: FakeCdn, tmp_path: Path) -> None:
    marker = tmp_path / "raw" / "cdn" / SEASON / f"box_{GAME_IDS[0]}.json"
    marker.parent.mkdir(parents=True)
    marker.write_text("404")
    assert cdn.ingest()["games_final"] == len(GAME_IDS)


def test_failed_write_rolls_back(cdn: FakeCdn, monkeypatch: pytest.MonkeyPatch) -> None:
    cdn.ingest()
    monkeypatch.setattr(cdn_ingest, "stint_count_rows", lambda *_: [("wrong", "shape")])
    with pytest.raises(ValueError):
        cdn.ingest()
    assert _games(cdn.conn) == len(GAME_IDS)
