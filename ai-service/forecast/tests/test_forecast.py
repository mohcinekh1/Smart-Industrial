import csv
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from forecast.runtime import ROOT,load,predict,features,digest,estimate
from forecast.train import prepare,partition


class ForecastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle,cls.manifest=load()
        cls.payload=json.loads((ROOT.parent/'anomaly/artifacts/v2/example_window.json').read_text())

    def test_saved_forecast_matches_temporal_evaluation(self):
        result=predict(self.payload,self.bundle)
        with (ROOT/'artifacts/evaluation_predictions.csv').open(encoding='utf-8',newline='') as stream:
            rows=list(csv.DictReader(stream))
        row=next(r for r in rows if r['last_interval_utc']==self.payload['observations'][-1]['interval_start_utc'])
        self.assertEqual('FORECASTED',result['status'])
        self.assertAlmostEqual(float(row['forecast_kw']),result['forecast_kw'],places=10)
        self.assertEqual(row['target_start_utc'],result['target_start_utc'])
        self.assertEqual(float(self.payload['observations'][-1]['ac_power_kw']),result['persistence_kw'])

    def test_missing_low_irradiance_and_wrong_units_abstain(self):
        for modification in ('missing','irradiance','units','nan','time'):
            payload=deepcopy(self.payload)
            if modification=='missing':payload['observations'][-1].update(ac_power_kw='',measurement_complete='0',missing_fields='ac_power_kw')
            if modification=='irradiance':payload['observations'][-1]['poa_irradiance_w_m2']='1'
            if modification=='units':payload['units']['ac_power_kw']='W'
            if modification=='nan':payload['observations'][-1]['ac_power_kw']='nan'
            if modification=='time':payload['observations'][-1]['interval_start_utc']='2024-09-01T15:44:00+00:00'
            self.assertEqual('ABSTAINED',predict(payload,self.bundle)['status'])

    def test_out_of_training_range_abstains_instead_of_clipping_input(self):
        payload=deepcopy(self.payload);payload['observations'][-1]['ac_power_kw']='999999'
        self.assertEqual('OUTSIDE_TRAINING_RANGE',predict(payload,self.bundle)['reason'])

    def test_features_do_not_read_target_or_label_fields(self):
        rows=self.payload['observations'];expected=features(rows)
        changed=[r|{'target_power_kw':'999999','future_irradiance':'999999','label':'1'} for r in rows]
        np.testing.assert_array_equal(expected,features(changed))

    def test_splits_windows_and_metrics_reproduce_from_saved_model(self):
        groups,audit,_,_=prepare();self.assertEqual(0,audit['duplicates'])
        for name,rows in groups.items():
            self.assertTrue(all(partition(datetime.fromisoformat(r[3]).astimezone(ZoneInfo('America/Los_Angeles')).date().isoformat())==name for r in rows))
        x=np.asarray([r[0] for r in groups['evaluation']]);y=np.asarray([r[1] for r in groups['evaluation']])
        allowed=((x[:,:6]>=self.bundle['minimum'])&(x[:,:6]<=self.bundle['maximum'])).all(axis=1)
        predicted=estimate(self.bundle,x[allowed]);report=json.loads((ROOT/'artifacts/evaluation.json').read_text())
        self.assertEqual(int(allowed.sum()),report['evaluated'])
        self.assertAlmostEqual(np.mean(abs(predicted-y[allowed])),report['evaluation'][self.bundle['selected']]['mae_kw'],places=10)
        self.assertLess(groups['train'][-1][3],groups['validation'][0][2])
        self.assertLess(groups['validation'][-1][3],groups['evaluation'][0][2])

    def test_artifact_and_protocol_are_fingerprinted(self):
        self.assertEqual(digest(ROOT/'protocol.json'),self.bundle['protocol_sha256'])
        self.assertEqual(digest(ROOT/'artifacts/model.joblib'),self.manifest['sha256'])


if __name__=='__main__':unittest.main()
