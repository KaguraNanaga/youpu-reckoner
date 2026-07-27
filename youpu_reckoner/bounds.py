"""Logical probability bounds and executable-at-touch consistency checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable


@dataclass(frozen=True)
class ProbabilityBounds:
    lower: float
    upper: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.lower <= self.upper <= 1.0:
            raise ValueError("probability bounds must satisfy 0 <= lower <= upper <= 1")


@dataclass(frozen=True)
class OutcomeExecutionQuote:
    outcome_id: str
    bid: float | None
    ask: float | None
    midpoint: float | None = None
    bid_depth: float | None = None
    ask_depth: float | None = None
    entry_fee_per_contract: float = 0.0

    def __post_init__(self) -> None:
        if not self.outcome_id.strip():
            raise ValueError("outcome_id cannot be empty")
        for name in ("bid", "ask", "midpoint"):
            value = getattr(self, name)
            if value is not None and not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if self.bid is not None and self.ask is not None and self.bid > self.ask:
            raise ValueError("bid cannot exceed ask")
        for name in ("bid_depth", "ask_depth", "entry_fee_per_contract"):
            value = getattr(self, name)
            if value is not None and value < 0:
                raise ValueError(f"{name} cannot be negative")


@dataclass(frozen=True)
class PartitionAssessment:
    midpoint_overround: float | None
    buy_all_cost_per_set: float | None
    guaranteed_payout_per_set: float
    arbitrage_candidate_at_touch: bool
    max_executable_sets_at_touch: float | None
    net_profit_per_set_at_touch: float | None
    warnings: tuple[str, ...]


def assess_partition(
    quotes: Iterable[OutcomeExecutionQuote],
    *,
    mutually_exclusive: bool,
    collectively_exhaustive: bool,
    payout_per_set: float = 1.0,
) -> PartitionAssessment:
    rows = tuple(quotes)
    if len(rows) < 2:
        raise ValueError("partition assessment requires at least two outcomes")
    if not mutually_exclusive or not collectively_exhaustive:
        raise ValueError("overround requires a proven mutually exclusive and exhaustive group")
    if payout_per_set <= 0:
        raise ValueError("payout_per_set must be positive")
    warnings: list[str] = []
    midpoints = [row.midpoint for row in rows]
    midpoint_overround = (
        sum(value for value in midpoints if value is not None) - 1.0
        if all(value is not None for value in midpoints)
        else None
    )
    if midpoint_overround is None:
        warnings.append("one or more midpoint quotes are unavailable")

    if not all(row.ask is not None for row in rows):
        warnings.append("one or more executable asks are unavailable")
        return PartitionAssessment(
            midpoint_overround=midpoint_overround,
            buy_all_cost_per_set=None,
            guaranteed_payout_per_set=payout_per_set,
            arbitrage_candidate_at_touch=False,
            max_executable_sets_at_touch=None,
            net_profit_per_set_at_touch=None,
            warnings=tuple(warnings),
        )
    buy_cost = sum((row.ask or 0.0) + row.entry_fee_per_contract for row in rows)
    profit = payout_per_set - buy_cost
    depths = [row.ask_depth for row in rows]
    max_sets = min(value for value in depths if value is not None) if all(
        value is not None for value in depths
    ) else None
    if max_sets is None:
        warnings.append("touch depth unavailable; executable quantity is unknown")
    candidate = profit > 0 and max_sets is not None and max_sets > 0
    return PartitionAssessment(
        midpoint_overround=midpoint_overround,
        buy_all_cost_per_set=buy_cost,
        guaranteed_payout_per_set=payout_per_set,
        arbitrage_candidate_at_touch=candidate,
        max_executable_sets_at_touch=max_sets,
        net_profit_per_set_at_touch=profit,
        warnings=tuple(warnings),
    )


def intersection_bounds(probability_a: float, probability_b: float) -> ProbabilityBounds:
    _probability(probability_a)
    _probability(probability_b)
    return ProbabilityBounds(
        max(0.0, probability_a + probability_b - 1.0),
        min(probability_a, probability_b),
    )


def union_bounds(probability_a: float, probability_b: float) -> ProbabilityBounds:
    _probability(probability_a)
    _probability(probability_b)
    return ProbabilityBounds(
        max(probability_a, probability_b),
        min(1.0, probability_a + probability_b),
    )


@dataclass(frozen=True)
class MonotonicityAssessment:
    consistent_at_midpoint: bool | None
    arbitrage_candidate_at_touch: bool
    net_profit_per_contract_at_touch: float | None
    max_executable_contracts_at_touch: float | None


def assess_subset_relation(
    subset: OutcomeExecutionQuote,
    superset: OutcomeExecutionQuote,
) -> MonotonicityAssessment:
    consistent = None
    if subset.midpoint is not None and superset.midpoint is not None:
        consistent = subset.midpoint <= superset.midpoint
    profit = None
    max_quantity = None
    candidate = False
    # Buy the superset and sell the subset only when both sides and touch depth exist.
    if subset.bid is not None and superset.ask is not None:
        profit = subset.bid - superset.ask
        profit -= subset.entry_fee_per_contract + superset.entry_fee_per_contract
        if subset.bid_depth is not None and superset.ask_depth is not None:
            max_quantity = min(subset.bid_depth, superset.ask_depth)
            candidate = profit > 0 and max_quantity > 0
    return MonotonicityAssessment(
        consistent_at_midpoint=consistent,
        arbitrage_candidate_at_touch=candidate,
        net_profit_per_contract_at_touch=profit,
        max_executable_contracts_at_touch=max_quantity,
    )


@dataclass(frozen=True)
class ContractDefinition:
    platform: str
    contract_id: str
    event_definition: str
    horizon_end: str
    resolution_source: str
    invalid_policy: str
    observed_at: str

    def __post_init__(self) -> None:
        for name in (
            "platform",
            "contract_id",
            "event_definition",
            "horizon_end",
            "resolution_source",
            "invalid_policy",
        ):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} cannot be empty")
        _timestamp(self.observed_at)


@dataclass(frozen=True)
class ContractEquivalenceAssessment:
    equivalent: bool
    mismatches: tuple[str, ...]
    observation_delta_seconds: float


def assess_contract_equivalence(
    left: ContractDefinition,
    right: ContractDefinition,
    *,
    max_observation_delta_seconds: float = 60.0,
) -> ContractEquivalenceAssessment:
    if max_observation_delta_seconds < 0:
        raise ValueError("max_observation_delta_seconds cannot be negative")
    mismatches: list[str] = []
    for field_name in (
        "event_definition",
        "horizon_end",
        "resolution_source",
        "invalid_policy",
    ):
        if _normalized_text(getattr(left, field_name)) != _normalized_text(
            getattr(right, field_name)
        ):
            mismatches.append(field_name)
    delta = abs((_timestamp(left.observed_at) - _timestamp(right.observed_at)).total_seconds())
    if delta > max_observation_delta_seconds:
        mismatches.append("observation_timestamp")
    return ContractEquivalenceAssessment(
        equivalent=not mismatches,
        mismatches=tuple(mismatches),
        observation_delta_seconds=delta,
    )


def _probability(value: float) -> None:
    if not 0.0 <= value <= 1.0:
        raise ValueError("probability must be between 0 and 1")


def _normalized_text(value: str) -> str:
    return " ".join(value.casefold().split())


def _timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("contract timestamps must include a timezone")
    return parsed
