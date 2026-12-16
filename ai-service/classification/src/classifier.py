"""Shared scoring and input contract for the PV Réunion classifier."""

from collections import Counter
import csv
import json

import joblib
import numpy as np
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from audit_inverter import ROOT, file_hash
from prepare_windows import FEATURES, MEASUREMENTS, PREPARED, PROTOCOL, assigned_days

ARTIFACTS = ROOT / "artifacts"
MODEL_NAME = "model2_pv_reunion_v1.joblib"
FIT_NAME = "training_summary.json"
METHODS = ("regle_simple", "arbre", "xgboost")


def rows_for(partition, prepared, protocol):
    stage = "test" if partition == "test" else "development"
    snapshot = json.loads((prepared / f"{stage}_summary.json").read_text(encoding="utf-8"))
    path = prepared / f"{partition}.csv"
    fingerprint = file_hash(path, "sha256")
    if snapshot["protocol_sha256"] != file_hash(PROTOCOL, "sha256"):
        raise ValueError("The current protocol differs from the prepared data")
    if fingerprint != snapshot["partitions"][partition]["sha256"]:
        raise ValueError(f"{partition} dataset has changed")
    assignments = assigned_days(protocol)
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    dates = set()
    for row in rows:
        stamp = row["minute"]
        day = stamp[:10]
        if stamp in dates or assignments.get(day) != (partition, row["group"]):
            raise ValueError(f"Invalid or repeated minute in {partition}: {stamp}")
        dates.add(stamp)
    if not rows:
        raise ValueError(f"No data for {partition}")
    return rows, fingerprint


def input_row(values, min_gti):
    try:
        x = [float(values[key]) for key in MEASUREMENTS]
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    irradiance = x[MEASUREMENTS.index("gti_w_m2")]
    if not np.isfinite(x).all() or irradiance < min_gti:
        return None
    if any(value < 0 for key, value in zip(MEASUREMENTS, x, strict=True) if key != "ambient_c"):
        return None
    return [*x, x[0] / irradiance]


def matrix(rows, min_gti):
    features = [input_row(row, min_gti) for row in rows]
    if not features or any(row is None for row in features):
        raise ValueError("Invalid feature values in eligible windows")
    return np.asarray(features), np.asarray([int(row["label"]) for row in rows]), np.asarray([row["group"] for row in rows])


def scores(method, candidate, features, coefficient):
    if method == "regle_simple":
        return 1 - features[:, -1] / coefficient
    return candidate["estimator"].predict_proba(features)[:, 1]


def group_recalls(labels, predicted, groups):
    pair_counts = Counter(zip(groups, labels, strict=True))
    correct = Counter((group, truth) for group, truth, pred in zip(groups, labels, predicted, strict=True) if truth == pred)
    per_group = {}
    for group in sorted(set(groups)):
        per_group[str(group)] = {
            str(label): correct[group, label] / pair_counts[group, label] if pair_counts[group, label] else None
            for label in (0, 1)
        }
    return per_group


def group_metrics(labels, predicted, groups):
    per_group = group_recalls(labels, predicted, groups)
    mean = {key: [val[key] for val in per_group.values() if val[key] is not None] for key in ("0", "1")}
    recalls = {key: float(np.mean(items)) if items else None for key, items in mean.items()}
    balanced = float(np.mean(list(recalls.values()))) if None not in recalls.values() else None
    return {"balanced_accuracy_by_group": balanced, "recall_by_group_class": recalls, "groups": per_group}


def measurements(labels, predicted, groups):
    precision, recall, f1, support = precision_recall_fscore_support(
        labels, predicted, labels=[0, 1], zero_division=0)
    table = confusion_matrix(labels, predicted, labels=[0, 1])
    return group_metrics(labels, predicted, groups) | {
        "confusion_matrix_rows_actual_columns_predicted": table.tolist(),
        "by_window": {str(k): {"support": int(support[k]), "precision": float(precision[k]),
                                "recall": float(recall[k]), "f1": float(f1[k])} for k in (0, 1)},
        "f1_macro_by_window": float(np.mean(f1)),
        "false_shading_flags": int(table[0, 1]),
    }


def load_bundle(directory=ARTIFACTS):
    summary = json.loads((directory / FIT_NAME).read_text(encoding="utf-8"))
    path = directory / MODEL_NAME
    if file_hash(path, "sha256") != summary["artifact_sha256"]:
        raise ValueError("Artifact hash does not match the saved training summary")
    bundle = joblib.load(path)
    if tuple(bundle["feature_names"]) != FEATURES or bundle["protocol_sha256"] != summary["protocol_sha256"]:
        raise ValueError("Incompatible model contract")
    return bundle, summary


def predict_window(bundle, values):
    """Predict on a quality-checked one-minute aggregate from the audited setup."""
    if values.get("status") != "eligible":
        return {"classe": "indéterminé", "motif": "qualite_de_fenetre"}
    x = input_row(values, bundle["min_gti"])
    if x is None:
        return {"classe": "indéterminé", "motif": "mesures_invalides_ou_irradiance_faible"}
    method = bundle["selected"]
    candidate = bundle["candidates"][method]
    score = float(scores(method, candidate, np.asarray([x]), bundle["baseline_coefficient"])[0])
    return {"classe": "ombrage" if score >= candidate["threshold"] else "normal",
            "methode": method, "score": score}
