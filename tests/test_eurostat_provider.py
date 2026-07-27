from __future__ import annotations

import unittest

from youpu_reckoner.providers.eurostat import EurostatProvider, EurostatQuery


SAMPLE_PAYLOAD = {
    "version": "2.0",
    "class": "dataset",
    "label": "HICP annual rate",
    "source": "ESTAT",
    "updated": "2026-07-01T00:00:00+0200",
    "value": {"0": 2.1, "1": 2.0, "2": 1.9},
    "id": ["geo", "time"],
    "size": [1, 3],
    "dimension": {
        "geo": {
            "category": {
                "index": {"EA20": 0},
                "label": {"EA20": "Euro area – 20 countries"},
            }
        },
        "time": {
            "category": {
                "index": {"2026-04": 0, "2026-05": 1, "2026-06": 2},
                "label": {},
            }
        },
    },
}


class FakeJsonClient:
    def __init__(self, payload=SAMPLE_PAYLOAD):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class EurostatProviderTests(unittest.TestCase):
    def test_parses_json_stat_coordinates(self):
        provider = EurostatProvider(http_client=FakeJsonClient())
        result = provider.get_dataset(EurostatQuery(
            "prc_hicp_manr",
            filters={"geo": "EA20"},
            last_time_period=3,
        ))
        self.assertEqual(result.source, "ESTAT")
        self.assertEqual(len(result.observations), 3)
        self.assertEqual(result.observations[1].coordinate("time"), "2026-05")
        self.assertAlmostEqual(result.observations[2].value, 1.9)

    def test_passes_filters_and_limit(self):
        fake = FakeJsonClient()
        provider = EurostatProvider(http_client=fake)
        provider.get_dataset(EurostatQuery(
            "prc_hicp_manr",
            filters={"geo": "EA20", "unit": "RCH_A"},
            last_time_period=3,
        ))
        _url, params = fake.calls[0]
        assert params is not None
        self.assertEqual(params["geo"], "EA20")
        self.assertEqual(params["lastTimePeriod"], 3)

    def test_rejects_oversized_response(self):
        provider = EurostatProvider(http_client=FakeJsonClient())
        with self.assertRaises(Exception):
            provider.get_dataset(EurostatQuery("x", max_cells=2))


if __name__ == "__main__":
    unittest.main()
