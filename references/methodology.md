# Evidence and interpretation rubric

Use this rubric when a forecast requires judgment about evidence quality. The values below are
transparent defaults, not empirically learned universal constants.

## Contents

1. Epistemic model
2. Evidence roles
3. Resolution clarity
4. Market microstructure
5. Proxy interpretation
6. Reported insider transactions
7. Positioning data
8. Rare and reflexive events
9. Four independent quality dimensions
10. Contract logic and reference gaps
11. Candidate biases versus learned corrections
12. Event-verification and context feeds

## 1. Epistemic model

A binary contract quote is a transaction price for a contingent payoff. It may be affected by
beliefs, risk preferences, hedging demand, wealth, inventory, fees, capital constraints,
position limits, access restrictions, liquidity, and resolution risk. Refer to it as a market
quote or market-implied price until relevant calibration evidence supports a probability claim.

Public prices can incorporate information quickly without incorporating all information or doing
so without bias. Do not assume weak-, semi-strong-, or strong-form efficiency as a premise.

## 2. Evidence roles

- **Direct contract**: The target and contract have the same event, horizon, threshold, and
  resolution source.
- **Close proxy**: A documented causal or institutional relationship exists, but the payoff does
  not match the target.
- **Weak proxy**: The relationship is broad, unstable, or has many competing explanations.
- **Official measurement**: A primary-source observation, not necessarily a forecast.
- **Base rate**: A historical frequency with an explicit numerator, denominator, inclusion rule,
  and time period.

Do not promote a proxy to direct evidence because its narrative is intuitive.

## 3. Resolution clarity

Use `resolution_clarity` consistently:

- `0.9–1.0`: machine-verifiable threshold or unambiguous named official release;
- `0.8–0.89`: clear official determination with little discretion;
- `0.5–0.79`: material interpretation, source fallback, or boundary ambiguity;
- `<0.5`: subjective label, discretionary adjudication, or unstable definition.

Document the reason for the assigned value. Treat disagreement about what counts as evidence
against clarity, not merely as an editorial issue.

## 4. Market microstructure

Capture both bid and ask. A last trade may be stale or unrepresentative. Volume is cumulative
turnover, not capital currently available at the displayed price. Liquidity fields are not always
comparable across venues. Inspect order-book depth when a decision depends on a large quote.

Discount, but do not silently discard, evidence with wide spreads, low depth, position limits,
restricted participation, large fees, or concentrated ownership. State these limitations.

Microstructure affects two different outputs. Staleness can weaken the informational relevance of
a quote. Spread, executable depth, fees, limits, and funding primarily determine whether a paper
payoff can be evaluated. Do not lower an event probability merely because trading is expensive;
recompute the cash-flow hurdle instead.

## 5. Proxy interpretation

Assign each proxy a shared factor and a rival explanation. Examples:

| Observation | Possible target mechanism | Rival explanations |
|---|---|---|
| Gold rises | safe-haven demand | real yields, USD, central-bank buying, inflation |
| Oil rises | disruption risk | OPEC policy, inventories, demand, weather |
| Defense equities rise | expected security spending | procurement cycles, earnings, fiscal policy |
| VIX rises | near-term risk aversion | monetary policy, earnings, technical deleveraging |
| Currency weakens | country-specific stress | rate differentials, intervention, trade flows |

Do not estimate an event probability from these mappings unless an out-of-sample model validates
the relationship for the same target class and horizon.

## 6. Reported insider transactions

Form 4 and similar filings are public disclosures of transactions by corporate insiders. Once
published, they are not private insider information. Interpret them as delayed behavioral and
ownership observations.

Check transaction code, reporting date versus trade date, Rule 10b5-1 plan status, option
exercise, tax withholding, compensation, diversification, transaction size relative to holdings,
and repeated behavior. Never infer a unique view about firm value from a sale alone.

## 7. Positioning data

CFTC categories describe classes of reportable positions; they do not identify a uniformly
informed "smart money" group. Positions may reflect hedging, market making, spread trades, or
mandates unrelated to a directional forecast. State the category, gross and net measure,
reporting lag, and alternative motives.

