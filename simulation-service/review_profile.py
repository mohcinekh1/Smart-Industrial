"""Source-consistency review and optional uncalibrated Aug-Sep historical check."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from engine import Scenario, calculate, load_profile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_PROFILE = HERE / 'config/pvdaq2107_candidate_v1.json'


def audit_profile(path=DEFAULT_PROFILE):
    profile = load_profile(path)
    document = profile.document
    metadata_path = ROOT / document['source_files']['pvdaq_metadata']['path']
    cec_path = HERE / document['source_files']['cec_record']['path']
    if hashlib.sha256(metadata_path.read_bytes()).hexdigest() != document['source_files']['pvdaq_metadata']['sha256']:
        raise ValueError('Les metadonnees PVDAQ ont change depuis la preparation du profil.')
    if hashlib.sha256(cec_path.read_bytes()).hexdigest() != document['source_files']['cec_record']['sha256']:
        raise ValueError('La reference CEC a change depuis la preparation du profil.')
    metadata = json.loads(metadata_path.read_bytes())
    record = json.loads(cec_path.read_bytes())['record']
    p, hardware = document['parameters'], document['hardware']
    count = sum(item['quantity'] for item in metadata['Modules'].values())
    inverters = sum(item['quantity'] for item in metadata['Inverters'].values())
    expected = {
        'dc_nameplate_w': count * float(record['STC']),
        'ac_nameplate_w': inverters * 27600.0,
        'gamma_pdc_per_c': float(record['gamma_pmp']) / 100,
        'noct_c': float(record['T_NOCT']),
        'module_efficiency': float(record['V_mp_ref']) * float(record['I_mp_ref']) / (float(record['A_c']) * 1000)
    }
    if count != hardware['module_count'] or inverters != hardware['inverter_count']:
        raise ValueError('Quantites materielles incoherentes avec PVDAQ.')
    if any(not math.isclose(p[name], value, rel_tol=1e-12, abs_tol=1e-10) for name, value in expected.items()):
        raise ValueError('Un parametre derive ne correspond plus aux sources conservees.')
    if document['scientific_status'] != 'UNVALIDATED_PHYSICS_CANDIDATE':
        raise ValueError('Statut experimental requis.')
    return profile, {
        'status': 'CONSISTENT_WITH_DECLARED_SOURCES', 'field_validated': False,
        'checks': ['metadata_sha256', 'cec_record_sha256', 'hardware_counts', 'derived_parameters_and_units', 'experimental_status'],
        'notice': 'Coherence documentaire et numerique verifiee. Identification du module, pertes et fonctionnement reel a confirmer.'
    }


def historical_check(profile):
    import numpy as np
    import pandas as pd
    prepared = ROOT / 'ai-service/anomaly/data/prepared/pvdaq2107_2024_15min.csv'
    weather = ROOT / 'ai-service/anomaly/data/raw/2107_environment_data_2024.csv'
    rows = pd.read_csv(prepared)
    rows = rows.loc[(rows.interval_start_local.str[:10] >= '2024-08-01') & (rows.interval_start_local.str[:10] < '2024-10-01')].copy()
    expected_rows = len(rows)
    rows['instant'] = pd.to_datetime(rows.interval_start_utc, utc=True)
    wind = pd.read_csv(weather, usecols=['measured_on', 'wind_speed_o_149576'])
    wind = wind.loc[(wind.measured_on.str[:10] >= '2024-08-01') & (wind.measured_on.str[:10] < '2024-10-01')].copy()
    wind['instant'] = pd.to_datetime(wind.measured_on).dt.tz_localize('America/Los_Angeles').dt.tz_convert('UTC')
    wind['wind_m_s'] = pd.to_numeric(wind.wind_speed_o_149576, errors='coerce') * 0.44704
    rows = rows.merge(wind[['instant', 'wind_m_s']], on='instant', how='left', validate='one_to_one')
    eligible = ((rows.measurement_complete == 1) & rows.ac_power_kw.ge(0) & rows.poa_irradiance_w_m2.between(100, 1400)
                & rows.ambient_temperature_c.between(-25, 45) & rows.wind_m_s.between(0, 50))
    selected = rows.loc[eligible].copy()
    if selected.empty:
        raise ValueError('Aucun intervalle historique admissible pour cette revue.')
    selected['estimated_ac_kw'] = [calculate(profile, Scenario(float(r.poa_irradiance_w_m2), float(r.ambient_temperature_c), float(r.wind_m_s)), experimental=True)['ac_power_kw'] for r in selected.itertuples()]
    error = selected.estimated_ac_kw.to_numpy() - selected.ac_power_kw.to_numpy()
    return {
        'period_local': '[2024-08-01, 2024-10-01[', 'calibration_performed': False,
        'parameters_adjusted': False, 'baseline_fitted': False, 'available_grid_intervals': expected_rows,
        'evaluated_intervals': len(selected), 'coverage_percent': len(selected) / expected_rows * 100,
        'observed_zero_power_intervals_retained': int((selected.ac_power_kw == 0).sum()),
        'mae_kw': float(np.mean(np.abs(error))), 'rmse_kw': float(np.sqrt(np.mean(error ** 2))),
        'bias_estimate_minus_observed_kw': float(np.mean(error)),
        'maximum_observed_ac_kw': float(selected.ac_power_kw.max()),
        'observations_above_candidate_ac_limit': int((selected.ac_power_kw > profile.document['parameters']['ac_nameplate_w'] / 1000).sum()),
        'source_files': {str(p.relative_to(ROOT)).replace('\\', '/'): hashlib.sha256(p.read_bytes()).hexdigest() for p in [prepared, weather]},
        'limitations': ['Comparaison indicative sans critere de fidelite accepte, sans baseline et sans journal de fonctionnement normal.',
                        'Aucune faible puissance positive ou nulle exclue au titre de panne supposee.',
                        'Moyennes a 15 minutes et vent echantillonne ne permettent pas une validation thermique de cellule.',
                        'Resultats non utilises pour qualifier le modele industriellement ou modifier les parametres.']
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--historical', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choisir un nouveau fichier pour conserver la revue precedente.')
    profile, review = audit_profile()
    result = {'profile_id': profile.document['profile_id'], 'profile_sha256': profile.sha256, 'review': review,
              'historical': historical_check(profile) if args.historical else None, 'integration_scope': 'EXPERIMENTAL_BROWSER_PREVIEW_ONLY'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
    print(json.dumps(result, ensure_ascii=False))
