from __future__ import annotations

import unittest
from unittest.mock import patch

from youpu_reckoner.providers.firms import FirmsAreaQuery, FirmsProvider


SAMPLE_CSV = """latitude,longitude,bright_ti4,satellite,instrument,confidence,acq_date,acq_time,frp,daynight
34.12,45.67,331.2,N20,VIIRS,n,2026-07-24,1030,12.4,D
"""


class FakeTextClient:
    def __init__(self, payload: str = SAMPLE_CSV):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_text(self, url: str, *, params=None) -> str:
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class FirmsProviderTests(unittest.TestCase):
    def test_map_key_required_for_live_client(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ValueError, "setup_credentials.py"):
                FirmsProvider(config_path="/nonexistent/youpu-reckoner-test.json")

    def test_parses_detection_and_builds_area_url(self):
        fake = FakeTextClient()
        result = FirmsProvider(map_key="test-key", http_client=fake).get_area(
            FirmsAreaQuery(
                source="VIIRS_NOAA20_NRT",
                area="30,20,50,40",
                day_range=3,
                start_date="2026-07-20",
            )
        )
        self.assertEqual(len(result.detections), 1)
        self.assertEqual(result.detections[0].fire_radiative_power, 12.4)
        self.assertTrue(fake.calls[0][0].endswith(
            "/test-key/VIIRS_NOAA20_NRT/30,20,50,40/3/2026-07-20"
        ))

    def test_rejects_inverted_area(self):
        with self.assertRaises(ValueError):
            FirmsProvider(http_client=FakeTextClient()).get_area(
                FirmsAreaQuery(area="50,20,30,40")
            )


if __name__ == "__main__":
    unittest.main()