## 8. Rare and reflexive events

For rare geopolitical escalations, regime changes, systemic crises, and other reflexive events:

- require an operational definition with exact observation dates, geography, event type,
  measurable threshold, and an occurrence rule;
- avoid borrowing calibration from unrelated domains;
- disclose the weak or absent reference class;
- model narrower precursor events separately;
- prefer scenario ranges or directional conclusions;
- use `abstain` when a probability is not identifiable.

For composite labels such as “extreme weather”, enumerate which hazard types count. A probability
for “at least one event during the horizon” does not identify a likely month or date. Add a
sub-period only when a separate timing model or documented seasonal distribution supports it.

Policy responses and public forecasts may change the event process itself. Treat this as model
uncertainty rather than assuming stationary historical relationships.

## 9. Four independent quality dimensions

`assess_contract()` returns four dimension cards:

| Dimension | Typical inputs | What it controls |
|---|---|---|
| Information | target directness, quote presence, quote age | whether the observation speaks to the target |
| Resolution | wording clarity, authority, horizon, invalid policy | whether the outcome is objectively scorable |
| Execution | bid/ask, spread, liquidity, two-sided touch depth, fee availability | whether a paper trade can be assessed |
| Calibration | matched artifact, independent event count, bootstrap intervals, OOS split | whether a probability interpretation is empirically licensed |

The diagnostic scores are transparent heuristics, not confidence percentages. The claim ceiling
uses information, resolution, and calibration. Tradability uses execution. Report each dimension;
do not hide a failed gate inside an average score.

## 10. Contract logic and reference gaps

Before combining two contracts, normalize event definition, horizon end, resolution source,
invalid policy, and observation timestamp. A mismatch blocks equivalence even if titles look
similar.

Only calculate a multi-outcome overround after proving the outcomes are mutually exclusive and
collectively exhaustive. Midpoint overround is descriptive. An executable arbitrage candidate
requires asks or bids on the correct legs, all entry fees, and positive touch depth for every leg.

For nested events, the subset probability cannot exceed the superset probability. For
intersections and unions without a dependence model, use Fréchet bounds instead of multiplying,
adding, or subtracting point quotes.

A historical rate requires a numerator, denominator, inclusion rule, period, applicability
statement, and uncertainty. The difference between that rate and a market quote is a descriptive
gap—not an edge—until a frozen rule shows out-of-sample payoff improvement after costs.

## 11. Candidate biases versus learned corrections

Favorite–longshot bias, optimism, manipulation, restricted access, and risk premia are hypotheses
to test, not platform-wide adjustment constants. Bias magnitude can vary by domain, price bucket,
horizon, venue, era, and liquidity. Record the unadjusted quote first.

Apply a correction only when its versioned model has a relevant time-based holdout, cluster-aware
uncertainty, a base-rate comparison, and a matching `CalibrationArtifact`. Otherwise list the bias
as a sensitivity or rival explanation. Never apply a generic “tail discount” by intuition.

## 12. Event-verification and context feeds

OFAC, NASA FIRMS, GDELT, and ReliefWeb add useful observations but do not share one statistical
meaning:

| Source | What is observed | What it cannot establish alone |
|---|---|---|
| OFAC | Current official designation and program membership | Unannounced policy intent or future escalation probability |
| NASA FIRMS | Sensor-detected thermal anomaly at a place and time | Cause, responsible actor, damage, or whether the anomaly is conflict-related |
| GDELT | Monitored media coverage matching a query | Independent event count, ground truth, or public belief probability |
| ReliefWeb | Curated humanitarian reporting and metadata | Complete incident coverage or an unbiased severity sample |

Keep these feeds in separate evidence roles. Cross-source agreement can help verify a specific
observable event, but provider count must not be treated as independent votes. For backtests,
store the retrieval time and raw response because current-list and search APIs may not reproduce
what was available at the forecast timestamp.
