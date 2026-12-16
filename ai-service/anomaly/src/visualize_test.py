"""Export the PVDAQ holdout results as a self-contained interactive report."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from html import escape
from importlib.resources import files
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from prepare_dataset import MODEL_DIR, sha256


ARTIFACTS_DIR = MODEL_DIR / "artifacts"
OUTPUT_NAME = "test_modele_1.html"


@dataclass(frozen=True)
class Window:
    time: datetime
    measured_kw: float
    expected_kw: float
    mean_deficit_percent: float
    isolation_score: float
    isolation_flag: bool
    rule_flag: bool


def read_windows(path: Path, step: timedelta) -> list[Window]:
    zone_file = files("tzdata.zoneinfo").joinpath("America", "Los_Angeles")
    with zone_file.open("rb") as stream:
        site_zone = ZoneInfo.from_file(stream)
    with path.open(encoding="utf-8", newline="") as stream:
        return [
            Window(
                time=(datetime.fromisoformat(row["window_end_exclusive_utc"]) - step)
                .astimezone(site_zone)
                .replace(tzinfo=None),
                measured_kw=float(row["last_interval_ac_power_kw"]),
                expected_kw=float(row["last_interval_expected_ac_power_kw"]),
                mean_deficit_percent=100 * float(row["mean_relative_power_deficit"]),
                isolation_score=float(row["isolation_forest_score"]),
                isolation_flag=row["isolation_forest_flag"] == "1",
                rule_flag=row["persistent_deficit_flag"] == "1",
            )
            for row in csv.DictReader(stream)
        ]


def build_chart(windows: list[Window], step: timedelta, rule_threshold: float | None) -> go.Figure:
    chart = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.64, 0.36],
                          vertical_spacing=0.13,
                          subplot_titles=("Production AC", "Déficit moyen sur une heure"))
    times = []
    measured = []
    expected = []
    mean_deficits = []
    previous = None
    for window in windows:
        if previous is not None and window.time - previous > step:
            times.append(previous + step)
            measured.append(None)
            expected.append(None)
            mean_deficits.append(None)
        times.append(window.time)
        measured.append(window.measured_kw)
        expected.append(window.expected_kw)
        mean_deficits.append(window.mean_deficit_percent)
        previous = window.time

    for name, power, color, dash in (
        ("Puissance mesurée", measured, "#1d4ed8", "solid"),
        ("Puissance attendue", expected, "#6d28d9", "dash"),
    ):
        chart.add_trace(go.Scatter(
            x=times, y=power, mode="lines", name=name, connectgaps=False,
            line=dict(color=color, width=2, dash=dash),
            hovertemplate="%{y:.1f} kW",
        ), row=1, col=1)

    for isolation, rule, name, color, symbol in (
        (True, True, "Signalement commun", "#b45309", "circle"),
        (True, False, "Isolation Forest seule", "#b91c1c", "triangle-up"),
        (False, True, "Règle simple seule", "#047857", "diamond"),
    ):
        flagged = [window for window in windows
                   if (window.isolation_flag, window.rule_flag) == (isolation, rule)]
        chart.add_trace(go.Scatter(
            x=[window.time for window in flagged],
            y=[window.measured_kw for window in flagged],
            mode="markers", name=name,
            marker=dict(color=color, size=9, symbol=symbol, line=dict(width=1, color="#ffffff")),
            customdata=[
                [window.mean_deficit_percent, window.isolation_score] for window in flagged
            ],
            hovertemplate=(
                "%{y:.1f} kW mesurés<br>Déficit moyen %{customdata[0]:.1f} %"
                "<br>Score Isolation Forest %{customdata[1]:.3f}"
            ),
        ), row=1, col=1)

    chart.add_trace(go.Scatter(
        x=times, y=mean_deficits, mode="lines", name="Déficit moyen",
        showlegend=False, connectgaps=False, line=dict(color="#334155", width=2),
        hovertemplate="%{y:.1f} %",
    ), row=2, col=1)
    if rule_threshold is not None:
        threshold_percent = 100 * rule_threshold
        chart.add_hline(
            y=threshold_percent, line_dash="dot", line_color="#047857", line_width=2,
            annotation_text=f"Seuil de la règle simple · {threshold_percent:.1f} %".replace(".", ","),
            annotation_position="top right", row=2, col=1,
        )

    chart.update_yaxes(title_text="Puissance (kW)", row=1, col=1)
    chart.update_yaxes(title_text="Déficit (%)", row=2, col=1)
    chart.update_xaxes(type="date", tickformat="%d/%m", hoverformat="%d/%m/%Y %H:%M")
    chart.update_xaxes(title_text="Date et heure locales du relevé (Californie)", row=2, col=1)
    chart.update_layout(
        template="plotly_white",
        autosize=True,
        height=680,
        margin=dict(l=64, r=26, t=86, b=64),
        font=dict(family="Segoe UI, system-ui, sans-serif", size=14, color="#172554"),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.07, x=0),
        dragmode="zoom",
    )
    return chart


def export_report() -> Path:
    scores_file = ARTIFACTS_DIR / "holdout_scores.csv"
    summary = json.loads((ARTIFACTS_DIR / "evaluation_summary.json").read_text(encoding="utf-8"))
    splits = MODEL_DIR / "data" / "manifests" / "splits.json"
    if sha256(scores_file) != summary["scores"]["sha256"] or sha256(splits) != summary["splits_sha256"]:
        raise ValueError("The score table or the split manifest differs from the evaluated version")
    config = json.loads(splits.read_text(encoding="utf-8"))
    step = timedelta(minutes=config["interval_minutes"])
    windows = read_windows(scores_file, step)
    comparison = summary["test_comparison"]
    if (
        len(windows) != summary["coverage"]["detector_scored_windows"]
        or sum(window.isolation_flag for window in windows) != comparison["isolation_forest_windows"]
        or sum(window.rule_flag for window in windows) != comparison["persistent_deficit_windows"]
        or sum(window.isolation_flag and window.rule_flag for window in windows)
        != comparison["both_windows"]
    ):
        raise ValueError("The plotted totals do not match the evaluation summary")

    period = summary["test_period_local"]
    start = date.fromisoformat(period["start"])
    end = date.fromisoformat(period["end_exclusive"]) - timedelta(days=1)
    label = f"Du {start:%d/%m/%Y} au {end:%d/%m/%Y}"
    figure = build_chart(windows, step, summary["thresholds"]["persistent_mean_relative_deficit"])
    graph = figure.to_html(
        full_html=False, include_plotlyjs=True, div_id="pvdaq-holdout-chart",
        config=dict(responsive=True, displaylogo=False, displayModeBar=True),
    )
    window_count = f"{len(windows):,}".replace(",", "\u202f")
    bias = f'{summary["reference"]["mean_signed_error_kw"]:+.1f}'.replace(".", ",")
    document = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Modèle 1 · Test PVDAQ 2107</title>
<style>
:root {{ font-family: "Segoe UI", system-ui, sans-serif; color: #172554; background: #f1f5f9; }}
body {{ margin: 0; }}
main {{ max-width: 1160px; margin: 0 auto; padding: clamp(18px, 4vw, 48px); }}
h1 {{ font-size: clamp(1.8rem, 4vw, 2.6rem); margin: 0 0 8px; line-height: 1.15; }}
p {{ line-height: 1.55; margin: 0.55rem 0; }}
.meta, .note {{ color: #475569; }}
dl {{ display: flex; flex-wrap: wrap; gap: 12px 38px; margin: 24px 0 18px; }}
dt {{ color: #475569; }} dd {{ margin: 4px 0 0; font-size: 1.55rem; font-weight: 650; }}
figure {{ margin: 0; background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; }}
figcaption {{ padding: 12px 16px; border-bottom: 1px solid #e2e8f0; line-height: 1.55; }}
footer {{ padding-top: 12px; }}
</style>
</head>
<body>
<main>
<header>
<p class="meta">Modèle 1 · PVDAQ 2107 · {escape(label)}</p>
<h1>Test de détection de sous-performance</h1>
</header>
<dl>
<div><dt>Fenêtres d’une heure évaluées</dt><dd>{window_count}</dd></div>
<div><dt>Isolation Forest</dt><dd>{comparison["isolation_forest_windows"]} signalements</dd></div>
<div><dt>Règle de déficit persistant</dt><dd>{comparison["persistent_deficit_windows"]} signalements</dd></div>
</dl>
<figure aria-labelledby="reading">
<figcaption id="reading">Survole les points pour lire les valeurs. Sélectionne une zone pour zoomer.
Les courbes s’interrompent là où aucune fenêtre n’a été évaluée.</figcaption>
{graph}
</figure>
<footer>
<p><strong>{comparison["both_windows"]} fenêtres communes.</strong> L’écart moyen (puissance attendue moins mesurée)
est de {bias} kW sur les intervalles admissibles du test.</p>
<p class="note">Les points indiquent des écarts à examiner. Des incidents confirmés sont nécessaires
pour mesurer la qualité de détection. Sources du rapport : holdout_scores.csv et evaluation_summary.json.</p>
</footer>
</main>
</body>
</html>
"""
    output = ARTIFACTS_DIR / OUTPUT_NAME
    output.write_text(document, encoding="utf-8")
    return output


if __name__ == "__main__":
    print(export_report())
