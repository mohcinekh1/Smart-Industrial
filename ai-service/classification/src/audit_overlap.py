"""Audit exact-second alignment of inverter data with the weather on shading dates."""

from collections import Counter, defaultdict
from datetime import datetime
from statistics import median
import csv
import json
import math

from audit_inverter import ELECTRICAL, REPORTS, file_hash
from extract_weather import EXTRACT, PROVENANCE


def numeric_weather(row, missing):
    values = {}
    for key in ("GTI", "DTI", "TA", "TPV"):
        value = float(row[key]) if row[key] else None
        if value is None or not math.isfinite(value):
            missing[key] += 1
        else:
            values[key] = value
    return values


def weather_records(stream, quality):
    previous = None
    for row in csv.DictReader(stream):
        stamp = row["time"]
        if previous is not None and stamp < previous:
            raise ValueError(f"Unsorted weather data at {stamp}")
        quality["rows"] += 1
        quality["duplicate_timestamps"] += stamp == previous
        if previous is not None and stamp[:10] == previous[:10]:
            seconds = (datetime.fromisoformat(stamp) - datetime.fromisoformat(previous)).total_seconds()
            quality["same_day_steps"]["1s" if seconds == 1 else "other"] += 1
        previous = stamp
        values = numeric_weather(row, quality["missing"])
        for key, value in values.items():
            quality["negative"][key] += value < 0
            if key not in quality["min_max"]:
                quality["min_max"][key] = [value, value]
            else:
                lo, hi = quality["min_max"][key]
                quality["min_max"][key] = [min(lo, value), max(hi, value)]
        yield stamp, values


def audit_overlap(inverter_path, weather_path, days):
    per_day, by_code = defaultdict(Counter), defaultdict(Counter)
    criteria = ("rows", "weather_exact", "complete_ac_dc_and_weather", "complete_gti_ge_100", "zero_pg_gti_ge_100")
    power_by_band = defaultdict(list)
    weather_quality = {"rows": 0, "duplicate_timestamps": 0, "same_day_steps": Counter(), "missing": Counter(),
                       "negative": Counter(), "min_max": {}}
    with inverter_path.open(encoding="utf-8-sig", newline="") as electrical, weather_path.open(
        encoding="utf-8-sig", newline=""
    ) as weather:
        records = weather_records(weather, weather_quality)
        sample = next(records, None)
        for row in csv.DictReader(electrical):
            stamp = row["time"]
            day = stamp[:10]
            if day not in days or not row["Fault"]:
                continue
            code = row["Fault"]
            label = "normal" if code == "0.0" else "shading"
            aggregate = per_day[(day, label)]
            counts = by_code[code]
            while sample is not None and sample[0] < stamp:
                sample = next(records, None)
            aggregate["rows"] += 1
            counts["rows"] += 1
            if sample is None or sample[0] != stamp:
                continue
            aggregate["weather_exact"] += 1
            counts["weather_exact"] += 1
            values = sample[1]
            keys = ("Pg", "Ia", "Ig", "Va", "Vg")
            if any(not row[key] for key in keys) or not {"GTI", "TA"}.issubset(values):
                continue
            aggregate["complete_ac_dc_and_weather"] += 1
            counts["complete_ac_dc_and_weather"] += 1
            irradiance = values["GTI"]
            if irradiance < 100:
                continue
            power = float(row["Pg"])
            aggregate["complete_gti_ge_100"] += 1
            counts["complete_gti_ge_100"] += 1
            aggregate["zero_pg_gti_ge_100"] += power == 0
            counts["zero_pg_gti_ge_100"] += power == 0
            power_by_band[(label, min(int(irradiance // 100) * 100, 1000))].append(power)
        for _ in records:
            pass
    if weather_quality["duplicate_timestamps"]:
        raise ValueError("Duplicate weather timestamps prevent an unambiguous join")
    weather_quality["missing"] = {key: weather_quality["missing"][key] for key in ("DTI", "GTI", "TA", "TPV")}
    return {
        "coverage_by_day": {
            day: {label: {key: per_day[(day, label)][key] for key in criteria}
                  for label in ("normal", "shading")} for day in sorted(days)
        },
        "coverage_by_code": {code: {key: by_code[code][key] for key in criteria} for code in sorted(by_code)},
        "weather": weather_quality,
        "power_by_irradiance": {
            label: {band: {"rows": len(values), "median_pg_w": median(values)}
                    for (kind, band), values in sorted(power_by_band.items()) if kind == label}
            for label in ("normal", "shading")
        },
    }


def graph(summary, path):
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    days = summary["coverage_by_day"]
    power = summary["power_by_irradiance"]
    chart = make_subplots(rows=2, cols=1, vertical_spacing=0.20,
                         subplot_titles=("Mesures sous ombrage par jour", "Puissance médiane par tranche d’irradiance"))
    joined = [day["shading"]["weather_exact"] for day in days.values()]
    gaps = [day["shading"]["rows"] - count for day, count in zip(days.values(), joined, strict=True)]
    chart.add_bar(x=list(days), y=joined, name="Météo au même instant", marker_color="#287e76", row=1, col=1)
    chart.add_bar(x=list(days), y=gaps, name="Sans météo au même instant", marker_color="#c56a33", row=1, col=1)
    for label, title, color in (("normal", "Normal", "#24599a"), ("shading", "Ombrage", "#a23e71")):
        bins = power[label]
        chart.add_scatter(x=list(bins), y=[v["median_pg_w"] for v in bins.values()],
                          customdata=[v["rows"] for v in bins.values()],
                          hovertemplate="%{x} W/m² · %{y:.0f} W · %{customdata} mesures<extra></extra>",
                          name=title, mode="markers+lines", marker_color=color, row=2, col=1)
    chart.update_yaxes(title_text="Nombre de mesures", row=1, col=1)
    chart.update_yaxes(title_text="Puissance AC (W)", row=2, col=1)
    chart.update_xaxes(title_text="Borne de la tranche (W/m²)", row=2, col=1)
    chart.update_layout(height=780, title="Audit de couverture — PV Réunion", barmode="stack",
                        template="plotly_white", legend_orientation="h")
    chart.write_html(path, include_plotlyjs=True, div_id="pv-reunion-audit", config={"displaylogo": False})


if __name__ == "__main__":
    inverter = json.loads((REPORTS / "inverter_audit.json").read_text(encoding="utf-8"))
    provenance = json.loads(PROVENANCE.read_text(encoding="utf-8"))
    if file_hash(ELECTRICAL, "sha256") != inverter["sha256"]:
        raise ValueError("Inverter CSV no longer matches the saved audit")
    if file_hash(EXTRACT, "sha256") != provenance["weather_extract_sha256"]:
        raise ValueError("Weather extract does not match its saved checksum")
    days = set(inverter["shading_days"])
    if days != set(provenance["requested_days"]):
        raise ValueError("Weather extract requested different dates than inverter audit")
    report = audit_overlap(ELECTRICAL, EXTRACT, days)
    for day, counts in inverter["shading_days"].items():
        if report["coverage_by_day"][day]["shading"]["rows"] != sum(counts.values()):
            raise ValueError(f"Inverter and joint audits disagree for {day}")
    (REPORTS / "weather_overlap.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    graph(report, REPORTS / "graphiques_audit.html")
