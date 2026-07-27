#!/usr/bin/env python3
"""Run 有谱 Reckoner's local first-use credential setup."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from youpu_reckoner.onboarding import (  # noqa: E402
    interactive_terminal_available,
    render_credential_status,
    run_credential_wizard,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Configure optional 有谱 Reckoner API credentials locally.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="Override the credential JSON path.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show configured/missing status without revealing values.",
    )
    parser.add_argument(
        "--source",
        action="append",
        choices=("eia", "firms", "reliefweb", "ucdp", "sec"),
        help="Configure only this optional source; repeat to select more than one.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.status:
        print(render_credential_status(config_path=args.config))
        return 0
    if not interactive_terminal_available():
        print(
            "Interactive setup requires a terminal. Run this command in your local "
            "terminal, or use --status to inspect configuration.",
            file=sys.stderr,
        )
        return 2
    run_credential_wizard(config_path=args.config, selected_sources=args.source)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
