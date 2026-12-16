import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from audit_inverter import ELECTRICAL, MANIFEST, REPORTS, file_hash
from extract_weather import EXTRACT, PROVENANCE, SIZE


class PublishedDatasetAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.electrical = json.loads((REPORTS / "inverter_audit.json").read_text(encoding="utf-8"))
        cls.weather = json.loads(PROVENANCE.read_text(encoding="utf-8"))
        cls.overlap = json.loads((REPORTS / "weather_overlap.json").read_text(encoding="utf-8"))

    def test_input_checksums(self):
        self.assertEqual(file_hash(ELECTRICAL, "md5"), MANIFEST["inverter"]["md5"])
        self.assertEqual(file_hash(ELECTRICAL, "sha256"), self.electrical["sha256"])
        self.assertEqual(file_hash(EXTRACT, "sha256"), self.weather["weather_extract_sha256"])

    def test_observed_labels_and_date_totals(self):
        inverter = self.electrical
        self.assertEqual(inverter["duplicate_timestamps"], 0)
        self.assertEqual(inverter["rows"], sum(inverter["labels"].values()))
        by_day = self.overlap["coverage_by_day"]
        self.assertEqual(set(by_day), set(inverter["shading_days"]))
        for day, counts in inverter["shading_days"].items():
            self.assertEqual(by_day[day]["shading"]["rows"], sum(counts.values()))
        for code, counts in self.overlap["coverage_by_code"].items():
            if code != "0.0":
                self.assertEqual(counts["rows"], inverter["labels"][code])

    def test_join_does_not_add_rows(self):
        self.assertEqual(self.overlap["weather"]["duplicate_timestamps"], 0)
        for day in self.overlap["coverage_by_day"].values():
            for counts in day.values():
                chain = [counts[key] for key in ("rows", "weather_exact", "complete_ac_dc_and_weather",
                                                 "complete_gti_ge_100", "zero_pg_gti_ge_100")]
                self.assertEqual(chain, sorted(chain, reverse=True))
                self.assertGreaterEqual(chain[-1], 0)

    def test_ranges_and_chart_totals(self):
        ranges = self.weather["ranges"]
        self.assertEqual(self.overlap["weather"]["rows"], sum(item["rows_kept"] for item in ranges))
        previous = 0
        for item in ranges:
            self.assertLessEqual(previous, item["start"])
            self.assertLess(item["start"], item["end_exclusive"])
            self.assertLessEqual(item["end_exclusive"], SIZE)
            previous = item["end_exclusive"]
        for label in ("normal", "shading"):
            chart_count = sum(row["rows"] for row in self.overlap["power_by_irradiance"][label].values())
            expected = sum(day[label]["complete_gti_ge_100"] for day in self.overlap["coverage_by_day"].values())
            self.assertEqual(chart_count, expected)
