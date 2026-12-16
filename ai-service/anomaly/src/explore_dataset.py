"""Describe the 2024 development period of PVDAQ 2107, without fitting a model."""

from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
from statistics import median, quantiles
from tempfile import TemporaryDirectory

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from prepare_dataset import DATASET_NAME, MEASUREMENT_FIELDS, MODEL_DIR, sha256


OUT_DIR = MODEL_DIR / "artifacts" / "eda_2024"
STATUSES = ("missing", "low_irradiance", "negative_power", "short_history", "available")
BAND_STARTS = (0, 100, 200, 400, 600, 800, 1000)
STANDARD_TIME = timezone(timedelta(hours=-8))


def distribution(values):
    if not values:
        return {"n": 0}
    cuts = quantiles(values, n=100, method="inclusive") if len(values) > 1 else values * 99
    return dict(n=len(values), min=min(values), p05=cuts[4], p25=cuts[24],
                median=median(values), p75=cuts[74], p95=cuts[94], max=max(values))


def explore(dataset: Path, config: dict) -> dict:
    fingerprint = sha256(dataset)
    if fingerprint != config["dataset_sha256"]:
        raise ValueError("Prepared table differs from the split manifest")
    periods = config["periods"]
    start, switch, stop = (periods["train"]["start"], periods["validation"]["start"],
                           periods["validation"]["end_exclusive"])
    if not (start < switch < stop == periods["test"]["start"]
            and switch == periods["train"]["end_exclusive"]):
        raise ValueError("Development and reserved dates must be disjoint and ordered")
    step = timedelta(minutes=config["interval_minutes"])
    floor = config["training"]["minimum_irradiance_w_m2"]
    span = config["training"]["persistence_intervals"]
    monthly = defaultdict(Counter)
    heat = defaultdict(Counter)
    poa_samples, missing_fields, missing_groups = Counter(), Counter(), Counter()
    values = {field: [] for field in MEASUREMENT_FIELDS}
    bands = {edge: defaultdict(list) for edge in BAND_STARTS}
    profiles = defaultdict(list)
    minimum_high_light = None
    zero_cases = []
    incomplete_positive = positive_total = 0
    timestamps = set()
    first = previous = previous_period = None
    run = missing_run = 0
    longest_gap = {"intervals": 0}
    with dataset.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            day = row["interval_start_local"][:10]
            if not start <= day < stop:
                continue
            month = day[:7]
            local = datetime.fromisoformat(row["interval_start_local"])
            utc = datetime.fromisoformat(row["interval_start_utc"])
            if local.utcoffset() is None or utc.utcoffset() != timedelta(0) or utc != local:
                raise ValueError(f"Inconsistent timestamps at {local}")
            if utc in timestamps or (previous is not None and utc - previous != step):
                raise ValueError(f"Duplicate, gap or unexpected ordering at {utc}")
            timestamps.add(utc)
            if first is None:
                first = utc
            previous = utc
            period = "train" if day < switch else "validation"
            if period != previous_period:
                run = 0
            previous_period = period

            observed = {key: float(row[key]) for key in MEASUREMENT_FIELDS if row[key]}
            missing = [key for key in MEASUREMENT_FIELDS if key not in observed]
            samples = int(row["poa_samples"])
            power = observed.get("ac_power_kw")
            poa = observed.get("poa_irradiance_w_m2")
            if (row["measurement_complete"] != str(int(not missing))
                    or row["missing_fields"] != "|".join(missing)
                    or samples not in range(4) or (poa is not None) != (samples == 3)
                    or not all(map(math.isfinite, observed.values()))):
                raise ValueError(f"Inconsistent measurements or quality flags at {utc}")
            profiles[day].append({"time": local.strftime("%H:%M"), "ac_kw": power, "poa_w_m2": poa})
            for key, value in observed.items():
                values[key].append(value)
            missing_fields.update(missing)
            missing_groups["|".join(missing) or "complete"] += 1
            poa_samples[samples] += 1
            positive = power is not None and power > 0
            positive_total += positive
            incomplete_positive += bool(missing) and positive
            clock_hour = local.hour
            heat[(month, clock_hour)]["total"] += 1
            heat[(month, clock_hour)]["missing"] += bool(missing)
            if missing:
                missing_run += 1
                if missing_run > longest_gap["intervals"]:
                    longest_gap = {"intervals": missing_run,
                                   "start_utc": (utc - (missing_run - 1) * step).isoformat(),
                                   "end_exclusive_utc": (utc + step).isoformat()}
            else:
                missing_run = 0
                if poa < 0:
                    raise ValueError(f"Unexpected negative POA for irradiance bands at {utc}")
                band = max(edge for edge in BAND_STARTS if poa >= edge)
                half_day = "morning" if utc.astimezone(STANDARD_TIME).hour < 12 else "afternoon"
                bands[band][half_day].append(power)
                if poa >= 800 and (minimum_high_light is None or power < minimum_high_light["ac_kw"]):
                    minimum_high_light = {"day": day, "local": local.isoformat(), "ac_kw": power, "poa_w_m2": poa}
                if poa >= floor and power == 0:
                    zero_cases.append({"local": local.isoformat(), "poa_w_m2": poa,
                                       "ambient_c": observed["ambient_temperature_c"]})

            if missing:
                status = "missing"
            elif poa < floor:
                status = "low_irradiance"
            elif power < 0:
                status = "negative_power"
            else:
                run += 1
                status = "available" if run >= span else "short_history"
            if status not in ("available", "short_history"):
                run = 0
            monthly[month][status] += 1

    if first is None or previous is None:
        raise ValueError("No development rows found")
    total = sum(monthly.values(), Counter())
    return {
        "dataset_id": config["dataset_id"], "dataset_sha256": fingerprint,
        "local_dates": {"start": start, "validation_start": switch, "end_exclusive": stop},
        "first_utc": first.isoformat(), "last_interval_start_utc": previous.isoformat(),
        "interval_minutes": config["interval_minutes"], "floor_w_m2": floor,
        "persistence_intervals": span, "rows": len(timestamps), "duplicate_utc": 0,
        "off_cadence_steps": 0, "missing_fields": {k: missing_fields[k] for k in MEASUREMENT_FIELDS},
        "missing_combinations": dict(missing_groups), "poa_samples": dict(sorted(poa_samples.items())),
        "longest_incomplete_run": longest_gap, "positive_ac": positive_total,
        "incomplete_with_positive_ac": incomplete_positive, "coverage": {s: total[s] for s in STATUSES},
        "monthly": {m: {s: c[s] for s in STATUSES} for m, c in monthly.items()},
        "hourly_by_month": {m: [dict(heat[(m, h)]) for h in range(24)] for m in monthly},
        "distributions": {k: distribution(v) for k, v in values.items()},
        "zero_ac_above_floor": zero_cases,
        "lowest_ac_at_poa_ge_800": minimum_high_light,
        "example_day": profiles[minimum_high_light["day"]] if minimum_high_light else [],
        "ac_kw_by_irradiance": {
            low: {key: distribution(data[key]) for key in ("morning", "afternoon")} |
                 {"all": distribution(data["morning"] + data["afternoon"])}
            for low, data in bands.items()
        },
    }


