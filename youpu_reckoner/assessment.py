"""Independent quality gates for market evidence and the claims built from it.

The four dimensions are intentionally separate.  A liquid, cheap contract can still be a
poor measurement of the target; a well-defined contract can still be untradeable.  None of
the scores in this module is an event probability.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Iterable

if TYPE_CHECKING:
    from .signals import EvidenceSignal

from .calibration import CalibrationArtifact, assess_calibration_artifact


class Directness(str, Enum):
    """How closely an observation matches the target event."""

    DIRECT = "direct"
    CLOSE_PROXY = "close_proxy"
    WEAK_PROXY = "weak_proxy"


class QuoteBasis(str, Enum):
    """How the reported point quote was selected from observable market data."""

    MIDPOINT = "midpoint"
    LAST_TRADE = "last_trade"
    OUTCOME_PRICE = "outcome_price"
    EXECUTABLE_BID = "executable_bid"
    EXECUTABLE_ASK = "executable_ask"
    UNKNOWN = "unknown"


class ClaimLevel(str, Enum):
    """Maximum claim strength supported by available evidence."""

    CALIBRATED_PROBABILITY = "calibrated_probability"
    MARKET_QUOTE_ONLY = "market_quote_only"
    DIRECTIONAL_ONLY = "directional_only"
    ABSTAIN = "abstain"


class TradabilityVerdict(str, Enum):
    """Whether a paper payoff calculation has enough execution inputs."""

    EXECUTABLE_AT_TOUCH = "executable_at_touch"
    LIMITED = "limited"
    NOT_ASSESSABLE = "not_assessable"
    NOT_TRADABLE = "not_tradable"


@dataclass(frozen=True)
class ContractEvidence:
    """Raw metadata used to evaluate one binary event contract.

    ``quote`` remains a market quote, not a probability assertion.  The legacy scalar
    calibration fields are accepted for reading older records but never unlock a calibrated
    claim; only a matching, out-of-sample :class:`CalibrationArtifact` can do that.
    """

    market_id: str
    platform: str
    quote: float | None
    bid: float | None = None
    ask: float | None = None
    liquidity_usd: float | None = None
    volume_usd: float | None = None
    directness: Directness = Directness.DIRECT
    resolution_clarity: float = 1.0
    days_to_resolution: int | None = None
    shared_factor: str | None = None
    quote_age_seconds: float | None = None
    bid_depth_usd: float | None = None
    ask_depth_usd: float | None = None
    fee_schedule_known: bool = False
    calibration_artifact: CalibrationArtifact | None = None
    required_calibration_population: str | None = None
    calibration_sample_size: int = 0
    calibration_ece: float | None = None
    quote_basis: QuoteBasis = QuoteBasis.UNKNOWN

    def __post_init__(self) -> None:
        if not isinstance(self.quote_basis, QuoteBasis):
            try:
                object.__setattr__(self, "quote_basis", QuoteBasis(self.quote_basis))
            except (TypeError, ValueError) as exc:
                raise ValueError("quote_basis is not recognized") from exc
        if not self.market_id.strip() or not self.platform.strip():
            raise ValueError("market_id and platform cannot be empty")
        for name in ("quote", "bid", "ask", "calibration_ece"):
            value = getattr(self, name)
            if value is not None and not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be between 0 and 1")
        if not 0.0 <= self.resolution_clarity <= 1.0:
            raise ValueError("resolution_clarity must be between 0 and 1")
        for name in (
            "liquidity_usd",
            "volume_usd",
            "quote_age_seconds",
            "bid_depth_usd",
            "ask_depth_usd",
        ):
            value = getattr(self, name)
            if value is not None and value < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.days_to_resolution is not None and self.days_to_resolution < 0:
            raise ValueError("days_to_resolution cannot be negative")
        if self.calibration_sample_size < 0:
            raise ValueError("calibration_sample_size cannot be negative")
        if self.bid is not None and self.ask is not None and self.bid > self.ask:
            raise ValueError("bid cannot exceed ask")

    @property
    def spread(self) -> float | None:
        if self.bid is None or self.ask is None:
            return None
        return self.ask - self.bid

    @property
    def quote_interval(self) -> tuple[float, float] | None:
        if self.bid is None or self.ask is None:
            return None
        return self.bid, self.ask


@dataclass(frozen=True)
class QualityDimension:
    """A transparent diagnostic score, not forecast confidence."""

    score: int
    grade: str
    warnings: tuple[str, ...]
    blockers: tuple[str, ...]


@dataclass(frozen=True)
class ContractAssessment:
    evidence: ContractEvidence
    information_quality: QualityDimension
    resolution_quality: QualityDimension
    execution_quality: QualityDimension
    calibration_quality: QualityDimension
    claim_ceiling: ClaimLevel
    tradability_verdict: TradabilityVerdict
    # Compatibility summary: the bottleneck among information, resolution, and execution.
    # Calibration is excluded because "not yet validated" is not a market-quality score.
    score: int
    grade: str
    warnings: tuple[str, ...]
    blockers: tuple[str, ...]


@dataclass(frozen=True)
class ClaimDecision:
    level: ClaimLevel
    reasons: tuple[str, ...]


def _grade(score: int) -> str:
    if score >= 85:
        return "A"
    if score >= 70:
        return "B"
    if score >= 55:
        return "C"
    if score >= 40:
        return "D"
    return "F"


def _dimension(
    score: int,
    warnings: list[str],
    blockers: list[str],
) -> QualityDimension:
    bounded = max(0, min(100, score))
    return QualityDimension(bounded, _grade(bounded), tuple(warnings), tuple(blockers))


def _information_quality(evidence: ContractEvidence) -> QualityDimension:
    score = 100
    warnings: list[str] = []
    blockers: list[str] = []
    if evidence.quote is None:
        score = 0
        blockers.append("missing market quote")
    if evidence.directness is Directness.CLOSE_PROXY:
        score -= 30
        warnings.append("contract is a close proxy, not the target event")
    elif evidence.directness is Directness.WEAK_PROXY:
        score -= 55
        warnings.append("contract is a weak proxy and cannot identify target probability")
    if evidence.quote_age_seconds is None:
        score -= 5
        warnings.append("quote age is unavailable")
    elif evidence.quote_age_seconds > 86_400:
        score -= 35
        blockers.append("quote is more than 24 hours old")
    elif evidence.quote_age_seconds > 3_600:
        score -= 15
        warnings.append("quote is more than one hour old")
    spread = evidence.spread
    if spread is not None and spread > 0.20:
        warnings.append(
            "bid/ask spread exceeds 20 percentage points; the "
            f"{evidence.quote_basis.value} point quote is convention-sensitive, so report "
            "the bid/ask interval rather than a single market belief"
        )
    return _dimension(score, warnings, blockers)


def _resolution_quality(evidence: ContractEvidence) -> QualityDimension:
    score = 100
    warnings: list[str] = []
    blockers: list[str] = []
    if evidence.resolution_clarity < 0.5:
        score -= 70
        blockers.append("resolution rule is materially ambiguous")
    elif evidence.resolution_clarity < 0.8:
        score -= 30
        warnings.append("resolution rule requires material judgment")
    if evidence.days_to_resolution is None:
        score -= 5
        warnings.append("forecast horizon unavailable")
    elif evidence.days_to_resolution > 1_095:
        score -= 15
        warnings.append("contract resolves more than three years ahead")
    elif evidence.days_to_resolution > 365:
        score -= 5
        warnings.append("contract resolves more than one year ahead")
    return _dimension(score, warnings, blockers)


def _execution_quality(evidence: ContractEvidence) -> QualityDimension:
    score = 100
    warnings: list[str] = []
    blockers: list[str] = []
    spread = evidence.spread
    if spread is None:
        score -= 35
        warnings.append("executable bid/ask spread unavailable")
    elif spread > 0.20:
        score -= 70
        blockers.append("bid/ask spread exceeds 20 percentage points")
    elif spread > 0.10:
        score -= 35
        warnings.append("bid/ask spread exceeds 10 percentage points")
    elif spread > 0.05:
        score -= 15
        warnings.append("bid/ask spread exceeds 5 percentage points")
    if spread is not None and evidence.quote is not None:
        tail_distance = max(0.01, min(evidence.quote, 1.0 - evidence.quote))
        relative_spread = spread / tail_distance
        if relative_spread > 1.0:
            score -= 40
            blockers.append("spread exceeds 100% of the quote's distance to the nearest tail")
        elif relative_spread > 0.50:
            score -= 20
            warnings.append("spread exceeds 50% of the quote's distance to the nearest tail")
    if evidence.liquidity_usd is None:
        score -= 10
        warnings.append("comparable liquidity measure unavailable")
    elif evidence.liquidity_usd < 10_000:
        score -= 25
        warnings.append("displayed liquidity is below USD 10,000")
    elif evidence.liquidity_usd < 100_000:
        score -= 10
        warnings.append("displayed liquidity is below USD 100,000")
    if evidence.bid_depth_usd is None or evidence.ask_depth_usd is None:
        score -= 20
        warnings.append("two-sided touch depth is unavailable")
    elif min(evidence.bid_depth_usd, evidence.ask_depth_usd) <= 0:
        score -= 60
        blockers.append("no executable two-sided depth at touch")
    if not evidence.fee_schedule_known:
        score -= 15
        warnings.append("timestamped fee schedule is unavailable")
    return _dimension(score, warnings, blockers)


def _calibration_quality(evidence: ContractEvidence) -> QualityDimension:
    warnings: list[str] = []
    blockers: list[str] = []
    if evidence.calibration_sample_size or evidence.calibration_ece is not None:
        warnings.append("legacy scalar calibration fields are informational only")
    if evidence.calibration_artifact is None:
        warnings.append("no relevant out-of-sample calibration artifact")
        return _dimension(0, warnings, blockers)
    if (
        not evidence.required_calibration_population
        or not evidence.required_calibration_population.strip()
    ):
        warnings.append("required calibration population is not declared")
        return _dimension(35, warnings, blockers)
    required = " ".join(evidence.required_calibration_population.casefold().split())
    actual = " ".join(
        evidence.calibration_artifact.calibration_population.casefold().split()
    )
    if required != actual:
        warnings.append("calibration artifact population does not match the target population")
        return _dimension(35, warnings, blockers)
    gate = assess_calibration_artifact(evidence.calibration_artifact)
    if gate.passed:
        return _dimension(100, warnings, blockers)
    warnings.extend(gate.reasons)
    return _dimension(35, warnings, blockers)


def assess_contract(evidence: ContractEvidence) -> ContractAssessment:
    """Assess four independent dimensions and set two separate output gates."""

    information = _information_quality(evidence)
    resolution = _resolution_quality(evidence)
    execution = _execution_quality(evidence)
    calibration = _calibration_quality(evidence)

    if information.blockers or resolution.blockers:
        ceiling = ClaimLevel.ABSTAIN
    elif evidence.directness is not Directness.DIRECT:
        ceiling = ClaimLevel.DIRECTIONAL_ONLY
    elif (
        calibration.score == 100
        and information.score >= 70
        and resolution.score >= 70
    ):
        ceiling = ClaimLevel.CALIBRATED_PROBABILITY
    else:
        ceiling = ClaimLevel.MARKET_QUOTE_ONLY

    if execution.blockers:
        tradability = TradabilityVerdict.NOT_TRADABLE
    elif evidence.bid is None or evidence.ask is None:
        tradability = TradabilityVerdict.NOT_ASSESSABLE
    elif (
        evidence.bid_depth_usd is None
        or evidence.ask_depth_usd is None
        or not evidence.fee_schedule_known
    ):
        tradability = TradabilityVerdict.LIMITED
    elif execution.score < 85:
        tradability = TradabilityVerdict.LIMITED
    else:
        tradability = TradabilityVerdict.EXECUTABLE_AT_TOUCH

    dimensions = (information, resolution, execution, calibration)
    score = min(information.score, resolution.score, execution.score)
    return ContractAssessment(
        evidence=evidence,
        information_quality=information,
        resolution_quality=resolution,
        execution_quality=execution,
        calibration_quality=calibration,
        claim_ceiling=ceiling,
        tradability_verdict=tradability,
        score=score,
        grade=_grade(score),
        warnings=tuple(item for dim in dimensions for item in dim.warnings),
        blockers=tuple(item for dim in dimensions for item in dim.blockers),
    )


def decide_claim_level(
    *,
    target_defined: bool,
    target_resolvable: bool,
    contract_assessments: Iterable[ContractAssessment] = (),
    independent_proxy_factors: int | None = None,
    evidence_signals: Iterable[EvidenceSignal] = (),
) -> ClaimDecision:
    """Choose the maximum defensible level and deduplicate proxy factor families.

    ``independent_proxy_factors`` is retained for older callers.  New callers should supply
    proxy assessments with ``shared_factor`` labels so the count is derived, not asserted.
    """

    if not target_defined:
        return ClaimDecision(ClaimLevel.ABSTAIN, ("target event is not operationally defined",))
    if not target_resolvable:
        return ClaimDecision(ClaimLevel.ABSTAIN, ("target lacks an objective resolution rule",))

    assessments = tuple(contract_assessments)
    direct = tuple(
        item
        for item in assessments
        if item.evidence.directness is Directness.DIRECT
        and item.claim_ceiling is not ClaimLevel.ABSTAIN
    )
    if direct:
        if all(item.claim_ceiling is ClaimLevel.CALIBRATED_PROBABILITY for item in direct):
            return ClaimDecision(
                ClaimLevel.CALIBRATED_PROBABILITY,
                ("all usable direct contracts passed a relevant CalibrationArtifact gate",),
            )
        return ClaimDecision(
            ClaimLevel.MARKET_QUOTE_ONLY,
            ("direct market quote exists but relevant calibration is incomplete",),
        )

    proxy_factors = count_independent_factors((
        *(
            item.evidence.shared_factor
            for item in assessments
            if item.claim_ceiling is ClaimLevel.DIRECTIONAL_ONLY
        ),
        *tuple(evidence_signals),
    ))
    if proxy_factors == 0 and independent_proxy_factors is not None:
        if independent_proxy_factors < 0:
            raise ValueError("independent_proxy_factors cannot be negative")
        proxy_factors = independent_proxy_factors
    if proxy_factors > 0:
        return ClaimDecision(
            ClaimLevel.DIRECTIONAL_ONLY,
            (f"only proxy evidence is available across {proxy_factors} factor family/families",),
        )
    return ClaimDecision(
        ClaimLevel.ABSTAIN,
        ("no usable direct contract or labeled proxy factor is available",),
    )


def count_independent_factors(
    factors: Iterable[str | EvidenceSignal | None],
) -> int:
    """Count normalized factor labels from strings or EvidenceSignal-like objects."""

    normalized: set[str] = set()
    for item in factors:
        factor = getattr(item, "shared_factor", item)
        if factor is None:
            continue
        if not isinstance(factor, str):
            raise TypeError("factor must be a string, EvidenceSignal, or None")
        if factor.strip():
            normalized.add(factor.strip().lower())
    return len(normalized)
