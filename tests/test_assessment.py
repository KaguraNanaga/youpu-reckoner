"""Tests for deterministic evidence-quality and claim-level gates."""

from __future__ import annotations

import unittest

from youpu_reckoner.assessment import (
    ClaimLevel,
    ContractEvidence,
    Directness,
    QuoteBasis,
    TradabilityVerdict,
    assess_contract,
    count_independent_factors,
    decide_claim_level,
)
from youpu_reckoner.calibration import (
    CalibrationArtifact,
    CalibrationReport,
    ConfidenceInterval,
)


def passing_artifact() -> CalibrationArtifact:
    interval = ConfidenceInterval(0.01, 0.04, 0.95)
    report = CalibrationReport(
        total_count=150,
        count=150,
        status_counts=(("resolved", 150),),
        independent_event_count=120,
        event_rate=0.4,
        brier_score=0.18,
        brier_score_interval=ConfidenceInterval(0.15, 0.21, 0.95),
        base_rate=0.4,
        base_rate_source="training",
        base_rate_brier_score=0.24,
        brier_skill_score=0.25,
        brier_skill_score_interval=ConfidenceInterval(0.05, 0.40, 0.95),
        log_loss=0.55,
        expected_calibration_error=0.025,
        expected_calibration_error_interval=interval,
        sharpness_stddev=0.2,
        calibration_intercept=0.0,
        calibration_slope=1.0,
        bins=(),
    )
    return CalibrationArtifact(
        artifact_id="artifact-1",
        dataset_hash="dataset",
        split_definition_hash="split",
        calibration_population="comparable geopolitical contracts",
        model_version="v1",
        training_end_at="2025-12-31T00:00:00Z",
        test_start_at="2026-01-01T00:00:00Z",
        generated_at="2026-07-01T00:00:00Z",
        out_of_sample=True,
        report=report,
    )


class TestContractEvidence(unittest.TestCase):
    def test_rejects_invalid_quote(self):
        with self.assertRaises(ValueError):
            ContractEvidence("m1", "test", 1.1)

    def test_rejects_crossed_market(self):
        with self.assertRaises(ValueError):
            ContractEvidence("m1", "test", 0.5, bid=0.6, ask=0.4)


