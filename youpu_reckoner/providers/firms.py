"""NASA FIRMS area API provider for satellite thermal-anomaly observations."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from io import StringIO
from typing import Protocol
from urllib.parse import quote

from youpu_reckoner.config import missing_credential_message, resolve_credential
from youpu_reckoner.http import TextHttpClient, UrllibJsonClient

from ._coerce import _coerce_float
from .base import ProviderParseError, SignalProvider

FIRMS_AREA_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"


class FirmsHttpClient(TextHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class FirmsAreaQuery:
    source: str = "VIIRS_NOAA20_NRT"
    area: str = "world"
    day_range: int = 1
    start_date: str | None = None


@dataclass(frozen=True)
class FirmsDetection:
    latitude: float
    longitude: float
    acquisition_date: str
    acquisition_time: str
    satellite: str | None
    instrument: str | None
    confidence: str | None
    brightness: float | None
    fire_radiative_power: float | None
    day_night: str | None


@dataclass(frozen=True)
class FirmsAreaResult:
    source: str
    area: str
    detections: tuple[FirmsDetection, ...]


def _validate_area(area: str) -> str:
    normalized = area.strip()
    if normalized.lower() == "world":
        return "world"
    parts = normalized.split(",")
    if len(parts) != 4:
        raise ValueError("area must be 'world' or west,south,east,north")
    try:
        west, south, east, north = (float(part) for part in parts)
    except ValueError as exc:
        raise ValueError("area coordinates must be numeric") from exc
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("area coordinates are outside valid bounds or order")
    return normalized


class FirmsProvider(SignalProvider):
    provider_id = "nasa_firms"
    display_name = "NASA FIRMS"
    capabilities = ("thermal_anomalies", "active_fire_observations")

    def __init__(
        self,
        map_key: str | None = None,
        http_client: FirmsHttpClient | None = None,
        config_path: str | None = None,
    ):
        resolved_map_key = resolve_credential(
            "firms_map_key", map_key, config_path=config_path
        )
        if http_client is None and not resolved_map_key:
            raise ValueError(missing_credential_message("firms_map_key"))
        self.map_key = resolved_map_key or ""
        self.http_client = http_client or UrllibJsonClient()

    def get_area(self, query: FirmsAreaQuery = FirmsAreaQuery()) -> FirmsAreaResult:
        source = query.source.strip()
        if not source:
            raise ValueError("source cannot be empty")
        area = _validate_area(query.area)
        if not 1 <= query.day_range <= 5:
            raise ValueError("day_range must be between 1 and 5")
        parts = [
            FIRMS_AREA_URL,
            quote(self.map_key, safe=""),
            quote(source, safe="-._"),
            quote(area, safe=",.-"),
            str(query.day_range),
        ]
        if query.start_date:
            parts.append(quote(query.start_date, safe="-"))
        payload = self.http_client.get_text("/".join(parts))
        return self._parse(source, area, payload)

    def _parse(self, source: str, area: str, payload: str) -> FirmsAreaResult:
        reader = csv.DictReader(StringIO(payload))
        if not reader.fieldnames:
            raise ProviderParseError("FIRMS CSV has no headers")
        required = {"latitude", "longitude", "acq_date", "acq_time"}
        if not required.issubset(reader.fieldnames):
            raise ProviderParseError("FIRMS CSV missing required location or time columns")
        detections: list[FirmsDetection] = []
        for row in reader:
            latitude = _coerce_float(row.get("latitude"))
            longitude = _coerce_float(row.get("longitude"))
            if latitude is None or longitude is None:
                continue
            detections.append(
                FirmsDetection(
                    latitude=latitude,
                    longitude=longitude,
                    acquisition_date=str(row.get("acq_date", "")),
                    acquisition_time=str(row.get("acq_time", "")),
                    satellite=str(row["satellite"]) if row.get("satellite") else None,
                    instrument=(
                        str(row["instrument"]) if row.get("instrument") else None
                    ),
                    confidence=(
                        str(row["confidence"]) if row.get("confidence") else None
                    ),
                    brightness=_coerce_float(
                        row.get("bright_ti4", row.get("brightness"))
                    ),
                    fire_radiative_power=_coerce_float(row.get("frp")),
                    day_night=str(row["daynight"]) if row.get("daynight") else None,
                )
            )
        return FirmsAreaResult(
            source=source,
            area=area,
            detections=tuple(detections),
        )
