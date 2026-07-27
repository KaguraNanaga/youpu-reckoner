"""Dependency-free scoring, clustered uncertainty, and calibration artifacts."""

from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Iterable

SCORABLE_STATUS = "resolved"


@dataclass(frozen=True)
class ForecastObservation:
    probability: float | None
    outcome: int | None
    platform: str = ""
    category: str = ""
    horizon_days: int | None = None
    forecast_id: str = ""
    event_family_id: str = ""
    observed_at: str = ""
    resolved_date: str = ""
    status: str = SCORABLE_STATUS

    def __post_init__(self) -> None:
        if self.probability is not None and not 0.0 <= self.probability <= 1.0:
            raise ValueError("probability must be between 0 and 1")
        if self.status == SCORABLE_STATUS and self.outcome not in (0, 1):
            raise ValueError("resolved observations require outcome 0 or 1")
        if self.status != SCORABLE_STATUS and self.outcome not in (None, 0, 1):
            raise ValueError("outcome must be 0, 1, or missing")
        if self.horizon_days is not None and self.horizon_days < 0:
            raise ValueError("horizon_days cannot be negative")


@dataclass(frozen=True)
class ConfidenceInterval:
    lower: float
    upper: float
    confidence_level: float


@dataclass(frozen=True)
class CalibrationBin:
    lower: float
    upper: float
    count: int
    mean_forecast: float
    observed_frequency: float
    observed_frequency_interval: ConfidenceInterval | None = None

    @property
    def absolute_gap(self) -> float:
        return abs(self.mean_forecast - self.observed_frequency)


@dataclass(frozen=True)
class CalibrationReport:
    total_count: int
    count: int
    status_counts: tuple[tuple[str, int], ...]
    independent_event_count: int
    event_rate: float
    brier_score: float
    brier_score_interval: ConfidenceInterval | None
    base_rate: float
    base_rate_source: str
    base_rate_brier_score: float
    brier_skill_score: float | None
    brier_skill_score_interval: ConfidenceInterval | None
    log_loss: float
    expected_calibration_error: float
    expected_calibration_error_interval: ConfidenceInterval | None
    sharpness_stddev: float
    calibration_intercept: float | None
    calibration_slope: float | None
    bins: tuple[CalibrationBin, ...]


@dataclass(frozen=True)
class CalibrationArtifact:
    artifact_id: str
    dataset_hash: str
    split_definition_hash: str
    calibration_population: str
    model_version: str
    training_end_at: str
    test_start_at: str
    generated_at: str
    out_of_sample: bool
    report: CalibrationReport


@dataclass(frozen=True)
class CalibrationGateDecision:
    passed: bool
    reasons: tuple[str, ...]


def _scorable(observations: Iterable[ForecastObservation]) -> tuple[ForecastObservation, ...]:
    return tuple(
        row
        for row in observations
        if row.status == SCORABLE_STATUS
        and row.outcome in (0, 1)
        and row.probability is not None
    )


def brier_score(observations: Iterable[ForecastObservation]) -> float:
    rows = _scorable(observations)
    if not rows:
        raise ValueError("at least one resolved observation is required")
    return sum((float(row.probability) - int(row.outcome)) ** 2 for row in rows) / len(rows)


def log_loss(
    observations: Iterable[ForecastObservation],
    *,
    epsilon: float = 1e-15,
) -> float:
    rows = _scorable(observations)
    if not rows:
        raise ValueError("at least one resolved observation is required")
    if not 0.0 < epsilon < 0.5:
        raise ValueError("epsilon must be between 0 and 0.5")
    total = 0.0
    for row in rows:
        probability = min(1.0 - epsilon, max(epsilon, float(row.probability)))
        outcome = int(row.outcome)
        total -= outcome * math.log(probability)
        total -= (1 - outcome) * math.log(1.0 - probability)
    return total / len(rows)


