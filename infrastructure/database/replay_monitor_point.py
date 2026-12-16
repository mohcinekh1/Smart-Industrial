"""Ajoute un point PVDAQ vérifié à une base de recette pour observer le flux SSE."""
import argparse
import csv
from datetime import datetime, timedelta
import json
import re
from db import connect
from import_pvdaq_sample import DATA, read_verified


def main(database):
    if not re.fullmatch(r'siip_test_pvdaq_[a-f0-9]{12}',database):
        raise ValueError('Base de recette PVDAQ dédiée exigée')
    read_verified()
    with connect(database,autocommit=False) as conn:
        with conn.transaction():
            found=conn.execute('''SELECT c.data_source_id,c.sensor_id FROM source_channel c
                JOIN data_source d ON d.id=c.data_source_id JOIN installation i ON i.id=c.installation_id
                WHERE i.code='pvdaq-2107-2024-public' AND c.external_signal='ac_power_kw'
                  AND d.source_kind='PUBLIC_DATASET' AND d.generation_method='DATASET_REPLAY' AND c.source_unit='kW' ''').fetchall()
            if len(found)!=1: raise RuntimeError('Contexte PVDAQ ambigu ou absent')
            source,sensor=found[0]
            latest=conn.execute('SELECT max(observed_at) FROM sensor_measurement WHERE data_source_id=%s AND sensor_id=%s',(source,sensor)).fetchone()[0]
            with DATA.open(encoding='utf-8-sig',newline='') as handle:
                row=next(r for r in csv.DictReader(handle) if r['ac_power_kw'] and float(r['ac_power_kw'])>0
                         and datetime.fromisoformat(r['interval_start_utc'])>latest)
            if row['system_id']!='2107' or row['dataset_id']!='pvdaq-2107-meter-2024-v1':
                raise AssertionError('Identité de la mesure incorrecte')
            at=datetime.fromisoformat(row['interval_start_utc'])
            body=json.dumps({'contract_version':1,'points':[{'external_signal':'ac_power_kw','observed_at':at.isoformat(),
                'interval_end':(at+timedelta(minutes=15)).isoformat(),'value':float(row['ac_power_kw']),'source_unit':'kW'}]},sort_keys=True,separators=(',',':')).encode()
            status=conn.execute('SELECT status FROM siip.admit_message(%s,%s,%s)',
                                (source,'phase8-ui-'+row['interval_start_utc'],body)).fetchone()[0]
            if status!='ACCEPTED': raise RuntimeError('Admission non acceptée')
        print(json.dumps({'observed_at':at.isoformat(),'value_kw':float(row['ac_power_kw']),
                          'source':'historical PVDAQ verified CSV','status':status},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',required=True)
    main(parser.parse_args().database)
