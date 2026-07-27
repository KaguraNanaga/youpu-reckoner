**English** | [中文](README.md)

# 有谱 Reckoner

**有依据的判断，白纸黑字的验证（Forecast on the record）**

有谱 Reckoner is a **question-first** macro and geopolitical forecasting skill. A user does not
need to supply a Polymarket contract. The default workflow operationalizes the event, builds a
reference class, records official, physical, financial, structural, and event signals, and emits a
provenance-bearing range with qualitative pathways and revision triggers. Prediction markets are
optional evidence. Contract rules, books, fees, and payoffs load only for explicit contract or
trading requests.

The Codex skill name is `$youpu-reckoner`; the Python package is `youpu_reckoner`.

## Installation

Repository: <https://github.com/KaguraNanaga/youpu-reckoner>

### Ask an agent to install it (recommended)

For agents that support installing skills from GitHub, paste this instruction directly:

```text
Install and use this skill: https://github.com/KaguraNanaga/youpu-reckoner
```

After installation, start a new task and invoke it with a prompt such as:

```text
Use $youpu-reckoner to assess the probability of a global recession in the next six months.
```

### Manual Codex installation

```bash
git clone https://github.com/KaguraNanaga/youpu-reckoner.git ~/.codex/skills/youpu-reckoner
```

Then reopen Codex or start a new task and use `$youpu-reckoner`. If `CODEX_HOME` is set, clone to
`$CODEX_HOME/skills/youpu-reckoner` instead.

### Other agents or a local checkout

If an agent expects a local skill directory, replace the target below with the skills directory
documented by that agent:

```bash
git clone https://github.com/KaguraNanaga/youpu-reckoner.git /path/to/your-agent/skills/youpu-reckoner
```

To install only the Python package:

```bash
python3 -m pip install "git+https://github.com/KaguraNanaga/youpu-reckoner.git"
```

Core analysis requires no API key. To inspect or configure enhanced sources such as NASA FIRMS
and EIA, run these commands from the repository:

```bash
python3 scripts/setup_credentials.py --status
python3 scripts/setup_credentials.py
```

## Product language

- **开始研判** starts a new question or an unrecorded working draft.
- **落子并记录** applies only after the user authorizes personal audit logging and the append succeeds.
- **等待应验** marks a recorded forecast that remains pending or disputed.
- **应验复盘** covers resolution, scoring, calibration, and postmortem review.

These labels describe real lifecycle states, not decorative copy. Never call an unpersisted report
“落子”, and never call an unresolved forecast “应验”.

## Architecture

| Layer | Output | Gate |
|---|---|---|
| L1 Evidence | Reference classes and official, physical, financial, structural, event, and optional market signals | Source, direction, ordinal strength, rival, falsifier, and factor deduplication |
| L2 Analyst | Provenance-bearing plausible range, assumptions, sensitivities, rivals, and permit | `AnalystEstimate` + `AnalystPermit` |
| L3 Decision (on request) | YES/NO cash flows, hurdles, full-range payoff bounds, and no-trade zone | Explicit contract intent plus executable prices, costs, and depth |

Execution quality is not epistemic confidence. Fees and funding change payoff hurdles rather than
physical event probabilities. A reference-class gap is descriptive evidence, not an automatic
investment edge.

Claim ceilings are `calibrated_probability`, `market_quote_only`, `directional_only`, and
`abstain`. Only a matched, relevant, out-of-sample `CalibrationArtifact` can unlock the first.
Hand-entered sample-size/ECE scalars cannot. Analyst estimates require a nonzero-width range,
reference class, assumptions, sensitivities, provenance, evidence dependencies, rival
explanations, and falsifiers; an unvalidated model remains labeled `permitted_unvalidated`.

## Implemented modules

- `targets`: natural-language questions, broad/base/narrow definitions, exact observation dates,
  geography, event type, measurable thresholds, occurrence rules, and resolution;
- `signals`: eight evidence channels, ordinal strength, factor labels, qualitative pathways, and
  the default macro report;
- `presentation`: a 10×10 (100-world) icon array, deterministic risk language, pure-SVG share cards,
  standalone HTML, native-browser PNG export, and same-name report writing;
- `assessment`: four quality dimensions, claim ceiling, and separate tradability verdict;
- `snapshots`: immutable content-addressed captures and offline replay;
- `forecast_log`: append-only SQLite events, hash-chain verification, audit/panel separation;
- `panel`: first-seen, +24h, T-180/90/30/7/1, and daily-open checkpoints;
- `calibration`: coverage statuses, clustered bootstrap intervals, sharpness, recalibration, and
  versioned artifacts;
