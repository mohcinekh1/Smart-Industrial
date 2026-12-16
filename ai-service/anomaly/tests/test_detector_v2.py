"""Tests logiciels du candidat v2 ; les modifications synthétiques ne sont pas des labels incidents."""
from copy import deepcopy
import csv
from datetime import datetime, timedelta
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

SRC=Path(__file__).resolve().parents[1]/'src'
sys.path.insert(0,str(SRC))
from detector_v2 import ARTIFACT_DIR, BUNDLE_NAME, load_model, predict_window
from prepare_dataset import sha256
from reference_power_v2 import fit_power_reference, inputs
from train_detector import Measurement


class ReferenceFunctionTests(unittest.TestCase):
    def test_proportional_baseline_is_fitted_to_training_only(self):
        rows=[Measurement(datetime.fromisoformat('2024-06-01T18:00:00+00:00'),p,g,20)
              for p,g in [(50,100),(100,200),(200,400)]]
        reference=fit_power_reference('irradiance_proportional',rows)
        future=Measurement(rows[0].timestamp,9999,600,20)
        self.assertAlmostEqual(300,reference.predict([future])[0])

    def test_clock_is_standard_time_in_both_winter_and_summer(self):
        rows=[Measurement(datetime.fromisoformat(stamp),100,200,20)
              for stamp in ('2024-01-15T20:00:00+00:00','2024-07-15T20:00:00+00:00')]
        x=inputs(rows,'weather_calendar_median')
        np.testing.assert_array_equal(x[:,2],[12,12])
        self.assertEqual((2,4),x.shape)

    def test_unknown_reference_and_nonfinite_features_are_refused(self):
        row=Measurement(datetime.fromisoformat('2024-07-01T18:00:00+00:00'),100,float('nan'),20)
        with self.assertRaises(ValueError):inputs([row],'weather_median')
        with self.assertRaises(ValueError):inputs([row],'unknown')


