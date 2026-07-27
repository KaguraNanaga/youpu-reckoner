"""Fixed-policy market panel scheduling and idempotent ledger recording."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping

from .forecast_log import (
    ForecastDefinition,
    ForecastEvent,
    ForecastEventType,
    ForecastLedger,
    LedgerChannel,
)


@dataclass(frozen=True)
class PanelTarget:
    target_id: str
    platform: str
    contract_id: str
    target_definition: str
    resolution_rule: str
    invalid_policy: str
    first_seen_at: str
    expected_resolution_at: str | None
    listed_at: str | None = None
    category: str = ""
    event_family_id: str = ""
    near_misses: tuple[str, ...] = ()
    market_id: str | None = None
    schedule_version: str = "t180-90-30-7-1-v1"
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in (
            "target_id",
            "platform",
            "contract_id",
            "target_definition",
            "resolution_rule",
            "invalid_policy",
        ):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} cannot be empty")
        _time(self.first_seen_at)
        if self.listed_at is not None:
            _time(self.listed_at)
        if self.expected_resolution_at is not None:
            _time(self.expected_resolution_at)


@dataclass(frozen=True)
class PanelCheckpoint:
    label: str
    scheduled_at: str


@dataclass(frozen=True)
class MarketPanelObservation:
    observed_at: str
    quote: float | None
    bid: float | None
    ask: float | None
    last: float | None
    liquidity: float | None
    volume: float | None
    snapshot_ids: tuple[str, ...]
    order_book: Mapping[str, Any] = field(default_factory=dict)
    provider_payload: Mapping[str, Any] = field(default_factory=dict)
    quote_basis: str = "unknown"
    fees_enabled: bool | None = None
    fee_schedule: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _time(self.observed_at)
        for name in ("quote", "bid", "ask", "last"):
            value = getattr(self, name)
            if value is not None and not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.bid is not None and self.ask is not None and self.bid > self.ask:
            raise ValueError("bid cannot exceed ask")


def schedule_checkpoints(
    target: PanelTarget,
    *,
    as_of: str,
    calendar_interval_days: int = 1,
) -> tuple[PanelCheckpoint, ...]:
    """Return checkpoints scheduled by ``as_of`` without using actual resolution time."""

    if calendar_interval_days <= 0:
        raise ValueError("calendar_interval_days must be positive")
    now = _time(as_of)
    first_seen = _time(target.first_seen_at)
    scheduled: dict[str, datetime] = {"first_seen": first_seen}
    if target.listed_at is not None:
        listed_plus = _time(target.listed_at) + timedelta(hours=24)
        scheduled["listing_plus_24h"] = listed_plus
    if target.expected_resolution_at is not None:
        resolution = _time(target.expected_resolution_at)
        for days in (180, 90, 30, 7, 1):
            candidate = resolution - timedelta(days=days)
            if candidate >= first_seen:
                scheduled[f"t_minus_{days}d"] = candidate
    else:
        cursor = first_seen + timedelta(days=calendar_interval_days)
        index = 1
        while cursor <= now:
            scheduled[f"calendar_{index:05d}"] = cursor
            cursor += timedelta(days=calendar_interval_days)
            index += 1
    return tuple(
        PanelCheckpoint(label=label, scheduled_at=_iso(moment))
        for label, moment in sorted(scheduled.items(), key=lambda item: (item[1], item[0]))
        if moment <= now
    )


class MarketPanelSampler:
    def __init__(self, ledger: ForecastLedger, *, skill_version: str):
        self.ledger = ledger
        self.skill_version = skill_version

    def completed(self) -> set[tuple[str, str]]:
        result: set[tuple[str, str]] = set()
        for stored in self.ledger.events(channel=LedgerChannel.PANEL):
            if stored.event.event_type is ForecastEventType.FORECAST_CREATED:
                target_id = str(stored.event.payload.get("panel_target_id", ""))
                checkpoint = str(stored.event.payload.get("checkpoint_label", ""))
                if target_id and checkpoint:
                    result.add((target_id, checkpoint))
        return result

    def due(
        self,
        targets: Iterable[PanelTarget],
        *,
        as_of: str,
    ) -> tuple[tuple[PanelTarget, PanelCheckpoint], ...]:
        completed = self.completed()
        return tuple(
            (target, checkpoint)
            for target in targets
            for checkpoint in schedule_checkpoints(target, as_of=as_of)
            if (target.target_id, checkpoint.label) not in completed
        )

    def sample_due(
        self,
        targets: Iterable[PanelTarget],
        *,
        as_of: str,
        fetch: Callable[[PanelTarget], MarketPanelObservation],
    ) -> tuple[str, ...]:
        recorded: list[str] = []
        for target, checkpoint in self.due(targets, as_of=as_of):
            observation = fetch(target)
            recorded.append(self.record(target, checkpoint, observation))
        return tuple(recorded)

    def record(
        self,
        target: PanelTarget,
        checkpoint: PanelCheckpoint,
        observation: MarketPanelObservation,
    ) -> str:
        identity = f"{target.schedule_version}|{target.target_id}|{checkpoint.label}"
        forecast_id = "panel-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24]
        observed = _time(observation.observed_at)
        scheduled = _time(checkpoint.scheduled_at)
        definition = ForecastDefinition(
            target_definition=target.target_definition,
            resolution_rule=target.resolution_rule,
            invalid_policy=target.invalid_policy,
            near_misses=target.near_misses,
            event_family_id=target.event_family_id or None,
            claim_level="market_quote_only",
            evidence_graph={"market_quote": {"shared_factor": "direct_contract"}},
        )
        payload = {
            **definition.to_payload(),
            "panel_target_id": target.target_id,
            "checkpoint_label": checkpoint.label,
            "checkpoint_scheduled_at": checkpoint.scheduled_at,
            "checkpoint_lateness_seconds": max(
                0, int((observed - scheduled).total_seconds())
            ),
            "schedule_version": target.schedule_version,
            "platform": target.platform,
            "contract_id": target.contract_id,
            "market_id": target.market_id,
            "category": target.category,
            "event_family_id": target.event_family_id,
            "market_quote": observation.quote,
            "quote_basis": observation.quote_basis,
            "fees_enabled": observation.fees_enabled,
            "fee_schedule": observation.fee_schedule,
            "bid": observation.bid,
            "ask": observation.ask,
            "last": observation.last,
            "liquidity": observation.liquidity,
            "volume": observation.volume,
            "order_book": observation.order_book,
            "provider_payload": observation.provider_payload,
            "snapshot_ids": observation.snapshot_ids,
            "target_metadata": target.metadata,
        }
        self.ledger.append(
            ForecastEvent(
                forecast_id=forecast_id,
                run_id=f"panel:{target.target_id}:{checkpoint.label}",
                channel=LedgerChannel.PANEL,
                event_type=ForecastEventType.FORECAST_CREATED,
                observed_at=observation.observed_at,
                expected_resolution_at=target.expected_resolution_at,
                payload=payload,
                skill_version=self.skill_version,
            )
        )
        for snapshot_id in observation.snapshot_ids:
            self.ledger.append(
                ForecastEvent(
                    forecast_id=forecast_id,
                    run_id=f"panel:{target.target_id}:{checkpoint.label}",
                    channel=LedgerChannel.PANEL,
                    event_type=ForecastEventType.SNAPSHOT_ADDED,
                    observed_at=observation.observed_at,
                    expected_resolution_at=target.expected_resolution_at,
                    payload={"snapshot_id": snapshot_id},
                    skill_version=self.skill_version,
                )
            )
        return forecast_id


def _time(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("panel timestamps must use ISO-8601") from exc
    if parsed.tzinfo is None:
        raise ValueError("panel timestamps must include a timezone")
    return parsed.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
