"""Evaluate the saved model and the two comparisons on the frozen test dates."""

from collections import Counter, defaultdict
import csv
import json

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from audit_inverter import file_hash
from classifier import ARTIFACTS, METHODS, load_bundle, matrix, measurements, rows_for, scores
from prepare_windows import PREPARED, PROTOCOL, load_protocol

LABELS = {"regle_simple": "Règle simple", "arbre": "Arbre de décision", "xgboost": "XGBoost"}


def draw(report, path):
    selected = report["selected"]
    result = report["methods"][selected]
    per_group = result["groups"]
    figure = make_subplots(
        rows=2, cols=2, specs=[[{}, {}], [{"colspan": 2}, None]], vertical_spacing=0.22,
        subplot_titles=("Comparaison sur le test réservé", f"Matrice du candidat · {LABELS[selected]}",
                        "Rappel du candidat par groupe d’essais"),
    )
    figure.add_bar(x=[LABELS[key] for key in METHODS], y=[
        100 * report["methods"][key]["balanced_accuracy_by_group"] for key in METHODS
    ], marker_color=["#366f76" if key == selected else "#879eab" for key in METHODS],
        name="Score équilibré", row=1, col=1)
    names = ["Normal", "Ombrage"]
    table = result["confusion_matrix_rows_actual_columns_predicted"]
    figure.add_heatmap(z=table, x=names, y=names, text=table, texttemplate="%{text}",
                       colorscale="Blues", showscale=False, row=1, col=2)
    for key, name, color in (("0", "Normal", "#24609e"), ("1", "Ombrage", "#a24969")):
        figure.add_bar(x=list(per_group), y=[None if x[key] is None else 100*x[key] for x in per_group.values()],
                       name=name, marker_color=color, row=2, col=1)
    figure.update_yaxes(range=[0, 100], ticksuffix=" %", row=1, col=1)
    figure.update_yaxes(range=[0, 100], ticksuffix=" %", row=2, col=1)
    figure.update_yaxes(title_text="Classe réelle", autorange="reversed", row=1, col=2)
    figure.update_xaxes(title_text="Classe proposée", row=1, col=2)
    figure.update_layout(template="plotly_white", height=710, barmode="group",
                         title="Modèle 2 · Test sur PV Réunion · avril et mai 2022")
    figure.write_html(path, include_plotlyjs=True, div_id="pv-reunion-model2-test", config={"displaylogo": False})


def evaluate():
    protocol = load_protocol()
    bundle, fitted = load_bundle()
    if bundle["protocol_sha256"] != file_hash(PROTOCOL, "sha256"):
        raise ValueError("Current protocol differs from the frozen model")
    rows, test_hash = rows_for("test", PREPARED, protocol)
    test = [row for row in rows if row["status"] == "eligible"]
    x, labels, groups = matrix(test, bundle["min_gti"])
    if set(labels) != {0, 1}:
        raise ValueError("Both classes are needed in the test")
    selected = bundle["selected"]
    methods, predictions, codes = {}, {}, {}
    seen_train, train_hash = rows_for("train", PREPARED, protocol)
    if train_hash != fitted["input_hashes"]["train"]:
        raise ValueError("Training file differs from the frozen experiment")
    training_codes = {row["source_code"] for row in seen_train if row["status"] == "eligible"}
    for key in METHODS:
        candidate = bundle["candidates"][key]
        raw = scores(key, candidate, x, bundle["baseline_coefficient"])
        labels_hat = (raw >= candidate["threshold"]).astype(int)
        predictions[key] = raw, labels_hat
        methods[key] = measurements(labels, labels_hat, groups)
        by_code = defaultdict(Counter)
        for row, pred in zip(test, labels_hat, strict=True):
            code = row["source_code"]
            by_code[code]["windows"] += 1
            by_code[code]["correct"] += int(int(row["label"]) == pred)
        codes[key] = {code: dict(count) | {"seen_in_training": code in training_codes}
                      for code, count in sorted(by_code.items())}
    thresholds = protocol["test_targets"]
    baseline = methods["regle_simple"]["balanced_accuracy_by_group"]
    metrics = methods[selected]
    gain = metrics["balanced_accuracy_by_group"] - baseline
    checks = {"score_balanced": metrics["balanced_accuracy_by_group"] >= thresholds["min_balanced_accuracy"],
              "recall_each_class": min(metrics["recall_by_group_class"].values()) >= thresholds["min_recall_per_class"],
              "ml_gain_over_rule": gain >= thresholds["min_ml_gain_over_rule"] if selected != "regle_simple" else None}
    status = Counter(row["status"] for row in rows)
    report = {"model_version": bundle["model_version"], "selected": selected,
              "model_artifact_sha256": fitted["artifact_sha256"], "test_csv_sha256": test_hash,
              "test_period": protocol["groups"]["test"], "minutes_with_electrical_data": len(rows),
              "results_by_status": dict(status), "scored_fraction": len(test) / len(rows),
              "thresholds": fitted["thresholds"], "methods": methods, "results_by_source_code": codes,
              "targets": thresholds, "target_checks": checks, "gain_over_rule": gain,
              "all_applicable_targets_met": all(ok for ok in checks.values() if ok is not None)}
    index_by_minute = {row["minute"]: index for index, row in enumerate(test)}
    rules = {key: "" for method in METHODS for key in (f"{method}_score", f"{method}_prediction")}
    with (ARTIFACTS / "holdout_predictions.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, (*rows[0], *rules), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            index = index_by_minute.get(row["minute"])
            if index is None:
                writer.writerow(row)
                continue
            measures = {key: value for method, (raw, flags) in predictions.items()
                        for key, value in ((f"{method}_score", float(raw[index])),
                                           (f"{method}_prediction", int(flags[index])))}
            writer.writerow(row | measures)
    report["predictions_csv_sha256"] = file_hash(ARTIFACTS / "holdout_predictions.csv", "sha256")
    (ARTIFACTS / "evaluation_summary.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    draw(report, ARTIFACTS / "test_modele_2.html")
    print(selected, {method: round(result["balanced_accuracy_by_group"], 4) for method, result in methods.items()})
    print("Targets", checks)


if __name__ == "__main__":
    evaluate()
