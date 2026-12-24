"""Optional S3 bootstrap for serverless deployment (downloads nba.duckdb to /tmp on cold start)."""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_last_etag: str | None = None
_last_check_ts: float | None = None
_CHECK_INTERVAL_SEC = 900.0  # Check S3 ETag at most once every 15 min on warm Lambda


def ensure_s3_db_synced(target_path: Path) -> None:
    """Download `s3://$NBA_S3_BUCKET/$NBA_S3_KEY` into `target_path` if configured and newer."""
    global _last_etag, _last_check_ts
    bucket = os.getenv("NBA_S3_BUCKET", "").strip()
    if not bucket:
        return
    key = os.getenv("NBA_S3_KEY", "nba.duckdb").strip() or "nba.duckdb"
    now = time.monotonic()

    if (
        target_path.exists()
        and _last_check_ts is not None
        and (now - _last_check_ts) < _CHECK_INTERVAL_SEC
    ):
        return

    with _lock:
        now = time.monotonic()
        if (
            target_path.exists()
            and _last_check_ts is not None
            and (now - _last_check_ts) < _CHECK_INTERVAL_SEC
        ):
            return
        try:
            import boto3  # type: ignore[import-not-found]

            s3 = boto3.client("s3")
            head = s3.head_object(Bucket=bucket, Key=key)
            etag = str(head.get("ETag", ""))
            _last_check_ts = now

            if target_path.exists() and _last_etag == etag:
                return

            target_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_file = target_path.with_suffix(".duckdb.downloading")
            logger.info("Downloading s3://%s/%s (%s bytes) -> %s", bucket, key, head.get("ContentLength"), target_path)
            s3.download_file(bucket, key, str(tmp_file))
            os.replace(tmp_file, target_path)
            _last_etag = etag
            logger.info("Synced DuckDB from S3 (ETag=%s)", etag)
        except Exception as exc:
            logger.exception("Failed syncing DuckDB from S3: %s", exc)
            if not target_path.exists():
                raise
