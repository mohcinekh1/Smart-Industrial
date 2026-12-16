"""Recette locale bornée : huit flux SSE, plafond, commit PVDAQ et latence."""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timedelta
import http.client
import http.cookiejar
import json
from pathlib import Path
import queue
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from db import connect
from import_pvdaq_sample import DATA, read_verified

BASE='http://127.0.0.1:8081'
ROOT=Path(__file__).resolve().parents[2]


def main(database,label):
    if not re.fullmatch(r'siip_test_pvdaq_[a-f0-9]{12}',database):
        raise ValueError('Base PVDAQ de recette dédiée exigée')
    if label and not re.fullmatch(r'[a-z0-9_-]{1,32}',label): raise ValueError('Identifiant de résultat invalide')
    output=ROOT / ('docs/architecture/VALIDATION_PHASE_08_STREAM'+('_'+label if label else '')+'.json')
    if output.exists():
        raise RuntimeError('Preuve existante : ne pas écraser un résultat précédent')
    read_verified()
    jar=http.cookiejar.CookieJar()
    opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    def get_json(path):
        with opener.open(BASE+path,timeout=10) as response:
            return json.load(response)
    csrf=get_json('/api/security/csrf')
    form=urllib.parse.urlencode({'username':'operator@example.invalid','password':'fixture-only-password-2026'}).encode()
    request=urllib.request.Request(BASE+'/api/security/login',data=form,headers={csrf['headerName']:csrf['token']})
    with opener.open(request,timeout=10) as response:
        if response.status!=204: raise AssertionError('Connexion de recette refusée')
    installations=get_json('/api/v1/installations')['items']
    site=next(i for i in installations if i['code']=='pvdaq-2107-2024-public')['id']
    equipment=next(i for i in get_json(f'/api/v1/installations/{site}/equipment')['items'] if i['code']=='SITE_AC_METER')['id']
    sensor=next(i for i in get_json(f'/api/v1/installations/{site}/equipment/{equipment}/sensors')['items'] if i['code']=='ac_power_kw')['id']
    source=next(i for i in get_json(f'/api/v1/installations/{site}/equipment/{equipment}/sensors/{sensor}/sources')['items']
                if i['sourceKind']=='PUBLIC_DATASET' and i['generationMethod']=='DATASET_REPLAY')['id']
    path=f'/api/v1/installations/{site}/equipment/{equipment}/sensors/{sensor}/monitoring/events?sourceId={source}'
    with connect(database) as conn:
        match=conn.execute('''SELECT count(*) FROM source_channel c JOIN sensor s ON s.id=c.sensor_id
            WHERE c.installation_id=%s AND s.equipment_id=%s AND c.sensor_id=%s AND c.data_source_id=%s''',
            (site,equipment,sensor,source)).fetchone()[0]
        if match!=1: raise RuntimeError('Le serveur et la base de recette ne correspondent pas')
        latest=conn.execute('SELECT max(observed_at) FROM sensor_measurement WHERE data_source_id=%s AND sensor_id=%s',(source,sensor)).fetchone()[0]
        with DATA.open(encoding='utf-8-sig',newline='') as handle:
            row=next(r for r in csv.DictReader(handle) if r['ac_power_kw'] and float(r['ac_power_kw'])>0
                     and datetime.fromisoformat(r['interval_start_utc'])>latest)
        if row['system_id']!='2107' or row['dataset_id']!='pvdaq-2107-meter-2024-v1':
            raise AssertionError('Identité de la ligne PVDAQ incorrecte')
        observed=datetime.fromisoformat(row['interval_start_utc'])
        message_id='phase8-stream-load-'+row['interval_start_utc']
        payload=json.dumps({'contract_version':1,'points':[{'external_signal':'ac_power_kw',
            'observed_at':observed.isoformat(),'interval_end':(observed+timedelta(minutes=15)).isoformat(),
            'value':float(row['ac_power_kw']),'source_unit':'kW'}]},sort_keys=True,separators=(',',':')).encode()
        if conn.execute('SELECT count(*) FROM ingestion_receipt WHERE data_source_id=%s AND message_id=%s',(source,message_id)).fetchone()[0]:
            raise RuntimeError('Essai déjà réalisé sur cette base')
    cookies='; '.join(f'{c.name}={c.value}' for c in jar)
    connections=[]
    arrivals=queue.Queue()
    def collect(index,response):
        event=None; data=[]
        try:
            while True:
                raw=response.readline()
                if not raw: return
                line=raw.decode('utf-8').rstrip('\r\n')
                if not line:
                    if event=='snapshot_changed' and data:
                        arrivals.put((index,time.perf_counter(),json.loads('\n'.join(data))))
                    event=None; data=[]
                elif line.startswith('event:'): event=line[6:].strip()
                elif line.startswith('data:'): data.append(line[5:].lstrip())
        except (OSError,ValueError,AttributeError):
            return
    started=time.perf_counter()
    try:
        for index in range(8):
            connection=http.client.HTTPConnection('127.0.0.1',8081,timeout=15)
            connection.request('GET',path,headers={'Cookie':cookies,'Accept':'text/event-stream'})
            response=connection.getresponse()
            if response.status!=200: raise AssertionError(f'Flux {index} refusé : {response.status}')
            connections.append((connection,response))
            threading.Thread(target=collect,args=(index,response),daemon=True).start()
        initial={}
        deadline=time.monotonic()+20
        while len(initial)<8 and time.monotonic()<deadline:
            index,at,event=arrivals.get(timeout=max(.1,deadline-time.monotonic()))
            initial[index]=(at,event)
        if len(initial)!=8 or any(e['sourceKind']!='PUBLIC_DATASET' or e['sourceId']!=source for _,e in initial.values()):
            raise AssertionError('Instantanés initiaux incomplets ou mal contextualisés')
        ninth=http.client.HTTPConnection('127.0.0.1',8081,timeout=10)
        try:
            ninth.request('GET',path,headers={'Cookie':cookies,'Accept':'text/event-stream'})
            ninth_status=ninth.getresponse().status
            if ninth_status!=429: raise AssertionError(f'Plafond non appliqué : {ninth_status}')
        finally: ninth.close()
        with connect(database,autocommit=False) as writer:
            with writer.transaction():
                outcome=writer.execute('SELECT status FROM siip.admit_message(%s,%s,%s)',(source,message_id,payload)).fetchone()[0]
                if outcome!='ACCEPTED': raise AssertionError(f'Admission non acceptée : {outcome}')
            committed=time.perf_counter()
        changed={}
        deadline=time.monotonic()+20
        while len(changed)<8 and time.monotonic()<deadline:
            index,at,event=arrivals.get(timeout=max(.1,deadline-time.monotonic()))
            if event['entityVersion']==observed.isoformat().replace('+00:00','Z'):
                changed[index]=(at,event)
        if len(changed)!=8: raise AssertionError('Notification non reçue par tous les flux')
        with connect(database) as conn:
            saved=conn.execute('''SELECT m.value_numeric,m.quality_status,m.source_unit FROM sensor_measurement m
                JOIN ingestion_receipt r ON r.id=m.ingestion_receipt_id WHERE r.message_id=%s AND r.data_source_id=%s''',
                (message_id,source)).fetchone()
            if saved!=(float(row['ac_power_kw']),'VALID','kW'): raise AssertionError('Mesure en base non conforme au CSV vérifié')
        delays=[round((at-committed)*1000,1) for at,_ in changed.values()]
        result={'database':database,'source':'PVDAQ 2107, fichier préparé vérifié','connections':8,
            'ninth_connection_status':ninth_status,'initial_snapshots':len(initial),'notifications_after_commit':len(changed),
            'notification_latency_ms':{'min':min(delays),'max':max(delays),'per_connection':delays},
            'elapsed_seconds':round(time.perf_counter()-started,2),'observed_at':observed.isoformat(),
            'measurement_matches_csv':True,'scope':'local controlled single run, no industrial capacity or SLA claim'}
        output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:
        for connection,response in connections:
            connection.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',required=True)
    parser.add_argument('--label',default='')
    args=parser.parse_args()
    main(args.database,args.label)
