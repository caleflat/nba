# FiveOnFive — Live NBA Scores, GameCast, Standings & Shot Charts

[![CI](https://github.com/caleflat/nba/actions/workflows/ci.yml/badge.svg)](https://github.com/caleflat/nba/actions/workflows/ci.yml)
[![Deploy](https://github.com/caleflat/nba/actions/workflows/deploy.yml/badge.svg)](https://github.com/caleflat/nba/actions/workflows/deploy.yml)
[![Daily NBA Refresh](https://github.com/caleflat/nba/actions/workflows/daily-refresh.yml/badge.svg)](https://github.com/caleflat/nba/actions/workflows/daily-refresh.yml)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-fiveonfive.amplify.app-1d4ed8)](https://fiveonfive.amplify.app)

**Live App:** [https://fiveonfive.amplify.app](https://fiveonfive.amplify.app)

A full-stack, real-time NBA web application built with a dense classic Sports Reference aesthetic. Combines a **Next.js 15 (TypeScript + Tailwind)** frontend on **AWS Amplify Gen 3**, a **Python (FastAPI + DuckDB)** analytical and live-proxy API on **AWS Lambda (ARM64 Container)**, and a serverless **WebSocket live-score broadcaster** on **AWS API Gateway WebSockets + DynamoDB + EventBridge**.

Covers live game streaming alongside **5 full official NBA seasons (`2022-23` through `2026-27`)** — **6,100+ games**, **944,000+ shot coordinates**, and **5,200+ 2/3/5-man lineup combinations** — running near-zero monthly cost on AWS Free Tier.

---

## Key Features

- **Real-Time Live Scoreboard & WebSocket Streaming (`/`, `/games`)** — Persistent top broadcast ticker and scorecards powered by AWS API Gateway WebSockets (`5s` SHA-256 diff broadcaster with DynamoDB connection tracking and tab-visibility pause/resume), score-change flash indicators, and automatic HTTP fallback.
- **Split-Screen GameCast (`/games/[id]`)** — Quarter-by-quarter linescores, full Away & Home box scores with team logos, team comparison table, interactive Win Probability curve, game Shot Chart, and a sticky real-time Play-by-Play rail synced with live updates.
- **Official Conference Standings & Efficiency Chart (`/standings`, `/teams/[abbr]`)** — Eastern & Western Conference tables (`W-L`, `W/L%`, `GB`, `Home`, `Away`, `Conf`, `PS/G`, `PA/G`, `DIFF`, `ORtg`, `DRtg`, `Net`, `STRK`, `L10`, playoff/play-in cut lines), an interactive ORtg vs. DRtg scatter plot with `#1–#30` league ranks and synced rankings table, and dedicated Team Hubs.
- **Player Stats & Profiles (`/stats`, `/players/[id]`)** — Sortable official box-score and shooting leaderboards (Per Game, Totals, Per 36) and dedicated player profiles with NBA headshots, bios, 5-season career tables, shot charts, and top 5-man lineups.
- **Interactive Shot Charts & Lineup Explorer (`/shots`, `/lineups`)** — Regulation NBA half-court SVG (League-Relative Efficiency Hexbins + Make/Miss scatter + zone table) and 2/3/5-man lineup efficiency tables.
- **Instant Navigation + Light & Dark Mode** — Client-side SWR cache, hover/idle prefetching, global player/team search, and full Light & Dark mode support.

---

## Architecture

```text
Live NBA CDN + ESPN Public Feeds
   ├──► FastAPI on AWS Lambda (ARM64 Container) + API Gateway HTTP API
   │       ├── Dual-source live proxy (NBA CDN primary, ESPN fallback on Lambda)
   │       └── S3-synced DuckDB (cold-start download + ETag refresh)
   │
   └──► WebSocket Broadcaster Lambda (128MB ARM64 Zip) + EventBridge (1m tick)
           ├── DynamoDB connection store (PAY_PER_REQUEST + TTL)
           └── 5s SHA-256 diff push over API Gateway WebSocket API
                                   │
                                   ▼
                Next.js 15 (TypeScript) on AWS Amplify Gen 3
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for a deeper breakdown of the data pipeline, WebSocket lifecycle, and AWS deployment setup.

---

## Quick Start

### Option 1 — Local Dev with Live Mock Game Simulator (Recommended for Testing Live UI)

Simulates 3 crunch-time NBA games (`BOS @ LAL`, `OKC @ SAS`, `NYK @ DEN`) ticking every 5 seconds over a local WebSocket (strictly disabled in production):

```bash
make setup
make seed        # Instant offline dataset (or `make ingest` for full 5-season NBA data)
make dev-live    # FastAPI (:8000, NBA_MOCK_LIVE=1) + Next.js (:3000)
```

### Option 2 — Local Dev with Real Live NBA Data

```bash
make dev         # FastAPI (:8000) + Next.js (:3000)
```

### Option 3 — Docker Compose

```bash
docker compose up --build
```

- **Web App**: [http://localhost:3000](http://localhost:3000)
- **FastAPI OpenAPI Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## Testing & Zero-Secret CI/CD

- **Continuous Integration** ([.github/workflows/ci.yml](.github/workflows/ci.yml)): Runs `ruff`, `pytest`, `tsc --noEmit`, `next build`, and multi-stage Docker Buildx verification on every push and PR.
- **OIDC Auto-Deploy** ([.github/workflows/deploy.yml](.github/workflows/deploy.yml)): Test-gated, path-filtered production deploys on `main` using short-lived GitHub OIDC credentials (zero static AWS keys): native ARM64 Lambda container builds (`ubuntu-24.04-arm`), WebSocket Lambda zip deploys, and AWS Amplify Gen 3 deploys.
- **Automated Daily ETL** ([.github/workflows/daily-refresh.yml](.github/workflows/daily-refresh.yml)): Runs daily at `11:00 UTC` (6:00 AM EST) to ingest completed NBA games, recompute team ratings/predictions, export Parquet snapshots, and sync `nba.duckdb` to Amazon S3.
- Run all checks locally: `make lint && make test`.
