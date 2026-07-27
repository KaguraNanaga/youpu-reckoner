"""Append-only forecast ledger for audit records and market calibration panels."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import sqlite3
import tempfile
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Mapping

LEDGER_SCHEMA_VERSION = 1


class AuditLoggingDisabled(PermissionError):
    pass


class LedgerIntegrityError(RuntimeError):
    pass


class LedgerChannel(str, Enum):
    AUDIT = "audit"
    PANEL = "panel"


class ForecastEventType(str, Enum):
    FORECAST_CREATED = "forecast_created"
    FORECAST_UPDATED = "forecast_updated"
    SNAPSHOT_ADDED = "snapshot_added"
    RESOLVED = "resolved"
    INVALIDATED = "invalidated"
    DISPUTED = "disputed"
    CANCELLED = "cancelled"


class ForecastLifecycleState(str, Enum):
    """Projected lifecycle state; non-lifecycle events never overwrite it."""

    PENDING = "pending"
    DISPUTED = "disputed"
    RESOLVED = "resolved"
    INVALIDATED = "invalidated"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class ForecastDefinition:
    target_definition: str
    resolution_rule: str
    invalid_policy: str
    near_misses: tuple[str, ...] = ()
    reference_class_id: str | None = None
    event_family_id: str | None = None
    claim_level: str | None = None
    evidence_graph: Mapping[str, Any] = field(default_factory=dict)
    analyst_estimate: Mapping[str, Any] | None = None
    auditable_rationale: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if not self.target_definition.strip():
            raise ValueError("target_definition cannot be empty")
        if not self.resolution_rule.strip():
            raise ValueError("resolution_rule cannot be empty")
        if not self.invalid_policy.strip():
            raise ValueError("invalid_policy cannot be empty")

    def to_payload(self) -> dict[str, Any]:
        return _normalize(asdict(self))


@dataclass(frozen=True)
class ForecastEvent:
    forecast_id: str
    run_id: str
    channel: LedgerChannel
    event_type: ForecastEventType
    observed_at: str
    expected_resolution_at: str | None
    payload: Mapping[str, Any]
    skill_version: str
    model_version: str | None = None
    schema_version: int = LEDGER_SCHEMA_VERSION
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def __post_init__(self) -> None:
        for name in ("forecast_id", "run_id", "skill_version", "event_id"):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} cannot be empty")
        _parse_timestamp(self.observed_at, "observed_at")
        if self.expected_resolution_at is not None:
            _parse_timestamp(self.expected_resolution_at, "expected_resolution_at")
        if self.schema_version <= 0:
            raise ValueError("schema_version must be positive")
        normalized = _normalize(self.payload)
        if self.event_type is ForecastEventType.RESOLVED:
            if normalized.get("outcome") not in (0, 1):
                raise ValueError("resolved event payload requires outcome 0 or 1")
        if self.event_type is ForecastEventType.SNAPSHOT_ADDED:
            if not str(normalized.get("snapshot_id", "")).strip():
                raise ValueError("snapshot_added payload requires snapshot_id")


@dataclass(frozen=True)
class StoredForecastEvent:
    row_id: int
    event: ForecastEvent
    inserted_at: str
    payload_hash: str
    previous_hash: str | None
    event_hash: str


def _normalize(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {
            str(key): _normalize(inner)
            for key, inner in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_normalize(item) for item in value]
    raise TypeError(f"ledger value is not JSON serializable: {type(value).__name__}")


def _canonical(value: Any) -> str:
    return json.dumps(
        _normalize(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _parse_timestamp(value: str, name: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{name} must include a timezone")
    return parsed


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}-", suffix=".tmp", dir=path.parent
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


class ForecastLedger:
    """SQLite event store with immutable rows and a verifiable hash chain."""

    def __init__(self, path: str | Path, *, audit_enabled: bool = False):
        self.path = Path(path).expanduser()
        self.audit_enabled = audit_enabled
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = FULL")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS ledger_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS forecast_events (
                    row_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    forecast_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    channel TEXT NOT NULL CHECK(channel IN ('audit', 'panel')),
                    event_type TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    expected_resolution_at TEXT,
                    schema_version INTEGER NOT NULL,
                    skill_version TEXT NOT NULL,
                    model_version TEXT,
                    payload_json TEXT NOT NULL,
                    payload_hash TEXT NOT NULL,
                    inserted_at TEXT NOT NULL,
                    previous_hash TEXT,
                    event_hash TEXT NOT NULL UNIQUE
                );
                CREATE INDEX IF NOT EXISTS idx_forecast_events_forecast
                    ON forecast_events(forecast_id, row_id);
                CREATE INDEX IF NOT EXISTS idx_forecast_events_channel
                    ON forecast_events(channel, row_id);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_forecast_created_once
                    ON forecast_events(forecast_id)
                    WHERE event_type = 'forecast_created';
                CREATE TRIGGER IF NOT EXISTS forecast_events_no_update
                    BEFORE UPDATE ON forecast_events
                    BEGIN SELECT RAISE(ABORT, 'forecast ledger is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS forecast_events_no_delete
                    BEFORE DELETE ON forecast_events
                    BEGIN SELECT RAISE(ABORT, 'forecast ledger is append-only'); END;
                """
            )
            existing = connection.execute(
                "SELECT value FROM ledger_metadata WHERE key = 'schema_version'"
            ).fetchone()
            if existing is None:
                connection.execute(
                    "INSERT INTO ledger_metadata(key, value) VALUES('schema_version', ?)",
                    (str(LEDGER_SCHEMA_VERSION),),
                )
            elif int(existing["value"]) != LEDGER_SCHEMA_VERSION:
                raise LedgerIntegrityError("unsupported forecast ledger schema version")
        os.chmod(self.path, 0o600)

    def append(self, event: ForecastEvent) -> StoredForecastEvent:
        if event.channel is LedgerChannel.AUDIT and not self.audit_enabled:
            raise AuditLoggingDisabled(
                "audit logging is disabled; explicitly construct ForecastLedger with "
                "audit_enabled=True before persisting user analyses"
            )
        payload = _normalize(event.payload)
        payload_json = _canonical(payload)
        payload_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        inserted_at = _utc_now()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            previous = connection.execute(
                "SELECT event_hash FROM forecast_events ORDER BY row_id DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous["event_hash"] if previous else None
            body = self._event_body(
                event,
                payload=payload,
                inserted_at=inserted_at,
                payload_hash=payload_hash,
            )
            event_hash = hashlib.sha256(
                f"{previous_hash or ''}|{_canonical(body)}".encode("utf-8")
            ).hexdigest()
            cursor = connection.execute(
                """
                INSERT INTO forecast_events(
                    event_id, forecast_id, run_id, channel, event_type, observed_at,
                    expected_resolution_at, schema_version, skill_version, model_version,
                    payload_json, payload_hash, inserted_at, previous_hash, event_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.forecast_id,
                    event.run_id,
                    event.channel.value,
                    event.event_type.value,
                    event.observed_at,
                    event.expected_resolution_at,
                    event.schema_version,
                    event.skill_version,
                    event.model_version,
                    payload_json,
                    payload_hash,
                    inserted_at,
                    previous_hash,
                    event_hash,
                ),
            )
            row_id = int(cursor.lastrowid)
        return StoredForecastEvent(
            row_id=row_id,
            event=event,
            inserted_at=inserted_at,
            payload_hash=payload_hash,
            previous_hash=previous_hash,
            event_hash=event_hash,
        )

    def events(
        self,
        *,
        channel: LedgerChannel | None = None,
    ) -> tuple[StoredForecastEvent, ...]:
        query = "SELECT * FROM forecast_events"
        parameters: tuple[str, ...] = ()
        if channel is not None:
            query += " WHERE channel = ?"
            parameters = (channel.value,)
        query += " ORDER BY row_id"
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return tuple(self._stored_event(row) for row in rows)

    def pending_forecast_ids(
        self,
        *,
        channel: LedgerChannel | None = None,
    ) -> tuple[str, ...]:
        states = self.forecast_lifecycle_states(channel=channel)
        follow_up = {
            ForecastLifecycleState.PENDING,
            ForecastLifecycleState.DISPUTED,
        }
        return tuple(sorted(key for key, value in states.items() if value in follow_up))

    def disputed_forecast_ids(
        self,
        *,
        channel: LedgerChannel | None = None,
    ) -> tuple[str, ...]:
        """Return forecasts whose latest lifecycle transition is a dispute."""

        states = self.forecast_lifecycle_states(channel=channel)
        return tuple(
            sorted(
                key
                for key, value in states.items()
                if value is ForecastLifecycleState.DISPUTED
            )
        )

    def forecast_lifecycle_states(
        self,
        *,
        channel: LedgerChannel | None = None,
    ) -> dict[str, ForecastLifecycleState]:
        """Project lifecycle events while ignoring snapshots and metadata updates.

        A dispute is nonterminal and can reopen a previously resolved forecast.  A later final
        resolution, invalidation, or cancellation closes it again.
        """

        states: dict[str, ForecastLifecycleState] = {}
        transitions = {
            ForecastEventType.FORECAST_CREATED: ForecastLifecycleState.PENDING,
            ForecastEventType.DISPUTED: ForecastLifecycleState.DISPUTED,
            ForecastEventType.RESOLVED: ForecastLifecycleState.RESOLVED,
            ForecastEventType.INVALIDATED: ForecastLifecycleState.INVALIDATED,
            ForecastEventType.CANCELLED: ForecastLifecycleState.CANCELLED,
        }
        for stored in self.events(channel=channel):
            next_state = transitions.get(stored.event.event_type)
            if next_state is not None:
                states[stored.event.forecast_id] = next_state
        return states

    def verify_chain(self) -> bool:
        previous_hash: str | None = None
        for stored in self.events():
            event = stored.event
            payload = _normalize(event.payload)
            payload_hash = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
            if payload_hash != stored.payload_hash or stored.previous_hash != previous_hash:
                return False
            body = self._event_body(
                event,
                payload=payload,
                inserted_at=stored.inserted_at,
                payload_hash=payload_hash,
            )
            expected_hash = hashlib.sha256(
                f"{previous_hash or ''}|{_canonical(body)}".encode("utf-8")
            ).hexdigest()
            if expected_hash != stored.event_hash:
                return False
            previous_hash = stored.event_hash
        return True

    def export_jsonl(
        self,
        path: str | Path,
        *,
        channel: LedgerChannel | None = None,
    ) -> Path:
        output = Path(path)
        lines = [
            _canonical(self._export_dict(stored))
            for stored in self.events(channel=channel)
        ]
        _atomic_write(output, (("\n".join(lines) + "\n") if lines else "").encode("utf-8"))
        return output

    def export_evaluation_csv(
        self,
        path: str | Path,
        *,
        probability_field: str = "central_probability",
        channel: LedgerChannel | None = None,
    ) -> Path:
        created: dict[str, StoredForecastEvent] = {}
        resolution: dict[str, StoredForecastEvent] = {}
        for stored in self.events(channel=channel):
            if stored.event.event_type is ForecastEventType.FORECAST_CREATED:
                created[stored.event.forecast_id] = stored
            elif stored.event.event_type in {
                ForecastEventType.RESOLVED,
                ForecastEventType.INVALIDATED,
                ForecastEventType.DISPUTED,
                ForecastEventType.CANCELLED,
            }:
                resolution[stored.event.forecast_id] = stored
        stream = io.StringIO(newline="")
        fieldnames = (
            "probability",
            "outcome",
            "platform",
            "category",
            "horizon_days",
            "forecast_id",
            "event_family_id",
            "observed_at",
            "resolved_date",
            "status",
        )
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        for forecast_id, source in sorted(created.items()):
            terminal = resolution.get(forecast_id)
            probability = self._probability_value(source.event.payload, probability_field)
            outcome = (
                terminal.event.payload.get("outcome")
                if terminal is not None
                and terminal.event.event_type is ForecastEventType.RESOLVED
                else ""
            )
            status = (
                terminal.event.event_type.value
                if terminal is not None
                else "unresolved"
            )
            expected = source.event.expected_resolution_at
            horizon_days = ""
            if expected is not None:
                delta = _parse_timestamp(expected, "expected_resolution_at") - _parse_timestamp(
                    source.event.observed_at, "observed_at"
                )
                horizon_days = max(0, int(delta.total_seconds() // 86_400))
            writer.writerow(
                {
                    "probability": probability if probability is not None else "",
                    "outcome": outcome,
                    "platform": source.event.payload.get("platform", ""),
                    "category": source.event.payload.get("category", ""),
                    "horizon_days": horizon_days,
                    "forecast_id": forecast_id,
                    "event_family_id": source.event.payload.get("event_family_id", ""),
                    "observed_at": source.event.observed_at,
                    "resolved_date": terminal.event.observed_at if terminal is not None else "",
                    "status": status,
                }
            )
        _atomic_write(Path(path), stream.getvalue().encode("utf-8"))
        return Path(path)

    def manifest(self, *, previous_manifest_hash: str | None = None) -> dict[str, Any]:
        rows = self.events()
        ledger_content_hash = hashlib.sha256(
            _canonical([self._export_dict(row) for row in rows]).encode("utf-8")
        ).hexdigest()
        body = {
            "schema_version": LEDGER_SCHEMA_VERSION,
            "generated_at": _utc_now(),
            "event_count": len(rows),
            "audit_event_count": sum(
                row.event.channel is LedgerChannel.AUDIT for row in rows
            ),
            "panel_event_count": sum(
                row.event.channel is LedgerChannel.PANEL for row in rows
            ),
            "chain_head": rows[-1].event_hash if rows else None,
            "ledger_content_hash": ledger_content_hash,
            "previous_manifest_hash": previous_manifest_hash,
        }
        return {
            **body,
            "manifest_hash": hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest(),
        }

    def export_manifest(
        self,
        path: str | Path,
        *,
        previous_manifest_hash: str | None = None,
    ) -> Path:
        payload = json.dumps(
            self.manifest(previous_manifest_hash=previous_manifest_hash),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
        _atomic_write(Path(path), (payload + "\n").encode("utf-8"))
        return Path(path)

    @staticmethod
    def _probability_value(payload: Mapping[str, Any], field: str) -> float | None:
        value = payload.get(field)
        if value is None and isinstance(payload.get("analyst_estimate"), Mapping):
            value = payload["analyst_estimate"].get(field)
        try:
            probability = float(value)
        except (TypeError, ValueError):
            return None
        return probability if 0.0 <= probability <= 1.0 else None

    @staticmethod
    def _event_body(
        event: ForecastEvent,
        *,
        payload: Mapping[str, Any],
        inserted_at: str,
        payload_hash: str,
    ) -> dict[str, Any]:
        return {
            "event_id": event.event_id,
            "forecast_id": event.forecast_id,
            "run_id": event.run_id,
            "channel": event.channel.value,
            "event_type": event.event_type.value,
            "observed_at": event.observed_at,
            "expected_resolution_at": event.expected_resolution_at,
            "schema_version": event.schema_version,
            "skill_version": event.skill_version,
            "model_version": event.model_version,
            "payload": payload,
            "payload_hash": payload_hash,
            "inserted_at": inserted_at,
        }

    @staticmethod
    def _stored_event(row: sqlite3.Row) -> StoredForecastEvent:
        event = ForecastEvent(
            event_id=row["event_id"],
            forecast_id=row["forecast_id"],
            run_id=row["run_id"],
            channel=LedgerChannel(row["channel"]),
            event_type=ForecastEventType(row["event_type"]),
            observed_at=row["observed_at"],
            expected_resolution_at=row["expected_resolution_at"],
            schema_version=int(row["schema_version"]),
            skill_version=row["skill_version"],
            model_version=row["model_version"],
            payload=json.loads(row["payload_json"]),
        )
        return StoredForecastEvent(
            row_id=int(row["row_id"]),
            event=event,
            inserted_at=row["inserted_at"],
            payload_hash=row["payload_hash"],
            previous_hash=row["previous_hash"],
            event_hash=row["event_hash"],
        )

    @staticmethod
    def _export_dict(stored: StoredForecastEvent) -> dict[str, Any]:
        return {
            "row_id": stored.row_id,
            **ForecastLedger._event_body(
                stored.event,
                payload=stored.event.payload,
                inserted_at=stored.inserted_at,
                payload_hash=stored.payload_hash,
            ),
            "previous_hash": stored.previous_hash,
            "event_hash": stored.event_hash,
        }


def append_resolution(
    ledger: ForecastLedger,
    *,
    forecast_id: str,
    run_id: str,
    channel: LedgerChannel,
    outcome: int,
    resolved_at: str,
    source: str,
    skill_version: str,
) -> StoredForecastEvent:
    return ledger.append(
        ForecastEvent(
            forecast_id=forecast_id,
            run_id=run_id,
            channel=channel,
            event_type=ForecastEventType.RESOLVED,
            observed_at=resolved_at,
            expected_resolution_at=None,
            payload={"outcome": outcome, "resolution_source": source},
            skill_version=skill_version,
        )
    )


def append_revision(
    ledger: ForecastLedger,
    *,
    forecast_id: str,
    run_id: str,
    channel: LedgerChannel,
    observed_at: str,
    changed_signal_ids: Iterable[str],
    reason: str,
    old_range: tuple[float, float],
    new_range: tuple[float, float],
    skill_version: str,
    model_version: str | None = None,
    expected_resolution_at: str | None = None,
) -> StoredForecastEvent:
    """Append a reproducible range revision after checking its stated prior range."""

    signals = tuple(dict.fromkeys(item.strip() for item in changed_signal_ids if item.strip()))
    if not signals:
        raise ValueError("forecast revision requires changed_signal_ids")
    if not reason.strip():
        raise ValueError("forecast revision requires a reason")
    _validate_probability_range(old_range, "old_range")
    _validate_probability_range(new_range, "new_range")
    if old_range == new_range:
        raise ValueError("forecast revision must change the range")

    history = tuple(
        stored
        for stored in ledger.events(channel=channel)
        if stored.event.forecast_id == forecast_id
    )
    if not history or not any(
        stored.event.event_type is ForecastEventType.FORECAST_CREATED for stored in history
    ):
        raise ValueError("forecast revision requires an existing forecast_created event")
    prior_range: tuple[float, float] | None = None
    for stored in history:
        if stored.event.event_type in {
            ForecastEventType.FORECAST_CREATED,
            ForecastEventType.FORECAST_UPDATED,
        }:
            candidate = _range_from_payload(stored.event.payload)
            if candidate is not None:
                prior_range = candidate
    if prior_range is not None and prior_range != old_range:
        raise ValueError("old_range does not match the latest recorded forecast range")

    return ledger.append(
        ForecastEvent(
            forecast_id=forecast_id,
            run_id=run_id,
            channel=channel,
            event_type=ForecastEventType.FORECAST_UPDATED,
            observed_at=observed_at,
            expected_resolution_at=expected_resolution_at,
            payload={
                "changed_signal_ids": signals,
                "reason": reason.strip(),
                "old_range": old_range,
                "new_range": new_range,
            },
            skill_version=skill_version,
            model_version=model_version,
        )
    )


def format_revision_summary(event: ForecastEvent | StoredForecastEvent) -> str:
    """Create the report's change note from a forecast_updated ledger event."""

    source = event.event if isinstance(event, StoredForecastEvent) else event
    if source.event_type is not ForecastEventType.FORECAST_UPDATED:
        raise ValueError("revision summary requires a forecast_updated event")
    payload = source.payload
    old_range = _range_from_payload({"old_range": payload.get("old_range")})
    new_range = _range_from_payload({"new_range": payload.get("new_range")})
    if old_range is None or new_range is None:
        raise ValueError("forecast_updated payload lacks valid old_range/new_range")
    signal_ids = tuple(payload.get("changed_signal_ids", ()))
    reason = str(payload.get("reason", "")).strip()
    return (
        f"区间由 {old_range[0] * 100:.1f}%–{old_range[1] * 100:.1f}% "
        f"修订为 {new_range[0] * 100:.1f}%–{new_range[1] * 100:.1f}%；"
        f"变化信号：{', '.join(signal_ids)}；原因：{reason}。"
    )


def _validate_probability_range(value: tuple[float, float], name: str) -> None:
    if len(value) != 2:
        raise ValueError(f"{name} must contain two bounds")
    lower, upper = value
    if not 0.0 <= lower < upper <= 1.0:
        raise ValueError(f"{name} must have positive width within [0, 1]")


def _range_from_payload(payload: Mapping[str, Any]) -> tuple[float, float] | None:
    candidate: Any = payload.get("new_range") or payload.get("old_range")
    if candidate is None and isinstance(payload.get("analyst_estimate"), Mapping):
        estimate = payload["analyst_estimate"]
        candidate = (estimate.get("plausible_lower"), estimate.get("plausible_upper"))
    try:
        value = (float(candidate[0]), float(candidate[1]))
        _validate_probability_range(value, "recorded_range")
    except (TypeError, ValueError, IndexError):
        return None
    return value
