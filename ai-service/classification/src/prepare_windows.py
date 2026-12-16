"""Build one-minute PV Réunion windows, independently for development and test."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date, datetime
from itertools import groupby
from statistics import median
from tempfile import TemporaryDirectory
import csv
import json
import math

from audit_inverter import ELECTRICAL, RAW, REPORTS, ROOT, file_hash
from extract_weather import EXTRACT, PROVENANCE

PROTOCOL = ROOT / "data/manifests/protocole_v1.json"
PREPARED = ROOT / "data/prepared"
ELECTRIC = {"ac_power_w": "Pg", "dc_current_a": "Ia", "dc_voltage_v": "Va",
            "ac_current_a": "Ig", "ac_voltage_v": "Vg"}
WEATHER = {"gti_w_m2": "GTI", "ambient_c": "TA"}
MEASUREMENTS = (*ELECTRIC, *WEATHER)
FEATURES = (*MEASUREMENTS, "power_per_gti")
CSV_FIELDS = ("minute", "group", "label", "source_code", "status", "matched_samples", *MEASUREMENTS)


def load_protocol():
    return json.loads(PROTOCOL.read_text(encoding="utf-8"))


def assigned_days(protocol):
    result = {}
    prior_end = None
    names = set()
    for partition in ("train", "validation", "test"):
        dates = []
        for group, days in protocol["groups"][partition].items():
            if not days or group in names:
                raise ValueError("Groups must be nonempty and distinct")
            names.add(group)
            for day in days:
                date.fromisoformat(day)
                if day in result:
                    raise ValueError(f"Date reused: {day}")
                result[day] = partition, group
                dates.append(day)
        if not dates or (prior_end is not None and min(dates) <= prior_end):
            raise ValueError("Partitions are empty, overlapping or out of order")
        prior_end = max(dates)
    for day, (partition, group) in result.items():
        next_day = date.fromordinal(date.fromisoformat(day).toordinal() + 1).isoformat()
        if next_day in result and result[next_day] != (partition, group):
            raise ValueError(f"Consecutive shading dates must share a group: {day}")
    return result


def metric_values(row, keys):
    if any(row[key] == "" for key in keys.values()):
        return None
    values = {name: float(row[key]) for name, key in keys.items()}
    return values if all(map(math.isfinite, values.values())) else None


def matched_rows(electric, weather, days):
    meteo = csv.DictReader(weather)
    current = next(meteo, None)
    for row in csv.DictReader(electric):
        stamp = row["time"]
        if stamp[:10] not in days:
            continue
        while current is not None and current["time"] < stamp:
            current = next(meteo, None)
        measurements = None
        if current is not None and current["time"] == stamp:
            electrical = metric_values(row, ELECTRIC)
            weather_values = metric_values(current, WEATHER)
            if electrical is not None and weather_values is not None:
                measurements = electrical | weather_values
        yield stamp, row["Fault"], measurements


def summarize_window(rows, config):
    matched = [(int(stamp[17:19]), values) for stamp, _, values in rows if values is not None]
    count = len(matched)
    seconds = [s for s, _ in matched]
    if (count < config["min_matched_samples"] or seconds[-1] - seconds[0] < config["min_span_seconds"]
            or max(b - a for a, b in zip(seconds, seconds[1:])) > config["max_gap_seconds"]):
        return "insufficient_data", count, {}
    aggregate = {key: median(values[key] for _, values in matched) for key in MEASUREMENTS}
    if aggregate["gti_w_m2"] < config["min_gti_w_m2"]:
        return "low_irradiance", count, aggregate
    return "eligible", count, aggregate


def prepare(stage):
    protocol = load_protocol()
    if protocol["window"]["seconds"] != 60:
        raise ValueError("This preparation expects one-minute windows")
    assignment = assigned_days(protocol)
    audit = json.loads((REPORTS / "inverter_audit.json").read_text(encoding="utf-8"))
    source = json.loads(PROVENANCE.read_text(encoding="utf-8"))
    if set(assignment) != set(audit["shading_days"]) or set(assignment) != set(source["requested_days"]):
        raise ValueError("Partitions do not match the audited dates")
    if file_hash(ELECTRICAL, "sha256") != audit["sha256"] or file_hash(EXTRACT, "sha256") != source["weather_extract_sha256"]:
        raise ValueError("Input file differs from the audited version")
    days = {day for day, (part, _) in assignment.items() if (part == "test") == (stage == "test")}
    counts = defaultdict(Counter)
    partitions = ("test",) if stage == "test" else ("train", "validation")
    PREPARED.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=PREPARED) as name:
        from contextlib import ExitStack
        from pathlib import Path

        directory = Path(name)
        with ExitStack() as stack:
            writers = {}
            for part in partitions:
                output = stack.enter_context((directory / f"{part}.csv").open("w", encoding="utf-8", newline=""))
                writers[part] = csv.DictWriter(output, CSV_FIELDS, lineterminator="\n")
                writers[part].writeheader()
            electric = stack.enter_context(ELECTRICAL.open(encoding="utf-8-sig", newline=""))
            weather = stack.enter_context(EXTRACT.open(encoding="utf-8-sig", newline=""))
            for minute, window in groupby(matched_rows(electric, weather, days), lambda row: row[0][:16]):
                part, group = assignment[minute[:10]]
                rows = list(window)
                status, count, features = summarize_window(rows, protocol["window"])
                codes = {code for _, code, _ in rows}
                code = next(iter(codes)) if len(codes) == 1 else ""
                label = int(code != "0.0") if code else ""
                if not code and status == "eligible":
                    status = "label_missing_or_mixed"
                counts[part][status] += 1
                if status == "eligible":
                    counts[part][f"class_{label}"] += 1
                writers[part].writerow({
                    "minute": datetime.fromisoformat(f"{minute}:00+04:00").isoformat(), "group": group,
                    "label": label, "source_code": code, "status": status, "matched_samples": count,
                    **features,
                })
        for part in partitions:
            path = directory / f"{part}.csv"
            counts[part]["sha256"] = file_hash(path, "sha256")
            path.replace(PREPARED / path.name)
    summary = {"protocol_sha256": file_hash(PROTOCOL, "sha256"),
               "input_sha256": {"inverter": audit["sha256"], "weather": source["weather_extract_sha256"]},
               "partitions": counts}
    (PREPARED / f"{stage}_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("stage", choices=("development", "test"))
    prepare(parser.parse_args().stage)