@unittest.skipUnless((ARTIFACT_DIR/'model_manifest.json').exists(),'Entraîner le candidat v2 avant les tests de rechargement')
class SavedCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle,cls.manifest=load_model()
        cls.payload=json.loads((ARTIFACT_DIR/'example_window.json').read_text(encoding='utf-8'))

    def test_reloaded_prediction_matches_real_export(self):
        with (ARTIFACT_DIR/'validation_predictions.csv').open(encoding='utf-8',newline='') as stream:
            expected=next(csv.DictReader(stream))
        result=predict_window(self.payload,self.bundle)
        self.assertEqual('SCORED',result['status'])
        self.assertAlmostEqual(float(expected['expected_power_kw']),result['expected_power_kw'],places=9)
        self.assertAlmostEqual(float(expected['score']),result['score'],places=12)
        self.assertEqual(bool(int(expected['isolation_forest_flag'])),result['is_anomaly'])
        self.assertEqual(bool(int(expected['baseline_flag'])),result['baseline_flag'])

    def test_prediction_is_repeatable_and_does_not_rewrite_weights(self):
        before=sha256(ARTIFACT_DIR/BUNDLE_NAME)
        self.assertEqual(predict_window(self.payload,self.bundle),predict_window(self.payload,self.bundle))
        self.assertEqual(before,sha256(ARTIFACT_DIR/BUNDLE_NAME))

    def test_corrupt_weights_are_blocked_before_deserialization(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            shutil.copyfile(ARTIFACT_DIR/'model_manifest.json',folder/'model_manifest.json')
            (folder/BUNDLE_NAME).write_bytes(b'corrupt-serialized-file')
            with patch('detector_v2.joblib.load') as loading:
                with self.assertRaisesRegex(ValueError,'Empreinte'):load_model(folder)
                loading.assert_not_called()

    def test_incompatible_runtime_is_blocked_before_deserialization(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            shutil.copyfile(ARTIFACT_DIR/BUNDLE_NAME,folder/BUNDLE_NAME)
            manifest=deepcopy(self.manifest);manifest['versions']['numpy']='0.0.0'
            (folder/'model_manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
            with patch('detector_v2.joblib.load') as loading:
                with self.assertRaisesRegex(ValueError,'Dépendances'):load_model(folder)
                loading.assert_not_called()

    def test_missing_measurement_produces_abstention_never_normal(self):
        payload=deepcopy(self.payload)
        payload['observations'][-1].update(ac_power_kw='',missing_fields='ac_power_kw',measurement_complete='0')
        result=predict_window(payload,self.bundle)
        self.assertEqual('ABSTAINED',result['status'])
        self.assertEqual('MISSING_MEASUREMENTS',result['reason'])
        self.assertIsNone(result['is_anomaly'])

    def test_zero_power_is_a_valid_measured_value(self):
        payload=deepcopy(self.payload);payload['observations'][-1]['ac_power_kw']='0'
        result=predict_window(payload,self.bundle)
        self.assertEqual('SCORED',result['status'])
        self.assertEqual(0,result['observed_power_kw'])

    def test_incompatible_site_units_and_nonfinite_data_abstain(self):
        for mutation in ('site','units','nan'):
            with self.subTest(mutation=mutation):
                payload=deepcopy(self.payload)
                if mutation=='site':payload['system_id']=9999
                elif mutation=='units':payload['units']['ac_power_kw']='W'
                else:payload['observations'][-1]['ac_power_kw']='NaN'
                result=predict_window(payload,self.bundle)
                self.assertEqual('ABSTAINED',result['status'])
                self.assertIsNone(result['is_anomaly'])

    def test_outside_training_weather_range_abstains(self):
        payload=deepcopy(self.payload)
        payload['observations'][-1]['ambient_temperature_c']=str(self.bundle['weather_bounds']['max'][1]+1)
        self.assertEqual('OUTSIDE_TRAINING_WEATHER_RANGE',predict_window(payload,self.bundle)['reason'])

    def test_a_gap_does_not_create_a_fake_continuous_hour(self):
        payload=deepcopy(self.payload)
        for row in payload['observations'][1:]:
            for field in ('interval_start_utc','interval_start_local'):
                row[field]=(datetime.fromisoformat(row[field])+timedelta(minutes=15)).isoformat()
        result=predict_window(payload,self.bundle)
        self.assertEqual('ABSTAINED',result['status'])
        self.assertIsNone(result['is_anomaly'])

    def test_crossing_validation_boundary_and_historical_test_abstain(self):
        payload=deepcopy(self.payload)
        for i,row in enumerate(payload['observations']):
            at=datetime.fromisoformat('2024-10-01T07:00:00+00:00')+timedelta(minutes=15*i)
            row['interval_start_utc']=at.isoformat()
            row['interval_start_local']=at.astimezone(datetime.fromisoformat(row['interval_start_local']).tzinfo).isoformat()
        self.assertEqual('OUTSIDE_DEVELOPMENT_PERIOD',predict_window(payload,self.bundle)['reason'])

    def test_folds_and_calibration_precede_validation(self):
        metric=json.loads((ARTIFACT_DIR/'validation.json').read_text(encoding='utf-8'))
        protocol=metric['protocol']
        self.assertEqual('2024-09-01',protocol['validation_start'])
        self.assertEqual(protocol['validation_start'],protocol['threshold_fit_end_exclusive'])
        for candidate in metric['reference_selection']['comparison'].values():
            for fold in candidate['folds']:
                self.assertLess(fold['last_fit_timestamp_utc'],fold['first_validation_timestamp_utc'])
                self.assertLessEqual(fold['validation_end_exclusive'],protocol['reference_fit_end_exclusive'])
        self.assertFalse(metric['test']['independent_final_test_executed'])
        self.assertFalse(metric['test']['october_2024_measurements_selected'])


if __name__=='__main__':
    unittest.main()
