"""Fixtures synthétiques exclusivement destinées aux tests de contrat logiciel."""
from copy import deepcopy
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

SRC=Path(__file__).resolve().parents[1]/'src'
sys.path.insert(0,str(SRC))
from input_quality import ContractError, check_contract, inspect_rows, pinned_zone
from qualify_dataset import CONTRACT_PATH, SPLITS_PATH, qualify
from prepare_dataset import DATASET_NAME, MODEL_DIR, sha256


class InputContractTests(unittest.TestCase):
    def setUp(self):
        self.contract=json.loads(CONTRACT_PATH.read_text(encoding='utf-8'))
        self.splits=json.loads(SPLITS_PATH.read_text(encoding='utf-8'))

    def rows(self,count=4,start='2024-07-01T18:00:00+00:00'):
        first=datetime.fromisoformat(start)
        zone=pinned_zone(self.contract['timezone'])
        result=[]
        for i in range(count):
            at=first+i*timedelta(minutes=15)
            result.append({'dataset_id':self.contract['dataset_id'],'system_id':'2107',
                           'interval_start_utc':at.isoformat(),
                           'interval_start_local':at.astimezone(zone).isoformat(),
                           'ac_power_kw':'120','poa_irradiance_w_m2':'600','ambient_temperature_c':'20',
                           'poa_samples':'3','missing_fields':'','measurement_complete':'1'})
        return result

    def test_contiguous_hour_is_candidate_without_creating_features(self):
        result=inspect_rows(self.rows(),self.contract,self.splits)
        self.assertEqual([0,0,0,1],[d['window_candidate'] for d in result])
        self.assertEqual('2024-07-01T19:00:00+00:00',result[-1]['window_end_exclusive_utc'])
        self.assertNotIn('score',result[-1])

    def test_missing_measurement_resets_history_instead_of_filling_zero(self):
        rows=self.rows(9)
        rows[4].update(poa_irradiance_w_m2='',poa_samples='2',missing_fields='poa_irradiance_w_m2',measurement_complete='0')
        result=inspect_rows(rows,self.contract,self.splits)
        self.assertEqual('MISSING_MEASUREMENTS',result[4]['window_reason'])
        self.assertEqual([3,8],[i for i,d in enumerate(result) if d['window_candidate']])

    def test_zero_is_valid_for_review_but_excluded_from_training_windows(self):
        rows=self.rows();rows[1]['ac_power_kw']='0'
        result=inspect_rows(rows,self.contract,self.splits)
        self.assertEqual(1,result[-1]['window_candidate'])
        self.assertEqual(0,result[-1]['positive_training_window_candidate'])

    def test_irradiance_boundary_and_negative_power(self):
        for power,poa,reason in [('0','100','ELIGIBLE_MEASUREMENT'),('1','99.99','LOW_IRRADIANCE'),('-1','500','NEGATIVE_POWER')]:
            with self.subTest(reason=reason):
                rows=self.rows(1);rows[0].update(ac_power_kw=power,poa_irradiance_w_m2=poa)
                self.assertEqual(reason,inspect_rows(rows,self.contract,self.splits)[0]['measurement_reason'])

    def test_gap_and_duplicate_are_not_a_continuous_window(self):
        rows=self.rows(5);del rows[1]
        self.assertFalse(any(d['window_candidate'] for d in inspect_rows(rows,self.contract,self.splits)))
        with self.assertRaises(ContractError):
            inspect_rows([rows[0],rows[0]],self.contract,self.splits)

    def test_partition_boundary_clears_window(self):
        # Minuit local du 1er août : trois intervalles train, puis validation.
        rows=self.rows(7,'2024-08-01T06:15:00+00:00')
        result=inspect_rows(rows,self.contract,self.splits)
        self.assertEqual(['train']*3+['validation']*4,[d['split'] for d in result])
        self.assertEqual([6],[i for i,d in enumerate(result) if d['window_candidate']])

    def test_overlapping_partitions_refused(self):
        self.splits['periods']['validation']['start']='2024-07-31'
        with self.assertRaises(ContractError):
            check_contract(self.contract,self.splits)

    def test_wrong_site_units_or_policy_refused(self):
        rows=self.rows(1);rows[0]['system_id']='9999'
        with self.assertRaises(ContractError):inspect_rows(rows,self.contract,self.splits)
        self.contract['measurement_units']['ac_power_kw']='W'
        with self.assertRaises(ContractError):inspect_rows(self.rows(1),self.contract,self.splits)

    def test_nan_partial_poa_and_false_complete_refused(self):
        for changes in ({'ac_power_kw':'NaN'},{'poa_samples':'2'},{'measurement_complete':'0'}):
            with self.subTest(changes=changes):
                rows=self.rows(1);rows[0].update(changes)
                with self.assertRaises(ContractError):inspect_rows(rows,self.contract,self.splits)

    def test_utc_and_local_must_match_instant_and_dst(self):
        rows=self.rows(1)
        rows[0]['interval_start_local']='2024-07-01T10:00:00-08:00'
        with self.assertRaises(ContractError):inspect_rows(rows,self.contract,self.splits)
        # Le passage à l'heure d'été est continu en UTC malgré le saut d'heure locale.
        rows=self.rows(4,'2024-03-10T09:30:00+00:00')
        self.assertEqual(1,inspect_rows(rows,self.contract,self.splits)[-1]['window_candidate'])

    def test_modified_csv_is_refused_before_any_raw_access(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/'modified.csv';path.write_text('modified',encoding='utf-8')
            with self.assertRaisesRegex(ContractError,'CSV'):
                qualify(path,SPLITS_PATH,CONTRACT_PATH,Path(temp)/'no-raw-files')


class QualificationIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs=[MODEL_DIR/'data/prepared'/DATASET_NAME,SPLITS_PATH,
                    MODEL_DIR/'artifacts/model1_pvdaq2107_v1.joblib',
                    MODEL_DIR/'artifacts/training_summary.json',MODEL_DIR/'artifacts/evaluation_summary.json']
        cls.before={str(p):sha256(p) for p in cls.inputs}
        cls.summary,cls.decisions=qualify(cls.inputs[0],SPLITS_PATH,CONTRACT_PATH,MODEL_DIR/'data/raw')

    def test_inputs_and_fitted_artifact_are_unchanged(self):
        self.assertEqual(self.before,{str(p):sha256(p) for p in self.inputs})
        self.assertTrue(self.summary['reconstruction_matches_existing_dataset'])

    def test_real_windows_reconcile_with_existing_eda_and_pilot(self):
        parts=self.summary['partitions']
        training=json.loads((MODEL_DIR/'artifacts/training_summary.json').read_text(encoding='utf-8'))
        evaluation=json.loads((MODEL_DIR/'artifacts/evaluation_summary.json').read_text(encoding='utf-8'))
        self.assertEqual(training['normal_proxy']['detector_train_windows_total'],parts['train']['positive_training_window_candidates'])
        self.assertEqual(training['validation']['detector_windows'],parts['validation']['window_candidates_before_reference_prediction'])
        self.assertEqual(evaluation['coverage']['detector_scored_windows'],parts['test']['window_candidates_before_reference_prediction'])
        for name,data in parts.items():
            self.assertEqual(data['intervals'],sum(data['window_reasons_exclusive'].values()),name)

    def test_each_real_candidate_uses_four_existing_rows_of_its_own_split(self):
        from datetime import datetime
        by_time={d['interval_start_utc']:d for d in self.decisions}
        for decision in self.decisions:
            if not decision['window_candidate']:continue
            at=datetime.fromisoformat(decision['interval_start_utc'])
            members=[by_time[(at-timedelta(minutes=15*i)).isoformat()] for i in range(4)]
            self.assertTrue(all(d['reference_candidate'] and d['split']==decision['split'] for d in members))


if __name__=='__main__':
    unittest.main()
