from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app import create_app
from forecast.runtime import predict

KEY='fixture-only-internal-solar-model-key-2026'


class SolarModelsApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=create_app(api_key=KEY);cls.client=TestClient(cls.app);cls.client.__enter__()
        cls.headers={'X-SIIP-AI-Key':KEY}
        cls.payload=json.loads((Path(__file__).resolve().parents[1]/'anomaly/artifacts/v2/example_window.json').read_text())

    @classmethod
    def tearDownClass(cls):cls.client.__exit__(None,None,None)

    def test_all_three_models_are_present_with_distinct_provenance(self):
        response=self.client.get('/v1/pv/laboratory',headers=self.headers)
        self.assertEqual(200,response.status_code)
        body=response.json();self.assertEqual(3894,len(body['classification']['cases']))
        self.assertEqual(1116,body['forecast']['report']['evaluated'])
        self.assertEqual('HISTORICAL_SOLAR_LABORATORY_NOT_SELECTED_INSTALLATION',body['scope'])
        self.assertFalse(body['classification']['report']['all_applicable_targets_met'])

    def test_all_routes_require_internal_authentication(self):
        for path in ('/v1/pv/classification/predict','/v1/pv/forecast/predict'):
            self.assertEqual(401,self.client.post(path,json={}).status_code)
        self.assertEqual(401,self.client.get('/v1/pv/laboratory').status_code)

    def test_classification_infers_real_cases_without_accepting_client_features(self):
        lab=self.app.state.laboratory
        for label in ('0','1'):
            row=next(r for r in lab.rows if r['status']=='eligible' and r['label']==label)
            response=self.client.post('/v1/pv/classification/predict',json={'minute':row['minute']},headers=self.headers)
            self.assertEqual(200,response.status_code)
            body=response.json();self.assertEqual(row['minute'],body['minute']);self.assertTrue(body['decision_path'])
            self.assertIn(body['prediction']['classe'],('normal','ombrage'))
        self.assertEqual(422,self.client.post('/v1/pv/classification/predict',json={'minute':row['minute'],'gti_w_m2':999},headers=self.headers).status_code)

    def test_missing_and_unknown_cases_are_never_normal(self):
        lab=self.app.state.laboratory;row=next(r for r in lab.rows if r['status']!='eligible')
        response=self.client.post('/v1/pv/classification/predict',json={'minute':row['minute']},headers=self.headers)
        self.assertEqual('indéterminé',response.json()['prediction']['classe'])
        self.assertEqual(422,self.client.post('/v1/pv/classification/predict',json={'minute':'2022-01-01T12:00:00+04:00'},headers=self.headers).status_code)

    def test_forecast_http_matches_saved_runtime_and_preserves_horizon(self):
        response=self.client.post('/v1/pv/forecast/predict',json=self.payload,headers=self.headers)
        self.assertEqual(200,response.status_code)
        expected=predict(self.payload,self.app.state.laboratory.forecast)
        self.assertEqual(expected['forecast_kw'],response.json()['forecast_kw'])
        self.assertEqual(expected['target_start_utc'],response.json()['target_start_utc'])
        payload=deepcopy(self.payload);payload['observations'][-1]['poa_irradiance_w_m2']='1'
        self.assertEqual('ABSTAINED',self.client.post('/v1/pv/forecast/predict',json=payload,headers=self.headers).json()['status'])

    def test_busy_slot_blocks_all_predictions_and_releases(self):
        lab=self.app.state.laboratory;row=lab.rows[0];slot=self.app.state.inference_slot;slot.acquire()
        try:
            self.assertEqual(503,self.client.post('/v1/pv/classification/predict',json={'minute':row['minute']},headers=self.headers).status_code)
            self.assertEqual(503,self.client.post('/v1/pv/forecast/predict',json=self.payload,headers=self.headers).status_code)
        finally:slot.release()


if __name__=='__main__':unittest.main()
