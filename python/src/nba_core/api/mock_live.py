"""Local development live NBA game simulator (strictly gated behind NBA_MOCK_LIVE=1).

Never enabled in AWS Lambda or production. Simulates 3 live games ticking every
5 seconds with realistic clock countdown, scoring plays (2PT/3PT/FT), updating
player box scores, quarter linescores, play-by-play, and win-probability curves.
"""

from __future__ import annotations

import os
import random
import threading
import time
from datetime import date
from typing import Any

from nba_core.pipeline.pbp_stints import in_game_home_win_prob


def mock_live_enabled() -> bool:
    return os.getenv("NBA_MOCK_LIVE", "").lower() in ("1", "true", "yes")


def _fmt_clock(secs: float) -> str:
    s = max(0.0, secs)
    if s < 60.0:
        return f"{s:.1f}"
    mins = int(s // 60)
    rem = int(s % 60)
    return f"{mins}:{rem:02d}"


def _elapsed(period: int, secs_rem: float) -> float:
    if period <= 4:
        return round((period - 1) * 720.0 + (720.0 - secs_rem), 1)
    return round(2880.0 + (period - 5) * 300.0 + (300.0 - secs_rem), 1)


def _make_player(
    pid: int,
    name: str,
    pos: str,
    starter: bool,
    mins: int,
    pts: int,
    reb: int,
    ast: int,
    fgm: int,
    fga: int,
    fg3m: int,
    fg3a: int,
    ftm: int,
    fta: int,
    pm: int,
) -> dict[str, Any]:
    return {
        "player_id": pid,
        "name": name,
        "jersey": "",
        "position": pos,
        "starter": starter,
        "minutes": f"{mins}:00",
        "minutes_sec": mins * 60,
        "pts": pts,
        "reb": reb,
        "oreb": max(0, reb // 4),
        "dreb": reb - max(0, reb // 4),
        "ast": ast,
        "stl": 1 if starter else 0,
        "blk": 1 if pos in ("C", "PF") else 0,
        "tov": 1 if starter else 0,
        "pf": 2 if starter else 1,
        "fgm": fgm,
        "fga": fga,
        "fg3m": fg3m,
        "fg3a": fg3a,
        "ftm": ftm,
        "fta": fta,
        "plus_minus": pm,
    }


def _aggregate_team_stats(players: list[dict[str, Any]]) -> dict[str, Any]:
    fgm = sum(p["fgm"] for p in players)
    fga = sum(p["fga"] for p in players)
    fg3m = sum(p["fg3m"] for p in players)
    fg3a = sum(p["fg3a"] for p in players)
    ftm = sum(p["ftm"] for p in players)
    fta = sum(p["fta"] for p in players)
    reb = sum(p["reb"] for p in players)
    oreb = sum(p["oreb"] for p in players)
    dreb = sum(p["dreb"] for p in players)
    ast = sum(p["ast"] for p in players)
    stl = sum(p["stl"] for p in players)
    blk = sum(p["blk"] for p in players)
    tov = sum(p["tov"] for p in players)
    pf = sum(p["pf"] for p in players)
    bench_pts = sum(p["pts"] for p in players if not p["starter"])
    return {
        "fgm": fgm,
        "fga": fga,
        "fg_pct": round(fgm / max(1, fga), 4),
        "fg3m": fg3m,
        "fg3a": fg3a,
        "fg3_pct": round(fg3m / max(1, fg3a), 4),
        "ftm": ftm,
        "fta": fta,
        "ft_pct": round(ftm / max(1, fta), 4),
        "reb": reb,
        "oreb": oreb,
        "dreb": dreb,
        "ast": ast,
        "stl": stl,
        "blk": blk,
        "tov": tov,
        "pf": pf,
        "pts_in_paint": max(18, (fgm - fg3m) * 2 - 4),
        "fast_break_pts": 12 + (stl * 2),
        "pts_from_tov": 14 + stl,
        "bench_pts": bench_pts,
        "biggest_lead": 9,
    }


class MockLiveEngine:
    """In-memory ticking simulator for 3 realistic live NBA games."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rng = random.Random(42)
        self._last_tick = time.monotonic()
        self._games = self._init_games()

    def _init_games(self) -> dict[str, dict[str, Any]]:
        today = date.today().isoformat()
        specs = [
            {
                "game_id": "mock_bos_lal",
                "game_date": today,
                "broadcast": "ESPN",
                "spread": "BOS -2.5",
                "over_under": 226.5,
                "arena": "Crypto.com Arena, Los Angeles (MOCK LIVE)",
                "period": 4,
                "secs_rem": 210.0,
                "away_team_id": 1610612738,
                "away_abbr": "BOS",
                "away_name": "Boston Celtics",
                "away_color": "#007A33",
                "away_record": "19-8",
                "away_quarters": [28, 29, 27, 24],
                "away_players": [
                    _make_player(1628369, "Jayson Tatum", "PF", True, 35, 31, 8, 5, 11, 21, 4, 9, 5, 6, 4),
                    _make_player(1627759, "Jaylen Brown", "SG", True, 34, 26, 6, 4, 10, 19, 2, 6, 4, 5, 2),
                    _make_player(1628401, "Derrick White", "PG", True, 33, 18, 4, 7, 6, 13, 4, 9, 2, 2, 5),
                    _make_player(204001, "Kristaps Porzingis", "C", True, 29, 17, 7, 2, 6, 12, 2, 5, 3, 4, 1),
                    _make_player(201950, "Jrue Holiday", "PG", True, 31, 10, 5, 6, 4, 9, 2, 5, 0, 0, 3),
                    _make_player(1630202, "Payton Pritchard", "PG", False, 19, 6, 2, 3, 2, 6, 2, 5, 0, 0, -2),
                ],
                "home_team_id": 1610612747,
                "home_abbr": "LAL",
                "home_name": "Los Angeles Lakers",
                "home_color": "#552583",
                "home_record": "20-6",
                "home_quarters": [27, 30, 26, 23],
                "home_players": [
                    _make_player(1629029, "Luka Doncic", "PG", True, 36, 34, 9, 9, 11, 22, 5, 11, 7, 8, 2),
                    _make_player(2544, "LeBron James", "SF", True, 34, 24, 7, 8, 9, 17, 2, 5, 4, 5, -1),
                    _make_player(1630559, "Austin Reaves", "SG", True, 32, 19, 4, 5, 7, 13, 3, 7, 2, 2, 1),
                    _make_player(1629060, "Rui Hachimura", "PF", True, 28, 13, 5, 1, 5, 10, 2, 4, 1, 2, -2),
                    _make_player(1629637, "Jaxson Hayes", "C", True, 25, 8, 9, 1, 4, 6, 0, 0, 0, 1, -3),
                    _make_player(1642261, "Dalton Knecht", "SG", False, 18, 8, 2, 1, 3, 7, 2, 5, 0, 0, -1),
                ],
            },
            {
                "game_id": "mock_okc_sas",
                "game_date": today,
                "broadcast": "Prime Video",
                "spread": "OKC -3.5",
                "over_under": 224.0,
                "arena": "Frost Bank Center, San Antonio (MOCK LIVE)",
                "period": 3,
                "secs_rem": 380.0,
                "away_team_id": 1610612760,
                "away_abbr": "OKC",
                "away_name": "Oklahoma City Thunder",
                "away_color": "#007AC1",
                "away_record": "19-8",
                "away_quarters": [30, 28, 20],
                "away_players": [
                    _make_player(1628983, "Shai Gilgeous-Alexander", "PG", True, 27, 27, 4, 6, 10, 18, 1, 3, 6, 6, 4),
                    _make_player(1631114, "Jalen Williams", "SF", True, 26, 18, 5, 4, 7, 13, 2, 4, 2, 2, 2),
                    _make_player(1631096, "Chet Holmgren", "C", True, 25, 15, 8, 2, 6, 11, 2, 5, 1, 2, 3),
                    _make_player(1629652, "Luguentz Dort", "SG", True, 24, 10, 3, 1, 3, 7, 3, 6, 1, 1, 1),
                    _make_player(1641717, "Cason Wallace", "PG", True, 22, 8, 2, 3, 3, 6, 2, 4, 0, 0, -1),
                ],
                "home_team_id": 1610612759,
                "home_abbr": "SAS",
                "home_name": "San Antonio Spurs",
                "home_color": "#C4CED4",
                "home_record": "23-5",
                "home_quarters": [28, 29, 19],
                "home_players": [
                    _make_player(1641705, "Victor Wembanyama", "C", True, 27, 29, 11, 4, 11, 19, 3, 7, 4, 5, 2),
                    _make_player(1628368, "De'Aaron Fox", "PG", True, 26, 19, 3, 7, 8, 15, 1, 4, 2, 3, -1),
                    _make_player(1642264, "Stephon Castle", "SG", True, 25, 12, 4, 5, 5, 10, 1, 3, 1, 2, -2),
                    _make_player(1630170, "Devin Vassell", "SF", True, 24, 10, 3, 2, 4, 9, 2, 5, 0, 0, -2),
                    _make_player(1631110, "Jeremy Sochan", "PF", True, 22, 6, 6, 2, 3, 6, 0, 1, 0, 0, -1),
                ],
            },
            {
                "game_id": "mock_nyk_den",
                "game_date": today,
                "broadcast": "NBA TV",
                "spread": "DEN -1.5",
                "over_under": 221.5,
                "arena": "Ball Arena, Denver (MOCK LIVE)",
                "period": 2,
                "secs_rem": 165.0,
                "away_team_id": 1610612752,
                "away_abbr": "NYK",
                "away_name": "New York Knicks",
                "away_color": "#006BB6",
                "away_record": "18-9",
                "away_quarters": [31, 23],
                "away_players": [
                    _make_player(1628973, "Jalen Brunson", "PG", True, 18, 18, 2, 5, 7, 13, 2, 5, 2, 2, 3),
                    _make_player(1626157, "Karl-Anthony Towns", "C", True, 17, 15, 9, 2, 6, 11, 2, 4, 1, 1, 2),
                    _make_player(1628969, "Mikal Bridges", "SF", True, 18, 11, 3, 2, 4, 8, 2, 4, 1, 1, 1),
                    _make_player(1628384, "OG Anunoby", "PF", True, 17, 10, 4, 1, 4, 7, 2, 4, 0, 0, 2),
                ],
                "home_team_id": 1610612743,
                "home_abbr": "DEN",
                "home_name": "Denver Nuggets",
                "home_color": "#0E2240",
                "home_record": "18-9",
                "home_quarters": [29, 23],
                "home_players": [
                    _make_player(203999, "Nikola Jokic", "C", True, 18, 19, 8, 7, 8, 12, 1, 2, 2, 2, 1),
                    _make_player(1627750, "Jamal Murray", "PG", True, 18, 14, 2, 4, 5, 11, 2, 5, 2, 2, -2),
                    _make_player(203932, "Aaron Gordon", "PF", True, 17, 11, 5, 2, 5, 8, 0, 1, 1, 2, -1),
                    _make_player(1631128, "Christian Braun", "SG", True, 17, 8, 3, 1, 3, 6, 1, 2, 1, 1, -1),
                ],
            },
        ]

        out: dict[str, dict[str, Any]] = {}
        for sp in specs:
            h_score = sum(sp["home_quarters"])
            a_score = sum(sp["away_quarters"])
            pbp: list[dict[str, Any]] = []
            # Seed initial PBP curve up to current elapsed time so the win-prob chart looks full immediately
            cur_elapsed = _elapsed(sp["period"], sp["secs_rem"])
            steps = 18
            seed_plays = [
                "makes 25-ft 3PT jumper",
                "makes driving layup",
                "makes 15-ft pullup jumper",
                "makes floating jump shot",
                "makes step-back 3PT jumper",
                "makes alley-oop dunk",
            ]
            for i in range(1, steps + 1):
                frac = i / steps
                el = round(cur_elapsed * frac, 1)
                p_num = min(4, int(el // 720) + 1)
                rem = max(0.0, 720.0 - (el - (p_num - 1) * 720.0))
                hs = int(round(h_score * frac))
                as_ = int(round(a_score * frac))
                wp = in_game_home_win_prob(
                    home_score=hs,
                    away_score=as_,
                    seconds_elapsed=el,
                    pregame_home_margin=1.5,
                )
                is_home_ev = i % 2 == 0
                side_players = sp["home_players"] if is_home_ev else sp["away_players"]
                scorer = side_players[i % len(side_players)]
                passer = side_players[(i + 1) % len(side_players)]
                action_txt = seed_plays[i % len(seed_plays)]
                pbp.append(
                    {
                        "event_num": i,
                        "period": p_num,
                        "clock": _fmt_clock(rem),
                        "seconds_elapsed": el,
                        "event_type": "made_shot",
                        "team_id": sp["home_team_id"] if is_home_ev else sp["away_team_id"],
                        "team_abbr": sp["home_abbr"] if is_home_ev else sp["away_abbr"],
                        "player_id": scorer["player_id"],
                        "description": f"{scorer['name']} {action_txt} ({passer['name']} assists)",
                        "home_score": hs,
                        "away_score": as_,
                        "home_win_prob": round(wp, 4),
                    }
                )
            sp["home_score"] = h_score
            sp["away_score"] = a_score
            sp["pbp"] = pbp
            sp["next_ev"] = steps + 1
            out[sp["game_id"]] = sp
        return out

    def maybe_tick(self, force: bool = False) -> bool:
        """Advance all 3 live games when >= 4.5 seconds have elapsed (or forced)."""
        with self._lock:
            now = time.monotonic()
            if not force and (now - self._last_tick) < 4.5:
                return False
            self._last_tick = now

            for g in self._games.values():
                # Advance game clock by 12-18s of game time
                g["secs_rem"] -= self._rng.uniform(11.0, 17.0)
                if g["secs_rem"] <= 0:
                    if g["period"] < 4:
                        g["period"] += 1
                        g["secs_rem"] = 720.0
                        g["home_quarters"].append(0)
                        g["away_quarters"].append(0)
                    else:
                        # Loop back to Q4 crunch time so local testing never stops!
                        g["secs_rem"] = 210.0

                # Pick scoring side & shot type
                is_home = self._rng.random() < 0.5
                pts_scored = self._rng.choices([2, 3, 2, 1, 0], weights=[40, 28, 12, 12, 8])[0]
                players = g["home_players"] if is_home else g["away_players"]
                scorer = self._rng.choice(players[:4])
                team_abbr = g["home_abbr"] if is_home else g["away_abbr"]
                team_id = g["home_team_id"] if is_home else g["away_team_id"]

                if pts_scored == 3:
                    scorer["pts"] += 3
                    scorer["fgm"] += 1
                    scorer["fga"] += 1
                    scorer["fg3m"] += 1
                    scorer["fg3a"] += 1
                    desc = f"{scorer['name']} makes 26-ft 3PT jumper"
                elif pts_scored == 2:
                    scorer["pts"] += 2
                    scorer["fgm"] += 1
                    scorer["fga"] += 1
                    desc = f"{scorer['name']} makes driving layup"
                elif pts_scored == 1:
                    scorer["pts"] += 1
                    scorer["ftm"] += 1
                    scorer["fta"] += 1
                    desc = f"{scorer['name']} makes free throw"
                else:
                    scorer["fga"] += 1
                    opp_players = g["away_players"] if is_home else g["home_players"]
                    rebber = self._rng.choice(opp_players[:4])
                    rebber["reb"] += 1
                    rebber["dreb"] += 1
                    desc = f"{scorer['name']} misses jumper ({rebber['name']} {rebber['reb']} REB)"

                if pts_scored > 0:
                    if is_home:
                        g["home_score"] += pts_scored
                        g["home_quarters"][-1] += pts_scored
                        for p in g["home_players"]:
                            if p["starter"]:
                                p["plus_minus"] += pts_scored
                        for p in g["away_players"]:
                            if p["starter"]:
                                p["plus_minus"] -= pts_scored
                    else:
                        g["away_score"] += pts_scored
                        g["away_quarters"][-1] += pts_scored
                        for p in g["away_players"]:
                            if p["starter"]:
                                p["plus_minus"] += pts_scored
                        for p in g["home_players"]:
                            if p["starter"]:
                                p["plus_minus"] -= pts_scored

                    # Occasional assist + running game stat totals
                    if pts_scored in (2, 3) and self._rng.random() < 0.65:
                        passer = self._rng.choice([p for p in players[:5] if p is not scorer])
                        passer["ast"] += 1
                        desc += f" ({scorer['pts']} PTS · {passer['name']} {passer['ast']} AST)"
                    else:
                        desc += f" ({scorer['pts']} PTS)"

                el = _elapsed(g["period"], g["secs_rem"])
                wp = in_game_home_win_prob(
                    home_score=g["home_score"],
                    away_score=g["away_score"],
                    seconds_elapsed=el,
                    pregame_home_margin=1.5,
                )
                g["pbp"].append(
                    {
                        "event_num": g["next_ev"],
                        "period": g["period"],
                        "clock": _fmt_clock(g["secs_rem"]),
                        "seconds_elapsed": el,
                        "event_type": "made_shot" if pts_scored > 0 else "missed_shot",
                        "team_id": team_id,
                        "team_abbr": team_abbr,
                        "player_id": scorer["player_id"],
                        "description": desc,
                        "home_score": g["home_score"],
                        "away_score": g["away_score"],
                        "home_win_prob": round(wp, 4),
                    }
                )
                g["next_ev"] += 1
            return True

    def get_scoreboard(self) -> dict[str, Any]:
        self.maybe_tick()
        with self._lock:
            games = []
            for g in self._games.values():
                clk = _fmt_clock(g["secs_rem"])
                h_lead = max(g["home_players"], key=lambda p: p["pts"])
                a_lead = max(g["away_players"], key=lambda p: p["pts"])
                games.append(
                    {
                        "game_id": g["game_id"],
                        "status": "live",
                        "status_text": f"Q{g['period']} {clk}",
                        "period": g["period"],
                        "game_clock": clk,
                        "broadcast": g.get("broadcast"),
                        "spread": g.get("spread"),
                        "over_under": g.get("over_under"),
                        "home_team_id": g["home_team_id"],
                        "home_abbr": g["home_abbr"],
                        "home_name": g["home_name"],
                        "home_color": g["home_color"],
                        "home_record": g["home_record"],
                        "home_score": g["home_score"],
                        "away_team_id": g["away_team_id"],
                        "away_abbr": g["away_abbr"],
                        "away_name": g["away_name"],
                        "away_color": g["away_color"],
                        "away_record": g["away_record"],
                        "away_score": g["away_score"],
                        "home_leader": {
                            "player_id": h_lead["player_id"],
                            "name": h_lead["name"],
                            "points": h_lead["pts"],
                            "rebounds": h_lead["reb"],
                            "assists": h_lead["ast"],
                        },
                        "away_leader": {
                            "player_id": a_lead["player_id"],
                            "name": a_lead["name"],
                            "points": a_lead["pts"],
                            "rebounds": a_lead["reb"],
                            "assists": a_lead["ast"],
                        },
                    }
                )
            return {
                "game_date": date.today().isoformat(),
                "source": "live_mock",
                "games": games,
            }

    def get_games_list(self, season: str) -> list[dict[str, Any]]:
        self.maybe_tick()
        with self._lock:
            out = []
            for g in self._games.values():
                clk = _fmt_clock(g["secs_rem"])
                wp = g["pbp"][-1]["home_win_prob"] if g["pbp"] else 0.5
                out.append(
                    {
                        "game_id": g["game_id"],
                        "season": season,
                        "game_date": g["game_date"],
                        "status": "live",
                        "status_text": f"Q{g['period']} {clk} · MOCK",
                        "broadcast": g.get("broadcast"),
                        "spread": g.get("spread"),
                        "over_under": g.get("over_under"),
                        "home_team_id": g["home_team_id"],
                        "home_abbr": g["home_abbr"],
                        "home_name": g["home_name"],
                        "home_color": g["home_color"],
                        "home_score": g["home_score"],
                        "home_record": g["home_record"],
                        "home_b2b": False,
                        "home_rest_days": 1,
                        "away_team_id": g["away_team_id"],
                        "away_abbr": g["away_abbr"],
                        "away_name": g["away_name"],
                        "away_color": g["away_color"],
                        "away_score": g["away_score"],
                        "away_record": g["away_record"],
                        "away_b2b": False,
                        "away_rest_days": 1,
                        "home_win_prob": wp,
                        "away_win_prob": round(1.0 - wp, 4),
                        "pred_home_margin": 1.5,
                        "pred_total": 226.5,
                        "has_pbp": True,
                        "has_shots": False,
                    }
                )
            return out

    def get_game_detail(self, game_id: str, season: str) -> dict[str, Any] | None:
        self.maybe_tick()
        with self._lock:
            g = self._games.get(game_id)
            if not g:
                return None
            clk = _fmt_clock(g["secs_rem"])
            wp = g["pbp"][-1]["home_win_prob"] if g["pbp"] else 0.5
            game_hdr = {
                "game_id": g["game_id"],
                "season": season,
                "game_date": g["game_date"],
                "status": "live",
                "status_text": f"Q{g['period']} {clk} · MOCK",
                "home_team_id": g["home_team_id"],
                "home_abbr": g["home_abbr"],
                "home_name": g["home_name"],
                "home_color": g["home_color"],
                "home_score": g["home_score"],
                "home_record": g["home_record"],
                "home_b2b": False,
                "home_rest_days": 1,
                "away_team_id": g["away_team_id"],
                "away_abbr": g["away_abbr"],
                "away_name": g["away_name"],
                "away_color": g["away_color"],
                "away_score": g["away_score"],
                "away_record": g["away_record"],
                "away_b2b": False,
                "away_rest_days": 1,
                "home_win_prob": wp,
                "away_win_prob": round(1.0 - wp, 4),
                "pred_home_margin": 1.5,
                "pred_total": 226.5,
                "has_pbp": True,
                "has_shots": False,
            }
            boxscore = {
                "game_id": g["game_id"],
                "status": "live",
                "status_text": f"Q{g['period']} {clk} · MOCK",
                "period": g["period"],
                "game_clock": clk,
                "arena": g["arena"],
                "attendance": 18997,
                "away": {
                    "team_id": g["away_team_id"],
                    "abbr": g["away_abbr"],
                    "name": g["away_name"],
                    "score": g["away_score"],
                    "periods": [
                        {"period": i, "period_type": "REGULAR", "score": sc}
                        for i, sc in enumerate(g["away_quarters"], start=1)
                    ],
                    "team_stats": _aggregate_team_stats(g["away_players"]),
                    "players": list(g["away_players"]),
                },
                "home": {
                    "team_id": g["home_team_id"],
                    "abbr": g["home_abbr"],
                    "name": g["home_name"],
                    "score": g["home_score"],
                    "periods": [
                        {"period": i, "period_type": "REGULAR", "score": sc}
                        for i, sc in enumerate(g["home_quarters"], start=1)
                    ],
                    "team_stats": _aggregate_team_stats(g["home_players"]),
                    "players": list(g["home_players"]),
                },
            }
            return {
                "game": game_hdr,
                "boxscore": boxscore,
                "pbp": list(g["pbp"]),
                "shots": None,
            }


_ENGINE: MockLiveEngine | None = None
_ENGINE_LOCK = threading.Lock()


def get_mock_engine() -> MockLiveEngine:
    global _ENGINE
    with _ENGINE_LOCK:
        if _ENGINE is None:
            _ENGINE = MockLiveEngine()
        return _ENGINE
