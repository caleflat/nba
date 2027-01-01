"""AWS Lambda handler for FiveOnFive live WebSocket scoreboard streaming.

Handles:
  - API Gateway WebSocket `$connect`, `$disconnect`, and `$default` (`sync`/`ping`)
  - EventBridge 1-minute ticks: fast-exits in ~25ms when 0 clients are connected;
    when >=1 client is connected and >=1 NBA game is live, polls ESPN every 5s
    for ~55s and pushes SHA-256 diffed updates concurrently to all subscribers.
  - Apple Watch alerts (`alerts.py`), checked on the same ticks when any watch is registered.

Zero third-party packages beyond Lambda's built-in `boto3` (zip size < 10 KB).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any

try:
    from nba_core.ws import alerts
except ModuleNotFoundError:  # In the Lambda zip, alerts.py sits next to this file
    import alerts

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
POLL_INTERVAL_SECONDS = 5.0
MAX_TICKS_PER_MINUTE = 11
CONNECTION_TTL_SECONDS = 7200  # 2h auto-expiry in DynamoDB

ESPN_TO_NBA_ABBR = {
    "GS": "GSW",
    "NO": "NOP",
    "NY": "NYK",
    "SA": "SAS",
    "UTAH": "UTA",
    "WSH": "WAS",
}

TEAM_COLORS = {
    "ATL": "#E03A3E",
    "BOS": "#007A33",
    "BKN": "#000000",
    "CHA": "#1D1160",
    "CHI": "#CE1141",
    "CLE": "#860038",
    "DAL": "#00538C",
    "DEN": "#0E2240",
    "DET": "#C8102E",
    "GSW": "#1D428A",
    "HOU": "#CE1141",
    "IND": "#002D62",
    "LAC": "#C8102E",
    "LAL": "#552583",
    "MEM": "#5D76A9",
    "MIA": "#98002E",
    "MIL": "#00471B",
    "MIN": "#0C2340",
    "NOP": "#0C2340",
    "NYK": "#006BB6",
    "OKC": "#007AC1",
    "ORL": "#0077C0",
    "PHI": "#006BB6",
    "PHX": "#1D1160",
    "POR": "#E03A3E",
    "SAC": "#5A2D81",
    "SAS": "#C4CED4",
    "TOR": "#CE1141",
    "UTA": "#002B5C",
    "WAS": "#002B5C",
}

# How old a scoreboard may be when answering a `sync`
SYNC_MAX_AGE_SECONDS = 5.0

# Kept across warm Lambda invocations
_LAST_HASH: str | None = None  # Last scoreboard broadcast by a tick
_UP_TO_DATE: set[str] = set()  # Connections that were sent that scoreboard
_LAST_PAYLOAD: dict[str, Any] | None = None
_LAST_PAYLOAD_AT = 0.0


def _norm_abbr(raw: str) -> str:
    up = str(raw or "").strip().upper()
    return ESPN_TO_NBA_ABBR.get(up, up)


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


def parse_espn_scoreboard(raw: dict[str, Any]) -> dict[str, Any]:
    """Parse ESPN NBA scoreboard JSON into FiveOnFive's ScoreboardResponse shape."""
    day = str((raw.get("day") or {}).get("date") or "")
    games: list[dict[str, Any]] = []

    for ev in raw.get("events") or []:
        comps = ev.get("competitions") or []
        if not comps:
            continue
        comp = comps[0]
        st = comp.get("status") or {}
        st_type = st.get("type") or {}
        state = str(st_type.get("state") or "pre")
        status = "live" if state == "in" else ("final" if state == "post" else "scheduled")
        status_text = str(st_type.get("shortDetail") or st_type.get("description") or status.title())
        period = int(st.get("period") or 0)
        clock = str(st.get("displayClock") or "")

        competitors = comp.get("competitors") or []
        home_c = next((c for c in competitors if c.get("homeAway") == "home"), None)
        away_c = next((c for c in competitors if c.get("homeAway") == "away"), None)
        if not home_c or not away_c:
            continue

        h_abbr = _norm_abbr((home_c.get("team") or {}).get("abbreviation", ""))
        a_abbr = _norm_abbr((away_c.get("team") or {}).get("abbreviation", ""))
        h_name = str((home_c.get("team") or {}).get("displayName") or h_abbr)
        a_name = str((away_c.get("team") or {}).get("displayName") or a_abbr)
        h_rec = str(((home_c.get("records") or [{}])[0]).get("summary") or "0-0")
        a_rec = str(((away_c.get("records") or [{}])[0]).get("summary") or "0-0")
        h_score = _safe_int(home_c.get("score")) if status != "scheduled" else None
        a_score = _safe_int(away_c.get("score")) if status != "scheduled" else None

        spread, over_under = _extract_espn_odds(comp)
        games.append(
            {
                "game_id": str(ev.get("id") or ""),
                "status": status,
                "status_text": status_text,
                "period": period,
                "game_clock": clock,
                "broadcast": _extract_espn_broadcast(comp),
                "spread": spread,
                "over_under": over_under,
                "home_team_id": 0,
                "home_abbr": h_abbr,
                "home_name": h_name,
                "home_color": TEAM_COLORS.get(h_abbr, "#64748b"),
                "home_record": h_rec,
                "home_score": h_score,
                "away_team_id": 0,
                "away_abbr": a_abbr,
                "away_name": a_name,
                "away_color": TEAM_COLORS.get(a_abbr, "#64748b"),
                "away_record": a_rec,
                "away_score": a_score,
                "home_leader": None,
                "away_leader": None,
            }
        )

    return {
        "game_date": day,
        "source": "live_ws",
        "games": games,
    }


