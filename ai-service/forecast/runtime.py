"""Next-quarter forecast. Features use only four already completed observations."""
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import sys

import joblib
import numpy as np
from threadpoolctl import threadpool_limits

ROOT=Path(__file__).resolve().parent
AI_ROOT=ROOT.parent
sys.path.insert(0,str(AI_ROOT/'anomaly/src'))
from input_quality import inspect_rows, UNITS

FEATURES=['power_t','power_t_minus_1','power_t_minus_2','power_t_minus_3',
          'irradiance_t','temperature_t','power_ramp','irradiance_ramp',
          'target_hour_sin','target_hour_cos','target_year_sin','target_year_cos']


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def features(rows):
    power=[float(r['ac_power_kw']) for r in rows]
    irradiance=[float(r['poa_irradiance_w_m2']) for r in rows]
    target=datetime.fromisoformat(rows[-1]['interval_start_local'])+timedelta(minutes=15)
    hour=target.hour+target.minute/60
    year=target.timetuple().tm_yday
    return [*reversed(power),irradiance[-1],float(rows[-1]['ambient_temperature_c']),
            power[-1]-power[-2],irradiance[-1]-irradiance[-2],
            np.sin(2*np.pi*hour/24),np.cos(2*np.pi*hour/24),
            np.sin(2*np.pi*year/366),np.cos(2*np.pi*year/366)]


def estimate(bundle,x):
    if bundle['selected']=='persistence': return np.maximum(0,x[:,0])
    if bundle['selected']=='linear_ramp': return np.maximum(0,x[:,0]+x[:,6])
    with threadpool_limits(limits=1):
        return np.maximum(0,bundle['estimator'].predict(x))


def load():
    manifest=json.loads((ROOT/'artifacts/manifest.json').read_text(encoding='utf-8'))
    if digest(ROOT/'artifacts/model.joblib')!=manifest['sha256'] or digest(ROOT/'runtime.py')!=manifest['runtime_sha256'] or digest(ROOT/'artifacts/evaluation.json')!=manifest['report_sha256']:
        raise ValueError('Forecast artifact or runtime changed')
    from importlib.metadata import version
    if any(version(name)!=value for name,value in manifest['versions'].items()):
        raise ValueError('Forecast environment mismatch')
    bundle=joblib.load(ROOT/'artifacts/model.joblib')
    if bundle['features']!=FEATURES or bundle['protocol_sha256']!=digest(ROOT/'protocol.json'):
        raise ValueError('Forecast contract mismatch')
    return bundle,manifest


def predict(payload,bundle):
    if payload.get('system_id')!=2107 or payload.get('units')!=UNITS:
        return {'status':'ABSTAINED','reason':'INCOMPATIBLE_SITE_OR_UNITS'}
    rows=payload.get('observations',[])
    try:
        if len(rows)!=4: raise ValueError('Four intervals required')
        checked=inspect_rows(rows,bundle['input_contract'],bundle['splits'])
        if not checked[-1]['window_candidate']:
            return {'status':'ABSTAINED','reason':checked[-1]['window_reason']}
        if rows[-1]['interval_start_local'][:10]>='2024-10-01':
            return {'status':'ABSTAINED','reason':'OUTSIDE_DEVELOPMENT_PERIOD'}
        x=np.asarray([features(rows)])
    except (ValueError,KeyError,TypeError,OverflowError):
        return {'status':'ABSTAINED','reason':'INVALID_MEASUREMENT_CONTRACT'}
    # Bounds fixed on training only; no forced output outside the studied weather/power range.
    if ((x[0,:6]<bundle['minimum']) | (x[0,:6]>bundle['maximum'])).any():
        return {'status':'ABSTAINED','reason':'OUTSIDE_TRAINING_RANGE'}
    value=float(estimate(bundle,x)[0]); radius=bundle['validation_absolute_error_q90']
    issued=datetime.fromisoformat(rows[-1]['interval_start_utc'])+timedelta(minutes=15)
    return {'status':'FORECASTED','issued_at_utc':issued.isoformat(),
            'target_start_utc':issued.isoformat(),'target_end_utc':(issued+timedelta(minutes=15)).isoformat(),
            'forecast_kw':value,'persistence_kw':float(x[0,0]),
            'empirical_lower_kw':max(0,value-radius),'empirical_upper_kw':value+radius,
            'method':bundle['selected']}
