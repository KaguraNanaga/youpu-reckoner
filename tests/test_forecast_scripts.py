from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from youpu_reckoner.forecast_log import (
    ForecastEvent,
    ForecastEventType,
    ForecastLedger,
    LedgerChannel,
)

ROOT = Path(__file__).resolve().parents[1]


class ForecastScriptTests(unittest.TestCase):
    def test_panel_sampler_dry_run_does_not_fetch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "panel.json"
            config.write_text(json.dumps({
                "version": 1,
                "targets": [{
                    "target_id": "example",
                    "platform": "kalshi",
                    "contract_id": "EXAMPLE",
                    "target_definition": "Named event occurs",
                    "resolution_rule": "Official source",
                    "invalid_policy": "invalid if official source is unavailable",
                    "first_seen_at": "2026-01-01T00:00:00Z",
                    "expected_resolution_at": "2026-07-01T00:00:00Z",
                }],
            }))
            completed = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "sample_market_panel.py"),
                    str(config),
                    "--database",
                    str(root / "panel.sqlite3"),
                    "--snapshots",
                    str(root / "snapshots"),
                    "--as-of",
                    "2026-01-02T00:00:00Z",
                    "--dry-run",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn("first_seen", completed.stdout)
            self.assertEqual(ForecastLedger(root / "panel.sqlite3").events(), ())

    def test_resolution_script_lists_disputes_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "ledger.sqlite3"
            ledger = ForecastLedger(database)
            for event_type in (
                ForecastEventType.FORECAST_CREATED,
                ForecastEventType.DISPUTED,
            ):
                ledger.append(ForecastEvent(
                    forecast_id="forecast-1",
                    run_id=event_type.value,
                    channel=LedgerChannel.PANEL,
                    event_type=event_type,
                    observed_at="2026-07-27T00:00:00Z",
                    expected_resolution_at=None,
                    payload={"reason": "challenge"},
                    skill_version="0.2.0",
                ))
            completed = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "resolve_forecasts.py"),
                    str(database),
                    "--list-disputed",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(json.loads(completed.stdout), ["forecast-1"])


if __name__ == "__main__":
    unittest.main()
