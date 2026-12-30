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


def test_alert_registration_endpoint(client: TestClient, monkeypatch) -> None:
    from nba_core.ws import alerts

    body = {"token": "ab" * 32, "team": "ATL", "alerts": ["close", "final"], "sandbox": True}
    monkeypatch.delenv("NBA_ALERTS_TABLE", raising=False)
    assert client.post("/api/alerts", json=body).status_code == 503

    saved: list[dict] = []
    monkeypatch.setenv("NBA_ALERTS_TABLE", "alerts")
    monkeypatch.setattr(alerts, "register", lambda **kwargs: saved.append(kwargs))
    assert client.post("/api/alerts", json=body).status_code == 204
    assert saved == [body]
    for bad in ({"token": "nope"}, {"team": "Hawks"}, {"alerts": ["everything"]}):
        assert client.post("/api/alerts", json={**body, **bad}).status_code == 422


def test_norm_name_and_deduplicate_espn_players(tmp_path) -> None:
    from nba_core.api.live_nba import _norm_name
    from nba_core.db import get_connection, init_schema
    from nba_core.pipeline.espn_refresh import deduplicate_espn_players

    assert _norm_name("Hugo González") == _norm_name("Hugo Gonzalez")
    assert _norm_name("Tidjane Salaün") == _norm_name("Tidjane Salaun")
    assert _norm_name("Nikola Topić") == _norm_name("Nikola Topic")
    assert _norm_name("Yanic Konan Niederhäuser") == _norm_name("Yanic Konan Niederhauser")
    assert _norm_name("Craig Porter Jr.") == _norm_name("Craig Porter")
    assert _norm_name("V.J. Edgecombe") == "vjedgecombe"

    db_path = tmp_path / "dedup.duckdb"
    init_schema(db_path)
    with get_connection(db_path, read_only=False) as conn:
        conn.execute(
            "INSERT INTO dim_teams VALUES (1610612738, 'BOS', 'Boston Celtics', 'Celtics', 'Boston', 'East', 'Atlantic', '#007A33', '#BA9653')"
        )
        conn.execute(
            "INSERT INTO dim_players VALUES (1642864, 'Hugo González', 1610612738, 'SG', 20.9, '6'' 6\"', 205)"
        )
        conn.execute(
            "INSERT INTO dim_players VALUES (5175647, 'Hugo Gonzalez', 1610612738, 'G', 20.9, '6'' 6\"', 205)"
        )
        conn.execute(
            """
            INSERT INTO fact_player_season_stats VALUES
            ('2026-27', 1642864, 1610612738, 'SG', 20.9, 27, 388.6, 108, 50, 10, 40, 20, 10, 5, 15, 30, 40, 90, 15, 45, 13, 18, 12, 112, 110, 2, 0.16, 0.55, 0.52, 0.10, 0.08, 99, 0.08),
            ('2026-27', 5175647, 1610612738, 'G', 20.9, 1, 29.0, 15, 4, 1, 3, 2, 1, 0, 1, 2, 6, 10, 3, 5, 0, 0, 5, 112, 112, 0, 0.18, 0.75, 0.75, 0.12, 0.08, 99, 0.08)
            """
        )
        conn.execute(
            "INSERT INTO fact_shots VALUES ('g1_1', '2026-27', '0022600001', '2026-12-18', 5175647, 'Hugo Gonzalez', 1610612738, 1, 10, 0, 'Jump Shot', '3PT Field Goal', 'Above the Break 3', 'Center(C)', '24+ ft.', 25.0, 0.0, 250.0, TRUE, 3)"
        )

        merged = deduplicate_espn_players(conn)
        assert merged == 1
        assert conn.execute("SELECT COUNT(*) FROM dim_players").fetchone()[0] == 1
        gp, pts = conn.execute(
            "SELECT gp, pts FROM fact_player_season_stats WHERE player_id = 1642864 AND season = '2026-27'"
        ).fetchone()
        assert gp == 28
        assert pts == 123.0
        shot_pid, shot_name = conn.execute(
            "SELECT player_id, player_name FROM fact_shots WHERE shot_id = 'g1_1'"
        ).fetchone()
        assert shot_pid == 1642864
        assert shot_name == "Hugo González"


