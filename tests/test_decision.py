from __future__ import annotations

import unittest

from youpu_reckoner.assessment import ContractEvidence, Directness, assess_contract
from youpu_reckoner.costs import (
    ContractSide,
    StaticFeeSchedule,
    build_cash_flow,
)
from youpu_reckoner.decision import (
    DecisionVerdict,
    analyze_robust_decision,
    reference_class_gap,
)
from youpu_reckoner.estimate import assess_analyst_estimate
from tests.test_estimate import estimate


class DecisionTests(unittest.TestCase):
    def test_reference_gap_is_descriptive_not_edge(self):
        gap = reference_class_gap(market_quote=0.34, base_rate=0.15)
        self.assertAlmostEqual(gap.percentage_point_gap, 0.19)
        self.assertAlmostEqual(gap.odds_ratio or 0.0, 2.9191919)
        self.assertEqual(gap.interpretation, "descriptive_gap_not_edge")

    def test_robust_decision_defaults_to_no_trade_when_range_crosses_costs(self):
        item = estimate(central=None)
        permit = assess_analyst_estimate(
            item, target_defined=True, target_resolvable=True
        )
        yes = build_cash_flow(
            side=ContractSide.YES,
            contracts=10,
            executable_price=0.40,
            fee_schedule=StaticFeeSchedule(),
        )
        no = build_cash_flow(
            side=ContractSide.NO,
            contracts=10,
            executable_price=0.62,
            fee_schedule=StaticFeeSchedule(),
        )
        result = analyze_robust_decision(
            estimate=item,
            permit=permit,
            yes_cash_flow=yes,
            no_cash_flow=no,
            existing_factor_ids=("direct_event_pricing",),
        )
        self.assertEqual(result.verdict, DecisionVerdict.NO_TRADE)
        self.assertIsNone(result.yes.central_expected_profit)
        self.assertTrue(result.correlated_factor_warnings)

    def test_robust_yes_requires_entire_range_above_costs(self):
        item = estimate(central=0.4)
        permit = assess_analyst_estimate(
            item, target_defined=True, target_resolvable=True
        )
        yes = build_cash_flow(
            side=ContractSide.YES,
            contracts=10,
            executable_price=0.20,
            fee_schedule=StaticFeeSchedule(),
        )
        result = analyze_robust_decision(
            estimate=item,
            permit=permit,
            yes_cash_flow=yes,
        )
        self.assertEqual(result.verdict, DecisionVerdict.ROBUST_YES_EDGE)
        self.assertGreater(result.yes.robust_lower_expected_profit, 0)

    def test_factor_warning_consumes_l1_shared_factor(self):
        item = estimate(central=None)
        permit = assess_analyst_estimate(
            item, target_defined=True, target_resolvable=True
        )
        exposure = assess_contract(ContractEvidence(
            market_id="existing",
            platform="test",
            quote=0.5,
            directness=Directness.CLOSE_PROXY,
            shared_factor="direct_event_pricing",
        ))
        yes = build_cash_flow(
            side=ContractSide.YES,
            contracts=10,
            executable_price=0.40,
            fee_schedule=StaticFeeSchedule(),
        )
        result = analyze_robust_decision(
            estimate=item,
            permit=permit,
            yes_cash_flow=yes,
            existing_assessments=(exposure,),
        )
        self.assertTrue(result.correlated_factor_warnings)

    def test_both_sides_positive_requires_arbitrage_check(self):
        item = estimate(central=0.4)
        permit = assess_analyst_estimate(
            item, target_defined=True, target_resolvable=True
        )
        yes = build_cash_flow(
            side=ContractSide.YES,
            contracts=10,
            executable_price=0.20,
            fee_schedule=StaticFeeSchedule(),
        )
        no = build_cash_flow(
            side=ContractSide.NO,
            contracts=10,
            executable_price=0.20,
            fee_schedule=StaticFeeSchedule(),
        )
        result = analyze_robust_decision(
            estimate=item,
            permit=permit,
            yes_cash_flow=yes,
            no_cash_flow=no,
        )
        self.assertEqual(
            result.verdict,
            DecisionVerdict.REQUIRES_ARBITRAGE_CHECK,
        )
        self.assertTrue(result.both_sides_robust_positive)
        self.assertTrue(result.arbitrage_check_required)
        self.assertIn("assess_partition", " ".join(result.consistency_warnings))


if __name__ == "__main__":
    unittest.main()
