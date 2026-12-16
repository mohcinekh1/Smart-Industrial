"""Profile the published inverter CSV and list the days with documented shading."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
import csv
import hashlib
import json
import math

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "data/manifests/pv_reunion_v3.json").read_text(encoding="utf-8"))
RAW = ROOT / "data/raw"
REPORTS = ROOT / "reports"
ELECTRICAL = RAW / MANIFEST["inverter"]["name"]
FIELDS = tuple(MANIFEST["inverter"]["columns"])
OFFSET = timedelta(hours=4)


def file_hash(path, algorithm):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def audit(path):
    if file_hash(path, "md5") != MANIFEST["inverter"]["md5"]:
        raise ValueError("Inverter CSV does not match Zenodo's published checksum")
    labels, gaps, missing, zeros, negative = (Counter() for _ in range(5))
    positives = defaultdict(Counter)
    months = defaultdict(Counter)
    ranges = {key: [math.inf, -math.inf] for key in FIELDS}
    first = previous = None
    maximum_gap = {"seconds": 0}
    duplicate_stamps = duplicate_rows = conflicting_stamps = 0
    previous_row = None
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        expected_columns = {"time", "Fault", *FIELDS}
        if set(reader.fieldnames or []) != expected_columns:
            raise ValueError(f"Unrecognized inverter header: {reader.fieldnames}")
        for row in reader:
            stamp = datetime.fromisoformat(row["time"])
            if stamp.utcoffset() != OFFSET or stamp.microsecond or None in row:
                raise ValueError(f"Unexpected timestamp or CSV fields at line {reader.line_num}")
            if first is None:
                first = stamp
            if previous is not None:
                seconds = int((stamp - previous).total_seconds())
                if seconds < 0:
                    raise ValueError(f"Rows are out of timestamp order at {stamp}")
                if seconds == 0:
                    duplicate_stamps += 1
                    duplicate_rows += row == previous_row
                    conflicting_stamps += row != previous_row
                gaps[seconds] += 1
                if seconds > maximum_gap["seconds"]:
                    maximum_gap = {"seconds": seconds, "before": previous.isoformat(), "after": stamp.isoformat()}
            previous, previous_row = stamp, row
            label = row["Fault"]
            if label and label not in MANIFEST["labels"]:
                raise ValueError(f"Unknown label {label!r} at {stamp}")
            labels[label] += 1
            months[row["time"][:7]][label] += 1
            if label and label != "0.0":
                positives[row["time"][:10]][label] += 1
            for key in FIELDS:
                if not row[key]:
                    missing[key] += 1
                    continue
                value = float(row[key])
                if not math.isfinite(value):
                    raise ValueError(f"Non-finite {key} at {stamp}")
                limits = ranges[key]
                if value < limits[0]:
                    limits[0] = value
                if value > limits[1]:
                    limits[1] = value
                zeros[key] += value == 0
                negative[key] += value < 0
    if first is None:
        raise ValueError("Empty inverter CSV")
    return {
        "sha256": file_hash(path, "sha256"), "bytes": path.stat().st_size,
        "rows": sum(labels.values()), "first": first.isoformat(), "last": previous.isoformat(),
        "duplicate_timestamps": duplicate_stamps, "repeated_identical_adjacent_rows": duplicate_rows,
        "conflicting_adjacent_same_timestamp": conflicting_stamps,
        "gap_seconds_1_to_30": {k: gaps[k] for k in range(1, 31) if gaps[k]},
        "gaps_over_30s": sum(n for seconds, n in gaps.items() if seconds > 30),
        "max_gap": maximum_gap, "labels": dict(sorted(labels.items())),
        "months": months, "shading_days": positives, "missing": {key: missing[key] for key in FIELDS},
        "zeros": zeros, "negative": negative, "min_max": ranges,
    }


if __name__ == "__main__":
    summary = audit(ELECTRICAL)
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "inverter_audit.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{summary['rows']:,} rows, {len(summary['shading_days'])} dates with documented shading")
