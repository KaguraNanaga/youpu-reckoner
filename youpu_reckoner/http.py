from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass, field
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Mapping, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

_RETRYABLE_HTTP_STATUS = frozenset({429, 500, 502, 503, 504})


class HttpClientError(RuntimeError):
    pass


class JsonHttpClient(Protocol):
    def get_json(self, url: str, *, params: Mapping[str, object] | None = None) -> Any: ...


class TextHttpClient(Protocol):
    def get_text(self, url: str, *, params: Mapping[str, object] | None = None) -> str: ...


class BinaryHttpClient(Protocol):
    def get_bytes(self, url: str, *, params: Mapping[str, object] | None = None) -> bytes: ...


def _serialize_query_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _build_url(url: str, params: Mapping[str, object] | None) -> str:
    if not params:
        return url
    query_items: list[tuple[str, str]] = []
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, Sequence) and not isinstance(
            value, (str, bytes, bytearray)
        ):
            query_items.extend(
                (key, _serialize_query_value(item)) for item in value
            )
        else:
            query_items.append((key, _serialize_query_value(value)))
    if not query_items:
        return url
    return f"{url}?{urlencode(query_items)}"


@dataclass
class UrllibJsonClient:
    timeout_seconds: float = 20.0
    retry_attempts: int = 3
    retry_delay_seconds: float = 1.0
    headers: Mapping[str, str] = field(
        default_factory=lambda: {
            "Accept": "application/json,text/csv,text/plain,application/xml",
            "User-Agent": "youpu-reckoner/0.1",
        }
    )

    def get_json(self, url: str, *, params: Mapping[str, object] | None = None) -> Any:
        request_url = self._build_request(url, params)
        try:
            with self._open(request_url) as response:
                return json.load(response)
        except HTTPError as exc:
            raise HttpClientError(f"request failed: {request_url.full_url}") from exc
        except json.JSONDecodeError as exc:
            raise HttpClientError(f"invalid json payload: {request_url.full_url}") from exc

    def get_text(self, url: str, *, params: Mapping[str, object] | None = None) -> str:
        request_url = self._build_request(url, params)
        try:
            with self._open(request_url) as response:
                return response.read().decode("utf-8")
        except HTTPError as exc:
            raise HttpClientError(f"request failed: {request_url.full_url}") from exc

    def get_bytes(self, url: str, *, params: Mapping[str, object] | None = None) -> bytes:
        request_url = self._build_request(url, params)
        try:
            with self._open(request_url) as response:
                return response.read()
        except HTTPError as exc:
            raise HttpClientError(f"request failed: {request_url.full_url}") from exc

    def _build_request(self, url: str, params: Mapping[str, object] | None) -> Request:
        request_url = _build_url(url, params)
        return Request(request_url, headers=dict(self.headers))

    def _open(self, request: Request):
        last_error: Exception | None = None
        for attempt in range(1, self.retry_attempts + 1):
            try:
                return urlopen(request, timeout=self.timeout_seconds)
            except HTTPError as exc:
                if exc.code not in _RETRYABLE_HTTP_STATUS or attempt >= self.retry_attempts:
                    raise
                last_error = exc
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    delay = float(retry_after) if retry_after else self.retry_delay_seconds * (2 ** (attempt - 1))
                except ValueError:
                    delay = self.retry_delay_seconds * (2 ** (attempt - 1))
                exc.close()
                time.sleep(max(0.0, delay))
                continue
            except (URLError, TimeoutError) as exc:
                last_error = exc
                if attempt >= self.retry_attempts:
                    break
                time.sleep(self.retry_delay_seconds * (2 ** (attempt - 1)))
        raise HttpClientError(f"request failed: {request.full_url}") from last_error


@dataclass
class CurlTextClient:
    """Curl-backed client for endpoints incompatible with Python's TLS stack."""

    timeout_seconds: float = 30.0
    retry_attempts: int = 3
    headers: Mapping[str, str] = field(
        default_factory=lambda: {
            "Accept": "application/xml,text/csv,text/plain",
            "User-Agent": "youpu-reckoner/0.1",
        }
    )

    def get_text(self, url: str, *, params: Mapping[str, object] | None = None) -> str:
        payload = self.get_bytes(url, params=params)
        request_url = _build_url(url, params)
        try:
            return payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HttpClientError(f"invalid utf-8 payload: {request_url}") from exc

    def get_json(self, url: str, *, params: Mapping[str, object] | None = None) -> Any:
        request_url = _build_url(url, params)
        try:
            return json.loads(self.get_text(url, params=params))
        except json.JSONDecodeError as exc:
            raise HttpClientError(f"invalid json payload: {request_url}") from exc

    def get_bytes(
        self,
        url: str,
        *,
        params: Mapping[str, object] | None = None,
    ) -> bytes:
        request_url = _build_url(url, params)
        command = self._command(request_url)
        try:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                timeout=self._outer_timeout_seconds,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise HttpClientError(f"request failed: {request_url}") from exc
        if completed.returncode != 0:
            raise HttpClientError(f"request failed: {request_url}")
        return completed.stdout

    @property
    def _outer_timeout_seconds(self) -> float:
        retry_delays = sum(2 ** index for index in range(max(0, self.retry_attempts - 1)))
        return self.timeout_seconds * max(1, self.retry_attempts) + retry_delays + 5

    def _command(self, request_url: str) -> list[str]:
        command = [
            "curl",
            "--fail",
            "--silent",
            "--show-error",
            "--location",
            "--max-time",
            str(self.timeout_seconds),
            "--retry",
            str(max(0, self.retry_attempts - 1)),
            "--retry-all-errors",
        ]
        for name, value in self.headers.items():
            command.extend(("--header", f"{name}: {value}"))
        command.append(request_url)
        return command

    def get_content_length(self, url: str) -> int | None:
        """Return a best-effort HEAD Content-Length without downloading the body."""

        command = self._command(url)
        command.insert(1, "--head")
        try:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                timeout=self._outer_timeout_seconds,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
        if completed.returncode != 0:
            return None
        lengths: list[int] = []
        for raw_line in completed.stdout.decode("iso-8859-1", errors="replace").splitlines():
            name, separator, value = raw_line.partition(":")
            if separator and name.strip().casefold() == "content-length":
                try:
                    lengths.append(int(value.strip()))
                except ValueError:
                    continue
        return lengths[-1] if lengths else None

    def download_to_file(
        self,
        url: str,
        path: str | Path,
        *,
        max_bytes: int | None = None,
    ) -> int:
        """Stream a response to a file and remove partial output on failure."""

        output_path = Path(path)
        command = self._command(url)
        command[1:1] = ["--output", str(output_path)]
        if max_bytes is not None:
            if max_bytes <= 0:
                raise ValueError("max_bytes must be positive")
            command[1:1] = ["--max-filesize", str(max_bytes)]
        try:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                timeout=self._outer_timeout_seconds,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            output_path.unlink(missing_ok=True)
            raise HttpClientError(f"request failed: {url}") from exc
        if completed.returncode != 0:
            output_path.unlink(missing_ok=True)
            raise HttpClientError(f"request failed or exceeded size limit: {url}")
        size = output_path.stat().st_size
        if max_bytes is not None and size > max_bytes:
            output_path.unlink(missing_ok=True)
            raise HttpClientError(f"download exceeded size limit: {url}")
        return size
