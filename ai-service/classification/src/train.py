"""Fit Model 2 and select a candidate on March groups, before preparing the test."""

from collections import Counter
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import platform

import joblib
import numpy as np
from sklearn.tree import DecisionTreeClassifier
from threadpoolctl import threadpool_limits
from xgboost import XGBClassifier

from audit_inverter import file_hash
from classifier import ARTIFACTS, FIT_NAME, METHODS, MODEL_NAME, group_metrics, matrix, measurements, rows_for, scores
from prepare_windows import FEATURES, PREPARED, PROTOCOL, load_protocol


def tune(method, variants, coefficient, x, labels, groups):
    selected = best = None
    for estimator, params, thresholds in variants:
        candidate = {"estimator": estimator, "params": params}
        raw = scores(method, candidate, x, coefficient)
        for threshold in thresholds:
            flags = (raw >= threshold).astype(int)
            rank = group_metrics(labels, flags, groups)["balanced_accuracy_by_group"]
            if best is None or rank > best:
                best = rank
                selected = candidate | {"threshold": threshold}
                selected_metrics = measurements(labels, flags, groups)
    return selected, selected_metrics


def fit(prepared=PREPARED, output=ARTIFACTS):
    protocol = load_protocol()
    min_gti = protocol["window"]["min_gti_w_m2"]
    rows, train_hash = rows_for("train", prepared, protocol)
    train = [row for row in rows if row["status"] == "eligible"]
    rows, val_hash = rows_for("validation", prepared, protocol)
    valid = [row for row in rows if row["status"] == "eligible"]
    train_x, train_y, train_groups = matrix(train, min_gti)
    valid_x, valid_y, valid_groups = matrix(valid, min_gti)
    if set(train_y) != {0, 1} or set(valid_y) != {0, 1}:
        raise ValueError("Both classes are required to fit and select the model")
    normal_ratio = train_x[train_y == 0, -1]
    coefficient = float(np.median(normal_ratio))
    if coefficient <= 0:
        raise ValueError("Invalid normal baseline coefficient")
    counts = Counter(zip(train_groups, train_y, strict=True))
    class_groups = Counter(label for _, label in counts)
    weights = [len(train_y) / (2 * class_groups[y] * counts[g, y]) for g, y in zip(train_groups, train_y, strict=True)]
    candidates, calibration = {}, {}
    with threadpool_limits(limits=1):
        for method in METHODS:
            if method == "regle_simple":
                variants = [(None, {}, protocol["baseline_deficit_thresholds"])]
            elif method == "arbre":
                variants = [(DecisionTreeClassifier(max_depth=depth, min_samples_leaf=35,
                                                     random_state=protocol["seed"]).fit(train_x, train_y, sample_weight=weights),
                             {"max_depth": depth, "min_samples_leaf": 35}, protocol["tree_score_thresholds"])
                            for depth in protocol["tree_depths"]]
            else:
                variants = []
                for spec in protocol["xgboost_candidates"]:
                    params = spec | {"learning_rate": 0.05, "n_jobs": 1, "tree_method": "hist",
                                     "random_state": protocol["seed"], "eval_metric": "logloss"}
                    estimator = XGBClassifier(**params).fit(train_x, train_y, sample_weight=np.asarray(weights))
                    variants.append((estimator, params, protocol["tree_score_thresholds"]))
            candidates[method], calibration[method] = tune(
                method, variants, coefficient, valid_x, valid_y, valid_groups)
    best = max(result["balanced_accuracy_by_group"] for result in calibration.values())
    winner = next(method for method in METHODS if best - calibration[method]["balanced_accuracy_by_group"]
                  <= protocol["validation_tie_tolerance"])
    protocol_hash = file_hash(PROTOCOL, "sha256")
    bundle = {"model_version": protocol["model_version"], "protocol_sha256": protocol_hash,
              "feature_names": FEATURES, "min_gti": min_gti, "baseline_coefficient": coefficient,
              "selected": winner, "candidates": candidates}
    summary = {"protocol_sha256": protocol_hash, "selected": winner, "n_train": len(train), "n_validation": len(valid),
               "input_hashes": {"train": train_hash, "validation": val_hash}, "calibration": calibration,
               "thresholds": {key: value["threshold"] for key, value in candidates.items()},
               "parameters": {key: value["params"] for key, value in candidates.items()},
               "baseline_coefficient": coefficient, "model_version": protocol["model_version"],
               "source_hashes": {name: file_hash(Path(__file__).with_name(name), "sha256")
                                 for name in ("classifier.py", "prepare_windows.py", "train.py")},
               "environment": {"python": platform.python_version(), **{
                   name: version(name) for name in ("scikit-learn", "xgboost", "numpy", "scipy", "joblib", "threadpoolctl")}}}
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as directory:
        path = Path(directory) / MODEL_NAME
        joblib.dump(bundle, path, compress=3)
        summary["artifact_sha256"] = file_hash(path, "sha256")
        report = path.with_name(FIT_NAME)
        report.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        path.replace(output / MODEL_NAME)
        report.replace(output / FIT_NAME)
    print(winner, {key: round(value["balanced_accuracy_by_group"], 4) for key, value in calibration.items()})


if __name__ == "__main__":
    fit()
