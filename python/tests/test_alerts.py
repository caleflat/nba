"""Watch alerts: milestone rules, once-only sending, registration and the broadcaster hook."""

from __future__ import annotations

import json
from typing import Any

import pytest

from nba_core.ws import alerts, handler
from nba_core.ws.alerts import AlertRun, milestone, register

NOW = 1_800_000_000.0
TOKEN = "ab" * 32


class AwsError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class FakeTable:
    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}

    def put_item(self, Item, ConditionExpression=None):
        if ConditionExpression and Item["pk"] in self.items:
            raise AwsError("ConditionalCheckFailedException")
        self.items[Item["pk"]] = Item

    def get_item(self, Key):
        item = self.items.get(Key["pk"])
        return {"Item": item} if item else {}

    def delete_item(self, Key):
        self.items.pop(Key["pk"], None)

    def scan(self, **_):
        return {"Items": [i for pk, i in self.items.items() if pk.startswith("device#")]}


class FakeSns:
    def __init__(self, error: str | None = None) -> None:
        self.published: list[dict[str, Any]] = []
        self.error = error

    def create_platform_endpoint(self, PlatformApplicationArn, Token):
        return {"EndpointArn": f"{PlatformApplicationArn}/{Token[:6]}"}

    def set_endpoint_attributes(self, **_):
        pass

    def publish(self, **kwargs):
        if self.error:
            raise AwsError(self.error)
        self.published.append(kwargs)


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("NBA_ALERTS_TABLE", "alerts")
    monkeypatch.setenv("ALERTS_SNS_APNS_ARN", "arn:prod")
    monkeypatch.setenv("ALERTS_SNS_APNS_SANDBOX_ARN", "arn:sandbox")
    monkeypatch.setattr(alerts.time, "time", lambda: NOW)


def game(status="live", period=4, clock="4:12", home=100, away=98, **extra) -> dict[str, Any]:
    return {
        "game_id": "401", "status": status, "period": period, "game_clock": clock,
        "home_abbr": "ATL", "home_score": home, "away_abbr": "CHI", "away_score": away, **extra,
    }  # fmt: skip


def table_with(team="ATL", kinds=("tipoff", "close", "final"), **extra) -> FakeTable:
    table = FakeTable()
    register(token=TOKEN, team=team, alerts=list(kinds), table=table, sns=FakeSns(), **{"sandbox": True, **extra})
    return table


def run(table: FakeTable, sns: FakeSns, *games: dict[str, Any], now: float = NOW) -> int:
    return AlertRun(table, sns, clock=lambda: now).process(list(games))


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (game(period=1, clock="11:48", home=0, away=0), "tipoff"),
        (game(period=1, clock="9:59", home=2, away=0), None),
        (game(clock="5:00", home=100, away=95), "close"),
        (game(clock="5:01"), None),
        (game(home=100, away=94), None),
        (game(period=3, clock="1:00"), None),
        (game(clock="0.0", home=100, away=100), None),  # Tied at the horn: overtime is next
        (game(period=5, clock="5:00", home=100, away=100), "ot1"),
        (game(period=6, clock="4:30"), "ot2"),
        (game(period=5, clock="1:00"), None),
        (game(period=2, clock="0.0"), None),
        (game(status="scheduled", period=0, clock="0.0", home=None, away=None), None),
        (game(clock="garbage"), None),
    ],
)
def test_milestones(state, expected) -> None:
    found = milestone(state, None, NOW)
    assert (found.key if found else None) == expected


def test_final_needs_a_recently_live_game() -> None:
    over = game(status="final", period=6, clock="0.0")
    assert milestone(over, None, NOW) is None
    assert milestone(over, NOW - 3600, NOW) is None
    assert milestone(over, NOW - 60, NOW).title == "Final/2OT"


def test_each_alert_is_sent_once_across_overlapping_runs() -> None:
    table, sns = table_with(), FakeSns()
    first, second = AlertRun(table, sns, clock=lambda: NOW), AlertRun(table, sns, clock=lambda: NOW)
    assert [first.process([game()]), first.process([game(clock="4:05")]), second.process([game()])] == [1, 0, 0]
    # A later run remembers the game was live, so the final goes out, also once
    over = game(status="final", clock="0.0", home=104)
    assert [run(table, sns, over, now=NOW + 300), run(table, sns, over, now=NOW + 360)] == [1, 0]
    assert len(sns.published) == 2