def calibration_bins(
    observations: Iterable[ForecastObservation],
    *,
    bin_count: int = 10,
    confidence_level: float = 0.95,
) -> tuple[CalibrationBin, ...]:
    rows = _scorable(observations)
    if not rows:
        raise ValueError("at least one resolved observation is required")
    if bin_count <= 0:
        raise ValueError("bin_count must be positive")
    if not 0.0 < confidence_level < 1.0:
        raise ValueError("confidence_level must be between 0 and 1")
    grouped: list[list[ForecastObservation]] = [[] for _ in range(bin_count)]
    for row in rows:
        grouped[min(int(float(row.probability) * bin_count), bin_count - 1)].append(row)
    result: list[CalibrationBin] = []
    for index, group in enumerate(grouped):
        if not group:
            continue
        successes = sum(int(row.outcome) for row in group)
        result.append(
            CalibrationBin(
                lower=index / bin_count,
                upper=(index + 1) / bin_count,
                count=len(group),
                mean_forecast=sum(float(row.probability) for row in group) / len(group),
                observed_frequency=successes / len(group),
                observed_frequency_interval=_wilson_interval(
                    successes, len(group), confidence_level
                ),
            )
        )
    return tuple(result)


def calibration_report(
    observations: Iterable[ForecastObservation],
    *,
    bin_count: int = 10,
    baseline_event_rate: float | None = None,
    baseline_source: str | None = None,
    bootstrap_iterations: int = 0,
    confidence_level: float = 0.95,
    cluster_by: str = "event_family_id",
    random_seed: int = 0,
) -> CalibrationReport:
    all_rows = tuple(observations)
    rows = _scorable(all_rows)
    if not rows:
        raise ValueError("at least one resolved observation is required")
    if baseline_event_rate is not None and not 0.0 <= baseline_event_rate <= 1.0:
        raise ValueError("baseline_event_rate must be between 0 and 1")
    if bootstrap_iterations < 0:
        raise ValueError("bootstrap_iterations cannot be negative")
    event_rate = sum(int(row.outcome) for row in rows) / len(rows)
    base_rate = event_rate if baseline_event_rate is None else baseline_event_rate
    base_source = baseline_source or (
        "in_sample_event_rate" if baseline_event_rate is None else "external_or_training"
    )
    point = _point_report(
        all_rows,
        bin_count=bin_count,
        base_rate=base_rate,
        base_source=base_source,
        confidence_level=confidence_level,
        cluster_by=cluster_by,
    )
    if bootstrap_iterations == 0:
        return point
    clusters = _clusters(rows, cluster_by)
    rng = random.Random(random_seed)
    bootstrap: list[CalibrationReport] = []
    keys = tuple(clusters)
    for _ in range(bootstrap_iterations):
        sampled: list[ForecastObservation] = []
        for key in (rng.choice(keys) for _ in keys):
            sampled.extend(clusters[key])
        bootstrap.append(
            _point_report(
                tuple(sampled),
                bin_count=bin_count,
                base_rate=base_rate,
                base_source=base_source,
                confidence_level=confidence_level,
                cluster_by=cluster_by,
            )
        )
    return CalibrationReport(
        **{
            **asdict(point),
            "brier_score_interval": _percentile_interval(
                [item.brier_score for item in bootstrap], confidence_level
            ),
            "brier_skill_score_interval": _percentile_interval(
                [
                    item.brier_skill_score
                    for item in bootstrap
                    if item.brier_skill_score is not None
                ],
                confidence_level,
            ),
            "expected_calibration_error_interval": _percentile_interval(
                [item.expected_calibration_error for item in bootstrap],
                confidence_level,
            ),
            "bins": point.bins,
            "status_counts": point.status_counts,
        }
    )


