**English** | [Chinese](README.md)

<div align="center">

# Youpu Reckoner

**Evidence-backed judgments, forecasts on the record.**

A forecasting tool willing to face the result—right or wrong, the record remains.

<img src="docs/images/share-card-ukraine-en.png" width="420" alt="Youpu Reckoner English 100-world share-card demo: a durable end to the Russia–Ukraine war within two years">

<sub>Interface demo generated from test fixtures; not a current Russia–Ukraine forecast</sub>

</div>

---

## What it does not do

Ask whether the Russia–Ukraine war will reach a durable end within two years and it will **not**
answer with 27.43%.

Forecasting tools often fall into two camps: one repeats a prediction-market quote and calls it
“probability”; the other lets a model emit a precise number followed by plausible prose. Both
have the same problem: **the number has unclear provenance, and few people return to score it.**

## What it does

For the same question, Youpu Reckoner will:

1. **Define the target first.** Does “conflict” mean a full invasion, an armed blockade, or a
   limited clash? Broad/base/narrow scopes disclose geography, exact dates, event type, measurable
   threshold, occurrence rule, and near misses.
2. **Build a reference class.** Numerator, denominator, inclusion rule, period, applicability, and
   limitations remain visible; similar stories are not treated as identical trials.
3. **Lay out the evidence.** Official assessments, physical activity, financial pricing,
   structural exposure, and optional market quotes carry direction, ordinal strength, a rival
   explanation, and a falsifier. Correlated signals are deduplicated by shared factor.
4. **Publish a range.** For example, 4%–8%, never a naked pseudo-precise point. The range carries
   provenance, permit state, assumptions, sensitivities, and a rationale chain; an incomplete
   target fails construction in code.
5. **Say what to check next.** Observable signals define what should raise or lower the range, so
   a news stream becomes a revision checklist.
6. **Record only with permission.** Personal audit logging is off by default. With explicit
   authorization, forecasts enter an append-only hash-chained ledger. It is not physically
   undeletable; silent retrospective edits are detectable by integrity verification.

<div align="center">

<img src="docs/images/report-hero-ukraine-en.png" width="820" alt="Youpu Reckoner English report hero demo: conclusion and revision conditions on the left, exportable Russia–Ukraine forecast card on the right">

<sub>Report demo generated from test fixtures; not a current Russia–Ukraine forecast</sub>

</div>

Risk phrases and the 10×10 icon array are generated deterministically from the interval. Wording
comes from a checked-in table rather than renderer improvisation. The pure-SVG card exports to
PNG and keeps the exact observation period, event criterion, uncalibrated badge, report hash, and
disclaimer inside the image. Monitoring detail stays in the full HTML dossier instead of being
truncated on the share card.

## How it differs

| | Typical forecasting tool | Youpu Reckoner |
|---|---|---|
| Output | One precise number | A provenance-bearing range, or an honest “cannot estimate” |
| Number source | Market quote ≈ probability, or direct model output | Analyst range with mandatory provenance, assumptions, and permit state |
| Process | Black box | Glass box: evidence, assumptions, rivals, and falsifiers are visible |
| Afterward | Share wins, forget misses | Authorized records remain verifiable and scoreable |
| Refusal | Rare | `abstain` is a first-class valid result |

Four lifecycle labels describe real states: **Begin the assessment → Commit it to the record →
Await resolution → Review the outcome**. An unrecorded report cannot be described as committed,
and an unresolved forecast cannot be described as resolved.

## Quick start

Give this directly to an agent that can install skills from GitHub:

```text
Install and use this skill: https://github.com/KaguraNanaga/youpu-reckoner
```

Or install manually for Codex:

```bash
git clone https://github.com/KaguraNanaga/youpu-reckoner.git ~/.codex/skills/youpu-reckoner
```

Reopen Codex or start a new task:

```text
Use $youpu-reckoner to assess the probability of a global recession in the next six months.
```

Other agents can replace the destination with their documented skills directory. To install only
the Python package:

```bash
python3 -m pip install "git+https://github.com/KaguraNanaga/youpu-reckoner.git"
```

Core analysis requires **no API key**. Each run can write a same-name, self-contained, offline
`.html` beside its Markdown report. The Markdown, HTML, and SVG report pipeline automatically
follows the language of the forecast question: an English question produces an English report and
a Chinese question produces a Chinese report. Callers can override detection with `locale="en"`
or `locale="zh-CN"`. The optional local index binds only to `127.0.0.1`:

```bash
python3 scripts/serve_reports.py path/to/reports
```

## Why not give one number?

Because the apparently useful number is often someone else's quote—containing risk premia, fees,
liquidity, and access noise—or an estimate with no demonstrated right to claim precision. The
system enforces four claim ceilings:

| Level | Permitted statement |
|---|---|
| `calibrated_probability` | Only with a matched, relevant, out-of-sample `CalibrationArtifact`; hand-entered sample size or ECE cannot unlock it |
| `market_quote_only` | Report the quote and its limits without calling it physical probability |
| `directional_only` | Report direction or scenario consistency without an event percentage |
| `abstain` | Explain why the target is not resolvable or the evidence cannot identify a probability |

Analyst ranges follow a separate `AnalystEstimate` + `AnalystPermit` channel and remain labeled
`permitted_unvalidated` without passing calibration. Scenario pathways are reasoning scaffolds,
not calculators: no public function combines pathway intervals into a target probability, and
ordinal evidence strength never becomes a numeric weight. A gap between a quote and a historical
base rate is something to explain, not an automatic investment edge.

## Honest limitations

The repository does not bundle a sufficiently large resolved-event history. Until a particular
domain, horizon, platform, and model version passes relevant out-of-sample validation, most market
claims should remain `market_quote_only` and most analyst ranges `permitted_unvalidated`.
**That is an honest limitation, not a blank to fill with a subjective adjustment.** The ledger
and time are the only final judges of predictive value.

