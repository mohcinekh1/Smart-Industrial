"""Build the candidate parameter profile from preserved metadata and a sourced CEC row."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
METADATA = PROJECT / 'ai-service/anomaly/data/raw/2107_system_metadata.json'
EXPECTED_METADATA_SHA256 = '17e4f7f448fcb2bec43f7610b40c1f7f4fc794ccc185e41dcde0514afba73ae5'
CEC = HERE / 'references/cec_his_m310ti.json'
THERMAL_DOC = 'https://pvlib-python.readthedocs.io/en/v0.16.1/reference/generated/pvlib.temperature.noct_sam.html'
DC_DOC = 'https://pvlib-python.readthedocs.io/en/v0.16.1/reference/generated/pvlib.pvsystem.pvwatts_dc.html'
INVERTER_DOC = 'https://pvlib-python.readthedocs.io/en/v0.16.1/reference/generated/pvlib.inverter.pvwatts.html'
LOSS_DOC = 'https://pvlib-python.readthedocs.io/en/v0.16.1/reference/generated/pvlib.modelchain.ModelChain.with_pvwatts.html'
INVERTER_SHEET = 'https://www.fimer.com/sites/default/files/FIMER_TRIO-20.0_27.6-TL-OUTD-US_Quick%20Installation%20Guide_EN_RevB.pdf'


def prepare():
    raw = METADATA.read_bytes()
    if hashlib.sha256(raw).hexdigest() != EXPECTED_METADATA_SHA256:
        raise ValueError('Les metadonnees PVDAQ ne correspondent pas a la version auditee.')
    metadata = json.loads(raw)
    source = json.loads(CEC.read_text(encoding='utf-8'))
    record = source['record']
    modules = list(metadata['Modules'].values())
    inverters = list(metadata['Inverters'].values())
    if {m['model'] for m in modules} != {'HiS-M310TI'} or {i['model'] for i in inverters} != {'TRIO-27.6-TL-OUTD-S1B'}:
        raise ValueError('Materiel different de celui documente pour ce candidat.')
    count = sum(m['quantity'] for m in modules)
    inverter_count = sum(i['quantity'] for i in inverters)
    parameters = {}
    provenance = {}

    def add(name, value, unit, status, reference, note):
        parameters[name] = value
        provenance[name] = {'unit': unit, 'status': status, 'source': reference, 'note': note}

    add('dc_nameplate_w', count * float(record['STC']), 'W DC', 'DERIVED_CANDIDATE', source['source_url'],
        'Quantite PVDAQ x STC CEC. 892.8 kW contre 893 kW arrondis dans le JSON systeme ; pas de degradation estimee.')
    add('ac_nameplate_w', inverter_count * 27600.0, 'W AC', 'OPERATING_LIMIT_ASSUMPTION', INVERTER_SHEET,
        'Equivalent agrege au nominal de la famille produit. La limite effective du site et la variante regionale restent a confirmer. Maximum famille 30000 W par appareil, conditionnel.')
    add('gamma_pdc_per_c', float(record['gamma_pmp']) / 100, '1/degC', 'CEC_CANDIDATE', source['source_url'],
        'Coefficient CEC en %/degC divise par 100. Conflit de technologie non resolu.')
    add('temp_ref_c', 25.0, 'degC cell', 'MODEL_CONVENTION', DC_DOC, 'Reference du modele PVWatts DC.')
    add('noct_c', float(record['T_NOCT']), 'degC cell', 'CEC_CANDIDATE', source['source_url'], 'NOCT du catalogue ; aucune temperature de cellule mesuree sur le site.')
    add('module_efficiency', float(record['V_mp_ref']) * float(record['I_mp_ref']) / (float(record['A_c']) * 1000), 'fraction',
        'DERIVED_CEC_CANDIDATE', THERMAL_DOC, 'Vmp x Imp / (aire x 1000), selon la definition du modele thermique.')
    add('transmittance_absorptance', 0.9, 'fraction', 'MODEL_DEFAULT_ASSUMPTION', THERMAL_DOC, 'Valeur par defaut pvlib, non mesuree sur PVDAQ.')
    add('array_height_class', 1, 'class', 'MODEL_GEOMETRY_ASSUMPTION', THERMAL_DOC, 'Classe inferieure a un etage ; hauteur et hauteur de mesure du vent a confirmer.')
    add('mount_standoff_inches', 4.0, 'inch', 'MODEL_CONVENTION', THERMAL_DOC, 'Valeur par defaut recommandee pour une installation au sol, sans reconstitution du cablage.')
    add('dc_loss_fraction', 0.14, 'fraction', 'MODEL_DEFAULT_ASSUMPTION', LOSS_DOC, 'Forfait de pertes de reference PVWatts, non calibre et non mesure pour ce site.')
    add('inverter_nominal_efficiency', 0.96, 'fraction', 'MODEL_DEFAULT_ASSUMPTION', INVERTER_DOC, 'Defaut du modele PVWatts ; pas le rendement mesure ni la courbe ABB.')
    add('inverter_reference_efficiency', 0.9637, 'fraction', 'MODEL_CONVENTION', INVERTER_DOC, 'Constante de reference de la courbe PVWatts.')
    profile = {
        'profile_id': 'pvdaq2107-aggregate-candidate-v1', 'schema_version': 1,
        'scientific_status': 'UNVALIDATED_PHYSICS_CANDIDATE', 'physical_scope': 'AGGREGATE_EQUIVALENT_AT_SITE_AC',
        'system_id': 2107, 'pvlib_version': '0.16.1', 'parameters': parameters, 'parameter_provenance': provenance,
        'hardware': {'module_model': 'Hyundai HiS-M310TI', 'module_count': count, 'inverter_model': 'ABB TRIO-27.6-TL-OUTD-S1B',
                     'inverter_count': inverter_count, 'site_nameplate_dc_kw': metadata['System']['power(kW DC)'],
                     'module_sum_dc_kw': parameters['dc_nameplate_w'] / 1000,
                     'candidate_ac_nominal_kw': parameters['ac_nameplate_w'] / 1000,
                     'product_family_maximum_ac_kw_not_confirmed_for_site': inverter_count * 30.0,
                     'tilt_deg': metadata['Mount']['Mount 0']['tilt'], 'azimuth_deg': metadata['Mount']['Mount 0']['azimuth']},
        'source_files': {'pvdaq_metadata': {'path': str(METADATA.relative_to(PROJECT)).replace('\\', '/'), 'sha256': EXPECTED_METADATA_SHA256},
                         'cec_record': {'path': 'references/cec_his_m310ti.json', 'sha256': hashlib.sha256(CEC.read_bytes()).hexdigest(), 'upstream_csv_sha256': source['source_sha256']}},
        'input_scope': {'poa_w_m2': [0, 1400], 'ambient_temperature_c': [-25, 45], 'wind_speed_m_s': [0, 50],
                        'scope_status': 'CONSERVATIVE_SOFTWARE_GUARDS_NOT_FIELD_VALIDATED',
                        'wind_note': 'Vent de scenario explicite ; hauteur de reference coherente avec NOCT-SAM a qualifier.'},
        'limitations': [
            'Profil experimental : aucune validation de fidelite sur les mesures de la centrale.',
            'Le JSON PVDAQ indique mono-Si ; la ligne CEC indique Multi-c-Si. Correspondance du materiel a confirmer.',
            'Les pertes, le rendement et la limite AC de fonctionnement sont des hypotheses de modele.',
            'Le vent est une entree explicite de scenario, pas une nouvelle mesure capteur.',
            'Equivalent agrege : repartition modules/onduleurs et contraintes MPPT non connues.',
            'Aucun calcul de panneau individuel, ombrage partiel, bypass ou deconnexion electrique.',
            'Temperature de cellule estimee ; pas de dynamique thermique, de derating onduleur ou de consommation nocturne.',
            'POA utilise comme irradiance effective sans correction angulaire ni spectrale separee.',
            'Une puissance instantanee en kW ne fournit pas une energie en kWh ni un diagnostic de panne.'
        ],
        'unsupported_scenarios': ['PARTIAL_PANEL_SHADING', 'PANEL_DISCONNECTION', 'STRING_OR_MPPT_FAULT']
    }
    output = HERE / 'config/pvdaq2107_candidate_v1.json'
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return {'profile': str(output.relative_to(PROJECT)), 'module_count': count, 'inverter_count': inverter_count,
            'status': profile['scientific_status'], 'sha256': hashlib.sha256(output.read_bytes()).hexdigest()}


if __name__ == '__main__':
    print(json.dumps(prepare()))
