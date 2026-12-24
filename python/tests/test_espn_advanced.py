"""Tests for ratings, usage and lineups rebuilt from ESPN play-by-play."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest

from nba_core.db import get_connection, init_schema
from nba_core.pipeline import espn_advanced as adv
from nba_core.pipeline import espn_refresh

SEASON = "2026-27"
GAME_ID = "0022600100"
BOS, LAL = 1610612738, 1610612747
TEAM_IDS = {"BOS": BOS, "LAL": LAL}
HOME = [101, 102, 103, 104, 105, 106]  # 106 comes off the bench
AWAY = [201, 202, 203, 204, 205]
NAMES = {pid: f"Player N{pid}" for pid in HOME + AWAY}


def _play(period: int, clock: str, kind: str, team: str = "", pids: tuple[int, ...] = (), **extra: Any) -> dict:
    return {
        "period": {"number": period},
        "clock": {"displayValue": clock},
        "type": {"text": kind},
        "text": extra.pop("text", kind),
        "team": {"id": team},
        "participants": [{"athlete": {"id": str(p)}} for p in pids],
        **extra,
    }


def _make(period: int, clock: str, team: str, pid: int, value: int = 2) -> dict:
    return _play(
        period, clock, "Jump Shot", team, (pid,),
        shootingPlay=True, scoringPlay=True, scoreValue=value, pointsAttempted=value,
    )


def _summary(plays: list[dict]) -> dict[str, Any]:
    """An ESPN summary: BOS (id 2) hosts LAL (id 13). ESPN and NBA player ids match here."""

    def _side(pids: list[int], abbr: str) -> dict:
        return {
            "team": {"abbreviation": abbr},
            "statistics": [
                {"athletes": [{"athlete": {"id": str(p), "displayName": NAMES[p]}} for p in pids]}
            ],
        }

    home = away = 0
    for p in plays:
        if p.get("scoringPlay"):
            home += p["scoreValue"] if p["team"]["id"] == "2" else 0
            away += p["scoreValue"] if p["team"]["id"] == "13" else 0
        p.setdefault("homeScore", home)
        p.setdefault("awayScore", away)
    return {
        "header": {
            "competitions": [
                {
                    "competitors": [
                        {"homeAway": "home", "team": {"id": "2", "abbreviation": "BOS"}},
                        {"homeAway": "away", "team": {"id": "13", "abbreviation": "LAL"}},
                    ]
                }
            ]
        },
        "boxscore": {"players": [_side(HOME, "BOS"), _side(AWAY, "LAL")]},
        "plays": plays,
    }


def _full_game() -> dict[str, Any]:
    """BOS 7, LAL 2. 106 replaces 105 halfway through Q1 and stays on."""
    plays = [
        _make(1, "11:40", "2", 101),
        _play(1, "11:20", "Bad Pass\nTurnover", "13", (201,), shortDescription="Turnover"),
        _play(1, "6:00", "Substitution", "2", (106, 105)),
        _make(1, "5:40", "2", 106, value=3),
        _make(1, "45.3", "13", 202),
        _play(1, "0.0", "End Period"),
        _make(2, "11:50", "2", 101),
    ]
    for period in (2, 3, 4):
        # Name everyone on the floor so each period's lineup can be inferred
        for pid in (101, 102, 103, 104, 106):
            plays.append(_play(period, "8:00", "Personal Foul", "2", (pid,)))
        for pid in AWAY:
            plays.append(_play(period, "8:00", "Personal Foul", "13", (pid,)))
        plays.append(_play(period, "0.0", "End Period"))
    return _summary(plays)


def _box(home_score: int = 7, away_score: int = 2) -> dict[str, Any]:
    def _pl(pid: int, minutes: int, starter: bool, **stats: float) -> dict:
        base = dict.fromkeys(
            ("pts", "reb", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf",
             "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "plus_minus"), 0
        )
        return {
            "player_id": pid, "name": NAMES[pid], "position": "G",
            "starter": starter, "minutes_sec": minutes * 60, **base, **stats,
        }

    home = [_pl(101, 48, True, pts=4, fgm=2, fga=2)]
    home += [_pl(p, 48, True) for p in (102, 103, 104)]
    home += [_pl(105, 6, True), _pl(106, 42, False, pts=3, fgm=1, fga=1, fg3m=1, fg3a=1)]
    away = [_pl(201, 48, True, tov=1), _pl(202, 48, True, pts=2, fgm=1, fga=1)]
    away += [_pl(p, 48, True) for p in (203, 204, 205)]
    team = {"fta": 0, "oreb": 0, "reb": 0, "tov": 0}
    return {
        "status": "final",
        "home": {"score": home_score, "team_stats": {**team, "fgm": 3, "fga": 3}, "players": home},
        "away": {"score": away_score, "team_stats": {**team, "fgm": 1, "fga": 1}, "players": away},
        "live_pbp": [],
    }


def _build(raw: dict[str, Any], box: dict[str, Any]) -> adv.AdvancedGame | None:
    return adv.build_advanced_game(
        raw, box, season=SEASON, game_id=GAME_ID, game_date="2026-12-18",
        home_team_id=BOS, away_team_id=LAL, team_id_by_abbr=TEAM_IDS,
        player_id_by_norm={adv._norm_name(n): p for p, n in NAMES.items()},
    )


def _seed(db_path: Path, *, status: str = "final", game_date: str = "2026-12-18") -> None:
    init_schema(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            f"""
            INSERT INTO dim_teams VALUES
            ({BOS}, 'BOS', 'Boston Celtics', 'Boston', 'Celtics', 'East', 'Atlantic', '#007A33', '#BA9653'),
            ({LAL}, 'LAL', 'Los Angeles Lakers', 'Los Angeles', 'Lakers', 'West', 'Pacific', '#552583', '#FDB927')
            """
        )
        conn.executemany(
            "INSERT INTO dim_players (player_id, full_name, team_id, position) VALUES (?, ?, ?, 'G')",
            [[p, n, BOS if p < 200 else LAL] for p, n in NAMES.items()],
        )
        conn.execute(
            "INSERT INTO fact_games VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 1, FALSE, FALSE)",
            [GAME_ID, SEASON, game_date, BOS, LAL, 7, 2, status],
        )
        conn.executemany(
            """
            INSERT INTO fact_team_season_stats
                (season, team_id, gp, wins, losses, win_pct, off_rating, def_rating, net_rating, pace)
            VALUES (?, ?, 1, 0, 0, 0, 115, 110, 5, 99)
            """,
            [[SEASON, BOS], [SEASON, LAL]],
        )


def _add_player(conn: Any, pid: int, **cols: Any) -> None:
    row: dict[str, Any] = dict.fromkeys(
        ("gp", "minutes", "pts", "reb", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf",
         "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "plus_minus"), 0
    )
    row.update(season=SEASON, player_id=pid, team_id=BOS if pid < 200 else LAL, **cols)
    conn.execute(
        f"INSERT INTO fact_player_season_stats ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
        list(row.values()),
    )


def _usage(conn: Any, pid: int) -> float:
    return conn.execute(
        "SELECT usg_pct FROM fact_player_season_stats WHERE season = ? AND player_id = ?", [SEASON, pid]
    ).fetchone()[0]


def test_stints_follow_substitutions_and_keep_every_point() -> None:
    game = _build(_full_game(), _box())
    assert game is not None
    # One lineup before the Q1 substitution, then a stint per remaining stretch
    assert game.stints[0][6] == "101,102,103,104,105"
    assert all(s[6] == "101,102,103,104,106" for s in game.stints[1:])
    assert (sum(s[10] for s in game.stints), sum(s[11] for s in game.stints)) == (7, 2)
    assert sum(s[9] for s in game.stints) == 2880.0


def test_clock_without_minutes_is_read_as_seconds() -> None:
    raw = _full_game()
    actions = adv.espn_plays_to_cdn_actions(
        raw, home_team_id=BOS, away_team_id=LAL, final_score=(7, 2),
        team_ids={"2": BOS, "13": LAL}, athlete_ids={str(p): p for p in NAMES},
    )
    assert "0:45.3" in {a["clock"] for a in actions}


def test_score_comes_from_scoring_plays_when_espn_running_score_is_wrong() -> None:
    raw = _full_game()
    for play in raw["plays"][6:]:
        play["homeScore"] += 2
    game = _build(raw, _box())
    assert game is not None
    assert sum(s[10] for s in game.stints) == 7


def test_incomplete_play_by_play_is_rejected() -> None:
    raw = _full_game()
    raw["plays"] = [p for p in raw["plays"] if p["period"]["number"] < 3]
    assert _build(raw, _box()) is None
    assert _build({"plays": []}, _box()) is None


def test_rates_combine_prior_games_with_the_new_one(tmp_path: Path) -> None:
    db = tmp_path / "t.duckdb"
    _seed(db)
    game = _build(_full_game(), _box())
    assert game is not None
    with get_connection(db) as conn:
        # 101 used 20 possessions of 100 before this game, then 2 of BOS's 3 in 48 minutes
        _add_player(conn, 101, gp=11, minutes=348.0, fga=22, fgm=12, usg_pct=0.20)
        # 106 debuts here and still has the constants the refresh used to write
        _add_player(conn, 106, gp=1, minutes=42.0, fga=1, fgm=1, usg_pct=0.18, off_rating=112, def_rating=112)
        adv.apply_advanced_games(conn, season=SEASON, games=[game])

        assert _usage(conn, 101) == pytest.approx(22 / 103, abs=1e-3)
        assert _usage(conn, 106) == pytest.approx(1 / (3 * 42 / 48), abs=1e-3)
        off = conn.execute(
            "SELECT off_rating FROM fact_player_season_stats WHERE player_id = 106"
        ).fetchone()[0]
        assert off != 112.0


def test_usage_is_unchanged_when_the_game_was_already_counted(tmp_path: Path) -> None:
    db = tmp_path / "t.duckdb"
    _seed(db)
    game = _build(_full_game(), _box())
    assert game is not None
    game.rates_counted = True
    with get_connection(db) as conn:
        _add_player(conn, 101, gp=11, minutes=348.0, fga=22, fgm=12, usg_pct=0.2134)
        adv.apply_advanced_games(conn, season=SEASON, games=[game])
        assert _usage(conn, 101) == 0.2134


def test_lineups_are_rebuilt_with_shooting_rates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(adv, "MIN_LINEUP_POSS", 0.5)
    db = tmp_path / "t.duckdb"
    _seed(db)
    game = _build(_full_game(), _box())
    assert game is not None
    with get_connection(db) as conn:
        conn.execute(
            f"""
            INSERT INTO fact_lineups VALUES
            ('{SEASON}', 5, 'stale', {BOS}, '1,2,3,4,5', 'x', 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 1, 0),
            ('2025-26', 5, 'old', {BOS}, '1,2,3,4,5', 'x', 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 1, 0),
            ('{SEASON}', 2, '{BOS}_101,102', {BOS}, '101,102', 'Pláyer N101 - Player N102',
             1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 1, 0)
            """
        )
        adv.apply_advanced_games(conn, season=SEASON, games=[game])
        lineups = {
            r[0]: r[1:]
            for r in conn.execute(
                "SELECT lineup_id, gp, efg_pct, plus_minus FROM fact_lineups WHERE group_size = 5"
            ).fetchall()
        }
        pair = conn.execute(
            "SELECT player_names FROM fact_lineups WHERE lineup_id = ?", [f"{BOS}_101,102"]
        ).fetchone()[0]
    assert pair == "Pláyer N101 - Player N102"  # accents survive the rebuild
    assert "stale" not in lineups
    assert "old" in lineups  # other seasons untouched
    # Closing five: one 3 and one 2 on two shots, outscoring LAL 5-2
    assert lineups[f"{BOS}_101,102,103,104,106"] == (1, 1.25, 3.0)


def test_failed_write_leaves_the_game_uncovered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / "t.duckdb"
    _seed(db)
    game = _build(_full_game(), _box())
    assert game is not None

    def _boom(*args: Any) -> int:
        raise RuntimeError("boom")

    monkeypatch.setattr(adv, "_rebuild_lineups", _boom)
    with get_connection(db) as conn:
        with pytest.raises(RuntimeError):
            adv.apply_advanced_games(conn, season=SEASON, games=[game])
        assert conn.execute("SELECT COUNT(*) FROM fact_lineup_stints").fetchone()[0] == 0


def test_refresh_catches_up_final_games_without_recounting_box_scores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "t.duckdb"
    today = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    _seed(db, status="final", game_date=today)
    with get_connection(db) as conn:
        _add_player(conn, 101, gp=11, minutes=348.0, pts=50, fga=22, fgm=12, usg_pct=0.20)

    raw = _full_game()
    requests: list[str] = []

    class _Response:
        status_code = 200

        def __init__(self, payload: dict[str, Any]) -> None:
            self._payload = payload

        def json(self) -> dict[str, Any]:
            return self._payload

    class _Client:
        def __init__(self, *args: Any, **kwargs: Any) -> None: ...

        def __enter__(self) -> _Client:
            return self

        def __exit__(self, *args: Any) -> None: ...

        def get(self, url: str, params: dict[str, Any] | None = None) -> _Response:
            requests.append(url)
            if url == espn_refresh.ESPN_SUMMARY_URL:
                return _Response(raw)
            comp = {
                "status": {"type": {"state": "post"}},
                "competitors": raw["header"]["competitions"][0]["competitors"],
            }
            return _Response({"events": [{"id": "1", "competitions": [comp]}]})

    monkeypatch.setattr(httpx, "Client", _Client)
    monkeypatch.setattr(espn_refresh, "_fetch_espn_boxscore", lambda **kwargs: _box())
    monkeypatch.setattr(espn_refresh, "sync_player_bios_in_db", lambda conn: {})

    first = espn_refresh.run_espn_incremental_refresh(seasons=[SEASON], db_path=db)
    assert (first["advanced_games"], first["games_finalized"], first["players_updated"]) == (1, 0, 0)
    with get_connection(db, read_only=True) as conn:
        gp, pts, usage = conn.execute(
            "SELECT gp, pts, usg_pct FROM fact_player_season_stats WHERE player_id = 101"
        ).fetchone()
        assert (gp, pts) == (11, 50)
        assert usage == pytest.approx(22 / 103, abs=1e-3)

    # Covered now, so the next run has nothing to fetch
    requests.clear()
    second = espn_refresh.run_espn_incremental_refresh(seasons=[SEASON], db_path=db)
    assert second["advanced_games"] == 0
    assert requests == []
