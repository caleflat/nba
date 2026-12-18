# syntax=docker/dockerfile:1
# ARM64 (AWS Graviton2) FastAPI + DuckDB container for AWS Lambda using AWS Lambda Web Adapter

FROM python:3.12-slim AS builder

WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY python/pyproject.toml /build/python/pyproject.toml
COPY python/src /build/python/src

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir "/build/python[aws]"


FROM python:3.12-slim AS runtime

# AWS Lambda Web Adapter translates API Gateway HTTP API v2 events <-> FastAPI on :8000
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.8.4 /lambda-adapter /opt/extensions/lambda-adapter

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PORT=8000 \
    AWS_LWA_PORT=8000 \
    AWS_LWA_READINESS_CHECK_PATH=/api/health \
    AWS_LWA_ASYNC_INIT=false \
    NBA_DATA_DIR=/tmp \
    NBA_DB_PATH=/tmp/nba.duckdb \
    NBA_RAW_DIR=/tmp/cache \
    NBA_PROCESSED_DIR=/tmp/processed

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv

EXPOSE 8000

CMD ["uvicorn", "nba_core.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
