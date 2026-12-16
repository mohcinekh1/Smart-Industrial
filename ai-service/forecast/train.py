"""Reproducible audit -> fixed-protocol training -> temporal evaluation."""
import argparse
from collections import Counter
import csv
from datetime import datetime,timedelta
from importlib.metadata import version
import json
from pathlib import Path
import platform
import sys

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from forecast.runtime import ROOT,AI_ROOT,FEATURES,digest,features,estimate,inspect_rows


def partition(day):
    if day<'2024-08-01':return 'train'
    if day<'2024-09-01':return 'validation'
    if day<'2024-10-01':return 'evaluation'
    return None


def prepare():
    protocol=json.loads((ROOT/'protocol.json').read_text())
    path=AI_ROOT/'anomaly/data/prepared/pvdaq2107_2024_15min.csv'
    if digest(path)!=protocol['dataset_sha256']:raise ValueError('Dataset changed')
    with path.open(encoding='utf-8',newline='') as stream:
        rows=list(csv.DictReader(stream))
    contract=json.loads((AI_ROOT/'anomaly/data/contracts/pvdaq2107_model1_v1.json').read_text())
    splits=json.loads((AI_ROOT/'anomaly/data/manifests/splits.json').read_text())
    checked=inspect_rows(rows,contract,splits)
    groups={k:[] for k in ('train','validation','evaluation')}; reasons=Counter()
    for i in range(3,len(rows)-1):
        row,target=rows[i],rows[i+1]
        group=partition(target['interval_start_local'][:10])
        if group is None:continue
        history=rows[i-3:i+1]
        if not checked[i]['window_candidate']:reasons[checked[i]['window_reason']]+=1;continue
        if any(partition(r['interval_start_local'][:10])!=group for r in history):reasons['SPLIT_BOUNDARY']+=1;continue
        if datetime.fromisoformat(target['interval_start_utc'])!=datetime.fromisoformat(row['interval_start_utc'])+timedelta(minutes=15):
            reasons['MISSING_TARGET_INTERVAL']+=1;continue
        if target['ac_power_kw']=='' or not np.isfinite(float(target['ac_power_kw'])) or float(target['ac_power_kw'])<0:
            reasons['INVALID_TARGET']+=1;continue
        groups[group].append((features(history),float(target['ac_power_kw']),row['interval_start_utc'],target['interval_start_utc']))
    audit={'dataset_sha256':digest(path),'protocol_sha256':digest(ROOT/'protocol.json'),
           'rows':len(rows),'duplicates':len(rows)-len({r['interval_start_utc'] for r in rows}),
           'missing_by_field':{k:sum(not r[k] for r in rows) for k in ('ac_power_kw','poa_irradiance_w_m2','ambient_temperature_c')},
           'excluded_reasons':dict(reasons),'partitions':{k:{'n':len(v),'first_target':v[0][3],'last_target':v[-1][3],
               'mean_target_kw':float(np.mean([r[1] for r in v]))} for k,v in groups.items()},
           'features':FEATURES,'future_weather_used':False,'cross_partition_windows':0}
    return groups,audit,contract,splits


def metrics(y,p):
    error=p-y
    return {'n':len(y),'mae_kw':float(np.mean(abs(error))),'rmse_kw':float(np.sqrt(np.mean(error**2))),
            'bias_kw':float(np.mean(error))}


def run(audit_only=False):
    groups,audit,contract,splits=prepare(); output=ROOT/'artifacts';output.mkdir(exist_ok=True)
    (output/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    if audit_only:print(json.dumps(audit,indent=2));return
    data={k:(np.asarray([r[0] for r in v]),np.asarray([r[1] for r in v])) for k,v in groups.items()}
    train_x,train_y=data['train'];valid_x,valid_y=data['validation']
    candidates={'persistence':None,'linear_ramp':None,'ridge':make_pipeline(StandardScaler(),Ridge(alpha=10)),
        'hist_gradient_boosting':HistGradientBoostingRegressor(max_iter=150,max_leaf_nodes=7,learning_rate=.1,
            l2_regularization=1,early_stopping=False,random_state=2107)}
    validation={}; predictions={}
    for name,estimator in candidates.items():
        with threadpool_limits(limits=1):
            if estimator is not None:estimator.fit(train_x,train_y)
            predicted=estimate({'selected':name,'estimator':estimator},valid_x)
        predictions[name]=predicted;validation[name]=metrics(valid_y,predicted)
    selected=min(validation,key=lambda k:validation[k]['mae_kw'])
    bundle={'selected':selected,'estimator':candidates[selected],'features':FEATURES,'input_contract':contract,'splits':splits,
            'protocol_sha256':digest(ROOT/'protocol.json'),'minimum':train_x[:,:6].min(axis=0),'maximum':train_x[:,:6].max(axis=0),
            'validation_absolute_error_q90':float(np.quantile(abs(predictions[selected]-valid_y),.90))}
    eval_x,eval_y=data['evaluation'];allowed=((eval_x[:,:6]>=bundle['minimum'])&(eval_x[:,:6]<=bundle['maximum'])).all(axis=1)
    evaluations={};eval_predictions={}
    for name,estimator in candidates.items():
        predicted=estimate({'selected':name,'estimator':estimator},eval_x[allowed]);eval_predictions[name]=predicted
        evaluations[name]=metrics(eval_y[allowed],predicted)
    report={'model_id':'pvdaq2107-forecast-v1','status':'EXPERIMENTAL_TEMPORAL_HOLDOUT_SAME_SITE',
            'selected':selected,'validation':validation,'evaluation':evaluations,
            'evaluation_candidates':len(eval_y),'evaluated':int(allowed.sum()),'out_of_training_range':int((~allowed).sum()),
            'improvement_over_persistence_pct':100*(1-evaluations[selected]['mae_kw']/evaluations['persistence']['mae_kw']),
            'empirical_validation_error_q90_kw':bundle['validation_absolute_error_q90'],
            'empirical_evaluation_band_coverage':float(np.mean(abs(eval_predictions[selected]-eval_y[allowed])<=bundle['validation_absolute_error_q90'])),
            'limits':['One site; previously explored historical data; no independent-site qualification.',
                      'No future weather; cloud transients can remain unpredictable.',
                      'Forecast actual production, not healthy expected power or remaining life.',
                      'Uncertainty band describes August residuals; it is not guaranteed coverage.']}
    joblib.dump(bundle,output/'model.joblib')
    with (output/'evaluation_predictions.csv').open('w',encoding='utf-8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=['last_interval_utc','target_start_utc','observed_kw','forecast_kw','persistence_kw']);writer.writeheader()
        for r,p in zip([r for r,a in zip(groups['evaluation'],allowed,strict=True) if a],eval_predictions[selected],strict=True):
            writer.writerow(dict(zip(writer.fieldnames,[r[2],r[3],r[1],p,r[0][0]],strict=True)))
    manifest={'sha256':digest(output/'model.joblib'),'runtime_sha256':digest(ROOT/'runtime.py'),
        'protocol_sha256':digest(ROOT/'protocol.json'),'dataset_sha256':audit['dataset_sha256'],
        'python':platform.python_version(),'versions':{k:version(k) for k in ('numpy','scikit-learn','joblib','scipy','tzdata')},
        'evaluation_sha256':digest(output/'evaluation_predictions.csv')}
    (output/'evaluation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    manifest['report_sha256']=digest(output/'evaluation.json')
    manifest['training_code_sha256']=digest(ROOT/'train.py')
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--audit-only',action='store_true');run(parser.parse_args().audit_only)
