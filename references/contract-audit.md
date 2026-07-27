# Contract audit workflow

Read this file only when the user explicitly asks about a prediction contract, quote reliability,
trade, payoff, mispricing, or arbitrage. The macro workflow in `SKILL.md` remains the default.

## Purpose

Audit a contract as a measurement and, separately, as an executable paper payoff. Treat market
prices as fallible observations shaped by rules, liquidity, access, incentives, risk premia, and
capital constraints. Never assume market efficiency.

## Three contract layers

| Layer | Question | Gate |
|---|---|---|
| L1 evidence | What can the contract observation establish? | Information, resolution, execution, and calibration |
| L2 analyst | Is a provenance-bearing range admissible? | `AnalystEstimate` and `AnalystPermit` |
| L3 decision | Would either side remain positive across the full range? | Executable cash flows and robust paper analysis |

Keep the raw quote, reference-class rate, analyst range, and calibrated estimate visibly separate.
L1 may stop at `market_quote_only` while L2 provides a `permitted_unvalidated` range. L3 is
unavailable when prices, fees, depth, definitions, or settlement terms are inadequate.

## 1. Map and preserve the contract

Record the exact event, horizon, resolution source, invalid policy, and near misses. Compare the
contract with the user's target and state whether it is direct, a close proxy, or a weak proxy.

Capture quote, bid, ask, depth, liquidity, volume, rules, fees, limits, source timestamp,
retrieval timestamp, and raw response with `ImmutableSnapshotStore` or `RecordingHttpClient`.
Identical bodies may be deduplicated, but capture history stays append-only.

## 2. Apply four independent quality gates

Construct `ContractEvidence` and call `assess_contract()`:

```python
from youpu_reckoner import ContractEvidence, Directness, QuoteBasis, assess_contract

assessment = assess_contract(ContractEvidence(
    market_id="example",
    platform="polymarket",
    quote=0.34,
    quote_basis=QuoteBasis.OUTCOME_PRICE,
    bid=0.32,
    ask=0.36,
    directness=Directness.DIRECT,
    resolution_clarity=0.90,
    quote_age_seconds=30,
    bid_depth_usd=2_000,
    ask_depth_usd=1_500,
    fee_schedule_known=True,
))
```

Report separately:

- information: directness, freshness, and target relevance;
- resolution: rule clarity and horizon;
- execution: bid/ask, spread, depth, liquidity, and timestamped fees;
- calibration: matched artifact and out-of-sample uncertainty gate.

Information, resolution, and calibration determine the claim ceiling. Execution determines
tradability. When spread exceeds 20 percentage points, show the bid/ask interval and warn that a
midpoint, last trade, or displayed outcome price is convention-sensitive.

## 3. Check event logic before arithmetic

Compare contracts only after verifying event, horizon, resolution, invalid policy, and
observation-time equivalence. Compute overround only for a proven mutually exclusive and
collectively exhaustive partition. Use executable bid/ask touches, fees, and depth on every leg.
Use Fréchet bounds for intersections and unions, and monotonicity for subset relations. Never
subtract unrelated contract quotes.

## 4. Build the analyst range

Create `AnalystEstimate` with range, optional center, assumptions, sensitivities, reference class,
dependencies, rationale, and provenance. Run `assess_analyst_estimate()`.

Do not describe market quote versus base rate as an edge by itself. Do not call an unvalidated
range calibrated. If the estimate uses a question-first `ForecastTarget`, include its signal and
pathway IDs in the rationale.

## 5. Analyze executable paper payoffs

Use executable prices and timestamped fee schedules to build YES and NO `ContractCashFlow`
objects. Show cash break-even probability, opportunity-cost-adjusted hurdle, maximum loss, time
to resolution, expected-profit bounds across the entire analyst range, and the no-trade zone.

For Polymarket, read `feesEnabled` and per-market `feeSchedule`. Preserve rate, exponent,
`takerOnly`, source, and retrieval time. The platform curve is
`contracts * rate * (p * (1-p)) ** exponent`; keep builder fees separate.

Call `analyze_robust_decision()`. “Robust lower profit” is a maximin bound, not a calibrated
expected value. Disclose fill risk, taxes, platform/legal access, utility, settlement risk, and
correlated existing exposures. Never recommend Kelly sizing, leverage, live order placement, or
represent paper results as personalized financial advice.

If YES and NO both have positive robust lower profit, return `requires_arbitrage_check`; do not
choose a side. Verify synchronized definitions, quotes, fees, quantities, payouts, and depth with
`assess_contract_equivalence()` and `assess_partition()` first.

## Contract audit report

1. Contract target, rule, horizon, invalid policy, and near misses.
2. L1 claim ceiling plus four dimension cards.
3. Reference class and applicability.
4. L2 analyst range, provenance, permit, assumptions, rivals, and falsifiers.
5. L3 YES/NO cash flows, hurdles, full-range payoff bounds, verdict, and caveats.
6. Contradictions, dependence, and unresolved mapping questions.
7. Monitoring and settlement triggers.

Read [decision-and-ledger.md](decision-and-ledger.md) for cash-flow and ledger details,
[methodology.md](methodology.md) for evidence classification, and
[data-sources.md](data-sources.md) for provider limits.
