from __future__ import annotations

import csv
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from youpu_reckoner.forecast_log import (
    AuditLoggingDisabled,
    ForecastDefinition,
    ForecastEvent,
    ForecastEventType,
    ForecastLifecycleState,
    ForecastLedger,
    LedgerChannel,
    append_resolution,
    append_revision,
    format_revision_summary,
)


def created_event(channel: LedgerChannel = LedgerChannel.PANEL) -> ForecastEvent:
    definition = ForecastDefinition(
        target_definition="Named release is at least 3.0%",
        resolution_rule="Resolve from the official release",
        invalid_policy="mark invalid if the release is cancelled",
        near_misses=("A revision after the deadline does not count",),
        event_family_id="macro-release",
        claim_level="market_quote_only",
        analyst_estimate={
            "plausible_lower": 0.35,
            "central_probability": 0.45,
            "plausible_upper": 0.55,
        },
        auditable_rationale={"assumptions": ["official calendar is unchanged"]},
    )
    payload = {
        **definition.to_payload(),
        "platform": "example",
        "category": "macro",
    }
    return ForecastEvent(
        event_id="event-created",
        forecast_id="forecast-1",
        run_id="run-1",
        channel=channel,
        event_type=ForecastEventType.FORECAST_CREATED,
        observed_at="2026-07-27T00:00:00Z",
        expected_resolution_at="2026-08-26T00:00:00Z",
        payload=payload,
        skill_version="0.2.0",
    )


