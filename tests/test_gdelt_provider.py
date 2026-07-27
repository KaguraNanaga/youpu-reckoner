from __future__ import annotations

import unittest

from youpu_reckoner.providers.gdelt import GdeltDocQuery, GdeltProvider


ARTICLE_PAYLOAD = {
    "articles": [{
        "url": "https://example.com/report",
        "title": "Example report",
        "seendate": "20260724T120000Z",
        "domain": "example.com",
        "language": "English",
        "sourcecountry": "United States",
    }]
}
TIMELINE_PAYLOAD = {
    "timeline": [{
        "series": "Volume Intensity",
        "data": [
            {"date": "20260724T120000Z", "value": 1.25, "norm": 10000},
        ],
    }]
}


class FakeJsonClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class GdeltProviderTests(unittest.TestCase):
    def test_parses_article_list(self):
        fake = FakeJsonClient(ARTICLE_PAYLOAD)
        result = GdeltProvider(http_client=fake).get_articles(GdeltDocQuery(
            "Ukraine", max_records=10, timespan="1d"
        ))
        self.assertEqual(result.articles[0].domain, "example.com")
        _, params = fake.calls[0]
        assert params is not None
        self.assertEqual(params["mode"], "artlist")
        self.assertEqual(params["timespan"], "1d")

    def test_parses_timeline(self):
        result = GdeltProvider(http_client=FakeJsonClient(TIMELINE_PAYLOAD)).get_timeline(
            GdeltDocQuery("Ukraine")
        )
        self.assertEqual(result.series[0].name, "Volume Intensity")
        self.assertEqual(result.series[0].points[0].normalization, 10000)

    def test_rejects_mixed_time_bounds(self):
        with self.assertRaises(ValueError):
            GdeltProvider(http_client=FakeJsonClient(ARTICLE_PAYLOAD)).get_articles(
                GdeltDocQuery("x", timespan="1d", start_datetime="20260724000000")
            )


if __name__ == "__main__":
    unittest.main()