def test_accent_insensitive_player_search(tmp_path) -> None:
    from nba_core.api.main import create_app
    from nba_core.db import get_connection, init_schema

    db_path = tmp_path / "accent_search.duckdb"
    init_schema(db_path)
    with get_connection(db_path, read_only=False) as conn:
        conn.execute(
            "INSERT INTO dim_teams VALUES (1610612738, 'BOS', 'Boston Celtics', 'Celtics', 'Boston', 'East', 'Atlantic', '#007A33', '#BA9653')"
        )
        conn.execute(
            "INSERT INTO dim_players VALUES (1642864, 'Hugo González', 1610612738, 'SG', 20.9, '6'' 6\"', 205)"
        )
        conn.execute(
            """
            INSERT INTO fact_player_season_stats VALUES
            ('2026-27', 1642864, 1610612738, 'SG', 20.9, 28, 417.6, 123, 54, 11, 43, 22, 11, 5, 16, 32, 46, 100, 18, 50, 13, 18, 17, 112, 110, 2, 0.16, 0.57, 0.55, 0.10, 0.08, 99, 0.08)
            """
        )

    c = TestClient(create_app(db_path=db_path))
    r1 = c.get("/api/players", params={"season": "2026-27", "search": "gonzalez", "min_gp": 1})
    assert r1.status_code == 200
    assert len(r1.json()["players"]) == 1
    assert r1.json()["players"][0]["player_id"] == 1642864
    assert r1.json()["players"][0]["gp"] == 28

    r2 = c.get("/api/search", params={"season": "2026-27", "q": "hugo gonzalez"})
    assert r2.status_code == 200
    assert len(r2.json()["players"]) == 1
    assert r2.json()["players"][0]["player_id"] == 1642864


def test_defensive_stats_and_custom_filters(tmp_path) -> None:
    from nba_core.api.main import _parse_custom_filters, create_app
    from nba_core.db import get_connection, init_schema

    # Whitelist parser rejects unknown metrics / SQL injection attempts
    parsed = _parse_custom_filters(
        "ppg:gte:20,def_rating:lte:108,fg3_pct:gte:40,age:eq:22,DROP TABLE:gte:1,ppg:approx:5"
    )
    assert len(parsed) == 4
    assert parsed[0][1] == 20.0 and ">=" in parsed[0][0]
    assert parsed[1][1] == 108.0 and "<=" in parsed[1][0]
    assert parsed[2][1] == 0.40 and ">=" in parsed[2][0]
    assert parsed[3][1] == 22.0 and "FLOOR(" in parsed[3][0]

    db_path = tmp_path / "defense.duckdb"
    init_schema(db_path)
    with get_connection(db_path, read_only=False) as conn:
        conn.execute(
            """
            INSERT INTO dim_teams VALUES
            (1610612759, 'SAS', 'San Antonio Spurs', 'Spurs', 'San Antonio', 'West', 'Southwest', '#000000', '#C4CED4'),
            (1610612738, 'BOS', 'Boston Celtics', 'Celtics', 'Boston', 'East', 'Atlantic', '#007A33', '#BA9653')
            """
        )
        conn.execute(
            """
            INSERT INTO dim_players VALUES
            (1641705, 'Victor Wembanyama', 1610612759, 'C', 22.8, '7'' 4\"', 235),
            (1628401, 'Derrick White', 1610612738, 'PG', 32.4, '6'' 4\"', 190)
            """
        )
        conn.execute(
            """
            INSERT INTO fact_player_season_stats VALUES
            ('2026-27', 1641705, 1610612759, 'C', 22.8, 25, 800.0, 650, 275, 50, 225, 100, 35, 95, 75, 55, 240, 460, 60, 150, 110, 130, 180, 121.0, 99.9, 21.1, 0.34, 0.63, 0.59, 0.20, 0.18, 100.0, 0.18),
            ('2026-27', 1628401, 1610612738, 'PG', 32.4, 25, 750.0, 425, 110, 20, 90, 140, 30, 25, 45, 40, 150, 320, 75, 190, 50, 55, 140, 117.0, 104.5, 12.5, 0.22, 0.61, 0.59, 0.24, 0.08, 98.0, 0.12)
            """
        )
        # Lineup stints: SAS allows 100 pts/100 poss with Wemby ON, 115 pts/100 poss with Wemby OFF -> -15.0 Def On/Off
        conn.execute(
            """
            INSERT INTO fact_lineup_stints (
                stint_id, season, game_id, game_date, home_team_id, away_team_id,
                home_player_ids, away_player_ids, possessions, seconds, home_pts, away_pts
            ) VALUES
            ('s1', '2026-27', 'g1', '2026-12-10', 1610612759, 1610612738, '1641705,1,2,3,4', '1628401,5,6,7,8', 100.0, 2400.0, 110, 100),
            ('s2', '2026-27', 'g2', '2026-12-12', 1610612759, 1610612738, '9,1,2,3,4', '1628401,5,6,7,8', 100.0, 2400.0, 105, 115)
            """
        )

    c = TestClient(create_app(db_path=db_path))

    # Defense sort + Def On/Off computed from stints
    res = c.get("/api/players", params={"season": "2026-27", "sort_by": "def_rating", "sort_dir": "asc"})
    assert res.status_code == 200
    pl = res.json()["players"]
    assert len(pl) == 2
    assert pl[0]["full_name"] == "Victor Wembanyama"
    assert pl[0]["def_rating"] == 99.9
    assert pl[0]["def_on_off"] == -15.0
    assert pl[0]["stocks_pg"] == 5.2

    # Conference + Age + Custom filters combined
    res_filt = c.get(
        "/api/players",
        params={
            "season": "2026-27",
            "conference": "West",
            "max_age": 23,
            "min_mpg": 30,
            "filters": "ppg:gte:20,def_rating:lte:105,def_on_off:lte:-10,fg3_pct:gte:40",
        },
    )
    assert res_filt.status_code == 200
    assert res_filt.json()["total_count"] == 1
    assert res_filt.json()["players"][0]["player_id"] == 1641705

    # Equals operator matches rounded display values & integer age
    res_eq = c.get(
        "/api/players",
        params={
            "season": "2026-27",
            "filters": "age:eq:22,def_rating:eq:99.9,fg3_pct:eq:40",
        },
    )
    assert res_eq.status_code == 200
    assert res_eq.json()["total_count"] == 1
    assert res_eq.json()["players"][0]["player_id"] == 1641705

    # Mode-aware sorting scales box columns for totals and per_36
    res_tot = c.get("/api/players", params={"season": "2026-27", "per_mode": "totals", "sort_by": "ppg"})
    assert res_tot.status_code == 200
    assert res_tot.json()["total_count"] == 2
    assert res_tot.json()["players"][0]["player_id"] == 1641705

    res_p36 = c.get("/api/players", params={"season": "2026-27", "per_mode": "per_36", "sort_by": "apg"})
    assert res_p36.status_code == 200
    assert res_p36.json()["players"][0]["player_id"] == 1628401

    # Player profile exposes defensive ratings, Def On/Off, and league percentiles
    prof = c.get("/api/players/1641705")
    assert prof.status_code == 200
    body = prof.json()
    s0 = body["seasons"][0]
    assert s0["def_rating"] == 99.9
    assert s0["def_on_off"] == -15.0
    pcts = body["percentiles"]
    assert pcts is not None
    assert pcts["ppg"]["rank"] == 1
    assert pcts["ppg"]["percentile"] == 99
    assert pcts["def_rating"]["rank"] == 1
    assert pcts["def_rating"]["percentile"] == 99
    assert pcts["def_on_off"]["rank"] == 1
    assert pcts["def_on_off"]["percentile"] == 99

    # Pagination offset past end still returns accurate total_count via fallback
    res_past = c.get("/api/players", params={"season": "2026-27", "limit": 10, "offset": 50})
    assert res_past.status_code == 200
    assert res_past.json()["total_count"] == 2
    assert res_past.json()["players"] == []


