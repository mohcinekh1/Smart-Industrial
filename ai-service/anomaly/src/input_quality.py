"""Contrat du pilote historique : qualité des mesures, avant toute prédiction.

Ce module n'est pas encore un adaptateur pour une source IoT physique.
Une candidature de fenêtre n'est ni un score ni un diagnostic.
"""
from __future__ import annotations

from collections import deque
from datetime import UTC, date, datetime, timedelta
from importlib.resources import files
import math
from zoneinfo import ZoneInfo

FIELDS = ("ac_power_kw", "poa_irradiance_w_m2", "ambient_temperature_c")
PERIODS = ("train", "validation", "test")
UNITS = dict(zip(FIELDS, ("kW", "W/m2", "degC")))


class ContractError(ValueError):
    """Entrée structurellement incompatible : ne pas l'évaluer silencieusement."""


def check_contract(contract: dict, splits: dict) -> dict:
    """Exige les règles du pilote v1 ; une évolution demande un autre contrat."""
    fixed = {
        "contract_id": "pvdaq2107-model1-input-v1",
        "system_id": 2107, "scope": "site_ac_meter", "source_kind": "PUBLIC_DATASET",
        "generation_method": "DATASET_REPLAY", "timezone": "America/Los_Angeles",
        "timestamp_alignment": "left", "interval_minutes": 15,
        "measurement_units": UNITS, "poa_samples_required": 3,
        "minimum_power_kw": 0, "missing_policy": "abstain_without_imputation",
        "zero_power_policy": "valid_observation_excluded_from_reference_fit_and_detector_training",
        "expected_power_policy": "requires_separately_approved_reference_strictly_positive",
        "operating_status": "OFFLINE_DATA_QUALIFICATION_ONLY",
        "detector_features": ["relative_power_deficit", "mean_relative_power_deficit"],
    }
    if any(contract.get(key) != value for key, value in fixed.items()):
        raise ContractError("Le schéma, les unités ou la politique ne correspondent pas au pilote v1")
    if (splits.get("dataset_id") != contract["dataset_id"]
            or splits.get("date_basis") != "site_local_day"
            or splits.get("interval_minutes") != contract["interval_minutes"]
            or splits["training"]["minimum_irradiance_w_m2"] != contract["minimum_irradiance_w_m2"]
            or splits["training"]["persistence_intervals"] != contract["window_intervals"]
            or contract["window_intervals"] != 4 or contract["minimum_irradiance_w_m2"] != 100):
        raise ContractError("Le contrat et le découpage du pilote divergent")
    periods = {name: (date.fromisoformat(splits["periods"][name]["start"]),
                      date.fromisoformat(splits["periods"][name]["end_exclusive"])) for name in PERIODS}
    if (any(a >= b for a, b in periods.values())
            or any(periods[a][1] != periods[b][0] for a, b in zip(PERIODS, PERIODS[1:]))):
        raise ContractError("Partitions non contiguës, non ordonnées ou chevauchantes")
    return periods


def pinned_zone(name: str) -> ZoneInfo:
    with files("tzdata.zoneinfo").joinpath(*name.split("/")).open("rb") as stream:
        return ZoneInfo.from_file(stream, key=name)


def inspect_rows(rows: list[dict], contract: dict, splits: dict) -> list[dict]:
    """Une décision par intervalle ; historique réinitialisé à chaque lacune/split.

    Les motifs principaux sont exclusifs. Les champs manquants restent détaillés.
    La fenêtre couvre quatre intervalles [début, fin[, sans chevaucher un split.
    """
    periods = check_contract(contract, splits)
    zone = pinned_zone(contract["timezone"])
    step = timedelta(minutes=contract["interval_minutes"])
    span = contract["window_intervals"]
    recent = deque(maxlen=span)
    positive = deque(maxlen=span)
    previous = previous_period = None
    decisions = []
    for row in rows:
        if row["dataset_id"] != contract["dataset_id"] or str(row["system_id"]) != str(contract["system_id"]):
            raise ContractError("Mauvais site ou mauvais dataset")
        at = datetime.fromisoformat(row["interval_start_utc"])
        local = datetime.fromisoformat(row["interval_start_local"])
        if (at.tzinfo is None or at.utcoffset() != timedelta(0) or local.tzinfo is None
                or local != at or local.utcoffset() != at.astimezone(zone).utcoffset()
                or at.minute % contract["interval_minutes"] or at.second or at.microsecond):
            raise ContractError("Horodatage UTC/local incohérent ou hors grille")
        if previous is not None and at <= previous:
            raise ContractError("Horodatages dupliqués ou non croissants")
        period = next((name for name, (a, b) in periods.items() if a <= local.date() < b), None)
        if period is None:
            raise ContractError("Observation hors des partitions déclarées")
        if previous is None or at - previous != step or period != previous_period:
            recent.clear()
            positive.clear()
        previous, previous_period = at, period
        values = {name: None if row[name] == "" else float(row[name]) for name in FIELDS}
        if any(value is not None and not math.isfinite(value) for value in values.values()):
            raise ContractError("Mesure non finie")
        missing = [name for name, value in values.items() if value is None]
        if row["measurement_complete"] != str(int(not missing)) or row["missing_fields"] != "|".join(missing):
            raise ContractError("Indicateurs de complétude incohérents avec les valeurs")
        samples = int(row["poa_samples"])
        if not 0 <= samples <= contract["poa_samples_required"]:
            raise ContractError("Nombre d'échantillons POA invalide")
        if (samples == contract["poa_samples_required"]) != (values[FIELDS[1]] is not None):
            raise ContractError("Une moyenne POA exige trois relevés ; aucun remplissage partiel")
        if missing:
            reason = "MISSING_MEASUREMENTS"
        elif values[FIELDS[0]] < contract["minimum_power_kw"]:
            reason = "NEGATIVE_POWER"
        elif values[FIELDS[1]] < contract["minimum_irradiance_w_m2"]:
            reason = "LOW_IRRADIANCE"
        else:
            reason = "ELIGIBLE_MEASUREMENT"
        eligible = reason == "ELIGIBLE_MEASUREMENT"
        if eligible:
            recent.append(at)
            if values[FIELDS[0]] > 0:
                positive.append(at)
            else:
                positive.clear()
        else:
            recent.clear()
            positive.clear()
        candidate = len(recent) == span
        decisions.append({
            "interval_start_utc": at.isoformat(), "interval_start_local": local.isoformat(),
            "split": period, "missing_fields": "|".join(missing), "poa_samples": samples,
            "measurement_reason": reason, "reference_candidate": int(eligible),
            "window_reason": "WINDOW_CANDIDATE" if candidate else ("HISTORY_NOT_READY" if eligible else reason),
            "window_candidate": int(candidate),
            "window_start_utc": recent[0].isoformat() if candidate else "",
            "window_end_exclusive_utc": (at + step).isoformat() if candidate else "",
            "positive_training_window_candidate": int(period == "train" and len(positive) == span),
        })
    return decisions
