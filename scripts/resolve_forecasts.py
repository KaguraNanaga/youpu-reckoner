#!/usr/bin/env python3
"""List pending forecasts or append a resolution-state event without rewriting history."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from youpu_reckoner.forecast_log import (  # noqa: E402
    ForecastEvent,
    ForecastEventType,
    ForecastLedger,
    LedgerChannel,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--list", action="store_true", help="List pending forecast IDs.")
    parser.add_argument(
        "--list-disputed",
        action="store_true",
        help="List only disputed forecasts awaiting a final ruling.",
    )
    parser.add_argument("--forecast-id")
    parser.add_argument(
        "--status",
        choices=("resolved", "invalidated", "disputed", "cancelled"),
    )
    parser.add_argument("--outcome", type=int, choices=(0, 1))
    parser.add_argument("--source")
    parser.add_argument("--reason")
    parser.add_argument("--observed-at", default=_now())
    parser.add_argument("--run-id", default="manual-resolution")
    parser.add_argument("--channel", choices=("audit", "panel"), default="panel")
    parser.add_argument("--skill-version", default="youpu-reckoner")
    parser.add_argument(
        "--enable-audit",
        action="store_true",
        help="Explicitly allow writing an audit-channel event.",
    )
    args = parser.parse_args(argv)

    ledger = ForecastLedger(args.database, audit_enabled=args.enable_audit)
    if args.list_disputed:
        print(json.dumps(ledger.disputed_forecast_ids(), ensure_ascii=False, indent=2))
        return 0
    if args.list or not args.forecast_id:
        print(json.dumps(ledger.pending_forecast_ids(), ensure_ascii=False, indent=2))
        return 0
    if args.status is None:
        parser.error("--status is required when --forecast-id is provided")
    if args.status == "resolved" and args.outcome is None:
        parser.error("--outcome is required for resolved forecasts")
    event_type = ForecastEventType(args.status)
    payload = {
        "resolution_source": args.source,
        "reason": args.reason,
    }
    if event_type is ForecastEventType.RESOLVED:
        payload["outcome"] = args.outcome
    stored = ledger.append(
        ForecastEvent(
            forecast_id=args.forecast_id,
            run_id=args.run_id,
            channel=LedgerChannel(args.channel),
            event_type=event_type,
            observed_at=args.observed_at,
            expected_resolution_at=None,
            payload=payload,
            skill_version=args.skill_version,
        )
    )
    print(json.dumps({"event_id": stored.event.event_id, "event_hash": stored.event_hash}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
