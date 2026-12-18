# syntax=docker/dockerfile:1

FROM python:3.12-slim AS builder

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY python/pyproject.toml /build/python/pyproject.toml
COPY python/src /build/python/src

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir /build/python


FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    NBA_DATA_DIR="/app/data" \
    NBA_DB_PATH="/app/data/nba.duckdb" \
    NBA_RAW_DIR="/tmp/courtmetric_cache" \
    NBA_PROCESSED_DIR="/app/data/processed"

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY docker/api-entrypoint.sh /usr/local/bin/api-entrypoint.sh
RUN chmod +x /usr/local/bin/api-entrypoint.sh \
    && useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/data/processed /tmp/courtmetric_cache \
    && chown -R appuser:appuser /app /tmp/courtmetric_cache

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1

ENTRYPOINT ["/usr/local/bin/api-entrypoint.sh"]
