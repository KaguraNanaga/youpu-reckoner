from __future__ import annotations

import unittest

from youpu_reckoner.providers.uncomtrade import UnComtradeProvider, UnComtradeQuery


SAMPLE_PAYLOAD = {
    "elapsedTime": "0.19 secs",
    "count": 1,
    "data": [{
        "period": "2023",
        "reporterCode": 156,
        "reporterDesc": "China",
        "flowCode": "X",
        "flowDesc": "Export",
        "partnerCode": 0,
        "partnerDesc": "World",
        "cmdCode": "TOTAL",
        "cmdDesc": "All Commodities",
        "primaryValue": 3379747834884.0,
        "netWgt": 0.0,
        "isReported": False,
        "isAggregate": True,
    }],
    "error": "",
}


class FakeJsonClient:
    def __init__(self, payload=SAMPLE_PAYLOAD):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class UnComtradeProviderTests(unittest.TestCase):
    def test_parses_preview_trade_record(self):
        fake = FakeJsonClient()
        result = UnComtradeProvider(http_client=fake).get_preview(UnComtradeQuery(
            reporter_code=156,
            period="2023",
            flow_code="X",
        ))
        self.assertEqual(result.count, 1)
        record = result.records[0]
        self.assertEqual(record.reporter_description, "China")
        self.assertTrue(record.is_aggregate)
        self.assertFalse(record.is_reported)
        self.assertEqual(record.primary_value, 3379747834884.0)
        url, params = fake.calls[0]
        self.assertTrue(url.endswith("/C/A/HS"))
        assert params is not None
        self.assertEqual(params["reporterCode"], 156)

    def test_rejects_preview_over_500_records(self):
        with self.assertRaises(ValueError):
            UnComtradeProvider(http_client=FakeJsonClient()).get_preview(
                UnComtradeQuery(156, "2023", "X", max_records=501)
            )


if __name__ == "__main__":
    unittest.main()