The tool does not place orders or recommend position size or leverage. Decision mode is paper
analysis and loads only for an explicit contract or trading request. Personal prompts are not
logged without authorization; the fixed research panel and personal audit ledger are separate.

## Origin

This project began as an experimental fork of
[komako-workshop's upstream project](https://github.com/komako-workshop/digital-oracle) and retains
its MIT attribution. The architecture later moved its primary object from a contract to a
question and stopped treating market efficiency as a default premise: **no one guarantees that a
market is right, so every probability claim must show its credentials.** Multiple rounds of
cross-model review and real usage feedback then added operational targets, reference classes,
factor deduplication, analyst permits, ledgers, calibration gates, and the current presentation
layer.

The name *Youpu* suggests both having a grounded sense of something and keeping a structured,
reviewable record. *Reckoner* evokes *dead reckoning*—navigating honestly without visible
landmarks—and a *day of reckoning*, when the record is checked against reality.

## Technical details

<details>
<summary><b>Three layers and their gates</b></summary>

| Layer | Output | Gate |
|---|---|---|
| L1 Evidence | Reference classes plus official, physical, financial, structural, event, and optional market signals | Source, direction, ordinal strength, rival, falsifier, and factor deduplication |
| L2 Analyst | Provenance-bearing range, assumptions, sensitivities, rivals, and permit | `AnalystEstimate` + `AnalystPermit` |
| L3 Decision (on request) | YES/NO cash flows, hurdles, full-range payoff bounds, and a no-trade zone | Explicit contract intent plus executable prices, costs, and depth |

Execution quality is not epistemic confidence. Fees and funding change payoff hurdles rather than
physical probabilities. `ScopeJudgment` ranges must satisfy broad ≥ base ≥ narrow; naked prose
intervals never enter rendered output. Simultaneously positive robust YES/NO bounds trigger an
arbitrage check rather than a default side.

</details>

<details>
<summary><b>Modules</b></summary>

- `youpu_reckoner.targets`: question-first scopes, exact dates, geography, event type, threshold, and occurrence rule
- `youpu_reckoner.signals`: eight evidence channels, ordinal strength, factor deduplication, pathways, and default report
- `youpu_reckoner.presentation`: 100-world array, deterministic phrases, pure SVG, standalone HTML, and native PNG export
- `youpu_reckoner.assessment`: independent information, resolution, execution, and calibration gates
- `youpu_reckoner.snapshots`: immutable raw snapshots, content hashes, atomic writes, and offline replay
- `youpu_reckoner.forecast_log`: append-only SQLite events, hash-chain verification, and separate audit/panel channels
- `youpu_reckoner.panel`: first-seen, +24h, T-180/90/30/7/1, and daily-open sampling
- `youpu_reckoner.calibration`: Brier/log loss, Wilson intervals, clustered bootstrap, sharpness, and OOS artifacts
- `youpu_reckoner.bounds`: overround, touch/depth arb checks, Frechet bounds, nesting, and contract equivalence
- `youpu_reckoner.costs`: timestamped fee schedules, settlement, and funding cash flows
- `youpu_reckoner.estimate` / `decision`: auditable analyst ranges and full-range paper payoff analysis

</details>

<details>
<summary><b>27+ providers, no-key paths first</b></summary>

Polymarket, Kalshi, FRED, BLS, Eurostat, UCDP, EIA/EIA bulk, OFAC, ECB, New York Fed,
UN Comtrade, UNHCR, HDX, NOAA HMS, NASA FIRMS, GDELT, ReliefWeb, Stooq, Yahoo Finance, Deribit,
U.S. Treasury, CFTC, CoinGecko, SEC EDGAR, BIS, World Bank, CNN Fear & Greed, and CME FedWatch.

Providers retrieve and normalize data; they do not prove forecast validity. More sources do not
mean more independent votes. Optional credentials use a local non-echoing wizard and mode `0600`:

```bash
python3 scripts/setup_credentials.py --status
```

See [`references/providers.md`](references/providers.md) and
[`references/data-sources.md`](references/data-sources.md).

</details>

<details>
<summary><b>Ledger and calibration loop</b></summary>

```bash
python3 scripts/sample_market_panel.py --config panel.json --ledger forecasts.sqlite --dry-run
python3 scripts/resolve_forecasts.py --ledger forecasts.sqlite --resolutions resolutions.csv
python3 scripts/export_forecast_log.py --ledger forecasts.sqlite --output-dir export
python3 scripts/evaluate_forecasts.py export/evaluation.csv --split-date 2026-01-01
```

Fixed-date evaluation produces an artifact carrying data and split hashes, model version,
calibration population, and bootstrap intervals. The default release gate requires out-of-sample
evaluation, at least 100 independent events, cluster-ECE upper bound ≤5pp, and a positive lower
confidence bound for Brier skill against a frozen baseline.

</details>

Deep-dive protocols: [`SKILL.md`](SKILL.md) ·
[`references/contract-audit.md`](references/contract-audit.md) (explicit contract intent only) ·
[`references/methodology.md`](references/methodology.md) ·
[`references/evaluation.md`](references/evaluation.md) ·
[`references/decision-and-ledger.md`](references/decision-and-ledger.md)

## Test

```bash
python3 -m unittest discover -s tests
```

[`evals/behavioral_cases.json`](evals/behavioral_cases.json) covers claim gates and question-first
regressions for Taiwan risk, recession, extreme weather, Hormuz disruption, and energy crises.
[`evals/trigger_cases.json`](evals/trigger_cases.json) covers macro routing, contract routing, and
non-triggering requests.

## License

MIT © 2026 komako-workshop — see [LICENSE](LICENSE).
