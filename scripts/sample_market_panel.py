#!/usr/bin/env python3
"""Sample configured Polymarket/Kalshi contracts at fixed predeclared checkpoints."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from youpu_reckoner.forecast_log import ForecastLedger  # noqa: E402
from youpu_reckoner.panel import (  # noqa: E402
    MarketPanelObservation,
    MarketPanelSampler,
    PanelTarget,
)
from youpu_reckoner.providers.kalshi import KalshiProvider  # noqa: E402
from youpu_reckoner.providers.polymarket import PolymarketProvider  # noqa: E402
from youpu_reckoner.snapshots import RecordingHttpClient  # noqa: E402


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load_targets(path: Path) -> tuple[PanelTarget, ...]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, Mapping) or payload.get("version") != 1:
        raise ValueError("panel config must be a version-1 JSON object")
    rows = payload.get("targets")
    if not isinstance(rows, list):
        raise ValueError("panel config requires a targets list")
    return tuple(PanelTarget(**row) for row in rows if isinstance(row, Mapping))


class ProviderFetcher:
    def __init__(self, snapshot_dir: Path):
        self.client = RecordingHttpClient(snapshot_dir)

    def __call__(self, target: PanelTarget) -> MarketPanelObservation:
        start = len(self.client.snapshot_refs)
        if target.platform.casefold() == "kalshi":
            observation = self._kalshi(target)
        elif target.platform.casefold() == "polymarket":
            observation = self._polymarket(target)
        else:
            raise ValueError(f"unsupported panel platform: {target.platform}")
        refs = tuple(
            ref.snapshot_id for ref in self.client.snapshot_refs[start:]
        )
        return MarketPanelObservation(
            **{**asdict(observation), "snapshot_ids": refs}
        )

    def _kalshi(self, target: PanelTarget) -> MarketPanelObservation:
        provider = KalshiProvider(http_client=self.client)
        market = provider.get_market(target.contract_id)
        book = provider.get_order_book(target.contract_id, depth=100)
        return MarketPanelObservation(
            observed_at=_now(),
            quote=market.yes_quote,
            quote_basis=market.yes_quote_basis,
            fees_enabled=None,
            fee_schedule={},
            bid=book.best_yes_bid,
            ask=book.best_yes_ask,
            last=market.last_price,
            liquidity=market.liquidity,
            volume=market.volume,
            snapshot_ids=(),
            order_book={
                "yes_bids": [asdict(level) for level in book.yes_bids],
                "no_bids": [asdict(level) for level in book.no_bids],
            },
            provider_payload=dict(market.raw),
        )

    def _polymarket(self, target: PanelTarget) -> MarketPanelObservation:
        provider = PolymarketProvider(http_client=self.client)
        event = provider.get_event(target.contract_id)
        if event is None:
            raise ValueError(f"Polymarket event not found: {target.contract_id}")
        market = next(
            (item for item in event.markets if item.id == target.market_id),
            None,
        ) if target.market_id else event.primary_market()
        if market is None:
            raise ValueError(f"Polymarket market not found for {target.target_id}")
        token_id = market.token_id_for("yes")
        book = provider.get_order_book(token_id) if token_id else None
        return MarketPanelObservation(
            observed_at=_now(),
            quote=market.yes_quote,
            quote_basis=market.yes_quote_basis,
            fees_enabled=market.fees_enabled,
            fee_schedule=(
                asdict(market.fee_schedule) if market.fee_schedule is not None else {}
            ),
            bid=book.best_bid if book else market.best_bid,
            ask=book.best_ask if book else market.best_ask,
            last=book.last_trade_price if book else market.last_trade_price,
            liquidity=market.liquidity,
            volume=market.volume,
            snapshot_ids=(),
            order_book={
                "bids": [asdict(level) for level in book.bids],
                "asks": [asdict(level) for level in book.asks],
            } if book else {},
            provider_payload=dict(market.raw),
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--snapshots", type=Path, required=True)
    parser.add_argument("--as-of", default=_now())
    parser.add_argument("--skill-version", default="youpu-reckoner")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    targets = _load_targets(args.config)
    ledger = ForecastLedger(args.database)
    sampler = MarketPanelSampler(ledger, skill_version=args.skill_version)
    due = sampler.due(targets, as_of=args.as_of)
    if args.dry_run:
        print(json.dumps([
            {
                "target_id": target.target_id,
                "checkpoint": checkpoint.label,
                "scheduled_at": checkpoint.scheduled_at,
            }
            for target, checkpoint in due
        ], ensure_ascii=False, indent=2))
        return 0
    recorded = sampler.sample_due(
        targets,
        as_of=args.as_of,
        fetch=ProviderFetcher(args.snapshots),
    )
    print(json.dumps({"recorded_forecast_ids": recorded}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
