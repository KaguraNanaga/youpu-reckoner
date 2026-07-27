from __future__ import annotations

import unittest

from youpu_reckoner.providers.noaa_hms import NoaaHmsFireQuery, NoaaHmsProvider


PAYLOAD = """Lon, Lat, YearDay, Time, Satellite, Method, Ecosystem, FRP
-100.5, 40.25, 2026200, 315, GOES-16, ABBA, Forest, 12.5
-40.0, 10.0, 2026200, 1200, GOES-16, ABBA, Grass, -999
"""


class FakeTextClient:
    def __init__(self, payload: str = PAYLOAD):
        self.payload = payload
        self.calls: list[str] = []

    def get_text(self, url: str, *, params=None) -> str:
        self.calls.append(url)
        return self.payload


class NoaaHmsProviderTests(unittest.TestCase):
    def test_parses_and_filters_regional_fire_points(self):
        fake = FakeTextClient()
        result = NoaaHmsProvider(http_client=fake).get_fire_points(
            NoaaHmsFireQuery(
                date="2026-07-19",
                area="-110,30,-90,50",
            )
        )
        self.assertTrue(result.coverage_complete)
        self.assertFalse(result.truncated)
        self.assertEqual(len(result.detections), 1)
        self.assertEqual(result.detections[0].time, "0315")
        self.assertEqual(result.detections[0].fire_radiative_power, 12.5)
        self.assertTrue(fake.calls[0].endswith("/2026/07/hms_fire20260719.txt"))

    def test_marks_global_query_as_incomplete_coverage(self):
        result = NoaaHmsProvider(http_client=FakeTextClient()).get_fire_points(
            NoaaHmsFireQuery(date="2026-07-19")
        )
        self.assertFalse(result.coverage_complete)
        self.assertIsNone(result.detections[1].fire_radiative_power)

    def test_marks_record_limit_as_truncated(self):
        result = NoaaHmsProvider(http_client=FakeTextClient()).get_fire_points(
            NoaaHmsFireQuery(date="2026-07-19", max_records=1)
        )
        self.assertTrue(result.truncated)
        self.assertFalse(result.coverage_complete)

    def test_rejects_bad_date_or_area(self):
        provider = NoaaHmsProvider(http_client=FakeTextClient())
        with self.assertRaises(ValueError):
            provider.get_fire_points(NoaaHmsFireQuery(date="2026/07/19"))
        with self.assertRaises(ValueError):
            provider.get_fire_points(
                NoaaHmsFireQuery(date="2026-07-19", area="50,20,30,40")
            )


if __name__ == "__main__":
    unittest.main()
