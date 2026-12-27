"""Deterministic, realistic two-season NBA seed generator for fast offline dev and testing."""

from __future__ import annotations

import math
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np

from nba_core.config import settings
from nba_core.db import export_parquet_snapshots, get_connection, init_schema
from nba_core.pipeline.ingest import upsert_teams
from nba_core.pipeline.pbp_stints import build_stints_from_lineup_events, in_game_home_win_prob
from nba_core.pipeline.teams_meta import NBA_TEAMS

# Team baseline strength (points per 100 possessions above/below average) for realistic seed distributions
TEAM_STRENGTH: dict[str, tuple[float, float, float]] = {
    # abbr: (off_delta, def_delta [negative=better defense], pace)
    "OKC": (5.4, -6.2, 100.8),
    "BOS": (6.8, -3.9, 98.2),
    "CLE": (6.1, -3.4, 99.6),
    "DEN": (5.8, -1.5, 98.7),
    "NYK": (4.9, -2.4, 97.4),
    "MIN": (2.2, -5.1, 98.1),
    "DAL": (4.5, -1.6, 99.4),
    "MEM": (3.8, -2.9, 102.4),
    "HOU": (1.6, -4.6, 99.8),
    "ORL": (-1.1, -5.8, 97.0),
    "MIL": (3.5, -1.2, 100.1),
    "LAL": (2.9, -0.8, 99.9),
    "GSW": (2.6, -2.1, 100.5),
    "IND": (4.7, 1.4, 102.9),
    "PHX": (3.2, 0.9, 99.1),
    "SAS": (1.2, -3.1, 100.2),
    "MIA": (0.4, -2.3, 96.8),
    "LAC": (0.6, -2.8, 98.4),
    "SAC": (2.8, 1.5, 100.7),
    "DET": (0.5, -1.4, 99.5),
    "ATL": (1.7, 1.8, 102.1),
    "PHI": (0.9, 0.6, 98.3),
    "CHI": (0.1, 2.1, 101.6),
    "TOR": (-0.9, 1.3, 100.3),
    "POR": (-2.4, 1.8, 100.9),
    "NOP": (-1.5, 1.9, 99.7),
    "BKN": (-2.9, 2.4, 98.0),
    "CHA": (-3.2, 2.8, 99.8),
    "UTA": (-3.5, 4.1, 101.2),
    "WAS": (-5.8, 5.4, 102.0),
}

