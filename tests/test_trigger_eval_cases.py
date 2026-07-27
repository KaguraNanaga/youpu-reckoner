from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class TriggerEvalCasesTests(unittest.TestCase):
    def test_trigger_corpus_has_positive_negative_and_both_routes(self):
        payload = json.loads(
            (ROOT / "evals" / "trigger_cases.json").read_text(encoding="utf-8")
        )
        self.assertEqual(payload["schema_version"], 1)
        cases = payload["cases"]
        self.assertTrue(any(item["should_trigger"] for item in cases))
        self.assertTrue(any(not item["should_trigger"] for item in cases))
        routes = {
            item.get("expected_workflow")
            for item in cases
            if item["should_trigger"]
        }
        self.assertEqual(routes, {"macro_forecast", "contract_audit"})


if __name__ == "__main__":
    unittest.main()
