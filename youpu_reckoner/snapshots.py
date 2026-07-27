from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .http import BinaryHttpClient, JsonHttpClient, TextHttpClient, UrllibJsonClient

SNAPSHOT_SCHEMA_VERSION = 2


class SnapshotMissError(LookupError):
    pass


def _normalize_value(value: object) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Mapping):
        return {
            str(key): _normalize_value(inner_value)
            for key, inner_value in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_normalize_value(item) for item in value]
    return str(value)


def _normalize_params(params: Mapping[str, object] | None) -> dict[str, Any]:
    if not params:
        return {}
    return {
        str(key): _normalize_value(value)
        for key, value in sorted(params.items(), key=lambda item: str(item[0]))
    }


def _request_key(kind: str, url: str, params: Mapping[str, object] | None) -> str:
    normalized = {
        "kind": kind,
        "url": url,
        "params": _normalize_params(params),
    }
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"))


def _request_hash(kind: str, url: str, params: Mapping[str, object] | None) -> str:
    return hashlib.sha256(_request_key(kind, url, params).encode("utf-8")).hexdigest()


def _snapshot_filename(kind: str, url: str, params: Mapping[str, object] | None) -> str:
    """Legacy deterministic filename retained for backward-compatible replay."""

    digest = hashlib.sha1(_request_key(kind, url, params).encode("utf-8")).hexdigest()[:12]
    return f"{kind}__snapshot__{digest}.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _validate_timestamp(value: str, name: str) -> None:
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO-8601 timestamp") from exc


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}-",
        suffix=".tmp",
        dir=path.parent,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
        os.chmod(path, 0o600)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


@dataclass(frozen=True)
class SnapshotEnvelope:
    """Legacy inline envelope accepted by ReplayHttpClient."""

    kind: str
    request: dict[str, Any]
    response: Any
    captured_at: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=True, indent=2, sort_keys=True)


@dataclass(frozen=True)
class ImmutableSnapshotRef:
    snapshot_id: str
    request_hash: str
    response_hash: str
    kind: str
    captured_at: str
    provider_timestamp: str | None
    schema_version: int
    content_type: str
    payload_path: str
    size_bytes: int
    request: dict[str, Any]


