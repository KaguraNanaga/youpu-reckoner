"""Tests for binary forecast scoring and calibration diagnostics."""

from __future__ import annotations

import unittest

from youpu_reckoner.calibration import (
    CalibrationArtifact,
    ForecastObservation,
    assess_calibration_artifact,
    brier_score,
    calibration_report,
    create_calibration_artifact,
    log_loss,
)


class TestForecastObservation(unittest.TestCase):
    def test_validates_probability_and_outcome(self):
        with self.assertRaises(ValueError):
            ForecastObservation(-0.1, 0)
        with self.assertRaises(ValueError):
            ForecastObservation(0.5, 2)


class TestScores(unittest.TestCase):
    def test_perfect_forecasts_have_zero_brier(self):
        rows = (ForecastObservation(0.0, 0), ForecastObservation(1.0, 1))
        self.assertEqual(brier_score(rows), 0.0)

    def test_known_brier_score(self):
        rows = (ForecastObservation(0.8, 1), ForecastObservation(0.3, 0))
        self.assertAlmostEqual(brier_score(rows), 0.065)

    def test_log_loss_is_finite_at_boundaries(self):
        rows = (ForecastObservation(0.0, 0), ForecastObservation(1.0, 1))
        self.assertGreaterEqual(log_loss(rows), 0.0)

    def test_empty_scores_rejected(self):
        with self.assertRaises(ValueError):
            brier_score(())


class TestCalibrationReport(unittest.TestCase):
    def test_well_calibrated_small_example(self):
        rows = (
            ForecastObservation(0.25, 0),
            ForecastObservation(0.25, 0),
            ForecastObservation(0.25, 0),
            ForecastObservation(0.25, 1),
            ForecastObservation(0.75, 1),
            ForecastObservation(0.75, 1),
            ForecastObservation(0.75, 1),
            ForecastObservation(0.75, 0),
        )
        report = calibration_report(rows, bin_count=4)
        self.assertEqual(report.count, 8)
        self.assertAlmostEqual(report.event_rate, 0.5)
        self.assertAlmostEqual(report.base_rate_brier_score, 0.25)
        self.assertIsNotNone(report.brier_skill_score)
        self.assertAlmostEqual(report.expected_calibration_error, 0.0)
        self.assertEqual(len(report.bins), 2)

    def test_non_resolved_rows_affect_coverage_not_scores(self):
        rows = (
            ForecastObservation(0.8, 1, forecast_id="a"),
            ForecastObservation(None, None, forecast_id="b", status="disputed"),
        )
        report = calibration_report(rows)
        self.assertEqual(report.total_count, 2)
        self.assertEqual(report.count, 1)
        self.assertEqual(dict(report.status_counts)["disputed"], 1)
        self.assertAlmostEqual(report.brier_score, 0.04)

    def test_cluster_bootstrap_reports_uncertainty_and_independent_count(self):
        rows = tuple(
            ForecastObservation(
                probability=0.2 if index % 2 == 0 else 0.8,
                outcome=index % 2,
                forecast_id=f"forecast-{index}",
                event_family_id=f"family-{index // 2}",
            )
            for index in range(20)
        )
        report = calibration_report(
            rows,
            bootstrap_iterations=50,
            random_seed=7,
        )
        self.assertEqual(report.independent_event_count, 10)
        self.assertIsNotNone(report.brier_score_interval)
        self.assertIsNotNone(report.expected_calibration_error_interval)
        self.assertGreater(report.sharpness_stddev, 0)

    def test_artifact_gate_rejects_self_declared_or_underpowered_calibration(self):
        rows = tuple(
            ForecastObservation(
                0.2 if index % 2 == 0 else 0.8,
                index % 2,
                forecast_id=f"f-{index}",
                event_family_id=f"family-{index}",
            )
            for index in range(20)
        )
        report = calibration_report(rows, bootstrap_iterations=20)
        artifact = create_calibration_artifact(
            report=report,
            dataset_hash="dataset-hash",
            split_definition_hash="split-hash",
            calibration_population="macro / 30 days / platform",
            model_version="model-1",
            training_end_at="2025-12-31T00:00:00Z",
            test_start_at="2026-01-01T00:00:00Z",
            out_of_sample=False,
        )
        decision = assess_calibration_artifact(
            artifact,
            minimum_independent_events=100,
        )
        self.assertFalse(decision.passed)
        self.assertTrue(any("not out of sample" in reason for reason in decision.reasons))


if __name__ == "__main__":
    unittest.main()
