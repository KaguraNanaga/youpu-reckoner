"""NOAA Hazard Mapping System fire-point provider for the Americas."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from io import StringIO
from typing import Protocol

from youpu_reckoner.http import CurlTextClient, TextHttpClient

from ._coerce import _coerce_float
from .base import ProviderParseError, SignalProvider

NOAA_HMS_TEXT_URL = (
    "https://satepsanone.nesdis.noaa.gov/pub/FIRE/web/HMS/Fire_Points/Text/"
    "{year}/{month}/hms_fire{date_slug}.txt"
)
HMS_COVERAGE = (-170.0, 14.6, -50.0, 72.0)


class NoaaHmsHttpClient(TextHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class NoaaHmsFireQuery:
    date: str
    area: str | None = None
    max_records: int = 50_000


@dataclass(frozen=True)
class NoaaHmsFireDetection:
    longitude: float
    latitude: float
    year_day: str
    time: str
    satellite: str | None
    method: str | None
    ecosystem: str | None
    fire_radiative_power: float | None


@dataclass(frozen=True)
class NoaaHmsFireResult:
    date: str
    area: str | None
    coverage_complete: bool
    truncated: bool
    source_url: str
    detections: tuple[NoaaHmsFireDetection, ...]


class NoaaHmsProvider(SignalProvider):
    """Retrieve no-key daily fire points within NOAA HMS coverage."""

    provider_id = "noaa_hms"
    display_name = "NOAA Hazard Mapping System"
    capabilities = (
        "thermal_anomalies",
        "active_fire_observations",
        "americas_fire_points",
    )

    def __init__(self, http_client: NoaaHmsHttpClient | None = None):
        self.http_client = http_client or CurlTextClient()

    def get_fire_points(
        self,
        query: NoaaHmsFireQuery,
    ) -> NoaaHmsFireResult:
        try:
            date = datetime.strptime(query.date, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("NOAA HMS date must use YYYY-MM-DD") from exc
        if not 1 <= query.max_records <= 1_000_000:
            raise ValueError("max_records must be between 1 and 1000000")
        area_bounds = self._parse_area(query.area)
        date_slug = date.strftime("%Y%m%d")
        source_url = NOAA_HMS_TEXT_URL.format(
            year=date.strftime("%Y"),
            month=date.strftime("%m"),
            date_slug=date_slug,
        )
        payload = self.http_client.get_text(source_url)
        detections, truncated = self._parse(payload, area_bounds, query.max_records)
        return NoaaHmsFireResult(
            date=query.date,
            area=query.area,
            coverage_complete=self._coverage_complete(area_bounds) and not truncated,
            truncated=truncated,
            source_url=source_url,
            detections=detections,
        )

    def _parse(
        self,
        payload: str,
        area: tuple[float, float, float, float] | None,
        max_records: int,
    ) -> tuple[tuple[NoaaHmsFireDetection, ...], bool]:
        reader = csv.DictReader(StringIO(payload), skipinitialspace=True)
        if not reader.fieldnames:
            raise ProviderParseError("NOAA HMS text file has no headers")
        reader.fieldnames = [name.strip() for name in reader.fieldnames]
        required = {"Lon", "Lat", "YearDay", "Time"}
        if not required.issubset(reader.fieldnames):
            raise ProviderParseError("NOAA HMS text file is missing required columns")
        detections: list[NoaaHmsFireDetection] = []
        truncated = False
        for row in reader:
            longitude = _coerce_float(row.get("Lon"))
            latitude = _coerce_float(row.get("Lat"))
            if longitude is None or latitude is None:
                continue
            if area is not None:
                west, south, east, north = area
                if not (west <= longitude <= east and south <= latitude <= north):
                    continue
            if len(detections) >= max_records:
                truncated = True
                break
            frp = _coerce_float(row.get("FRP"))
            detections.append(
                NoaaHmsFireDetection(
                    longitude=longitude,
                    latitude=latitude,
                    year_day=str(row.get("YearDay", "")).strip(),
                    time=str(row.get("Time", "")).strip().zfill(4),
                    satellite=self._optional_text(row.get("Satellite")),
                    method=self._optional_text(row.get("Method")),
                    ecosystem=self._optional_text(row.get("Ecosystem")),
                    fire_radiative_power=frp if frp is not None and frp >= 0 else None,
                )
            )
        return tuple(detections), truncated

    @staticmethod
    def _parse_area(area: str | None) -> tuple[float, float, float, float] | None:
        if area is None:
            return None
        parts = area.split(",")
        if len(parts) != 4:
            raise ValueError("area must use west,south,east,north")
        try:
            west, south, east, north = (float(part) for part in parts)
        except ValueError as exc:
            raise ValueError("area coordinates must be numeric") from exc
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError("area coordinates are outside valid bounds or order")
        return west, south, east, north

    @staticmethod
    def _coverage_complete(
        area: tuple[float, float, float, float] | None,
    ) -> bool:
        if area is None:
            return False
        west, south, east, north = area
        coverage_west, coverage_south, coverage_east, coverage_north = HMS_COVERAGE
        return (
            coverage_west <= west
            and south >= coverage_south
            and east <= coverage_east
            and north <= coverage_north
        )

    @staticmethod
    def _optional_text(value: object) -> str | None:
        if value is None or not str(value).strip():
            return None
        return str(value).strip()
