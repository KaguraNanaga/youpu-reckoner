# Decision, snapshot, and forecast-ledger protocol

Use this reference when an analysis goes beyond reporting raw evidence. It defines the boundary
between an analyst estimate, a paper payoff comparison, and data collected for later validation.

## 1. Analyst-estimate schema

An `AnalystEstimate` is admissible only when it records:

- target ID and as-of timestamp;
- plausible lower and upper probabilities, with positive interval width;
- optional central probability inside the interval;
- assumptions and sensitivity cases;
- a `ReferenceClass` with numerator, denominator, inclusion rule, period, applicability, and
  optional uncertainty interval;
- `EvidenceDependency` records with evidence ID, role, factor ID, taxonomy version, source, and
  observation time;
- an `AuditableRationale` listing inputs, transformations, judgment calls, rival explanations,
  and falsifiers;
- `EstimateProvenance` identifying market quote, analyst model, user input, reference class, or
  calibrated model, including source and version.

Formatting discipline does not prove predictive validity. `assess_analyst_estimate()` returns:

- `denied` when target definition or resolution fails, or calibrated provenance conflicts with
  the supplied artifact;
- `permitted_unvalidated` for transparent judgment without a passing matched artifact;
- `permitted_calibrated` only for matching, relevant, out-of-sample validation.

## 2. Reference-class gap

`reference_class_gap()` reports the quote minus base rate in percentage points and, when finite,
an odds ratio. Preserve the base-rate uncertainty interval. Label the result
`descriptive_gap_not_edge`.

A gap can arise from genuine information, selection bias, definition mismatch, horizon mismatch,
regime change, risk preference, fees, restricted access, liquidity, manipulation, or reference-
class error. Do not choose one explanation without evidence.

## 3. Cash-flow construction

Use the actual side and executable entry price. Record contracts, entry fee, possible settlement
fee, payout, days to resolution, funding rate, and funding-rate source. Fee rules must carry a
source and effective timestamp; Polymarket parameters can vary by market.

For Polymarket platform fees, capture `feesEnabled` and the complete per-market `feeSchedule`:

```text
platform_fee = contracts * rate * (price * (1-price)) ** exponent
```

Do not hardcode exponent `1`. Treat the schedule as known only when `rate`, positive `exponent`,
and `takerOnly` are present, or when the market explicitly reports fees disabled. Builder fees
are additive flat-notional fees and must be modeled separately when applicable. Use
`build_polymarket_fee_schedule()` to reject unknown or partial market parameters and require a
source plus effective timestamp.

For a side whose event probability is `p`:

```text
entry_cost = contracts * executable_price + entry_fee
net_payout_if_win = contracts * payout_per_contract - settlement_fee_if_win
profit_if_win = net_payout_if_win - entry_cost
profit_if_lose = -entry_cost
cash_break_even = entry_cost / net_payout_if_win
expected_profit(p) = p * profit_if_win + (1-p) * profit_if_lose
```

The opportunity-cost hurdle compounds the entry cost over the stated resolution delay. Show a
delay sensitivity when adjudication can be postponed. Never call fees or funding a “probability
correction”; they change the payoff threshold.

`vwap_price`, `estimated_slippage`, and `price_impact` are explicit nullable fields. Leaving them
null means they were not measured, not that their value is zero. If order size exceeds supplied
touch depth, do not reuse the best ask as the executable price.

## 4. Robust paper decision

`analyze_robust_decision()` evaluates the entire analyst interval. For YES it uses `[lower,
upper]`; for NO it uses `[1-upper, 1-lower]`. The lower endpoint of expected profit is a maximin
screen, not a posterior expectation.

A robust side exists only when its lower expected-profit bound is positive after stated costs.
Otherwise return `no_trade`. If both contracts are supplied, display the probability region in
which neither side clears its opportunity-cost hurdle. Warn when existing exposures share factor
IDs with estimate evidence.

