"""Aggregate PV calculation candidate, independent of ML, HTTP and the database."""
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path

import pvlib

MODEL_ID = 'siip-pvwatts-noct-aggregate-v1'
STATUS = 'UNVALIDATED_PHYSICS_CANDIDATE'
PARAMETERS = {'dc_nameplate_w', 'ac_nameplate_w', 'gamma_pdc_per_c', 'temp_ref_c', 'noct_c', 'module_efficiency',
              'transmittance_absorptance', 'array_height_class', 'mount_standoff_inches', 'dc_loss_fraction',
              'inverter_nominal_efficiency', 'inverter_reference_efficiency'}


def numeric(value, name, minimum, maximum):
    if type(value) not in (float, int) or not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f'{name}: nombre fini attendu entre {minimum} et {maximum}.')
    return float(value)


@dataclass(frozen=True)
class Scenario:
    poa_w_m2: float
    ambient_temperature_c: float
    wind_speed_m_s: float

    def __post_init__(self):
        numeric(self.poa_w_m2, 'poa_w_m2', 0, 1400)
        numeric(self.ambient_temperature_c, 'ambient_temperature_c', -25, 45)
        numeric(self.wind_speed_m_s, 'wind_speed_m_s', 0, 50)

    @classmethod
    def from_dict(cls, value):
        required = {'poa_w_m2', 'ambient_temperature_c', 'wind_speed_m_s'}
        if not isinstance(value, dict) or set(value) != required:
            raise ValueError('Trois entrees requises : POA, temperature ambiante et vent. Les scenarios de panneau ou ombrage partiel ne sont pas couverts.')
        return cls(**value)


@dataclass(frozen=True)
class Profile:
    document: dict
    sha256: str


def load_profile(path):
    raw = Path(path).read_bytes()
    document = json.loads(raw)
    if document.get('schema_version') != 1 or document.get('scientific_status') != STATUS:
        raise ValueError('Profil candidat versionne requis ; aucun statut valide ne peut etre revendique ici.')
    parameters = document.get('parameters', {})
    if set(parameters) != PARAMETERS or set(document.get('parameter_provenance', {})) != PARAMETERS:
        raise ValueError('Parametres ou provenance incomplets.')
    for name in PARAMETERS:
        numeric(parameters[name], name, -1e12, 1e12)
        if not all(document['parameter_provenance'][name].get(key) for key in ('unit', 'status', 'source', 'note')):
            raise ValueError(f'Provenance absente pour {name}.')
    for name in ('dc_nameplate_w', 'ac_nameplate_w'):
        numeric(parameters[name], name, 1, 1e9)
    numeric(parameters['gamma_pdc_per_c'], 'gamma_pdc_per_c', -0.01, 0)
    numeric(parameters['temp_ref_c'], 'temp_ref_c', 25, 25)
    numeric(parameters['noct_c'], 'noct_c', 21, 80)
    numeric(parameters['module_efficiency'], 'module_efficiency', 0.01, 0.5)
    numeric(parameters['transmittance_absorptance'], 'transmittance_absorptance', parameters['module_efficiency'] + 0.01, 1)
    numeric(parameters['mount_standoff_inches'], 'mount_standoff_inches', 0, 24)
    numeric(parameters['dc_loss_fraction'], 'dc_loss_fraction', 0, 0.99)
    for name in ('inverter_nominal_efficiency', 'inverter_reference_efficiency'):
        numeric(parameters[name], name, 0.5, 1)
    if type(parameters['array_height_class']) is not int or parameters['array_height_class'] not in (1, 2):
        raise ValueError('array_height_class doit valoir 1 ou 2.')
    if document.get('pvlib_version') != pvlib.__version__:
        raise ValueError('La version de pvlib differe du profil ; recreer son environnement fige.')
    return Profile(document, hashlib.sha256(raw).hexdigest())


def calculate(profile, scenario, *, experimental=False):
    if experimental is not True:
        raise ValueError('Profil non qualifie sur le terrain : accepter explicitement le mode experimental.')
    if not isinstance(scenario, Scenario):
        raise ValueError('Scenario valide requis.')
    p = profile.document['parameters']
    cell_c = float(pvlib.temperature.noct_sam(
        poa_global=scenario.poa_w_m2, temp_air=scenario.ambient_temperature_c, wind_speed=scenario.wind_speed_m_s,
        noct=p['noct_c'], module_efficiency=p['module_efficiency'],
        transmittance_absorptance=p['transmittance_absorptance'], array_height=p['array_height_class'],
        mount_standoff=p['mount_standoff_inches']))
    dc_w = float(pvlib.pvsystem.pvwatts_dc(
        effective_irradiance=scenario.poa_w_m2, temp_cell=cell_c, pdc0=p['dc_nameplate_w'],
        gamma_pdc=p['gamma_pdc_per_c'], temp_ref=p['temp_ref_c']))
    if not math.isfinite(cell_c) or not math.isfinite(dc_w) or dc_w < 0:
        raise ValueError('Conditions hors du domaine numerique du candidat.')
    net_dc_w = dc_w * (1 - p['dc_loss_fraction'])
    # The inverter's pdc0 is not the module array's DC nameplate.
    inverter_input_limit_w = p['ac_nameplate_w'] / p['inverter_nominal_efficiency']
    ac_w = 0.0 if net_dc_w == 0 else float(pvlib.inverter.pvwatts(
        pdc=net_dc_w, pdc0=inverter_input_limit_w, eta_inv_nom=p['inverter_nominal_efficiency'],
        eta_inv_ref=p['inverter_reference_efficiency']))
    if not math.isfinite(ac_w) or ac_w < 0 or ac_w > p['ac_nameplate_w'] + 1e-6 or ac_w > net_dc_w + 1e-6:
        raise ValueError('Sortie AC incoherente avec les limites du modele.')
    return {
        'model_id': MODEL_ID, 'scientific_status': STATUS, 'input_kind': 'USER_SCENARIO_NOT_SENSOR_MEASUREMENT',
        'profile_id': profile.document['profile_id'], 'profile_sha256': profile.sha256, 'pvlib_version': pvlib.__version__,
        'inputs': asdict(scenario), 'estimated_cell_temperature_c': cell_c,
        'dc_power_kw': dc_w / 1000, 'dc_after_losses_kw': net_dc_w / 1000, 'ac_power_kw': ac_w / 1000,
        'ac_limit_kw': p['ac_nameplate_w'] / 1000,
        'inverter_clipped': math.isclose(ac_w, p['ac_nameplate_w'], abs_tol=1e-6) and net_dc_w >= inverter_input_limit_w,
        'limitations': list(profile.document['limitations'])
    }


def compare(profile, reference, scenario, *, experimental=False):
    a = calculate(profile, reference, experimental=experimental)
    b = calculate(profile, scenario, experimental=experimental)
    delta = b['ac_power_kw'] - a['ac_power_kw']
    return {'model_id': MODEL_ID, 'scientific_status': STATUS, 'profile_sha256': profile.sha256,
            'reference': a, 'scenario': b, 'delta_ac_kw': delta,
            'delta_ac_percent': delta / a['ac_power_kw'] * 100 if a['ac_power_kw'] > 0 else None,
            'delta_definition': 'scenario_minus_reference',
            'changed_inputs': [name for name in asdict(reference) if getattr(reference, name) != getattr(scenario, name)],
            'energy_kwh': None, 'energy_note': 'Puissance instantanee uniquement ; aucune duree ni serie temporelle fournie.'}
