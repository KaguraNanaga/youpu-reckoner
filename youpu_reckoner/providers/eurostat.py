"""Generic Eurostat Statistics API provider for bounded JSON-stat queries."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol
from urllib.parse import quote

from youpu_reckoner.http import JsonHttpClient, UrllibJsonClient

from ._coerce import _coerce_float
from .base import ProviderParseError, SignalProvider

EUROSTAT_BASE_URL = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
)


class EurostatHttpClient(JsonHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class EurostatQuery:
    dataset_code: str
    filters: Mapping[str, str] = field(default_factory=dict)
    last_time_period: int | None = None
    language: str = "EN"
    max_cells: int = 10_000


@dataclass(frozen=True)
class EurostatObservation:
    coordinates: tuple[tuple[str, str], ...]
    labels: tuple[tuple[str, str], ...]
    value: float

    def coordinate(self, dimension: str) -> str | None:
        return dict(self.coordinates).get(dimension)


@dataclass(frozen=True)
class EurostatResult:
    dataset_code: str
    label: str
    source: str
    updated: str | None
    dimensions: tuple[str, ...]
    observations: tuple[EurostatObservation, ...]


class EurostatProvider(SignalProvider):
    provider_id = "eurostat"
    display_name = "Eurostat"
    capabilities = ("eu_official_statistics", "inflation", "trade", "labor")

    def __init__(self, http_client: EurostatHttpClient | None = None):
        self.http_client = http_client or UrllibJsonClient()

    def get_dataset(self, query: EurostatQuery) -> EurostatResult:
        dataset_code = query.dataset_code.strip()
        if not dataset_code:
            raise ValueError("dataset_code cannot be empty")
        if query.max_cells <= 0:
            raise ValueError("max_cells must be positive")
        params: dict[str, object] = {
            "format": "JSON",
            "lang": query.language,
            "lastTimePeriod": query.last_time_period,
        }
        params.update(query.filters)
        payload = self.http_client.get_json(
            f"{EUROSTAT_BASE_URL}/{quote(dataset_code, safe='')}",
            params=params,
        )
        return self._parse(dataset_code, payload, max_cells=query.max_cells)

    def _parse(
        self,
        dataset_code: str,
        payload: Any,
        *,
        max_cells: int,
    ) -> EurostatResult:
        if not isinstance(payload, Mapping):
            raise ProviderParseError("Eurostat response must be a JSON object")
        raw_dimensions = payload.get("id")
        raw_sizes = payload.get("size")
        if not isinstance(raw_dimensions, list) or not isinstance(raw_sizes, list):
            raise ProviderParseError("Eurostat response missing id or size")
        dimensions = tuple(str(item) for item in raw_dimensions)
        try:
            sizes = tuple(int(item) for item in raw_sizes)
        except (TypeError, ValueError) as exc:
            raise ProviderParseError("Eurostat dimension sizes are invalid") from exc
        if len(dimensions) != len(sizes):
            raise ProviderParseError("Eurostat id and size lengths differ")
        cell_count = math.prod(sizes)
        if cell_count > max_cells:
            raise ProviderParseError(
                f"Eurostat response has {cell_count} cells; max_cells={max_cells}"
            )

        dimension_meta = payload.get("dimension")
        if not isinstance(dimension_meta, Mapping):
            raise ProviderParseError("Eurostat response missing dimension metadata")
        codes_by_dimension: list[tuple[str, ...]] = []
        labels_by_dimension: list[Mapping[str, Any]] = []
        for dimension, expected_size in zip(dimensions, sizes):
            meta = dimension_meta.get(dimension)
            if not isinstance(meta, Mapping):
                raise ProviderParseError(f"Eurostat missing metadata for {dimension}")
            category = meta.get("category")
            if not isinstance(category, Mapping):
                raise ProviderParseError(f"Eurostat missing categories for {dimension}")
            index = category.get("index")
            if isinstance(index, Mapping):
                try:
                    codes = tuple(
                        str(code)
                        for code, _position in sorted(
                            index.items(), key=lambda pair: int(pair[1])
                        )
                    )
                except (TypeError, ValueError) as exc:
                    raise ProviderParseError(
                        f"Eurostat category index is invalid for {dimension}"
                    ) from exc
            elif isinstance(index, list):
                codes = tuple(str(code) for code in index)
            else:
                raise ProviderParseError(
                    f"Eurostat category index is missing for {dimension}"
                )
            if len(codes) != expected_size:
                raise ProviderParseError(
                    f"Eurostat category count differs for {dimension}"
                )
            codes_by_dimension.append(codes)
            labels = category.get("label")
            labels_by_dimension.append(labels if isinstance(labels, Mapping) else {})

        raw_values = payload.get("value", {})
        if isinstance(raw_values, Mapping):
            indexed_values = raw_values.items()
        elif isinstance(raw_values, list):
            indexed_values = enumerate(raw_values)
        else:
            raise ProviderParseError("Eurostat value must be an object or list")

        observations: list[EurostatObservation] = []
        for raw_index, raw_value in indexed_values:
            value = _coerce_float(raw_value)
            if value is None:
                continue
            try:
                flat_index = int(raw_index)
            except (TypeError, ValueError):
                continue
            if flat_index < 0 or flat_index >= cell_count:
                continue
            positions = [0] * len(sizes)
            remainder = flat_index
            for index in range(len(sizes) - 1, -1, -1):
                positions[index] = remainder % sizes[index]
                remainder //= sizes[index]
            coordinates: list[tuple[str, str]] = []
            labels: list[tuple[str, str]] = []
            for index, dimension in enumerate(dimensions):
                code = codes_by_dimension[index][positions[index]]
                coordinates.append((dimension, code))
                labels.append(
                    (dimension, str(labels_by_dimension[index].get(code, code)))
                )
            observations.append(
                EurostatObservation(
                    coordinates=tuple(coordinates),
                    labels=tuple(labels),
                    value=value,
                )
            )

        return EurostatResult(
            dataset_code=dataset_code,
            label=str(payload.get("label", dataset_code)),
            source=str(payload.get("source", "Eurostat")),
            updated=str(payload["updated"]) if payload.get("updated") else None,
            dimensions=dimensions,
            observations=tuple(observations),
        )
