#!/usr/bin/env python3
"""Evaluate resolved forecasts with time splits and clustered uncertainty."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from youpu_reckoner.calibration import (  # noqa: E402
    ForecastObservation,
    calibration_report,
    create_calibration_artifact,
    observations_hash,
)


def _optional_int(value: str | None) -> int | None:
    if value is None or not value.strip():
        return None
    return int(value)


def _optional_outcome(value: str | None) -> int | None:
    if value is None or not value.strip():
        return None
    return int(value)


def _optional_probability(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None
    return float(value)


def read_observations(path: Path) -> tuple[ForecastObservation, ...]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or ())
        if "probability" not in fields:
            raise ValueError("missing required CSV column: probability")
        rows = tuple(
            ForecastObservation(
                probability=_optional_probability(row.get("probability")),
                outcome=_optional_outcome(row.get("outcome")),
                platform=(row.get("platform") or "").strip(),
                category=(row.get("category") or "").strip(),
                horizon_days=_optional_int(row.get("horizon_days")),
                forecast_id=(row.get("forecast_id") or "").strip(),
                event_family_id=(row.get("event_family_id") or "").strip(),
                observed_at=(row.get("observed_at") or "").strip(),
                resolved_date=(row.get("resolved_date") or "").strip(),
                status=(row.get("status") or "resolved").strip().casefold(),
            )
            for row in reader
        )
    if not rows:
        raise ValueError("CSV contains no forecast rows")
    return rows


def _report_dict(
    rows: tuple[ForecastObservation, ...],
    args: argparse.Namespace,
    *,
    baseline_event_rate: float | None = None,
    baseline_source: str | None = None,
) -> dict:
    report = calibration_report(
        rows,
        bin_count=args.bins,
        baseline_event_rate=baseline_event_rate,
        baseline_source=baseline_source,
        bootstrap_iterations=args.bootstrap_iterations,
        confidence_level=args.confidence_level,
        cluster_by=args.cluster_by,
        random_seed=args.random_seed,
    )
    return asdict(report)


def _horizon_bucket(days: int | None) -> str:
    if days is None:
        return "unknown"
    for upper, label in (
        (7, "0000-0007"),
        (30, "0008-0030"),
        (90, "0031-0090"),
        (180, "0091-0180"),
        (365, "0181-0365"),
        (1_095, "0366-1095"),
    ):
        if days <= upper:
            return label
    return "1096-plus"


def _event_rate(rows: tuple[ForecastObservation, ...]) -> float:
    resolved = tuple(row for row in rows if row.status == "resolved" and row.outcome in (0, 1))
    if not resolved:
        raise ValueError("training split contains no resolved forecasts")
    return sum(int(row.outcome) for row in resolved) / len(resolved)


def _split_by_date(
    rows: tuple[ForecastObservation, ...],
    split_date: str,
) -> tuple[
    tuple[ForecastObservation, ...],
    tuple[ForecastObservation, ...],
    tuple[ForecastObservation, ...],
]:
    training: list[ForecastObservation] = []
    testing: list[ForecastObservation] = []
    unassigned: list[ForecastObservation] = []
    for row in rows:
        if row.status == "resolved" and not row.resolved_date:
            raise ValueError("resolved_date is required for resolved time-split rows")
        anchor = row.resolved_date or row.observed_at
        if not anchor:
            unassigned.append(row)
        elif anchor < split_date:
            training.append(row)
        else:
            testing.append(row)
    if not training or not testing:
        raise ValueError("split date must leave non-empty training and testing sets")
    return tuple(training), tuple(testing), tuple(unassigned)


def _split_hash(definition: dict) -> str:
    return hashlib.sha256(
        json.dumps(definition, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _time_split_payload(
    rows: tuple[ForecastObservation, ...],
    split_date: str,
    args: argparse.Namespace,
) -> dict:
    training, testing, unassigned = _split_by_date(rows, split_date)
    baseline = _event_rate(training)
    report = calibration_report(
        testing,
        bin_count=args.bins,
        baseline_event_rate=baseline,
        baseline_source="training_split_event_rate",
        bootstrap_iterations=args.bootstrap_iterations,
        confidence_level=args.confidence_level,
        cluster_by=args.cluster_by,
        random_seed=args.random_seed,
    )
    split_definition = {
        "kind": "fixed_date",
        "split_date": split_date,
        "training_count": len(training),
        "testing_count": len(testing),
        "unassigned_count": len(unassigned),
    }
    artifact = create_calibration_artifact(
        report=report,
        dataset_hash=observations_hash(rows),
        split_definition_hash=_split_hash(split_definition),
        calibration_population=args.population,
        model_version=args.model_version,
        training_end_at=split_date,
        test_start_at=split_date,
        out_of_sample=True,
    )
    return {
        "split": split_definition,
        "training_base_rate": baseline,
        "test_report": asdict(report),
        "calibration_artifact": asdict(artifact),
    }


def _rolling_payload(
    rows: tuple[ForecastObservation, ...],
    folds: int,
    args: argparse.Namespace,
) -> dict:
    resolved = tuple(
        sorted(
            (row for row in rows if row.status == "resolved" and row.outcome in (0, 1)),
            key=lambda row: (row.resolved_date, row.forecast_id),
        )
    )
    if any(not row.resolved_date for row in resolved):
        raise ValueError("resolved_date is required for rolling splits")
    if folds <= 0 or len(resolved) < folds + 1:
        raise ValueError("rolling splits require at least folds + 1 resolved rows")
    initial = max(1, len(resolved) // (folds + 1))
    results: list[dict] = []
    for index in range(folds):
        start = initial * (index + 1)
        end = len(resolved) if index == folds - 1 else min(len(resolved), start + initial)
        training = resolved[:start]
        testing = resolved[start:end]
        if not testing:
            continue
        baseline = _event_rate(training)
        results.append({
            "fold": index + 1,
            "training_count": len(training),
            "testing_count": len(testing),
            "test_start_at": testing[0].resolved_date,
            "training_base_rate": baseline,
            "test_report": _report_dict(
                testing,
                args,
                baseline_event_rate=baseline,
                baseline_source="rolling_training_event_rate",
            ),
        })
    return {"rolling_folds": results}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Calculate scoring, calibration, sharpness, and clustered uncertainty."
    )
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--bins", type=int, default=10)
    parser.add_argument(
        "--group-by",
        choices=("platform", "category", "horizon_bucket"),
    )
    parser.add_argument("--split-date")
    parser.add_argument("--rolling-splits", type=int, default=0)
    parser.add_argument("--bootstrap-iterations", type=int, default=0)
    parser.add_argument("--confidence-level", type=float, default=0.95)
    parser.add_argument(
        "--cluster-by",
        choices=("event_family_id", "forecast_id"),
        default="event_family_id",
    )
    parser.add_argument("--random-seed", type=int, default=0)
    parser.add_argument("--population", default="unspecified")
    parser.add_argument("--model-version", default="unspecified")
    args = parser.parse_args(argv)
    if sum(bool(value) for value in (args.group_by, args.split_date, args.rolling_splits)) > 1:
        parser.error("choose only one of --group-by, --split-date, or --rolling-splits")

    try:
        rows = read_observations(args.csv_path)
        if args.split_date:
            payload = _time_split_payload(rows, args.split_date, args)
        elif args.rolling_splits:
            payload = _rolling_payload(rows, args.rolling_splits, args)
        elif args.group_by is None:
            payload = {"overall": _report_dict(rows, args)}
        else:
            groups: dict[str, list[ForecastObservation]] = {}
            for row in rows:
                key = (
                    _horizon_bucket(row.horizon_days)
                    if args.group_by == "horizon_bucket"
                    else getattr(row, args.group_by) or "(missing)"
                )
                groups.setdefault(key, []).append(row)
            payload = {
                key: _report_dict(tuple(group), args)
                for key, group in sorted(groups.items())
            }
    except (OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