def create_calibration_artifact(
    *,
    report: CalibrationReport,
    dataset_hash: str,
    split_definition_hash: str,
    calibration_population: str,
    model_version: str,
    training_end_at: str,
    test_start_at: str,
    out_of_sample: bool,
) -> CalibrationArtifact:
    for name, value in (
        ("dataset_hash", dataset_hash),
        ("split_definition_hash", split_definition_hash),
        ("calibration_population", calibration_population),
        ("model_version", model_version),
        ("training_end_at", training_end_at),
        ("test_start_at", test_start_at),
    ):
        if not value.strip():
            raise ValueError(f"{name} cannot be empty")
    generated = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    body = {
        "dataset_hash": dataset_hash,
        "split_definition_hash": split_definition_hash,
        "calibration_population": calibration_population,
        "model_version": model_version,
        "training_end_at": training_end_at,
        "test_start_at": test_start_at,
        "out_of_sample": out_of_sample,
        "report": asdict(report),
    }
    artifact_id = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return CalibrationArtifact(
        artifact_id=artifact_id,
        generated_at=generated,
        report=report,
        dataset_hash=dataset_hash,
        split_definition_hash=split_definition_hash,
        calibration_population=calibration_population,
        model_version=model_version,
        training_end_at=training_end_at,
        test_start_at=test_start_at,
        out_of_sample=out_of_sample,
    )


def assess_calibration_artifact(
    artifact: CalibrationArtifact,
    *,
    minimum_independent_events: int = 100,
    maximum_ece_upper: float = 0.05,
    minimum_brier_skill_lower: float = 0.0,
) -> CalibrationGateDecision:
    reasons: list[str] = []
    report = artifact.report
    if not artifact.out_of_sample:
        reasons.append("calibration artifact is not out of sample")
    if report.independent_event_count < minimum_independent_events:
        reasons.append("independent event count is below the configured minimum")
    ece_interval = report.expected_calibration_error_interval
    if ece_interval is None:
        reasons.append("cluster-bootstrap ECE interval is unavailable")
    elif ece_interval.upper > maximum_ece_upper:
        reasons.append("ECE upper confidence bound exceeds the configured maximum")
    skill_interval = report.brier_skill_score_interval
    if skill_interval is None:
        reasons.append("Brier skill confidence interval is unavailable")
    elif skill_interval.lower <= minimum_brier_skill_lower:
        reasons.append("Brier skill lower confidence bound does not beat the baseline")
    return CalibrationGateDecision(passed=not reasons, reasons=tuple(reasons))


def observations_hash(observations: Iterable[ForecastObservation]) -> str:
    rows = [asdict(row) for row in observations]
    payload = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _point_report(
    all_rows: tuple[ForecastObservation, ...],
    *,
    bin_count: int,
    base_rate: float,
    base_source: str,
    confidence_level: float,
    cluster_by: str,
) -> CalibrationReport:
    rows = _scorable(all_rows)
    bins = calibration_bins(
        rows, bin_count=bin_count, confidence_level=confidence_level
    )
    ece = sum(item.count * item.absolute_gap for item in bins) / len(rows)
    event_rate = sum(int(row.outcome) for row in rows) / len(rows)
    score = brier_score(rows)
    base_score = sum((base_rate - int(row.outcome)) ** 2 for row in rows) / len(rows)
    skill = 1.0 - score / base_score if base_score > 0.0 else None
    mean_probability = sum(float(row.probability) for row in rows) / len(rows)
    sharpness = math.sqrt(
        sum((float(row.probability) - mean_probability) ** 2 for row in rows) / len(rows)
    )
    intercept, slope = _logistic_recalibration(rows)
    statuses: dict[str, int] = {}
    for row in all_rows:
        statuses[row.status] = statuses.get(row.status, 0) + 1
    return CalibrationReport(
        total_count=len(all_rows),
        count=len(rows),
        status_counts=tuple(sorted(statuses.items())),
        independent_event_count=len(_clusters(rows, cluster_by)),
        event_rate=event_rate,
        brier_score=score,
        brier_score_interval=None,
        base_rate=base_rate,
        base_rate_source=base_source,
        base_rate_brier_score=base_score,
        brier_skill_score=skill,
        brier_skill_score_interval=None,
        log_loss=log_loss(rows),
        expected_calibration_error=ece,
        expected_calibration_error_interval=None,
        sharpness_stddev=sharpness,
        calibration_intercept=intercept,
        calibration_slope=slope,
        bins=bins,
    )


