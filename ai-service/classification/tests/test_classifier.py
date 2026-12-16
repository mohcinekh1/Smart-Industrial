"""Check the saved Model 2, reproducibility and time partition isolation."""

import csv
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from audit_inverter import file_hash
from classifier import ARTIFACTS, FIT_NAME, METHODS, MODEL_NAME, input_row, load_bundle, matrix, predict_window, rows_for, scores
from prepare_windows import FEATURES, PREPARED, assigned_days, load_protocol
from train import fit


class ClassifierTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protocol = load_protocol()
        cls.bundle, cls.fitted = load_bundle()
        cls.report = json.loads((ARTIFACTS / "evaluation_summary.json").read_text(encoding="utf-8"))
        with (ARTIFACTS / "holdout_predictions.csv").open(encoding="utf-8", newline="") as stream:
            cls.results = list(csv.DictReader(stream))
        cls.scored = [row for row in cls.results if row["status"] == "eligible"]

    def test_predictions_and_matrices_match_after_loading(self):
        x, labels, _ = matrix(self.scored, self.bundle["min_gti"])
        for method in METHODS:
            candidate = self.bundle["candidates"][method]
            raw = scores(method, candidate, x, self.bundle["baseline_coefficient"])
            expected_scores = [float(row[f"{method}_score"]) for row in self.scored]
            np.testing.assert_array_equal(raw, expected_scores)
            predicted = raw >= candidate["threshold"]
            counts = [[int(np.sum((labels == truth) & (predicted == pred))) for pred in (0, 1)] for truth in (0, 1)]
            self.assertEqual(counts, self.report["methods"][method]["confusion_matrix_rows_actual_columns_predicted"])
        self.assertEqual(len(self.results), sum(self.report["results_by_status"].values()))
        self.assertEqual(file_hash(ARTIFACTS / "holdout_predictions.csv", "sha256"),
                         self.report["predictions_csv_sha256"])

    def test_quality_abstention_and_zero_power(self):
        row = self.scored[0]
        predicted = predict_window(self.bundle, row)
        flag = row[f'{self.bundle["selected"]}_prediction']
        self.assertEqual(predicted["classe"], "ombrage" if flag == "1" else "normal")
        self.assertEqual(predict_window(self.bundle, row | {"gti_w_m2": 1})["classe"], "indéterminé")
        self.assertEqual(predict_window(self.bundle, row | {"gti_w_m2": "nan"})["classe"], "indéterminé")
        self.assertEqual(predict_window(self.bundle, row | {"status": "insufficient_data"})["classe"], "indéterminé")
        train, _ = rows_for("train", PREPARED, self.protocol)
        zero_row = next(row for row in train if row["status"] == "eligible" and float(row["ac_power_w"]) == 0)
        self.assertEqual(input_row(zero_row, self.bundle["min_gti"])[-1], 0)
        self.assertNotEqual(predict_window(self.bundle, zero_row)["classe"], "indéterminé")

    def test_dates_are_chronological_and_groups_are_disjoint(self):
        assigned = assigned_days(self.protocol)
        periods = {part: {g for p, g in assigned.values() if p == part} for part in ("train", "validation", "test")}
        self.assertEqual(sum(map(len, periods.values())), len(set.union(*periods.values())))
        self.assertEqual(len(assigned), 23)
        bad = json.loads(json.dumps(self.protocol))
        bad["groups"]["test"]["avril_intermittent"].append("2022-02-08")
        with self.assertRaisesRegex(ValueError, "Date reused"):
            assigned_days(bad)
        self.assertNotIn("Fault", FEATURES)
        self.assertNotIn("source_code", FEATURES)

    def test_fit_reproduces_predictions_without_access_to_test(self):
        with TemporaryDirectory(dir=ARTIFACTS) as folder:
            root = Path(folder)
            for name in ("train.csv", "validation.csv", "development_summary.json"):
                shutil.copyfile(PREPARED / name, root / name)
            fit(prepared=root, output=root)
            repeated, run = load_bundle(root)
        self.assertEqual(repeated["selected"], self.bundle["selected"])
        self.assertEqual(run["thresholds"], self.fitted["thresholds"])
        self.assertEqual(run["calibration"], self.fitted["calibration"])
        validation, _ = rows_for("validation", PREPARED, self.protocol)
        x, _, _ = matrix([row for row in validation if row["status"] == "eligible"], self.bundle["min_gti"])
        for method in METHODS:
            a = scores(method, self.bundle["candidates"][method], x, self.bundle["baseline_coefficient"])
            b = scores(method, repeated["candidates"][method], x, repeated["baseline_coefficient"])
            np.testing.assert_array_equal(a, b)

    def test_hash_check_rejects_changed_artifact(self):
        with TemporaryDirectory(dir=ARTIFACTS) as folder:
            root = Path(folder)
            shutil.copyfile(ARTIFACTS / FIT_NAME, root / FIT_NAME)
            (root / MODEL_NAME).write_bytes(b"changed model")
            with self.assertRaisesRegex(ValueError, "hash"):
                load_bundle(root)
