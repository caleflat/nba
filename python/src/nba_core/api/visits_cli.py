"""CLI viewer for FiveOnFive anonymous visitor telemetry (`make visits`)."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def _query_day(table: str, day_iso: str, region: str) -> list[dict]:
    """Query one DAY#YYYY-MM-DD partition via AWS CLI (zero extra local Python deps)."""
    cmd = [
        "aws",
        "dynamodb",
        "query",
        "--table-name",
        table,
        "--region",
        region,
        "--key-condition-expression",
        "pk = :pk",
        "--expression-attribute-values",
        json.dumps({":pk": {"S": f"DAY#{day_iso}"}}),
        "--output",
        "json",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"aws dynamodb query exited {proc.returncode}")
    data = json.loads(proc.stdout or "{}")
    out: list[dict] = []
    for raw in data.get("Items") or []:
        out.append({k: next(iter(v.values())) for k, v in raw.items()})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="View recent FiveOnFive visitor sessions.")
    parser.add_argument("--days", type=int, default=7, help="Number of past days to fetch (default: 7)")
    parser.add_argument(
        "--table",
        default=os.getenv("NBA_VISITS_TABLE", "fiveonfive-visits"),
        help="DynamoDB visits table name",
    )
    parser.add_argument(
        "--region",
        default=os.getenv("AWS_REGION", "us-east-1"),
        help="AWS region (default: us-east-1)",
    )
    args = parser.parse_args()

    today_utc = datetime.now(UTC).date()
    all_items: list[dict] = []
    for offset in range(args.days):
        day_str = (today_utc - timedelta(days=offset)).isoformat()
        all_items.extend(_query_day(args.table, day_str, args.region))

    if not all_items:
        print(f"No visits recorded in the last {args.days} day(s) in {args.table}.")
        return

    sessions: dict[str, list[dict]] = defaultdict(list)
    for item in all_items:
        sessions[str(item.get("session_id") or "unknown")].append(item)

    ordered_sessions = []
    for sid, events in sessions.items():
        events.sort(key=lambda e: str(e.get("ts") or ""))
        ordered_sessions.append((str(events[-1].get("ts") or ""), sid, events))
    ordered_sessions.sort(reverse=True)

    print(
        f"\nFiveOnFive Visits — Last {args.days} days: "
        f"{len(ordered_sessions)} session(s), {len(all_items)} pageview(s)\n"
    )
    for _last_ts, sid, events in ordered_sessions:
        first = events[0]
        raw_ts = str(first.get("ts") or "")
        try:
            dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00")).astimezone(ET)
            ts_disp = dt.strftime("%b %d %I:%M %p ET")
        except ValueError:
            ts_disp = raw_ts[:19]

        ref = first.get("referrer") or "Direct"
        dev = first.get("device") or "Unknown"
        loc = first.get("location") or "Unknown"
        trail: list[str] = []
        for ev in events:
            p = str(ev.get("path") or "/")
            if not trail or trail[-1] != p:
                trail.append(p)

        loc_str = f" · {loc}" if loc and loc != "Unknown" else ""
        print(f"  {ts_disp}  |  {ref}  |  {dev}{loc_str}  ({len(events)} views, #{sid[:6]})")
        print(f"    {' -> '.join(trail)}\n")


if __name__ == "__main__":
    main()
