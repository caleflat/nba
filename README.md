# FiveOnFive — Live NBA Scoreboard, Standings, Box Scores & Shot Charts

[![CI](https://github.com/caleflat/nba/actions/workflows/ci.yml/badge.svg)](https://github.com/caleflat/nba/actions/workflows/ci.yml)
[![Daily NBA Refresh](https://github.com/caleflat/nba/actions/workflows/daily-refresh.yml/badge.svg)](https://github.com/caleflat/nba/actions/workflows/daily-refresh.yml)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-fiveonfive.amplify.app-dc2626)](https://fiveonfive.amplify.app)

**Live App:** [https://fiveonfive.amplify.app](https://fiveonfive.amplify.app)

A full-stack ESPN-inspired NBA hub combining a **Next.js (TypeScript + Tailwind)** frontend on **AWS Amplify Gen 3** with a **Python (FastAPI + DuckDB/Parquet)** live proxy and analytical query engine on **AWS Lambda (ARM64 Container) + API Gateway HTTP API + Amazon S3**.

Combines **live NBA CDN scoreboard & box-score feeds** (with in-memory TTL caching) with **5 full official NBA seasons (`2022-23` through `2026-27`)** — **6,100+ games**, **944,000+ shot coordinates**, and **5,200+ 2/3/5-man lineup combinations**.

---

## Key Features

- **Live Scoreboard Ticker & Home Hub (`/`)** — Sticky top broadcast ticker with live scores, quarter/clock status, and game leaders (cached 30s TTL from `cdn.nba.com` with DuckDB fallback), paired with official NBA League Leaders (PPG, RPG, APG, SPG, BPG, 3PM) and a Conference Standings snapshot.
- **ESPN-Style Game Center (`/games`, `/games/[id]`)** — Quarter-by-quarter linescores, full Away & Home starter/bench box scores, team comparison bars (FG%, 3P%, Rebounds, Paint Pts, Fast Break, Bench), interactive Win Probability & Play-by-Play feed, and per-game Shot Charts.
- **Official Conference Standings & Team Hubs (`/standings`, `/teams/[abbr]`)** — Eastern & Western Conference standings (`W-L`, `PCT`, `GB`, `HOME`, `AWAY`, `CONF`, `PPG`, `OPPG`, `DIFF`, `STRK`, `L10`, Playoff/Play-In cut lines), interactive Offense vs. Defense efficiency quadrant, and dedicated team pages with rosters, schedules, shot charts, and lineups.
- **Player Stats & Dedicated Player Profiles (`/stats`, `/players/[id]`)** — Sortable official box-score & shooting leaderboards (Per Game, Totals, Per 36) and full player pages featuring bio data, 5-season career tables, embedded shot charts, and most-played 5-man lineups.
- **Interactive Shot Charts & Lineup Explorer (`/shots`, `/lineups`)** — Regulation NBA half-court SVG (Hexbin efficiency vs. league average + Make/Miss scatter + zone table) and 2/3/5-man lineup efficiency tables.
- **Global Search + Light & Dark Mode** — Instant header search across all NBA players and teams with full Light & Dark theme support.

---

## Architecture

```text
Live NBA CDN (Today's Scoreboard, Live Boxscores)  ──►  FastAPI TTL Cache (30s live / 24h final)
                                                                    │
NBA CDN (5-Season History) + ESPN Rosters (Bios)                    ▼
        │  concurrent httpx + incremental cache       FastAPI on AWS Lambda (ARM64 Container)
        ▼                                             + API Gateway HTTP API
Python Pipeline (nba_core.pipeline) ──► DuckDB + S3 ────────┘       │
                                                                    ▼
                                                      Next.js (TypeScript) on AWS Amplify Gen 3
```

---

## Quick Start

### Option 1 — Docker Compose (Recommended)

```bash
docker compose up --build
```

### Option 2 — Local Development

```bash
# 1. Install Python & Node dependencies
make setup

# 2. Pull live official NBA data (or run `make seed` for instant offline data)
make ingest

# 3. Start FastAPI (:8000) and Next.js (:3000) concurrently
make dev
```

- **Web App**: [http://localhost:3000](http://localhost:3000)
- **FastAPI OpenAPI Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## Testing & CI/CD

- **Continuous Integration** ([.github/workflows/ci.yml](.github/workflows/ci.yml)): Runs `ruff`, `pytest`, `tsc --noEmit`, `next build`, and multi-stage Docker Buildx verification on every push and pull request.
- **Automated Daily Refresh** ([.github/workflows/daily-refresh.yml](.github/workflows/daily-refresh.yml)): Runs daily at `11:00 UTC` (6:00 AM EST) to ingest completed NBA games, validate DuckDB integrity, and export Parquet artifacts.
- Run all checks locally: `make lint && make test`.
