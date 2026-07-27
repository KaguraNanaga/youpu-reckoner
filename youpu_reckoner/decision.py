"""Reference-class gaps and paper-only robust payoff comparisons."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from .assessment import ContractAssessment
from .costs import ContractCashFlow
from .estimate import AnalystEstimate, AnalystPermit


class DecisionVerdict(str, Enum):
    NO_TRADE = "no_trade"
    ROBUST_YES_EDGE = "robust_yes_edge"
    ROBUST_NO_EDGE = "robust_no_edge"
    REQUIRES_ARBITRAGE_CHECK = "requires_arbitrage_check"


@dataclass(frozen=True)
class ReferenceClassGap:
    market_quote: float
    base_rate: float
    percentage_point_gap: float
    odds_ratio: float | None
    base_rate_uncertainty: tuple[float, float] | None
    interpretation: str = "descriptive_gap_not_edge"


@dataclass(frozen=True)
class SidePayoffAnalysis:
    expected_profit_bounds: tuple[float, float]
    robust_lower_expected_profit: float
    central_expected_profit: float | None
    cash_break_even_probability: float
    opportunity_cost_adjusted_hurdle: float
    maximum_loss: float
    days_to_resolution: int


@dataclass(frozen=True)
class RobustDecisionAnalysis:
    mode: str
    verdict: DecisionVerdict
    yes: SidePayoffAnalysis
    no: SidePayoffAnalysis | None
    no_trade_probability_zone: tuple[float, float] | None
    both_sides_robust_positive: bool
    arbitrage_check_required: bool
    consistency_warnings: tuple[str, ...]
    correlated_factor_warnings: tuple[str, ...]
    caveats: tuple[str, ...]


def reference_class_gap(
    *,
    market_quote: float,
    base_rate: float,
    base_rate_uncertainty: tuple[float, float] | None = None,
) -> ReferenceClassGap:
    for name, value in (("market_quote", market_quote), ("base_rate", base_rate)):
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{name} must be between 0 and 1")
    if base_rate_uncertainty is not None:
        lower, upper = base_rate_uncertainty
        if not 0.0 <= lower <= base_rate <= upper <= 1.0:
            raise ValueError("base_rate_uncertainty must contain base_rate")
    odds_ratio = None
    if 0.0 < market_quote < 1.0 and 0.0 < base_rate < 1.0:
        odds_ratio = (market_quote / (1 - market_quote)) / (base_rate / (1 - base_rate))
    return ReferenceClassGap(
        market_quote=market_quote,
        base_rate=base_rate,
        percentage_point_gap=market_quote - base_rate,
        odds_ratio=odds_ratio,
        base_rate_uncertainty=base_rate_uncertainty,
    )


def analyze_robust_decision(
    *,
    estimate: AnalystEstimate,
    permit: AnalystPermit,
    yes_cash_flow: ContractCashFlow,
    no_cash_flow: ContractCashFlow | None = None,
    existing_factor_ids: tuple[str, ...] = (),
    existing_assessments: Iterable[ContractAssessment] = (),
) -> RobustDecisionAnalysis:
    if not permit.permitted:
        raise ValueError("a denied AnalystPermit cannot be used for decision analysis")
    yes = _side_analysis(
        yes_cash_flow,
        lower=estimate.plausible_lower,
        upper=estimate.plausible_upper,
        central=estimate.central_probability,
    )
    no = None
    if no_cash_flow is not None:
        no = _side_analysis(
            no_cash_flow,
            lower=1.0 - estimate.plausible_upper,
            upper=1.0 - estimate.plausible_lower,
            central=(
                1.0 - estimate.central_probability
                if estimate.central_probability is not None
                else None
            ),
        )
    both_sides_positive = (
        no is not None
        and yes.robust_lower_expected_profit > 0
        and no.robust_lower_expected_profit > 0
    )
    if both_sides_positive:
        verdict = DecisionVerdict.REQUIRES_ARBITRAGE_CHECK
    elif yes.robust_lower_expected_profit > 0:
        verdict = DecisionVerdict.ROBUST_YES_EDGE
    elif no is not None and no.robust_lower_expected_profit > 0:
        verdict = DecisionVerdict.ROBUST_NO_EDGE
    else:
        verdict = DecisionVerdict.NO_TRADE

    no_trade_zone = None
    if no is not None:
        lower = 1.0 - no.opportunity_cost_adjusted_hurdle
        upper = yes.opportunity_cost_adjusted_hurdle
        if lower <= upper:
            no_trade_zone = (max(0.0, lower), min(1.0, upper))
    assessment_factors = {
        item.evidence.shared_factor.strip()
        for item in existing_assessments
        if item.evidence.shared_factor and item.evidence.shared_factor.strip()
    }
    known_factors = set(existing_factor_ids) | assessment_factors
    overlaps = sorted(set(estimate.independent_factor_ids) & known_factors)
    warnings = tuple(
        f"existing exposure shares factor {factor_id!r} with this estimate"
        for factor_id in overlaps
    )
    consistency_warnings = (
        (
            "both YES and NO have positive robust lower profit; do not select a side "
            "until assess_contract_equivalence() and assess_partition() verify synchronized "
            "definitions, executable prices, fees, and depth"
        ),
    ) if both_sides_positive else ()
    return RobustDecisionAnalysis(
        mode="paper",
        verdict=verdict,
        yes=yes,
        no=no,
        no_trade_probability_zone=no_trade_zone,
        both_sides_robust_positive=both_sides_positive,
        arbitrage_check_required=both_sides_positive,
        consistency_warnings=consistency_warnings,
        correlated_factor_warnings=warnings,
        caveats=(
            "expected-profit calculations assume linear dollar utility and stated costs",
            "robust lower profit is a maximin bound, not a calibrated expected value",
            "taxes, fill risk, platform access, and legal suitability are not assessed",
        ),
    )


def _side_analysis(
    cash_flow: ContractCashFlow,
    *,
    lower: float,
    upper: float,
    central: float | None,
) -> SidePayoffAnalysis:
    bounds = cash_flow.expected_profit_bounds(lower, upper)
    return SidePayoffAnalysis(
        expected_profit_bounds=bounds,
        robust_lower_expected_profit=bounds[0],
        central_expected_profit=(
            cash_flow.expected_profit(central) if central is not None else None
        ),
        cash_break_even_probability=cash_flow.cash_break_even_probability,
        opportunity_cost_adjusted_hurdle=cash_flow.opportunity_cost_adjusted_hurdle(),
        maximum_loss=cash_flow.maximum_loss,
        days_to_resolution=cash_flow.days_to_resolution,
    )
