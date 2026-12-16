"""Evaluate the frozen PVDAQ detector on its reserved dates."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
from threadpoolctl import threadpool_limits

from prepare_dataset import DATASET_NAME, MODEL_DIR, sha256
from reference_power import WEATHER_FIELDS
from train_detector import BUNDLE_NAME, FEATURES, SUMMARY_NAME, deficit_windows, load_periods


ARTIFACTS_DIR = MODEL_DIR / "artifacts"
EVALUATION_NAME = "evaluation_summary.json"
SCORES_NAME = "holdout_scores.csv"


def count_episodes(timestamps: list[datetime], flags: np.ndarray, step: timedelta) -> int:
    flagged = [timestamp for timestamp, flag in zip(timestamps, flags, strict=True) if flag]
    return int(bool(flagged)) + sum(b - a != step for a, b in zip(flagged, flagged[1:]))


def evaluate(output_dir: Path) -> dict:
    splits = MODEL_DIR / "data" / "manifests" / "splits.json"
    dataset = MODEL_DIR / "data" / "prepared" / DATASET_NAME
    config = json.loads(splits.read_text(encoding="utf-8"))
    training = json.loads((ARTIFACTS_DIR / SUMMARY_NAME).read_text(encoding="utf-8"))
    model_path = ARTIFACTS_DIR / BUNDLE_NAME
    model_hash = sha256(model_path)
    splits_hash = sha256(splits)
    if training["artifact"] != {"file": BUNDLE_NAME, "sha256": model_hash}:
        raise ValueError("The local model does not match the training summary")
    if training["splits_sha256"] != splits_hash or training["dataset_sha256"] != config["dataset_sha256"]:
        raise ValueError("The evaluation needs the same table and partitions as training")
    if any(version(package) != expected for package, expected in training["versions"].items()):
        raise ValueError("Use the environment recorded in requirements-model.txt")
    windows_by_period, counts = load_periods(dataset, config, selected_periods=("validation", "test"))

    # Load the model generated locally after checking its hash and dependency versions.
    model = joblib.load(model_path)
    if (
        model["splits_sha256"] != splits_hash
        or model["dataset_sha256"] != config["dataset_sha256"]
        or model["weather_fields"] != WEATHER_FIELDS
        or model["detector_features"] != FEATURES
        or model["score_definition"] != "negative_score_samples"
        or model["direction_rule"] != "both_deficits_strictly_positive"
    ):
        raise ValueError("Model contract differs from the evaluation recipe")

    span = config["training"]["persistence_intervals"]
    interval_minutes = config["interval_minutes"]
    step = timedelta(minutes=interval_minutes)
    if_threshold = model["score_threshold"]
    with threadpool_limits(limits=1):
        validation = windows_by_period["validation"]
        validation_expected = model["reference"].predict(
            [(row.irradiance, row.temperature) for row in validation]
        )
        validation_features, _ = deficit_windows(
            validation, validation_expected, span=span, interval_minutes=interval_minutes
        )
        validation_direction = (validation_features > 0).all(axis=1)
        validation_scores = -model["detector"].score_samples(validation_features)
        validation_flags = (validation_scores >= if_threshold) & validation_direction
        budget = int(validation_flags.sum())
        if budget != training["validation"]["review_flags_after_direction_filter"]:
            raise ValueError("The evaluation did not reproduce the validation flags")
        # Match the validation review volume, with ties at the cutoff kept together.
        candidates = np.sort(validation_features[validation_direction, 1])
        rule_threshold = float(candidates[-budget]) if budget else None

        test = windows_by_period["test"]
        test_expected = model["reference"].predict(
            [(row.irradiance, row.temperature) for row in test]
        )
        test_features, window_ends = deficit_windows(
            test, test_expected, span=span, interval_minutes=interval_minutes
        )
        if not len(test_features):
            raise ValueError("No continuous windows on the reserved dates")
        test_scores = -model["detector"].score_samples(test_features)

    test_direction = (test_features > 0).all(axis=1)
    isolation_flags = (test_scores >= if_threshold) & test_direction
    rule_flags = (
        (test_features[:, 1] >= rule_threshold) & test_direction
        if rule_threshold is not None else np.zeros(len(test_features), dtype=bool)
    )
    validation_rule_count = (
        int(np.count_nonzero(candidates >= rule_threshold)) if rule_threshold is not None else 0
    )
    timestamps = [test[index].timestamp for index in window_ends]
    errors = test_expected - np.array([row.power_kw for row in test])
    summary = {
        "status": "PILOT_TESTED_WITHOUT_CONFIRMED_INCIDENT_LABELS",
        "dataset_id": config["dataset_id"],
        "dataset_sha256": config["dataset_sha256"],
        "splits_sha256": splits_hash,
        "model_file": BUNDLE_NAME,
        "model_sha256": model_hash,
        "test_period_local": config["periods"]["test"],
        "coverage": {
            "all_intervals": counts["test"],
            "reference_eligible_intervals": len(test),
            "detector_scored_windows": len(test_scores),
            "unscored_intervals": counts["test"] - len(test_scores),
        },
        "reference": {
            "mean_absolute_error_kw": float(np.abs(errors).mean()),
            "mean_signed_error_kw": float(errors.mean()),
            "signed_error_definition": "expected_minus_observed",
        },
        "validation_calibration": {
            "isolation_forest_flags": budget,
            "persistent_deficit_flags": validation_rule_count,
            "method": "match_validation_flag_count_keep_cutoff_ties",
        },
        "thresholds": {
            "isolation_forest_score": if_threshold,
            "persistent_mean_relative_deficit": rule_threshold,
            "window_minutes": span * interval_minutes,
        },
        "test_comparison": {
            "isolation_forest_windows": int(isolation_flags.sum()),
            "persistent_deficit_windows": int(rule_flags.sum()),
            "both_windows": int((isolation_flags & rule_flags).sum()),
            "isolation_forest_only_windows": int((isolation_flags & ~rule_flags).sum()),
            "persistent_deficit_only_windows": int((rule_flags & ~isolation_flags).sum()),
            "isolation_forest_episodes": count_episodes(timestamps, isolation_flags, step),
            "persistent_deficit_episodes": count_episodes(timestamps, rule_flags, step),
        },
        "incident_labels": "not_available_in_the_dataset",
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir) as staging:
        scores = Path(staging) / SCORES_NAME
        with scores.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow([
                "window_start_utc", "window_end_exclusive_utc", "last_interval_ac_power_kw",
                "last_interval_expected_ac_power_kw", *FEATURES, "isolation_forest_score",
                "isolation_forest_flag", "persistent_deficit_flag",
            ])
            for index, features, score, if_flag, rule_flag in zip(
                window_ends, test_features, test_scores, isolation_flags, rule_flags, strict=True
            ):
                row = test[index]
                writer.writerow([
                    (row.timestamp - (span - 1) * step).isoformat(),
                    (row.timestamp + step).isoformat(),
                    row.power_kw, test_expected[index], *features, score,
                    int(if_flag), int(rule_flag),
                ])
        summary["scores"] = {"file": SCORES_NAME, "sha256": sha256(scores)}
        report = Path(staging) / EVALUATION_NAME
        report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        scores.replace(output_dir / SCORES_NAME)
        report.replace(output_dir / EVALUATION_NAME)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ARTIFACTS_DIR)
    args = parser.parse_args()
    try:
        result = evaluate(args.output_dir)
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"Evaluation failed: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
