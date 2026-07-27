"""U.S. EIA Open Data v2 provider for bounded energy-data queries."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol
from urllib.parse import quote

from youpu_reckoner.config import missing_credential_message, resolve_credential
from youpu_reckoner.http import JsonHttpClient, UrllibJsonClient

from .base import ProviderParseError, SignalProvider

EIA_BASE_URL = "https://api.eia.gov/v2"


class EiaHttpClient(JsonHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class EiaQuery:
    route: str
    data_fields: tuple[str, ...]
    facets: Mapping[str, str | tuple[str, ...]] = field(default_factory=dict)
    frequency: str | None = None
    start: str | None = None
    end: str | None = None
    sort_column: str = "period"
    sort_direction: str = "desc"
    offset: int = 0
    length: int = 100


@dataclass(frozen=True)
class EiaResult:
    route: str
    total: int
    date_format: str | None
    frequency: str | None
    records: tuple[Mapping[str, Any], ...]


class EiaProvider(SignalProvider):
    provider_id = "eia"
    display_name = "U.S. Energy Information Administration"
    capabilities = (
        "energy_inventories",
        "oil_and_gas",
        "production",
        "electricity_flows",
    )

    def __init__(
        self,
        api_key: str | None = None,
        http_client: EiaHttpClient | None = None,
        config_path: str | None = None,
    ):
        resolved_api_key = resolve_credential(
            "eia_api_key", api_key, config_path=config_path
        )
        if http_client is None and not resolved_api_key:
            raise ValueError(missing_credential_message("eia_api_key"))
        self.api_key = resolved_api_key or ""
        self.http_client = http_client or UrllibJsonClient()

    def get_data(self, query: EiaQuery) -> EiaResult:
        route = query.route.strip().strip("/")
        if not route or any(part in {".", ".."} for part in route.split("/")):
            raise ValueError("route must be a non-empty EIA v2 route")
        if not query.data_fields or any(not item.strip() for item in query.data_fields):
            raise ValueError("data_fields must contain at least one field")
        if not 1 <= query.length <= 5_000:
            raise ValueError("length must be between 1 and 5000")
        if query.offset < 0:
            raise ValueError("offset cannot be negative")
        direction = query.sort_direction.lower()
        if direction not in {"asc", "desc"}:
            raise ValueError("sort_direction must be 'asc' or 'desc'")

        params: dict[str, object] = {
            "api_key": self.api_key or None,
            "data[]": query.data_fields,
            "frequency": query.frequency,
            "start": query.start,
            "end": query.end,
            "sort[0][column]": query.sort_column,
            "sort[0][direction]": direction,
            "offset": query.offset,
            "length": query.length,
        }
        for name, raw_values in query.facets.items():
            if not name.strip():
                raise ValueError("facet names cannot be empty")
            values = (raw_values,) if isinstance(raw_values, str) else raw_values
            if not values:
                raise ValueError(f"facet {name!r} has no values")
            params[f"facets[{name}][]"] = values

        encoded_route = "/".join(quote(part, safe="-._") for part in route.split("/"))
        payload = self.http_client.get_json(
            f"{EIA_BASE_URL}/{encoded_route}/data/",
            params=params,
        )
        return self._parse(route, payload)

    def _parse(self, route: str, payload: Any) -> EiaResult:
        if not isinstance(payload, Mapping):
            raise ProviderParseError("EIA response must be a JSON object")
        if payload.get("error"):
            raise ProviderParseError(f"EIA error: {payload['error']}")
        response = payload.get("response")
        if not isinstance(response, Mapping):
            raise ProviderParseError("EIA response missing response object")
        raw_records = response.get("data")
        if not isinstance(raw_records, list):
            raise ProviderParseError("EIA response missing data list")
        records = tuple(dict(item) for item in raw_records if isinstance(item, Mapping))
        try:
            total = int(response.get("total", len(records)))
        except (TypeError, ValueError) as exc:
            raise ProviderParseError("EIA total is invalid") from exc
        return EiaResult(
            route=route,
            total=total,
            date_format=(
                str(response["dateFormat"]) if response.get("dateFormat") else None
            ),
            frequency=(
                str(response["frequency"]) if response.get("frequency") else None
            ),
            records=records,
        )
