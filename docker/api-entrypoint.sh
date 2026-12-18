#!/usr/bin/env bash
set -euo pipefail

# Bootstrap local database automatically on first container boot if empty
if [ ! -f "${NBA_DB_PATH:-/app/data/nba.duckdb}" ]; then
  if [ "${NBA_AUTO_INGEST:-false}" = "true" ]; then
    echo "[api] No DuckDB found — running live NBA CDN ingestion..."
    nba-ingest
  else
    echo "[api] No DuckDB found — generating offline seed dataset (set NBA_AUTO_INGEST=true for live NBA data)..."
    nba-seed
  fi
fi

exec uvicorn nba_core.api.main:app --host 0.0.0.0 --port "${PORT:-8000}"