# Headline stars mapped to teams so leaderboard verification looks immediately recognizable
STAR_ROSTERS: dict[str, list[tuple[str, str, float, float, float, float]]] = {
    # abbr: [(name, pos, age, off_skill, def_skill, usage)]
    "OKC": [
        ("Shai Gilgeous-Alexander", "G", 28, 7.6, 2.1, 0.328),
        ("Jalen Williams", "F", 25, 3.4, 2.3, 0.252),
        ("Chet Holmgren", "C", 24, 2.6, 4.4, 0.214),
        ("Alex Caruso", "G", 32, -0.4, 4.1, 0.142),
        ("Isaiah Hartenstein", "C", 28, 0.9, 3.1, 0.158),
    ],
    "DEN": [
        ("Nikola Jokic", "C", 31, 9.1, 1.8, 0.308),
        ("Jamal Murray", "G", 29, 3.2, -0.3, 0.258),
        ("Aaron Gordon", "F", 31, 1.7, 1.5, 0.178),
        ("Christian Braun", "G-F", 25, 1.1, 1.6, 0.165),
        ("Michael Porter Jr.", "F", 28, 2.1, -0.4, 0.205),
    ],
    "BOS": [
        ("Jayson Tatum", "F", 28, 5.6, 1.9, 0.302),
        ("Jaylen Brown", "G-F", 30, 3.5, 1.2, 0.289),
        ("Derrick White", "G", 32, 2.7, 2.9, 0.194),
        ("Kristaps Porzingis", "C", 31, 3.1, 2.4, 0.238),
        ("Jrue Holiday", "G", 36, 0.8, 2.6, 0.162),
    ],
    "DAL": [
        ("Luka Doncic", "G", 27, 8.2, -0.4, 0.352),
        ("Kyrie Irving", "G", 34, 4.6, -0.2, 0.276),
        ("Dereck Lively II", "C", 22, 1.1, 2.9, 0.145),
        ("P.J. Washington", "F", 28, 0.4, 1.8, 0.184),
        ("Klay Thompson", "G-F", 36, 1.2, -0.8, 0.201),
    ],
    "MIL": [
        ("Giannis Antetokounmpo", "F", 32, 6.7, 2.8, 0.342),
        ("Damian Lillard", "G", 36, 4.8, -1.9, 0.286),
        ("Brook Lopez", "C", 38, 0.6, 2.5, 0.165),
        ("Khris Middleton", "F", 35, 1.9, -0.4, 0.222),
        ("Gary Trent Jr.", "G", 27, 0.5, 0.2, 0.172),
    ],
    "SAS": [
        ("Victor Wembanyama", "C", 22, 4.4, 6.2, 0.305),
        ("Devin Vassell", "G-F", 26, 2.1, 0.1, 0.236),
        ("Stephon Castle", "G", 22, 0.8, 2.2, 0.205),
        ("Jeremy Sochan", "F", 23, -0.4, 2.1, 0.182),
        ("Chris Paul", "G", 41, 2.2, 0.6, 0.164),
    ],
    "CLE": [
        ("Donovan Mitchell", "G", 30, 5.2, 0.8, 0.308),
        ("Evan Mobley", "F-C", 25, 2.4, 4.1, 0.224),
        ("Darius Garland", "G", 26, 4.1, -0.9, 0.264),
        ("Jarrett Allen", "C", 28, 1.8, 2.7, 0.168),
        ("Max Strus", "G-F", 30, 0.9, 0.4, 0.165),
    ],
    "NYK": [
        ("Jalen Brunson", "G", 30, 6.1, -1.1, 0.312),
        ("Karl-Anthony Towns", "C", 31, 4.6, 0.2, 0.278),
        ("OG Anunoby", "F", 29, 1.2, 3.6, 0.186),
        ("Mikal Bridges", "G-F", 30, 1.6, 1.7, 0.198),
        ("Josh Hart", "G-F", 31, 1.1, 1.5, 0.152),
    ],
    "MIN": [
        ("Anthony Edwards", "G", 25, 5.3, 1.3, 0.318),
        ("Rudy Gobert", "C", 34, 0.2, 4.7, 0.138),
        ("Julius Randle", "F", 32, 2.3, -0.5, 0.262),
        ("Jaden McDaniels", "F", 26, -0.3, 3.1, 0.155),
        ("Naz Reid", "F-C", 27, 2.2, 0.8, 0.218),
    ],
    "GSW": [
        ("Stephen Curry", "G", 38, 6.4, -0.5, 0.304),
        ("Draymond Green", "F", 36, 0.6, 3.9, 0.148),
        ("Jonathan Kuminga", "F", 24, 1.5, 0.4, 0.244),
        ("Andrew Wiggins", "F", 31, 0.9, 1.4, 0.206),
        ("Brandin Podziemski", "G", 23, 0.8, 0.9, 0.172),
    ],
    "LAL": [
        ("LeBron James", "F", 41, 4.9, 0.3, 0.289),
        ("Anthony Davis", "C", 33, 4.2, 4.3, 0.284),
        ("Austin Reaves", "G", 28, 2.7, -0.4, 0.224),
        ("Rui Hachimura", "F", 28, 0.9, -0.2, 0.181),
        ("Max Christie", "G", 23, 0.2, 1.3, 0.142),
    ],
    "ORL": [
        ("Paolo Banchero", "F", 24, 3.8, 1.2, 0.305),
        ("Franz Wagner", "F", 25, 4.1, 2.4, 0.284),
        ("Jalen Suggs", "G", 25, 1.1, 3.8, 0.214),
        ("Jonathan Isaac", "F", 29, -0.8, 4.9, 0.152),
        ("Wendell Carter Jr.", "C", 27, 0.4, 1.9, 0.165),
    ],
    "IND": [
        ("Tyrese Haliburton", "G", 26, 5.4, -1.2, 0.242),
        ("Pascal Siakam", "F", 32, 3.1, 0.6, 0.254),
        ("Myles Turner", "C", 30, 1.6, 1.9, 0.196),
        ("Andrew Nembhard", "G", 26, 0.9, 1.8, 0.178),
        ("Bennedict Mathurin", "G-F", 24, 1.5, -0.6, 0.228),
    ],
    "HOU": [
        ("Alperen Sengun", "C", 24, 3.8, 1.9, 0.272),
        ("Amen Thompson", "G-F", 23, 1.4, 3.9, 0.205),
        ("Jalen Green", "G", 24, 2.2, -0.4, 0.276),
        ("Fred VanVleet", "G", 32, 1.9, 1.6, 0.198),
        ("Tari Eason", "F", 25, 0.9, 3.2, 0.185),
    ],
    "MEM": [
        ("Ja Morant", "G", 27, 4.7, -0.3, 0.312),
        ("Jaren Jackson Jr.", "F-C", 27, 2.6, 4.1, 0.274),
        ("Desmond Bane", "G", 28, 3.1, 0.7, 0.242),
        ("Zach Edey", "C", 24, 1.4, 1.6, 0.188),
        ("Marcus Smart", "G", 32, -0.3, 2.4, 0.168),
    ],
    "PHX": [
        ("Kevin Durant", "F", 38, 5.1, 0.9, 0.292),
        ("Devin Booker", "G", 30, 4.8, -0.4, 0.296),
        ("Bradley Beal", "G", 33, 1.8, -0.6, 0.236),
        ("Tyus Jones", "G", 30, 1.7, -0.9, 0.158),
        ("Jusuf Nurkic", "C", 32, -0.2, 1.4, 0.172),
    ],
    "DET": [
        ("Cade Cunningham", "G", 25, 4.2, 0.5, 0.304),
        ("Jaden Ivey", "G", 24, 1.7, -0.4, 0.246),
        ("Jalen Duren", "C", 23, 1.3, 1.5, 0.178),
        ("Ausar Thompson", "F", 23, -0.4, 3.4, 0.168),
        ("Tobias Harris", "F", 34, 0.9, 0.4, 0.192),
    ],
    "PHI": [
        ("Joel Embiid", "C", 32, 6.2, 3.1, 0.348),
        ("Tyrese Maxey", "G", 26, 4.4, -0.6, 0.292),
        ("Paul George", "F", 36, 2.3, 1.6, 0.244),
        ("Jared McCain", "G", 22, 1.9, -0.4, 0.224),
        ("Kelly Oubre Jr.", "F", 31, 0.2, 0.8, 0.198),
    ],
}

