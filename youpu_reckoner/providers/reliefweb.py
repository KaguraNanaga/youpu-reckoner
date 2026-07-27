"""ReliefWeb v2 provider for curated humanitarian reports and disaster context."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from youpu_reckoner.config import missing_credential_message, resolve_credential
from youpu_reckoner.http import JsonHttpClient, UrllibJsonClient

from ._coerce import _coerce_int
from .base import ProviderParseError, SignalProvider

RELIEFWEB_REPORTS_URL = "https://api.reliefweb.int/v2/reports"
DEFAULT_FIELDS = (
    "title",
    "url",
    "date.created",
    "date.original",
    "country.name",
    "source.name",
    "disaster.name",
)


class ReliefWebHttpClient(JsonHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class ReliefWebReportQuery:
    text: str | None = None
    limit: int = 20
    offset: int = 0
    preset: str = "latest"
    profile: str = "list"
    fields: tuple[str, ...] = DEFAULT_FIELDS


@dataclass(frozen=True)
class ReliefWebReport:
    report_id: str
    href: str | None
    score: float | None
    title: str
    url: str | None
    created_at: str | None
    original_at: str | None
    countries: tuple[str, ...]
    sources: tuple[str, ...]
    disasters: tuple[str, ...]
    fields: Mapping[str, Any]


@dataclass(frozen=True)
class ReliefWebReportResult:
    total_count: int | None
    count: int
    reports: tuple[ReliefWebReport, ...]


def _nested_date(fields: Mapping[str, Any], name: str) -> str | None:
    dates = fields.get("date")
    if isinstance(dates, Mapping) and dates.get(name):
        return str(dates[name])
    return None


def _names(fields: Mapping[str, Any], name: str) -> tuple[str, ...]:
    raw = fields.get(name)
    if isinstance(raw, Mapping):
        raw = [raw]
    if not isinstance(raw, list):
        return ()
    return tuple(
        str(item["name"])
        for item in raw
        if isinstance(item, Mapping) and item.get("name")
    )


class ReliefWebProvider(SignalProvider):
    provider_id = "reliefweb"
    display_name = "ReliefWeb"
    capabilities = ("humanitarian_reports", "disaster_context", "curated_sources")

    def __init__(
        self,
        app_name: str | None = None,
        http_client: ReliefWebHttpClient | None = None,
        config_path: str | None = None,
    ):
        resolved_app_name = resolve_credential(
            "reliefweb_app_name", app_name, config_path=config_path
        )
        if http_client is None and not resolved_app_name:
            raise ValueError(missing_credential_message("reliefweb_app_name"))
        self.app_name = resolved_app_name or ""
        self.http_client = http_client or UrllibJsonClient()

    def get_reports(
        self, query: ReliefWebReportQuery = ReliefWebReportQuery()
    ) -> ReliefWebReportResult:
        if not 1 <= query.limit <= 1_000:
            raise ValueError("limit must be between 1 and 1000")
        if query.offset < 0:
            raise ValueError("offset cannot be negative")
        if not query.fields:
            raise ValueError("fields cannot be empty")
        payload = self.http_client.get_json(
            RELIEFWEB_REPORTS_URL,
            params={
                "appname": self.app_name or None,
                "query[value]": query.text,
                "limit": query.limit,
                "offset": query.offset,
                "preset": query.preset,
                "profile": query.profile,
                "fields[include][]": query.fields,
            },
        )
        return self._parse(payload)

    def _parse(self, payload: Any) -> ReliefWebReportResult:
        if not isinstance(payload, Mapping):
            raise ProviderParseError("ReliefWeb response must be a JSON object")
        raw_data = payload.get("data")
        if not isinstance(raw_data, list):
            raise ProviderParseError("ReliefWeb response missing data list")
        reports: list[ReliefWebReport] = []
        for item in raw_data:
            if not isinstance(item, Mapping):
                continue
            raw_fields = item.get("fields")
            fields = dict(raw_fields) if isinstance(raw_fields, Mapping) else {}
            score = item.get("score")
            reports.append(
                ReliefWebReport(
                    report_id=str(item.get("id", "")),
                    href=str(item["href"]) if item.get("href") else None,
                    score=float(score) if isinstance(score, (int, float)) else None,
                    title=str(fields.get("title", "")),
                    url=str(fields["url"]) if fields.get("url") else None,
                    created_at=_nested_date(fields, "created"),
                    original_at=_nested_date(fields, "original"),
                    countries=_names(fields, "country"),
                    sources=_names(fields, "source"),
                    disasters=_names(fields, "disaster"),
                    fields=fields,
                )
            )
        return ReliefWebReportResult(
            total_count=_coerce_int(payload.get("totalCount")),
            count=_coerce_int(payload.get("count")) or len(reports),
            reports=tuple(reports),
        )
