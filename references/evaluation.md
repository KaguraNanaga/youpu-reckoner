# Forecast evaluation and calibration-artifact protocol

Use this protocol before describing any market quote or adjustment model as a real-world
probability estimator.

## 1. Freeze the dataset

Collect a predefined target panel rather than only forecasts produced for interesting user
questions. Preserve contract text, event family, rule, invalid policy, quote, bid, ask, depth,
fees, liquidity, source/retrieval times, forecast horizon, provenance, snapshot IDs, and final
status. Keep unresolved, invalid, cancelled, and disputed rows; only resolved binary outcomes are
scored, but all statuses belong in coverage counts.

Repeated timestamps for one event improve time-series resolution but do not create independent
outcomes. Use `ForecastLedger.verify_chain()` and export a manifest before evaluation.

## 2. Split in time

Use a fixed date or rolling origin. Fit recalibration and choose thresholds only on observations
strictly before the test period. Evaluate on later observations. Record the training end, test
start, split-definition hash, and model version. An in-sample reliability diagram is descriptive,
not predictive validation.

If model development repeatedly inspects a test period, that period has become validation data;
reserve a later untouched holdout.

## 3. Match the population

Define calibration population by target domain, platform, horizon bucket, contract type, and—when
supported—liquidity or execution bucket. Report sample sizes before and after each filter. Do not
transfer calibration from sports, elections, or short-duration crypto to geopolitical tail risk
without direct evidence of transportability.

Rare-event estimates may remain unvalidated for years. This is a property of the evidence, not a
reason to weaken the gate.

## 4. Metrics and uncertainty

Report:

- total rows, resolved rows, status distribution, and independent event count;
- Brier score and log loss;
- reliability bins with Wilson intervals;
- expected calibration error (ECE) with a cluster-bootstrap interval;
- Brier skill score against a training-period or external base rate, with interval;
- sharpness separately from calibration;
- logistic recalibration intercept and slope when identifiable.

Cluster bootstrap by `event_family_id` or `forecast_id`. Row-level bootstrap is invalid when one
event appears at multiple checkpoints. State bin definitions and random seed. ECE depends on bin
choices; do not treat it as a universal model constant.

## 5. Baselines

Compare the candidate with the unadjusted market quote and a base-rate forecast fixed without
using test outcomes. Additional frozen baselines may include no-change, majority class, official
consensus, or a simpler model.

When the base rate is calculated from the same test outcomes, label Brier skill
`in_sample_event_rate`; it does not establish prospective improvement. A correction for
favorite–longshot bias or any other suspected bias must beat frozen baselines out of sample.

## 6. CalibrationArtifact

`scripts/evaluate_forecasts.py` can persist an artifact for a fixed-date split. The artifact binds:

- dataset hash and split-definition hash;
- calibration population and model version;
- training-end and test-start timestamps;
- out-of-sample flag;
- report metrics, status coverage, bins, and confidence intervals;
- deterministic artifact ID derived from those fields.

An estimate declaring `calibrated_model` provenance must name the same artifact ID. Do not copy a
passing ID onto a different model, filter, population, or horizon.

## 7. Default release gate

`assess_calibration_artifact()` allows `calibrated_probability` only when all defaults pass:

- evaluation is out of sample;
- at least 100 independent events;
- cluster-bootstrap ECE upper bound is at most 5 percentage points;
- Brier-skill lower bound is above zero against the frozen baseline;
- target information and resolution gates also pass.

These are conservative release defaults, not laws of nature. If a project changes them, version
and justify the policy before evaluating results. A point ECE or scalar sample count entered by
hand can never substitute for the artifact.

## 8. Supported evaluation commands

Use `scripts/evaluate_forecasts.py --help` for exact options. Supported modes include fixed-date
and rolling splits, cluster choice, bootstrap iterations, confidence level, calibration population,
and model version. Fixed-date mode can emit a `CalibrationArtifact`; rolling mode reports fold
behavior and should not be repackaged as a single untouched holdout.
