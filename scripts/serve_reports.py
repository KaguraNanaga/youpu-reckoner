#!/usr/bin/env python3
"""Serve rendered 有谱 Reckoner reports on a read-only loopback server."""

from __future__ import annotations

import argparse
from functools import partial
from html import escape, unescape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit
import webbrowser


BIND_HOST = "127.0.0.1"
DEFAULT_PORT = 8199
PRODUCT_NAME = "有谱 Reckoner"
PRODUCT_TAGLINE = "有依据的判断，白纸黑字的验证（Forecast on the record）"


def _metadata(path: Path) -> tuple[str, str, str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    values: dict[str, str] = {}
    for name in ("title", "phrase", "range"):
        match = re.search(
            rf'<meta\s+name="youpu-reckoner-{name}"\s+content="([^"]*)"',
            text,
            flags=re.IGNORECASE,
        )
        values[name] = unescape(match.group(1)) if match else ""
    return (
        values["title"] or path.stem,
        values["phrase"] or "未提供判语",
        values["range"] or "未提供区间",
    )


def render_index(report_dir: Path) -> bytes:
    reports = sorted(
        report_dir.glob("*.html"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    rows = []
    for report in reports:
        title, phrase, interval = _metadata(report)
        rows.append(
            '<li><a href="/' + escape(report.name, quote=True) + '">'
            '<span class="title">' + escape(title) + '</span>'
            '<span class="summary">' + escape(phrase) + ' · ' + escape(interval) + '</span>'
            '</a></li>'
        )
    listing = "".join(rows) or '<li class="empty">目录中还没有 HTML 报告。</li>'
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{PRODUCT_NAME} 研判档案</title>
<style>body{{margin:0;background:#f1eee7;color:#1f1e1b;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{width:min(860px,calc(100% - 32px));margin:64px auto}}h1{{font:600 2.2rem Georgia,"Songti SC",serif}}
p{{color:#716e67}}ul{{list-style:none;padding:0;border-top:1px solid #d9d4ca}}li{{border-bottom:1px solid #d9d4ca}}
a{{display:flex;justify-content:space-between;gap:24px;padding:20px 4px;color:inherit;text-decoration:none}}
.summary,.empty{{color:#716e67}}@media(max-width:600px){{a{{display:block}}.summary{{display:block;margin-top:5px}}}}</style>
</head><body><main><h1>{PRODUCT_NAME} 研判档案</h1><p>{PRODUCT_TAGLINE}</p>
<p>只读本地索引 · 时间倒序</p><ul>{listing}</ul></main></body></html>'''.encode("utf-8")


class ReportRequestHandler(BaseHTTPRequestHandler):
    server_version = "YoupuReckonerReportServer/1"

    def __init__(self, *args, report_dir: Path, **kwargs):
        self.report_dir = report_dir.resolve()
        super().__init__(*args, **kwargs)

    def _send(self, status: HTTPStatus, payload: bytes, content_type: str) -> None:
        self.send_response(status.value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def _not_found(self) -> None:
        self._send(HTTPStatus.NOT_FOUND, b"Not found\n", "text/plain; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        path = unquote(urlsplit(self.path).path)
        if path in {"/", "/index.html"}:
            self._send(HTTPStatus.OK, render_index(self.report_dir), "text/html; charset=utf-8")
            return
        relative = path.removeprefix("/")
        if not relative or Path(relative).name != relative or not relative.endswith(".html"):
            self._not_found()
            return
        candidate = (self.report_dir / relative).resolve()
        if candidate.parent != self.report_dir or not candidate.is_file():
            self._not_found()
            return
        self._send(
            HTTPStatus.OK,
            candidate.read_bytes(),
            "text/html; charset=utf-8",
        )

    def do_HEAD(self) -> None:  # noqa: N802
        self._send(HTTPStatus.METHOD_NOT_ALLOWED, b"", "text/plain; charset=utf-8")

    def do_POST(self) -> None:  # noqa: N802
        self._send(HTTPStatus.METHOD_NOT_ALLOWED, b"Read only\n", "text/plain; charset=utf-8")

    do_PUT = do_POST
    do_DELETE = do_POST
    do_PATCH = do_POST

    def log_message(self, format: str, *args) -> None:
        return


def create_server(report_dir: str | Path, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    root = Path(report_dir).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"report directory does not exist: {root}")
    handler = partial(ReportRequestHandler, report_dir=root)
    return ThreadingHTTPServer((BIND_HOST, port), handler)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report_dir", type=Path)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    server = create_server(args.report_dir, args.port)
    host, port = server.server_address[:2]
    url = f"http://{host}:{port}/"
    print(f"Serving reports read-only at {url}")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
