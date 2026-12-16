"""Inférence locale bornée du candidat v2 ; aucun entraînement à la lecture."""
from datetime import datetime
from importlib.metadata import version
import json
import math
from pathlib import Path

import joblib
import numpy as np
from threadpoolctl import threadpool_limits

from input_quality import UNITS, ContractError, inspect_rows
from prepare_dataset import MODEL_DIR, sha256
from train_detector import Measurement, deficit_windows

ARTIFACT_DIR=MODEL_DIR/'artifacts/v2'
BUNDLE_NAME='model1_pvdaq2107_v2.joblib'
RUNTIME_FILES=('reference_power_v2.py','detector_v2.py','input_quality.py','train_detector.py')


def weather_mask(rows,bounds):
    values=np.asarray([(r.irradiance,r.temperature) for r in rows],dtype=float).reshape(-1,2)
    return ((values>=np.asarray(bounds['min'])) & (values<=np.asarray(bounds['max']))).all(axis=1)


def model_windows(reference,rows,bounds,*,positive_only=False):
    selected=[r for r in rows if r.power_kw>0] if positive_only else rows
    expected=reference.predict(selected)
    mask=weather_mask(selected,bounds)
    admitted=expected.copy()
    admitted[~mask]=0  # Le constructeur de fenêtres interrompt l'historique ici.
    features,ends=deficit_windows(selected,admitted,span=4,interval_minutes=15)
    return selected,expected,features,ends


def load_model(artifact_dir=ARTIFACT_DIR):
    directory=Path(artifact_dir)
    manifest=json.loads((directory/'model_manifest.json').read_text(encoding='utf-8'))
    if manifest.get('schema_version')!=2 or manifest.get('bundle_file')!=BUNDLE_NAME:
        raise ValueError('Version du manifeste de modèle incompatible')
    path=directory/BUNDLE_NAME
    if sha256(path)!=manifest['bundle_sha256']:
        raise ValueError('Empreinte du modèle incompatible')
    if any(version(package)!=expected for package,expected in manifest['versions'].items()):
        raise ValueError('Dépendances incompatibles avec le modèle sauvegardé')
    if any(sha256(Path(__file__).parent/name)!=manifest['runtime_sha256'][name] for name in RUNTIME_FILES):
        raise ValueError('Code d’inférence différent du code versionné avec le modèle')
    bundle=joblib.load(path)
    if bundle['schema_version']!=2 or bundle['protocol_sha256']!=manifest['protocol_sha256']:
        raise ValueError('Contrat interne du modèle incompatible')
    return bundle,manifest


def abstain(reason):
    return {'status':'ABSTAINED','reason':reason,'is_anomaly':None,
            'scientific_status':'OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED'}


def predict_window(payload,bundle):
    """Les quatre lignes gardent leurs vrais temps et les unités du CSV qualifié."""
    if not isinstance(payload,dict) or payload.get('system_id')!=2107 or payload.get('units')!=UNITS:
        return abstain('INCOMPATIBLE_SITE_OR_UNITS')
    rows=payload.get('observations')
    if not isinstance(rows,list) or len(rows)!=4:
        return abstain('FOUR_INTERVALS_REQUIRED')
    try:
        decisions=inspect_rows(rows,bundle['input_contract'],bundle['splits'])
        # Le test 2024 déjà consulté reste exclu du périmètre de cette version développement.
        if any(d['interval_start_local'][:10]>=bundle['protocol']['validation_end_exclusive'] for d in decisions):
            return abstain('OUTSIDE_DEVELOPMENT_PERIOD')
        if not decisions[-1]['window_candidate']:
            return abstain(decisions[-1]['window_reason'])
        measurements=[Measurement(datetime.fromisoformat(r['interval_start_utc']),
            float(r['ac_power_kw']),float(r['poa_irradiance_w_m2']),float(r['ambient_temperature_c'])) for r in rows]
    except (ContractError,KeyError,ValueError,TypeError,AttributeError,OverflowError):
        return abstain('INVALID_MEASUREMENT_CONTRACT')
    if not weather_mask(measurements,bundle['weather_bounds']).all():
        return abstain('OUTSIDE_TRAINING_WEATHER_RANGE')
    with threadpool_limits(limits=1):
        _,expected,features,ends=model_windows(bundle['reference'],measurements,bundle['weather_bounds'])
        if not len(features):return abstain('NON_POSITIVE_EXPECTED_POWER')
        score=float(-bundle['detector'].score_samples(features)[0])
    if not math.isfinite(score):return abstain('NON_FINITE_SCORE')
    positive=bool((features[0]>0).all())
    anomaly=bool(positive and score>=bundle['score_threshold'])
    rule_threshold=bundle['rule_threshold']
    return {'status':'SCORED','model_id':'pvdaq2107-model1-v2',
        'scientific_status':'OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED',
        'source_kind':'PUBLIC_DATASET','generation_method':'DATASET_REPLAY',
        'window_start_utc':decisions[-1]['window_start_utc'],
        'window_end_exclusive_utc':decisions[-1]['window_end_exclusive_utc'],
        'observed_power_kw':measurements[-1].power_kw,'expected_power_kw':float(expected[-1]),
        'relative_power_deficit':float(features[0,0]),'mean_relative_power_deficit':float(features[0,1]),
        'score':score,'score_method':'negative_score_samples','score_threshold':bundle['score_threshold'],
        'is_anomaly':anomaly,'signal':'UNDERPERFORMANCE_TO_REVIEW' if anomaly else 'NO_SIGNAL',
        'baseline_flag':bool(positive and rule_threshold is not None and features[0,1]>=rule_threshold)}
