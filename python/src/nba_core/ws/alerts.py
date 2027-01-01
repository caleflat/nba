"""Push alerts for the FiveOnFive Apple Watch app.

The API registers watches (`register`). The broadcaster Lambda checks every scoreboard it
fetches for moments worth an alert (`AlertRun`) and sends them through Amazon SNS mobile push,
which talks to Apple's push service. SNS keeps the Lambda zip free of an HTTP/2 client.

Everything lives in one DynamoDB table with a `pk` string key and TTL on `ttl`:
  - `device#<token>`            a watch, its team and the alerts it wants
  - `sent#<game>#<milestone>`   claimed before sending, so each alert goes out once
  - `live`                      when each game was last seen in progress

Alerts are off until `NBA_ALERTS_TABLE` is set. Runs both inside the package and as a plain file
in the broadcaster zip, so it must only import the standard library and boto3.
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

DEVICE_TTL_SECONDS = 60 * 86400  # The app registers again each time it launches
SENT_TTL_SECONDS = 2 * 86400
# A final is only news if the game was in progress this recently
FINAL_WINDOW_SECONDS = 15 * 60
# How long Apple may hold an alert for a watch that is out of reach
PUSH_TTL_SECONDS = {"tipoff": 10 * 60, "close": 5 * 60, "final": 4 * 3600}


def enabled() -> bool:
    return bool(os.getenv("NBA_ALERTS_TABLE", "").strip())


def _region() -> str:
    return os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "us-east-1"


def _table():
    import boto3

    return boto3.resource("dynamodb", region_name=_region()).Table(os.environ["NBA_ALERTS_TABLE"])


def _sns():
    import boto3

    return boto3.client("sns", region_name=_region())


def _error_code(exc: Exception) -> str:
    return str(((getattr(exc, "response", None) or {}).get("Error") or {}).get("Code") or "")


# --- Registration (API) ---


def register(*, token: str, team: str, alerts: list[str], sandbox: bool, table=None, sns=None) -> None:
    """Save which alerts a watch wants. An empty list removes the watch."""
    table = table or _table()
    key = {"pk": f"device#{token}"}
    if not alerts:
        table.delete_item(Key=key)
        return

    sns = sns or _sns()
    app_arn = os.environ["ALERTS_SNS_APNS_SANDBOX_ARN" if sandbox else "ALERTS_SNS_APNS_ARN"]
    # Returns the existing endpoint when this token is already known
    endpoint = sns.create_platform_endpoint(PlatformApplicationArn=app_arn, Token=token)["EndpointArn"]
    # SNS switches an endpoint off when Apple rejects its token. The watch just gave us this one, so it is good.
    sns.set_endpoint_attributes(EndpointArn=endpoint, Attributes={"Enabled": "true", "Token": token})
    table.put_item(
        Item={
            **key,
            "endpoint": endpoint,
            "platform": "APNS_SANDBOX" if sandbox else "APNS",
            "team": team,
            "alerts": sorted(set(alerts)),
            "ttl": int(time.time()) + DEVICE_TTL_SECONDS,
        }
    )


# --- Milestones ---


@dataclass(frozen=True)
class Milestone:
    key: str  # Unique within a game
    kind: str  # The setting that controls it: tipoff, close or final
    title: str


def clock_seconds(clock: str) -> float | None:
    """`4:12` -> 252.0, `34.2` -> 34.2."""
    try:
        minutes, _, seconds = str(clock).rpartition(":")
        return float(minutes or 0) * 60 + float(seconds)
    except ValueError:
        return None


def milestone(game: dict[str, Any], last_live: float | None, now: float) -> Milestone | None:
    """The alert this game deserves right now, if any.

    Decided from the current state alone, so a cold start or a missed tick cannot lose track.
    Each rule also has to fail once the moment has passed, or a watch that registers late would
    get old news.
    """
    period = int(game.get("period") or 0)

    if game.get("status") == "final":
        if last_live is None or now - last_live > FINAL_WINDOW_SECONDS:
            return None
        overtime = {0: "", 1: "/OT"}.get(max(0, period - 4), f"/{period - 4}OT")
        return Milestone("final", "final", f"Final{overtime}")

    left = clock_seconds(game.get("game_clock") or "")
    if game.get("status") != "live" or not left:
        return None
    if period == 1 and left >= 600:
        return Milestone("tipoff", "tipoff", "Tip-off")
    if period >= 5 and left >= 180:
        return Milestone(f"ot{period - 4}", "close", "Overtime" if period == 5 else f"{period - 4}OT")
    # Same rule as `isClutch` in the watch app
    margin = abs(int(game.get("home_score") or 0) - int(game.get("away_score") or 0))
    if period == 4 and left <= 300 and margin <= 5:
        return Milestone("close", "close", "Close game")
    return None


def payload(game: dict[str, Any], event: Milestone) -> dict[str, Any]:
    away, home = game["away_abbr"], game["home_abbr"]
    if event.kind == "tipoff":
        body = f"{away} @ {home}" + (f" · {game['broadcast']}" if game.get("broadcast") else "")
    else:
        body = f"{away} {game['away_score']}, {home} {game['home_score']}"
        if event.key == "close":
            body += f" · {game['game_clock']} left"
    return {
        "aps": {
            "alert": {"title": event.title, "body": body},
            "sound": "default",
            "thread-id": game["game_id"],
        },
        "game_id": game["game_id"],
        "home": home,
        "away": away,
    }


# --- Sending (broadcaster) ---


class AlertRun:
    """Alert state for one broadcaster invocation (about a minute of ticks)."""

    def __init__(self, table=None, sns=None, clock: Callable[[], float] = time.time) -> None:
        self._table = table or _table()
        self._sns = sns
        self._clock = clock
        self._settled: set[str] = set()  # Claims already tried, to save a write on every tick
        self._live_saved = False
        self.devices = self._load_devices()
        self._last_live: dict[str, float] = {}
        if self.devices:
            item = self._table.get_item(Key={"pk": "live"}).get("Item") or {}
            self._last_live = {k: float(v) for k, v in (item.get("games") or {}).items()}

    def _load_devices(self) -> list[dict[str, Any]]:
        now = self._clock()
        devices: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {
            "FilterExpression": "begins_with(pk, :device)",
            "ExpressionAttributeValues": {":device": "device#"},
        }
        while True:
            page = self._table.scan(**kwargs)
            # DynamoDB can take days to delete expired items
            devices += [d for d in page.get("Items") or [] if int(d.get("ttl") or 0) > now]
            if not page.get("LastEvaluatedKey"):
                return devices
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def process(self, games: list[dict[str, Any]]) -> int:
        """Send any alerts these games call for. Returns how many watches were reached."""
        if not self.devices:
            return 0
        now = self._clock()
        sent = 0
        for game in games:
            event = milestone(game, self._last_live.get(game["game_id"]), now)
            if event:
                teams = (game["home_abbr"], game["away_abbr"])
                watches = [d for d in self.devices if d["team"] in teams and event.kind in d["alerts"]]
                if watches and self._claim(f"sent#{game['game_id']}#{event.key}", now):
                    sent += self._send(watches, game, event)
        self._remember_live(games, now)
        return sent

    def _claim(self, pk: str, now: float) -> bool:
        if pk in self._settled:
            return False
        try:
            self._table.put_item(
                Item={"pk": pk, "ttl": int(now) + SENT_TTL_SECONDS},
                ConditionExpression="attribute_not_exists(pk)",
            )
            claimed = True
        except Exception as exc:
            if _error_code(exc) != "ConditionalCheckFailedException":
                raise
            claimed = False
        self._settled.add(pk)
        return claimed

    def _remember_live(self, games: list[dict[str, Any]], now: float) -> None:
        live = [g["game_id"] for g in games if g.get("status") == "live"]
        self._last_live.update(dict.fromkeys(live, now))
        # Once per invocation is precise enough for FINAL_WINDOW_SECONDS
        if live and not self._live_saved:
            recent = {k: int(v) for k, v in self._last_live.items() if now - v <= FINAL_WINDOW_SECONDS}
            self._table.put_item(Item={"pk": "live", "games": recent})
            self._live_saved = True

    def _send(self, watches: list[dict[str, Any]], game: dict[str, Any], event: Milestone) -> int:
        self._sns = self._sns or _sns()
        body = json.dumps(payload(game, event), ensure_ascii=False)
        with ThreadPoolExecutor(max_workers=min(16, len(watches))) as pool:
            results = list(pool.map(lambda w: self._publish(w, game, event, body), watches))
        logger.info("Alert %s for %s sent to %d watches", event.key, game["game_id"], sum(results))
        return sum(results)

    def _publish(self, watch: dict[str, Any], game: dict[str, Any], event: Milestone, body: str) -> bool:
        platform = watch["platform"]
        attributes = {
            "AWS.SNS.MOBILE.APNS.PUSH_TYPE": "alert",
            "AWS.SNS.MOBILE.APNS.PRIORITY": "10",
            # A newer alert replaces the last one for the same game
            "AWS.SNS.MOBILE.APNS.COLLAPSE_ID": str(game["game_id"]),
            f"AWS.SNS.MOBILE.{platform}.TTL": str(PUSH_TTL_SECONDS[event.kind]),
        }
        try:
            self._sns.publish(
                TargetArn=watch["endpoint"],
                MessageStructure="json",
                Message=json.dumps({"default": event.title, platform: body}),
                MessageAttributes={
                    name: {"DataType": "String", "StringValue": value} for name, value in attributes.items()
                },
            )
            return True
        except Exception as exc:
            gone = _error_code(exc) in ("EndpointDisabled", "NotFound") or "No endpoint found" in str(exc)
            if gone:
                self._table.delete_item(Key={"pk": watch["pk"]})
            else:
                logger.warning("Alert push failed: %s", exc)
            return False
