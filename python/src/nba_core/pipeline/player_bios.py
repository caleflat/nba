"""Fetch real NBA player bios (dateOfBirth, height, weight, position) from ESPN public rosters."""

from __future__ import annotations

import logging
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import duckdb
import httpx

from nba_core.db import export_parquet_snapshots, get_connection

logger = logging.getLogger(__name__)

ESPN_TEAMS_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams"
ESPN_ROSTER_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{team_id}/roster"


def normalize_player_name(name: str) -> str:
    """Fold accents, punctuation, and generational suffixes for reliable cross-source matching."""
    nfkd = unicodedata.normalize("NFKD", name)
    ascii_only = "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()
    ascii_only = re.sub(r"[^a-z0-9\s]", "", ascii_only)
    tokens = [t for t in ascii_only.split() if t not in ("jr", "sr", "ii", "iii", "iv", "v")]
    return " ".join(tokens)


def _season_ref_date(season: str) -> date:
    """Return reference date for calculating a player's age in `season` (Feb 1 NBA standard, or today if current)."""
    try:
        start_yr = int(season.split("-")[0])
        feb1 = date(start_yr + 1, 2, 1)
        return min(feb1, date.today())
    except Exception:
        return date.today()


def _age_on_date(dob_iso: str, ref: date) -> float | None:
    try:
        dob = date.fromisoformat(dob_iso[:10])
        return round((ref - dob).days / 365.2425, 1)
    except Exception:
        return None


def fetch_espn_player_bios() -> dict[str, dict]:
    """Pull all 30 current NBA team rosters from ESPN's public JSON API (~1s)."""
    bios: dict[str, dict] = {}
    with httpx.Client(timeout=15.0) as client:
        teams_resp = client.get(ESPN_TEAMS_URL)
        teams_resp.raise_for_status()
        teams = teams_resp.json()["sports"][0]["leagues"][0]["teams"]
        team_ids = [t["team"]["id"] for t in teams]

        def _fetch_one(espn_tid: str) -> list[dict]:
            try:
                r = client.get(ESPN_ROSTER_URL.format(team_id=espn_tid))
                if r.status_code != 200:
                    return []
                return r.json().get("athletes", [])
            except Exception:
                return []

        with ThreadPoolExecutor(max_workers=12) as pool:
            futs = [pool.submit(_fetch_one, tid) for tid in team_ids]
            for fut in as_completed(futs):
                for ath in fut.result():
                    full_name = str(ath.get("fullName") or "").strip()
                    if not full_name:
                        continue
                    key = normalize_player_name(full_name)
                    dob = str(ath.get("dateOfBirth") or "")[:10]
                    height = str(ath.get("displayHeight") or "").strip() or None
                    weight_raw = ath.get("weight")
                    weight = int(round(float(weight_raw))) if weight_raw else None
                    pos_abbr = str((ath.get("position") or {}).get("abbreviation") or "").strip() or None
                    bios[key] = {
                        "dob": dob if len(dob) == 10 else None,
                        "height": height,
                        "weight": weight,
                        "position": pos_abbr,
                    }
    return bios


def sync_player_bios_in_db(
    conn: duckdb.DuckDBPyConnection,
    bios: dict[str, dict] | None = None,
) -> dict[str, int]:
    """Update real season-accurate ages, heights, and weights in DuckDB tables."""
    bio_map = bios if bios is not None else fetch_espn_player_bios()
    if not bio_map:
        return {"matched_players": 0, "updated_season_rows": 0}

    players = conn.execute("SELECT player_id, full_name FROM dim_players").fetchall()
    today = date.today()
    pid_to_dob: dict[int, str] = {}
    dim_updates: list[tuple] = []

    for pid, full_name in players:
        key = normalize_player_name(str(full_name))
        bio = bio_map.get(key)
        if bio and bio.get("dob"):
            pid_to_dob[int(pid)] = bio["dob"]
            cur_age = _age_on_date(bio["dob"], today)
            dim_updates.append((cur_age, bio["height"], bio["weight"], int(pid)))
        else:
            # Clear fake 26.0 placeholder for players without bio match
            dim_updates.append((None, None, None, int(pid)))

    conn.executemany(
        "UPDATE dim_players SET age = ?, height = COALESCE(?, height), weight = COALESCE(?, weight) WHERE player_id = ?",
        dim_updates,
    )

    # Update exact season-specific ages across fact_player_season_stats and mart_player_ratings
    seasons = [
        str(r[0])
        for r in conn.execute("SELECT DISTINCT season FROM fact_player_season_stats").fetchall()
    ]
    updated_rows = 0
    for season in seasons:
        ref = _season_ref_date(season)
        conn.execute("UPDATE fact_player_season_stats SET age = NULL WHERE season = ?", [season])
        conn.execute("UPDATE mart_player_ratings SET age = NULL WHERE season = ?", [season])

        season_updates = []
        for pid, dob in pid_to_dob.items():
            age_val = _age_on_date(dob, ref)
            if age_val is not None:
                season_updates.append((age_val, season, pid))
        if season_updates:
            conn.executemany(
                "UPDATE fact_player_season_stats SET age = ? WHERE season = ? AND player_id = ?",
                season_updates,
            )
            conn.executemany(
                "UPDATE mart_player_ratings SET age = ? WHERE season = ? AND player_id = ?",
                season_updates,
            )
            updated_rows += len(season_updates)

    return {"matched_players": len(pid_to_dob), "updated_season_rows": updated_rows}


def main(db_path: Path | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    with get_connection(db_path, read_only=False) as conn:
        result = sync_player_bios_in_db(conn)
    export_parquet_snapshots(db_path)
    print("Synced real player bios:", result)


if __name__ == "__main__":
    main()