class ForecastLedgerTests(unittest.TestCase):
    def test_panel_log_is_append_only_and_hash_chain_verifies(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ledger.sqlite3"
            ledger = ForecastLedger(path)
            first = ledger.append(created_event())
            second = append_resolution(
                ledger,
                forecast_id="forecast-1",
                run_id="resolver-1",
                channel=LedgerChannel.PANEL,
                outcome=1,
                resolved_at="2026-08-26T12:00:00Z",
                source="https://example.test/official",
                skill_version="0.2.0",
            )
            self.assertIsNone(first.previous_hash)
            self.assertEqual(second.previous_hash, first.event_hash)
            self.assertTrue(ledger.verify_chain())
            self.assertEqual(ledger.pending_forecast_ids(), ())
            with sqlite3.connect(path) as connection:
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute("DELETE FROM forecast_events")

    def test_audit_logging_requires_explicit_opt_in(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = ForecastLedger(Path(directory) / "ledger.sqlite3")
            with self.assertRaises(AuditLoggingDisabled):
                ledger.append(created_event(LedgerChannel.AUDIT))
            enabled = ForecastLedger(
                Path(directory) / "audit.sqlite3",
                audit_enabled=True,
            )
            enabled.append(created_event(LedgerChannel.AUDIT))
            self.assertEqual(len(enabled.events(channel=LedgerChannel.AUDIT)), 1)

    def test_exports_canonical_jsonl_manifest_and_resolved_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ledger = ForecastLedger(root / "ledger.sqlite3")
            ledger.append(created_event())
            append_resolution(
                ledger,
                forecast_id="forecast-1",
                run_id="resolver-1",
                channel=LedgerChannel.PANEL,
                outcome=1,
                resolved_at="2026-08-26T12:00:00Z",
                source="official",
                skill_version="0.2.0",
            )
            jsonl = ledger.export_jsonl(root / "ledger.jsonl")
            rows = [json.loads(line) for line in jsonl.read_text().splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[-1]["previous_hash"], rows[0]["event_hash"])

            manifest = ledger.export_manifest(root / "manifest.json")
            manifest_payload = json.loads(manifest.read_text())
            self.assertEqual(manifest_payload["event_count"], 2)
            self.assertEqual(len(manifest_payload["ledger_content_hash"]), 64)

            output = ledger.export_evaluation_csv(root / "resolved.csv")
            with output.open(newline="", encoding="utf-8") as stream:
                exported = tuple(csv.DictReader(stream))
            self.assertEqual(len(exported), 1)
            self.assertEqual(exported[0]["probability"], "0.45")
            self.assertEqual(exported[0]["horizon_days"], "30")

    def test_invalid_event_shapes_are_rejected(self):
        with self.assertRaises(ValueError):
            ForecastDefinition("", "rule", "invalid if unavailable")
        with self.assertRaisesRegex(ValueError, "outcome"):
            ForecastEvent(
                forecast_id="f",
                run_id="r",
                channel=LedgerChannel.PANEL,
                event_type=ForecastEventType.RESOLVED,
                observed_at="2026-01-01T00:00:00Z",
                expected_resolution_at=None,
                payload={"outcome": 2},
                skill_version="v",
            )

    def test_evaluation_export_preserves_unresolved_and_cancelled_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = ForecastLedger(Path(directory) / "ledger.sqlite3")
            ledger.append(created_event())
            second = created_event()
            ledger.append(ForecastEvent(
                **{
                    **second.__dict__,
                    "event_id": "event-created-2",
                    "forecast_id": "forecast-2",
                    "run_id": "run-2",
                }
            ))
            ledger.append(ForecastEvent(
                forecast_id="forecast-2",
                run_id="cancel-2",
                channel=LedgerChannel.PANEL,
                event_type=ForecastEventType.CANCELLED,
                observed_at="2026-08-01T00:00:00Z",
                expected_resolution_at=None,
                payload={"reason": "platform cancelled contract"},
                skill_version="0.2.0",
            ))
            output = ledger.export_evaluation_csv(Path(directory) / "coverage.csv")
            with output.open(newline="", encoding="utf-8") as stream:
                rows = tuple(csv.DictReader(stream))
            self.assertEqual([row["status"] for row in rows], ["unresolved", "cancelled"])
            self.assertEqual(ledger.pending_forecast_ids(), ("forecast-1",))

    def test_late_snapshot_does_not_resurrect_terminal_forecast(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = ForecastLedger(Path(directory) / "ledger.sqlite3")
            ledger.append(created_event())
            append_resolution(
                ledger,
                forecast_id="forecast-1",
                run_id="resolver",
                channel=LedgerChannel.PANEL,
                outcome=1,
                resolved_at="2026-08-26T12:00:00Z",
                source="official",
                skill_version="0.2.0",
            )
            ledger.append(ForecastEvent(
                forecast_id="forecast-1",
                run_id="late-snapshot",
                channel=LedgerChannel.PANEL,
                event_type=ForecastEventType.SNAPSHOT_ADDED,
                observed_at="2026-08-26T12:01:00Z",
                expected_resolution_at=None,
                payload={"snapshot_id": "late-1"},
                skill_version="0.2.0",
            ))
            self.assertEqual(ledger.pending_forecast_ids(), ())
            self.assertEqual(
                ledger.forecast_lifecycle_states()["forecast-1"],
                ForecastLifecycleState.RESOLVED,
            )

    def test_dispute_remains_pending_until_a_final_transition(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = ForecastLedger(Path(directory) / "ledger.sqlite3")
            ledger.append(created_event())
            ledger.append(ForecastEvent(
                forecast_id="forecast-1",
                run_id="challenge",
                channel=LedgerChannel.PANEL,
                event_type=ForecastEventType.DISPUTED,
                observed_at="2026-08-26T12:00:00Z",
                expected_resolution_at=None,
                payload={"reason": "resolution challenged"},
                skill_version="0.2.0",
            ))
            self.assertEqual(ledger.pending_forecast_ids(), ("forecast-1",))
            self.assertEqual(ledger.disputed_forecast_ids(), ("forecast-1",))
            append_resolution(
                ledger,
                forecast_id="forecast-1",
                run_id="final-ruling",
                channel=LedgerChannel.PANEL,
                outcome=0,
                resolved_at="2026-08-27T12:00:00Z",
                source="final official ruling",
                skill_version="0.2.0",
            )
            self.assertEqual(ledger.pending_forecast_ids(), ())
            self.assertEqual(ledger.disputed_forecast_ids(), ())

    def test_dispute_after_resolution_reopens_follow_up(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = ForecastLedger(Path(directory) / "ledger.sqlite3")
            ledger.append(created_event())
            append_resolution(
                ledger,
                forecast_id="forecast-1",
                run_id="initial-ruling",
                channel=LedgerChannel.PANEL,
                outcome=1,
                resolved_at="2026-08-26T12:00:00Z",
                source="initial ruling",
                skill_version="0.2.0",
            )
            ledger.append(ForecastEvent(
                forecast_id="forecast-1",
                run_id="appeal",
                channel=LedgerChannel.PANEL,
                event_type=ForecastEventType.DISPUTED,
                observed_at="2026-08-26T13:00:00Z",
                expected_resolution_at=None,
                payload={"reason": "appeal accepted"},
                skill_version="0.2.0",
            ))
            self.assertEqual(ledger.pending_forecast_ids(), ("forecast-1",))
            self.assertEqual(ledger.disputed_forecast_ids(), ("forecast-1",))

    def test_revision_records_signal_diff_and_preserves_hash_chain(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = ForecastLedger(Path(directory) / "ledger.sqlite3")
            ledger.append(created_event())
            revision = append_revision(
                ledger,
                forecast_id="forecast-1",
                run_id="revision-1",
                channel=LedgerChannel.PANEL,
                observed_at="2026-07-28T00:00:00Z",
                changed_signal_ids=("signal-2", "signal-2", "signal-3"),
                reason="official release changed the evidence",
                old_range=(0.35, 0.55),
                new_range=(0.40, 0.60),
                skill_version="0.3.0",
            )
            self.assertEqual(
                revision.event.payload["changed_signal_ids"],
                ("signal-2", "signal-3"),
            )
            self.assertIn("35.0%–55.0%", format_revision_summary(revision))
            self.assertTrue(ledger.verify_chain())
            with self.assertRaisesRegex(ValueError, "latest recorded"):
                append_revision(
                    ledger,
                    forecast_id="forecast-1",
                    run_id="revision-2",
                    channel=LedgerChannel.PANEL,
                    observed_at="2026-07-29T00:00:00Z",
                    changed_signal_ids=("signal-4",),
                    reason="another change",
                    old_range=(0.35, 0.55),
                    new_range=(0.45, 0.65),
                    skill_version="0.3.0",
                )


if __name__ == "__main__":
    unittest.main()