def test_api_404s_and_injuries_filters(client: TestClient, monkeypatch) -> None:
    from nba_core.api import main as api_main

    assert client.get("/api/players/99999999").status_code == 404
    assert client.get("/api/teams/ZZZ").status_code == 404
    assert client.get("/api/games/nonexistent_id").status_code == 404

    fake_injuries = [
        {
            "injury_id": "1",
            "player_id": 1628369,
            "full_name": "Jayson Tatum",
            "position": "SF",
            "team_abbr": "BOS",
            "team_name": "Boston Celtics",
            "team_color": "#007A33",
            "status": "Out",
            "injury": "Left Knee",
            "return_date": "2026-12-25",
            "comment": "Resting.",
            "updated_at": "2026-12-20T12:00Z",
        },
        {
            "injury_id": "2",
            "player_id": 2544,
            "full_name": "LeBron James",
            "position": "SF",
            "team_abbr": "LAL",
            "team_name": "Los Angeles Lakers",
            "team_color": "#552583",
            "status": "Day-To-Day",
            "injury": "Right Ankle",
            "return_date": None,
            "comment": "Questionable.",
            "updated_at": "2026-12-20T11:00Z",
        },
    ]
    monkeypatch.setattr(api_main, "fetch_live_injuries", lambda **kwargs: list(fake_injuries))

    r_all = client.get("/api/injuries")
    assert r_all.status_code == 200
    body = r_all.json()
    assert body["total_count"] == 2
    assert body["out_count"] == 1
    assert body["dtd_count"] == 1

    r_bos = client.get("/api/injuries", params={"team": "BOS", "status": "out"})
    assert r_bos.status_code == 200
    assert r_bos.json()["total_count"] == 1
    assert r_bos.json()["injuries"][0]["full_name"] == "Jayson Tatum"


def test_home_bootstrap_and_cache_control_headers(client: TestClient) -> None:
    r_home = client.get("/api/home", params={"season": "2025-26"})
    assert r_home.status_code == 200
    assert "s-maxage=300" in r_home.headers.get("cache-control", "")
    body = r_home.json()
    assert len(body["meta"]["teams"]) == 30
    assert len(body["standings"]["east"]) == 15
    assert len(body["standings"]["west"]) == 15
    assert len(body["leaders"]["categories"]) == 8

    for path in ("/api/meta", "/api/standings", "/api/leaders"):
        r = client.get(path)
        assert r.status_code == 200
        assert "s-maxage=300" in r.headers.get("cache-control", "")