- `bounds`: partition overround, touch/depth arb checks, Fréchet bounds, nesting, and contract
  equivalence;
- `costs`: timestamped fee schedules, settlement and funding cash flows;
- `estimate` and `decision`: auditable analyst ranges and full-range paper payoff analysis.

Pathways are disclosure scaffolding, not probability calculators. No public API combines pathway
intervals into a target probability, and evidence strength is never converted to numeric weights.

Supplementary scope ranges use `ScopeJudgment` and must satisfy broad ≥ base ≥ narrow on both
bounds. Naked prose intervals never reach Markdown, HTML, or SVG. A macro run can write a
same-name offline HTML report beside its Markdown output. On desktop, the first screen places the
conclusion and revision guide on the left and the exportable share card on the right. Narrow
screens stack the card immediately after the conclusion and before the dossier. The card retains
the exact observation period, geography, event type, measurable threshold, occurrence rule,
phrase, interval, 10×10 array, permit state, report hash, and an image-contained disclaimer.
Criterion text wraps in full rather than ending in an ellipsis. Revision indicators stay in the
full HTML dossier. The multi-scope instrument, target, evidence, pathway, trigger, and uncertainty
sections follow below.
The optional read-only index binds only to `127.0.0.1`:

```bash
python3 scripts/serve_reports.py path/to/reports
```

Lifecycle projection ignores late snapshots and keeps disputes in follow-up. Simultaneously
positive YES/NO robust bounds trigger an arbitrage check instead of defaulting to YES. Polymarket
fees consume each market's `rate`, `exponent`, and `takerOnly` parameters.

Personal audit logging is disabled unless the user explicitly authorizes it. Fixed-panel research
is a separate channel. The skill does not place orders, recommend leverage, or output Kelly size.

## Providers and credentials

Providers include Polymarket, Kalshi, FRED, BLS, Eurostat, UCDP, EIA, OFAC, ECB, New York Fed,
UN Comtrade, UNHCR, HDX, NOAA HMS, NASA FIRMS, GDELT, ReliefWeb, Stooq, Yahoo Finance, Deribit,
U.S. Treasury, CFTC, CoinGecko, SEC EDGAR, BIS, World Bank, CNN Fear & Greed, and CME FedWatch.
Retrieval does not establish forecast validity.

Core paths require no API key. Inspect optional credentials only when needed:

```bash
python3 scripts/setup_credentials.py --status
python3 scripts/setup_credentials.py --source firms
```

Never paste a secret into chat or source. The wizard stores it locally with mode `0600`. Prefer
public UCDP downloads, FRED/EIA bulk, UNHCR, HDX, GDELT, and NOAA HMS fallbacks. EIA bulk rejects
downloads above 100 MB by default unless the caller explicitly opts in.

## Longitudinal evaluation

```bash
python3 scripts/sample_market_panel.py --config panel.json --ledger forecasts.sqlite --dry-run
python3 scripts/resolve_forecasts.py --ledger forecasts.sqlite --resolutions resolutions.csv
python3 scripts/export_forecast_log.py --ledger forecasts.sqlite --output-dir export
python3 scripts/evaluate_forecasts.py export/evaluation.csv --split-date 2026-01-01
```

The default artifact release gate requires out-of-sample evaluation, at least 100 independent
events, a cluster-bootstrap ECE upper bound no greater than five percentage points, and a positive
lower confidence bound for Brier skill against a frozen baseline.

Read [`SKILL.md`](SKILL.md), [`references/contract-audit.md`](references/contract-audit.md), [`references/methodology.md`](references/methodology.md),
[`references/evaluation.md`](references/evaluation.md), and
[`references/decision-and-ledger.md`](references/decision-and-ledger.md).

## Test

```bash
python3 -m unittest discover -s tests
```

The repository does not bundle a sufficiently large resolved-market history. Until a particular
domain, horizon, platform, and model version passes relevant out-of-sample validation, most
contract values should remain labeled `market_quote_only`.

[`evals/behavioral_cases.json`](evals/behavioral_cases.json) preserves the contract gates and adds
question-first regressions for Taiwan risk, recession, Hormuz disruption, and energy crisis.
[`evals/trigger_cases.json`](evals/trigger_cases.json) covers macro routing, contract routing, and
non-triggering programming and casual-chat prompts.

## License

MIT © 2026 komako-workshop — see [LICENSE](LICENSE).
