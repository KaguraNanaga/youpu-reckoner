from __future__ import annotations

import unittest
from unittest.mock import patch

from youpu_reckoner.providers.eia import EiaProvider, EiaQuery


SAMPLE_PAYLOAD = {
    "response": {
        "total": "2",
        "dateFormat": "YYYY-MM",
        "frequency": "monthly",
        "data": [
            {"period": "2026-06", "price": "18.2", "stateid": "CO"},
            {"period": "2026-05", "price": "17.9", "stateid": "CO"},
        ],
    },
    "apiVersion": "2.1.0",
}


class FakeJsonClient:
    def __init__(self, payload=SAMPLE_PAYLOAD):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class EiaProviderTests(unittest.TestCase):
    def test_key_required_for_live_client(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ValueError, "setup_credentials.py"):
                EiaProvider(config_path="/nonexistent/youpu-reckoner-test.json")

    def test_parses_bounded_data_query(self):
        fake = FakeJsonClient()
        result = EiaProvider(api_key="test-key", http_client=fake).get_data(EiaQuery(
            route="electricity/retail-sales",
            data_fields=("price", "revenue"),
            facets={"stateid": "CO", "sectorid": ("RES", "COM")},
            frequency="monthly",
            length=12,
        ))
        self.assertEqual(result.total, 2)
        self.assertEqual(result.frequency, "monthly")
        self.assertEqual(result.records[0]["period"], "2026-06")
        url, params = fake.calls[0]
        self.assertTrue(url.endswith("/electricity/retail-sales/data/"))
        assert params is not None
        self.assertEqual(params["data[]"], ("price", "revenue"))
        self.assertEqual(params["facets[sectorid][]"], ("RES", "COM"))
        self.assertEqual(params["length"], 12)

    def test_rejects_api_error(self):
        provider = EiaProvider(http_client=FakeJsonClient({"error": "bad route"}))
        with self.assertRaises(Exception):
            provider.get_data(EiaQuery("bad", ("value",)))


if __name__ == "__main__":
    unittest.main()
