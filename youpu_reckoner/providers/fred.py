"""FRED series provider using the official no-key graph CSV download."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from io import StringIO
from typing import Protocol

from youpu_reckoner.http import TextHttpClient, UrllibJsonClient

from ._coerce import _coerce_float
from .base import ProviderParseError, SignalProvider

FRED_GRAPH_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"


class FredHttpClient(TextHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class FredSeriesQuery:
    series_id: str
    start_date: str | None = None
    end_date: str | None = None


@dataclass(frozen=True)
class FredObservation:
    date: str
    value: float | None


@dataclass(frozen=True)
class FredSeriesResult:
    series_id: str
    observations: tuple[FredObservation, ...]


class FredProvider(SignalProvider):
    """Retrieve public FRED observations without treating them as forecasts."""

    provider_id = "fred"
    display_name = "Federal Reserve Economic Data"
    capabilities = (
        "macro_series",
        "credit_spreads",
        "financial_stress",
        "energy_series",
        "eia_mirrored_series",
    )

    def __init__(self, http_client: FredHttpClient | None = None):
        self.http_client = http_client or UrllibJsonClient()

    def get_series(self, query: FredSeriesQuery) -> FredSeriesResult:
        if not query.series_id.strip():
            raise ValueError("series_id cannot be empty")
        payload = self.http_client.get_text(
            FRED_GRAPH_CSV_URL,
            params={
                "id": query.series_id,
                "cosd": query.start_date,
                "coed": query.end_date,
            },
        )
        return self._parse_csv(query.series_id, payload)

    def _parse_csv(self, series_id: str, payload: str) -> FredSeriesResult:
        reader = csv.DictReader(StringIO(payload))
        if not reader.fieldnames:
            raise ProviderParseError("FRED CSV has no headers")
        date_column = (
            "observation_date"
            if "observation_date" in reader.fieldnames
            else "DATE"
            if "DATE" in reader.fieldnames
            else None
        )
        if date_column is None or series_id not in reader.fieldnames:
            raise ProviderParseError(
                f"FRED CSV missing date or {series_id!r} column"
            )

        observations = tuple(
            FredObservation(
                date=str(row.get(date_column, "")),
                value=_coerce_float(row.get(series_id)),
            )
            for row in reader
            if row and row.get(date_column)
        )
        return FredSeriesResult(series_id=series_id, observations=observations)
