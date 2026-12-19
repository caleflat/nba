"""Integration tests for FiveOnFive ESPN-style FastAPI endpoints."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nba_core.api.main import create_app
from nba_core.models.runner import run_all_models
from nba_core.pipeline.seed import seed_database


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory, monkeypatch_module: pytest.MonkeyPatch) -> TestClient:
    monkeypatch_module.setenv("NBA_DISABLE_LIVE_CDN", "1")
    db_file: Path = tmp_path_factory.mktemp("nba_api_test") / "test.duckdb"
    seed_database(db_path=db_file, seed=11)
    run_all_models(seasons=["2025-26", "2026-27"], db_path=db_file)
    app = create_app(db_path=db_file)
    return TestClient(app)


@pytest.fixture(scope="module")
def monkeypatch_module() -> pytest.MonkeyPatch:
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def test_health_and_meta(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["counts"]["team_seasons"] == 60

    m = client.get("/api/meta")
    assert m.status_code == 200
    meta = m.json()
    assert "2025-26" in meta["seasons"]
    assert "2026-27" in meta["seasons"]
    assert len(meta["teams"]) == 30


def test_scoreboard_and_standings_and_leaders(client: TestClient) -> None:
    sb = client.get("/api/scoreboard")
    assert sb.status_code == 200
    sb_body = sb.json()
    assert sb_body["source"] == "duckdb_fallback"
    assert len(sb_body["games"]) > 0

    st = client.get("/api/standings", params={"season": "2026-27"})
    assert st.status_code == 200
    st_body = st.json()
    assert len(st_body["east"]) == 15
    assert len(st_body["west"]) == 15
    assert st_body["east"][0]["seed"] == 1
    assert st_body["east"][0]["gb"] == "-"

    ld = client.get("/api/leaders", params={"season": "2026-27"})
    assert ld.status_code == 200
    ld_body = ld.json()
    keys = [c["key"] for c in ld_body["categories"]]
    assert "ppg" in keys and "rpg" in keys and "apg" in keys and "ts_pct" in keys
    assert len(ld_body["categories"][0]["leaders"]) == 5


def test_players_stats_and_profile(client: TestClient) -> None:
    r = client.get("/api/players", params={"season": "2025-26", "min_gp": 10, "limit": 25})
    assert r.status_code == 200
    data = r.json()
    assert data["total_count"] > 50
    assert len(data["players"]) == 25
    ppgs = [p["ppg"] for p in data["players"]]
    assert ppgs == sorted(ppgs, reverse=True)

    first_pid = data["players"][0]["player_id"]
    prof = client.get(f"/api/players/{first_pid}")
    assert prof.status_code == 200
    prof_body = prof.json()
    assert prof_body["player_id"] == first_pid
    assert len(prof_body["seasons"]) >= 1
    assert prof_body["career"] is not None

    r_team = client.get("/api/players", params={"season": "2026-27", "team": "OKC"})
    assert r_team.status_code == 200
    assert all(p["team_abbr"] == "OKC" for p in r_team.json()["players"])


def test_team_detail_and_search(client: TestClient) -> None:
    td = client.get("/api/teams/BOS", params={"season": "2026-27"})
    assert td.status_code == 200
    td_body = td.json()
    assert td_body["standing"]["abbr"] == "BOS"
    assert len(td_body["roster"]) > 5

    sr = client.get("/api/search", params={"q": "Boston", "season": "2026-27"})
    assert sr.status_code == 200
    assert any(t["abbr"] == "BOS" for t in sr.json()["teams"])


def test_games_pbp_lineups_and_shots(client: TestClient) -> None:
    g_sched = client.get("/api/games", params={"season": "2026-27", "status": "scheduled"})
    assert g_sched.status_code == 200
    assert len(g_sched.json()["games"]) > 0

    g_final = client.get("/api/games", params={"season": "2026-27", "status": "final", "limit": 20})
    assert g_final.status_code == 200
    pbp_games = [g for g in g_final.json()["games"] if g["has_pbp"]]
    assert len(pbp_games) > 0

    detail = client.get(f"/api/games/{pbp_games[0]['game_id']}")
    assert detail.status_code == 200
    d_body = detail.json()
    assert len(d_body["pbp"]) > 20

    for gsize in (2, 3, 5):
        r = client.get("/api/lineups", params={"season": "2025-26", "group_size": gsize, "min_poss": 10})
        assert r.status_code == 200
        assert len(r.json()["lineups"]) > 0

    s = client.get("/api/shots", params={"season": "2025-26", "team": "BOS"})
    assert s.status_code == 200
    s_body = s.json()
    assert s_body["total_fga"] > 100
    assert len(s_body["zones"]) >= 4
    assert len(s_body["shots"]) > 100


def test_mock_live_disabled_by_default_and_works_when_enabled(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Production safety: mock games must never leak when NBA_MOCK_LIVE is unset
    sb = client.get("/api/scoreboard").json()
    assert all(not g["game_id"].startswith("mock_") for g in sb["games"])
    assert client.get("/api/games/mock_bos_lal").status_code == 404

    # When explicitly enabled locally via NBA_MOCK_LIVE=1, mock live games & WS stream work
    monkeypatch.setenv("NBA_MOCK_LIVE", "1")
    monkeypatch.setenv("NBA_DISABLE_LIVE_CDN", "1")
    db_file = tmp_path / "mock_test.duckdb"
    seed_database(db_path=db_file, seed=7)
    mock_client = TestClient(create_app(db_path=db_file))

    msb = mock_client.get("/api/scoreboard")
    assert msb.status_code == 200
    assert msb.json()["source"] == "live_mock"
    assert len(msb.json()["games"]) == 3

    md = mock_client.get("/api/games/mock_bos_lal")
    assert md.status_code == 200
    md_body = md.json()
    assert md_body["game"]["status"] == "live"
    assert md_body["boxscore"] is not None
    assert len(md_body["pbp"]) >= 18

    with mock_client.websocket_connect("/api/ws/mock") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "scoreboard"
        assert len(msg["payload"]["games"]) == 3


def test_cdn_pbp_parser() -> None:
    from nba_core.api.live_nba import _fetch_cdn_pbp

    class _Resp:
        status_code = 200

        def json(self):
            return {
                "game": {
                    "gameId": "0022500001",
                    "actions": [
                        {
                            "actionNumber": 10,
                            "clock": "PT10M15.00S",
                            "period": 1,
                            "teamId": 1610612738,
                            "teamTricode": "BOS",
                            "personId": 1628369,
                            "actionType": "3pt",
                            "description": "Tatum 26' 3PT Jump Shot (3 PTS)",
                            "scoreHome": "0",
                            "scoreAway": "3",
                        },
                        {
                            "actionNumber": 11,
                            "clock": "PT09M50.00S",
                            "period": 1,
                            "description": "",
                        },
                    ],
                }
            }

    class _Client:
        def get(self, url, headers=None):
            assert "playbyplay_0022500001.json" in url
            return _Resp()

    events = _fetch_cdn_pbp(_Client(), "0022500001")  # type: ignore[arg-type]
    assert len(events) == 1
    ev = events[0]
    assert ev["event_num"] == 10
    assert ev["period"] == 1
    assert ev["clock"] == "10:15"
    assert ev["team_abbr"] == "BOS"
    assert ev["description"] == "Tatum 26' 3PT Jump Shot (3 PTS)"
    assert ev["home_score"] == 0
    assert ev["away_score"] == 3
    assert 0.0 < ev["home_win_prob"] < 0.5


def test_visit_telemetry_helpers_and_endpoint(client: TestClient) -> None:
    from nba_core.api.visits import clean_referrer, is_bot_user_agent, summarize_device

    assert is_bot_user_agent("Googlebot/2.1")
    assert not is_bot_user_agent("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)")
    assert summarize_device("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)") == "Desktop · macOS"
    assert summarize_device("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)") == "Mobile · iOS"
    assert clean_referrer("https://www.linkedin.com/in/cale-flatley/") == "linkedin.com"
    assert clean_referrer("https://fiveonfive.amplify.app/games") == "Direct"
    assert clean_referrer("") == "Direct"

    resp = client.post(
        "/api/visit",
        json={"session_id": "abc123", "path": "/games", "referrer": "https://linkedin.com"},
    )
    assert resp.status_code == 204



