"""GDELT DOC 2.0 provider for media context and coverage intensity."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from youpu_reckoner.http import JsonHttpClient, UrllibJsonClient

from ._coerce import _coerce_float
from .base import ProviderParseError, SignalProvider

GDELT_DOC_URL = "https://api.gdeltproject.org/api/v2/doc/doc"


class GdeltHttpClient(JsonHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class GdeltDocQuery:
    query: str
    max_records: int = 50
    start_datetime: str | None = None
    end_datetime: str | None = None
    timespan: str | None = None
    sort: str = "datedesc"


@dataclass(frozen=True)
class GdeltArticle:
    url: str
    title: str
    seen_date: str | None
    domain: str | None
    language: str | None
    source_country: str | None


@dataclass(frozen=True)
class GdeltArticleResult:
    articles: tuple[GdeltArticle, ...]


@dataclass(frozen=True)
class GdeltTimelinePoint:
    date: str
    value: float | None
    normalization: float | None


@dataclass(frozen=True)
class GdeltTimelineSeries:
    name: str
    points: tuple[GdeltTimelinePoint, ...]


@dataclass(frozen=True)
class GdeltTimelineResult:
    series: tuple[GdeltTimelineSeries, ...]


class GdeltProvider(SignalProvider):
    provider_id = "gdelt"
    display_name = "GDELT DOC 2.0"
    capabilities = ("media_context", "coverage_intensity", "news_discovery")

    def __init__(self, http_client: GdeltHttpClient | None = None):
        self.http_client = http_client or UrllibJsonClient()

    def get_articles(self, query: GdeltDocQuery) -> GdeltArticleResult:
        payload = self.http_client.get_json(
            GDELT_DOC_URL,
            params=self._params(query, mode="artlist"),
        )
        if not isinstance(payload, Mapping) or not isinstance(payload.get("articles"), list):
            raise ProviderParseError("GDELT response missing articles list")
        articles = tuple(
            GdeltArticle(
                url=str(item.get("url", "")),
                title=str(item.get("title", "")),
                seen_date=str(item["seendate"]) if item.get("seendate") else None,
                domain=str(item["domain"]) if item.get("domain") else None,
                language=str(item["language"]) if item.get("language") else None,
                source_country=(
                    str(item["sourcecountry"]) if item.get("sourcecountry") else None
                ),
            )
            for item in payload["articles"]
            if isinstance(item, Mapping)
        )
        return GdeltArticleResult(articles=articles)

    def get_timeline(self, query: GdeltDocQuery) -> GdeltTimelineResult:
        payload = self.http_client.get_json(
            GDELT_DOC_URL,
            params=self._params(query, mode="timelinevolraw"),
        )
        if not isinstance(payload, Mapping) or not isinstance(payload.get("timeline"), list):
            raise ProviderParseError("GDELT response missing timeline list")
        series: list[GdeltTimelineSeries] = []
        for item in payload["timeline"]:
            if not isinstance(item, Mapping) or not isinstance(item.get("data"), list):
                continue
            points = tuple(
                GdeltTimelinePoint(
                    date=str(point.get("date", "")),
                    value=_coerce_float(point.get("value")),
                    normalization=_coerce_float(point.get("norm")),
                )
                for point in item["data"]
                if isinstance(point, Mapping)
            )
            series.append(
                GdeltTimelineSeries(
                    name=str(item.get("series", "")),
                    points=points,
                )
            )
        return GdeltTimelineResult(series=tuple(series))

    def _params(self, query: GdeltDocQuery, *, mode: str) -> Mapping[str, object]:
        if not query.query.strip():
            raise ValueError("GDELT query cannot be empty")
        if not 1 <= query.max_records <= 250:
            raise ValueError("max_records must be between 1 and 250")
        if query.timespan and (query.start_datetime or query.end_datetime):
            raise ValueError("timespan cannot be combined with explicit datetimes")
        for value in (query.start_datetime, query.end_datetime):
            if value is not None and (len(value) != 14 or not value.isdigit()):
                raise ValueError("GDELT datetimes must use YYYYMMDDHHMMSS")
        return {
            "query": query.query,
            "mode": mode,
            "format": "json",
            "maxrecords": query.max_records,
            "startdatetime": query.start_datetime,
            "enddatetime": query.end_datetime,
            "timespan": query.timespan,
            "sort": query.sort,
        }
