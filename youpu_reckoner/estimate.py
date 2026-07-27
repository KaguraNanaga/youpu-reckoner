"""Structured analyst ranges with provenance and a separate validity permit."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .calibration import (
    CalibrationArtifact,
    CalibrationGateDecision,
    assess_calibration_artifact,
)
from .targets import ForecastTarget


class EstimateKind(str, Enum):
    MARKET_QUOTE = "market_quote"
    ANALYST_MODEL = "analyst_model"
    USER_SUPPLIED = "user_supplied"
    REFERENCE_CLASS = "reference_class"
    CALIBRATED_MODEL = "calibrated_model"


class AnalystPermitLevel(str, Enum):
    DENIED = "denied"
    PERMITTED_UNVALIDATED = "permitted_unvalidated"
    PERMITTED_CALIBRATED = "permitted_calibrated"


@dataclass(frozen=True)
class EstimateProvenance:
    kind: EstimateKind
    source: str
    version: str
    calibration_artifact_id: str | None = None

    def __post_init__(self) -> None:
        if not self.source.strip() or not self.version.strip():
            raise ValueError("estimate provenance requires source and version")


@dataclass(frozen=True)
class ReferenceClass:
    reference_class_id: str
    numerator: int
    denominator: int
    inclusion_rule: str
    period_start: str
    period_end: str
    applicability: str
    uncertainty_lower: float | None = None
    uncertainty_upper: float | None = None

    def __post_init__(self) -> None:
        if not self.reference_class_id.strip():
            raise ValueError("reference_class_id cannot be empty")
        if self.denominator <= 0 or not 0 <= self.numerator <= self.denominator:
            raise ValueError("reference class counts must satisfy 0 <= numerator <= denominator")
        for name in ("inclusion_rule", "period_start", "period_end", "applicability"):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} cannot be empty")
        if (self.uncertainty_lower is None) != (self.uncertainty_upper is None):
            raise ValueError("reference-class uncertainty requires both bounds")
        if self.uncertainty_lower is not None and not (
            0.0 <= self.uncertainty_lower <= self.base_rate <= self.uncertainty_upper <= 1.0
        ):
            raise ValueError("reference-class uncertainty must contain the base rate")

    @property
    def base_rate(self) -> float:
        return self.numerator / self.denominator


@dataclass(frozen=True)
class EvidenceDependency:
    evidence_id: str
    role: str
    factor_id: str
    factor_taxonomy_version: str
    source: str
    observed_at: str

    def __post_init__(self) -> None:
        for name in (
            "evidence_id",
            "role",
            "factor_id",
            "factor_taxonomy_version",
            "source",
            "observed_at",
        ):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} cannot be empty")


@dataclass(frozen=True)
class AuditableRationale:
    inputs: tuple[str, ...]
    transformations: tuple[str, ...]
    judgment_calls: tuple[str, ...]
    rival_explanations: tuple[str, ...]
    falsifiers: tuple[str, ...]
    signal_ids: tuple[str, ...] = ()
    pathway_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.inputs or not self.falsifiers:
            raise ValueError("auditable rationale requires inputs and falsifiers")
        if not self.rival_explanations:
            raise ValueError("auditable rationale requires rival explanations")
        if any(not item.strip() for item in self.signal_ids):
            raise ValueError("signal_ids cannot contain empty values")
        if any(not item.strip() for item in self.pathway_ids):
            raise ValueError("pathway_ids cannot contain empty values")


@dataclass(frozen=True)
class AnalystEstimate:
    target_id: str | ForecastTarget
    as_of: str
    plausible_lower: float
    plausible_upper: float
    central_probability: float | None
    assumptions: tuple[str, ...]
    sensitivity: tuple[str, ...]
    reference_class: ReferenceClass
    evidence_dependencies: tuple[EvidenceDependency, ...]
    rationale: AuditableRationale
    provenance: EstimateProvenance

    def __post_init__(self) -> None:
        if isinstance(self.target_id, ForecastTarget):
            if not self.rationale.signal_ids or not self.rationale.pathway_ids:
                raise ValueError(
                    "ForecastTarget estimates require rationale signal_ids and pathway_ids"
                )
        elif not isinstance(self.target_id, str) or not self.target_id.strip():
            raise ValueError("target_id must be a ForecastTarget or non-empty legacy string")
        if not self.as_of.strip():
            raise ValueError("as_of cannot be empty")
        if not 0.0 <= self.plausible_lower < self.plausible_upper <= 1.0:
            raise ValueError("plausible range must have positive width within [0, 1]")
        if self.central_probability is not None and not (
            self.plausible_lower <= self.central_probability <= self.plausible_upper
        ):
            raise ValueError("central_probability must lie within the plausible range")
        if not self.assumptions:
            raise ValueError("assumptions cannot be empty")
        if not self.sensitivity:
            raise ValueError("sensitivity cannot be empty")
        if not self.evidence_dependencies:
            raise ValueError("evidence_dependencies cannot be empty")

    @property
    def independent_factor_ids(self) -> tuple[str, ...]:
        return tuple(sorted({item.factor_id for item in self.evidence_dependencies}))

    @property
    def target_identifier(self) -> str:
        if isinstance(self.target_id, ForecastTarget):
            return self.target_id.target_id
        return self.target_id

    @property
    def forecast_target(self) -> ForecastTarget | None:
        return self.target_id if isinstance(self.target_id, ForecastTarget) else None

    @property
    def compatibility_warnings(self) -> tuple[str, ...]:
        if isinstance(self.target_id, ForecastTarget):
            return ()
        return (
            "legacy bare target_id lacks ForecastTarget definitions and should be migrated",
        )


@dataclass(frozen=True)
class AnalystPermit:
    level: AnalystPermitLevel
    reasons: tuple[str, ...]
    calibration_gate: CalibrationGateDecision | None = None

    @property
    def permitted(self) -> bool:
        return self.level is not AnalystPermitLevel.DENIED

    @property
    def epistemically_validated(self) -> bool:
        return self.level is AnalystPermitLevel.PERMITTED_CALIBRATED


def assess_analyst_estimate(
    estimate: AnalystEstimate,
    *,
    target_defined: bool,
    target_resolvable: bool,
    calibration_artifact: CalibrationArtifact | None = None,
    minimum_independent_events: int = 100,
) -> AnalystPermit:
    reasons: list[str] = []
    if not target_defined:
        reasons.append("target is not operationally defined")
    if not target_resolvable:
        reasons.append("target lacks an objective resolution rule")
    if reasons:
        return AnalystPermit(AnalystPermitLevel.DENIED, tuple(reasons))

    if estimate.provenance.kind is not EstimateKind.CALIBRATED_MODEL:
        return AnalystPermit(
            AnalystPermitLevel.PERMITTED_UNVALIDATED,
            (
                "format and provenance are disclosed, but predictive validity is unverified",
                *estimate.compatibility_warnings,
            ),
        )
    if calibration_artifact is None:
        return AnalystPermit(
            AnalystPermitLevel.PERMITTED_UNVALIDATED,
            (
                "calibrated_model provenance lacks a CalibrationArtifact",
                *estimate.compatibility_warnings,
            ),
        )
    if estimate.provenance.calibration_artifact_id != calibration_artifact.artifact_id:
        return AnalystPermit(
            AnalystPermitLevel.DENIED,
            ("estimate provenance does not match the supplied CalibrationArtifact",),
        )
    gate = assess_calibration_artifact(
        calibration_artifact,
        minimum_independent_events=minimum_independent_events,
    )
    return AnalystPermit(
        AnalystPermitLevel.PERMITTED_CALIBRATED
        if gate.passed
        else AnalystPermitLevel.PERMITTED_UNVALIDATED,
        (
            "relevant out-of-sample calibration gate passed",
            *estimate.compatibility_warnings,
        )
        if gate.passed
        else (*gate.reasons, *estimate.compatibility_warnings),
        calibration_gate=gate,
    )
