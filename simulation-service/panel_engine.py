"""Explicit nine-module teaching array. No claim about PVDAQ string wiring."""
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path

import pvlib
from scipy.optimize import minimize_scalar
from engine import Profile, Scenario, STATUS, numeric

MODEL_ID = 'siip-cec-panel-workshop-v1'
SCOPE = 'PEDAGOGICAL_NINE_PANEL_ARRAY_NOT_PVDAQ'
DEFAULT_PROFILE = Path(__file__).parent / 'config/pedagogical_9panels_v1.json'
REFERENCE = Path(__file__).parent / 'references/cec_his_m310ti_full.json'
STRINGS = [['P1', 'P2', 'P3'], ['P4', 'P5', 'P6'], ['P7', 'P8', 'P9']]
IDS = {panel for string in STRINGS for panel in string}


def load_panel_profile(path=DEFAULT_PROFILE):
    raw = Path(path).read_bytes()
    d = json.loads(raw)
    reference = REFERENCE.read_bytes()
    if (d.get('schema_version') != 1 or d.get('model_id') != MODEL_ID or d.get('physical_scope') != SCOPE
            or d.get('scientific_status') != STATUS or d.get('pvlib_version') != pvlib.__version__
            or d.get('module_reference_sha256') != hashlib.sha256(reference).hexdigest()
            or d.get('topology') != {'strings': STRINGS, 'mppt': 'INDEPENDENT_IDEAL_PER_STRING', 'disconnection': 'OPEN_STRING'}):
        raise ValueError('Profil pedagogique ou reference incompatible.')
    p = d['parameters']
    for key, lo, hi in [('ac_nameplate_w', 3000, 3000), ('bypass_forward_drop_v', .5, .5),
                        ('dc_loss_fraction', 0, 0), ('inverter_nominal_efficiency', .96, .96),
                        ('inverter_reference_efficiency', .9637, .9637), ('transmittance_absorptance', .9, .9),
                        ('array_height_class', 1, 1), ('mount_standoff_inches', 4, 4)]:
        numeric(p[key], key, lo, hi)
    row = json.loads(reference)['matching_rows'][0]
    if row['Name'] != 'HYUNDAI ENERGY SOLUTIONS CO LTD HiS-M310TI':
        raise ValueError('Reference de module inattendue.')
    return Profile(d, hashlib.sha256(raw).hexdigest()), row


def public_profile(profile):
    return {**profile.document, 'profile_sha256': profile.sha256, 'field_validated': False}


def diode_parameters(irradiance, cell_c, row):
    return tuple(float(x) for x in pvlib.pvsystem.calcparams_cec(irradiance, cell_c,
        **{key: float(row[key]) for key in ('alpha_sc', 'a_ref', 'I_L_ref', 'I_o_ref', 'R_sh_ref', 'R_s', 'Adjust')}))


def validate_effects(shaded, attenuation, disconnected):
    for panel in (shaded, disconnected):
        if panel is not None and (not isinstance(panel, str) or panel not in IDS):
            raise ValueError('Identifiant de panneau invalide.')
    numeric(attenuation, 'shading_percent', 0, 100)
    if shaded is None and attenuation != 0:
        raise ValueError('Un panneau est requis pour appliquer une attenuation.')


