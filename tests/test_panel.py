from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from youpu_reckoner.forecast_log import ForecastLedger
from youpu_reckoner.panel import (
    MarketPanelObservation,
    MarketPanelSampler,
    PanelTarget,
    schedule_checkpoints,
)


def target() -> PanelTarget:
    return PanelTarget(
        target_id="example-contract",
        platform="example",
        contract_id="EXAMPLE-1",
        target_definition="Official release exceeds threshold",
        resolution_rule="Official release at the scheduled date",
        invalid_policy="invalid if the release is cancelled",
        listed_at="2026-01-01T00:00:00Z",
        first_seen_at="2026-01-01T12:00:00Z",
        expected_resolution_at="2026-07-01T00:00:00Z",
        category="macro",
        event_family_id="release-family",
    )


class PanelTests(unittest.TestCase):
    def test_schedule_uses_declared_resolution_and_first_seen(self):
        labels = tuple(
            checkpoint.label
            for checkpoint in schedule_checkpoints(
                target(), as_of="2026-06-25T00:00:00Z"
            )
        )
        self.assertIn("first_seen", labels)
        self.assertIn("listing_plus_24h", labels)
        self.assertIn("t_minus_180d", labels)
        self.assertIn("t_minus_7d", labels)
        self.assertNotIn("t_minus_1d", labels)

    def test_sampler_is_idempotent_by_target_and_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = ForecastLedger(Path(directory) / "panel.sqlite3")
            sampler = MarketPanelSampler(ledger, skill_version="0.2.0")
            calls = 0

            def fetch(_target):
                nonlocal calls
                calls += 1
                return MarketPanelObservation(
                    observed_at="2026-06-25T00:01:00Z",
                    quote=0.45,
                    bid=0.44,
                    ask=0.46,
                    last=0.45,
                    liquidity=10_000,
                    volume=50_000,
                    snapshot_ids=(f"snapshot-{calls}",),
                )

            first = sampler.sample_due(
                (target(),), as_of="2026-06-25T00:00:00Z", fetch=fetch
            )
            second = sampler.sample_due(
                (target(),), as_of="2026-06-25T00:00:00Z", fetch=fetch
            )
            self.assertGreater(len(first), 0)
            self.assertEqual(second, ())
            self.assertEqual(calls, len(first))
            self.assertTrue(ledger.verify_chain())

    def test_open_contract_uses_calendar_schedule(self):
        open_target = PanelTarget(
            target_id="open",
            platform="example",
            contract_id="OPEN",
            target_definition="Named event occurs",
            resolution_rule="Named authority confirms event",
            invalid_policy="invalid if the authority disclaims jurisdiction",
            first_seen_at="2026-07-01T00:00:00Z",
            expected_resolution_at=None,
        )
        checkpoints = schedule_checkpoints(
            open_target,
            as_of="2026-07-03T00:00:00Z",
        )
        self.assertEqual(len(checkpoints), 3)


if __name__ == "__main__":
    unittest.main()
