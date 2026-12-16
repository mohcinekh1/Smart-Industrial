"""Phase 09C : qualifier les données du pilote sans charger ni entraîner de ML."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from importlib.metadata import version
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory

from input_quality import FIELDS, PERIODS, ContractError, inspect_rows
from prepare_dataset import DATASET_NAME, MANIFEST_PATH, MODEL_DIR, QUALITY_NAME, prepare, sha256

CONTRACT_PATH = MODEL_DIR / 'data/contracts/pvdaq2107_model1_v1.json'
SPLITS_PATH = MODEL_DIR / 'data/manifests/splits.json'
OUTPUT_DIR = MODEL_DIR / 'reports/data_qualification_v1'


def load_verified(path: Path, expected: str) -> dict:
    if sha256(path) != expected:
        raise ContractError(f'Empreinte incompatible : {path.name}')
    return json.loads(path.read_text(encoding='utf-8'))


def qualify(dataset: Path, splits_path: Path, contract_path: Path, raw_dir: Path) -> tuple[dict, list[dict]]:
    splits = json.loads(splits_path.read_text(encoding='utf-8'))
    contract = json.loads(contract_path.read_text(encoding='utf-8'))
    # Contrôle avant calcul : le CSV doit être la version déjà utilisée par le pilote.
    dataset_hash = sha256(dataset)
    if dataset_hash != splits['dataset_sha256']:
        raise ContractError('Le CSV ne correspond pas au manifeste de découpage')
    quality = json.loads((MODEL_DIR / 'data/prepared' / QUALITY_NAME).read_text(encoding='utf-8'))
    source = load_verified(MANIFEST_PATH, quality['manifest_sha256'])
    if (dataset_hash != quality['dataset_sha256'] or source['dataset_id'] != contract['dataset_id']
            or source['scope'] != contract['scope'] or source['source_kind'] != contract['source_kind']):
        raise ContractError('Provenance du jeu incompatible avec le contrat')
    # Reconstruction indépendante des exports existants ; les bruts sont vérifiés par prepare.
    with TemporaryDirectory(prefix='siip-qualification-') as temp:
        rebuilt = prepare(raw_dir, Path(temp))
        if sha256(Path(temp) / DATASET_NAME) != dataset_hash or rebuilt != quality:
            raise ContractError('La préparation ne reproduit pas les fichiers et statistiques audités')
    with dataset.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ContractError('Jeu de données vide')
    decisions = inspect_rows(rows, contract, splits)
    training = json.loads((MODEL_DIR/'artifacts/training_summary.json').read_text(encoding='utf-8'))
    evaluation = json.loads((MODEL_DIR/'artifacts/evaluation_summary.json').read_text(encoding='utf-8'))
    model_name = training['artifact']['file']
    if Path(model_name).name != model_name:
        raise ContractError('Chemin d’artefact non local')
    for document in (training, evaluation):
        if (document['dataset_sha256'] != dataset_hash or document['splits_sha256'] != sha256(splits_path)
                or document['dataset_id'] != contract['dataset_id']):
            raise ContractError('Le pilote existant et la version des données divergent')
    model_hash = sha256(MODEL_DIR/'artifacts'/model_name)
    if model_hash != training['artifact']['sha256'] or model_hash != evaluation['model_sha256']:
        raise ContractError('Empreinte du modèle existant modifiée')
    if (training['training'] != splits['training'] or training['periods'] != splits['periods']
            or training['detector_features'] != contract['detector_features']
            or training['weather_fields'] != list(FIELDS[1:])):
        raise ContractError('Paramètres du pilote incompatibles avec les contrats')

    def counts(items: list[dict]) -> dict:
        reasons = dict(sorted(Counter(row['window_reason'] for row in items).items()))
        return {'intervals':len(items),
                'reference_candidates':sum(row['reference_candidate'] for row in items),
                'window_candidates_before_reference_prediction':sum(row['window_candidate'] for row in items),
                'positive_training_window_candidates':sum(row['positive_training_window_candidate'] for row in items),
                'window_reasons_exclusive':reasons}

    partitions = {name:counts([row for row in decisions if row['split']==name]) for name in PERIODS}
    if any(partitions[n]['intervals'] != training['interval_counts'][n] for n in PERIODS):
        raise ContractError('Effectifs des partitions différents de ceux du pilote')
    missing = {field:sum(row[field]=='' for row in rows) for field in FIELDS}
    if missing != quality['missing_intervals_by_field']:
        raise ContractError('Le décompte indépendant des valeurs manquantes diverge')
    months = {month:counts([d for d in decisions if d['interval_start_local'][:7]==month])
              for month in sorted({d['interval_start_local'][:7] for d in decisions})}
    raw_hashes = {Path(value['path']).name:sha256(raw_dir/Path(value['path']).name)
                  for value in [source['metadata'], *source['signals'].values()]}
    summary = {
        'status':'QUALIFIED_FOR_OFFLINE_RESEARCH_ONLY',
        'contract_id':contract['contract_id'], 'dataset_id':contract['dataset_id'],
        'scope':contract['scope'], 'source_kind':contract['source_kind'],
        'generation_method':contract['generation_method'], 'source':source['source'],
        'hashes':{'dataset':dataset_hash,'source_manifest':sha256(MANIFEST_PATH),
                  'splits':sha256(splits_path),'contract':sha256(contract_path),'raw_files':raw_hashes,
                  'existing_model_not_deserialized':model_hash},
        'environment':{'python':platform.python_version(),'tzdata':version('tzdata')},
        'reconstruction_matches_existing_dataset':True,
        'grid':{'interval_minutes':contract['interval_minutes'],'timezone':contract['timezone'],
                'first_interval_utc':rows[0]['interval_start_utc'],
                'end_exclusive_utc':quality['end_exclusive_utc'],
                'utc_duplicates':0,'complete_grid_verified_by_reconstruction':True},
        'totals':counts(decisions), 'missing_by_field':missing,
        'complete_intervals':sum(row['measurement_complete']=='1' for row in rows),
        'partitions':partitions,'months':months,
        'no_window_crosses_split':True,
        'historical_evaluation_not_rerun':{
            'file':'artifacts/evaluation_summary.json','sha256':sha256(MODEL_DIR/'artifacts/evaluation_summary.json'),
            'scored_windows':evaluation['coverage']['detector_scored_windows'],
            'reference_bias_kw':evaluation['reference']['mean_signed_error_kw'],
            'incident_labels':evaluation['incident_labels']},
        'production_readiness':'NOT_VALIDATED',
        'limits':[
            'Candidatures de fenêtres avant calcul de la puissance attendue : aucun score produit.',
            'Une référence approuvée doit encore produire une puissance attendue finie et strictement positive.',
            'Le zéro de puissance est une observation valide ; le pilote le retire de son apprentissage.',
            'Les périodes de test ont déjà été évaluées dans le pilote v1 ; elles ne sont pas un test final vierge pour v2.',
            'Absence de labels indépendants de panne, biais de référence connu et transfert à un autre site non validé.',
            'Aucune source physique, nouvel entraînement ou inférence FastAPI ajouté par cette qualification.'
        ],
    }
    return summary, decisions


def write_outputs(summary: dict, decisions: list[dict], output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temp:
        stage=Path(temp)
        (stage/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        with (stage/'input_decisions.csv').open('w',encoding='utf-8',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=list(decisions[0]),lineterminator='\n')
            writer.writeheader();writer.writerows(decisions)
        lines=['# Qualification des entrées du Modèle 1 — phase 09C', '',
               'Ce rapport contrôle le pilote PVDAQ 2107 au compteur AC. Il ne valide pas sa fiabilité industrielle.', '',
               '| Période | Intervalles | Mesures admissibles | Fenêtres candidates avant référence |',
               '|---|---:|---:|---:|']
        for name,data in summary['partitions'].items():
            lines.append(f"| {name} | {data['intervals']} | {data['reference_candidates']} | {data['window_candidates_before_reference_prediction']} |")
        lines += ['', 'Les motifs de fenêtre sont exclusifs et leur somme égale le nombre d’intervalles.', '',
                  '| Motif | Nombre |','|---|---:|']
        for reason,count in summary['totals']['window_reasons_exclusive'].items():
            lines.append(f'| {reason} | {count} |')
        lines += ['', '## Limites', ''] + [f'- {s}' for s in summary['limits']]
        lines += ['', '## Preuves', '',
                  'Les bruts, le CSV préparé et les partitions sont vérifiés par empreinte et par reconstruction.',
                  'Le manifeste `summary.json` et les décisions `input_decisions.csv` identifient chaque intervalle.',
                  'Aucun artefact sérialisé n’a été chargé. Les résultats du pilote sont des références historiques, sans nouvel essai.', '']
        (stage/'RAPPORT.md').write_text('\n'.join(lines),encoding='utf-8')
        for name in ('summary.json','input_decisions.csv','RAPPORT.md'):
            (stage/name).replace(output/name)


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,default=MODEL_DIR/'data/prepared'/DATASET_NAME)
    parser.add_argument('--splits',type=Path,default=SPLITS_PATH)
    parser.add_argument('--contract',type=Path,default=CONTRACT_PATH)
    parser.add_argument('--raw-dir',type=Path,default=MODEL_DIR/'data/raw')
    parser.add_argument('--output-dir',type=Path,default=OUTPUT_DIR)
    args=parser.parse_args()
    try:
        summary,decisions=qualify(args.dataset,args.splits,args.contract,args.raw_dir)
        write_outputs(summary,decisions,args.output_dir)
    except (KeyError,OSError,ValueError) as error:
        parser.exit(1,f'Qualification refusée : {error}\n')
    print(json.dumps({'status':summary['status'],**summary['totals']},ensure_ascii=True,indent=2))


if __name__=='__main__':
    main()
