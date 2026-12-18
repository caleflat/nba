"""Live NBA CDN proxy with thread-safe in-memory TTL caching.

Fetches today's live scoreboard and per-game box scores directly from
`cdn.nba.com`, with short TTLs for live games, long TTLs for completed games,
and graceful fallbacks when offline or in test environments.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

import httpx

from nba_core.pipeline.ingest import NBA_HEADERS
from nba_core.pipeline.pbp_stints import parse_clock_to_seconds_remaining

logger = logging.getLogger(__name__)

CDN_SCOREBOARD_URL = "https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json"
CDN_BOX_URL = "https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{game_id}.json"

_CACHE_LOCK = threading.Lock()
_CACHE: dict[str, tuple[float, Any]] = {}


def _live_fetch_enabled() -> bool:
    return os.getenv("NBA_DISABLE_LIVE_CDN", "").lower() not in ("1", "true", "yes")


def _cache_get(key: str) -> Any | None:
    now = time.monotonic()
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if entry is None:
            return None
        expires_at, payload = entry
        if now >= expires_at:
            _CACHE.pop(key, None)
            return None
        return payload


def _cache_set(key: str, payload: Any, ttl_seconds: float) -> None:
    with _CACHE_LOCK:
        if len(_CACHE) > 256:
            # Evict expired entries first, then oldest half
            now = time.monotonic()
            expired = [k for k, (exp, _) in _CACHE.items() if now >= exp]
            for k in expired:
                _CACHE.pop(k, None)
            if len(_CACHE) > 256:
                for k in list(_CACHE.keys())[:64]:
                    _CACHE.pop(k, None)
        _CACHE[key] = (time.monotonic() + ttl_seconds, payload)


def _format_minutes(raw_clock: str | None) -> str:
    if not raw_clock:
        return "0:00"
    secs = int(round(parse_clock_to_seconds_remaining(str(raw_clock))))
    if secs <= 0:
        return "0:00"
    mins, rem = divmod(secs, 60)
    return f"{mins}:{rem:02d}"


def _format_game_clock(raw_clock: str | None) -> str:
    if not raw_clock:
        return ""
    s = str(raw_clock)
    if s.startswith("PT"):
        secs = parse_clock_to_seconds_remaining(s)
        mins = int(secs // 60)
        rem = secs - mins * 60
        if mins == 0 and rem < 60:
            return f"{rem:.1f}"
        return f"{mins}:{int(rem):02d}"
    return s.strip()


def fetch_live_scoreboard(timeout: float = 4.0) -> dict[str, Any] | None:
    """Fetch and cache `todaysScoreboard_00.json` from cdn.nba.com (30s TTL)."""
    if not _live_fetch_enabled():
        return None
    cache_key = "live:scoreboard"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(CDN_SCOREBOARD_URL, headers=NBA_HEADERS)
            if resp.status_code != 200:
                return None
            raw = resp.json()
    except Exception as exc:
        logger.debug("Live scoreboard fetch failed: %s", exc)
        return None

    sb = raw.get("scoreboard") or {}
    raw_games = sb.get("games") or []
    parsed_games: list[dict[str, Any]] = []
    for g in raw_games:
        status_code = int(g.get("gameStatus") or 1)
        status = "live" if status_code == 2 else ("final" if status_code == 3 else "scheduled")
        ht = g.get("homeTeam") or {}
        at = g.get("awayTeam") or {}
        leaders = g.get("gameLeaders") or {}
        h_lead = leaders.get("homeLeaders") or {}
        a_lead = leaders.get("awayLeaders") or {}

        def _fmt_leader(ld: dict[str, Any]) -> dict[str, Any] | None:
            pid = int(ld.get("personId") or 0)
            name = str(ld.get("name") or "").strip()
            if not pid or not name:
                return None
            return {
                "player_id": pid,
                "name": name,
                "points": int(ld.get("points") or 0),
                "rebounds": int(ld.get("rebounds") or 0),
                "assists": int(ld.get("assists") or 0),
            }

        h_score = int(ht.get("score") or 0) if status != "scheduled" else None
        a_score = int(at.get("score") or 0) if status != "scheduled" else None

        parsed_games.append(
            {
                "game_id": str(g.get("gameId") or ""),
                "status": status,
                "status_text": str(g.get("gameStatusText") or status.title()).strip(),
                "period": int(g.get("period") or 0),
                "game_clock": _format_game_clock(g.get("gameClock")),
                "home_team_id": int(ht.get("teamId") or 0),
                "home_abbr": str(ht.get("teamTricode") or ""),
                "home_name": f"{ht.get('teamCity', '')} {ht.get('teamName', '')}".strip()
                or str(ht.get("teamTricode") or ""),
                "home_record": f"{int(ht.get('wins') or 0)}-{int(ht.get('losses') or 0)}",
                "home_score": h_score,
                "away_team_id": int(at.get("teamId") or 0),
                "away_abbr": str(at.get("teamTricode") or ""),
                "away_name": f"{at.get('teamCity', '')} {at.get('teamName', '')}".strip()
                or str(at.get("teamTricode") or ""),
                "away_record": f"{int(at.get('wins') or 0)}-{int(at.get('losses') or 0)}",
                "away_score": a_score,
                "home_leader": _fmt_leader(h_lead),
                "away_leader": _fmt_leader(a_lead),
            }
        )

    result = {
        "game_date": str(sb.get("gameDate") or ""),
        "source": "live_cdn",
        "games": parsed_games,
    }
    _cache_set(cache_key, result, ttl_seconds=30.0)
    return result


def fetch_game_boxscore(game_id: str, timeout: float = 5.0) -> dict[str, Any] | None:
    """Fetch and cache per-game boxscore + linescore from cdn.nba.com."""
    if not _live_fetch_enabled():
        return None
    if not game_id or not game_id.isdigit():
        return None

    cache_key = f"live:boxscore:{game_id}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached if cached != "__MISS__" else None

    try:
        url = CDN_BOX_URL.format(game_id=game_id)
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(url, headers=NBA_HEADERS)
            if resp.status_code != 200:
                _cache_set(cache_key, "__MISS__", ttl_seconds=120.0)
                return None
            raw = resp.json()
    except Exception as exc:
        logger.debug("Boxscore fetch failed for %s: %s", game_id, exc)
        return None

    g = raw.get("game") or {}
    if not g:
        return None

    status_code = int(g.get("gameStatus") or 1)
    status = "live" if status_code == 2 else ("final" if status_code == 3 else "scheduled")

    def _parse_team(team_obj: dict[str, Any]) -> dict[str, Any]:
        periods = [
            {
                "period": int(p.get("period") or 0),
                "period_type": str(p.get("periodType") or "REGULAR"),
                "score": int(p.get("score") or 0),
            }
            for p in (team_obj.get("periods") or [])
        ]
        st = team_obj.get("statistics") or {}
        fgm = int(st.get("fieldGoalsMade") or 0)
        fga = int(st.get("fieldGoalsAttempted") or 0)
        fg3m = int(st.get("threePointersMade") or 0)
        fg3a = int(st.get("threePointersAttempted") or 0)
        ftm = int(st.get("freeThrowsMade") or 0)
        fta = int(st.get("freeThrowsAttempted") or 0)

        team_stats = {
            "fgm": fgm,
            "fga": fga,
            "fg_pct": round(fgm / fga, 4) if fga > 0 else 0.0,
            "fg3m": fg3m,
            "fg3a": fg3a,
            "fg3_pct": round(fg3m / fg3a, 4) if fg3a > 0 else 0.0,
            "ftm": ftm,
            "fta": fta,
            "ft_pct": round(ftm / fta, 4) if fta > 0 else 0.0,
            "reb": int(st.get("reboundsTotal") or 0),
            "oreb": int(st.get("reboundsOffensive") or 0),
            "dreb": int(st.get("reboundsDefensive") or 0),
            "ast": int(st.get("assists") or 0),
            "stl": int(st.get("steals") or 0),
            "blk": int(st.get("blocks") or 0),
            "tov": int(st.get("turnovers") or st.get("turnoversTotal") or 0),
            "pf": int(st.get("foulsPersonal") or 0),
            "pts_in_paint": int(st.get("pointsInThePaint") or 0),
            "fast_break_pts": int(st.get("pointsFastBreak") or 0),
            "pts_from_tov": int(st.get("pointsFromTurnovers") or 0),
            "bench_pts": int(st.get("benchPoints") or 0),
            "biggest_lead": int(st.get("biggestLead") or 0),
        }

        players: list[dict[str, Any]] = []
        for pl in team_obj.get("players") or []:
            pid = int(pl.get("personId") or 0)
            if not pid:
                continue
            ps = pl.get("statistics") or {}
            played = str(pl.get("played") or "0") == "1"
            mins_sec = parse_clock_to_seconds_remaining(str(ps.get("minutes") or "PT00M00.00S"))
            if not played and mins_sec <= 0:
                continue
            players.append(
                {
                    "player_id": pid,
                    "name": str(pl.get("name") or pl.get("nameI") or f"Player {pid}"),
                    "jersey": str(pl.get("jerseyNum") or ""),
                    "position": str(pl.get("position") or ""),
                    "starter": str(pl.get("starter") or "0") == "1",
                    "minutes": _format_minutes(ps.get("minutes")),
                    "minutes_sec": int(round(mins_sec)),
                    "pts": int(ps.get("points") or 0),
                    "reb": int(ps.get("reboundsTotal") or 0),
                    "oreb": int(ps.get("reboundsOffensive") or 0),
                    "dreb": int(ps.get("reboundsDefensive") or 0),
                    "ast": int(ps.get("assists") or 0),
                    "stl": int(ps.get("steals") or 0),
                    "blk": int(ps.get("blocks") or 0),
                    "tov": int(ps.get("turnovers") or 0),
                    "pf": int(ps.get("foulsPersonal") or 0),
                    "fgm": int(ps.get("fieldGoalsMade") or 0),
                    "fga": int(ps.get("fieldGoalsAttempted") or 0),
                    "fg3m": int(ps.get("threePointersMade") or 0),
                    "fg3a": int(ps.get("threePointersAttempted") or 0),
                    "ftm": int(ps.get("freeThrowsMade") or 0),
                    "fta": int(ps.get("freeThrowsAttempted") or 0),
                    "plus_minus": int(round(float(ps.get("plusMinusPoints") or 0))),
                }
            )

        # Starters first (by minutes), then bench (by minutes)
        players.sort(key=lambda p: (0 if p["starter"] else 1, -p["minutes_sec"], -p["pts"]))

        return {
            "team_id": int(team_obj.get("teamId") or 0),
            "abbr": str(team_obj.get("teamTricode") or ""),
            "name": f"{team_obj.get('teamCity', '')} {team_obj.get('teamName', '')}".strip(),
            "score": int(team_obj.get("score") or 0),
            "periods": periods,
            "team_stats": team_stats,
            "players": players,
        }

    arena = g.get("arena") or {}
    arena_label = ", ".join(
        p for p in [str(arena.get("arenaName") or "").strip(), str(arena.get("arenaCity") or "").strip()] if p
    )

    payload = {
        "game_id": game_id,
        "status": status,
        "status_text": str(g.get("gameStatusText") or status.title()).strip(),
        "period": int(g.get("period") or 0),
        "game_clock": _format_game_clock(g.get("gameClock")),
        "arena": arena_label or None,
        "attendance": int(g.get("attendance") or 0) or None,
        "away": _parse_team(g.get("awayTeam") or {}),
        "home": _parse_team(g.get("homeTeam") or {}),
    }

    ttl = 86400.0 if status == "final" else 45.0
    _cache_set(cache_key, payload, ttl_seconds=ttl)
    return payload
