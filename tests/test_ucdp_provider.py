from __future__ import annotations

import unittest
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

from youpu_reckoner.providers.ucdp import UcdpCountryYearQuery, UcdpProvider


SAMPLE_PAYLOAD = {
    "TotalCount": 1,
    "TotalPages": 1,
    "Result": [{
        "country": "Exampleland",
        "country_id": 999,
        "year": 2025,
        "sb_exist": 1,
        "sb_intrastate_exist": 0,
        "sb_interstate_exist": 1,
        "ns_exist": 0,
        "os_exist": 0,
    }],
}


class FakeJsonClient:
    def __init__(self, payload=SAMPLE_PAYLOAD):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class FakeBinaryClient:
    def __init__(self, payload: bytes):
        self.payload = payload
        self.calls: list[str] = []

    def get_bytes(self, url: str, *, params=None) -> bytes:
        self.calls.append(url)
        return self.payload


def make_public_archive() -> bytes:
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr(
            "OrganizedViolenceCYDataSet26_1.csv",
            "country,country_id,year,sb_exist,sb_intrastate_exist,"
            "sb_interstate_exist,ns_exist,os_exist\n"
            "Exampleland,999,2025,1,0,1,0,0\n"
            "Otherland,1000,2024,0,0,0,1,0\n",
        )
    return stream.getvalue()


class UcdpProviderTests(unittest.TestCase):
    def test_no_token_uses_public_versioned_download(self):
        fake = FakeBinaryClient(make_public_archive())
        with patch.dict("os.environ", {}, clear=True):
            provider = UcdpProvider(
                download_client=fake,
                config_path="/nonexistent/youpu-reckoner-test.json",
            )
        result = provider.get_country_years(UcdpCountryYearQuery(
            countries=("Exampleland",),
            years=(2025,),
            version="26.1",
        ))
        self.assertEqual(result.access_mode, "public_download")
        self.assertEqual(result.total_count, 1)
        self.assertTrue(fake.calls[0].endswith("organizedviolencecy-261-csv.zip"))

    def test_public_download_is_cached_and_paginated(self):
        fake = FakeBinaryClient(make_public_archive())
        with patch.dict("os.environ", {}, clear=True):
            provider = UcdpProvider(
                download_client=fake,
                config_path="/nonexistent/youpu-reckoner-test.json",
            )
        first = provider.get_country_years(UcdpCountryYearQuery(page=1, page_size=1))
        second = provider.get_country_years(UcdpCountryYearQuery(page=2, page_size=1))
        self.assertEqual(first.total_pages, 2)
        self.assertEqual(second.records[0].country, "Otherland")
        self.assertEqual(len(fake.calls), 1)

    def test_parses_country_year_record(self):
        provider = UcdpProvider(http_client=FakeJsonClient())
        result = provider.get_country_years(UcdpCountryYearQuery(
            countries=("Exampleland",),
            years=(2025,),
        ))
        self.assertEqual(result.total_count, 1)
        record = result.records[0]
        self.assertTrue(record.state_based)
        self.assertTrue(record.interstate)
        self.assertFalse(record.intrastate)

    def test_builds_versioned_filtered_query(self):
        fake = FakeJsonClient()
        provider = UcdpProvider(http_client=fake)
        provider.get_country_years(UcdpCountryYearQuery(
            countries=("Ukraine", "Russia"),
            years=(2024, 2025),
            version="26.1",
            page=2,
            page_size=100,
        ))
        url, params = fake.calls[0]
        self.assertTrue(url.endswith("/organizedviolencecy/26.1"))
        assert params is not None
        self.assertEqual(params["Country"], "Ukraine,Russia")
        self.assertEqual(params["Year"], "2024,2025")
        self.assertEqual(params["page"], 2)

    def test_string_zero_flags_are_false(self):
        payload = {
            "Result": [{
                "country": "Exampleland",
                "country_id": "999",
                "year": "2025",
                "sb_exist": "0",
                "sb_intrastate_exist": "0",
                "sb_interstate_exist": "0",
                "ns_exist": "0",
                "os_exist": "0",
            }],
        }
        result = UcdpProvider(http_client=FakeJsonClient(payload)).get_country_years()
        self.assertFalse(result.records[0].state_based)
        self.assertFalse(result.records[0].interstate)

    def test_public_download_rejects_invalid_zip(self):
        with patch.dict("os.environ", {}, clear=True):
            provider = UcdpProvider(
                download_client=FakeBinaryClient(b"not a zip"),
                config_path="/nonexistent/youpu-reckoner-test.json",
            )
        with self.assertRaisesRegex(Exception, "valid ZIP"):
            provider.get_country_years()


if __name__ == "__main__":
    unittest.main()
