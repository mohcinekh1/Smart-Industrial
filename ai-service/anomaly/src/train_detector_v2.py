"""Entraînement v2 reproductible, sélection temporelle et validation développement."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
from sklearn.ensemble import IsolationForest
from threadpoolctl import threadpool_limits

from detector_v2 import ARTIFACT_DIR, BUNDLE_NAME, RUNTIME_FILES, model_windows
from input_quality import UNITS, check_contract, pinned_zone
from prepare_dataset import DATASET_NAME, MODEL_DIR, sha256
from reference_power_v2 import KINDS, fit_power_reference
from train_detector import load_periods

PROTOCOL=MODEL_DIR/'data/manifests/protocol_v2.json'
ZONE=pinned_zone('America/Los_Angeles')


def day(row):
    return row.timestamp.astimezone(ZONE).date().isoformat()


def errors(rows,expected):
    observed=np.asarray([r.power_kw for r in rows],dtype=float)
    difference=expected-observed
    return {'n':len(rows),'mae_kw':float(np.abs(difference).mean()),
            'bias_kw_expected_minus_observed':float(difference.mean()),
            'p95_absolute_error_kw':float(np.quantile(np.abs(difference),.95))} if len(rows) else {'n':0}


def choose_reference(rows,protocol):
    """La sélection n'accède qu'aux observations positives de janvier à juillet."""
    if tuple(protocol['reference_candidates'])!=KINDS:
        raise ValueError('Comparaison des références incompatible')
    if any(day(r)>=protocol['reference_fit_end_exclusive'] or r.power_kw<=0 for r in rows):
        raise ValueError('La sélection doit rester dans l’apprentissage positif')
    results={kind:{'folds':[],'absolute_error_sum':0.,'n':0} for kind in KINDS}
    for fold in protocol['folds']:
        start,stop=fold['train_end'],fold['validation_end']
        if not '2024-01-01'<start<stop<=protocol['reference_fit_end_exclusive']:
            raise ValueError('Bloc de validation hors apprentissage')
        fitting=[r for r in rows if day(r)<start]
        checking=[r for r in rows if start<=day(r)<stop]
        if not fitting or not checking or fitting[-1].timestamp>=checking[0].timestamp:
            raise ValueError('Bloc chronologique vide ou chevauchant')
        for kind in KINDS:
            reference=fit_power_reference(kind,fitting,protocol['random_seed'])
            metric=errors(checking,reference.predict(checking))
            results[kind]['folds'].append({'train_end_exclusive':start,'validation_end_exclusive':stop,
                'last_fit_timestamp_utc':fitting[-1].timestamp.isoformat(),
                'first_validation_timestamp_utc':checking[0].timestamp.isoformat(),**metric})
            results[kind]['absolute_error_sum']+=metric['mae_kw']*metric['n']
            results[kind]['n']+=metric['n']
    for result in results.values():
        result['pooled_mae_kw']=result.pop('absolute_error_sum')/result['n']
    # Ordre stable : en cas d'égalité exacte, préférer la méthode la plus simple.
    selected=min(KINDS,key=lambda kind:results[kind]['pooled_mae_kw'])
    return selected,results


def flags(detector,features,threshold):
    scores=-detector.score_samples(features)
    return scores,(scores>=threshold)&(features>0).all(axis=1)


def train(output_dir=ARTIFACT_DIR):
    protocol=json.loads(PROTOCOL.read_text(encoding='utf-8'))
    splits_path=MODEL_DIR/'data/manifests/splits.json'
    splits=json.loads(splits_path.read_text(encoding='utf-8'))
    contract_path=MODEL_DIR/'data/contracts/pvdaq2107_model1_v1.json'
    contract=json.loads(contract_path.read_text(encoding='utf-8'))
    check_contract(contract,splits)
    if (protocol['dataset_sha256']!=splits['dataset_sha256']
            or protocol['reference_fit_end_exclusive']!=splits['periods']['train']['end_exclusive']
            or not protocol['reference_fit_end_exclusive']==protocol['threshold_fit_start']
            <protocol['threshold_fit_end_exclusive']==protocol['validation_start']
            <protocol['validation_end_exclusive']==splits['periods']['test']['start']
            or protocol['score_quantile']!=.99 or protocol['normal_proxy_tail_quantile']!=.025
            or protocol['window_intervals']!=4 or protocol['interval_minutes']!=15
            or protocol['minimum_irradiance_w_m2']!=100 or protocol['no_incident_labels'] is not True):
        raise ValueError('Protocole temporel ou paramètres incompatibles')
    # Le lecteur compte les dates du test historique, sans en sélectionner les mesures.
    selected,raw_counts=load_periods(MODEL_DIR/'data/prepared'/DATASET_NAME,splits,
                                    selected_periods=('train','validation'))
    fit_rows=[r for r in selected['train'] if r.power_kw>0]
    calibration=[r for r in selected['validation'] if day(r)<protocol['threshold_fit_end_exclusive']]
    validation=[r for r in selected['validation'] if day(r)>=protocol['validation_start']]
    if min(len(fit_rows),len(calibration),len(validation))<4:
        raise ValueError('Données de développement insuffisantes')
    with threadpool_limits(limits=1):
        kind,comparison=choose_reference(fit_rows,protocol)
        references={name:fit_power_reference(name,fit_rows,protocol['random_seed']) for name in KINDS}
        reference=references[kind]
        weather=np.asarray([(r.irradiance,r.temperature) for r in fit_rows])
        bounds={'min':weather.min(axis=0).tolist(),'max':weather.max(axis=0).tolist(),
                'fields':['poa_irradiance_w_m2','ambient_temperature_c']}
        _,_,training_features,_=model_windows(reference,fit_rows,bounds,positive_only=True)
        low,high=np.quantile(training_features,[protocol['normal_proxy_tail_quantile'],1-protocol['normal_proxy_tail_quantile']],axis=0)
        typical=training_features[((training_features>=low)&(training_features<=high)).all(axis=1)]
        if len(typical)<2:raise ValueError('Aucune population présumée normale suffisante')
        detector=IsolationForest(n_estimators=protocol['detector_trees'],random_state=protocol['random_seed'],n_jobs=1)
        detector.fit(typical)
        _,_,calibration_features,_=model_windows(reference,calibration,bounds)
        if not len(calibration_features):raise ValueError('Aucune fenêtre de calibration')
        calibration_scores=-detector.score_samples(calibration_features)
        threshold=float(np.quantile(calibration_scores,protocol['score_quantile']))
        _,calibration_flags=flags(detector,calibration_features,threshold)
        budget=int(calibration_flags.sum())
        positive_deficits=np.sort(calibration_features[(calibration_features>0).all(axis=1),1])
        rule_threshold=float(positive_deficits[-budget]) if budget else None
        _,expected,features,ends=model_windows(reference,validation,bounds)
        if not len(features):raise ValueError('Aucune fenêtre de validation')
        scores,review_flags=flags(detector,features,threshold)
        rule_flags=((features>0).all(axis=1)&(features[:,1]>=rule_threshold)
                    if rule_threshold is not None else np.zeros(len(features),dtype=bool))
        reference_metrics={name:errors(validation,ref.predict(validation)) for name,ref in references.items()}
        regime_metrics={}
        for name,indices in {
            'irradiance_100_to_400':[i for i,r in enumerate(validation) if 100<=r.irradiance<400],
            'irradiance_400_to_800':[i for i,r in enumerate(validation) if 400<=r.irradiance<800],
            'irradiance_800_and_above':[i for i,r in enumerate(validation) if r.irradiance>=800],
            'zero_observed_power':[i for i,r in enumerate(validation) if r.power_kw==0],
        }.items():
            regime_metrics[name]=errors([validation[i] for i in indices],expected[indices])
    bundle={'schema_version':2,'reference':reference,'detector':detector,
            'score_threshold':threshold,'rule_threshold':rule_threshold,'weather_bounds':bounds,
            'protocol':protocol,'protocol_sha256':sha256(PROTOCOL),'input_contract':contract,'splits':splits}
    summary={
        'model_id':'pvdaq2107-model1-v2','status':'OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED',
        'protocol':protocol,'protocol_sha256':sha256(PROTOCOL),'dataset_sha256':protocol['dataset_sha256'],
        'splits_sha256':sha256(splits_path),'input_contract_sha256':sha256(contract_path),
        'reference_selection':{'selected':kind,'comparison':comparison,'only_january_to_july_used':True},
        'training':{'reference_positive_observations':len(fit_rows),'window_candidates':len(training_features),
                    'presumed_normal_windows':len(typical),'feature_bounds':{'min':low.tolist(),'max':high.tolist()},
                    'label_status':'presumed_normal_not_confirmed'},
        'calibration_august':{'eligible_measurements':len(calibration),'scored_windows':len(calibration_features),
                    'isolation_forest_flags':budget,'rule_flags':int((positive_deficits>=rule_threshold).sum()) if rule_threshold is not None else 0,
                    'score_threshold':threshold,'rule_threshold':rule_threshold},
        'validation_september':{'eligible_measurements':len(validation),'scored_windows':len(features),
                    'reference_metrics_same_observations':reference_metrics,'selected_reference_by_regime':regime_metrics,
                    'isolation_forest_flags':int(review_flags.sum()),'rule_flags':int(rule_flags.sum()),
                    'common_flags':int((review_flags&rule_flags).sum()),
                    'reference_candidates_without_scored_window':len(validation)-len(features)},
        'test':{'independent_final_test_executed':False,'october_2024_measurements_selected':False,
                'historical_test_rows_counted_by_date_only':raw_counts['test']},
        'incident_precision_recall_f1':None,
        'limitations':['Absence de labels incidents indépendants : aucun score de fiabilité de détection.',
            'Septembre est une validation de développement sur le même site, pas une qualification industrielle.',
            'Les bornes météo sont celles de l’apprentissage ; les entrées hors bornes imposent une abstention.',
            'Calendrier en heure standard UTC-8, pas une estimation de la position solaire.',
            'La puissance attendue reste une référence empirique, pas une vérité de fonctionnement sain.']}
    output_dir=Path(output_dir)
    output_dir.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output_dir) as temp:
        stage=Path(temp)
        joblib.dump(bundle,stage/BUNDLE_NAME,compress=3)
        with (stage/'validation_predictions.csv').open('w',encoding='utf-8',newline='') as stream:
            writer=csv.writer(stream,lineterminator='\n')
            writer.writerow(['window_last_interval_utc','observed_power_kw','expected_power_kw',
                'relative_deficit','mean_relative_deficit','score','isolation_forest_flag','baseline_flag'])
            for i,end in enumerate(ends):
                row=validation[end]
                writer.writerow([row.timestamp.isoformat(),row.power_kw,expected[end],*features[i],scores[i],int(review_flags[i]),int(rule_flags[i])])
        # Exemple réellement extrait du CSV, avec ses dates d'origine, pour la commande de prédiction.
        last=validation[ends[0]].timestamp
        from datetime import timedelta
        wanted={last-timedelta(minutes=15*i) for i in range(4)}
        with (MODEL_DIR/'data/prepared'/DATASET_NAME).open(encoding='utf-8-sig',newline='') as stream:
            observations=[r for r in csv.DictReader(stream) if datetime.fromisoformat(r['interval_start_utc']) in wanted]
        example={'system_id':2107,'units':UNITS,'observations':observations}
        (stage/'example_window.json').write_text(json.dumps(example,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (stage/'validation.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        manifest={'schema_version':2,'bundle_file':BUNDLE_NAME,'bundle_sha256':sha256(stage/BUNDLE_NAME),
            'protocol_sha256':sha256(PROTOCOL),'versions':{p:version(p) for p in ('scikit-learn','numpy','scipy','joblib','threadpoolctl')},
            'runtime_sha256':{p:sha256(Path(__file__).parent/p) for p in RUNTIME_FILES},
            'training_code_sha256':sha256(Path(__file__)),
            'output_sha256':{p:sha256(stage/p) for p in ('validation.json','validation_predictions.csv','example_window.json')}}
        (stage/'model_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        for file in stage.iterdir():file.replace(output_dir/file.name)
    return summary


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=ARTIFACT_DIR)
    args=parser.parse_args()
    try:
        result=train(args.output_dir)
    except (ValueError,KeyError,OSError) as error:
        parser.exit(1,f'Entraînement refusé : {error}\n')
    print(json.dumps({'selected_reference':result['reference_selection']['selected'],
        'reference_metrics_september':result['validation_september']['reference_metrics_same_observations'],
        'scored_windows':result['validation_september']['scored_windows']},indent=2))
