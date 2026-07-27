"""Deterministic event-contract cash flows and timestamped fee schedules."""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from enum import Enum
from typing import Protocol


class LiquidityRole(str, Enum):
    MAKER = "maker"
    TAKER = "taker"


class ContractSide(str, Enum):
    YES = "yes"
    NO = "no"


class FeeSchedule(Protocol):
    source: str
    effective_at: str | None

    def entry_fee(
        self,
        *,
        contracts: int,
        price: float,
        role: LiquidityRole,
    ) -> float: ...


def _validate_order(contracts: int, price: float) -> None:
    if contracts <= 0:
        raise ValueError("contracts must be positive")
    if not 0.0 <= price <= 1.0:
        raise ValueError("price must be between 0 and 1")


@dataclass(frozen=True)
class KalshiFeeSchedule:
    """Parameterized Kalshi-style fee formula; parameters must be timestamped."""

    taker_rate: float = 0.07
    maker_rate: float = 0.0175
    maker_fee_enabled: bool = False
    source: str = "https://kalshi.com/fee-schedule"
    effective_at: str | None = None

    def entry_fee(
        self,
        *,
        contracts: int,
        price: float,
        role: LiquidityRole,
    ) -> float:
        _validate_order(contracts, price)
        if role is LiquidityRole.MAKER and not self.maker_fee_enabled:
            return 0.0
        rate = self.maker_rate if role is LiquidityRole.MAKER else self.taker_rate
        raw = Decimal(str(rate)) * contracts * Decimal(str(price)) * Decimal(str(1 - price))
        return float((raw * 100).to_integral_value(rounding=ROUND_CEILING) / 100)


@dataclass(frozen=True)
class PolymarketFeeSchedule:
    """Per-market Polymarket fee curve captured from the market's fee schedule."""

    fee_rate: float
    taker_only: bool = True
    exponent: float = 1.0
    source: str = "https://docs.polymarket.com/trading/fees"
    effective_at: str | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.fee_rate) or self.fee_rate < 0:
            raise ValueError("fee_rate cannot be negative")
        if not math.isfinite(self.exponent) or self.exponent <= 0:
            raise ValueError("exponent must be a positive finite number")

    def entry_fee(
        self,
        *,
        contracts: int,
        price: float,
        role: LiquidityRole,
    ) -> float:
        _validate_order(contracts, price)
        if role is LiquidityRole.MAKER and self.taker_only:
            return 0.0
        curve_base = Decimal(str(price)) * Decimal(str(1 - price))
        curve = curve_base ** Decimal(str(self.exponent))
        raw = Decimal(str(contracts)) * Decimal(str(self.fee_rate)) * curve
        return float(raw.quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP))


def build_polymarket_fee_schedule(
    *,
    fees_enabled: bool | None,
    fee_rate: float | None,
    exponent: float | None,
    taker_only: bool | None,
    source: str,
    effective_at: str,
) -> PolymarketFeeSchedule:
    """Build a schedule only from an explicit disabled flag or complete market parameters."""

    if not source.strip() or not effective_at.strip():
        raise ValueError("Polymarket fee parameters require source and effective_at")
    if fees_enabled is False:
        return PolymarketFeeSchedule(
            fee_rate=0.0,
            taker_only=True,
            exponent=1.0,
            source=source,
            effective_at=effective_at,
        )
    if fees_enabled is not True:
        raise ValueError("Polymarket fees_enabled status is unknown")
    if fee_rate is None or exponent is None or taker_only is None:
        raise ValueError("enabled Polymarket market requires a complete fee schedule")
    return PolymarketFeeSchedule(
        fee_rate=fee_rate,
        taker_only=taker_only,
        exponent=exponent,
        source=source,
        effective_at=effective_at,
    )


@dataclass(frozen=True)
class StaticFeeSchedule:
    fee_per_contract: float = 0.0
    source: str = "user_supplied"
    effective_at: str | None = None

    def __post_init__(self) -> None:
        if self.fee_per_contract < 0:
            raise ValueError("fee_per_contract cannot be negative")

    def entry_fee(
        self,
        *,
        contracts: int,
        price: float,
        role: LiquidityRole,
    ) -> float:
        _validate_order(contracts, price)
        return contracts * self.fee_per_contract


