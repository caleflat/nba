"""Live NBA data proxy with thread-safe in-memory TTL caching.

Primary source: `cdn.nba.com` (official NBA live JSON feeds).
Automatic fallback: `site.api.espn.com` (works reliably from AWS Lambda IPs
where `cdn.nba.com` Akamai rules may return 403).
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
import unicodedata
from typing import Any

import httpx

from nba_core.pipeline.cdn_ingest import _classify_shot_zone
from nba_core.pipeline.ingest import NBA_HEADERS
from nba_core.pipeline.pbp_stints import (
    in_game_home_win_prob,
    parse_clock_to_seconds_remaining,
    period_and_clock_to_elapsed,
)

logger = logging.getLogger(__name__)

CDN_SCOREBOARD_URL = "https://cdn.nba.com/static/json/liveData/scoreboard/todaysScoreboard_00.json"
CDN_BOX_URL = "https://cdn.nba.com/static/json/liveData/boxscore/boxscore_{game_id}.json"
CDN_PBP_URL = "https://cdn.nba.com/static/json/liveData/playbyplay/playbyplay_{game_id}.json"
ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
ESPN_SUMMARY_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary"
ESPN_INJURIES_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"

ESPN_TO_NBA_ABBR = {
    "GS": "GSW",
    "NO": "NOP",
    "NY": "NYK",
    "SA": "SAS",
    "UTAH": "UTA",
    "WSH": "WAS",
}

_CACHE_LOCK = threading.Lock()
_CACHE: dict[str, tuple[float, Any]] = {}


def _live_fetch_enabled() -> bool:
    return os.getenv("NBA_DISABLE_LIVE_CDN", "").lower() not in ("1", "true", "yes")


def _norm_abbr(raw: str) -> str:
    up = str(raw or "").strip().upper()
    return ESPN_TO_NBA_ABBR.get(up, up)


_LATIN_TRANSLIT = str.maketrans(
    {"đ": "d", "ð": "d", "ł": "l", "ø": "o", "ß": "ss", "æ": "ae", "œ": "oe"}
)
_NAME_SUFFIXES = frozenset({"jr", "sr", "ii", "iii", "iv", "v"})


def _fold_accents(text: str) -> str:
    """Fold Unicode diacritics and special Latin letters to lowercase ASCII."""
    nfkd = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower().translate(
        _LATIN_TRANSLIT
    )


def _norm_name(name: str) -> str:
    """Fold accents, punctuation, and trailing generational suffixes for cross-source matching."""
    folded = re.sub(r"[^a-z0-9\s]", "", _fold_accents(name))
    tokens = folded.split()
    while len(tokens) > 1 and tokens[-1] in _NAME_SUFFIXES:
        tokens.pop()
    return "".join(tokens)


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
    s = str(raw_clock).strip()
    if s.startswith("PT"):
        secs = int(round(parse_clock_to_seconds_remaining(s)))
        if secs <= 0:
            return "0:00"
        mins, rem = divmod(secs, 60)
        return f"{mins}:{rem:02d}"
    if ":" in s:
        return s
    try:
        return f"{int(float(s))}:00"
    except ValueError:
        return s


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


def _parse_made_att(val: str) -> tuple[int, int]:
    parts = str(val or "0-0").split("-")
    if len(parts) == 2:
        try:
            return int(parts[0]), int(parts[1])
        except ValueError:
            return 0, 0
    return 0, 0


def _safe_int(val: Any) -> int:
    try:
        return int(round(float(str(val).replace("+", ""))))
    except Exception:
        return 0


def _extract_espn_broadcast(comp: dict[str, Any]) -> str | None:
    """Return national broadcast network if present, otherwise NBA LP or first available channel."""
    direct = str(comp.get("broadcast") or "").strip()
    if direct:
        return direct
    national: list[str] = []
    other: list[str] = []
    has_lp = False
    for b in comp.get("broadcasts") or []:
        market = str(b.get("market") or "").lower()
        for raw_name in b.get("names") or []:
            name = str(raw_name or "").strip()
            if not name:
                continue
            if market == "national":
                if name not in national:
                    national.append(name)
            elif "league pass" in name.lower():
                has_lp = True
            elif name not in other:
                other.append(name)
    if national:
        return " / ".join(national[:2])
    if has_lp:
        return "NBA LP"
    return other[0] if other else None


def _extract_espn_odds(comp: dict[str, Any]) -> tuple[str | None, float | None]:
    """Extract consensus/DraftKings point spread (e.g. 'POR -4.5') and over/under total."""
    odds_list = comp.get("odds") or []
    if not odds_list:
        return None, None
    o = odds_list[0] or {}
    raw_details = str(o.get("details") or "").strip()
    spread: str | None = None
    if raw_details:
        parts = raw_details.split()
        if len(parts) == 2:
            spread = f"{_norm_abbr(parts[0])} {parts[1]}"
        else:
            spread = raw_details
    ou_raw = o.get("overUnder")
    ou: float | None = None
    if ou_raw is not None:
        try:
            ou = round(float(ou_raw), 1)
        except (TypeError, ValueError):
            ou = None
    return spread, ou


def _fetch_espn_scoreboard(
    date_iso: str | None = None,
    *,
    nba_game_lookup: dict[tuple[str, str, str], str] | None = None,
    team_id_by_abbr: dict[str, int] | None = None,
    timeout: float = 5.0,
) -> dict[str, Any] | None:
    """Fetch today's or a specific date's scoreboard from ESPN's public NBA API."""
    params = {}
    if date_iso:
        params["dates"] = date_iso.replace("-", "")
    cache_key = f"espn:scoreboard:{date_iso or 'today'}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(ESPN_SCOREBOARD_URL, params=params)
            if resp.status_code != 200:
                return None
            raw = resp.json()
    except Exception as exc:
        logger.debug("ESPN scoreboard fetch failed: %s", exc)
        return None

    day = (raw.get("day") or {}).get("date") or date_iso or ""
    parsed_games: list[dict[str, Any]] = []
    for ev in raw.get("events") or []:
        comps = ev.get("competitions") or []
        if not comps:
            continue
        comp = comps[0]
        st_type = (comp.get("status") or {}).get("type") or {}
        state = str(st_type.get("state") or "pre")
        status = "live" if state == "in" else ("final" if state == "post" else "scheduled")
        status_text = str(st_type.get("shortDetail") or st_type.get("description") or status.title())
        period = int((comp.get("status") or {}).get("period") or 0)
        clock = str((comp.get("status") or {}).get("displayClock") or "")

        competitors = comp.get("competitors") or []
        home_c = next((c for c in competitors if c.get("homeAway") == "home"), None)
        away_c = next((c for c in competitors if c.get("homeAway") == "away"), None)
        if not home_c or not away_c:
            continue

        h_abbr = _norm_abbr((home_c.get("team") or {}).get("abbreviation", ""))
        a_abbr = _norm_abbr((away_c.get("team") or {}).get("abbreviation", ""))
        h_name = str((home_c.get("team") or {}).get("displayName") or h_abbr)
        a_name = str((away_c.get("team") or {}).get("displayName") or a_abbr)
        h_rec = ((home_c.get("records") or [{}])[0]).get("summary") or "0-0"
        a_rec = ((away_c.get("records") or [{}])[0]).get("summary") or "0-0"
        h_score = _safe_int(home_c.get("score")) if status != "scheduled" else None
        a_score = _safe_int(away_c.get("score")) if status != "scheduled" else None

        # Prefer matching official NBA game_id from DuckDB so /games/{id} resolves cleanly
        nba_gid = None
        if nba_game_lookup and day:
            nba_gid = nba_game_lookup.get((day, h_abbr, a_abbr))
        game_id = nba_gid or str(ev.get("id") or "")

        spread, over_under = _extract_espn_odds(comp)
        parsed_games.append(
            {
                "game_id": game_id,
                "espn_event_id": str(ev.get("id") or ""),
                "status": status,
                "status_text": status_text,
                "period": period,
                "game_clock": clock,
                "broadcast": _extract_espn_broadcast(comp),
                "spread": spread,
                "over_under": over_under,
                "home_team_id": (team_id_by_abbr or {}).get(h_abbr, 0),
                "home_abbr": h_abbr,
                "home_name": h_name,
                "home_record": str(h_rec),
                "home_score": h_score,
                "away_team_id": (team_id_by_abbr or {}).get(a_abbr, 0),
                "away_abbr": a_abbr,
                "away_name": a_name,
                "away_record": str(a_rec),
                "away_score": a_score,
                "home_leader": None,
                "away_leader": None,
            }
        )

    result = {
        "game_date": str(day),
        "source": "live_espn",
        "games": parsed_games,
    }
    ttl = 30.0 if not date_iso else 3600.0
    _cache_set(cache_key, result, ttl_seconds=ttl)
    return result