FIRST_NAMES = [
    "Marcus", "Jalen", "Devon", "Trey", "Cam", "Isaiah", "Malik", "Jordan",
    "Caleb", "Kobe", "Darius", "Corey", "Bryce", "Nolan", "Miles", "Tari",
    "Gabe", "Luka", "Nikola", "Santi", "Onyeka", "Keegan", "Dyson", "Ayo",
]
LAST_NAMES = [
    "Walker", "Brooks", "Grant", "Monk", "Vassell", "Murphy", "Quickley",
    "Barrett", "Sharpe", "Avdija", "Giddey", "White", "Dosunmu", "Daniels",
    "Johnson", "Herro", "Adebayo", "Powell", "Zubac", "Fox", "Sabonis",
    "Barnes", "LaMelo", "Poole", "Kuzma", "Sarr", "George", "Markkanen",
]
POSITIONS = ["G", "G-F", "F", "F-C", "C"]


def _generate_shot_xy(rng: np.random.Generator) -> tuple[float, float, str, str, str, float, int, float]:
    """Generate realistic NBA half-court shot coordinates (tenths of ft) & baseline make prob."""
    bucket = rng.choice(
        ["rim", "paint", "mid", "corner3", "ab3"],
        p=[0.30, 0.15, 0.14, 0.11, 0.30],
    )
    if bucket == "rim":
        angle = rng.uniform(-math.pi * 0.25, math.pi * 1.25)
        r = rng.uniform(0, 38)
        x = r * math.cos(angle)
        y = max(-35.0, r * math.sin(angle))
        dist = math.hypot(x, y) / 10.0
        return x, y, "Restricted Area", "Center(C)", "Less Than 8 ft.", dist, 2, 0.655
    if bucket == "paint":
        x = rng.uniform(-78, 78)
        y = rng.uniform(35, 138)
        dist = math.hypot(x, y) / 10.0
        return x, y, "In The Paint (Non-RA)", "Center(C)", "8-16 ft.", dist, 2, 0.435
    if bucket == "mid":
        angle = rng.uniform(0.15, math.pi - 0.15)
        r = rng.uniform(140, 222)
        x = float(np.clip(r * math.cos(angle), -218, 218))
        y = float(max(10.0, r * math.sin(angle)))
        dist = math.hypot(x, y) / 10.0
        area = "Left Side(L)" if x < -70 else ("Right Side(R)" if x > 70 else "Center(C)")
        return x, y, "Mid-Range", area, "16-24 ft.", dist, 2, 0.422
    if bucket == "corner3":
        side = -1.0 if rng.random() < 0.5 else 1.0
        x = side * rng.uniform(222, 242)
        y = rng.uniform(-25, 86)
        dist = math.hypot(x, y) / 10.0
        zone = "Left Corner 3" if side < 0 else "Right Corner 3"
        area = "Left Side(L)" if side < 0 else "Right Side(R)"
        return x, y, zone, area, "24+ ft.", dist, 3, 0.392
    # Above the Break 3
    angle = rng.uniform(0.34, math.pi - 0.34)
    r = rng.uniform(239, 285)
    x = float(np.clip(r * math.cos(angle), -240, 240))
    y = float(max(92.0, r * math.sin(angle)))
    dist = math.hypot(x, y) / 10.0
    area = "Left Side Center(LC)" if x < -75 else ("Right Side Center(RC)" if x > 75 else "Center(C)")
    return x, y, "Above the Break 3", area, "24+ ft.", dist, 3, 0.362


