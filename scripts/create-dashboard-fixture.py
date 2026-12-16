"""Extraire trois journées de mesures existantes pour la démonstration frontend."""

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "ai-service/anomaly/data/prepared/pvdaq2107_2024_15min.csv"
OUTPUT = ROOT / "frontend/src/demo/pvdaq-demo.json"
DAYS = ("2024-10-20", "2024-10-21", "2024-10-22")
FIELDS = {
    "acPowerKw": "ac_power_kw",
    "irradianceWm2": "poa_irradiance_w_m2",
    "temperatureC": "ambient_temperature_c",
}


def main():
    observations = []
    with SOURCE.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["interval_start_local"][:10] not in DAYS:
                continue
            observation = {
                "timestampUtc": row["interval_start_utc"],
                "timestampLocal": row["interval_start_local"],
            }
            for target, origin in FIELDS.items():
                observation[target] = float(row[origin]) if row[origin] else None
            observations.append(observation)
    for day in DAYS:
        if sum(row["timestampLocal"].startswith(day) for row in observations) != 96:
            raise ValueError(f"Grille incomplète pour {day}")
    fixture = {
        "schemaVersion": 1,
        "sourceKind": "DEMO",
        "generationMethod": "DEMO_FIXTURE",
        "originKind": "PUBLIC_DATASET",
        "sourceDataset": "PVDAQ 2107",
        "sourceSha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "sourceReference": "https://data.openei.org/submissions/4568",
        "siteTimeZone": "America/Los_Angeles",
        "intervalMinutes": 15,
        "observations": observations,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(fixture, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{len(observations)} observations copiées avec leurs lacunes vers {OUTPUT}")


if __name__ == "__main__":
    main()
