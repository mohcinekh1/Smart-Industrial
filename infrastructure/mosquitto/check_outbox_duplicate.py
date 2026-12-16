"""Simule l'interruption après PUBACK mais avant marquage de la file locale."""
from contextlib import closing
from datetime import datetime
import json
from check_replay import cfg,connect,read_verified,publish,await_count
from replay_outbox import OUTBOX,enqueue,deliver,open_outbox


def main():
    if not OUTBOX.exists():
        raise RuntimeError('Exécuter la recette initiale de la file avant cet essai')
    rows,_,_=read_verified()
    with connect(cfg['database']) as conn:
        used={r[0].isoformat() for r in conn.execute('SELECT observed_at FROM sensor_measurement WHERE data_source_id=%s',(cfg['source_id'],)).fetchall()}
        row=next(r for r in rows if r['ac_power_kw'] and r['interval_start_utc'] not in used)
        if enqueue(row['interval_start_utc'],1)['newly_queued']!=1:
            raise RuntimeError('Ce créneau est déjà présent dans la file')
        with closing(open_outbox()) as box:
            pending=box.execute("SELECT message_id,payload FROM pending_replay WHERE state='PENDING'").fetchall()
        if len(pending)!=1:
            raise RuntimeError('Un unique message en attente est requis')
        message_id,payload=pending[0]
        publish(bytes(payload))
        await_count(conn,'MQTT_INGESTION_RESULT',1,'ACCEPTED',message_id)
        # Simulated process interruption: the broker was acknowledged, but SQLite stays PENDING.
        if deliver(1)['sent_to_broker']!=1:
            raise AssertionError('Répétition non confirmée par le broker')
        await_count(conn,'MQTT_INGESTION_RESULT',1,'REUSED',message_id)
        result=conn.execute('''SELECT m.observed_at,m.value_numeric,m.quality_status,r.payload_content
            FROM sensor_measurement m JOIN ingestion_receipt r ON r.id=m.ingestion_receipt_id WHERE r.message_id=%s''',
            (message_id,)).fetchall()
        if len(result)!=1 or result[0][:3]!=(datetime.fromisoformat(row['interval_start_utc']),float(row['ac_power_kw']),'VALID') or bytes(result[0][3])!=bytes(payload):
            raise AssertionError('Mesure enregistrée ou octets incorrects')
        receipts=conn.execute('SELECT count(*) FROM ingestion_receipt WHERE data_source_id=%s AND message_id=%s',(cfg['source_id'],message_id)).fetchone()[0]
        if receipts!=1:
            raise AssertionError('Un doublon de reçu a été créé')
    print(json.dumps({'interruption':'SIMULATED_AFTER_BROKER_ACK','retry':'REUSED','stored_measurements':1,
                      'receipts':receipts,'scope':'local historical replay; not exactly-once delivery'},indent=2))


if __name__=='__main__':
    main()
