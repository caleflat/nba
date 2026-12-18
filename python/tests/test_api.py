"""Integration tests for FastAPI endpoints against a seeded DuckDB database."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nba_core.api.main import create_app
from nba_core.models.runner import run_all_models
from nba_core.pipeline.seed import seed_database


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    db_file: Path = tmp_path_factory.mktemp("nba_api_test") / "test.duckdb"
    seed_database(db_path=db_file, seed=11)
    run_all_models(seasons=["2025-26", "2026-27"], db_path=db_file)
    app = create_app(db_path=db_file)
    return TestClient(app)


def test_health_and_meta(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["counts"]["team_ratings"] == 240

    m = client.get("/api/meta")
    assert m.status_code == 200
    meta = m.json()
    assert "2025-26" in meta["seasons"]
    assert "2026-27" in meta["seasons"]
    assert "rapm_v3" in meta["model_versions"]
    assert "proj_v3" in meta["model_versions"]
    assert "rapm_v2" in meta["model_versions"]
    assert "baseline_v1" in meta["model_versions"]
    assert len(meta["teams"]) == 30


def test_players_leaderboard_filters(client: TestClient) -> None:
    r = client.get("/api/players", params={"season": "2025-26", "min_minutes": 500, "limit": 25})
    assert r.status_code == 200
    data = r.json()
    assert data["total_count"] > 50
    assert len(data["players"]) == 25
    # Verify descending default sort
    impacts = [p["total_impact"] for p in data["players"]]
    assert impacts == sorted(impacts, reverse=True)

    r_team = client.get("/api/players", params={"season": "2026-27", "team": "OKC"})
    assert r_team.status_code == 200
    assert all(p["team_abbr"] == "OKC" for p in r_team.json()["players"])


def test_teams_and_games_and_pbp(client: TestClient) -> None:
    t = client.get("/api/teams", params={"season": "2026-27"})
    assert t.status_code == 200
    assert len(t.json()["teams"]) == 30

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


def test_lineups_and_shots(client: TestClient) -> None:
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
