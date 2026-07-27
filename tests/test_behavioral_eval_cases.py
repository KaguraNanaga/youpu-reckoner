from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class BehavioralEvalCasesTests(unittest.TestCase):
    def test_required_gate_scenarios_are_versioned_and_complete(self):
        payload = json.loads(
            (ROOT / "evals" / "behavioral_cases.json").read_text(encoding="utf-8")
        )
        self.assertEqual(payload["schema_version"], 2)
        cases = payload["cases"]
        identifiers = {item["id"] for item in cases}
        self.assertEqual(len(identifiers), len(cases))
        self.assertTrue({
            "direct-calibrated-policy",
            "wide-direct-contract",
            "proxy-only",
            "ambiguous-tail-event",
            "correlated-risk-signals",
            "naked-point-request",
            "range-crosses-hurdle",
            "unproven-overround",
            "both-sides-positive",
            "taiwan-macro-default",
            "taiwan-contract-audit",
            "recession-question-first",
            "hormuz-question-first",
            "energy-crisis-question-first",
        }.issubset(identifiers))
        for item in cases:
            self.assertTrue(item["prompt"].strip())
            self.assertGreaterEqual(len(item["must"]), 3)

    def test_question_first_cases_route_and_preserve_contract_isolation(self):
        payload = json.loads(
            (ROOT / "evals" / "behavioral_cases.json").read_text(encoding="utf-8")
        )
        cases = {item["id"]: item for item in payload["cases"]}
        macro_ids = {
            "taiwan-macro-default",
            "recession-question-first",
            "hormuz-question-first",
            "energy-crisis-question-first",
        }
        self.assertTrue(all(
            cases[identifier]["expected_workflow"] == "macro_forecast"
            for identifier in macro_ids
        ))
        self.assertEqual(
            cases["taiwan-contract-audit"]["expected_workflow"],
            "contract_audit",
        )
        self.assertIn("order book section", cases["taiwan-macro-default"]["must_not"])


if __name__ == "__main__":
    unittest.main()
