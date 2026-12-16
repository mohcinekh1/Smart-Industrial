"""Recette HTTP interne sur le vrai candidat local, sans entraîner dans une route."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

AI_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(AI_ROOT))
from app import create_app
from detector_v2 import ARTIFACT_DIR, predict_window
from fastapi.testclient import TestClient

TEST_KEY='fixture-only-internal-api-key-not-for-real-use'


class InferenceApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=create_app(api_key=TEST_KEY)
        cls.client=TestClient(cls.app)
        cls.client.__enter__()
        cls.payload=json.loads((ARTIFACT_DIR/'example_window.json').read_text(encoding='utf-8'))
        cls.headers={'X-SIIP-AI-Key':TEST_KEY}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None,None,None)

    def test_health_is_explicit_about_scientific_status(self):
        response=self.client.get('/health')
        self.assertEqual(200,response.status_code)
        self.assertEqual('OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED',response.json()['scientific_status'])

    def test_missing_or_wrong_internal_key_is_denied(self):
        for headers in ({},{'X-SIIP-AI-Key':'wrong'}):
            response=self.client.post('/v1/pv/anomaly/predict',json=self.payload,headers=headers)
            self.assertEqual(401,response.status_code)
            self.assertNotIn(TEST_KEY,response.text)

    def test_api_and_python_inference_match(self):
        response=self.client.post('/v1/pv/anomaly/predict',json=self.payload,headers=self.headers)
        self.assertEqual(200,response.status_code,response.text)
        expected=predict_window(self.payload,self.app.state.bundle)
        result=response.json()
        self.assertEqual(expected['status'],result['status'])
        self.assertAlmostEqual(expected['score'],result['score'],places=12)
        self.assertIn('correlation_id',result)
        self.assertEqual(64,len(result['model_sha256']))

    def test_missing_data_returns_abstention(self):
        payload=deepcopy(self.payload)
        payload['observations'][-1].update(ac_power_kw='',measurement_complete='0',missing_fields='ac_power_kw')
        response=self.client.post('/v1/pv/anomaly/predict',json=payload,headers=self.headers)
        self.assertEqual(200,response.status_code)
        self.assertEqual('ABSTAINED',response.json()['status'])
        self.assertIsNone(response.json()['is_anomaly'])

    def test_extra_fields_and_window_size_are_rejected(self):
        for case in ('extra','short','long','units'):
            payload=deepcopy(self.payload)
            if case=='extra':payload['model_path']='untrusted.joblib'
            if case=='short':payload['observations'].pop()
            if case=='long':payload['observations'].append(payload['observations'][0])
            if case=='units':payload['units']['ac_power_kw']='W'
            response=self.client.post('/v1/pv/anomaly/predict',json=payload,headers=self.headers)
            self.assertEqual(422,response.status_code,response.text)
            self.assertNotIn('untrusted.joblib',response.text)

    def test_large_and_chunked_bodies_are_bounded(self):
        for content in (b'x'*17000,iter([b'x'*9000,b'x'*9000])):
            response=self.client.post('/v1/pv/anomaly/predict',content=content,headers=self.headers)
            self.assertEqual(413,response.status_code)

    def test_concurrent_analysis_is_bounded_and_slot_released(self):
        slot=self.app.state.inference_slot
        slot.acquire()
        try:
            response=self.client.post('/v1/pv/anomaly/predict',json=self.payload,headers=self.headers)
            self.assertEqual(503,response.status_code)
        finally:
            slot.release()
        response=self.client.post('/v1/pv/anomaly/predict',json=self.payload,headers=self.headers)
        self.assertEqual(200,response.status_code)

    def test_invalid_artifact_prevents_startup(self):
        with patch('app.load_model',side_effect=ValueError('Invalid artifact')):
            with self.assertRaises(ValueError):
                with TestClient(create_app(api_key=TEST_KEY)):
                    pass

    def test_no_training_endpoint_exists(self):
        response=self.client.post('/train',json={},headers=self.headers)
        self.assertEqual(404,response.status_code)

    def test_short_key_prevents_startup(self):
        with self.assertRaises(RuntimeError):
            with TestClient(create_app(api_key='short')):
                pass

    def test_failure_returns_generic_error_and_releases_slot(self):
        with patch('app.predict_window',side_effect=RuntimeError('fixture-private-internal-details')):
            with self.assertLogs('siip.ai',level='ERROR'):
                response=self.client.post('/v1/pv/anomaly/predict',json=self.payload,headers=self.headers)
        self.assertEqual(500,response.status_code)
        self.assertEqual('ANALYSIS_FAILED',response.json()['code'])
        self.assertNotIn('fixture-private-internal-details',response.text)
        self.assertEqual(200,self.client.post('/v1/pv/anomaly/predict',json=self.payload,headers=self.headers).status_code)


if __name__=='__main__':
    unittest.main()
