from __future__ import annotations

import unittest

from youpu_reckoner.providers.fred import FredProvider, FredSeriesQuery


SAMPLE_CSV = """observation_date,BAMLH0A0HYM2
2026-07-01,2.74
2026-07-02,.
2026-07-03,2.81
"""


class FakeTextClient:
    def __init__(self, payload: str = SAMPLE_CSV):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_text(self, url: str, *, params=None) -> str:
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class FredProviderTests(unittest.TestCase):
    def test_parses_series_and_missing_value(self):
        provider = FredProvider(http_client=FakeTextClient())
        result = provider.get_series(FredSeriesQuery("BAMLH0A0HYM2"))
        self.assertEqual(result.series_id, "BAMLH0A0HYM2")
        self.assertEqual(len(result.observations), 3)
        self.assertAlmostEqual(result.observations[0].value or 0.0, 2.74)
        self.assertIsNone(result.observations[1].value)

    def test_builds_bounded_query(self):
        fake = FakeTextClient()
        provider = FredProvider(http_client=fake)
        provider.get_series(FredSeriesQuery(
            "BAMLH0A0HYM2",
            start_date="2026-01-01",
            end_date="2026-07-01",
        ))
        _url, params = fake.calls[0]
        assert params is not None
        self.assertEqual(params["id"], "BAMLH0A0HYM2")
        self.assertEqual(params["cosd"], "2026-01-01")
        self.assertEqual(params["coed"], "2026-07-01")

    def test_rejects_bad_headers(self):
        provider = FredProvider(http_client=FakeTextClient("date,value\n"))
        with self.assertRaises(Exception):
            provider.get_series(FredSeriesQuery("X"))


if __name__ == "__main__":
    unittest.main()
