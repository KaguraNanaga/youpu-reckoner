"""New York Fed Markets Data provider for reference rates and repo operations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from youpu_reckoner.http import JsonHttpClient, UrllibJsonClient

from ._coerce import _coerce_float, _coerce_int
from .base import ProviderParseError, SignalProvider

NEW_YORK_FED_BASE_URL = "https://markets.newyorkfed.org/api"
SECURED_RATES = {"tgcr", "bgcr", "sofr", "sofrai"}
UNSECURED_RATES = {"effr", "obfr"}


class NewYorkFedHttpClient(JsonHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class NewYorkFedRateQuery:
    rate_type: str = "sofr"
    count: int = 20
    start_date: str | None = None
    end_date: str | None = None
    data_type: str = "rate"


@dataclass(frozen=True)
class NewYorkFedRate:
    effective_date: str
    rate_type: str
    percent_rate: float | None
    volume_billions: float | None
    percentile_1: float | None
    percentile_25: float | None
    percentile_75: float | None
    percentile_99: float | None
    revision_indicator: str | None


@dataclass(frozen=True)
class NewYorkFedRateResult:
    rates: tuple[NewYorkFedRate, ...]


@dataclass(frozen=True)
class NewYorkFedRepoQuery:
    operation_type: str = "all"
    method: str = "all"
    count: int = 20


@dataclass(frozen=True)
class NewYorkFedRepoOperation:
    operation_id: str
    operation_date: str
    operation_type: str
    operation_method: str
    total_submitted: float | None
    total_accepted: float | None
    participating_counterparties: int | None
    accepted_counterparties: int | None
    last_updated: str | None
    details: tuple[Mapping[str, Any], ...]


@dataclass(frozen=True)
class NewYorkFedRepoResult:
    operations: tuple[NewYorkFedRepoOperation, ...]


class NewYorkFedProvider(SignalProvider):
    provider_id = "new_york_fed"
    display_name = "Federal Reserve Bank of New York Markets Data"
    capabilities = ("sofr", "reference_rates", "repo_operations", "funding_stress")

    def __init__(self, http_client: NewYorkFedHttpClient | None = None):
        self.http_client = http_client or UrllibJsonClient()

    def get_reference_rates(
        self, query: NewYorkFedRateQuery = NewYorkFedRateQuery()
    ) -> NewYorkFedRateResult:
        rate_type = query.rate_type.strip().lower()
        if rate_type in SECURED_RATES:
            market = "secured"
        elif rate_type in UNSECURED_RATES:
            market = "unsecured"
        else:
            raise ValueError("unsupported New York Fed rate_type")
        if query.count <= 0:
            raise ValueError("count must be positive")
        if query.data_type not in {"rate", "volume"}:
            raise ValueError("data_type must be 'rate' or 'volume'")
        if query.start_date or query.end_date:
            url = f"{NEW_YORK_FED_BASE_URL}/rates/{market}/{rate_type}/search.json"
            params: Mapping[str, object] | None = {
                "startDate": query.start_date,
                "endDate": query.end_date,
                "type": query.data_type,
            }
        else:
            url = (
                f"{NEW_YORK_FED_BASE_URL}/rates/{market}/{rate_type}/last/"
                f"{query.count}.json"
            )
            params = None
        return self._parse_rates(self.http_client.get_json(url, params=params))

    def get_repo_operations(
        self, query: NewYorkFedRepoQuery = NewYorkFedRepoQuery()
    ) -> NewYorkFedRepoResult:
        operation_type = query.operation_type.strip().lower()
        method = query.method.strip().lower()
        if operation_type not in {"all", "repo", "reverserepo"}:
            raise ValueError("unsupported repo operation_type")
        if method not in {"all", "fixed", "single", "multiple", "allotment"}:
            raise ValueError("unsupported repo method")
        if query.count <= 0:
            raise ValueError("count must be positive")
        payload = self.http_client.get_json(
            f"{NEW_YORK_FED_BASE_URL}/rp/{operation_type}/{method}/results/last/"
            f"{query.count}.json"
        )
        return self._parse_repo(payload)

    def _parse_rates(self, payload: Any) -> NewYorkFedRateResult:
        if not isinstance(payload, Mapping) or not isinstance(payload.get("refRates"), list):
            raise ProviderParseError("New York Fed response missing refRates list")
        rates = tuple(
            NewYorkFedRate(
                effective_date=str(item.get("effectiveDate", "")),
                rate_type=str(item.get("type", "")),
                percent_rate=_coerce_float(item.get("percentRate", item.get("percent"))),
                volume_billions=_coerce_float(item.get("volumeInBillions")),
                percentile_1=_coerce_float(item.get("percentPercentile1")),
                percentile_25=_coerce_float(item.get("percentPercentile25")),
                percentile_75=_coerce_float(item.get("percentPercentile75")),
                percentile_99=_coerce_float(item.get("percentPercentile99")),
                revision_indicator=(
                    str(item["revisionIndicator"])
                    if item.get("revisionIndicator") not in (None, "")
                    else None
                ),
            )
            for item in payload["refRates"]
            if isinstance(item, Mapping)
        )
        return NewYorkFedRateResult(rates=rates)

    def _parse_repo(self, payload: Any) -> NewYorkFedRepoResult:
        if not isinstance(payload, Mapping):
            raise ProviderParseError("New York Fed repo response must be an object")
        repo = payload.get("repo")
        if not isinstance(repo, Mapping) or not isinstance(repo.get("operations"), list):
            raise ProviderParseError("New York Fed response missing repo operations")
        operations: list[NewYorkFedRepoOperation] = []
        for item in repo["operations"]:
            if not isinstance(item, Mapping):
                continue
            raw_details = item.get("details", [])
            details = tuple(
                dict(detail)
                for detail in raw_details
                if isinstance(raw_details, list) and isinstance(detail, Mapping)
            )
            operations.append(
                NewYorkFedRepoOperation(
                    operation_id=str(item.get("operationId", "")),
                    operation_date=str(item.get("operationDate", "")),
                    operation_type=str(item.get("operationType", "")),
                    operation_method=str(item.get("operationMethod", "")),
                    total_submitted=_coerce_float(item.get("totalAmtSubmitted")),
                    total_accepted=_coerce_float(item.get("totalAmtAccepted")),
                    participating_counterparties=_coerce_int(
                        item.get("participatingCpty")
                    ),
                    accepted_counterparties=_coerce_int(item.get("acceptedCpty")),
                    last_updated=(
                        str(item["lastUpdated"]) if item.get("lastUpdated") else None
                    ),
                    details=details,
                )
            )
        return NewYorkFedRepoResult(operations=tuple(operations))
