from __future__ import annotations

from http.client import HTTPConnection
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from scripts.serve_reports import BIND_HOST, create_server


class ReportServerTests(unittest.TestCase):
    def test_loopback_index_report_and_traversal_protection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "one.html").write_text(
                '<!doctype html><meta name="youpu-reckoner-title" content="台海风险">'
                '<meta name="youpu-reckoner-phrase" content="低概率，但不可忽略">'
                '<meta name="youpu-reckoner-range" content="4.0%–8.0%"><p>report</p>',
                encoding="utf-8",
            )
            server = create_server(root, 0)
            self.assertEqual(server.server_address[0], BIND_HOST)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            port = server.server_address[1]
            try:
                index = urlopen(f"http://{BIND_HOST}:{port}/", timeout=3).read().decode()
                self.assertIn("有谱 Reckoner 研判档案", index)
                self.assertIn(
                    "有依据的判断，白纸黑字的验证（Forecast on the record）",
                    index,
                )
                self.assertIn("台海风险", index)
                self.assertIn("低概率，但不可忽略 · 4.0%–8.0%", index)
                page = urlopen(f"http://{BIND_HOST}:{port}/one.html", timeout=3).read()
                self.assertIn(b"report", page)
                with self.assertRaises(HTTPError) as caught:
                    urlopen(
                        f"http://{BIND_HOST}:{port}/%2e%2e/secret.html",
                        timeout=3,
                    )
                self.assertEqual(caught.exception.code, 404)
                caught.exception.close()
                connection = HTTPConnection(BIND_HOST, port, timeout=3)
                connection.request("POST", "/one.html", body=b"overwrite")
                self.assertEqual(connection.getresponse().status, 405)
                connection.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
