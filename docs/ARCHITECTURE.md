# FiveOnFive Architecture Notes

## 1. Data Ingestion & Storage (`python/src/nba_core/pipeline/`, `db.py`)

- **Live Historical Ingestion (`make ingest` / `nba-ingest`)**:
  - Fetches 5 full NBA seasons (`2022-23` through `2026-27`) concurrently via `httpx` from NBA CDN feeds (`cdn_ingest.py`) with incremental local caching (`data/raw`, override with `NBA_RAW_DIR`).
  - Syncs real player bios (birthdates, exact season ages, heights, weights) from ESPN team rosters (`player_bios.py`).
  - Loads a DuckDB star schema (`dim_teams`, `dim_players`, `fact_games`, `fact_player_season_stats`, `fact_team_season_stats`, `fact_lineups`, `fact_lineup_stints`, `fact_stint_counts`, `fact_shots`, `fact_pbp`, `mart_team_ratings`, `mart_game_predictions`) and exports portable Parquet snapshots to `data/processed/`.
- **Offline Seed (`make seed` / `nba-seed`)**:
  - Generates a deterministic two-season dataset (`2025-26` + `2026-27`) with 30 teams, 300 players, 1,600+ games, lineups, shots, and PBP for instant offline development and automated tests.
- **Team Ratings & Pregame Predictions (`models/team_and_games.py`)**:
  - Fits a ridge-regularized least-squares model over completed game margins to compute Strength of Schedule (`sos`) and opponent-adjusted efficiency ratings (`adj_off_rtg`, `adj_def_rtg`, `adj_net_rtg`), and generates pregame win probabilities, spreads, and totals with home-court (`+2.3`) and back-to-back (`-1.35`) rest adjustments. Once a game is final its prediction is never recalculated.

---

## 2. Live Proxy & Serverless HTTP API (`python/src/nba_core/api/`)

- **FastAPI on AWS Lambda (`main.py`, `docker/lambda-api.Dockerfile`)**:
  - Packaged as an ARM64 Lambda container behind API Gateway HTTP API using AWS Lambda Web Adapter.
  - On startup (`lifespan`) and request fallback, `s3_sync.py` downloads `nba.duckdb` from S3 (`fiveonfive-nba-data-998423407778`) to Lambda `/tmp` and refreshes automatically when the S3 `ETag` changes after the daily ETL job.
  - Adds route-tuned `Cache-Control` (`stale-while-revalidate`) headers across all `GET /api/*` routes.
- **Dual-Source Live Proxy (`live_nba.py`)**:
  - Thread-safe in-memory TTL cache (20–30s for live games, 24h for finals).
  - Primary source: `cdn.nba.com` (live scoreboard, box scores, and live play-by-play with Brownian-bridge in-game win probability from `pbp_stints.py`).
  - Automatic fallback: `site.api.espn.com` (used automatically on AWS Lambda where Akamai blocks `cdn.nba.com` IPs, providing live scoreboard, box scores, linescores, full play-by-play, and ESPN win probability).
- **Local-Only Live Simulator (`mock_live.py`)**:
  - Strictly gated behind `NBA_MOCK_LIVE=1` (never enabled in Lambda/production; verified by unit test).
  - Powers `make dev-live` with 3 live games ticking every 5s over `/api/ws/mock`.

---

## 3. Real-Time WebSocket Score Broadcaster (`python/src/nba_core/ws/handler.py`)

- **Zero-Extra-Dependency ARM64 Zip Lambda (`fiveonfive-ws`, 128 MB)**:
  - Uses Python stdlib + Lambda's built-in `boto3` (~4 KB package).
  - Handles API Gateway WebSocket routes (`$connect`, `$disconnect`, `sync`) backed by DynamoDB table `fiveonfive-ws-connections` (`PAY_PER_REQUEST`, 2-hour TTL).
  - Triggered every minute by EventBridge (`fiveonfive-ws-tick`):
    - **Idle fast-exit**: If 0 active connections exist in DynamoDB or 0 NBA games are currently live, exits immediately (~270ms).
    - **Active live loop**: Polls every 5 seconds for ~55 seconds, compares SHA-256 payload hashes, and pushes diffs to all connected clients via API Gateway Management API (automatically pruning `410 Gone` stale connections).
- **Apple Watch alerts (`ws/alerts.py`)**:
  - The watch app registers its push token, team, and alert choices with `POST /api/alerts`. Nothing else about the user is stored, and a watch that hasn't opened the app for 60 days expires.
  - The same tick sends tip-off, close-finish (last 5 minutes and each overtime, within 5 points), and final alerts through Amazon SNS mobile push. It also polls live games when watches are registered but no browser is connected.
  - DynamoDB table `fiveonfive-alerts` holds the watches and a claim for each alert, so each one is sent once.
  - Off until `NBA_ALERTS_TABLE` is set. `scripts/setup_watch_alerts.py` creates the AWS resources and sets the variables; it only prints its plan unless you pass `--apply`.

---

## 4. Next.js 15 Frontend (`web/`)

- **Hosting & Instant Navigation**:
  - Deployed to **AWS Amplify Gen 3** (`web/amplify.jsonc`).
  - `web/src/app/layout.tsx` sets `export const dynamic = "force-dynamic"` so Amplify serves RSC payloads (`text/x-component`) on client transitions instead of static HTML full-page reloads.
  - `web/src/lib/api.ts` implements an in-memory SWR cache with inflight deduplication, synchronous `peek*` reads, and hover/idle route prefetching.
- **Real-Time Client (`AppProvider.tsx`)**:
  - Manages native `WebSocket` connection with exponential-backoff reconnect, automatic pause/resume on browser tab visibility changes, HTTP fallback polling, and emerald score-change flash state.
- **UI System (`globals.css`, `src/app/*`, `src/components/*`)**:
  - Dense Classic Sports Reference design (flat surfaces, `1px` hairlines, zebra-striped tabular tables, underline navigation, full Light & Dark modes) across `/`, `/games`, `/games/[id]`, `/standings`, `/teams/[abbr]`, `/stats`, `/players/[id]`, `/shots`, and `/lineups`.

---

## 5. CI/CD & Security (`.github/workflows/`)

- **Zero-Secret AWS OIDC**: GitHub Actions assumes least-privilege IAM role `fiveonfive-github-deploy` via `token.actions.githubusercontent.com` locked to `caleflat/nba` `refs/heads/main`.
- **Path-Filtered Deploys (`deploy.yml`)**: Only rebuilds and deploys the changed tier (`python/` → ARM64 Lambda container on `ubuntu-24.04-arm`, `ws/` → zip Lambda, `web/` → Amplify Gen 3).
