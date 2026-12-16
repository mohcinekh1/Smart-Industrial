"""Ajouter un extrait de développement de septembre, sans modifier le Dashboard d'octobre."""
import argparse
import csv
from datetime import datetime, timedelta
import json
import re

from psycopg.types.json import Jsonb

from db import connect
from import_pvdaq_sample import DATA, QUALITY, MANIFEST, SIGNALS, digest, insert

SOURCE_CODE='pvdaq-2107-model1-v2-development'
DAYS=('2024-09-01','2024-09-02')


def execute(database):
    if not re.fullmatch(r'siip_test_pvdaq_[a-z0-9]{8,20}',database):
        raise ValueError('Base historique de recette PVDAQ exigée ; siip refusée')
    quality=json.loads(QUALITY.read_text(encoding='utf-8'))
    manifest=json.loads(MANIFEST.read_text(encoding='utf-8'))
    if digest(DATA)!=quality['dataset_sha256'] or digest(MANIFEST)!=quality['manifest_sha256']:
        raise ValueError('Fichiers source modifiés')
    with DATA.open(encoding='utf-8-sig',newline='') as stream:
        rows=[r for r in csv.DictReader(stream) if r['interval_start_local'][:10] in DAYS]
    if len(rows)!=192 or len({r['interval_start_utc'] for r in rows})!=192:
        raise ValueError('Extrait incomplet ou doublonné')
    for row in rows:
        at=datetime.fromisoformat(row['interval_start_utc'])
        local=datetime.fromisoformat(row['interval_start_local'])
        if at!=local or local.utcoffset()!=timedelta(hours=-7) or row['system_id']!='2107':
            raise ValueError('Contexte temporel ou site incompatible')
    with connect(database,autocommit=False) as conn:
        with conn.transaction():
            site=conn.execute("SELECT id FROM installation WHERE code='pvdaq-2107-2024-public' AND active").fetchone()
            if not site:raise ValueError('Installer le référentiel historique PVDAQ avant cet ajout')
            site=site[0]
            old_count=conn.execute('SELECT count(*) FROM sensor_measurement WHERE installation_id=%s',(site,)).fetchone()[0]
            # Sérialiser uniquement cet import, sans verrouiller les lectures du Dashboard.
            conn.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(SOURCE_CODE,))
            existing=conn.execute('SELECT id,metadata FROM data_source WHERE installation_id=%s AND code=%s AND configuration_version=1',(site,SOURCE_CODE)).fetchone()
            if existing:
                source,metadata=existing
                if metadata.get('prepared_sha256')!=quality['dataset_sha256'] or metadata.get('input_contract')!='prepared_rows_v1':
                    raise ValueError('Une source incompatible porte déjà ce code')
            else:
                source=insert(conn,'data_source',installation_id=site,code=SOURCE_CODE,configuration_version=1,
                    source_kind='PUBLIC_DATASET',generation_method='DATASET_REPLAY',timestamp_time_zone='UTC',
                    source_reference=manifest['source']['doi'],dataset_version=manifest['dataset_id'],license=manifest['source']['license'],
                    metadata=Jsonb({'prepared_sha256':quality['dataset_sha256'],'manifest_sha256':quality['manifest_sha256'],
                        'local_days':DAYS,'input_contract':'prepared_rows_v1','purpose':'development diagnostics; no independent validation'}))
                for code,_,unit,*_ in SIGNALS:
                    matches=conn.execute('''SELECT s.id FROM sensor s JOIN measurement_definition d ON d.id=s.measurement_definition_id
                        WHERE s.installation_id=%s AND s.code=%s AND s.active AND d.canonical_unit=%s''',(site,code,unit)).fetchall()
                    if len(matches)!=1:raise ValueError('Capteur absent ou ambigu')
                    insert(conn,'source_channel',installation_id=site,data_source_id=source,sensor_id=matches[0][0],external_signal=code,source_unit=unit)
            outcomes=[]
            for day in DAYS:
                prepared=[r for r in rows if r['interval_start_local'].startswith(day)]
                points=[]
                for row in prepared:
                    at=datetime.fromisoformat(row['interval_start_utc'])
                    for code,_,unit,*_ in SIGNALS:
                        points.append({'external_signal':code,'observed_at':at.isoformat(),
                            'interval_end':(at+timedelta(minutes=15)).isoformat(),
                            'value':float(row[code]) if row[code] else None,'source_unit':unit})
                # Les lignes préparées d'origine restent dans le reçu immuable : pas d'invention de poa_samples.
                payload=json.dumps({'contract_version':1,'prepared_rows':prepared,'points':points},ensure_ascii=False,allow_nan=False).encode('utf-8')
                outcome=conn.execute('SELECT * FROM admit_message(%s,%s,%s)',(source,'model1-v2-development-'+day,payload)).fetchone()
                if outcome[1] not in ('ACCEPTED','REUSED'):raise ValueError('Admission refusée : '+outcome[1])
                outcomes.append(outcome[1])
            actual=conn.execute('''SELECT m.observed_at,c.external_signal,m.value_numeric,m.quality_status,m.source_unit
                FROM sensor_measurement m JOIN source_channel c ON c.id=m.source_channel_id
                WHERE m.data_source_id=%s ORDER BY m.observed_at,c.external_signal''',(source,)).fetchall()
            expected=sorted((datetime.fromisoformat(r['interval_start_utc']),code,float(r[code]) if r[code] else None,
                'VALID' if r[code] else 'MISSING',unit) for r in rows for code,_,unit,*_ in SIGNALS)
            if actual!=expected:raise ValueError('Les points stockés divergent du CSV préparé')
            return {'source_id':str(source),'installation_id':str(site),'days':DAYS,'points_verified':len(expected),
                    'outcomes':outcomes,'points_before':old_count,'historical_development_only':True}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',required=True)
    args=parser.parse_args()
    print(json.dumps(execute(args.database),ensure_ascii=False,indent=2))
