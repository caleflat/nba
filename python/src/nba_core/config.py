"""Central configuration for the NBA analytics workspace."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_repo_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "Makefile").exists() or (parent / ".git").exists():
            return parent
    return Path.cwd()


REPO_ROOT = _find_repo_root()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NBA_", env_file=".env", extra="ignore")

    data_dir: Path = REPO_ROOT / "data"
    db_path: Path = REPO_ROOT / "data" / "nba.duckdb"
    raw_dir: Path = Path("/tmp/fiveonfive_cache")
    processed_dir: Path = REPO_ROOT / "data" / "processed"

    default_seasons: list[str] = ["2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
    current_season: str = "2026-27"
    prior_season: str = "2025-26"
    default_model_version: str = "team_v1"

    nba_api_timeout: int = 30
    nba_api_delay_seconds: float = 0.75
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://fiveonfive.amplify.app",
    ]


settings = Settings()
