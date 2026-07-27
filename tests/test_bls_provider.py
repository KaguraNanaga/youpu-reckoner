from __future__ import annotations

import unittest

from youpu_reckoner.providers.bls import BlsProvider, BlsSeriesQuery


SAMPLE_PAYLOAD = {
    "status": "REQUEST_SUCCEEDED",
    "message": [],
    "Results": {
        "series": [{
            "seriesID": "CUSR0000SA0",
            "data": [{
                "year": "2026",
                "period": "M06",
                "periodName": "June",
                "value": "324.800",
                "latest": "true",
                "footnotes": [{"code": "P", "text": "Preliminary."}],
            }],
        }]
    },
}


class FakeJsonClient:
    def __init__(self, payload=SAMPLE_PAYLOAD):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class BlsProviderTests(unittest.TestCase):
    def test_parses_latest_observation(self):
        provider = BlsProvider(http_client=FakeJsonClient())
        result = provider.get_series(BlsSeriesQuery("cusr0000sa0"))
        self.assertEqual(result.series_id, "CUSR0000SA0")
        self.assertEqual(len(result.observations), 1)
        point = result.observations[0]
        self.assertEqual(point.year, 2026)
        self.assertAlmostEqual(point.value or 0.0, 324.8)
        self.assertTrue(point.latest)
        self.assertEqual(point.footnotes, ("Preliminary.",))

    def test_builds_unregistered_public_request(self):
        fake = FakeJsonClient()
        provider = BlsProvider(http_client=fake)
        provider.get_series(BlsSeriesQuery("LNS14000000", latest_only=False))
        url, params = fake.calls[0]
        self.assertTrue(url.endswith("/LNS14000000"))
        assert params is not None
        self.assertFalse(params["latest"])

    def test_rejects_failed_status(self):
        provider = BlsProvider(http_client=FakeJsonClient({
            "status": "REQUEST_FAILED",
            "message": ["bad series"],
        }))
        with self.assertRaises(Exception):
            provider.get_series(BlsSeriesQuery("BAD"))

    def test_false_latest_string_is_false(self):
        payload = {
            "status": "REQUEST_SUCCEEDED",
            "Results": {"series": [{"data": [{
                "year": "2026",
                "period": "M05",
                "periodName": "May",
                "value": "1",
                "latest": "false",
                "footnotes": [],
            }]}]},
        }
        result = BlsProvider(http_client=FakeJsonClient(payload)).get_series(
            BlsSeriesQuery("X")
        )
        self.assertFalse(result.observations[0].latest)


if __name__ == "__main__":
    unittest.main()