def seed_database(db_path: Path | None = None, seed: int = 42) -> dict[str, int]:
    """Populate DuckDB with realistic 2025-26 (full) and 2026-27 (mid-season + upcoming) data."""
    rng = np.random.default_rng(seed)
    init_schema(db_path)

    seasons_cfg = [
        # (season, games_per_team_played, start_date, end_date, upcoming_days)
        ("2025-26", 82, date(2025, 10, 21), date(2026, 4, 12), 0),
        ("2026-27", 27, date(2026, 10, 20), date(2026, 12, 17), 7),
    ]

    # Build deterministic 10-man rosters per team (300 players total)
    dim_players: list[tuple] = []
    team_rosters: dict[int, list[dict]] = {}
    pid_counter = 200001

    for t_idx, team in enumerate(NBA_TEAMS):
        roster: list[dict] = []
        star_specs = STAR_ROSTERS.get(team.abbr, [])
        off_t, def_t, _ = TEAM_STRENGTH[team.abbr]

        for s_idx, (name, pos, age, o_sk, d_sk, usg) in enumerate(star_specs):
            pid = pid_counter
            pid_counter += 1
            roster.append(
                {
                    "player_id": pid,
                    "full_name": name,
                    "team_id": team.team_id,
                    "position": pos,
                    "age": float(age),
                    "off_skill": o_sk,
                    "def_skill": d_sk,
                    "usg": usg,
                    "mpg": 34.5 - s_idx * 1.6,
                }
            )
            dim_players.append((pid, name, team.team_id, pos, float(age), "6-6", 215))

        while len(roster) < 10:
            slot = len(roster)
            pid = pid_counter
            pid_counter += 1
            fn = FIRST_NAMES[(t_idx * 7 + slot * 3) % len(FIRST_NAMES)]
            ln = LAST_NAMES[(t_idx * 5 + slot * 11) % len(LAST_NAMES)]
            name = f"{fn} {ln}" if slot < 8 else f"{fn} {ln} Jr."
            pos = POSITIONS[slot % len(POSITIONS)]
            age = float(rng.integers(20, 34))
            tier_shift = (off_t - def_t) * 0.08
            o_sk = float(rng.normal(tier_shift - (slot - 4) * 0.42, 1.15))
            d_sk = float(rng.normal(-def_t * 0.12 - (slot - 4) * 0.25, 1.15))
            usg = float(np.clip(rng.normal(0.205 - (slot - 3) * 0.014, 0.03), 0.11, 0.29))
            mpg = float(np.clip(31.0 - slot * 2.2 + rng.normal(0, 1.8), 11.5, 35.0))
            roster.append(
                {
                    "player_id": pid,
                    "full_name": name,
                    "team_id": team.team_id,
                    "position": pos,
                    "age": age,
                    "off_skill": o_sk,
                    "def_skill": d_sk,
                    "usg": usg,
                    "mpg": mpg,
                }
            )
            dim_players.append((pid, name, team.team_id, pos, age, "6-7", 212))

        team_rosters[team.team_id] = roster

    player_fact_rows: list[tuple] = []
    team_fact_rows: list[tuple] = []
    game_rows: list[tuple] = []
    lineup_rows: list[tuple] = []
    shot_rows: list[tuple] = []
    pbp_rows: list[tuple] = []
    stint_rows: list[tuple] = []

    team_list = list(NBA_TEAMS)
    game_seq = 1

    for season_idx, (season, target_gp, start_dt, end_dt, upcoming_days) in enumerate(seasons_cfg):
        season_noise = 0.0 if season_idx == 1 else 0.7
        team_season_deltas: dict[int, tuple[float, float, float]] = {}
        team_records: dict[int, dict[str, float]] = {}

        for team in team_list:
            base_o, base_d, base_pace = TEAM_STRENGTH[team.abbr]
            o_delta = base_o + float(rng.normal(0, season_noise * 1.1))
            d_delta = base_d + float(rng.normal(0, season_noise * 1.1))
            pace = base_pace + float(rng.normal(0, 0.6))
            team_season_deltas[team.team_id] = (o_delta, d_delta, pace)
            team_records[team.team_id] = {
                "gp": 0,
                "w": 0,
                "l": 0,
                "pts": 0.0,
                "opp_pts": 0.0,
                "poss": 0.0,
            }

        # Generate balanced completed games
        total_games = (len(team_list) * target_gp) // 2
        span_days = max(1, (end_dt - start_dt).days)
        last_played: dict[int, date] = {}
        recent_games_for_pbp: list[tuple[str, str, date, int, int, int, int]] = []

        for g_idx in range(total_games):
            g_date = start_dt + timedelta(days=int(g_idx * span_days / max(1, total_games)))
            h_team = team_list[(g_idx * 7 + season_idx * 3) % len(team_list)]
            offset = 1 + ((g_idx // len(team_list) + g_idx * 3) % (len(team_list) - 1))
            a_team = team_list[(team_list.index(h_team) + offset) % len(team_list)]

            ho, hd, hp = team_season_deltas[h_team.team_id]
            ao, ad, ap = team_season_deltas[a_team.team_id]
            poss = float(np.clip((hp + ap) / 2.0 + rng.normal(0, 3.2), 88, 112))
            h_ortg = 114.2 + (ho + ad) * 0.52 + 1.45 + float(rng.normal(0, 7.6))
            a_ortg = 114.2 + (ao + hd) * 0.52 - 1.45 + float(rng.normal(0, 7.6))
            h_pts = max(80, int(round(h_ortg * poss / 100.0)))
            a_pts = max(80, int(round(a_ortg * poss / 100.0)))
            if h_pts == a_pts:
                h_pts += 3 if rng.random() < 0.54 else -2

            h_rest = min(4, max(0, (g_date - last_played[h_team.team_id]).days - 1)) if h_team.team_id in last_played else 2
            a_rest = min(4, max(0, (g_date - last_played[a_team.team_id]).days - 1)) if a_team.team_id in last_played else 2
            last_played[h_team.team_id] = g_date
            last_played[a_team.team_id] = g_date

            gid = f"002{season[2:4]}{game_seq:05d}"
            game_seq += 1
            game_rows.append(
                (
                    gid,
                    season,
                    g_date.isoformat(),
                    h_team.team_id,
                    a_team.team_id,
                    h_pts,
                    a_pts,
                    "final",
                    h_rest,
                    a_rest,
                    h_rest == 0,
                    a_rest == 0,
                )
            )

            for tid, pf, pa in [(h_team.team_id, h_pts, a_pts), (a_team.team_id, a_pts, h_pts)]:
                rec = team_records[tid]
                rec["gp"] += 1
                rec["w"] += 1 if pf > pa else 0
                rec["l"] += 1 if pf < pa else 0
                rec["pts"] += pf
                rec["opp_pts"] += pa
                rec["poss"] += poss

            if g_idx >= total_games - 10:
                recent_games_for_pbp.append((gid, season, g_date, h_team.team_id, a_team.team_id, h_pts, a_pts))

        # Generate upcoming scheduled games for the current season
        if upcoming_days > 0:
            for d_off in range(1, upcoming_days + 1):
                g_date = end_dt + timedelta(days=d_off)
                daily_games = 7 if d_off % 2 == 1 else 5
                perm = rng.permutation(len(team_list))
                for k in range(daily_games):
                    h_team = team_list[int(perm[2 * k])]
                    a_team = team_list[int(perm[2 * k + 1])]
                    h_rest = min(4, max(0, (g_date - last_played[h_team.team_id]).days - 1)) if h_team.team_id in last_played else 1
                    a_rest = min(4, max(0, (g_date - last_played[a_team.team_id]).days - 1)) if a_team.team_id in last_played else 1
                    last_played[h_team.team_id] = g_date
                    last_played[a_team.team_id] = g_date
                    gid = f"002{season[2:4]}{game_seq:05d}"
                    game_seq += 1
                    game_rows.append(
                        (
                            gid,
                            season,
                            g_date.isoformat(),
                            h_team.team_id,
                            a_team.team_id,
                            None,
                            None,
                            "scheduled",
                            h_rest,
                            a_rest,
                            h_rest == 0,
                            a_rest == 0,
                        )
                    )

        # Build fact_team_season_stats from accumulated games
        for team in team_list:
            rec = team_records[team.team_id]
            gp = max(1, int(rec["gp"]))
            wins = int(rec["w"])
            losses = int(rec["l"])
            off_r = 100.0 * rec["pts"] / max(1.0, rec["poss"])
            def_r = 100.0 * rec["opp_pts"] / max(1.0, rec["poss"])
            pace = rec["poss"] / gp
            efg = float(np.clip(0.542 + (off_r - 114.2) * 0.0042, 0.485, 0.605))
            ts = float(np.clip(efg + 0.036 + rng.normal(0, 0.005), 0.52, 0.64))
            tov = float(np.clip(0.136 - (off_r - 114.2) * 0.0018 + rng.normal(0, 0.006), 0.10, 0.175))
            oreb = float(np.clip(0.285 + rng.normal(0, 0.022), 0.22, 0.36))
            team_fact_rows.append(
                (
                    season,
                    team.team_id,
                    gp,
                    wins,
                    losses,
                    wins / gp,
                    off_r,
                    def_r,
                    off_r - def_r,
                    pace,
                    efg,
                    ts,
                    tov,
                    oreb,
                    float(np.clip(0.245 + rng.normal(0, 0.025), 0.17, 0.34)),
                    rec["pts"] / gp,
                    rec["opp_pts"] / gp,
                )
            )

        # Build fact_player_season_stats, fact_lineups, and fact_shots per team
        for team in team_list:
            roster = team_rosters[team.team_id]
            rec = team_records[team.team_id]
            team_gp = max(1, int(rec["gp"]))
            team_off = 100.0 * rec["pts"] / max(1.0, rec["poss"])
            team_def = 100.0 * rec["opp_pts"] / max(1.0, rec["poss"])
            team_pace = rec["poss"] / team_gp

            for idx, p in enumerate(roster):
                age = p["age"] - (1.0 if season_idx == 0 else 0.0)
                gp = max(8, int(round(team_gp * float(np.clip(rng.normal(0.86, 0.10), 0.52, 1.0)))))
                mpg = float(np.clip(p["mpg"] + rng.normal(0, 1.2), 9.0, 37.8))
                mins = gp * mpg
                poss_played = mins * team_pace / 48.0

                o_sk = p["off_skill"] + float(rng.normal(0, 0.45 if season_idx == 0 else 0.25))
                d_sk = p["def_skill"] + float(rng.normal(0, 0.45 if season_idx == 0 else 0.25))
                usg = float(np.clip(p["usg"] + rng.normal(0, 0.008), 0.10, 0.37))

                ts = float(np.clip(0.578 + o_sk * 0.011 + rng.normal(0, 0.018), 0.475, 0.695))
                fga_per_36 = float(np.clip(usg * 62.5 + rng.normal(0, 1.2), 5.5, 24.5))
                fga = fga_per_36 * mins / 36.0
                fg3a_share = 0.46 if "G" in p["position"] else (0.39 if p["position"] == "F" else 0.21)
                if p["full_name"] in ("Stephen Curry", "Klay Thompson", "Derrick White", "Damian Lillard"):
                    fg3a_share = 0.58
                fg3a = fga * float(np.clip(fg3a_share + rng.normal(0, 0.08), 0.02, 0.72))
                fg3_pct = float(np.clip(0.362 + o_sk * 0.005 + rng.normal(0, 0.024), 0.24, 0.455))
                fg3m = fg3a * fg3_pct
                fta = fga * float(np.clip(0.24 + max(0.0, o_sk) * 0.022 + rng.normal(0, 0.05), 0.08, 0.54))
                ft_pct = float(np.clip(0.79 + (0.04 if "G" in p["position"] else -0.03) + rng.normal(0, 0.04), 0.58, 0.93))
                ftm = fta * ft_pct
                pts = max(fg3m * 3.0 + ftm, 2.0 * ts * (fga + 0.44 * fta))
                fg2m = max(0.0, (pts - 3.0 * fg3m - ftm) / 2.0)
                fgm = min(fga, fg2m + fg3m)
                efg = (fgm + 0.5 * fg3m) / max(1.0, fga)

                reb_base = 11.4 if "C" in p["position"] else (7.1 if "F" in p["position"] else 4.5)
                reb = max(1.5, (reb_base + d_sk * 0.35 + rng.normal(0, 1.1))) * mins / 36.0
                oreb = reb * (0.30 if "C" in p["position"] else 0.18)
                dreb = reb - oreb

                ast_base = 6.4 if p["position"] == "G" else (3.6 if "F" in p["position"] else 2.6)
                if p["full_name"] in ("Nikola Jokic", "Luka Doncic", "Tyrese Haliburton", "LeBron James"):
                    ast_base = 9.5
                ast = max(0.8, (ast_base + o_sk * 0.42 + rng.normal(0, 0.9))) * mins / 36.0
                stl = max(0.3, (1.1 + d_sk * 0.16 + rng.normal(0, 0.25))) * mins / 36.0
                blk_base = 1.9 if "C" in p["position"] else (0.75 if "F" in p["position"] else 0.35)
                if p["full_name"] == "Victor Wembanyama":
                    blk_base = 3.9
                blk = max(0.1, (blk_base + d_sk * 0.22 + rng.normal(0, 0.25))) * mins / 36.0
                tov = max(0.7, (1.2 + usg * 8.2 - o_sk * 0.08 + rng.normal(0, 0.35))) * mins / 36.0
                pf = max(1.2, (2.4 + rng.normal(0, 0.45))) * mins / 36.0

                p_off_rtg = team_off + o_sk * 1.15 + float(rng.normal(0, 1.6))
                p_def_rtg = team_def - d_sk * 1.05 + float(rng.normal(0, 1.6))
                p_net_rtg = p_off_rtg - p_def_rtg
                plus_minus = p_net_rtg * poss_played / 100.0
                ast_pct = float(np.clip(ast / max(1.0, mins) * 36.0 * 0.042, 0.04, 0.52))
                reb_pct = float(np.clip(reb / max(1.0, mins) * 36.0 * 0.017, 0.04, 0.25))
                pie = float(np.clip(0.10 + (o_sk + d_sk) * 0.011, 0.03, 0.24))

                player_fact_rows.append(
                    (
                        season,
                        p["player_id"],
                        team.team_id,
                        p["position"],
                        age,
                        gp,
                        mins,
                        pts,
                        reb,
                        oreb,
                        dreb,
                        ast,
                        stl,
                        blk,
                        tov,
                        pf,
                        fgm,
                        fga,
                        fg3m,
                        fg3a,
                        ftm,
                        fta,
                        plus_minus,
                        p_off_rtg,
                        p_def_rtg,
                        p_net_rtg,
                        usg,
                        ts,
                        efg,
                        ast_pct,
                        reb_pct,
                        team_pace,
                        pie,
                    )
                )

                # Generate spatially realistic shot chart rows for top 6 rotation players per team
                if idx < 6:
                    n_shots = 85 if season_idx == 0 else 48
                    for s_i in range(n_shots):
                        x, y, zone_b, zone_a, zone_r, dist, sval, base_p = _generate_shot_xy(rng)
                        make_p = float(np.clip(base_p + o_sk * 0.012 + (ts - 0.578) * 0.45, 0.18, 0.80))
                        made = bool(rng.random() < make_p)
                        period = int(rng.integers(1, 5))
                        min_rem = int(rng.integers(0, 12))
                        sec_rem = int(rng.integers(0, 60))
                        action = "Driving Layup Shot" if sval == 2 and dist < 5 else ("Pullup Jump Shot" if sval == 2 else "Jump Shot")
                        shot_rows.append(
                            (
                                f"seed_{season}_{p['player_id']}_{s_i:04d}",
                                season,
                                f"002{season[2:4]}00001",
                                (start_dt + timedelta(days=int(rng.integers(0, span_days + 1)))).isoformat(),
                                p["player_id"],
                                p["full_name"],
                                team.team_id,
                                period,
                                min_rem,
                                sec_rem,
                                action,
                                f"{sval}PT Field Goal",
                                zone_b,
                                zone_a,
                                zone_r,
                                round(dist, 1),
                                round(x, 1),
                                round(y, 1),
                                made,
                                sval,
                            )
                        )

            # Build realistic 5-man, 3-man, and 2-man lineups per team
            lineup_templates = {
                5: [
                    [0, 1, 2, 3, 4],
                    [0, 1, 2, 3, 5],
                    [0, 1, 2, 4, 6],
                    [0, 1, 4, 5, 7],
                    [1, 2, 5, 6, 8],
                ],
                3: [
                    [0, 1, 2],
                    [0, 1, 3],
                    [0, 2, 4],
                    [1, 2, 3],
                    [0, 3, 5],
                ],
                2: [
                    [0, 1],
                    [0, 2],
                    [0, 3],
                    [1, 2],
                    [2, 4],
                ],
            }
            for gsize, combos in lineup_templates.items():
                for c_idx, idxs in enumerate(combos):
                    members = [roster[i] for i in idxs]
                    pids_str = ",".join(str(m["player_id"]) for m in members)
                    names_str = " - ".join(m["full_name"].split()[-1] if gsize == 5 else m["full_name"] for m in members)
                    mins_base = (team_gp * 11.5 if gsize == 5 else (team_gp * 16.0 if gsize == 3 else team_gp * 21.0))
                    l_mins = max(18.0, mins_base * (0.72**c_idx) * float(rng.uniform(0.85, 1.15)))
                    l_poss = l_mins * team_pace / 48.0
                    avg_o = float(np.mean([m["off_skill"] for m in members]))
                    avg_d = float(np.mean([m["def_skill"] for m in members]))
                    l_off = team_off + avg_o * 1.45 + float(rng.normal(0, 3.4))
                    l_def = team_def - avg_d * 1.35 + float(rng.normal(0, 3.4))
                    l_net = l_off - l_def
                    lineup_rows.append(
                        (
                            season,
                            gsize,
                            f"{team.team_id}_{pids_str}",
                            team.team_id,
                            pids_str,
                            names_str,
                            max(4, int(team_gp * (0.85 - 0.1 * c_idx))),
                            round(l_mins, 1),
                            round(l_poss, 1),
                            round(l_off, 1),
                            round(l_def, 1),
                            round(l_net, 1),
                            round(float(np.clip(0.542 + (l_off - 114.0) * 0.0045, 0.45, 0.66)), 3),
                            round(float(np.clip(0.578 + (l_off - 114.0) * 0.0045, 0.48, 0.69)), 3),
                            round(float(np.clip(0.135 - (l_off - 114.0) * 0.0015, 0.08, 0.20)), 3),
                            round(float(np.clip(0.285 + rng.normal(0, 0.03), 0.18, 0.40)), 3),
                            round(team_pace + float(rng.normal(0, 1.8)), 1),
                            round(l_net * l_poss / 100.0, 1),
                        )
                    )

        # Build realistic Play-by-Play and 5-on-5 stints for recent games
        for gid, g_season, g_date, h_tid, a_tid, h_final, a_final in recent_games_for_pbp:
            h_roster = team_rosters[h_tid]
            a_roster = team_rosters[a_tid]
            h_score = 0
            a_score = 0
            n_events = 96
            stint_events: list[dict] = []

            for e_idx in range(1, n_events + 1):
                frac = e_idx / n_events
                sec_elapsed = frac * 2880.0
                period = min(4, int(sec_elapsed // 720.0) + 1)
                sec_rem = max(0.0, period * 720.0 - sec_elapsed)
                clock = f"{int(sec_rem // 60):02d}:{int(sec_rem % 60):02d}"

                # Rotate bench in Q2/Q3
                h_unit = [p["player_id"] for p in (h_roster[0:5] if period in (1, 4) else h_roster[1:6])]
                a_unit = [p["player_id"] for p in (a_roster[0:5] if period in (1, 4) else a_roster[1:6])]

                # Smooth random-walk scoring toward the actual final score
                target_h = int(round(h_final * frac))
                target_a = int(round(a_final * frac))
                scoring_team = h_tid if (target_h - h_score) >= (target_a - a_score) else a_tid
                pts_add = int(rng.choice([0, 2, 2, 3], p=[0.28, 0.40, 0.10, 0.22]))
                if e_idx == n_events:
                    h_score = h_final
                    a_score = a_final
                    desc = f"End of Game — Final {h_score}-{a_score}"
                    ev_type = "period_end"
                    actor_id = None
                    ev_tid = None
                else:
                    if scoring_team == h_tid and h_score + pts_add <= h_final:
                        h_score += pts_add
                        actor = h_roster[int(rng.integers(0, 6))]
                    elif scoring_team == a_tid and a_score + pts_add <= a_final:
                        a_score += pts_add
                        actor = a_roster[int(rng.integers(0, 6))]
                    else:
                        pts_add = 0
                        actor = h_roster[int(rng.integers(0, 6))] if e_idx % 2 == 0 else a_roster[int(rng.integers(0, 6))]
                    actor_id = actor["player_id"]
                    ev_tid = actor["team_id"]
                    if pts_add == 3:
                        ev_type = "3pt"
                        desc = f"{actor['full_name']} makes 26-ft 3PT jump shot"
                    elif pts_add == 2:
                        ev_type = "2pt"
                        desc = f"{actor['full_name']} makes driving layup"
                    else:
                        ev_type = "miss"
                        desc = f"{actor['full_name']} misses jump shot; defensive rebound"

                wp = in_game_home_win_prob(h_score, a_score, sec_elapsed, pregame_home_margin=2.0)
                pbp_rows.append(
                    (
                        gid,
                        e_idx,
                        period,
                        clock,
                        round(sec_elapsed, 1),
                        ev_type,
                        ev_tid,
                        actor_id,
                        desc,
                        h_score,
                        a_score,
                        round(wp, 4),
                    )
                )
                stint_events.append(
                    {
                        "seconds_elapsed": sec_elapsed,
                        "home_lineup": h_unit,
                        "away_lineup": a_unit,
                        "home_score": h_score,
                        "away_score": a_score,
                        "ends_possession": True,
                    }
                )

            built = build_stints_from_lineup_events(
                season=g_season,
                game_id=gid,
                game_date=g_date.isoformat(),
                home_team_id=h_tid,
                away_team_id=a_tid,
                events=stint_events,
            )
            for s in built:
                stint_rows.append(
                    (
                        s.stint_id,
                        s.season,
                        s.game_id,
                        s.game_date,
                        s.home_team_id,
                        s.away_team_id,
                        s.home_player_ids,
                        s.away_player_ids,
                        s.possessions,
                        s.seconds,
                        s.home_pts,
                        s.away_pts,
                    )
                )

    with get_connection(db_path, read_only=False) as conn:
        for tbl in (
            "fact_pbp",
            "fact_lineup_stints",
            "fact_shots",
            "fact_lineups",
            "fact_games",
            "fact_player_season_stats",
            "fact_team_season_stats",
            "mart_game_predictions",
            "dim_players",
        ):
            conn.execute(f"DELETE FROM {tbl}")

        upsert_teams(conn)
        conn.executemany("INSERT OR REPLACE INTO dim_players VALUES (?, ?, ?, ?, ?, ?, ?)", dim_players)
        conn.executemany(
            "INSERT INTO fact_player_season_stats VALUES (" + ",".join(["?"] * 33) + ")",
            player_fact_rows,
        )
        conn.executemany(
            "INSERT INTO fact_team_season_stats VALUES (" + ",".join(["?"] * 17) + ")",
            team_fact_rows,
        )
        conn.executemany(
            "INSERT INTO fact_games VALUES (" + ",".join(["?"] * 12) + ")",
            game_rows,
        )
        conn.executemany(
            "INSERT INTO fact_lineups VALUES (" + ",".join(["?"] * 18) + ")",
            lineup_rows,
        )
        conn.executemany(
            "INSERT INTO fact_shots VALUES (" + ",".join(["?"] * 20) + ")",
            shot_rows,
        )
        conn.executemany(
            "INSERT INTO fact_pbp VALUES (" + ",".join(["?"] * 12) + ")",
            pbp_rows,
        )
        conn.executemany(
            "INSERT INTO fact_lineup_stints VALUES (" + ",".join(["?"] * 12) + ")",
            stint_rows,
        )

        now = datetime.now(UTC).replace(tzinfo=None)
        conn.execute(
            """
            INSERT INTO meta_pipeline_runs (run_id, started_at, finished_at, source, seasons, status, notes)
            VALUES (?, ?, ?, 'seed', '2025-26,2026-27', 'completed', 'Deterministic two-season seed')
            """,
            [str(uuid.uuid4()), now, now],
        )

    export_parquet_snapshots(db_path)
    return {
        "teams": len(NBA_TEAMS),
        "players": len(dim_players),
        "player_seasons": len(player_fact_rows),
        "games": len(game_rows),
        "lineups": len(lineup_rows),
        "shots": len(shot_rows),
        "pbp_events": len(pbp_rows),
        "stints": len(stint_rows),
    }


def main() -> None:
    from nba_core.models.runner import run_all_models

    counts = seed_database()
    print("Seeded DuckDB:", counts)
    model_counts = run_all_models(seasons=settings.default_seasons)
    print("Computed models:", model_counts)


if __name__ == "__main__":
    main()