def calculate(profile, row, weather, shaded=None, attenuation=0, disconnected=None):
    validate_effects(shaded, attenuation, disconnected)
    p = profile.document['parameters']
    strings, panels = [], []
    for index, ids in enumerate(STRINGS):
        opened = disconnected in ids
        modules = []
        for panel in ids:
            irradiance = weather.poa_w_m2 * (1 - attenuation / 100 if panel == shaded else 1)
            cell = None if opened else float(pvlib.temperature.noct_sam(irradiance, weather.ambient_temperature_c,
                weather.wind_speed_m_s, noct=float(row['T_NOCT']), module_efficiency=float(row['STC']) / (1000 * float(row['A_c'])),
                transmittance_absorptance=p['transmittance_absorptance'], array_height=p['array_height_class'],
                mount_standoff=p['mount_standoff_inches']))
            params = diode_parameters(irradiance, cell, row) if irradiance > 0 and not opened else None
            isc = float(pvlib.pvsystem.i_from_v(0, *params)) if params else 0.0
            bypass = float(pvlib.pvsystem.i_from_v(-p['bypass_forward_drop_v'], *params)) if params else 0.0
            modules.append({'panel_id': panel, 'effective_irradiance_w_m2': irradiance,
                'estimated_cell_temperature_c': cell, 'disconnected': panel == disconnected,
                'attenuation_percent': attenuation if panel == shaded else 0, 'params': params, 'isc': isc, 'bypass': bypass})

        def voltage(module, current):
            if current == 0 and module['params'] is None:
                return 0.0
            if module['params'] is None or current >= module['bypass']:
                return -p['bypass_forward_drop_v']
            return max(-p['bypass_forward_drop_v'], float(pvlib.pvsystem.v_from_i(current, *module['params'])))

        def power(current):
            return current * sum(voltage(module, current) for module in modules)

        current = 0.0
        if not opened and max(module['isc'] for module in modules) > 0:
            maximum = max(module['isc'] for module in modules)
            # Split at short-circuit and diode conduction thresholds to find every bypass branch's peak.
            knots = sorted({0.0, maximum, *(min(maximum, module[key]) for module in modules for key in ('isc', 'bypass'))})
            candidates = list(knots)
            for a, b in zip(knots, knots[1:]):
                if b - a > 1e-10:
                    fit = minimize_scalar(lambda i: -power(i), bounds=(a, b), method='bounded', options={'xatol': 1e-9})
                    if not fit.success:
                        raise ValueError('Recherche du point de puissance non convergente.')
                    candidates.append(float(fit.x))
            current = max(candidates, key=power)
        dc_w = 0.0 if opened else max(0.0, power(current))
        string_id = f'S{index + 1}'
        strings.append({'string_id': string_id, 'panel_ids': ids, 'status': 'OPEN_CIRCUIT' if opened else 'ACTIVE',
            'current_a': current, 'voltage_v': None if opened else sum(voltage(m, current) for m in modules), 'dc_power_kw': dc_w / 1000})
        for module in modules:
            v = None if opened else voltage(module, current)
            panels.append({k: value for k, value in module.items() if k not in ('params', 'isc', 'bypass')} | {
                'string_id': string_id, 'string_open': opened, 'current_a': current, 'voltage_v': v,
                'dc_contribution_kw': 0.0 if opened else v * current / 1000,
                'bypassed': not opened and current > 0 and current >= module['bypass']})
    dc_w = sum(string['dc_power_kw'] for string in strings) * 1000
    net = dc_w * (1 - p['dc_loss_fraction'])
    ac = 0.0 if net == 0 else float(pvlib.inverter.pvwatts(net, p['ac_nameplate_w'] / p['inverter_nominal_efficiency'],
        eta_inv_nom=p['inverter_nominal_efficiency'], eta_inv_ref=p['inverter_reference_efficiency']))
    if not math.isfinite(ac) or ac < 0 or ac > min(net, p['ac_nameplate_w']) + 1e-6:
        raise ValueError('Bilan de puissance incoherent.')
    return {'inputs': asdict(weather), 'effects': {'shaded_panel_id': shaded, 'shading_percent': attenuation, 'disconnected_panel_id': disconnected},
        'strings': strings, 'panels': panels, 'dc_power_kw': dc_w / 1000, 'dc_after_losses_kw': net / 1000,
        'ac_power_kw': ac / 1000, 'ac_limit_kw': p['ac_nameplate_w'] / 1000}


def compare_panels(profile, row, weather, shaded, attenuation, disconnected, *, experimental=False):
    if experimental is not True or not isinstance(weather, Scenario):
        raise ValueError('Mode experimental et conditions valides requis.')
    reference = calculate(profile, row, weather)
    scenario = calculate(profile, row, weather, shaded, attenuation, disconnected)
    delta = scenario['ac_power_kw'] - reference['ac_power_kw']
    return {'model_id': MODEL_ID, 'scientific_status': STATUS, 'physical_scope': SCOPE, 'profile_sha256': profile.sha256,
        'reference': reference, 'scenario': scenario, 'delta_ac_kw': delta,
        'delta_ac_percent': delta / reference['ac_power_kw'] * 100 if reference['ac_power_kw'] > 0 else None,
        'delta_definition': 'scenario_minus_reference', 'energy_kwh': None, 'limitations': profile.document['limitations']}
