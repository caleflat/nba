# NBA Analytics Platform

A local-first NBA analytics web application inspired by **dunksandthrees.com** and **darko.app**, combining a **Next.js (TypeScript)** frontend with a **Python (FastAPI + DuckDB/Parquet)** data and modeling engine.

## Features (v1)

- **Player Impact Leaderboard (`/`)** — Sortable, filterable player impact metrics with color-coded percentile bars, shooting efficiency, and on/off splits across current and prior seasons.
- **Team Ratings & Game Predictions (`/teams`, `/games`)** — Opponent-adjusted offensive/defensive/net ratings, interactive Offense vs. Defense scatter plot, daily slate matchup cards, win probabilities, and predicted spreads.
- **Lineups, Shot Charts & Play-by-Play (`/lineups`, `/shots`, `/games/[id]`)** — 2-man to 5-man lineup explorer, interactive half-court SVG shot chart (hexbin vs. scatter modes with zone efficiency vs. league average), and game play-by-play win-probability timelines.
- **Light & Dark Mode** — First-class light and dark analytics themes with tabular monospace numerals.
- **Modular Modeling Engine (`python/src/nba_core/models/`)** — Versioned `mart_player_ratings` and 5-on-5 `fact_lineup_stints` designed to plug in a custom possession-level RAPM + box-score prior + Kalman-decay model without changing the API or UI.

## Stack

- **Frontend (`web/`)**: Next.js (App Router), TypeScript, Tailwind CSS, TanStack Table, D3 / custom SVG charts
- **Backend API (`python/src/nba_core/api/`)**: FastAPI + Uvicorn + Pydantic
- **Analytics & Storage (`python/src/nba_core/pipeline/`, `models/`)**: DuckDB, Parquet, Polars, NumPy, SciPy, `nba_api`

## Quick Start

```bash
# 1. Install Python & Node dependencies
make setup

# 2. Populate local DuckDB with live NBA data (or use `make seed` for instant offline sample data)
make ingest

# 3. Start FastAPI (:8000) and Next.js (:3000) together
make dev
```

Visit [http://localhost:3000](http://localhost:3000) for the web app and [http://localhost:8000/docs](http://localhost:8000/docs) for the interactive FastAPI OpenAPI docs.