@dataclass(frozen=True)
class ContractCashFlow:
    """Cash-flow comparison under linear-dollar utility and stated cost assumptions."""

    side: ContractSide
    contracts: int
    entry_price: float
    entry_fee: float = 0.0
    settlement_fee_if_win: float = 0.0
    payout_per_contract: float = 1.0
    days_to_resolution: int = 0
    funding_rate_annual: float = 0.0
    funding_rate_source: str = "user_supplied"
    vwap_price: float | None = None
    estimated_slippage: float | None = None
    price_impact: float | None = None

    def __post_init__(self) -> None:
        _validate_order(self.contracts, self.entry_price)
        for name in ("entry_fee", "settlement_fee_if_win", "payout_per_contract"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.days_to_resolution < 0:
            raise ValueError("days_to_resolution cannot be negative")
        if self.funding_rate_annual <= -1.0:
            raise ValueError("funding_rate_annual must exceed -1")
        if self.vwap_price is not None and not 0.0 <= self.vwap_price <= 1.0:
            raise ValueError("vwap_price must be between 0 and 1")
        for name in ("estimated_slippage", "price_impact"):
            value = getattr(self, name)
            if value is not None and value < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.net_payout_if_win <= 0:
            raise ValueError("net payout if win must be positive")

    @property
    def entry_cost(self) -> float:
        return self.contracts * self.entry_price + self.entry_fee

    @property
    def net_payout_if_win(self) -> float:
        return self.contracts * self.payout_per_contract - self.settlement_fee_if_win

    @property
    def profit_if_win(self) -> float:
        return self.net_payout_if_win - self.entry_cost

    @property
    def profit_if_lose(self) -> float:
        return -self.entry_cost

    @property
    def maximum_loss(self) -> float:
        return self.entry_cost

    @property
    def cash_break_even_probability(self) -> float:
        """Dollar-expectation break-even under linear utility, before funding cost."""

        return self.entry_cost / self.net_payout_if_win

    def opportunity_cost_adjusted_hurdle(self, *, extra_delay_days: int = 0) -> float:
        if extra_delay_days < 0:
            raise ValueError("extra_delay_days cannot be negative")
        days = self.days_to_resolution + extra_delay_days
        future_cost = self.entry_cost * (1.0 + self.funding_rate_annual) ** (days / 365.0)
        return future_cost / self.net_payout_if_win

    def expected_profit(self, probability_of_side: float) -> float:
        if not 0.0 <= probability_of_side <= 1.0:
            raise ValueError("probability_of_side must be between 0 and 1")
        return (
            probability_of_side * self.profit_if_win
            + (1.0 - probability_of_side) * self.profit_if_lose
        )

    def expected_profit_bounds(
        self,
        probability_lower: float,
        probability_upper: float,
    ) -> tuple[float, float]:
        if not 0.0 <= probability_lower <= probability_upper <= 1.0:
            raise ValueError("probability bounds must satisfy 0 <= lower <= upper <= 1")
        return (
            self.expected_profit(probability_lower),
            self.expected_profit(probability_upper),
        )

    def annualized_return_if_win(self) -> float | None:
        if self.days_to_resolution <= 0 or self.entry_cost <= 0:
            return None
        terminal_multiple = self.net_payout_if_win / self.entry_cost
        if terminal_multiple <= 0:
            return None
        return terminal_multiple ** (365.0 / self.days_to_resolution) - 1.0


def build_cash_flow(
    *,
    side: ContractSide,
    contracts: int,
    executable_price: float,
    fee_schedule: FeeSchedule,
    role: LiquidityRole = LiquidityRole.TAKER,
    settlement_fee_if_win: float = 0.0,
    days_to_resolution: int = 0,
    funding_rate_annual: float = 0.0,
    funding_rate_source: str = "user_supplied",
    vwap_price: float | None = None,
    estimated_slippage: float | None = None,
    price_impact: float | None = None,
) -> ContractCashFlow:
    fee = fee_schedule.entry_fee(
        contracts=contracts,
        price=executable_price,
        role=role,
    )
    return ContractCashFlow(
        side=side,
        contracts=contracts,
        entry_price=executable_price,
        entry_fee=fee,
        settlement_fee_if_win=settlement_fee_if_win,
        days_to_resolution=days_to_resolution,
        funding_rate_annual=funding_rate_annual,
        funding_rate_source=funding_rate_source,
        vwap_price=vwap_price,
        estimated_slippage=estimated_slippage,
        price_impact=price_impact,
    )
