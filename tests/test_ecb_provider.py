from __future__ import annotations

import unittest

from youpu_reckoner.providers.ecb import EcbProvider, EcbSeriesQuery


SAMPLE_CSV = """KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE
EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-07-23,1.1392
EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-07-24,1.1377
"""


class FakeTextClient:
    def __init__(self, payload: str = SAMPLE_CSV):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_text(self, url: str, *, params=None) -> str:
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class EcbProviderTests(unittest.TestCase):
    def test_parses_sdmx_csv(self):
        result = EcbProvider(http_client=FakeTextClient()).get_series(EcbSeriesQuery(
            flow_ref="EXR",
            key="D.USD.EUR.SP00.A",
            last_n_observations=2,
        ))
        self.assertEqual(len(result.observations), 2)
        self.assertAlmostEqual(result.observations[-1].value or 0.0, 1.1377)
        self.assertEqual(result.observations[0].dimension("CURRENCY"), "USD")

    def test_builds_official_csv_query(self):
        fake = FakeTextClient()
        EcbProvider(http_client=fake).get_series(EcbSeriesQuery(
            "EXR", "D.USD.EUR.SP00.A", start_period="2026-01-01"
        ))
        url, params = fake.calls[0]
        self.assertTrue(url.endswith("/EXR/D.USD.EUR.SP00.A"))
        assert params is not None
        self.assertEqual(params["format"], "csvdata")
        self.assertEqual(params["startPeriod"], "2026-01-01")

    def test_rejects_bad_headers(self):
        with self.assertRaises(Exception):
            EcbProvider(http_client=FakeTextClient("date,value\n")).get_series(
                EcbSeriesQuery("EXR", "X")
            )


if __name__ == "__main__":
    unittest.main()
