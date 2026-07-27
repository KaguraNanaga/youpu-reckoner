"""UN Comtrade public preview provider for bounded merchandise-trade queries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol
from urllib.parse import quote

from youpu_reckoner.http import JsonHttpClient, UrllibJsonClient

from ._coerce import _coerce_float, _coerce_int
from .base import ProviderParseError, SignalProvider

UN_COMTRADE_PREVIEW_URL = "https://comtradeapi.un.org/public/v1/preview"


class UnComtradeHttpClient(JsonHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class UnComtradeQuery:
    reporter_code: int
    period: str
    flow_code: str
    commodity_code: str = "TOTAL"
    partner_code: int = 0
    partner2_code: int = 0
    type_code: str = "C"
    frequency_code: str = "A"
    classification_code: str = "HS"
    customs_code: str = "C00"
    mode_of_transport_code: int = 0
    max_records: int = 500


@dataclass(frozen=True)
class UnComtradeRecord:
    period: str
    reporter_code: int | None
    reporter_description: str | None
    flow_code: str
    flow_description: str | None
    partner_code: int | None
    partner_description: str | None
    commodity_code: str
    commodity_description: str | None
    primary_value: float | None
    net_weight: float | None
    is_reported: bool | None
    is_aggregate: bool | None


@dataclass(frozen=True)
class UnComtradeResult:
    count: int
    elapsed_time: str | None
    records: tuple[UnComtradeRecord, ...]


def _coerce_optional_bool(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str) and value.lower() in {"true", "false"}:
        return value.lower() == "true"
    return None


class UnComtradeProvider(SignalProvider):
    provider_id = "un_comtrade"
    display_name = "UN Comtrade"
    capabilities = ("bilateral_trade", "trade_dependency", "supply_chain_concentration")

    def __init__(self, http_client: UnComtradeHttpClient | None = None):
        self.http_client = http_client or UrllibJsonClient()

    def get_preview(self, query: UnComtradeQuery) -> UnComtradeResult:
        if query.reporter_code < 0 or query.partner_code < 0 or query.partner2_code < 0:
            raise ValueError("country codes cannot be negative")
        if not query.period.strip() or not query.flow_code.strip():
            raise ValueError("period and flow_code cannot be empty")
        if not 1 <= query.max_records <= 500:
            raise ValueError("preview max_records must be between 1 and 500")
        path = "/".join(
            quote(item.strip(), safe="-._")
            for item in (
                query.type_code,
                query.frequency_code,
                query.classification_code,
            )
        )
        payload = self.http_client.get_json(
            f"{UN_COMTRADE_PREVIEW_URL}/{path}",
            params={
                "reporterCode": query.reporter_code,
                "period": query.period,
                "flowCode": query.flow_code,
                "partnerCode": query.partner_code,
                "partner2Code": query.partner2_code,
                "cmdCode": query.commodity_code,
                "customsCode": query.customs_code,
                "motCode": query.mode_of_transport_code,
                "maxRecords": query.max_records,
            },
        )
        return self._parse(payload)

    def _parse(self, payload: Any) -> UnComtradeResult:
        if not isinstance(payload, Mapping):
            raise ProviderParseError("UN Comtrade response must be a JSON object")
        if payload.get("error"):
            raise ProviderParseError(f"UN Comtrade error: {payload['error']}")
        raw_data = payload.get("data")
        if not isinstance(raw_data, list):
            raise ProviderParseError("UN Comtrade response missing data list")
        records = tuple(
            UnComtradeRecord(
                period=str(item.get("period", "")),
                reporter_code=_coerce_int(item.get("reporterCode")),
                reporter_description=(
                    str(item["reporterDesc"]) if item.get("reporterDesc") else None
                ),
                flow_code=str(item.get("flowCode", "")),
                flow_description=(
                    str(item["flowDesc"]) if item.get("flowDesc") else None
                ),
                partner_code=_coerce_int(item.get("partnerCode")),
                partner_description=(
                    str(item["partnerDesc"]) if item.get("partnerDesc") else None
                ),
                commodity_code=str(item.get("cmdCode", "")),
                commodity_description=(
                    str(item["cmdDesc"]) if item.get("cmdDesc") else None
                ),
                primary_value=_coerce_float(item.get("primaryValue")),
                net_weight=_coerce_float(item.get("netWgt")),
                is_reported=_coerce_optional_bool(item.get("isReported")),
                is_aggregate=_coerce_optional_bool(item.get("isAggregate")),
            )
            for item in raw_data
            if isinstance(item, Mapping)
        )
        try:
            count = int(payload.get("count", len(records)))
        except (TypeError, ValueError) as exc:
            raise ProviderParseError("UN Comtrade count is invalid") from exc
        return UnComtradeResult(
            count=count,
            elapsed_time=(
                str(payload["elapsedTime"]) if payload.get("elapsedTime") else None
            ),
            records=records,
        )