def fetch_live_scoreboard(
    *,
    nba_game_lookup: dict[tuple[str, str, str], str] | None = None,
    team_id_by_abbr: dict[str, int] | None = None,
    timeout: float = 4.0,
) -> dict[str, Any] | None:
    """Fetch and cache today's live scoreboard (NBA CDN primary, ESPN fallback)."""
    if not _live_fetch_enabled():
        return None
    cache_key = "live:scoreboard"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    # 1. Try official NBA CDN first
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(CDN_SCOREBOARD_URL, headers=NBA_HEADERS)
            if resp.status_code == 200:
                raw = resp.json()
                sb = raw.get("scoreboard") or {}
                raw_games = sb.get("games") or []
                parsed_games: list[dict[str, Any]] = []
                for g in raw_games:
                    status_code = int(g.get("gameStatus") or 1)
                    status = (
                        "live"
                        if status_code == 2
                        else ("final" if status_code == 3 else "scheduled")
                    )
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

                if parsed_games:
                    result = {
                        "game_date": str(sb.get("gameDate") or ""),
                        "source": "live_cdn",
                        "games": parsed_games,
                    }
                    _cache_set(cache_key, result, ttl_seconds=30.0)
                    return result
    except Exception as exc:
        logger.debug("NBA CDN scoreboard failed: %s", exc)

    # 2. Fallback to ESPN public scoreboard (works reliably from AWS Lambda)
    espn = _fetch_espn_scoreboard(
        nba_game_lookup=nba_game_lookup,
        team_id_by_abbr=team_id_by_abbr,
        timeout=timeout,
    )
    if espn and espn["games"]:
        _cache_set(cache_key, espn, ttl_seconds=30.0)
        return espn
    return None