class ImmutableSnapshotStore:
    """Store immutable capture events while deduplicating identical response bytes."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.payload_dir = self.root / "payloads"
        self.event_dir = self.root / "events"

    def capture(
        self,
        *,
        kind: str,
        url: str,
        params: Mapping[str, object] | None,
        response: Any,
        captured_at: str | None = None,
        provider_timestamp: str | None = None,
        content_type: str | None = None,
    ) -> ImmutableSnapshotRef:
        if kind not in {"json", "text", "binary"}:
            raise ValueError("snapshot kind must be json, text, or binary")
        captured = captured_at or _utc_now()
        _validate_timestamp(captured, "captured_at")
        if provider_timestamp is not None:
            _validate_timestamp(provider_timestamp, "provider_timestamp")
        payload, inferred_content_type, suffix = self._encode(kind, response)
        request = {"url": url, "params": _normalize_params(params)}
        request_hash = _request_hash(kind, url, params)
        response_hash = hashlib.sha256(payload).hexdigest()
        payload_path = self.payload_dir / f"{response_hash}.{suffix}"
        if not payload_path.exists():
            _atomic_write(payload_path, payload)

        nonce = uuid.uuid4().hex
        identity = f"{request_hash}|{response_hash}|{captured}|{nonce}"
        snapshot_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        ref = ImmutableSnapshotRef(
            snapshot_id=snapshot_id,
            request_hash=request_hash,
            response_hash=response_hash,
            kind=kind,
            captured_at=captured,
            provider_timestamp=provider_timestamp,
            schema_version=SNAPSHOT_SCHEMA_VERSION,
            content_type=content_type or inferred_content_type,
            payload_path=str(payload_path.relative_to(self.root)),
            size_bytes=len(payload),
            request=request,
        )
        event_name = f"{captured.replace(':', '').replace('-', '')}__{snapshot_id}.json"
        _atomic_write(
            self.event_dir / event_name,
            json.dumps(asdict(ref), ensure_ascii=False, sort_keys=True, indent=2).encode(
                "utf-8"
            ),
        )
        return ref

    def load(self, ref: ImmutableSnapshotRef) -> Any:
        path = self.root / ref.payload_path
        payload = path.read_bytes()
        if hashlib.sha256(payload).hexdigest() != ref.response_hash:
            raise SnapshotMissError(f"snapshot payload hash mismatch: {ref.snapshot_id}")
        if ref.kind == "json":
            return json.loads(payload.decode("utf-8"))
        if ref.kind == "text":
            return payload.decode("utf-8")
        return payload

    def iter_refs(self) -> tuple[ImmutableSnapshotRef, ...]:
        refs: list[ImmutableSnapshotRef] = []
        if not self.event_dir.exists():
            return ()
        for path in sorted(self.event_dir.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                refs.append(ImmutableSnapshotRef(**payload))
            except (OSError, TypeError, ValueError, json.JSONDecodeError):
                continue
        return tuple(sorted(refs, key=lambda item: (item.captured_at, item.snapshot_id)))

    @staticmethod
    def _encode(kind: str, response: Any) -> tuple[bytes, str, str]:
        if kind == "json":
            return (
                json.dumps(
                    _normalize_value(response),
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8"),
                "application/json",
                "json",
            )
        if kind == "text":
            if not isinstance(response, str):
                raise TypeError("text snapshot response must be str")
            return response.encode("utf-8"), "text/plain; charset=utf-8", "txt"
        if not isinstance(response, bytes):
            raise TypeError("binary snapshot response must be bytes")
        return response, "application/octet-stream", "bin"


class RecordingHttpClient:
    def __init__(
        self,
        snapshot_dir: str | Path,
        *,
        json_client: JsonHttpClient | None = None,
        text_client: TextHttpClient | None = None,
        binary_client: BinaryHttpClient | None = None,
    ):
        default_client = UrllibJsonClient()
        self.store = ImmutableSnapshotStore(snapshot_dir)
        self.json_client = json_client or default_client
        self.text_client = text_client or default_client
        self.binary_client = binary_client or default_client
        self.snapshot_refs: list[ImmutableSnapshotRef] = []

    @property
    def snapshot_dir(self) -> Path:
        return self.store.root

    def get_json(self, url: str, *, params: Mapping[str, object] | None = None) -> Any:
        payload = self.json_client.get_json(url, params=params)
        self.snapshot_refs.append(
            self.store.capture(kind="json", url=url, params=params, response=payload)
        )
        return payload

    def get_text(self, url: str, *, params: Mapping[str, object] | None = None) -> str:
        payload = self.text_client.get_text(url, params=params)
        self.snapshot_refs.append(
            self.store.capture(kind="text", url=url, params=params, response=payload)
        )
        return payload

    def get_bytes(self, url: str, *, params: Mapping[str, object] | None = None) -> bytes:
        payload = self.binary_client.get_bytes(url, params=params)
        self.snapshot_refs.append(
            self.store.capture(kind="binary", url=url, params=params, response=payload)
        )
        return payload


class ReplayHttpClient:
    def __init__(self, snapshot_dir: str | Path):
        self.snapshot_dir = Path(snapshot_dir)
        self.snapshots: dict[str, Any] = {}
        self._load_snapshots()

    def get_json(self, url: str, *, params: Mapping[str, object] | None = None) -> Any:
        return self._get("json", url, params)

    def get_text(self, url: str, *, params: Mapping[str, object] | None = None) -> str:
        response = self._get("text", url, params)
        if not isinstance(response, str):
            raise SnapshotMissError(f"snapshot for {url} is not a text payload")
        return response

    def get_bytes(self, url: str, *, params: Mapping[str, object] | None = None) -> bytes:
        response = self._get("binary", url, params)
        if not isinstance(response, bytes):
            raise SnapshotMissError(f"snapshot for {url} is not a binary payload")
        return response

    def _get(
        self,
        kind: str,
        url: str,
        params: Mapping[str, object] | None,
    ) -> Any:
        key = _request_key(kind, url, params)
        if key not in self.snapshots:
            raise SnapshotMissError(
                f"missing {kind} snapshot for {url} {dict(_normalize_params(params))}"
            )
        return self.snapshots[key]

    def _load_snapshots(self) -> None:
        store = ImmutableSnapshotStore(self.snapshot_dir)
        for ref in store.iter_refs():
            request = ref.request
            url = request.get("url")
            params = request.get("params")
            if isinstance(url, str) and (params is None or isinstance(params, Mapping)):
                self.snapshots[
                    _request_key(ref.kind, url, params if isinstance(params, Mapping) else None)
                ] = store.load(ref)

        # Version-1 inline envelopes remain readable.
        for path in sorted(self.snapshot_dir.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(payload, Mapping):
                continue
            kind = payload.get("kind")
            request = payload.get("request")
            if not isinstance(kind, str) or not isinstance(request, Mapping):
                continue
            url = request.get("url")
            params = request.get("params")
            if isinstance(url, str) and (params is None or isinstance(params, Mapping)):
                self.snapshots[
                    _request_key(kind, url, params if isinstance(params, Mapping) else None)
                ] = payload.get("response")
