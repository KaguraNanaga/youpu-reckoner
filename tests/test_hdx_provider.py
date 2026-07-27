from __future__ import annotations

import unittest

from youpu_reckoner.providers.hdx import HdxDatasetQuery, HdxProvider


PAYLOAD = {
    "success": True,
    "result": {
        "count": 1,
        "results": [{
            "id": "dataset-id",
            "name": "example-displacement",
            "title": "Example displacement data",
            "organization": {"title": "Example organization"},
            "notes": "Structured observations",
            "license_title": "Creative Commons",
            "last_modified": "2026-07-25T12:00:00",
            "archived": False,
            "private": False,
            "isopen": True,
            "groups": [{"title": "Ukraine"}],
            "tags": [{"display_name": "displacement"}],
            "resources": [{
                "id": "resource-id",
                "name": "CSV",
                "format": "CSV",
                "url": "https://example.test/data.csv",
                "download_url": "https://example.test/download.csv",
                "size": "1234",
                "last_modified": "2026-07-25T12:00:00",
            }],
        }],
    },
}


class FakeJsonClient:
    def __init__(self, payload=PAYLOAD):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class HdxProviderTests(unittest.TestCase):
    def test_searches_public_catalog_and_parses_resources(self):
        fake = FakeJsonClient()
        result = HdxProvider(http_client=fake).search_datasets(
            HdxDatasetQuery("Ukraine displacement", rows=5)
        )
        self.assertEqual(result.total_count, 1)
        self.assertEqual(result.datasets[0].organization, "Example organization")
        self.assertEqual(result.datasets[0].groups, ("Ukraine",))
        self.assertEqual(result.datasets[0].resources[0].size_bytes, 1234)
        assert fake.calls[0][1] is not None
        self.assertEqual(fake.calls[0][1]["rows"], 5)

    def test_rejects_empty_query_and_failed_result(self):
        with self.assertRaises(ValueError):
            HdxProvider(http_client=FakeJsonClient()).search_datasets(HdxDatasetQuery(""))
        with self.assertRaises(Exception):
            HdxProvider(http_client=FakeJsonClient({"success": False})).search_datasets(
                HdxDatasetQuery("x")
            )


if __name__ == "__main__":
    unittest.main()
