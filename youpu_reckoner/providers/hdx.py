"""Public HDX CKAN catalogue provider for humanitarian datasets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from youpu_reckoner.http import CurlTextClient, JsonHttpClient

from ._coerce import _coerce_int
from .base import ProviderParseError, SignalProvider

HDX_PACKAGE_SEARCH_URL = "https://data.humdata.org/api/3/action/package_search"


class HdxHttpClient(JsonHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class HdxDatasetQuery:
    query: str
    rows: int = 20
    start: int = 0
    sort: str = "score desc, last_modified desc"


@dataclass(frozen=True)
class HdxResource:
    resource_id: str
    name: str
    format: str | None
    url: str | None
    download_url: str | None
    size_bytes: int | None
    last_modified: str | None


@dataclass(frozen=True)
class HdxDataset:
    dataset_id: str
    name: str
    title: str
    organization: str | None
    notes: str | None
    license_title: str | None
    last_modified: str | None
    archived: bool
    private: bool
    is_open: bool
    groups: tuple[str, ...]
    tags: tuple[str, ...]
    resources: tuple[HdxResource, ...]


@dataclass(frozen=True)
class HdxDatasetResult:
    total_count: int
    datasets: tuple[HdxDataset, ...]


class HdxProvider(SignalProvider):
    """Search public humanitarian dataset metadata without credentials."""

    provider_id = "hdx"
    display_name = "Humanitarian Data Exchange"
    capabilities = (
        "humanitarian_dataset_catalog",
        "public_dataset_discovery",
        "humanitarian_context",
    )

    def __init__(self, http_client: HdxHttpClient | None = None):
        self.http_client = http_client or CurlTextClient(
            headers={"Accept": "application/json"}
        )

    def search_datasets(self, query: HdxDatasetQuery) -> HdxDatasetResult:
        if not query.query.strip():
            raise ValueError("HDX query cannot be empty")
        if not 1 <= query.rows <= 1_000 or query.start < 0:
            raise ValueError("rows must be between 1 and 1000 and start cannot be negative")
        payload = self.http_client.get_json(
            HDX_PACKAGE_SEARCH_URL,
            params={
                "q": query.query,
                "rows": query.rows,
                "start": query.start,
                "sort": query.sort,
            },
        )
        return self._parse(payload)

    def _parse(self, payload: Any) -> HdxDatasetResult:
        if not isinstance(payload, Mapping) or payload.get("success") is not True:
            raise ProviderParseError("HDX response is not a successful CKAN result")
        result = payload.get("result")
        if not isinstance(result, Mapping) or not isinstance(result.get("results"), list):
            raise ProviderParseError("HDX response missing result list")
        datasets = tuple(
            self._parse_dataset(item)
            for item in result["results"]
            if isinstance(item, Mapping)
        )
        return HdxDatasetResult(
            total_count=_coerce_int(result.get("count")) or len(datasets),
            datasets=datasets,
        )

    def _parse_dataset(self, item: Mapping[str, object]) -> HdxDataset:
        organization = item.get("organization")
        organization_name = None
        if isinstance(organization, Mapping):
            organization_name = str(
                organization.get("title") or organization.get("name") or ""
            ) or None
        raw_resources = item.get("resources")
        resources = tuple(
            HdxResource(
                resource_id=str(resource.get("id", "")),
                name=str(resource.get("name", "")),
                format=(
                    str(resource["format"]) if resource.get("format") else None
                ),
                url=str(resource["url"]) if resource.get("url") else None,
                download_url=(
                    str(resource["download_url"])
                    if resource.get("download_url")
                    else None
                ),
                size_bytes=_coerce_int(resource.get("size")),
                last_modified=(
                    str(resource["last_modified"])
                    if resource.get("last_modified")
                    else None
                ),
            )
            for resource in raw_resources
            if isinstance(resource, Mapping)
        ) if isinstance(raw_resources, list) else ()
        return HdxDataset(
            dataset_id=str(item.get("id", "")),
            name=str(item.get("name", "")),
            title=str(item.get("title", "")),
            organization=organization_name,
            notes=str(item["notes"]) if item.get("notes") else None,
            license_title=(
                str(item["license_title"]) if item.get("license_title") else None
            ),
            last_modified=(
                str(item["last_modified"]) if item.get("last_modified") else None
            ),
            archived=item.get("archived") is True,
            private=item.get("private") is True,
            is_open=item.get("isopen") is True,
            groups=self._names(item.get("groups")),
            tags=self._names(item.get("tags")),
            resources=resources,
        )

    @staticmethod
    def _names(value: object) -> tuple[str, ...]:
        if not isinstance(value, list):
            return ()
        return tuple(
            str(item.get("display_name") or item.get("title") or item.get("name"))
            for item in value
            if isinstance(item, Mapping)
            and (item.get("display_name") or item.get("title") or item.get("name"))
        )
