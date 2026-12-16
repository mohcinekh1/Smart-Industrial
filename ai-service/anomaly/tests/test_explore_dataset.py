"""Check the development EDA against the original PVDAQ measurements."""

import csv
import json
import sys
import unittest
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from explore_dataset import distribution, explore
from prepare_dataset import DATASET_NAME, MODEL_DIR, sha256


class DevelopmentDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = MODEL_DIR / "data/prepared" / DATASET_NAME
        cls.config = json.loads((MODEL_DIR / "data/manifests/splits.json").read_text())
        cls.summary = explore(cls.dataset, cls.config)

    def test_raw_measurements_and_report_agree(self):
        manifest = json.loads((MODEL_DIR / "data/manifests/pvdaq2107_2024.json").read_text())
        raw = {}
        for signal, fields in manifest["signals"].items():
            path = MODEL_DIR / "data/raw" / Path(fields["path"]).name
            self.assertEqual(sha256(path), fields["sha256"])
            raw[signal] = {}
            with path.open(encoding="utf-8-sig", newline="") as stream:
                for row in csv.DictReader(stream):
                    if not "2024-01-01" <= row["measured_on"][:10] < "2024-10-01":
                        continue
                    stamp = datetime.fromisoformat(row["measured_on"])
                    self.assertNotIn(stamp, raw[signal])
                    value = row[fields["column"]]
                    raw[signal][stamp] = float(value) if value else None
        zone = ZoneInfo("America/Los_Angeles")
        counts = Counter()
        with self.dataset.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                utc = datetime.fromisoformat(row["interval_start_utc"])
                local = utc.astimezone(zone).replace(tzinfo=None)
                if not datetime(2024, 1, 1) <= local < datetime(2024, 10, 1):
                    continue
                poa = []
                for offset in (0, 5, 10):
                    source_time = (utc + timedelta(minutes=offset)).astimezone(zone).replace(tzinfo=None)
                    value = raw["irradiance"].get(source_time)
                    if value is not None:
                        poa.append(value)
                counts[len(poa)] += 1
                temp_f = raw["temperature"].get(local)
                expected = (raw["ac_power"].get(local), sum(poa) / 3 if len(poa) == 3 else None,
                            (temp_f - 32) * 5 / 9 if temp_f is not None else None)
                for key, value in zip(("ac_power_kw", "poa_irradiance_w_m2", "ambient_temperature_c"), expected):
                    if value is None:
                        self.assertEqual(row[key], "")
                    else:
                        self.assertAlmostEqual(float(row[key]), value, delta=0.00000051)
                self.assertEqual(int(row["poa_samples"]), len(poa))
        self.assertEqual(counts, self.summary["poa_samples"])
        self.assertEqual(sum(counts.values()), self.summary["rows"])

    def test_monthly_counts_reconcile_with_preparation_and_calendar(self):
        quality = json.loads((MODEL_DIR / "data/prepared/pvdaq2107_2024_quality.json").read_text())
        by_month = self.summary["monthly"]
        self.assertEqual(list(by_month), [f"2024-{m:02d}" for m in range(1, 10)])
        for month, counts in by_month.items():
            prior = quality["months_local"][month]
            self.assertEqual(sum(counts.values()), prior["intervals"])
            self.assertEqual(sum(counts.values()) - counts["missing"], prior["complete_intervals"])
            hours = self.summary["hourly_by_month"][month]
            self.assertEqual(sum(h["missing"] for h in hours), counts["missing"])
        self.assertEqual(by_month["2024-03"]["missing"] + quality["months_local"]["2024-03"]["complete_intervals"],
                         31 * 96 - 4)  # Spring clock change.
        self.assertEqual(self.summary["first_utc"], "2024-01-01T08:15:00+00:00")
        self.assertEqual(self.summary["last_interval_start_utc"], "2024-10-01T06:45:00+00:00")

    def test_irradiance_groups_and_window_support(self):
        bands = self.summary["ac_kw_by_irradiance"]
        covered = sum(group["all"]["n"] for group in bands.values())
        self.assertEqual(covered, self.summary["rows"] - self.summary["coverage"]["missing"])
        for group in bands.values():
            self.assertEqual(group["morning"]["n"] + group["afternoon"]["n"], group["all"]["n"])
        # Independent four-row sliding window per development partition.
        accepted = {}
        with self.dataset.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                day = row["interval_start_local"][:10]
                if day < "2024-10-01" and row["measurement_complete"] == "1":
                    if float(row["poa_irradiance_w_m2"]) >= 100 and float(row["ac_power_kw"]) >= 0:
                        accepted[datetime.fromisoformat(row["interval_start_utc"])] = day < "2024-08-01"
        count = sum(all(accepted.get(stamp - timedelta(minutes=m)) == partition for m in (15, 30, 45))
                    for stamp, partition in accepted.items())
        self.assertEqual(count, self.summary["coverage"]["available"])

    def test_unexpected_table_or_overlapping_dates_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "manifest"):
            explore(self.dataset, {**self.config, "dataset_sha256": ""})
        config = json.loads(json.dumps(self.config))
        config["periods"]["test"]["start"] = "2024-09-29"
        with self.assertRaisesRegex(ValueError, "disjoint"):
            explore(self.dataset, config)

    def test_case_study_is_an_observed_minimum(self):
        case = self.summary["lowest_ac_at_poa_ge_800"]
        bands = self.summary["ac_kw_by_irradiance"]
        minimum = min(bands[edge]["all"]["min"] for edge in (800, 1000))
        self.assertEqual(case["ac_kw"], minimum)
        self.assertEqual(len(self.summary["example_day"]), 96)
        point = next(p for p in self.summary["example_day"] if p["time"] == case["local"][11:16])
        self.assertEqual((point["ac_kw"], point["poa_w_m2"]), (minimum, case["poa_w_m2"]))

    def test_quantiles_on_sparse_groups(self):
        self.assertEqual(distribution([]), {"n": 0})
        actual = self.summary["zero_ac_above_floor"][0]["poa_w_m2"]
        single = distribution([actual])
        self.assertEqual([single[k] for k in ("min", "p25", "median", "p75", "max")], [actual] * 5)


if __name__ == "__main__":
    unittest.main()
