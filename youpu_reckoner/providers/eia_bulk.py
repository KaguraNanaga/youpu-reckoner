"""No-key access to EIA's versioned bulk-download facility."""

from __future__ import annotations

import json
import hashlib
import tempfile
from dataclasses import dataclass
from io import BytesIO, TextIOWrapper
from pathlib import Path
from typing import Any, Mapping, Protocol
from zipfile import BadZipFile, ZipFile

from youpu_reckoner.http import BinaryHttpClient, CurlTextClient, JsonHttpClient

from ._coerce import _coerce_float
from .base import ProviderParseError, SignalProvider

EIA_BULK_MANIFEST_URL = "https://api.eia.gov/bulk/manifest.txt"


class EiaBulkManifestClient(JsonHttpClient, Protocol):
    pass


class EiaBulkDownloadClient(BinaryHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class EiaBulkDataset:
    dataset_id: str
    name: str
    last_updated: str | None
    access_url: str


@dataclass(frozen=True)
class EiaBulkSeriesQuery:
    dataset_id: str
    series_id: str


@dataclass(frozen=True)
class EiaBulkPoint:
    period: str
    value: float | None


@dataclass(frozen=True)
class EiaBulkSeriesResult:
    dataset_id: str
    series_id: str
    name: str
    units: str | None
    frequency: str | None
    updated_at: str | None
    source: str | None
    points: tuple[EiaBulkPoint, ...]


class EiaBulkProvider(SignalProvider):
    """Retrieve named EIA bulk series without requiring an API key."""

    provider_id = "eia_bulk"
    display_name = "U.S. EIA Bulk Downloads"
    capabilities = (
        "energy_inventories",
        "oil_and_gas",
        "production",
        "electricity_flows",
        "no_key_energy_data",
    )

    def __init__(
        self,
        *,
        manifest_client: EiaBulkManifestClient | None = None,
        download_client: EiaBulkDownloadClient | None = None,
        max_download_bytes: int = 100_000_000,
        allow_large_downloads: bool = False,
        cache_dir: str | Path | None = None,
    ):
        if max_download_bytes <= 0:
            raise ValueError("max_download_bytes must be positive")
        default_client = CurlTextClient()
        self.manifest_client = manifest_client or default_client
        self.download_client = download_client or default_client
        self.max_download_bytes = max_download_bytes
        self.allow_large_downloads = allow_large_downloads
        self.cache_dir = Path(cache_dir).expanduser() if cache_dir is not None else None
        self._datasets: tuple[EiaBulkDataset, ...] | None = None
        self._archive_cache: dict[str, bytes | Path] = {}
        self._temporary_directory: tempfile.TemporaryDirectory[str] | None = None

    def list_datasets(self) -> tuple[EiaBulkDataset, ...]:
        if self._datasets is None:
            payload = self.manifest_client.get_json(EIA_BULK_MANIFEST_URL)
            self._datasets = self._parse_manifest(payload)
        return self._datasets

    def get_series(self, query: EiaBulkSeriesQuery) -> EiaBulkSeriesResult:
        dataset_id = query.dataset_id.strip().upper()
        series_id = query.series_id.strip()
        if not dataset_id or not series_id:
            raise ValueError("dataset_id and series_id cannot be empty")
        dataset = next(
            (
                item
                for item in self.list_datasets()
                if item.dataset_id.upper() == dataset_id
            ),
            None,
        )
        if dataset is None:
            raise ValueError(f"unknown EIA bulk dataset: {query.dataset_id}")
        archive = self._get_archive(dataset)
        return self._find_series(dataset.dataset_id, series_id, archive)

    def _get_archive(self, dataset: EiaBulkDataset) -> bytes | Path:
        cached = self._archive_cache.get(dataset.dataset_id)
        if cached is not None:
            return cached

        content_length_fn = getattr(self.download_client, "get_content_length", None)
        content_length = (
            content_length_fn(dataset.access_url)
            if callable(content_length_fn)
            else None
        )
        if (
            content_length is not None
            and content_length > self.max_download_bytes
            and not self.allow_large_downloads
        ):
            raise ValueError(self._large_download_message(dataset, content_length))

        streaming_fn = getattr(self.download_client, "download_to_file", None)
        if callable(streaming_fn):
            archive_path = self._archive_path(dataset)
            if not archive_path.exists():
                streaming_fn(
                    dataset.access_url,
                    archive_path,
                    max_bytes=(
                        None if self.allow_large_downloads else self.max_download_bytes
                    ),
                )
            self._archive_cache[dataset.dataset_id] = archive_path
            return archive_path

        payload = self.download_client.get_bytes(dataset.access_url)
        if len(payload) > self.max_download_bytes and not self.allow_large_downloads:
            raise ValueError(self._large_download_message(dataset, len(payload)))
        self._archive_cache[dataset.dataset_id] = payload
        return payload

    def _archive_path(self, dataset: EiaBulkDataset) -> Path:
        if self.cache_dir is None:
            if self._temporary_directory is None:
                self._temporary_directory = tempfile.TemporaryDirectory(
                    prefix="youpu-reckoner-eia-"
                )
            root = Path(self._temporary_directory.name)
        else:
            root = self.cache_dir
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
        safe_id = "".join(
            character if character.isalnum() else "_"
            for character in dataset.dataset_id
        ).strip("_") or "dataset"
        version_key = f"{dataset.last_updated or ''}|{dataset.access_url}"
        version_hash = hashlib.sha256(version_key.encode("utf-8")).hexdigest()[:12]
        return root / f"{safe_id}-{version_hash}.zip"

    def _large_download_message(
        self,
        dataset: EiaBulkDataset,
        size: int,
    ) -> str:
        return (
            f"EIA bulk dataset {dataset.dataset_id!r} is {size:,} bytes, above the "
            f"{self.max_download_bytes:,}-byte safety limit. Prefer a matching FRED "
            "series or keyed EIA v2 query; otherwise construct EiaBulkProvider with "
            "allow_large_downloads=True and optionally set cache_dir."
        )

    def _parse_manifest(self, payload: Any) -> tuple[EiaBulkDataset, ...]:
        if not isinstance(payload, Mapping):
            raise ProviderParseError("EIA bulk manifest must be a JSON object")
        raw_datasets = payload.get("dataset")
        if not isinstance(raw_datasets, Mapping):
            raise ProviderParseError("EIA bulk manifest missing dataset object")
        datasets: list[EiaBulkDataset] = []
        for key, raw in raw_datasets.items():
            if not isinstance(raw, Mapping) or not raw.get("accessURL"):
                continue
            datasets.append(
                EiaBulkDataset(
                    dataset_id=str(raw.get("identifier") or key),
                    name=str(raw.get("name") or raw.get("title") or key),
                    last_updated=(
                        str(raw["last_updated"])
                        if raw.get("last_updated")
                        else None
                    ),
                    access_url=str(raw["accessURL"]),
                )
            )
        return tuple(sorted(datasets, key=lambda item: item.dataset_id))

    def _find_series(
        self,
        dataset_id: str,
        series_id: str,
        payload: bytes | Path,
    ) -> EiaBulkSeriesResult:
        try:
            source = BytesIO(payload) if isinstance(payload, bytes) else payload
            with ZipFile(source) as archive:
                text_names = [
                    name for name in archive.namelist() if name.lower().endswith(".txt")
                ]
                if len(text_names) != 1:
                    raise ProviderParseError(
                        "EIA bulk archive must contain exactly one text file"
                    )
                with archive.open(text_names[0]) as raw_stream:
                    with TextIOWrapper(raw_stream, encoding="utf-8") as text_stream:
                        for line in text_stream:
                            stripped = line.strip()
                            if not stripped:
                                continue
                            try:
                                item = json.loads(stripped)
                            except json.JSONDecodeError as exc:
                                raise ProviderParseError(
                                    "EIA bulk archive contains invalid JSON"
                                ) from exc
                            if not isinstance(item, Mapping):
                                continue
                            if str(item.get("series_id", "")) == series_id:
                                return self._parse_series(dataset_id, item)
        except BadZipFile as exc:
            raise ProviderParseError("EIA bulk download is not a valid ZIP archive") from exc
        raise ProviderParseError(
            f"EIA series {series_id!r} was not found in dataset {dataset_id!r}"
        )

    def _parse_series(
        self,
        dataset_id: str,
        item: Mapping[str, object],
    ) -> EiaBulkSeriesResult:
        raw_data = item.get("data")
        if not isinstance(raw_data, list):
            raise ProviderParseError("EIA bulk series missing data list")
        points: list[EiaBulkPoint] = []
        for raw_point in raw_data:
            if not isinstance(raw_point, (list, tuple)) or len(raw_point) < 2:
                continue
            points.append(
                EiaBulkPoint(
                    period=str(raw_point[0]),
                    value=_coerce_float(raw_point[1]),
                )
            )
        return EiaBulkSeriesResult(
            dataset_id=dataset_id,
            series_id=str(item.get("series_id", "")),
            name=str(item.get("name", "")),
            units=str(item["units"]) if item.get("units") else None,
            frequency=str(item["f"]) if item.get("f") else None,
            updated_at=str(item["updated"]) if item.get("updated") else None,
            source=str(item["source"]) if item.get("source") else None,
            points=tuple(points),
        )
