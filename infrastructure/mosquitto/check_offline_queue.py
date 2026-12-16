"""Recette en deux étapes : mise en file hors connexion puis vérification de reprise."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import time

from check_replay import cfg, connect, read_verified, envelope, publish, await_count

STATE = Path(__file__).resolve().parent / '.local/offline-check.json'
MESSAGE_ID = 'pvdaq-2107-offline-2024-10-21T13:00'


def row_and_payload():
    rows, _, _ = read_verified()
    row = next(r for r in rows if r['interval_start_local'].startswith('2024-10-21T13:00:00'))
    return row, envelope(row, MESSAGE_ID)


def queue():
    if STATE.exists():
        raise RuntimeError('Un essai de reprise existe déjà : ne pas écraser sa preuve')
    _, payload = row_and_payload()
    with connect(cfg['database']) as conn:
        if conn.execute('SELECT count(*) FROM ingestion_receipt WHERE message_id=%s', (MESSAGE_ID,)).fetchone()[0]:
            raise RuntimeError('Message déjà reçu ; utiliser une nouvelle base de recette')
        publish(payload)
        time.sleep(2)
        if conn.execute('SELECT count(*) FROM ingestion_receipt WHERE message_id=%s', (MESSAGE_ID,)).fetchone()[0]:
            raise AssertionError('Abonné encore actif : la mise en file hors connexion n’est pas démontrée')
    STATE.write_text(json.dumps({'message_id': MESSAGE_ID, 'published_monotonic': time.monotonic()}), encoding='utf-8')
    print('Message QoS 1 publié ; aucun reçu SQL pendant les 2 secondes sans abonné.')


def verify():
    state = json.loads(STATE.read_text(encoding='utf-8'))
    row, payload = row_and_payload()
    with connect(cfg['database']) as conn:
        await_count(conn, 'MQTT_INGESTION_RESULT', 1, 'ACCEPTED', MESSAGE_ID)
        result = conn.execute('''SELECT m.observed_at,m.value_numeric,m.quality_status,m.source_unit,r.payload_content
            FROM sensor_measurement m JOIN ingestion_receipt r ON r.id=m.ingestion_receipt_id WHERE r.message_id=%s''', (MESSAGE_ID,)).fetchall()
        expected = (datetime.fromisoformat(row['interval_start_utc']), float(row['ac_power_kw']), 'VALID', 'kW')
        if len(result) != 1 or result[0][:4] != expected or bytes(result[0][4]) != payload:
            raise AssertionError('Reprise : mesure ou contenu non conforme à PVDAQ')
    print(json.dumps({'queued_offline': True, 'delivered_after_restart': True, 'measurement_matches_csv': True,
                      'elapsed_seconds': round(time.monotonic()-state['published_monotonic'], 2),
                      'scope': 'subscriber offline, broker remained online; local test'}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=['queue', 'verify'])
    args = parser.parse_args()
    queue() if args.step == 'queue' else verify()