def charts(summary):
    months = list(summary["monthly"])
    coverage = go.Figure()
    descriptions = {
        "available": ("Historique disponible", "#197050"),
        "short_history": ("Historique trop court", "#82b9a1"),
        "low_irradiance": ("Éclairement faible", "#e9b858"),
        "negative_power": ("Puissance négative", "#975784"),
        "missing": ("Mesure manquante", "#718298"),
    }
    for status, (label, color) in descriptions.items():
        counts = [summary["monthly"][m][status] for m in months]
        if any(counts):
            coverage.add_bar(name=label, x=months, y=counts, marker_color=color)
    coverage.update_layout(title="Quarts d’heure disponibles par mois", barmode="stack",
                           yaxis_title="Nombre de quarts d’heure")
    hours = summary["hourly_by_month"]
    heat = go.Figure(go.Heatmap(
        x=list(range(24)), y=months,
        z=[[100 * item["missing"] / item["total"] for item in hours[m]] for m in months],
        colorscale="Blues", zmin=0, zmax=100, colorbar_title="%",
        hovertemplate="%{y} · %{x} h · %{z:.1f} % incomplets<extra></extra>"))
    heat.update_layout(title="Quarts d’heure incomplets selon l’heure locale",
                       xaxis_title="Heure civile en Californie", xaxis_dtick=2)
    power = go.Figure()
    bins = summary["ac_kw_by_irradiance"]
    labels = [f"{a}–<{b}" for a, b in zip(BAND_STARTS, BAND_STARTS[1:])] + ["≥ 1 000"]
    for half, label, color in (("morning", "Avant midi", "#2465a3"),
                               ("afternoon", "À partir de midi", "#c16b28")):
        groups = [bins[edge][half] for edge in BAND_STARTS]
        power.add_scatter(
            x=labels, y=[v.get("median") for v in groups], name=label, mode="markers+lines",
            marker_color=color, customdata=[v["n"] for v in groups],
            error_y=dict(type="data", symmetric=False,
                         array=[v["p75"] - v["median"] if v["n"] else None for v in groups],
                         arrayminus=[v["median"] - v["p25"] if v["n"] else None for v in groups]),
            hovertemplate="%{x} W/m² · médiane %{y:.1f} kW · %{customdata} quarts d’heure<extra></extra>")
    power.update_layout(title="Puissance médiane et moitié centrale des observations",
                        xaxis_title="Irradiance dans le plan des panneaux (W/m²)",
                        yaxis_title="Puissance AC au compteur (kW)")
    figures = [coverage, heat, power]
    if summary["example_day"]:
        example = summary["example_day"]
        day = summary["lowest_ac_at_poa_ge_800"]["day"]
        detail = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08)
        for axis, key, label, color in ((1, "ac_kw", "Compteur (kW)", "#197050"),
                                        (2, "poa_w_m2", "Irradiance (W/m²)", "#b06312")):
            detail.add_scatter(x=[v["time"] for v in example], y=[v[key] for v in example],
                               connectgaps=False, mode="lines+markers", marker_size=3,
                               name=label, line_color=color, row=axis, col=1)
            detail.update_yaxes(title_text=label, row=axis, col=1)
        detail.update_xaxes(type="category", dtick=8)
        detail.update_xaxes(title_text="Heure civile du site", row=2, col=1)
        detail.update_layout(title=f"Mesures du {day}", showlegend=False)
        figures.append(detail)
    return figures


