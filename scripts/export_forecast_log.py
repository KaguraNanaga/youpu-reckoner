#!/usr/bin/env python3
"""Export a forecast ledger to canonical JSONL, manifest, or evaluation CSV."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from youpu_reckoner.forecast_log import ForecastLedger, LedgerChannel  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--format",
        choices=("jsonl", "manifest", "evaluation-csv"),
        required=True,
    )
    parser.add_argument("--channel", choices=("audit", "panel"))
    parser.add_argument("--probability-field", default="central_probability")
    parser.add_argument("--previous-manifest-hash")
    args = parser.parse_args(argv)

    ledger = ForecastLedger(args.database)
    channel = LedgerChannel(args.channel) if args.channel else None
    if args.format == "jsonl":
        ledger.export_jsonl(args.output, channel=channel)
    elif args.format == "manifest":
        ledger.export_manifest(
            args.output,
            previous_manifest_hash=args.previous_manifest_hash,
        )
    else:
        ledger.export_evaluation_csv(
            args.output,
            probability_field=args.probability_field,
            channel=channel,
        )
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