def _fetch_espn_game_summary(
    *, game_date: str, home_abbr: str, away_abbr: str, timeout: float
) -> dict[str, Any] | None:
    """Find a game on ESPN's scoreboard by (date, home, away) and fetch its raw summary."""
    sb = _fetch_espn_scoreboard(date_iso=game_date, timeout=timeout)
    if not sb or not sb["games"]:
        return None

    match = next(
        (
            g
            for g in sb["games"]
            if g["home_abbr"] == home_abbr.upper() and g["away_abbr"] == away_abbr.upper()
        ),
        None,
    )
    if not match or not match.get("espn_event_id"):
        return None

    espn_id = match["espn_event_id"]
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(ESPN_SUMMARY_URL, params={"event": espn_id})
            if resp.status_code != 200:
                return None
            return resp.json()
    except Exception as exc:
        logger.debug("ESPN summary fetch failed for %s: %s", espn_id, exc)
        return None


def _fetch_espn_boxscore(
    *,
    game_id: str,
    game_date: str,
    home_abbr: str,
    away_abbr: str,
    player_id_by_norm_name: dict[str, int] | None = None,
    timeout: float = 6.0,
    raw_summary: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Resolve an NBA game by (date, home, away) on ESPN and parse its full boxscore + linescore.

    Pass `raw_summary` to parse an ESPN summary that has already been fetched.
    """
    raw = raw_summary
    if raw is None:
        raw = _fetch_espn_game_summary(
            game_date=game_date, home_abbr=home_abbr, away_abbr=away_abbr, timeout=timeout
        )
    if not raw:
        return None

    header = raw.get("header") or {}
    h_comp = (header.get("competitions") or [{}])[0]
    st_type = (h_comp.get("status") or {}).get("type") or {}
    state = str(st_type.get("state") or "post")
    status = "live" if state == "in" else ("final" if state == "post" else "scheduled")
    status_text = str(st_type.get("shortDetail") or st_type.get("description") or status.title())
    period = int((h_comp.get("status") or {}).get("period") or 0)
    clock = str((h_comp.get("status") or {}).get("displayClock") or "")

    # Linescores and ESPN team ID -> NBA abbr map from header competitors
    linescores_by_abbr: dict[str, list[dict[str, Any]]] = {}
    scores_by_abbr: dict[str, int] = {}
    espn_tid_to_abbr: dict[str, str] = {}
    for c in h_comp.get("competitors") or []:
        t_info = c.get("team") or {}
        ab = _norm_abbr(t_info.get("abbreviation", ""))
        if t_info.get("id"):
            espn_tid_to_abbr[str(t_info["id"])] = ab
        scores_by_abbr[ab] = _safe_int(c.get("score"))
        linescores_by_abbr[ab] = [
            {
                "period": idx,
                "period_type": "REGULAR" if idx <= 4 else "OVERTIME",
                "score": _safe_int(ls.get("displayValue") or ls.get("value")),
            }
            for idx, ls in enumerate(c.get("linescores") or [], start=1)
        ]

    bs = raw.get("boxscore") or {}
    team_stats_by_abbr: dict[str, dict[str, Any]] = {}
    for t_entry in bs.get("teams") or []:
        ab = _norm_abbr((t_entry.get("team") or {}).get("abbreviation", ""))
        kv = {str(s.get("name") or ""): str(s.get("displayValue") or "0") for s in (t_entry.get("statistics") or [])}
        fgm, fga = _parse_made_att(kv.get("fieldGoalsMade-fieldGoalsAttempted", "0-0"))
        fg3m, fg3a = _parse_made_att(kv.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted", "0-0"))
        ftm, fta = _parse_made_att(kv.get("freeThrowsMade-freeThrowsAttempted", "0-0"))
        team_stats_by_abbr[ab] = {
            "fgm": fgm,
            "fga": fga,
            "fg_pct": round(fgm / fga, 4) if fga > 0 else 0.0,
            "fg3m": fg3m,
            "fg3a": fg3a,
            "fg3_pct": round(fg3m / fg3a, 4) if fg3a > 0 else 0.0,
            "ftm": ftm,
            "fta": fta,
            "ft_pct": round(ftm / fta, 4) if fta > 0 else 0.0,
            "reb": _safe_int(kv.get("totalRebounds")),
            "oreb": _safe_int(kv.get("offensiveRebounds")),
            "dreb": _safe_int(kv.get("defensiveRebounds")),
            "ast": _safe_int(kv.get("assists")),
            "stl": _safe_int(kv.get("steals")),
            "blk": _safe_int(kv.get("blocks")),
            "tov": _safe_int(kv.get("turnovers") or kv.get("totalTurnovers")),
            "pf": _safe_int(kv.get("fouls")),
            "pts_in_paint": _safe_int(kv.get("pointsInPaint")),
            "fast_break_pts": _safe_int(kv.get("fastBreakPoints")),
            "pts_from_tov": _safe_int(kv.get("turnoverPoints")),
            "bench_pts": 0,
            "biggest_lead": _safe_int(kv.get("largestLead")),
        }

    players_by_abbr: dict[str, list[dict[str, Any]]] = {}
    names_by_abbr: dict[str, str] = {}
    for p_entry in bs.get("players") or []:
        t_obj = p_entry.get("team") or {}
        ab = _norm_abbr(t_obj.get("abbreviation", ""))
        names_by_abbr[ab] = str(t_obj.get("displayName") or ab)
        stat_blocks = p_entry.get("statistics") or []
        if not stat_blocks:
            players_by_abbr[ab] = []
            continue
        labels = [str(x).upper() for x in (stat_blocks[0].get("labels") or [])]
        lbl_idx = {lbl: i for i, lbl in enumerate(labels)}

        parsed_list: list[dict[str, Any]] = []
        bench_pts = 0
        for ath in stat_blocks[0].get("athletes") or []:
            if ath.get("didNotPlay"):
                continue
            st_vals = ath.get("stats") or []
            if not st_vals:
                continue

            def _val(col: str, default: str = "0") -> str:
                i = lbl_idx.get(col)
                return str(st_vals[i]) if i is not None and i < len(st_vals) else default

            a_obj = ath.get("athlete") or {}
            full_name = str(a_obj.get("displayName") or "")
            mapped_pid = (player_id_by_norm_name or {}).get(_norm_name(full_name))
            pid = mapped_pid or _safe_int(a_obj.get("id"))
            fgm, fga = _parse_made_att(_val("FG", "0-0"))
            fg3m, fg3a = _parse_made_att(_val("3PT", "0-0"))
            ftm, fta = _parse_made_att(_val("FT", "0-0"))
            mins_raw = _val("MIN", "0")
            mins_sec = _safe_int(mins_raw.split(":")[0]) * 60
            pts = _safe_int(_val("PTS"))
            is_starter = bool(ath.get("starter"))
            if not is_starter:
                bench_pts += pts

            parsed_list.append(
                {
                    "player_id": pid,
                    "name": full_name,
                    "jersey": str(a_obj.get("jersey") or ""),
                    "position": str((a_obj.get("position") or {}).get("abbreviation") or ""),
                    "starter": is_starter,
                    "minutes": _format_minutes(mins_raw),
                    "minutes_sec": mins_sec,
                    "pts": pts,
                    "reb": _safe_int(_val("REB")),
                    "oreb": _safe_int(_val("OREB")),
                    "dreb": _safe_int(_val("DREB")),
                    "ast": _safe_int(_val("AST")),
                    "stl": _safe_int(_val("STL")),
                    "blk": _safe_int(_val("BLK")),
                    "tov": _safe_int(_val("TO")),
                    "pf": _safe_int(_val("PF")),
                    "fgm": fgm,
                    "fga": fga,
                    "fg3m": fg3m,
                    "fg3a": fg3a,
                    "ftm": ftm,
                    "fta": fta,
                    "plus_minus": _safe_int(_val("+/-")),
                }
            )

        parsed_list.sort(key=lambda p: (0 if p["starter"] else 1, -p["minutes_sec"], -p["pts"]))
        players_by_abbr[ab] = parsed_list
        if ab in team_stats_by_abbr:
            team_stats_by_abbr[ab]["bench_pts"] = bench_pts

    h_ab = home_abbr.upper()
    a_ab = away_abbr.upper()
    if not players_by_abbr.get(h_ab) and not players_by_abbr.get(a_ab):
        return None

    venue = (raw.get("gameInfo") or {}).get("venue") or {}
    v_addr = venue.get("address") or {}
    arena_label = ", ".join(
        p for p in [str(venue.get("fullName") or "").strip(), str(v_addr.get("city") or "").strip()] if p
    )
    attendance = _safe_int((raw.get("gameInfo") or {}).get("attendance")) or None

    empty_stats = {
        "fgm": 0, "fga": 0, "fg_pct": 0.0,
        "fg3m": 0, "fg3a": 0, "fg3_pct": 0.0,
        "ftm": 0, "fta": 0, "ft_pct": 0.0,
        "reb": 0, "oreb": 0, "dreb": 0, "ast": 0, "stl": 0, "blk": 0, "tov": 0, "pf": 0,
        "pts_in_paint": 0, "fast_break_pts": 0, "pts_from_tov": 0, "bench_pts": 0, "biggest_lead": 0,
    }

    # Parse live Play-by-Play + Win Probability from ESPN summary
    wp_by_play_id: dict[str, float] = {}
    for wp_item in raw.get("winprobability") or []:
        pid_key = str(wp_item.get("playId") or "")
        if pid_key and wp_item.get("homeWinPercentage") is not None:
            try:
                wp_by_play_id[pid_key] = float(wp_item["homeWinPercentage"])
            except (TypeError, ValueError):
                pass

    def _clock_to_elapsed(p_num: int, clk: str) -> float:
        rem = 0.0
        s = str(clk or "").strip()
        try:
            if ":" in s:
                m_str, s_str = s.split(":", 1)
                rem = int(m_str) * 60.0 + float(s_str)
            elif s:
                rem = float(s)
        except ValueError:
            rem = 0.0
        if p_num <= 4:
            return max(0.0, (p_num - 1) * 720.0 + (720.0 - rem))
        return max(2880.0, 2880.0 + (p_num - 5) * 300.0 + (300.0 - rem))

    live_pbp: list[dict[str, Any]] = []
    live_shots: list[dict[str, Any]] = []
    espn_ath_name_by_id: dict[str, str] = {}
    for p_entry in bs.get("players") or []:
        for st_blk in p_entry.get("statistics") or []:
            for ath in st_blk.get("athletes") or []:
                ao = ath.get("athlete") or {}
                if ao.get("id") and ao.get("displayName"):
                    espn_ath_name_by_id[str(ao["id"])] = str(ao["displayName"])

    last_wp = 0.5
    p_pts: dict[str, int] = {}
    p_ast: dict[str, int] = {}
    p_reb: dict[str, int] = {}
    p_blk: dict[str, int] = {}
    p_stl: dict[str, int] = {}
    p_tov: dict[str, int] = {}
    p_pf: dict[str, int] = {}

    for idx, pl in enumerate(raw.get("plays") or [], start=1):
        text = " ".join(str(pl.get("text") or "").split())
        if not text:
            continue
        p_num = int((pl.get("period") or {}).get("number") or 1)
        clk_disp = str((pl.get("clock") or {}).get("displayValue") or "0:00")
        play_id = str(pl.get("id") or "")
        if play_id in wp_by_play_id:
            last_wp = wp_by_play_id[play_id]
        t_id_str = str((pl.get("team") or {}).get("id") or "")
        type_text = str((pl.get("type") or {}).get("text") or "play")
        type_lower = type_text.lower()
        text_lower = text.lower()
        pids = [
            str((part.get("athlete") or {}).get("id") or "")
            for part in (pl.get("participants") or [])
            if (part.get("athlete") or {}).get("id")
        ]
        p0 = pids[0] if len(pids) >= 1 else ""
        p1 = pids[1] if len(pids) >= 2 else ""

        score_val = _safe_int(pl.get("scoreValue"))
        if pl.get("scoringPlay") and score_val > 0 and p0:
            p_pts[p0] = p_pts.get(p0, 0) + score_val
            ast_m = re.search(r"\(([^()]+?)\s+assists\)$", text, flags=re.IGNORECASE)
            if p1 and ast_m:
                p_ast[p1] = p_ast.get(p1, 0) + 1
                assister = ast_m.group(1).strip()
                text = f"{text[:ast_m.start()].rstrip()} ({p_pts[p0]} PTS · {assister} {p_ast[p1]} AST)"
            else:
                text = f"{text} ({p_pts[p0]} PTS)"
        elif " blocks " in text_lower and p1:
            p_blk[p1] = p_blk.get(p1, 0) + 1
            text = f"{text} ({p_blk[p1]} BLK)"
        elif "rebound" in type_lower and p0 and "team rebound" not in text_lower:
            p_reb[p0] = p_reb.get(p0, 0) + 1
            text = f"{text} ({p_reb[p0]} REB)"
        elif (
            "turnover" in type_lower
            or "turnover" in text_lower
            or "bad pass" in text_lower
            or "lost ball" in text_lower
            or "traveling" in text_lower
        ) and p0 and "shot clock" not in text_lower and "team" not in text_lower:
            p_tov[p0] = p_tov.get(p0, 0) + 1
            stl_m = re.search(r"\(([^()]+?)\s+steals\)$", text, flags=re.IGNORECASE)
            if p1 and stl_m:
                p_stl[p1] = p_stl.get(p1, 0) + 1
                stealer = stl_m.group(1).strip()
                text = f"{text[:stl_m.start()].rstrip()} ({p_tov[p0]} TOV · {stealer} {p_stl[p1]} STL)"
            else:
                text = f"{text} ({p_tov[p0]} TOV)"
        elif (
            "foul" in type_lower
            and "technical" not in type_lower
            and "defensive 3" not in type_lower
            and p0
        ):
            p_pf[p0] = p_pf.get(p0, 0) + 1
            text = f"{text} ({p_pf[p0]} PF)"

        live_pbp.append(
            {
                "event_num": _safe_int(pl.get("sequenceNumber")) or idx,
                "period": p_num,
                "clock": clk_disp,
                "seconds_elapsed": round(_clock_to_elapsed(p_num, clk_disp), 1),
                "event_type": type_text,
                "team_id": None,
                "team_abbr": espn_tid_to_abbr.get(t_id_str),
                "player_id": None,
                "description": text,
                "home_score": _safe_int(pl.get("homeScore")),
                "away_score": _safe_int(pl.get("awayScore")),
                "home_win_prob": round(last_wp, 4),
            }
        )

        # Extract live shot coordinates (excluding free throws) for real-time GameCast shot charts
        if pl.get("shootingPlay") and "free throw" not in text_lower:
            coord = pl.get("coordinate") or {}
            rx, ry = coord.get("x"), coord.get("y")
            if rx is not None and ry is not None:
                try:
                    fx, fy = float(rx), float(ry)
                    if 0.0 <= fx <= 50.0 and -5.0 <= fy <= 47.0:
                        loc_x = round((fx - 25.0) * 10.0, 1)
                        loc_y = round(fy * 10.0, 1)
                        raw_p_name = (
                            espn_ath_name_by_id.get(p0)
                            or text.split(" makes ")[0].split(" misses ")[0].strip()
                        )
                        nba_pid = (player_id_by_norm_name or {}).get(_norm_name(raw_p_name)) or _safe_int(p0)
                        t_abbr = espn_tid_to_abbr.get(t_id_str, "")
                        if raw_p_name and nba_pid and t_abbr:
                            is_three = score_val == 3 or "three point" in text_lower or "3-pt" in text_lower
                            zone_basic, zone_area, _zone_range, dist = _classify_shot_zone(
                                loc_x, loc_y, is_three
                            )
                            live_shots.append(
                                {
                                    "shot_id": f"{game_id}_{pl.get('sequenceNumber') or pl.get('id') or idx}",
                                    "player_id": nba_pid,
                                    "player_name": raw_p_name,
                                    "team_abbr": t_abbr,
                                    "period": p_num,
                                    "shot_zone_basic": zone_basic,
                                    "shot_zone_area": zone_area,
                                    "shot_distance": round(dist, 1),
                                    "loc_x": loc_x,
                                    "loc_y": loc_y,
                                    "shot_made": bool(pl.get("scoringPlay")),
                                    "shot_value": 3 if is_three else 2,
                                    "action_type": type_text,
                                }
                            )
                except (TypeError, ValueError):
                    pass

    return {
        "game_id": game_id,
        "status": status,
        "status_text": status_text,
        "period": period,
        "game_clock": clock,
        "arena": arena_label or None,
        "attendance": attendance,
        "away": {
            "team_id": 0,
            "abbr": a_ab,
            "name": names_by_abbr.get(a_ab, a_ab),
            "score": scores_by_abbr.get(a_ab, 0),
            "periods": linescores_by_abbr.get(a_ab, []),
            "team_stats": team_stats_by_abbr.get(a_ab, empty_stats),
            "players": players_by_abbr.get(a_ab, []),
        },
        "home": {
            "team_id": 0,
            "abbr": h_ab,
            "name": names_by_abbr.get(h_ab, h_ab),
            "score": scores_by_abbr.get(h_ab, 0),
            "periods": linescores_by_abbr.get(h_ab, []),
            "team_stats": team_stats_by_abbr.get(h_ab, empty_stats),
            "players": players_by_abbr.get(h_ab, []),
        },
        "live_pbp": live_pbp,
        "live_shots": live_shots,
    }


def _fetch_cdn_pbp(client: httpx.Client, game_id: str) -> list[dict[str, Any]]:
    """Fetch official NBA CDN live play-by-play actions and compute live win probability."""
    try:
        resp = client.get(CDN_PBP_URL.format(game_id=game_id), headers=NBA_HEADERS)
        if resp.status_code != 200:
            return []
        raw = resp.json()
        actions = (raw.get("game") or {}).get("actions") or []
    except Exception as exc:
        logger.debug("NBA CDN play-by-play fetch failed for %s: %s", game_id, exc)
        return []

    events: list[dict[str, Any]] = []
    for idx, act in enumerate(actions, start=1):
        desc = str(act.get("description") or "").strip()
        if not desc:
            continue
        p_num = int(act.get("period") or 1)
        raw_clock = str(act.get("clock") or "PT00M00.00S")
        elapsed = round(period_and_clock_to_elapsed(p_num, raw_clock), 1)
        hs = _safe_int(act.get("scoreHome"))
        as_ = _safe_int(act.get("scoreAway"))
        wp = in_game_home_win_prob(home_score=hs, away_score=as_, seconds_elapsed=elapsed)
        tid = _safe_int(act.get("teamId")) or None
        pid = _safe_int(act.get("personId")) or None
        abbr = str(act.get("teamTricode") or "").strip().upper() or None
        events.append(
            {
                "event_num": _safe_int(act.get("actionNumber")) or idx,
                "period": p_num,
                "clock": _format_game_clock(raw_clock) or "0:00",
                "seconds_elapsed": elapsed,
                "event_type": str(act.get("actionType") or "play"),
                "team_id": tid,
                "team_abbr": abbr,
                "player_id": pid,
                "description": desc,
                "home_score": hs,
                "away_score": as_,
                "home_win_prob": round(wp, 4),
            }
        )
    return events


def fetch_game_boxscore(
    game_id: str,
    *,
    game_date: str | None = None,
    home_abbr: str | None = None,
    away_abbr: str | None = None,
    player_id_by_norm_name: dict[str, int] | None = None,
    timeout: float = 5.0,
) -> dict[str, Any] | None:
    """Fetch and cache per-game boxscore + linescore (NBA CDN primary, ESPN fallback)."""
    if not _live_fetch_enabled():
        return None
    if not game_id:
        return None

    cache_key = f"live:boxscore:{game_id}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached if cached != "__MISS__" else None

    payload: dict[str, Any] | None = None

    # 1. Try official NBA CDN boxscore if numeric NBA game ID
    if game_id.isdigit():
        try:
            url = CDN_BOX_URL.format(game_id=game_id)
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                resp = client.get(url, headers=NBA_HEADERS)
                if resp.status_code == 200:
                    raw = resp.json()
                    g = raw.get("game") or {}
                    if g:
                        status_code = int(g.get("gameStatus") or 1)
                        status = (
                            "live"
                            if status_code == 2
                            else ("final" if status_code == 3 else "scheduled")
                        )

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
                                mins_sec = parse_clock_to_seconds_remaining(
                                    str(ps.get("minutes") or "PT00M00.00S")
                                )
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

                            players.sort(
                                key=lambda p: (0 if p["starter"] else 1, -p["minutes_sec"], -p["pts"])
                            )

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
                            p
                            for p in [
                                str(arena.get("arenaName") or "").strip(),
                                str(arena.get("arenaCity") or "").strip(),
                            ]
                            if p
                        )
                        live_pbp = _fetch_cdn_pbp(client, game_id)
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
                            "live_pbp": live_pbp,
                        }
        except Exception as exc:
            logger.debug("NBA CDN boxscore fetch failed for %s: %s", game_id, exc)

    # 2. Fallback to ESPN summary boxscore (works reliably from AWS Lambda)
    if payload is None and game_date and home_abbr and away_abbr:
        payload = _fetch_espn_boxscore(
            game_id=game_id,
            game_date=game_date,
            home_abbr=home_abbr,
            away_abbr=away_abbr,
            player_id_by_norm_name=player_id_by_norm_name,
            timeout=timeout,
        )

    if payload is None:
        _cache_set(cache_key, "__MISS__", ttl_seconds=120.0)
        return None

    ttl = 86400.0 if payload["status"] == "final" else 20.0
    _cache_set(cache_key, payload, ttl_seconds=ttl)
    return payload


def fetch_live_injuries(
    *,
    player_id_by_norm_name: dict[str, int] | None = None,
    team_meta_by_abbr: dict[str, tuple[str, str]] | None = None,
    timeout: float = 6.0,
) -> list[dict[str, Any]]:
    """Fetch and cache the league-wide NBA injury report from ESPN (5-minute TTL)."""
    if not _live_fetch_enabled():
        return []

    cache_key = "live:injuries:raw"
    raw_items = _cache_get(cache_key)
    if raw_items is None:
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                resp = client.get(ESPN_INJURIES_URL)
                if resp.status_code != 200:
                    return []
                raw_json = resp.json()
        except Exception as exc:
            logger.debug("ESPN injuries fetch failed: %s", exc)
            return []

        raw_items = []
        for team_block in raw_json.get("injuries") or []:
            t_display = str(team_block.get("displayName") or "").strip()
            for inj in team_block.get("injuries") or []:
                ath = inj.get("athlete") or {}
                full_name = str(ath.get("displayName") or "").strip()
                if not full_name:
                    continue
                t_obj = ath.get("team") or {}
                abbr = _norm_abbr(t_obj.get("abbreviation", ""))
                pos = str((ath.get("position") or {}).get("abbreviation") or "")
                status = str(inj.get("status") or "Out").strip()
                details = inj.get("details") or {}
                parts = [
                    str(details.get("side") or "").strip(),
                    str(details.get("type") or "").strip(),
                    str(details.get("detail") or "").strip(),
                ]
                seen_parts: list[str] = []
                for p in parts:
                    if p and p.lower() != "not specified" and p.lower() not in [s.lower() for s in seen_parts]:
                        seen_parts.append(p)
                injury_desc = " ".join(seen_parts) or "Undisclosed"
                return_date = str(details.get("returnDate") or "").strip() or None
                comment = " ".join(str(inj.get("shortComment") or "").split()) or None
                updated_at = str(inj.get("date") or "").strip() or None

                raw_items.append(
                    {
                        "injury_id": str(inj.get("id") or f"{abbr}_{full_name}"),
                        "full_name": full_name,
                        "position": pos,
                        "team_abbr": abbr,
                        "team_name": t_display or abbr,
                        "status": status,
                        "injury": injury_desc,
                        "return_date": return_date,
                        "comment": comment,
                        "updated_at": updated_at,
                    }
                )
        _cache_set(cache_key, raw_items, ttl_seconds=300.0)

    enriched: list[dict[str, Any]] = []
    for item in raw_items:
        abbr = item["team_abbr"]
        t_name, t_color = (team_meta_by_abbr or {}).get(abbr, (item["team_name"], "#64748b"))
        pid = (player_id_by_norm_name or {}).get(_norm_name(item["full_name"]))
        enriched.append(
            {
                **item,
                "player_id": pid,
                "team_name": t_name,
                "team_color": t_color,
            }
        )
    return enriched