def main():
    manifest = MODEL_DIR / "data/manifests/splits.json"
    summary = explore(MODEL_DIR / "data/prepared" / DATASET_NAME,
                      json.loads(manifest.read_text(encoding="utf-8")))
    summary["splits_sha256"] = sha256(manifest)
    summary["plotly_version"] = version("plotly")
    figures = []
    for index, chart in enumerate(charts(summary)):
        chart.update_layout(template="plotly_white", font_size=14, height=420,
                            legend_orientation="h", margin=dict(l=72, r=40, t=65, b=95))
        figures.append(chart.to_html(full_html=False, include_plotlyjs=index == 0,
                                     div_id=f"eda-{index}", config={"responsive": True, "displaylogo": False}))
    html = """<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PVDAQ 2107 — Analyse exploratoire 2024</title>
<style>body{max-width:1120px;margin:30px auto;padding:0 18px;font:16px/1.5 system-ui;color:#1b303b}
h1{line-height:1.15}section{margin:30px 0}p{max-width:86ch}</style>
<main><h1>Production photovoltaïque de PVDAQ 2107</h1>
<p>Mesures de développement de janvier à septembre 2024. Un quart d’heure est complet quand
le compteur, la température et les trois relevés d’irradiance sont disponibles.</p>"""
    captions = (
        "Le seuil du pilote est de 100 W/m². Quatre quarts d’heure admissibles consécutifs donnent une heure d’historique.",
        "Chaque case rapporte les intervalles incomplets au nombre d’intervalles observés dans ce mois et cette heure.",
        "Chaque point résume les intervalles complets de sa tranche. Les barres vont du premier au troisième quartile. Midi est défini en heure standard du site (UTC−8), toute l’année.",
        "Journée du minimum de puissance parmi les intervalles complets à partir de 800 W/m². Les interruptions des courbes correspondent aux mesures absentes.",
    )
    html += "".join(f"<section>{chart}<p>{caption}</p></section>" for chart, caption in zip(figures, captions))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUT_DIR) as tmp:
        stage = Path(tmp)
        (stage / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        (stage / "graphiques.html").write_text(html + "</main></html>\n", encoding="utf-8")
        for name in ("summary.json", "graphiques.html"):
            (stage / name).replace(OUT_DIR / name)
    print(f"{summary['rows']} development intervals. Results in {OUT_DIR}")


if __name__ == "__main__":
    main()
