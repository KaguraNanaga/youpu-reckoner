from __future__ import annotations

import unittest

from youpu_reckoner.bounds import (
    ContractDefinition,
    OutcomeExecutionQuote,
    assess_contract_equivalence,
    assess_partition,
    assess_subset_relation,
    intersection_bounds,
    union_bounds,
)


class BoundsTests(unittest.TestCase):
    def test_frechet_bounds_have_known_answers(self):
        self.assertAlmostEqual(intersection_bounds(0.7, 0.6).lower, 0.3)
        self.assertEqual(intersection_bounds(0.7, 0.6).upper, 0.6)
        self.assertEqual(union_bounds(0.7, 0.6).lower, 0.7)
        self.assertEqual(union_bounds(0.7, 0.6).upper, 1.0)

    def test_partition_arbitrage_requires_executable_depth(self):
        quotes = (
            OutcomeExecutionQuote("A", bid=0.35, ask=0.36, midpoint=0.355, ask_depth=100),
            OutcomeExecutionQuote("B", bid=0.30, ask=0.31, midpoint=0.305, ask_depth=50),
            OutcomeExecutionQuote("C", bid=0.25, ask=0.26, midpoint=0.255, ask_depth=80),
        )
        result = assess_partition(
            quotes,
            mutually_exclusive=True,
            collectively_exhaustive=True,
        )
        self.assertAlmostEqual(result.buy_all_cost_per_set or 0.0, 0.93)
        self.assertTrue(result.arbitrage_candidate_at_touch)
        self.assertEqual(result.max_executable_sets_at_touch, 50)
        missing_depth = assess_partition(
            tuple(
                OutcomeExecutionQuote(row.outcome_id, row.bid, row.ask, row.midpoint)
                for row in quotes
            ),
            mutually_exclusive=True,
            collectively_exhaustive=True,
        )
        self.assertFalse(missing_depth.arbitrage_candidate_at_touch)

    def test_overround_rejects_unproven_partition(self):
        with self.assertRaises(ValueError):
            assess_partition(
                (
                    OutcomeExecutionQuote("A", 0.4, 0.5),
                    OutcomeExecutionQuote("B", 0.4, 0.5),
                ),
                mutually_exclusive=True,
                collectively_exhaustive=False,
            )

    def test_subset_relation_separates_midpoint_consistency_and_execution(self):
        subset = OutcomeExecutionQuote(
            "by-june", bid=0.62, ask=0.63, midpoint=0.625, bid_depth=20
        )
        superset = OutcomeExecutionQuote(
            "by-december", bid=0.54, ask=0.55, midpoint=0.545, ask_depth=10
        )
        result = assess_subset_relation(subset, superset)
        self.assertFalse(result.consistent_at_midpoint)
        self.assertTrue(result.arbitrage_candidate_at_touch)
        self.assertEqual(result.max_executable_contracts_at_touch, 10)

    def test_contract_equivalence_requires_rules_and_synchronized_quotes(self):
        left = ContractDefinition(
            "a", "1", "Event X occurs", "2026-12-31", "Official X", "refund",
            "2026-07-27T00:00:00Z",
        )
        right = ContractDefinition(
            "b", "2", " event x occurs ", "2026-12-31", "Official X", "refund",
            "2026-07-27T00:00:30Z",
        )
        self.assertTrue(assess_contract_equivalence(left, right).equivalent)
        mismatch = ContractDefinition(
            "b", "2", "Event X occurs", "2026-12-30", "Official X", "void",
            "2026-07-27T00:02:00Z",
        )
        assessment = assess_contract_equivalence(left, mismatch)
        self.assertFalse(assessment.equivalent)
        self.assertIn("invalid_policy", assessment.mismatches)
        self.assertIn("observation_timestamp", assessment.mismatches)


if __name__ == "__main__":
    unittest.main()
