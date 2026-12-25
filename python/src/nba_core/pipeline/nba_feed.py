"""Small helpers for NBA feeds, shared by the API and the ingestion pipeline.

The API loads this module on every cold start, so keep pandas, SciPy and nba_api out of it.
"""

from __future__ import annotations

import math

NBA_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Referer": "https://www.nba.com/",
    "Origin": "https://www.nba.com",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "x-nba-stats-origin": "stats",
    "x-nba-stats-token": "true",
}


def classify_shot_zone(x: float, y: float, is_three: bool) -> tuple[str, str, str, float]:
    """Classify (xLegacy, yLegacy) in tenths of a foot into official NBA shot zones."""
    dist = math.hypot(x, y) / 10.0
    if is_three:
        if y <= 92.5 and abs(x) >= 215.0:
            if x < 0:
                return "Left Corner 3", "Left Side(L)", "24+ ft.", dist
            return "Right Corner 3", "Right Side(R)", "24+ ft.", dist
        area = "Left Side Center(LC)" if x < -75 else ("Right Side Center(RC)" if x > 75 else "Center(C)")
        return "Above the Break 3", area, "24+ ft.", dist

    if dist <= 4.2:
        return "Restricted Area", "Center(C)", "Less Than 8 ft.", dist
    if abs(x) <= 80.0 and y <= 145.0:
        return "In The Paint (Non-RA)", "Center(C)", "8-16 ft.", dist
    area = "Left Side(L)" if x < -70 else ("Right Side(R)" if x > 70 else "Center(C)")
    rng = "8-16 ft." if dist < 16.0 else "16-24 ft."
    return "Mid-Range", area, rng, dist