class TestAssessContract(unittest.TestCase):
    def test_uncalibrated_direct_contract_is_quote_only(self):
        assessment = assess_contract(ContractEvidence(
            market_id="m1",
            platform="test",
            quote=0.40,
            bid=0.39,
            ask=0.41,
            liquidity_usd=200_000,
            resolution_clarity=0.95,
        ))
        self.assertEqual(assessment.claim_ceiling, ClaimLevel.MARKET_QUOTE_ONLY)
        self.assertIn("calibration", " ".join(assessment.warnings))

    def test_relevant_calibration_allows_probability_claim(self):
        assessment = assess_contract(ContractEvidence(
            market_id="m1",
            platform="test",
            quote=0.40,
            bid=0.39,
            ask=0.41,
            liquidity_usd=200_000,
            resolution_clarity=0.95,
            calibration_artifact=passing_artifact(),
            required_calibration_population="comparable geopolitical contracts",
            days_to_resolution=30,
        ))
        self.assertEqual(
            assessment.claim_ceiling,
            ClaimLevel.CALIBRATED_PROBABILITY,
        )

    def test_proxy_cannot_become_probability(self):
        assessment = assess_contract(ContractEvidence(
            market_id="m1",
            platform="test",
            quote=0.40,
            bid=0.39,
            ask=0.41,
            liquidity_usd=200_000,
            directness=Directness.CLOSE_PROXY,
            calibration_artifact=passing_artifact(),
            required_calibration_population="comparable geopolitical contracts",
        ))
        self.assertEqual(assessment.claim_ceiling, ClaimLevel.DIRECTIONAL_ONLY)

    def test_ambiguous_resolution_forces_abstention(self):
        assessment = assess_contract(ContractEvidence(
            market_id="m1",
            platform="test",
            quote=0.40,
            resolution_clarity=0.3,
        ))
        self.assertEqual(assessment.claim_ceiling, ClaimLevel.ABSTAIN)
        self.assertTrue(assessment.blockers)

    def test_wide_spread_is_explicitly_blocked(self):
        assessment = assess_contract(ContractEvidence(
            market_id="m1",
            platform="test",
            quote=0.35,
            quote_basis=QuoteBasis.MIDPOINT,
            bid=0.20,
            ask=0.50,
            liquidity_usd=5_000,
        ))
        self.assertIn("spread", " ".join(assessment.blockers))
        self.assertLess(assessment.score, 55)
        self.assertEqual(assessment.claim_ceiling, ClaimLevel.MARKET_QUOTE_ONLY)
        self.assertEqual(assessment.tradability_verdict, TradabilityVerdict.NOT_TRADABLE)
        self.assertIn("convention-sensitive", " ".join(
            assessment.information_quality.warnings
        ))
        self.assertEqual(assessment.information_quality.score, 95)
        self.assertEqual(assessment.evidence.quote_interval, (0.20, 0.50))

    def test_legacy_scalar_calibration_cannot_unlock_probability_claim(self):
        assessment = assess_contract(ContractEvidence(
            market_id="m1",
            platform="test",
            quote=0.40,
            bid=0.39,
            ask=0.41,
            calibration_sample_size=10_000,
            calibration_ece=0.001,
        ))
        self.assertEqual(assessment.claim_ceiling, ClaimLevel.MARKET_QUOTE_ONLY)
        self.assertIn("legacy scalar", " ".join(assessment.calibration_quality.warnings))

    def test_artifact_from_wrong_population_cannot_unlock_probability_claim(self):
        assessment = assess_contract(ContractEvidence(
            market_id="m1",
            platform="test",
            quote=0.40,
            calibration_artifact=passing_artifact(),
            required_calibration_population="sports contracts",
        ))
        self.assertEqual(assessment.claim_ceiling, ClaimLevel.MARKET_QUOTE_ONLY)
        self.assertIn("does not match", " ".join(assessment.calibration_quality.warnings))

    def test_execution_gate_is_separate_from_information_claim(self):
        assessment = assess_contract(ContractEvidence(
            market_id="m1",
            platform="test",
            quote=0.40,
            bid=0.39,
            ask=0.41,
            quote_age_seconds=10,
            bid_depth_usd=1_000,
            ask_depth_usd=1_000,
            fee_schedule_known=True,
        ))
        self.assertEqual(assessment.claim_ceiling, ClaimLevel.MARKET_QUOTE_ONLY)
        self.assertEqual(
            assessment.tradability_verdict,
            TradabilityVerdict.EXECUTABLE_AT_TOUCH,
        )

    def test_tail_quote_uses_relative_spread_guard(self):
        assessment = assess_contract(ContractEvidence(
            market_id="tail",
            platform="test",
            quote=0.02,
            bid=0.01,
            ask=0.03,
            quote_age_seconds=10,
            bid_depth_usd=1_000,
            ask_depth_usd=1_000,
            fee_schedule_known=True,
        ))
        self.assertEqual(assessment.tradability_verdict, TradabilityVerdict.LIMITED)
        self.assertIn("50%", " ".join(assessment.execution_quality.warnings))


class TestClaimDecision(unittest.TestCase):
    def test_undefined_world_war_target_abstains(self):
        decision = decide_claim_level(
            target_defined=False,
            target_resolvable=False,
            independent_proxy_factors=5,
        )
        self.assertEqual(decision.level, ClaimLevel.ABSTAIN)

    def test_proxy_only_question_is_directional(self):
        decision = decide_claim_level(
            target_defined=True,
            target_resolvable=True,
            independent_proxy_factors=2,
        )
        self.assertEqual(decision.level, ClaimLevel.DIRECTIONAL_ONLY)

    def test_direct_uncalibrated_contract_is_quote_only(self):
        assessment = assess_contract(ContractEvidence(
            market_id="m1",
            platform="test",
            quote=0.5,
            bid=0.49,
            ask=0.51,
            liquidity_usd=150_000,
        ))
        decision = decide_claim_level(
            target_defined=True,
            target_resolvable=True,
            contract_assessments=(assessment,),
        )
        self.assertEqual(decision.level, ClaimLevel.MARKET_QUOTE_ONLY)

    def test_proxy_factor_count_is_derived_from_assessments(self):
        first = assess_contract(ContractEvidence(
            "p1", "test", 0.5,
            directness=Directness.CLOSE_PROXY,
            shared_factor="global-risk-off",
        ))
        duplicate = assess_contract(ContractEvidence(
            "p2", "test", 0.4,
            directness=Directness.WEAK_PROXY,
            shared_factor=" Global-Risk-Off ",
        ))
        decision = decide_claim_level(
            target_defined=True,
            target_resolvable=True,
            contract_assessments=(first, duplicate),
        )
        self.assertEqual(decision.level, ClaimLevel.DIRECTIONAL_ONLY)
        self.assertIn("1 factor", " ".join(decision.reasons))

    def test_counts_factors_not_tickers(self):
        count = count_independent_factors([
            "global-risk-off",
            " Global-Risk-Off ",
            "credit-stress",
            None,
            "",
        ])
        self.assertEqual(count, 2)


if __name__ == "__main__":
    unittest.main()
