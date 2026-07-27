from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import Request

from youpu_reckoner.http import CurlTextClient, UrllibJsonClient, _build_url


class HttpTests(unittest.TestCase):
    def test_repeats_sequence_query_values(self):
        url = _build_url("https://example.test", {
            "data[]": ("price", "revenue"),
            "active": True,
        })
        self.assertIn("data%5B%5D=price", url)
        self.assertIn("data%5B%5D=revenue", url)
        self.assertIn("active=true", url)

    def test_urllib_retries_transient_http_errors_with_backoff(self):
        error = HTTPError("https://example.test", 503, "busy", {}, None)
        response = MagicMock()
        client = UrllibJsonClient(retry_attempts=2, retry_delay_seconds=0.25)
        with patch("youpu_reckoner.http.urlopen", side_effect=(error, response)) as opened:
            with patch("youpu_reckoner.http.time.sleep") as sleep:
                result = client._open(Request("https://example.test"))
        self.assertIs(result, response)
        self.assertEqual(opened.call_count, 2)
        sleep.assert_called_once_with(0.25)

    def test_curl_outer_timeout_covers_all_attempts(self):
        client = CurlTextClient(
            timeout_seconds=10,
            retry_attempts=3,
        )
        self.assertGreaterEqual(client._outer_timeout_seconds, 38)


if __name__ == "__main__":
    unittest.main()
