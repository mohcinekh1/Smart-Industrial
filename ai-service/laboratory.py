"""Verified historical model evidence and inference on a fixed PV Reunion record.

This laboratory is never a classifier for the selected PVDAQ installation.
"""
import csv
import json
from pathlib import Path
import sys

import numpy as np
from threadpoolctl import threadpool_limits

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'classification/src'))
from classifier import load_bundle,rows_for,predict_window,input_row,scores
from prepare_windows import PREPARED,load_protocol,FEATURES
from audit_inverter import file_hash
from forecast.runtime import load as load_forecast,digest


class SolarLaboratory:
    def __init__(self):
        self.classifier,self.fit=load_bundle()
        from importlib.metadata import version
        if any(version(name)!=expected for name,expected in self.fit['environment'].items() if name!='python'):
            raise ValueError('Classification environment changed')
        for name in ('classifier.py','prepare_windows.py'):
            if file_hash(ROOT/'classification/src'/name,'sha256')!=self.fit['source_hashes'][name]:
                raise ValueError('Classification runtime changed')
        self.rows,self.data_hash=rows_for('test',PREPARED,load_protocol())
        self.by_minute={r['minute']:r for r in self.rows}
        self.classification_report=json.loads((ROOT/'classification/artifacts/evaluation_summary.json').read_text(encoding='utf-8'))
        if self.classification_report['test_csv_sha256']!=self.data_hash or self.classification_report['model_artifact_sha256']!=self.fit['artifact_sha256']:
            raise ValueError('Classification report provenance mismatch')
        self.forecast,self.forecast_manifest=load_forecast()
        self.forecast_report=json.loads((ROOT/'forecast/artifacts/evaluation.json').read_text(encoding='utf-8'))
        if digest(ROOT/'forecast/artifacts/evaluation_predictions.csv')!=self.forecast_manifest['evaluation_sha256']:
            raise ValueError('Forecast evaluation changed')
        directory=ROOT/'anomaly/artifacts/v2'
        manifest=json.loads((directory/'model_manifest.json').read_text(encoding='utf-8'))
        for name in ('validation.json','validation_predictions.csv'):
            if file_hash(directory/name,'sha256')!=manifest['output_sha256'][name]:raise ValueError('Model 1 evidence changed')
        self.anomaly_report=json.loads((directory/'validation.json').read_text(encoding='utf-8'))
        self.anomaly_series=[]
        for row in csv.DictReader((directory/'validation_predictions.csv').read_text(encoding='utf-8').splitlines()):
            # Only the two imported development days. The original timestamps are preserved.
            from datetime import datetime
            from zoneinfo import ZoneInfo
            local=datetime.fromisoformat(row['window_last_interval_utc']).astimezone(ZoneInfo('America/Los_Angeles'))
            if local.date().isoformat() not in ('2024-09-01','2024-09-02'):continue
            self.anomaly_series.append({'at':row['window_last_interval_utc'],'expected':float(row['expected_power_kw']),
                'observed':float(row['observed_power_kw']),'flag':row['isolation_forest_flag']=='1','day':local.date().isoformat()})
        self.forecast_series=[]
        for row in csv.DictReader((ROOT/'forecast/artifacts/evaluation_predictions.csv').read_text(encoding='utf-8').splitlines()):
            from datetime import datetime
            from zoneinfo import ZoneInfo
            day=datetime.fromisoformat(row['last_interval_utc']).astimezone(ZoneInfo('America/Los_Angeles')).date().isoformat()
            if day not in ('2024-09-01','2024-09-02'):continue
            self.forecast_series.append({'at':row['target_start_utc'],'day':day,'observed':float(row['observed_kw']),
                'forecast':float(row['forecast_kw']),'persistence':float(row['persistence_kw'])})

    def evidence(self):
        def number(row,key):return None if row[key]=='' else float(row[key])
        return {'schema_version':1,'scope':'HISTORICAL_SOLAR_LABORATORY_NOT_SELECTED_INSTALLATION',
            'anomaly':{'model_id':'pvdaq2107-model1-v2','report':self.anomaly_report['validation_september'],
                'series':self.anomaly_series},
            'classification':{'model_id':'model2_pv_reunion_v1','model_sha256':self.fit['artifact_sha256'],
                'dataset_sha256':self.data_hash,'report':self.classification_report,
                'cases':[{'minute':r['minute'],'status':r['status'],'power_w':number(r,'ac_power_w'),
                    'label':int(r['label']) if r['label'] in ('0','1') else None} for r in self.rows]},
            'forecast':{'model_id':'pvdaq2107-forecast-v1','model_sha256':self.forecast_manifest['sha256'],
                'report':self.forecast_report,'series':self.forecast_series}}

    def classify(self,minute):
        if minute not in self.by_minute:raise ValueError('Unknown audited minute')
        row=self.by_minute[minute]
        with threadpool_limits(limits=1):
            prediction=predict_window(self.classifier,row)
        result={'model_id':'model2_pv_reunion_v1','model_sha256':self.fit['artifact_sha256'],
            'dataset_sha256':self.data_hash,'scope':'PV_REUNION_INVERTER_1_EXPERIMENT_ONLY',
            'minute':minute,'scientific_status':'EXPERIMENTAL_NOT_OPERATIONALLY_VALIDATED',
            'truth_label':row['label'] if row['label'] in ('0','1') else None,
            'source_quality':row['status'],'prediction':prediction,
            'measurements':{k:None if row[k]=='' else float(row[k]) for k in FEATURES if k!='power_per_gti'},
            'decision_path':[],'baseline_flag':None,'score_threshold':self.classifier['candidates'][self.classifier['selected']]['threshold']}
        if prediction['classe']=='indéterminé':return result
        x=np.asarray([input_row(row,self.classifier['min_gti'])]); estimator=self.classifier['candidates']['arbre']['estimator']
        with threadpool_limits(limits=1):
            result['baseline_flag']=bool(scores('regle_simple',self.classifier['candidates']['regle_simple'],x,self.classifier['baseline_coefficient'])[0]>=self.classifier['candidates']['regle_simple']['threshold'])
            nodes=estimator.decision_path(x).indices
        for node in nodes:
            feature=estimator.tree_.feature[node]
            if feature<0:continue
            value=float(x[0,feature]);threshold=float(estimator.tree_.threshold[node])
            result['decision_path'].append({'feature':FEATURES[feature],'value':value,'threshold':threshold,
                'operator':'<=' if value<=threshold else '>'})
        return result
