"""ECB Data Portal SDMX provider using the official CSV representation."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from io import StringIO
from typing import Protocol
from urllib.parse import quote

from youpu_reckoner.http import TextHttpClient, UrllibJsonClient

from ._coerce import _coerce_float
from .base import ProviderParseError, SignalProvider

ECB_DATA_URL = "https://data-api.ecb.europa.eu/service/data"


class EcbHttpClient(TextHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class EcbSeriesQuery:
    flow_ref: str
    key: str
    start_period: str | None = None
    end_period: str | None = None
    first_n_observations: int | None = None
    last_n_observations: int | None = 20
    detail: str = "dataonly"


@dataclass(frozen=True)
class EcbObservation:
    series_key: str
    time_period: str
    value: float | None
    dimensions: tuple[tuple[str, str], ...]

    def dimension(self, name: str) -> str | None:
        return dict(self.dimensions).get(name)


@dataclass(frozen=True)
class EcbSeriesResult:
    flow_ref: str
    key: str
    observations: tuple[EcbObservation, ...]


class EcbProvider(SignalProvider):
    provider_id = "ecb"
    display_name = "ECB Data Portal"
    capabilities = ("euro_area_rates", "money", "credit", "bank_balance_sheets")

    def __init__(self, http_client: EcbHttpClient | None = None):
        self.http_client = http_client or UrllibJsonClient()

    def get_series(self, query: EcbSeriesQuery) -> EcbSeriesResult:
        flow_ref = query.flow_ref.strip()
        key = query.key.strip()
        if not flow_ref or not key:
            raise ValueError("flow_ref and key cannot be empty")
        for name, value in (
            ("first_n_observations", query.first_n_observations),
            ("last_n_observations", query.last_n_observations),
        ):
            if value is not None and value <= 0:
                raise ValueError(f"{name} must be positive")
        if query.detail not in {"full", "dataonly", "serieskeysonly", "nodata"}:
            raise ValueError("unsupported ECB detail value")
        payload = self.http_client.get_text(
            f"{ECB_DATA_URL}/{quote(flow_ref, safe=',._-')}/{quote(key, safe='+._-')}",
            params={
                "format": "csvdata",
                "startPeriod": query.start_period,
                "endPeriod": query.end_period,
                "firstNObservations": query.first_n_observations,
                "lastNObservations": query.last_n_observations,
                "detail": query.detail,
            },
        )
        return self._parse(flow_ref, key, payload)

    def _parse(self, flow_ref: str, key: str, payload: str) -> EcbSeriesResult:
        reader = csv.DictReader(StringIO(payload))
        if not reader.fieldnames:
            raise ProviderParseError("ECB CSV has no headers")
        required = {"KEY", "TIME_PERIOD", "OBS_VALUE"}
        if not required.issubset(reader.fieldnames):
            raise ProviderParseError("ECB CSV missing KEY, TIME_PERIOD, or OBS_VALUE")
        observations: list[EcbObservation] = []
        excluded = {"KEY", "TIME_PERIOD", "OBS_VALUE"}
        for row in reader:
            if not row.get("TIME_PERIOD"):
                continue
            dimensions = tuple(
                (name, str(value))
                for name, value in row.items()
                if name not in excluded and value not in (None, "")
            )
            observations.append(
                EcbObservation(
                    series_key=str(row.get("KEY", "")),
                    time_period=str(row["TIME_PERIOD"]),
                    value=_coerce_float(row.get("OBS_VALUE")),
                    dimensions=dimensions,
                )
            )
        return EcbSeriesResult(
            flow_ref=flow_ref,
            key=key,
            observations=tuple(observations),
        )
