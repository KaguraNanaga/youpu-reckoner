from __future__ import annotations

import unittest
from unittest.mock import patch

from youpu_reckoner.providers.reliefweb import ReliefWebProvider, ReliefWebReportQuery


SAMPLE_PAYLOAD = {
    "totalCount": 10,
    "count": 1,
    "data": [{
        "id": "123",
        "href": "https://api.reliefweb.int/v2/reports/123",
        "score": 2.5,
        "fields": {
            "title": "Situation report",
            "url": "https://reliefweb.int/report/example",
            "date": {
                "created": "2026-07-24T12:00:00+00:00",
                "original": "2026-07-23T00:00:00+00:00",
            },
            "country": [{"name": "Exampleland"}],
            "source": [{"name": "Example Agency"}],
            "disaster": [{"name": "Example Emergency"}],
        },
    }],
}


class FakeJsonClient:
    def __init__(self, payload=SAMPLE_PAYLOAD):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class ReliefWebProviderTests(unittest.TestCase):
    def test_app_name_required_for_live_client(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ValueError, "setup_credentials.py"):
                ReliefWebProvider(config_path="/nonexistent/youpu-reckoner-test.json")

    def test_parses_curated_report(self):
        fake = FakeJsonClient()
        result = ReliefWebProvider(
            app_name="approved-app", http_client=fake
        ).get_reports(ReliefWebReportQuery(text="conflict", limit=5))
        self.assertEqual(result.total_count, 10)
        report = result.reports[0]
        self.assertEqual(report.title, "Situation report")
        self.assertEqual(report.countries, ("Exampleland",))
        _, params = fake.calls[0]
        assert params is not None
        self.assertEqual(params["appname"], "approved-app")
        self.assertEqual(params["query[value]"], "conflict")
        self.assertIn("source.name", params["fields[include][]"])

    def test_rejects_invalid_limit(self):
        with self.assertRaises(ValueError):
            ReliefWebProvider(http_client=FakeJsonClient()).get_reports(
                ReliefWebReportQuery(limit=1001)
            )


if __name__ == "__main__":
    unittest.main()
