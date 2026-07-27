from __future__ import annotations

import unittest

from youpu_reckoner.costs import (
    ContractSide,
    KalshiFeeSchedule,
    LiquidityRole,
    PolymarketFeeSchedule,
    StaticFeeSchedule,
    build_cash_flow,
    build_polymarket_fee_schedule,
)


class CostTests(unittest.TestCase):
    def test_kalshi_formula_rounds_each_trade_up_to_cent(self):
        schedule = KalshiFeeSchedule()
        self.assertEqual(
            schedule.entry_fee(
                contracts=100,
                price=0.50,
                role=LiquidityRole.TAKER,
            ),
            1.75,
        )
        self.assertEqual(
            schedule.entry_fee(
                contracts=1,
                price=0.01,
                role=LiquidityRole.TAKER,
            ),
            0.01,
        )
        self.assertEqual(
            schedule.entry_fee(
                contracts=100,
                price=0.50,
                role=LiquidityRole.MAKER,
            ),
            0.0,
        )

    def test_polymarket_fee_parameters_are_per_market(self):
        schedule = PolymarketFeeSchedule(fee_rate=0.04)
        self.assertEqual(
            schedule.entry_fee(
                contracts=100,
                price=0.50,
                role=LiquidityRole.TAKER,
            ),
            1.0,
        )

    def test_polymarket_fee_curve_consumes_market_exponent(self):
        schedule = PolymarketFeeSchedule(fee_rate=0.02, exponent=2)
        self.assertEqual(
            schedule.entry_fee(
                contracts=100,
                price=0.50,
                role=LiquidityRole.TAKER,
            ),
            0.125,
        )
        self.assertEqual(
            schedule.entry_fee(
                contracts=100,
                price=0.50,
                role=LiquidityRole.MAKER,
            ),
            0.0,
        )

    def test_polymarket_fee_curve_rejects_missing_shape(self):
        with self.assertRaises(ValueError):
            PolymarketFeeSchedule(fee_rate=0.02, exponent=0)

    def test_polymarket_schedule_builder_rejects_unknown_or_partial_parameters(self):
        with self.assertRaisesRegex(ValueError, "status is unknown"):
            build_polymarket_fee_schedule(
                fees_enabled=None,
                fee_rate=None,
                exponent=None,
                taker_only=None,
                source="market snapshot",
                effective_at="2026-07-27T00:00:00Z",
            )
        with self.assertRaisesRegex(ValueError, "complete fee schedule"):
            build_polymarket_fee_schedule(
                fees_enabled=True,
                fee_rate=0.02,
                exponent=None,
                taker_only=True,
                source="market snapshot",
                effective_at="2026-07-27T00:00:00Z",
            )
        disabled = build_polymarket_fee_schedule(
            fees_enabled=False,
            fee_rate=None,
            exponent=None,
            taker_only=None,
            source="market snapshot",
            effective_at="2026-07-27T00:00:00Z",
        )
        self.assertEqual(
            disabled.entry_fee(
                contracts=100,
                price=0.5,
                role=LiquidityRole.TAKER,
            ),
            0.0,
        )

    def test_cash_flow_reports_break_even_expected_profit_and_delay_hurdle(self):
        flow = build_cash_flow(
            side=ContractSide.YES,
            contracts=100,
            executable_price=0.40,
            fee_schedule=StaticFeeSchedule(fee_per_contract=0.01),
            days_to_resolution=365,
            funding_rate_annual=0.05,
        )
        self.assertEqual(flow.entry_cost, 41.0)
        self.assertEqual(flow.cash_break_even_probability, 0.41)
        self.assertAlmostEqual(flow.expected_profit(0.50), 9.0)
        self.assertAlmostEqual(flow.opportunity_cost_adjusted_hurdle(), 0.4305)
        self.assertGreater(
            flow.opportunity_cost_adjusted_hurdle(extra_delay_days=30),
            flow.opportunity_cost_adjusted_hurdle(),
        )
        lower, upper = flow.expected_profit_bounds(0.35, 0.55)
        self.assertAlmostEqual(lower, -6.0)
        self.assertAlmostEqual(upper, 14.0)


if __name__ == "__main__":
    unittest.main()
