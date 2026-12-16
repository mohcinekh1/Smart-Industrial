"""Prepare the first PVDAQ 2107 meter dataset, without fitting a model."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from datetime import UTC, datetime, timedelta
from importlib import metadata
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo


MODEL_DIR = Path(__file__).resolve().parents[1]
MANIFEST_PATH = MODEL_DIR / "data" / "manifests" / "pvdaq2107_2024.json"
DATASET_NAME = "pvdaq2107_2024_15min.csv"
QUALITY_NAME = "pvdaq2107_2024_quality.json"
MEASUREMENT_FIELDS = ("ac_power_kw", "poa_irradiance_w_m2", "ambient_temperature_c")
CSV_FIELDS = (
    "dataset_id",
    "system_id",
    "interval_start_utc",
    "interval_start_local",
    *MEASUREMENT_FIELDS,
    "poa_samples",
    "missing_fields",
    "measurement_complete",
)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified_file(raw_dir: Path, source: dict) -> Path:
    path = raw_dir / Path(source["path"]).name
    if sha256(path) != source["sha256"]:
        raise ValueError(f"SHA-256 mismatch for {path.name}. Use the audited PVDAQ file.")
    return path


def read_signal(
    path: Path, timestamp_column: str, measure_column: str, cadence: int
) -> dict[datetime, float | None]:
    signal: dict[datetime, float | None] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {timestamp_column, measure_column}.issubset(reader.fieldnames or []):
            raise ValueError(f"{path.name}: missing timestamp or measurement column")
        for row in reader:
            location = f"{path.name}:{reader.line_num}"
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{location}: unexpected number of columns")
            timestamp = datetime.fromisoformat(row[timestamp_column])
            if (
                timestamp.tzinfo is not None
                or timestamp.minute % cadence
                or timestamp.second
                or timestamp.microsecond
            ):
                raise ValueError(f"{location}: timestamp outside the source grid")
            if timestamp in signal:
                raise ValueError(f"{location}: duplicate timestamp")
            raw_value = row[measure_column].strip()
            value = float(raw_value) if raw_value else None
            if value is not None and not math.isfinite(value):
                raise ValueError(f"{location}: non-finite measurement")
            signal[timestamp] = value
    if not signal:
        raise ValueError(f"{path.name}: no measurements")
    return signal


def local_endpoint(value: str, zone: ZoneInfo) -> datetime:
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is not None:
        raise ValueError("The manifest interval bounds must be local wall times")
    first = timestamp.replace(tzinfo=zone, fold=0)
    second = timestamp.replace(tzinfo=zone, fold=1)
    if first.utcoffset() != second.utcoffset():
        raise ValueError(f"Ambiguous or nonexistent local interval bound: {value}")
    return first.astimezone(UTC)


def prepare(raw_dir: Path, output_dir: Path) -> dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    alignment = manifest["alignment"]
    # Use the pinned IANA data on both Windows and Linux.
    tzdata_version = metadata.version("tzdata")
    zone_key = alignment["timezone"]
    zone_file = files("tzdata.zoneinfo").joinpath(*zone_key.split("/"))
    with zone_file.open("rb") as stream:
        zone = ZoneInfo.from_file(stream, key=zone_key)
    if alignment["timestamp_alignment"] != "left":
        raise ValueError("This recipe expects start-of-interval timestamps")

    source_metadata = json.loads(verified_file(raw_dir, manifest["metadata"]).read_text(
        encoding="utf-8-sig"
    ))
    if source_metadata["System"]["system_id"] != manifest["system_id"]:
        raise ValueError("The metadata does not match the selected PVDAQ system")
    sources = manifest["signals"]
    signals = {
        name: read_signal(
            verified_file(raw_dir, source),
            alignment["source_timestamp"],
            source["column"],
            source["cadence_minutes"],
        )
        for name, source in sources.items()
    }

    first = local_endpoint(alignment["first_interval_local"], zone)
    end = local_endpoint(alignment["end_exclusive_local"], zone)
    step = timedelta(minutes=alignment["interval_minutes"])
    poa_cadence = sources["irradiance"]["cadence_minutes"]
    if (
        step <= timedelta(0)
        or end <= first
        or (end - first) % step
        or poa_cadence <= 0
        or alignment["interval_minutes"] % poa_cadence
        or any(
            sources[name]["cadence_minutes"] != alignment["interval_minutes"]
            for name in ("ac_power", "temperature")
        )
    ):
        raise ValueError("Incompatible source cadences or interval bounds")

    poa_offsets = [
        timedelta(minutes=minutes)
        for minutes in range(0, alignment["interval_minutes"], poa_cadence)
    ]
    summary = {
        "dataset_id": manifest["dataset_id"],
        "source_kind": manifest["source_kind"],
        "manifest_sha256": sha256(MANIFEST_PATH),
        "timezone": zone.key,
        "tzdata_version": tzdata_version,
        "first_interval_utc": first.isoformat(),
        "end_exclusive_utc": end.isoformat(),
        "interval_minutes": alignment["interval_minutes"],
        "poa_samples_required": len(poa_offsets),
        "raw_rows": {name: len(series) for name, series in signals.items()},
        "intervals": 0,
        "complete_intervals": 0,
        "missing_intervals_by_field": dict.fromkeys(MEASUREMENT_FIELDS, 0),
        "months_local": {},
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir) as staging:
        dataset_path = Path(staging) / DATASET_NAME
        with dataset_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, lineterminator="\n")
            writer.writeheader()
            stamp = first
            while stamp < end:
                local = stamp.astimezone(zone)
                local_key = local.replace(tzinfo=None)
                poa_values = [
                    signals["irradiance"].get(
                        (stamp + offset).astimezone(zone).replace(tzinfo=None)
                    )
                    for offset in poa_offsets
                ]
                poa_observed = [value for value in poa_values if value is not None]
                fahrenheit = signals["temperature"].get(local_key)
                values = {
                    "ac_power_kw": signals["ac_power"].get(local_key),
                    "poa_irradiance_w_m2": round(math.fsum(poa_observed) / len(poa_offsets), 6)
                    if len(poa_observed) == len(poa_offsets) else None,
                    "ambient_temperature_c": round((fahrenheit - 32) * 5 / 9, 6)
                    if fahrenheit is not None else None,
                }
                missing = [name for name, value in values.items() if value is None]
                complete = not missing
                writer.writerow({
                    "dataset_id": manifest["dataset_id"],
                    "system_id": manifest["system_id"],
                    "interval_start_utc": stamp.isoformat(),
                    "interval_start_local": local.isoformat(),
                    **values,
                    "poa_samples": len(poa_observed),
                    "missing_fields": "|".join(missing),
                    "measurement_complete": int(complete),
                })

                summary["intervals"] += 1
                summary["complete_intervals"] += complete
                month = summary["months_local"].setdefault(
                    local.strftime("%Y-%m"), {"intervals": 0, "complete_intervals": 0}
                )
                month["intervals"] += 1
                month["complete_intervals"] += complete
                for name in missing:
                    summary["missing_intervals_by_field"][name] += 1
                stamp += step

        summary["dataset_file"] = DATASET_NAME
        summary["dataset_sha256"] = sha256(dataset_path)
        quality_path = Path(staging) / QUALITY_NAME
        quality_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        dataset_path.replace(output_dir / DATASET_NAME)
        quality_path.replace(output_dir / QUALITY_NAME)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=MODEL_DIR / "data" / "raw")
    parser.add_argument("--output-dir", type=Path, default=MODEL_DIR / "data" / "prepared")
    args = parser.parse_args()
    try:
        result = prepare(args.raw_dir, args.output_dir)
    except metadata.PackageNotFoundError:
        parser.exit(1, "Install tzdata from anomaly/requirements.txt before preparation.\n")
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"Preparation failed: {error}\n")
    ratio = result["complete_intervals"] / result["intervals"]
    print(f'{result["complete_intervals"]} / {result["intervals"]} complete intervals ({ratio:.1%})')


if __name__ == "__main__":
    main()
