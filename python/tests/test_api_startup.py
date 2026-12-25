"""The API must start without the data-ingestion libraries, which are slow to load on Lambda."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HEAVY = ("numpy", "pandas", "scipy", "nba_api")

# Runs in a fresh interpreter because other tests load these libraries
SCRIPT = """
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from nba_core.api.main import create_app
from nba_core.db import init_schema

db = Path(sys.argv[1])
init_schema(db)
with TestClient(create_app(db)) as client:
    assert client.get("/api/health").status_code == 200
    # Parameterized queries, in case DuckDB loads a library on demand
    assert client.get("/api/games?season=2026-27").status_code == 200
print("loaded:", *(m for m in sys.argv[2:] if m in sys.modules))
"""


def test_api_starts_without_ingestion_libraries(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-W", "ignore", "-c", SCRIPT, str(tmp_path / "t.duckdb"), *HEAVY],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "loaded:"
