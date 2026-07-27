"""U.S. Bureau of Labor Statistics public-data provider."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol
from urllib.parse import quote

from youpu_reckoner.http import JsonHttpClient, UrllibJsonClient

from ._coerce import _coerce_float
from .base import ProviderParseError, SignalProvider

BLS_SERIES_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data"


class BlsHttpClient(JsonHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class BlsSeriesQuery:
    series_id: str
    latest_only: bool = True


@dataclass(frozen=True)
class BlsObservation:
    year: int
    period: str
    period_name: str
    value: float | None
    latest: bool
    footnotes: tuple[str, ...]


@dataclass(frozen=True)
class BlsSeriesResult:
    series_id: str
    observations: tuple[BlsObservation, ...]


class BlsProvider(SignalProvider):
    """Retrieve published BLS inflation and labor-market observations."""

    provider_id = "bls"
    display_name = "U.S. Bureau of Labor Statistics"
    capabilities = ("inflation", "employment", "labor_statistics")

    def __init__(self, http_client: BlsHttpClient | None = None):
        self.http_client = http_client or UrllibJsonClient()

    def get_series(self, query: BlsSeriesQuery) -> BlsSeriesResult:
        series_id = query.series_id.strip().upper()
        if not series_id:
            raise ValueError("series_id cannot be empty")
        payload = self.http_client.get_json(
            f"{BLS_SERIES_URL}/{quote(series_id, safe='')}",
            params={"latest": query.latest_only},
        )
        return self._parse(series_id, payload)

    def _parse(self, series_id: str, payload: Any) -> BlsSeriesResult:
        if not isinstance(payload, Mapping):
            raise ProviderParseError("BLS response must be a JSON object")
        if payload.get("status") != "REQUEST_SUCCEEDED":
            messages = payload.get("message")
            raise ProviderParseError(f"BLS request failed: {messages}")
        results = payload.get("Results")
        if not isinstance(results, Mapping):
            raise ProviderParseError("BLS response missing Results")
        series = results.get("series")
        if not isinstance(series, list) or not series:
            raise ProviderParseError("BLS response contains no series")
        raw_series = series[0]
        if not isinstance(raw_series, Mapping):
            raise ProviderParseError("BLS series payload is malformed")
        data = raw_series.get("data")
        if not isinstance(data, list):
            raise ProviderParseError("BLS series contains no data list")

        observations: list[BlsObservation] = []
        for item in data:
            if not isinstance(item, Mapping):
                continue
            footnotes: list[str] = []
            raw_footnotes = item.get("footnotes")
            if isinstance(raw_footnotes, list):
                for note in raw_footnotes:
                    if isinstance(note, Mapping) and note.get("text"):
                        footnotes.append(str(note["text"]))
            try:
                year = int(str(item.get("year", "")))
            except ValueError:
                continue
            observations.append(
                BlsObservation(
                    year=year,
                    period=str(item.get("period", "")),
                    period_name=str(item.get("periodName", "")),
                    value=_coerce_float(item.get("value")),
                    latest=(
                        item.get("latest") is True
                        or str(item.get("latest", "")).strip().lower() == "true"
                    ),
                    footnotes=tuple(footnotes),
                )
            )
        return BlsSeriesResult(series_id=series_id, observations=tuple(observations))