def fetch_espn_scoreboard(timeout: float = 4.0) -> dict[str, Any] | None:
    """Fetch live NBA scoreboard from ESPN using stdlib urllib."""
    req = urllib.request.Request(
        ESPN_SCOREBOARD_URL,
        headers={
            "User-Agent": "FiveOnFive-LiveStream/1.0",
            "Accept": "application/json",
            "Cache-Control": "no-cache",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            raw = json.loads(resp.read().decode("utf-8"))
        return parse_espn_scoreboard(raw)
    except Exception as exc:
        logger.warning("ESPN scoreboard fetch failed: %s", exc)
        return None


def _latest_scoreboard(max_age: float = 0.0) -> dict[str, Any] | None:
    """Fetch the scoreboard, or reuse the last one if it is at most `max_age` seconds old."""
    global _LAST_PAYLOAD, _LAST_PAYLOAD_AT
    # Wall clock: a frozen Lambda must not make an old scoreboard look recent
    if _LAST_PAYLOAD and time.time() - _LAST_PAYLOAD_AT < max_age:
        return _LAST_PAYLOAD
    sb = fetch_espn_scoreboard()
    if sb:
        _LAST_PAYLOAD, _LAST_PAYLOAD_AT = sb, time.time()
    return sb


def payload_digest(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload.get("games") or [], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _get_table():
    import boto3

    table_name = os.environ["WS_CONNECTIONS_TABLE"]
    return boto3.resource("dynamodb").Table(table_name)


def _get_apigw_client(endpoint_url: str | None = None):
    import boto3

    url = endpoint_url or os.environ["WS_MANAGEMENT_ENDPOINT"]
    return boto3.client("apigatewaymanagementapi", endpoint_url=url)


def _list_active_connections(table) -> list[str]:
    now = int(time.time())
    conns: list[str] = []
    scan_kwargs: dict[str, Any] = {"ProjectionExpression": "connectionId, #t", "ExpressionAttributeNames": {"#t": "ttl"}}
    while True:
        resp = table.scan(**scan_kwargs)
        for item in resp.get("Items") or []:
            ttl_val = int(item.get("ttl") or 0)
            if ttl_val == 0 or ttl_val > now:
                conns.append(str(item["connectionId"]))
        last_key = resp.get("LastEvaluatedKey")
        if not last_key:
            break
        scan_kwargs["ExclusiveStartKey"] = last_key
    return conns


def _post_json(apigw, table, connection_id: str, data_bytes: bytes) -> bool:
    try:
        apigw.post_to_connection(ConnectionId=connection_id, Data=data_bytes)
        return True
    except Exception as exc:
        resp = getattr(exc, "response", None) or {}
        code = (resp.get("Error") or {}).get("Code")
        status = (resp.get("ResponseMetadata") or {}).get("HTTPStatusCode")
        if code == "GoneException" or status == 410:
            try:
                table.delete_item(Key={"connectionId": connection_id})
            except Exception:
                pass
        else:
            logger.warning("Failed posting to %s: %s", connection_id, exc)
        return False


def _broadcast(apigw, table, connections: list[str], message: dict[str, Any]) -> int:
    if not connections:
        return 0
    data_bytes = json.dumps(message, separators=(",", ":")).encode("utf-8")
    if len(connections) == 1:
        return 1 if _post_json(apigw, table, connections[0], data_bytes) else 0
    with ThreadPoolExecutor(max_workers=min(16, len(connections))) as pool:
        results = list(pool.map(lambda cid: _post_json(apigw, table, cid, data_bytes), connections))
    return sum(1 for ok in results if ok)


def _start_alerts() -> alerts.AlertRun | None:
    """Alert state for this tick, or None when alerts are off or no watch wants any."""
    if not alerts.enabled():
        return None
    try:
        run = alerts.AlertRun()
        return run if run.devices else None
    except Exception as exc:
        logger.warning("Watch alerts unavailable: %s", exc)
        return None


def _process_alerts(run: alerts.AlertRun, games: list[dict[str, Any]]) -> int:
    """Alerts are an extra: a failure here must not stop the scoreboard broadcast."""
    try:
        return run.process(games)
    except Exception as exc:
        logger.warning("Watch alerts failed: %s", exc)
        return 0


def _handle_tick(context: Any) -> dict[str, Any]:
    global _LAST_HASH, _UP_TO_DATE

    table = _get_table()
    connections = _list_active_connections(table)
    alert_run = _start_alerts()
    if not connections and not alert_run:
        return {"status": "idle", "connections": 0, "broadcasts": 0}

    apigw = _get_apigw_client()
    broadcasts = 0
    alerts_sent = 0
    ticks = 0

    for tick in range(MAX_TICKS_PER_MINUTE):
        ticks += 1
        t0 = time.monotonic()

        # Refresh active connection list every 3rd tick so newly connected clients receive diffs
        if tick > 0 and tick % 3 == 0:
            connections = _list_active_connections(table)
            if not connections and not alert_run:
                break

        sb = _latest_scoreboard()
        if sb and sb.get("games"):
            digest = payload_digest(sb)
            has_live = any(g.get("status") == "live" for g in sb["games"])

            # Someone who connected since the last change may have synced just before it
            if digest != _LAST_HASH:
                _LAST_HASH = digest
                targets = connections
            else:
                targets = [c for c in connections if c not in _UP_TO_DATE]
            broadcasts += _broadcast(
                apigw,
                table,
                targets,
                {"type": "scoreboard", "payload": sb, "ts": int(time.time())},
            )
            _UP_TO_DATE = set(connections)

            if alert_run:
                alerts_sent += _process_alerts(alert_run, sb["games"])

            # Smart early exit: don't burn Lambda duration looping when no games are live
            if not has_live:
                break
        else:
            break

        # Respect remaining Lambda timeout (leave 6s safety buffer)
        if context is not None and hasattr(context, "get_remaining_time_in_millis"):
            if context.get_remaining_time_in_millis() < 6500:
                break

        if tick < MAX_TICKS_PER_MINUTE - 1:
            elapsed = time.monotonic() - t0
            sleep_for = POLL_INTERVAL_SECONDS - elapsed
            if sleep_for > 0.1:
                time.sleep(sleep_for)

    return {
        "status": "ok",
        "connections": len(connections),
        "ticks": ticks,
        "broadcasts": broadcasts,
        "alerts": alerts_sent,
    }


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    """Unified entrypoint for API Gateway WebSocket routes and EventBridge ticks."""
    # 1. EventBridge scheduled tick
    if event.get("source") == "aws.events" or event.get("tick") is True:
        return _handle_tick(context)

    # 2. API Gateway WebSocket route
    req_ctx = event.get("requestContext") or {}
    route_key = req_ctx.get("routeKey")
    connection_id = req_ctx.get("connectionId")

    if not route_key or not connection_id:
        return {"statusCode": 400, "body": "Unsupported event"}

    table = _get_table()

    if route_key == "$connect":
        now = int(time.time())
        table.put_item(
            Item={
                "connectionId": connection_id,
                "connectedAt": now,
                "ttl": now + CONNECTION_TTL_SECONDS,
            }
        )
        return {"statusCode": 200, "body": "Connected"}

    if route_key == "$disconnect":
        table.delete_item(Key={"connectionId": connection_id})
        return {"statusCode": 200, "body": "Disconnected"}

    # $default: respond to `sync` / `ping` immediately with latest live scoreboard
    domain = req_ctx.get("domainName")
    stage = req_ctx.get("stage")
    endpoint = f"https://{domain}/{stage}" if domain and stage else os.environ.get("WS_MANAGEMENT_ENDPOINT")
    if endpoint:
        apigw = _get_apigw_client(endpoint)
        body_raw = event.get("body") or ""
        try:
            body = json.loads(body_raw) if body_raw else {}
        except json.JSONDecodeError:
            body = {}

        action = str(body.get("action") or "sync")
        if action == "ping":
            _post_json(
                apigw,
                table,
                connection_id,
                json.dumps({"type": "pong", "ts": int(time.time())}).encode("utf-8"),
            )
        else:
            # Leaves _LAST_HASH alone: only ticks reach the other connections
            sb = _latest_scoreboard(max_age=SYNC_MAX_AGE_SECONDS)
            if sb:
                _post_json(
                    apigw,
                    table,
                    connection_id,
                    json.dumps(
                        {"type": "scoreboard", "payload": sb, "ts": int(time.time())},
                        separators=(",", ":"),
                    ).encode("utf-8"),
                )

    return {"statusCode": 200, "body": "OK"}
