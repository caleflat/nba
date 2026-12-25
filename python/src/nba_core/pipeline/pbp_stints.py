"""Play-by-play utilities: in-game win probability curves and 5-on-5 stint parsing."""

from __future__ import annotations

import math
from dataclasses import dataclass

REGULATION_SECONDS = 2880.0  # 4 x 12 minutes
OT_SECONDS = 300.0  # 5 minutes per OT
FULL_GAME_STD = 11.8  # Typical NBA game margin standard deviation


def parse_clock_to_seconds_remaining(clock: str) -> float:
    """Parse ISO-8601 NBA clock ('PT10M24.00S') or 'MM:SS' into seconds remaining in period."""
    text = clock.strip()
    if text.startswith("PT"):
        text = text[2:]
        mins = 0.0
        secs = 0.0
        if "M" in text:
            m_part, text = text.split("M", 1)
            mins = float(m_part)
        if "S" in text:
            s_part = text.split("S", 1)[0]
            secs = float(s_part)
        return mins * 60.0 + secs
    if ":" in text:
        m_part, s_part = text.split(":", 1)
        return float(m_part) * 60.0 + float(s_part)
    return 0.0


def period_and_clock_to_elapsed(period: int, clock: str) -> float:
    """Convert (period, clock remaining) into total game seconds elapsed."""
    rem = parse_clock_to_seconds_remaining(clock)
    if period <= 4:
        return (period - 1) * 720.0 + (720.0 - rem)
    return REGULATION_SECONDS + (period - 5) * OT_SECONDS + (OT_SECONDS - rem)


def in_game_home_win_prob(
    home_score: int,
    away_score: int,
    seconds_elapsed: float,
    pregame_home_margin: float = 0.0,
) -> float:
    """Estimate home team's live win probability using Brownian-bridge margin diffusion."""
    score_diff = float(home_score - away_score)
    if seconds_elapsed >= REGULATION_SECONDS:
        # Overtime or end of regulation
        rem_frac = max(0.005, (OT_SECONDS - ((seconds_elapsed - REGULATION_SECONDS) % OT_SECONDS)) / REGULATION_SECONDS)
        if seconds_elapsed >= REGULATION_SECONDS and score_diff != 0 and ((seconds_elapsed - REGULATION_SECONDS) % OT_SECONDS == 0):
            return 1.0 if score_diff > 0 else 0.0
    else:
        rem_frac = max(0.002, (REGULATION_SECONDS - seconds_elapsed) / REGULATION_SECONDS)

    expected_final_margin = score_diff + pregame_home_margin * rem_frac
    remaining_std = max(0.75, FULL_GAME_STD * math.sqrt(rem_frac))
    # Normal CDF; the API loads this module, so avoid importing SciPy for it
    prob = 0.5 * math.erfc(-expected_final_margin / (remaining_std * math.sqrt(2.0)))
    return max(0.001, min(0.999, prob))


@dataclass
class StintRecord:
    stint_id: str
    season: str
    game_id: str
    game_date: str | None
    home_team_id: int
    away_team_id: int
    home_player_ids: str
    away_player_ids: str
    possessions: float
    seconds: float
    home_pts: int
    away_pts: int


def build_stints_from_lineup_events(
    *,
    season: str,
    game_id: str,
    game_date: str | None,
    home_team_id: int,
    away_team_id: int,
    events: list[dict],
) -> list[StintRecord]:
    """Build 5-on-5 possession stints from ordered PBP events carrying active lineups.

    Each event dict is expected to have:
      - seconds_elapsed: float
      - home_lineup: list[int] (5 player IDs)
      - away_lineup: list[int] (5 player IDs)
      - home_score: int
      - away_score: int
      - ends_possession: bool (optional)
    """
    if not events:
        return []

    stints: list[StintRecord] = []
    cur_home = tuple(sorted(events[0]["home_lineup"]))
    cur_away = tuple(sorted(events[0]["away_lineup"]))
    start_sec = float(events[0]["seconds_elapsed"])
    start_h_pts = int(events[0]["home_score"])
    start_a_pts = int(events[0]["away_score"])
    poss = 0.0
    stint_idx = 0

    for ev in events:
        h_lineup = tuple(sorted(ev["home_lineup"]))
        a_lineup = tuple(sorted(ev["away_lineup"]))
        ev_sec = float(ev["seconds_elapsed"])
        ev_h_pts = int(ev["home_score"])
        ev_a_pts = int(ev["away_score"])

        if h_lineup != cur_home or a_lineup != cur_away:
            elapsed = max(0.0, ev_sec - start_sec)
            if elapsed > 0 or poss > 0:
                stint_idx += 1
                stints.append(
                    StintRecord(
                        stint_id=f"{game_id}_s{stint_idx:03d}",
                        season=season,
                        game_id=game_id,
                        game_date=game_date,
                        home_team_id=home_team_id,
                        away_team_id=away_team_id,
                        home_player_ids=",".join(str(x) for x in cur_home),
                        away_player_ids=",".join(str(x) for x in cur_away),
                        possessions=max(0.5, poss) if elapsed >= 6.0 else poss,
                        seconds=elapsed,
                        home_pts=max(0, ev_h_pts - start_h_pts),
                        away_pts=max(0, ev_a_pts - start_a_pts),
                    )
                )
            cur_home = h_lineup
            cur_away = a_lineup
            start_sec = ev_sec
            start_h_pts = ev_h_pts
            start_a_pts = ev_a_pts
            poss = 0.0

        if ev.get("ends_possession"):
            poss += 1.0

    last = events[-1]
    elapsed = max(0.0, float(last["seconds_elapsed"]) - start_sec)
    if elapsed > 0 or poss > 0:
        stint_idx += 1
        stints.append(
            StintRecord(
                stint_id=f"{game_id}_s{stint_idx:03d}",
                season=season,
                game_id=game_id,
                game_date=game_date,
                home_team_id=home_team_id,
                away_team_id=away_team_id,
                home_player_ids=",".join(str(x) for x in cur_home),
                away_player_ids=",".join(str(x) for x in cur_away),
                possessions=max(0.5, poss) if elapsed >= 6.0 else poss,
                seconds=elapsed,
                home_pts=max(0, int(last["home_score"]) - start_h_pts),
                away_pts=max(0, int(last["away_score"]) - start_a_pts),
            )
        )

    return stints
