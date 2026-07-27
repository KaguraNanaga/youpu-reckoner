from __future__ import annotations

import subprocess
import sys
import unittest


class MacroImportIsolationTests(unittest.TestCase):
    def test_macro_types_do_not_import_contract_cost_or_decision_modules(self):
        command = (
            "import sys; "
            "from youpu_reckoner.targets import ForecastTarget; "
            "from youpu_reckoner.signals import EvidenceSignal; "
            "assert 'youpu_reckoner.costs' not in sys.modules; "
            "assert 'youpu_reckoner.decision' not in sys.modules"
        )
        completed = subprocess.run(
            [sys.executable, "-c", command],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)


if __name__ == "__main__":
    unittest.main()
