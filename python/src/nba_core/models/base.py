"""Common model interface so baseline_v1 and future custom RAPM/DPM models are interchangeable."""

from __future__ import annotations

from abc import ABC, abstractmethod

import duckdb


class PlayerImpactModel(ABC):
    """Interface for any player impact model writing into mart_player_ratings."""

    model_version: str

    @abstractmethod
    def fit_and_write(self, conn: duckdb.DuckDBPyConnection, season: str) -> int:
        """Fit/evaluate the model for `season`, upsert into mart_player_ratings, and return row count."""