def test_push_contents() -> None:
    sns = FakeSns()
    run(table_with(), sns, game())
    sent = sns.published[0]
    assert sent["TargetArn"] == "arn:sandbox/ababab"
    body = json.loads(json.loads(sent["Message"])["APNS_SANDBOX"])
    assert body["aps"]["alert"] == {"title": "Close game", "body": "CHI 98, ATL 100 · 4:12 left"}
    assert (body["game_id"], body["away"], body["home"]) == ("401", "CHI", "ATL")
    names = {name.removeprefix("AWS.SNS.MOBILE."): a["StringValue"] for name, a in sent["MessageAttributes"].items()}
    assert names == {
        "APNS.PUSH_TYPE": "alert", "APNS.PRIORITY": "10", "APNS.COLLAPSE_ID": "401", "APNS_SANDBOX.TTL": "300",
    }  # fmt: skip


def test_only_interested_watches_are_alerted() -> None:
    sns = FakeSns()
    assert run(table_with(team="LAL"), sns, game()) == 0
    assert run(table_with(kinds=["final"]), sns, game()) == 0
    expired = table_with()
    expired.items[f"device#{TOKEN}"]["ttl"] = int(NOW) - 1
    assert run(expired, sns, game()) == 0
    assert sns.published == []


def test_dead_watches_are_removed_but_outages_are_not() -> None:
    table = table_with()
    assert run(table, FakeSns("EndpointDisabled"), game()) == 0
    assert f"device#{TOKEN}" not in table.items
    table = table_with()
    assert run(table, FakeSns("InternalError"), game()) == 0
    assert f"device#{TOKEN}" in table.items


def test_registration_picks_the_apple_environment_and_can_be_undone() -> None:
    table = table_with(sandbox=False, kinds=["final"])
    item = table.items[f"device#{TOKEN}"]
    assert (item["platform"], item["endpoint"], item["alerts"]) == ("APNS", "arn:prod/ababab", ["final"])
    register(token=TOKEN, team="ATL", alerts=[], sandbox=False, table=table)
    assert table.items == {}


def _tick(monkeypatch, games, connections, table, sns) -> dict[str, Any]:
    monkeypatch.setattr(handler, "_get_table", lambda: None)
    monkeypatch.setattr(handler, "_get_apigw_client", lambda: None)
    monkeypatch.setattr(handler, "_list_active_connections", lambda _table: connections)
    monkeypatch.setattr(handler, "_broadcast", lambda _a, _t, conns, _m: len(conns))
    monkeypatch.setattr(handler, "fetch_espn_scoreboard", lambda: {"games": games})
    monkeypatch.setattr(handler, "MAX_TICKS_PER_MINUTE", 1)
    monkeypatch.setattr(handler, "_LAST_HASH", None)
    monkeypatch.setattr(alerts, "_table", lambda: table)
    monkeypatch.setattr(alerts, "_sns", lambda: sns)
    return handler._handle_tick(None)


def test_tick_runs_for_watches_without_web_clients(monkeypatch) -> None:
    assert _tick(monkeypatch, [game()], [], table_with(), FakeSns())["alerts"] == 1


def test_tick_stays_idle_when_nobody_is_listening(monkeypatch) -> None:
    assert _tick(monkeypatch, [game()], [], FakeTable(), FakeSns())["status"] == "idle"
    monkeypatch.delenv("NBA_ALERTS_TABLE")
    assert _tick(monkeypatch, [game()], [], table_with(), FakeSns())["status"] == "idle"


def test_alert_failure_does_not_stop_the_broadcast(monkeypatch) -> None:
    table = table_with()
    monkeypatch.setattr(table, "put_item", lambda **_: (_ for _ in ()).throw(AwsError("Throttled")))
    result = _tick(monkeypatch, [game()], ["web-client"], table, FakeSns())
    assert (result["broadcasts"], result["alerts"]) == (1, 0)
