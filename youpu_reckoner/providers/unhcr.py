"""UNHCR Refugee Data Finder population provider with no credentials."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from youpu_reckoner.http import JsonHttpClient, UrllibJsonClient

from ._coerce import _coerce_int
from .base import ProviderParseError, SignalProvider

UNHCR_POPULATION_URL = "https://api.unhcr.org/population/v1/population/"


class UnhcrHttpClient(JsonHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class UnhcrPopulationQuery:
    year_from: int | None = None
    year_to: int | None = None
    origin: str | None = None
    asylum: str | None = None
    page: int = 1
    limit: int = 20


@dataclass(frozen=True)
class UnhcrPopulationRecord:
    year: int
    origin_code: str | None
    origin_name: str | None
    asylum_code: str | None
    asylum_name: str | None
    refugees: int | None
    asylum_seekers: int | None
    returned_refugees: int | None
    internally_displaced: int | None
    returned_internally_displaced: int | None
    stateless: int | None
    other_people_of_concern: int | None
    other_people_in_need: int | None
    host_community: int | None


@dataclass(frozen=True)
class UnhcrPopulationResult:
    page: int
    max_pages: int
    total_count: int | None
    records: tuple[UnhcrPopulationRecord, ...]


class UnhcrProvider(SignalProvider):
    """Retrieve structured displacement observations without an API key."""

    provider_id = "unhcr"
    display_name = "UNHCR Refugee Data Finder"
    capabilities = (
        "forced_displacement",
        "refugee_population",
        "humanitarian_severity_context",
    )

    def __init__(self, http_client: UnhcrHttpClient | None = None):
        self.http_client = http_client or UrllibJsonClient()

    def get_population(
        self,
        query: UnhcrPopulationQuery = UnhcrPopulationQuery(),
    ) -> UnhcrPopulationResult:
        if query.page <= 0 or not 1 <= query.limit <= 1_000:
            raise ValueError("page must be positive and limit must be between 1 and 1000")
        if query.year_from is not None and query.year_to is not None:
            if query.year_from > query.year_to:
                raise ValueError("year_from cannot exceed year_to")
        payload = self.http_client.get_json(
            UNHCR_POPULATION_URL,
            params={
                "yearFrom": query.year_from,
                "yearTo": query.year_to,
                "coo": query.origin,
                "coa": query.asylum,
                "page": query.page,
                "limit": query.limit,
            },
        )
        return self._parse(payload)

    def _parse(self, payload: Any) -> UnhcrPopulationResult:
        if not isinstance(payload, Mapping):
            raise ProviderParseError("UNHCR response must be a JSON object")
        raw_items = payload.get("items")
        if not isinstance(raw_items, list):
            raise ProviderParseError("UNHCR response missing items list")
        records: list[UnhcrPopulationRecord] = []
        for item in raw_items:
            if not isinstance(item, Mapping):
                continue
            year = _coerce_int(item.get("year"))
            if year is None:
                continue
            records.append(
                UnhcrPopulationRecord(
                    year=year,
                    origin_code=self._optional_code(item.get("coo")),
                    origin_name=self._optional_code(item.get("coo_name")),
                    asylum_code=self._optional_code(item.get("coa")),
                    asylum_name=self._optional_code(item.get("coa_name")),
                    refugees=_coerce_int(item.get("refugees")),
                    asylum_seekers=_coerce_int(item.get("asylum_seekers")),
                    returned_refugees=_coerce_int(item.get("returned_refugees")),
                    internally_displaced=_coerce_int(item.get("idps")),
                    returned_internally_displaced=_coerce_int(
                        item.get("returned_idps")
                    ),
                    stateless=_coerce_int(item.get("stateless")),
                    other_people_of_concern=_coerce_int(item.get("ooc")),
                    other_people_in_need=_coerce_int(item.get("oip")),
                    host_community=_coerce_int(item.get("hst")),
                )
            )
        return UnhcrPopulationResult(
            page=_coerce_int(payload.get("page")) or 1,
            max_pages=_coerce_int(payload.get("maxPages")) or 1,
            total_count=_coerce_int(payload.get("total")),
            records=tuple(records),
        )

    @staticmethod
    def _optional_code(value: object) -> str | None:
        if value is None or str(value).strip() in {"", "-"}:
            return None
        return str(value)
