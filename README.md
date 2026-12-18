# FiveOnFive — NBA Impact Analytics & Prediction Platform

[![CI](https://github.com/caleflat/nba/actions/workflows/ci.yml/badge.svg)](https://github.com/caleflat/nba/actions/workflows/ci.yml)
[![Daily NBA Refresh](https://github.com/caleflat/nba/actions/workflows/daily-refresh.yml/badge.svg)](https://github.com/caleflat/nba/actions/workflows/daily-refresh.yml)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-fiveonfive.amplify.app-0d9488)](https://fiveonfive.amplify.app)

**Live App:** [https://fiveonfive.amplify.app](https://fiveonfive.amplify.app)

A full-stack NBA analytics and statistical modeling platform combining a **Next.js (TypeScript)** frontend on **AWS Amplify Gen 3** with a **Python (FastAPI + DuckDB/Parquet + SciPy)** ingestion and modeling engine on **AWS Lambda (ARM64 Container) + API Gateway HTTP API + Amazon S3**.

Ingests **5 full NBA seasons (`2022-23` through `2026-27`)** — **5,317 completed games**, **944,000+ shot coordinates**, and **159,500+ 5-on-5 possession stints** — via concurrent NBA CDN & ESPN pipelines with incremental caching.

---

## Key Features

- **Player Impact Leaderboard (`/`)** — Sortable, filterable player ratings with Dunks & Threes-style color-coded percentile bars, live **Model Switcher** (`rapm_v3`, `proj_v3`, `rapm_v2`, `baseline_v1`), and 5-season history.
- **5-Season Prior-Informed Bayesian RAPM & Aging Projections** — Sparse ridge regression (`scipy.sparse.linalg.lsqr`) over 159K+ real 5-on-5 stints anchored to a hybrid Structural-BPM + Learned-SPM + Shot-Making-Over-Expected prior.
- **Team Power Ratings & Quadrant Scatter (`/teams`)** — Strength-of-schedule ridge-adjusted offense/defense ratings, interactive SVG Offense vs. Defense quadrant plot, and 82-game win/playoff projections.
- **Games, Win Probabilities & Play-by-Play (`/games`, `/games/[id]`)** — Daily slate matchup cards with predicted spreads, O/U totals, rest/B2B adjustments, and interactive in-game Brownian-bridge win-probability timelines.
- **Lineup Explorer & Shot Charts (`/lineups`, `/shots`)** — 2-man, 3-man, and 5-man unit efficiency tables plus an interactive regulation NBA half-court SVG (Hexbin efficiency vs. league average + Make/Miss scatter + zone breakdown).
- **First-Class Light & Dark Mode** — Responsive analytics UI with tabular monospace numerals.

---

## Model Validation & Benchmarks

Strict out-of-sample team net-rating prediction (prior-season player ratings weighted by next-season minutes) and correlation against public **DARKO DPM** (`321` matched players, `≥ 200` min):

| Model Version | Description | OOS `24-25 → 25-26` ($r$) | DARKO DPM Corr ($r$) |
| :--- | :--- | :---: | :---: |
| `baseline_v1` | Box z-scores + shrunk team-relative on/off | `0.62` | `0.81` |
| `rapm_v2` | 3-season Learned SPM + Prior-Informed RAPM | `0.76` | `0.872` |
| **`rapm_v3`** *(default)* | 5-season Age-Aware-Decay Hybrid BPM/SPM + SMOE + RAPM | `0.766` (RMSE `3.87`) | **`0.902`** (`O 0.905`) |
| **`proj_v3`** | `rapm_v3` + empirical NBA aging-curve drift | **`0.823`** (**RMSE `3.41`**) | `0.884` (`O 0.910`) |

---

## Architecture

```text
NBA CDN (Boxscores, PBP, Shots, Schedule) + ESPN Rosters (Bios)
        │  concurrent httpx + incremental cache
        ▼
Python Pipeline (nba_core.pipeline) ──► DuckDB (nba.duckdb) + Parquet ──► Amazon S3
        │
        ▼
Modeling Engine (SciPy sparse LSQR / NumPy) ──► Versioned Marts (rapm_v3, proj_v3, team/game preds)
        │
        ▼
FastAPI on AWS Lambda (ARM64 Container) + API Gateway HTTP API ──► Next.js on AWS Amplify Gen 3
```

---

## Quick Start

### Option 1 — Docker Compose (Recommended)

```bash
# Builds multi-stage API & standalone Next.js images and starts both services
# Automatically seeds on first boot (set NBA_AUTO_INGEST=true to pull live NBA CDN data)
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
- **Automated Daily Refresh** ([.github/workflows/daily-refresh.yml](.github/workflows/daily-refresh.yml)): Runs daily at `11:00 UTC` (6:00 AM EST) to ingest completed NBA games, recompute all models, validate DuckDB integrity, and export Parquet artifacts.
- Run all checks locally: `make lint && make test`.