If both sides have positive robust lower profit, return `requires_arbitrage_check` with
`both_sides_robust_positive=True`. This is a consistency alarm, not yet an arbitrage claim. Require
exact contract equivalence and then run the executable partition check with normalized payouts,
synchronized bid/ask, fees, and depth.

This module is paper-only. It does not assess fill slippage beyond supplied depth, tax treatment,
counterparty failure, jurisdiction, platform eligibility, legal suitability, nonlinear utility,
portfolio drawdown, or tail dependence. It must not place orders or produce Kelly sizing.

## 5. Immutable snapshots

`ImmutableSnapshotStore` writes schema-v2 metadata plus content-addressed payloads. Each capture
records a normalized request hash, response hash, source, and UTC capture time. Repeated content
can share one payload, but capture metadata is never overwritten. Writes use a temporary file,
atomic rename, and mode `0600`.

`RecordingHttpClient` preserves successful JSON/text responses and exposes snapshot references.
`ReplayHttpClient` reads the latest matching schema-v2 capture and remains compatible with
legacy inline snapshots. A replay miss must fail explicitly rather than fetch current data.

## 6. Forecast-ledger channels

`ForecastLedger` stores immutable append-only events in SQLite with WAL, synchronous `FULL`,
mode `0600`, update/delete rejection triggers, and a hash chain.

- `audit`: optional records created for a user's analysis. Disabled unless constructed with
  `audit_enabled=True` after explicit consent.
- `panel`: a predefined research sample collected independently of an individual user's query.

Event types include `created`, `updated`, `snapshot_added`, `disputed`, `resolved`, `invalidated`,
and `cancelled`. A created forecast fixes target definition, horizon, resolution rule,
model/provenance, snapshot references, and initial forecast. Later changes append events; they do
not rewrite history.

Project lifecycle state from lifecycle events only. Updates and late snapshots leave state
unchanged. A dispute is nonterminal and belongs in the pending-follow-up list; it can reopen a
previous resolution. A later resolution, invalidation, or cancellation closes it. Use
`disputed_forecast_ids()` or `resolve_forecasts.py --list-disputed` for the review queue.

Use `verify_chain()` before evaluation or export. `export_jsonl()` preserves the event stream;
`export_evaluation_csv()` creates the scoring table; `export_manifest()` records database and
export hashes. Do not publish a calibration result without its manifest.

## 7. Fixed market panel

Define `PanelTarget` records before sampling. Required schedule candidates are:

- first observed/listing time;
- listing plus 24 hours;
- T-180, T-90, T-30, T-7, and T-1 days;
- daily observations while open.

`MarketPanelSampler` produces stable forecast IDs and idempotent checkpoints. Preserve unresolved,
invalid, cancelled, and disputed targets. Do not retrospectively exclude hard events or duplicate
one event's daily snapshots as independent outcomes.

Example commands:

```bash
python3 scripts/sample_market_panel.py --config panel.json --ledger forecasts.sqlite --dry-run
python3 scripts/resolve_forecasts.py --ledger forecasts.sqlite --resolutions resolutions.csv
python3 scripts/export_forecast_log.py --ledger forecasts.sqlite --output-dir export
python3 scripts/evaluate_forecasts.py export/evaluation.csv --split-date 2026-01-01
```

Inspect each script's `--help`; do not infer platform access, credentials, or file schemas.

## 8. Publication and terms boundary

The sampler writes locally and has no automatic repository publisher. Before collecting at scale
or distributing any raw market panel, verify each venue's current terms for automated request
frequency, authentication, retention, commercial/research use, raw quote/order-book
redistribution, derived statistics, attribution, and geographic restrictions. Record the terms
URL and review date with the panel configuration.

Publishing the compact ledger of the user's own estimates and a daily manifest can be offered as
a separate, explicit opt-in. Do not publish raw third-party responses, snapshots, credentials, or
personal audit records by default. A local or git hash chain raises the cost of unnoticed edits but
is not external proof of time; use an RFC 3161 or OpenTimestamps anchor only when the user requests
that stronger assurance.
