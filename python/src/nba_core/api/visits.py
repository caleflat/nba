"""Lightweight, privacy-respecting visitor telemetry backed by DynamoDB (90-day TTL).

Stores anonymous session pageviews (no raw IP addresses, no cookies) so the
owner can run `make visits` to see recruiter traffic, referrers, and page trails.
"""

from __future__ import annotations

import logging
import os
import secrets
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

_BOT_TOKENS = (
    "bot",
    "crawl",
    "spider",
    "slurp",
    "headless",
    "lighthouse",
    "pagespeed",
    "uptime",
    "monitor",
    "pingdom",
    "curl/",
    "wget/",
    "python-requests",
    "httpx/",
    "go-http-client",
    "amazon-route53",
    "aws-health",
)

_SELF_HOSTS = {
    "fiveonfive.amplify.app",
    "localhost",
    "127.0.0.1",
}

_TTL_DAYS = 90


def is_bot_user_agent(ua: str) -> bool:
    low = (ua or "").lower()
    if not low:
        return True
    return any(tok in low for tok in _BOT_TOKENS)


def summarize_device(ua: str) -> str:
    low = (ua or "").lower()
    if "iphone" in low or "ipad" in low:
        return "Mobile · iOS"
    if "android" in low:
        return "Mobile · Android"
    if "mac os x" in low or "macintosh" in low:
        return "Desktop · macOS"
    if "windows" in low:
        return "Desktop · Windows"
    if "cros" in low:
        return "Desktop · ChromeOS"
    if "linux" in low:
        return "Desktop · Linux"
    return "Other"


def clean_referrer(raw_ref: str | None) -> str:
    if not raw_ref:
        return "Direct"
    try:
        parsed = urlparse(raw_ref.strip())
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if not host or host in _SELF_HOSTS:
            return "Direct"
        return host[:64]
    except Exception:
        return "Direct"


def extract_location(headers: dict[str, str]) -> str:
    """Read approximate city/region/country from CloudFront/proxy headers (never stores raw IP)."""
    low = {k.lower(): v for k, v in headers.items()}
    city = low.get("cloudfront-viewer-city", "").strip()
    region = (
        low.get("cloudfront-viewer-country-region-name", "").strip()
        or low.get("cloudfront-viewer-country-region", "").strip()
    )
    country = low.get("cloudfront-viewer-country", "").strip()
    parts = [p for p in (city, region, country) if p]
    return ", ".join(parts)[:80] if parts else "Unknown"


def record_visit(
    *,
    session_id: str,
    path: str,
    referrer: str | None,
    user_agent: str,
    headers: dict[str, str],
) -> bool:
    """Write a single anonymous pageview item to DynamoDB when NBA_VISITS_TABLE is configured."""
    table_name = os.getenv("NBA_VISITS_TABLE", "").strip()
    if not table_name:
        return False
    if is_bot_user_agent(user_agent):
        return False

    clean_path = (path or "/").strip()[:160]
    if not clean_path.startswith("/"):
        clean_path = "/" + clean_path

    clean_sid = "".join(c for c in (session_id or "") if c.isalnum() or c in "-_")[:36]
    if not clean_sid:
        clean_sid = secrets.token_hex(6)

    now_utc = datetime.now(UTC)
    day_key = f"DAY#{now_utc.strftime('%Y-%m-%d')}"
    ts_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    sk = f"{ts_iso}#{clean_sid}#{secrets.token_hex(2)}"

    item: dict[str, Any] = {
        "pk": day_key,
        "sk": sk,
        "ts": ts_iso,
        "session_id": clean_sid,
        "path": clean_path,
        "referrer": clean_referrer(referrer),
        "device": summarize_device(user_agent),
        "location": extract_location(headers),
        "ttl": int(time.time()) + _TTL_DAYS * 86400,
    }

    try:
        import boto3  # Lazy import (built into Lambda Python runtime)

        region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "us-east-1"
        table = boto3.resource("dynamodb", region_name=region).Table(table_name)
        table.put_item(Item=item)
        return True
    except Exception as exc:
        logger.debug("Visit telemetry write skipped: %s", exc)
        return False
