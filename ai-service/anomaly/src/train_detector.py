"""Train the first PV anomaly detector with a separate chronological holdout."""

from __future__ import annotations

import argparse
import csv
from collections import deque
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from importlib.metadata import version
import json
import math
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from threadpoolctl import threadpool_limits

from prepare_dataset import DATASET_NAME, MODEL_DIR, sha256
from reference_power import WEATHER_FIELDS, fit_reference


PERIODS = ("train", "validation", "test")
FEATURES = ("relative_power_deficit", "mean_relative_power_deficit")
BUNDLE_NAME = "model1_pvdaq2107_v1.joblib"
SUMMARY_NAME = "training_summary.json"


@dataclass(frozen=True)
class Measurement:
    timestamp: datetime
    power_kw: float
    irradiance: float
    temperature: float


def load_periods(
    dataset_path: Path, config: dict, *, selected_periods: tuple[str, ...] = ("train", "validation")
) -> tuple[dict, dict]:
    periods = {
        name: (
            date.fromisoformat(config["periods"][name]["start"]),
            date.fromisoformat(config["periods"][name]["end_exclusive"]),
        )
        for name in PERIODS
    }
    if config["date_basis"] != "site_local_day" or any(
        start >= stop for start, stop in periods.values()
    ) or any(periods[a][1] != periods[b][0] for a, b in zip(PERIODS, PERIODS[1:])):
        raise ValueError("Expected contiguous, ordered local-date partitions")
    if sha256(dataset_path) != config["dataset_sha256"]:
        raise ValueError("The table does not match the SHA-256 recorded in splits.json")

    selected = {name: [] for name in selected_periods}
    counts = dict.fromkeys(PERIODS, 0)
    with dataset_path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            local_day = datetime.fromisoformat(row["interval_start_local"]).date()
            period = next(
                (name for name, (start, stop) in periods.items() if start <= local_day < stop),
                None,
            )
            if period is None:
                raise ValueError(f"Interval outside the declared partitions: {local_day}")
            counts[period] += 1
            # A period outside the selection contributes only a timestamp-based row count.
            if period not in selected:
                continue
            if row["measurement_complete"] != "1":
                continue
            power, irradiance, temperature = (
                float(row[name]) for name in ("ac_power_kw", *WEATHER_FIELDS)
            )
            if not all(map(math.isfinite, (power, irradiance, temperature))):
                raise ValueError("Non-finite measurement in a complete interval")
            if irradiance >= config["training"]["minimum_irradiance_w_m2"] and power >= 0:
                selected[period].append(Measurement(
                    datetime.fromisoformat(row["interval_start_utc"]),
                    power,
                    irradiance,
                    temperature,
                ))
    if not all(counts.values()) or any(not rows for rows in selected.values()):
        raise ValueError("The declared partitions have insufficient data")
    return selected, counts


def deficit_windows(
    rows: list[Measurement], expected_kw: np.ndarray, *, span: int, interval_minutes: int
) -> tuple[np.ndarray, list[int]]:
    recent = deque(maxlen=span)
    previous = None
    step = timedelta(minutes=interval_minutes)
    features = []
    window_ends = []
    for index, (row, expected) in enumerate(zip(rows, expected_kw, strict=True)):
        if previous is not None and row.timestamp - previous != step:
            recent.clear()
        previous = row.timestamp
        if expected <= 0:
            recent.clear()
            continue
        deficit = (expected - row.power_kw) / expected
        recent.append(deficit)
        if len(recent) == span:
            features.append((deficit, fmean(recent)))
            window_ends.append(index)
    return np.asarray(features, dtype=float).reshape(-1, len(FEATURES)), window_ends


def deficit_features(
    rows: list[Measurement], expected_kw: np.ndarray, *, span: int, interval_minutes: int
) -> np.ndarray:
    features, _ = deficit_windows(rows, expected_kw, span=span, interval_minutes=interval_minutes)
    return features


