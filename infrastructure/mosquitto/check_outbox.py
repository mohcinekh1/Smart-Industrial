"""Coupure réelle du broker local puis reprise depuis la file persistante de recette."""
from datetime import datetime, timedelta
from contextlib import closing
import json
import subprocess
import time
from check_replay import ROOT, cfg, connect, read_verified, await_count
from replay_outbox import OUTBOX, enqueue, deliver, status, open_outbox


def main():
    if OUTBOX.exists():
        raise RuntimeError('File existante : essai réservé à une nouvelle file de recette')
    rows,_,_=read_verified()
    compose=['docker','compose','-f',str(ROOT / 'infrastructure/mosquitto/compose.yaml')]
    with connect(cfg['database']) as conn:
        existing={r[0].isoformat() for r in conn.execute('SELECT observed_at FROM sensor_measurement WHERE data_source_id=%s',(cfg['source_id'],)).fetchall()}
        selected=next([a,b] for a,b in zip(rows,rows[1:])
            if a['ac_power_kw'] and b['ac_power_kw'] and a['interval_start_utc'] not in existing and b['interval_start_utc'] not in existing
            and datetime.fromisoformat(b['interval_start_utc'])-datetime.fromisoformat(a['interval_start_utc'])==timedelta(minutes=15))
        first=enqueue(selected[0]['interval_start_utc'],2)
        repeated=enqueue(selected[0]['interval_start_utc'],2)
        if first['newly_queued']!=2 or repeated['newly_queued']!=0 or status()['states']!={'PENDING':2}:
            raise AssertionError('Mise en file ou répétition non conforme')
        try:
            subprocess.run(compose+['stop','broker'],check=True,capture_output=True,timeout=30)
            try:
                deliver(2)
            except RuntimeError:
                pass
            else:
                raise AssertionError('Envoi confirmé malgré le broker arrêté')
            if status()['states']!={'PENDING':2}:
                raise AssertionError('La file ne conserve pas les deux messages en attente')
        finally:
            subprocess.run(compose+['start','broker'],check=True,capture_output=True,timeout=30)
        last=None
        for _ in range(20):
            try:
                deliver(2)
                break
            except RuntimeError as exc:
                last=exc; time.sleep(.5)
        else:
            raise RuntimeError('La reprise de publication a échoué') from last
        if status()['states']!={'SENT_TO_BROKER':2}:
            raise AssertionError('État de la file après reprise incorrect')
        with closing(open_outbox()) as box:
            messages=box.execute('SELECT message_id,observed_at,payload,attempts FROM pending_replay ORDER BY observed_at').fetchall()
        for row,(message_id,observed,payload,attempts) in zip(selected,messages):
            await_count(conn,'MQTT_INGESTION_RESULT',1,'ACCEPTED',message_id)
            actual=conn.execute('''SELECT m.observed_at,m.value_numeric,m.quality_status,m.source_unit,r.payload_content
                FROM sensor_measurement m JOIN ingestion_receipt r ON r.id=m.ingestion_receipt_id WHERE r.message_id=%s''',(message_id,)).fetchone()
            if actual[:4]!=(datetime.fromisoformat(observed),float(row['ac_power_kw']),'VALID','kW') or bytes(actual[4])!=bytes(payload):
                raise AssertionError('La mesure ou les octets en base diffèrent de la file et du CSV')
        print(json.dumps({'queued':2,'repeated_enqueue_new':0,'pending_during_broker_outage':2,
            'after_restart_broker_ack':2,'after_restart_sql_matches_csv':2,
            'first_message_attempts':messages[0][3],
            'scope':'local controlled test; broker acknowledgement alone is not SQL commit'},indent=2))


if __name__=='__main__':
    main()
