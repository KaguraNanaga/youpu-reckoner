from __future__ import annotations

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class EvaluateForecastScriptTests(unittest.TestCase):
    def test_time_split_uses_training_base_rate_and_emits_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "forecasts.csv"
            with path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=(
                    "probability", "outcome", "forecast_id", "event_family_id",
                    "resolved_date", "status",
                ))
                writer.writeheader()
                writer.writerows((
                    {"probability": 0.2, "outcome": 0, "forecast_id": "a", "event_family_id": "a", "resolved_date": "2025-01-01", "status": "resolved"},
                    {"probability": 0.8, "outcome": 1, "forecast_id": "b", "event_family_id": "b", "resolved_date": "2025-06-01", "status": "resolved"},
                    {"probability": 0.7, "outcome": 1, "forecast_id": "c", "event_family_id": "c", "resolved_date": "2026-01-01", "status": "resolved"},
                    {"probability": 0.3, "outcome": 0, "forecast_id": "d", "event_family_id": "d", "resolved_date": "2026-06-01", "status": "resolved"},
                ))
            completed = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "evaluate_forecasts.py"),
                    str(path),
                    "--split-date", "2026-01-01",
                    "--population", "macro-30d",
                    "--model-version", "m1",
                    "--bootstrap-iterations", "10",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            payload = json.loads(completed.stdout)
            self.assertEqual(payload["training_base_rate"], 0.5)
            self.assertTrue(payload["calibration_artifact"]["out_of_sample"])
            self.assertEqual(
                payload["test_report"]["base_rate_source"],
                "training_split_event_rate",
            )

    def test_time_split_keeps_unresolved_rows_in_coverage_without_scoring_them(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "forecasts.csv"
            with path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=(
                    "probability", "outcome", "forecast_id", "event_family_id",
                    "observed_at", "resolved_date", "status",
                ))
                writer.writeheader()
                writer.writerows((
                    {"probability": 0.2, "outcome": 0, "forecast_id": "a", "event_family_id": "a", "observed_at": "2025-01-01", "resolved_date": "2025-02-01", "status": "resolved"},
                    {"probability": 0.8, "outcome": 1, "forecast_id": "b", "event_family_id": "b", "observed_at": "2025-03-01", "resolved_date": "2025-04-01", "status": "resolved"},
                    {"probability": 0.7, "outcome": 1, "forecast_id": "c", "event_family_id": "c", "observed_at": "2026-01-01", "resolved_date": "2026-02-01", "status": "resolved"},
                    {"probability": 0.3, "outcome": 0, "forecast_id": "d", "event_family_id": "d", "observed_at": "2026-03-01", "resolved_date": "2026-04-01", "status": "resolved"},
                    {"probability": "", "outcome": "", "forecast_id": "e", "event_family_id": "e", "observed_at": "2026-05-01", "resolved_date": "", "status": "unresolved"},
                ))
            completed = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "evaluate_forecasts.py"),
                    str(path),
                    "--split-date", "2026-01-01",
                    "--bootstrap-iterations", "2",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            payload = json.loads(completed.stdout)
            self.assertEqual(payload["split"]["testing_count"], 3)
            self.assertEqual(payload["test_report"]["total_count"], 3)
            self.assertEqual(payload["test_report"]["count"], 2)
            self.assertIn(["unresolved", 1], payload["test_report"]["status_counts"])


if __name__ == "__main__":
    unittest.main()