def _clusters(
    rows: tuple[ForecastObservation, ...],
    cluster_by: str,
) -> dict[str, tuple[ForecastObservation, ...]]:
    if cluster_by not in {"event_family_id", "forecast_id"}:
        raise ValueError("cluster_by must be event_family_id or forecast_id")
    grouped: dict[str, list[ForecastObservation]] = {}
    for index, row in enumerate(rows):
        key = getattr(row, cluster_by).strip() or row.forecast_id.strip() or f"row-{index}"
        grouped.setdefault(key, []).append(row)
    return {key: tuple(value) for key, value in grouped.items()}


def _logistic_recalibration(
    rows: tuple[ForecastObservation, ...],
) -> tuple[float | None, float | None]:
    outcomes = {int(row.outcome) for row in rows}
    if len(outcomes) < 2:
        return None, None
    epsilon = 1e-6
    x = [
        math.log(
            min(1 - epsilon, max(epsilon, float(row.probability)))
            / (1 - min(1 - epsilon, max(epsilon, float(row.probability))))
        )
        for row in rows
    ]
    y = [int(row.outcome) for row in rows]
    intercept, slope = 0.0, 1.0
    for _ in range(50):
        probabilities = [
            1.0 / (1.0 + math.exp(-max(-35.0, min(35.0, intercept + slope * value))))
            for value in x
        ]
        weights = [max(1e-9, value * (1 - value)) for value in probabilities]
        score_0 = sum(actual - predicted for actual, predicted in zip(y, probabilities))
        score_1 = sum(
            (actual - predicted) * value
            for actual, predicted, value in zip(y, probabilities, x)
        )
        h00 = sum(weights) + 1e-9
        h01 = sum(weight * value for weight, value in zip(weights, x))
        h11 = sum(weight * value * value for weight, value in zip(weights, x)) + 1e-9
        determinant = h00 * h11 - h01 * h01
        if abs(determinant) < 1e-12:
            return None, None
        delta_0 = (score_0 * h11 - score_1 * h01) / determinant
        delta_1 = (score_1 * h00 - score_0 * h01) / determinant
        intercept += delta_0
        slope += delta_1
        if max(abs(delta_0), abs(delta_1)) < 1e-8:
            break
    return intercept, slope


def _wilson_interval(
    successes: int,
    count: int,
    confidence_level: float,
) -> ConfidenceInterval:
    # 1.96 is exact enough for the supported default; other levels use NormalDist.
    from statistics import NormalDist

    z = NormalDist().inv_cdf(0.5 + confidence_level / 2)
    proportion = successes / count
    denominator = 1 + z * z / count
    center = (proportion + z * z / (2 * count)) / denominator
    margin = z * math.sqrt(
        proportion * (1 - proportion) / count + z * z / (4 * count * count)
    ) / denominator
    return ConfidenceInterval(
        lower=max(0.0, center - margin),
        upper=min(1.0, center + margin),
        confidence_level=confidence_level,
    )


def _percentile_interval(
    values: list[float | None],
    confidence_level: float,
) -> ConfidenceInterval | None:
    cleaned = sorted(float(value) for value in values if value is not None)
    if not cleaned:
        return None
    tail = (1.0 - confidence_level) / 2.0
    lower_index = max(0, min(len(cleaned) - 1, int(math.floor(tail * len(cleaned)))))
    upper_index = max(
        0,
        min(len(cleaned) - 1, int(math.ceil((1.0 - tail) * len(cleaned))) - 1),
    )
    return ConfidenceInterval(
        lower=cleaned[lower_index],
        upper=cleaned[upper_index],
        confidence_level=confidence_level,
    )
