from __future__ import annotations

import unittest

from youpu_reckoner.providers.unhcr import UnhcrPopulationQuery, UnhcrProvider


PAYLOAD = {
    "page": 1,
    "maxPages": 2,
    "total": 21,
    "items": [{
        "year": 2025,
        "coo": "UKR",
        "coo_name": "Ukraine",
        "coa": "POL",
        "coa_name": "Poland",
        "refugees": 998,
        "asylum_seekers": "12",
        "returned_refugees": 3,
        "idps": 500,
        "returned_idps": 20,
        "stateless": 2,
        "ooc": 4,
        "oip": 5,
        "hst": 100,
    }],
}


class FakeJsonClient:
    def __init__(self, payload=PAYLOAD):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class UnhcrProviderTests(unittest.TestCase):
    def test_parses_public_population_data(self):
        fake = FakeJsonClient()
        result = UnhcrProvider(http_client=fake).get_population(
            UnhcrPopulationQuery(
                year_from=2024,
                year_to=2025,
                origin="UKR",
                asylum="POL",
                limit=50,
            )
        )
        self.assertEqual(result.total_count, 21)
        self.assertEqual(result.records[0].origin_name, "Ukraine")
        self.assertEqual(result.records[0].asylum_seekers, 12)
        assert fake.calls[0][1] is not None
        self.assertEqual(fake.calls[0][1]["coo"], "UKR")

    def test_rejects_inverted_year_range_and_bad_payload(self):
        provider = UnhcrProvider(http_client=FakeJsonClient())
        with self.assertRaises(ValueError):
            provider.get_population(UnhcrPopulationQuery(year_from=2025, year_to=2024))
        with self.assertRaises(Exception):
            UnhcrProvider(http_client=FakeJsonClient({})).get_population()


if __name__ == "__main__":
    unittest.main()
