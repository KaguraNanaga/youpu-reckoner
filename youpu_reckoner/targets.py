"""Operational definitions for natural-language forecast questions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class TargetScope(str, Enum):
    BROAD = "broad"
    BASE = "base"
    NARROW = "narrow"


@dataclass(frozen=True)
class ScopeJudgment:
    """A lightweight, disclosed range for a non-primary target scope."""

    scope: TargetScope
    plausible_lower: float
    plausible_upper: float
    assumptions: tuple[str, ...]
    relationship_to_base: str

    def __post_init__(self) -> None:
        if not 0.0 <= self.plausible_lower < self.plausible_upper <= 1.0:
            raise ValueError("scope judgment range must have positive width within [0, 1]")
        if not self.assumptions or any(not item.strip() for item in self.assumptions):
            raise ValueError("scope judgment requires non-empty assumptions")
        if not self.relationship_to_base.strip():
            raise ValueError("scope judgment requires relationship_to_base")

    @property
    def plausible_range(self) -> tuple[float, float]:
        return self.plausible_lower, self.plausible_upper


def _parse_timestamp(value: str, name: str) -> datetime:
    if not value.strip():
        raise ValueError(f"{name} cannot be empty")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{name} must include a timezone")
    return parsed


@dataclass(frozen=True)
class TargetDefinition:
    scope: TargetScope
    definition: str
    resolution_basis: str
    near_misses: tuple[str, ...]
    notes: str = ""
    geography: str = ""
    event_type: str = ""
    threshold: str = ""
    occurrence_rule: str = ""

    def __post_init__(self) -> None:
        if not self.definition.strip():
            raise ValueError("target definition cannot be empty")
        if not self.resolution_basis.strip():
            raise ValueError("resolution_basis cannot be empty")
        if any(not item.strip() for item in self.near_misses):
            raise ValueError("near_misses cannot contain empty values")
        for name in ("geography", "event_type", "threshold", "occurrence_rule"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} cannot be empty")
        if len(self.card_criterion) > 120:
            raise ValueError(
                "geography, event_type, threshold, and occurrence_rule must total "
                "120 characters or fewer for complete share-card disclosure"
            )

    @property
    def card_criterion(self) -> str:
        """Concise, complete event criterion safe to carry with a probability."""

        return " · ".join(
            item.strip()
            for item in (
                self.geography,
                self.event_type,
                self.threshold,
                self.occurrence_rule,
            )
        )


@dataclass(frozen=True)
class ForecastTarget:
    target_id: str
    question: str
    horizon_start: str
    horizon_end: str
    definitions: tuple[TargetDefinition, ...]
    version: str

    def __post_init__(self) -> None:
        for name in ("target_id", "question", "version"):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} cannot be empty")
        start = _parse_timestamp(self.horizon_start, "horizon_start")
        end = _parse_timestamp(self.horizon_end, "horizon_end")
        if end <= start:
            raise ValueError("horizon_end must be after horizon_start")
        if not self.definitions:
            raise ValueError("definitions cannot be empty")
        scopes = tuple(item.scope for item in self.definitions)
        if len(scopes) != len(set(scopes)):
            raise ValueError("target definitions must use unique scopes")
        if TargetScope.BASE not in scopes:
            raise ValueError("forecast target requires a BASE definition")

    def definition_for(self, scope: TargetScope) -> TargetDefinition:
        for definition in self.definitions:
            if definition.scope is scope:
                return definition
        raise KeyError(f"target has no {scope.value} definition")

    @property
    def base_definition(self) -> TargetDefinition:
        return self.definition_for(TargetScope.BASE)


__all__ = ["ForecastTarget", "ScopeJudgment", "TargetDefinition", "TargetScope"]