def train(dataset_path: Path, splits_path: Path, output_dir: Path) -> dict:
    config = json.loads(splits_path.read_text(encoding="utf-8"))
    options = config["training"]
    span = options["persistence_intervals"]
    tail = options["normal_proxy_tail_quantile"]
    score_quantile = options["validation_score_quantile"]
    if (
        config["interval_minutes"] <= 0
        or span < 2
        or not 0 <= tail < 0.5
        or not 0 < score_quantile < 1
    ):
        raise ValueError("Invalid training options")
    selected, counts = load_periods(dataset_path, config)
    weather = {
        name: np.asarray([(row.irradiance, row.temperature) for row in rows])
        for name, rows in selected.items()
    }
    observed = {
        name: np.asarray([row.power_kw for row in rows])
        for name, rows in selected.items()
    }

    generating = observed["train"] > 0
    if not generating.any():
        raise ValueError("No positive production in the training period")
    with threadpool_limits(limits=1):
        reference = fit_reference(
            weather["train"][generating],
            observed["train"][generating],
            quantile=options["reference_quantile"],
            random_seed=options["random_seed"],
        )
        expected = {name: reference.predict(inputs) for name, inputs in weather.items()}
        step = config["interval_minutes"]
        generating_rows = [row for row in selected["train"] if row.power_kw > 0]
        features = {
            "train": deficit_features(
                generating_rows, expected["train"][generating], span=span, interval_minutes=step
            ),
            "validation": deficit_features(
                selected["validation"], expected["validation"], span=span, interval_minutes=step
            ),
        }
        if any(not len(windows) for windows in features.values()):
            raise ValueError("No continuous windows for training or validation")

        lower, upper = np.quantile(features["train"], [tail, 1 - tail], axis=0)
        typical = features["train"][
            ((features["train"] >= lower) & (features["train"] <= upper)).all(axis=1)
        ]
        if len(typical) < 2:
            raise ValueError("Insufficient windows in the presumed-normal set")
        detector = IsolationForest(n_estimators=200, random_state=options["random_seed"], n_jobs=1)
        detector.fit(typical)

        validation_scores = -detector.score_samples(features["validation"])
        threshold = float(np.quantile(validation_scores, score_quantile))

    review_flags = (validation_scores >= threshold) & (features["validation"] > 0).all(axis=1)
    validation_error = expected["validation"] - observed["validation"]
    versions = {
        package: version(package)
        for package in (
            "scikit-learn", "numpy", "scipy", "joblib", "threadpoolctl", "narwhals", "cloudpickle"
        )
    }
    summary = {
        "dataset_id": config["dataset_id"],
        "dataset_sha256": config["dataset_sha256"],
        "splits_sha256": sha256(splits_path),
        "status": "TRAINED_AWAITING_HOLDOUT_EVALUATION",
        "periods": config["periods"],
        "interval_counts": counts,
        "training": options,
        "persistence_minutes": span * config["interval_minutes"],
        "weather_fields": list(WEATHER_FIELDS),
        "detector_features": list(FEATURES),
        "normal_proxy": {
            "label_status": "no_confirmed_incident_labels",
            "reference_positive_train_intervals": int(generating.sum()),
            "detector_train_windows_total": len(features["train"]),
            "detector_train_windows_retained": len(typical),
            "feature_bounds": dict(zip(FEATURES, zip(lower.tolist(), upper.tolist()))),
        },
        "validation": {
            "eligible_intervals": len(selected["validation"]),
            "reference_mean_absolute_error_kw": float(np.mean(np.abs(validation_error))),
            "reference_mean_signed_error_kw": float(np.mean(validation_error)),
            "detector_windows": len(validation_scores),
            "review_flags_after_direction_filter": int(review_flags.sum()),
            "detector_score_threshold": threshold,
        },
        "holdout": {"evaluation": "reserved", "intervals": counts["test"]},
        "versions": versions,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir) as staging:
        bundle = Path(staging) / BUNDLE_NAME
        joblib.dump({
            "reference": reference,
            "detector": detector,
            "weather_fields": WEATHER_FIELDS,
            "detector_features": FEATURES,
            "score_definition": "negative_score_samples",
            "score_threshold": threshold,
            "direction_rule": "both_deficits_strictly_positive",
            "interval_minutes": config["interval_minutes"],
            "training": options,
            "dataset_id": config["dataset_id"],
            "dataset_sha256": config["dataset_sha256"],
            "splits_sha256": summary["splits_sha256"],
            "versions": versions,
        }, bundle, compress=3)
        summary["artifact"] = {"file": BUNDLE_NAME, "sha256": sha256(bundle)}
        report = Path(staging) / SUMMARY_NAME
        report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        bundle.replace(output_dir / BUNDLE_NAME)
        report.replace(output_dir / SUMMARY_NAME)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=MODEL_DIR / "data" / "prepared" / DATASET_NAME)
    parser.add_argument("--splits", type=Path, default=MODEL_DIR / "data" / "manifests" / "splits.json")
    parser.add_argument("--output-dir", type=Path, default=MODEL_DIR / "artifacts")
    args = parser.parse_args()
    try:
        summary = train(args.dataset, args.splits, args.output_dir)
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"Training failed: {error}\n")
    normal = summary["normal_proxy"]["detector_train_windows_retained"]
    print(f"Trained on {normal} presumed-normal windows. Holdout evaluation reserved.")


if __name__ == "__main__":
    main()
