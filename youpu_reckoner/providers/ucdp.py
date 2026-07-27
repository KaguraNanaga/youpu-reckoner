"""UCDP organized-violence country-year provider.

The default path reads UCDP's public, versioned CSV download. A token is optional and
only switches the provider to the filtered JSON API.
"""

from __future__ import annotations

import csv
from io import BytesIO, TextIOWrapper
from math import ceil
from zipfile import BadZipFile, ZipFile
from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from youpu_reckoner.config import missing_credential_message, resolve_credential
from youpu_reckoner.http import BinaryHttpClient, JsonHttpClient, UrllibJsonClient

from ._coerce import _coerce_int
from .base import ProviderParseError, SignalProvider

UCDP_BASE_URL = "https://ucdpapi.pcr.uu.se/api"
UCDP_DOWNLOAD_URL = (
    "https://ucdp.uu.se/downloads/organizedviolencecy/"
    "organizedviolencecy-{version_slug}-csv.zip"
)


class UcdpHttpClient(JsonHttpClient, Protocol):
    pass


class UcdpDownloadClient(BinaryHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class UcdpCountryYearQuery:
    countries: tuple[str, ...] = ()
    years: tuple[int, ...] = ()
    version: str = "26.1"
    page: int = 1
    page_size: int = 1_000


@dataclass(frozen=True)
class UcdpCountryYear:
    country: str
    country_id: int | None
    year: int
    state_based: bool
    intrastate: bool
    interstate: bool
    non_state: bool
    one_sided: bool


@dataclass(frozen=True)
class UcdpCountryYearResult:
    version: str
    total_count: int
    total_pages: int
    page: int
    records: tuple[UcdpCountryYear, ...]
    access_mode: str = "api"


class UcdpProvider(SignalProvider):
    """Retrieve versioned conflict-history records for reference-class analysis."""

    provider_id = "ucdp"
    display_name = "Uppsala Conflict Data Program"
    capabilities = ("conflict_history", "organized_violence_base_rates")

    def __init__(
        self,
        *,
        access_token: str | None = None,
        http_client: UcdpHttpClient | None = None,
        download_client: UcdpDownloadClient | None = None,
        config_path: str | None = None,
    ):
        self.http_client: UcdpHttpClient | None = None
        self.download_client: UcdpDownloadClient | None = None
        self._archive_cache: dict[str, bytes] = {}
        if http_client is not None:
            self.http_client = http_client
            return
        resolved_access_token = resolve_credential(
            "ucdp_access_token", access_token, config_path=config_path
        )
        if resolved_access_token:
            self.http_client = UrllibJsonClient(
                headers={
                    "Accept": "application/json",
                    "User-Agent": "youpu-reckoner/0.1",
                    "x-ucdp-access-token": resolved_access_token,
                }
            )
            return
        self.download_client = download_client or UrllibJsonClient()

    def get_country_years(
        self,
        query: UcdpCountryYearQuery | None = None,
    ) -> UcdpCountryYearResult:
        query = query or UcdpCountryYearQuery()
        if query.page <= 0 or query.page_size <= 0:
            raise ValueError("page and page_size must be positive")
        if self.http_client is None:
            return self._get_public_download(query)
        payload = self.http_client.get_json(
            f"{UCDP_BASE_URL}/organizedviolencecy/{query.version}",
            params={
                "Country": ",".join(query.countries) if query.countries else None,
                "Year": ",".join(str(year) for year in query.years)
                if query.years
                else None,
                "page": query.page,
                "pagesize": query.page_size,
            },
        )
        return self._parse_api(query, payload)

    def _parse_api(
        self,
        query: UcdpCountryYearQuery,
        payload: Any,
    ) -> UcdpCountryYearResult:
        if not isinstance(payload, Mapping):
            raise ProviderParseError("UCDP response must be a JSON object")
        raw_records = payload.get("Result")
        if not isinstance(raw_records, list):
            raise ProviderParseError("UCDP response missing Result list")
        records: list[UcdpCountryYear] = []
        for item in raw_records:
            if not isinstance(item, Mapping):
                continue
            record = self._parse_record(item)
            if record is not None:
                records.append(record)
        return UcdpCountryYearResult(
            version=query.version,
            total_count=int(payload.get("TotalCount", len(records))),
            total_pages=int(payload.get("TotalPages", 1)),
            page=query.page,
            records=tuple(records),
            access_mode="api",
        )

    def _get_public_download(
        self,
        query: UcdpCountryYearQuery,
    ) -> UcdpCountryYearResult:
        version_slug = self._version_slug(query.version)
        archive_url = UCDP_DOWNLOAD_URL.format(version_slug=version_slug)
        archive = self._archive_cache.get(query.version)
        if archive is None:
            if self.download_client is None:
                raise ValueError(missing_credential_message("ucdp_access_token"))
            archive = self.download_client.get_bytes(archive_url)
            self._archive_cache[query.version] = archive
        records = self._parse_download_archive(archive)
        country_filter = {country.casefold() for country in query.countries}
        year_filter = set(query.years)
        filtered = tuple(
            record
            for record in records
            if (not country_filter or record.country.casefold() in country_filter)
            and (not year_filter or record.year in year_filter)
        )
        total_count = len(filtered)
        start = (query.page - 1) * query.page_size
        end = start + query.page_size
        return UcdpCountryYearResult(
            version=query.version,
            total_count=total_count,
            total_pages=ceil(total_count / query.page_size) if total_count else 0,
            page=query.page,
            records=filtered[start:end],
            access_mode="public_download",
        )

    def _parse_download_archive(self, payload: bytes) -> tuple[UcdpCountryYear, ...]:
        try:
            with ZipFile(BytesIO(payload)) as archive:
                csv_names = [
                    name for name in archive.namelist() if name.lower().endswith(".csv")
                ]
                if len(csv_names) != 1:
                    raise ProviderParseError(
                        "UCDP download must contain exactly one CSV file"
                    )
                with archive.open(csv_names[0]) as raw_stream:
                    with TextIOWrapper(
                        raw_stream, encoding="utf-8-sig", newline=""
                    ) as text_stream:
                        reader = csv.DictReader(text_stream)
                        if not reader.fieldnames:
                            raise ProviderParseError("UCDP CSV has no headers")
                        records = []
                        for item in reader:
                            record = self._parse_record(item)
                            if record is not None:
                                records.append(record)
                        return tuple(records)
        except BadZipFile as exc:
            raise ProviderParseError("UCDP download is not a valid ZIP archive") from exc

    @staticmethod
    def _version_slug(version: str) -> str:
        parts = version.strip().split(".")
        if len(parts) != 2 or any(not part.isdigit() for part in parts):
            raise ValueError("UCDP version must use major.minor format, for example 26.1")
        return "".join(parts)

    @classmethod
    def _parse_record(cls, item: Mapping[str, object]) -> UcdpCountryYear | None:
        try:
            year = int(item.get("year"))
        except (TypeError, ValueError):
            return None
        try:
            country_id = int(item.get("country_id"))
        except (TypeError, ValueError):
            country_id = None
        return UcdpCountryYear(
            country=str(item.get("country", "")),
            country_id=country_id,
            year=year,
            state_based=cls._flag(item.get("sb_exist")),
            intrastate=cls._flag(item.get("sb_intrastate_exist")),
            interstate=cls._flag(item.get("sb_interstate_exist")),
            non_state=cls._flag(item.get("ns_exist")),
            one_sided=cls._flag(item.get("os_exist")),
        )

    @staticmethod
    def _flag(value: object) -> bool:
        return value is True or _coerce_int(value) == 1
