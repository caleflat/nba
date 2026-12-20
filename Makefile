.PHONY: setup setup-py setup-web dev dev-live api web seed ingest model test lint visits docker-up docker-down docker-build clean

PYTHON ?= /opt/homebrew/bin/python3.14
VENV := python/.venv
PIP := $(VENV)/bin/pip
PY := $(VENV)/bin/python
export PATH := /opt/homebrew/bin:$(PATH)
export PYTHONPATH := $(CURDIR)/python/src
SEASONS ?= 2022-23 2023-24 2024-25 2025-26 2026-27

setup: setup-py setup-web

setup-py:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e "python[dev]"

setup-web:
	cd web && npm install

api:
	$(VENV)/bin/uvicorn nba_core.api.main:app --reload --reload-dir python/src --host 127.0.0.1 --port 8000

web:
	cd web && npm run dev

dev:
	@echo "Starting FastAPI (:8000) and Next.js (:3000)..."
	@bash -c '\
	cleanup() { \
		trap - INT TERM; \
		kill "$$API_PID" "$$WEB_PID" 2>/dev/null || true; \
		wait "$$API_PID" "$$WEB_PID" 2>/dev/null || true; \
		exit 0; \
	}; \
	trap cleanup INT TERM; \
	$(VENV)/bin/uvicorn nba_core.api.main:app --reload --reload-dir python/src --host 127.0.0.1 --port 8000 & \
	API_PID=$$!; \
	(cd web && exec npm run dev) & \
	WEB_PID=$$!; \
	wait "$$API_PID" "$$WEB_PID" 2>/dev/null || true'

dev-live:
	@echo "Starting FastAPI (:8000, NBA_MOCK_LIVE=1) and Next.js (:3000, local mock WebSocket)..."
	@bash -c '\
	cleanup() { \
		trap - INT TERM; \
		kill "$$API_PID" "$$WEB_PID" 2>/dev/null || true; \
		wait "$$API_PID" "$$WEB_PID" 2>/dev/null || true; \
		exit 0; \
	}; \
	trap cleanup INT TERM; \
	NBA_MOCK_LIVE=1 $(VENV)/bin/uvicorn nba_core.api.main:app --reload --reload-dir python/src --host 127.0.0.1 --port 8000 & \
	API_PID=$$!; \
	(cd web && exec env NEXT_PUBLIC_WS_URL=ws://127.0.0.1:8000/api/ws/mock npm run dev) & \
	WEB_PID=$$!; \
	wait "$$API_PID" "$$WEB_PID" 2>/dev/null || true'

seed:
	$(VENV)/bin/nba-seed

ingest:
	$(VENV)/bin/nba-ingest --seasons $(SEASONS)

model:
	$(VENV)/bin/nba-model

test:
	$(VENV)/bin/pytest python/tests -v
	cd web && npm test && npx tsc --noEmit && npm run build

lint:
	$(VENV)/bin/ruff check python/src python/tests
	cd web && npm run typecheck

visits:
	$(PY) -m nba_core.api.visits_cli --days $(or $(DAYS),7)

docker-build:
	docker compose build

docker-up:
	docker compose up --build

docker-down:
	docker compose down
