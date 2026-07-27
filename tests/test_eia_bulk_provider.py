from __future__ import annotations

import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from youpu_reckoner.providers.eia_bulk import EiaBulkProvider, EiaBulkSeriesQuery


MANIFEST = {
    "dataset": {
        "PET": {
            "identifier": "PET",
            "name": "Petroleum",
            "last_updated": "2026-07-25",
            "accessURL": "https://example.test/PET.zip",
        }
    }
}


class FakeJsonClient:
    def __init__(self, payload=MANIFEST):
        self.payload = payload
        self.calls: list[str] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append(url)
        return self.payload


class FakeBinaryClient:
    def __init__(self, payload: bytes):
        self.payload = payload
        self.calls: list[str] = []

    def get_bytes(self, url: str, *, params=None) -> bytes:
        self.calls.append(url)
        return self.payload


class FakeStreamingClient(FakeBinaryClient):
    def __init__(self, payload: bytes, reported_size: int | None = None):
        super().__init__(payload)
        self.reported_size = len(payload) if reported_size is None else reported_size
        self.stream_calls: list[tuple[str, Path, int | None]] = []

    def get_content_length(self, url: str) -> int | None:
        return self.reported_size

    def download_to_file(self, url: str, path: str | Path, *, max_bytes=None) -> int:
        output = Path(path)
        self.stream_calls.append((url, output, max_bytes))
        if max_bytes is not None and len(self.payload) > max_bytes:
            raise RuntimeError("size limit")
        output.write_bytes(self.payload)
        return len(self.payload)


def make_archive() -> bytes:
    stream = BytesIO()
    item = {
        "series_id": "PET.TEST.M",
        "name": "Test petroleum series",
        "units": "Thousand Barrels",
        "f": "M",
        "updated": "2026-07-25T00:00:00",
        "source": "EIA",
        "data": [["202606", 12.5], ["202605", "11.0"], ["202604", "NA"]],
    }
    with ZipFile(stream, "w") as archive:
        archive.writestr("PET.txt", json.dumps(item) + "\n")
    return stream.getvalue()


class EiaBulkProviderTests(unittest.TestCase):
    def test_lists_manifest_and_reads_named_series_without_key(self):
        manifest = FakeJsonClient()
        download = FakeBinaryClient(make_archive())
        provider = EiaBulkProvider(
            manifest_client=manifest,
            download_client=download,
        )
        result = provider.get_series(EiaBulkSeriesQuery("pet", "PET.TEST.M"))
        self.assertEqual(result.dataset_id, "PET")
        self.assertEqual(result.units, "Thousand Barrels")
        self.assertEqual(result.points[0].value, 12.5)
        self.assertIsNone(result.points[2].value)
        self.assertEqual(download.calls, ["https://example.test/PET.zip"])

    def test_unknown_dataset_and_series_are_explicit(self):
        provider = EiaBulkProvider(
            manifest_client=FakeJsonClient(),
            download_client=FakeBinaryClient(make_archive()),
        )
        with self.assertRaisesRegex(ValueError, "unknown EIA bulk dataset"):
            provider.get_series(EiaBulkSeriesQuery("NG", "X"))
        with self.assertRaisesRegex(Exception, "was not found"):
            provider.get_series(EiaBulkSeriesQuery("PET", "X"))

    def test_rejects_large_archive_before_download(self):
        client = FakeStreamingClient(make_archive(), reported_size=101)
        provider = EiaBulkProvider(
            manifest_client=FakeJsonClient(),
            download_client=client,
            max_download_bytes=100,
        )
        with self.assertRaisesRegex(ValueError, "safety limit"):
            provider.get_series(EiaBulkSeriesQuery("PET", "PET.TEST.M"))
        self.assertEqual(client.stream_calls, [])

    def test_streams_to_persistent_cache_and_reuses_it(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            first = FakeStreamingClient(make_archive())
            provider = EiaBulkProvider(
                manifest_client=FakeJsonClient(),
                download_client=first,
                cache_dir=temporary_directory,
            )
            provider.get_series(EiaBulkSeriesQuery("PET", "PET.TEST.M"))
            self.assertEqual(len(first.stream_calls), 1)
            self.assertEqual(len(tuple(Path(temporary_directory).glob("*.zip"))), 1)

            second = FakeStreamingClient(make_archive())
            cached_provider = EiaBulkProvider(
                manifest_client=FakeJsonClient(),
                download_client=second,
                cache_dir=temporary_directory,
            )
            cached_provider.get_series(EiaBulkSeriesQuery("PET", "PET.TEST.M"))
            self.assertEqual(second.stream_calls, [])


if __name__ == "__main__":
    unittest.main()
