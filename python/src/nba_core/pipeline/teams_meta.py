"""Canonical NBA team metadata (IDs, conferences, divisions, and brand colors)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TeamMeta:
    team_id: int
    abbr: str
    name: str
    city: str
    nickname: str
    conference: str
    division: str
    primary_color: str
    secondary_color: str


NBA_TEAMS: tuple[TeamMeta, ...] = (
    TeamMeta(1610612737, "ATL", "Atlanta Hawks", "Atlanta", "Hawks", "East", "Southeast", "#E03A3E", "#C1D32F"),
    TeamMeta(1610612738, "BOS", "Boston Celtics", "Boston", "Celtics", "East", "Atlantic", "#007A33", "#BA9653"),
    TeamMeta(1610612751, "BKN", "Brooklyn Nets", "Brooklyn", "Nets", "East", "Atlantic", "#000000", "#FFFFFF"),
    TeamMeta(1610612766, "CHA", "Charlotte Hornets", "Charlotte", "Hornets", "East", "Southeast", "#1D1160", "#00788C"),
    TeamMeta(1610612741, "CHI", "Chicago Bulls", "Chicago", "Bulls", "East", "Central", "#CE1141", "#000000"),
    TeamMeta(1610612739, "CLE", "Cleveland Cavaliers", "Cleveland", "Cavaliers", "East", "Central", "#860038", "#FDBB30"),
    TeamMeta(1610612742, "DAL", "Dallas Mavericks", "Dallas", "Mavericks", "West", "Southwest", "#00538C", "#B8C4CA"),
    TeamMeta(1610612743, "DEN", "Denver Nuggets", "Denver", "Nuggets", "West", "Northwest", "#0E2240", "#FEC524"),
    TeamMeta(1610612765, "DET", "Detroit Pistons", "Detroit", "Pistons", "East", "Central", "#C8102E", "#1D42BA"),
    TeamMeta(1610612744, "GSW", "Golden State Warriors", "Golden State", "Warriors", "West", "Pacific", "#1D428A", "#FFC72C"),
    TeamMeta(1610612745, "HOU", "Houston Rockets", "Houston", "Rockets", "West", "Southwest", "#CE1141", "#000000"),
    TeamMeta(1610612754, "IND", "Indiana Pacers", "Indiana", "Pacers", "East", "Central", "#002D62", "#FDBB30"),
    TeamMeta(1610612746, "LAC", "LA Clippers", "LA", "Clippers", "West", "Pacific", "#C8102E", "#1D428A"),
    TeamMeta(1610612747, "LAL", "Los Angeles Lakers", "Los Angeles", "Lakers", "West", "Pacific", "#552583", "#FDB927"),
    TeamMeta(1610612763, "MEM", "Memphis Grizzlies", "Memphis", "Grizzlies", "West", "Southwest", "#5D76A9", "#12173F"),
    TeamMeta(1610612748, "MIA", "Miami Heat", "Miami", "Heat", "East", "Southeast", "#98002E", "#F9A01B"),
    TeamMeta(1610612749, "MIL", "Milwaukee Bucks", "Milwaukee", "Bucks", "East", "Central", "#00471B", "#EEE1C6"),
    TeamMeta(1610612750, "MIN", "Minnesota Timberwolves", "Minnesota", "Timberwolves", "West", "Northwest", "#0C2340", "#78BE20"),
    TeamMeta(1610612740, "NOP", "New Orleans Pelicans", "New Orleans", "Pelicans", "West", "Southwest", "#0C2340", "#C8102E"),
    TeamMeta(1610612752, "NYK", "New York Knicks", "New York", "Knicks", "East", "Atlantic", "#006BB6", "#F58426"),
    TeamMeta(1610612760, "OKC", "Oklahoma City Thunder", "Oklahoma City", "Thunder", "West", "Northwest", "#007AC1", "#EF3B24"),
    TeamMeta(1610612753, "ORL", "Orlando Magic", "Orlando", "Magic", "East", "Southeast", "#0077C0", "#C4CED4"),
    TeamMeta(1610612755, "PHI", "Philadelphia 76ers", "Philadelphia", "76ers", "East", "Atlantic", "#006BB6", "#ED174C"),
    TeamMeta(1610612756, "PHX", "Phoenix Suns", "Phoenix", "Suns", "West", "Pacific", "#1D1160", "#E56020"),
    TeamMeta(1610612757, "POR", "Portland Trail Blazers", "Portland", "Trail Blazers", "West", "Northwest", "#E03A3E", "#000000"),
    TeamMeta(1610612758, "SAC", "Sacramento Kings", "Sacramento", "Kings", "West", "Pacific", "#5A2D81", "#63727A"),
    TeamMeta(1610612759, "SAS", "San Antonio Spurs", "San Antonio", "Spurs", "West", "Southwest", "#000000", "#C4CED4"),
    TeamMeta(1610612761, "TOR", "Toronto Raptors", "Toronto", "Raptors", "East", "Atlantic", "#CE1141", "#000000"),
    TeamMeta(1610612762, "UTA", "Utah Jazz", "Utah", "Jazz", "West", "Northwest", "#002B5C", "#F9A01B"),
    TeamMeta(1610612764, "WAS", "Washington Wizards", "Washington", "Wizards", "East", "Southeast", "#002B5C", "#E31837"),
)

TEAM_BY_ID: dict[int, TeamMeta] = {t.team_id: t for t in NBA_TEAMS}
TEAM_BY_ABBR: dict[str, TeamMeta] = {t.abbr: t for t in NBA_TEAMS}
