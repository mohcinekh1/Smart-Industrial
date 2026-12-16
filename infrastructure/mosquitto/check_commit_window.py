"""Essai contrôlé : arrêt de l'abonné entre réception MQTT et commit SQL."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import time
from check_replay import cfg, connect, read_verified, envelope, publish, await_count

STATE = Path(__file__).resolve().parent / '.local/commit-window-v2.json'
RELEASE = Path(__file__).resolve().parent / '.local/release-commit-window-v2'
MESSAGE_ID = 'pvdaq-2107-uncommitted-2024-10-21T14:15'


def data():
    rows, _, _ = read_verified()
    row = next(r for r in rows if r['interval_start_local'].startswith('2024-10-21T14:15:00'))
    return row, envelope(row, MESSAGE_ID)


def hold():
    if STATE.exists() or RELEASE.exists():
        raise RuntimeError('Cet essai a déjà été commencé')
    _, payload = data()
    with connect(cfg['database'], autocommit=False) as lock:
        lock.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s::text, 0))', (cfg['source_id'],))
        with connect(cfg['database']) as observer:
            publish(payload)
            time.sleep(2)
            if observer.execute('SELECT count(*) FROM ingestion_receipt WHERE message_id=%s', (MESSAGE_ID,)).fetchone()[0]:
                raise AssertionError('Un reçu a été créé malgré le verrou SQL')
            STATE.write_text(json.dumps({'message_id': MESSAGE_ID}), encoding='utf-8')
            print('Verrou SQL actif : message publié, aucun reçu ; arrêt de l’abonné attendu.', flush=True)
            deadline = time.monotonic() + 45
            while not RELEASE.exists():
                if time.monotonic() >= deadline:
                    raise TimeoutError('Arrêt contrôlé non confirmé dans le délai')
                time.sleep(.2)
        lock.rollback()
    print('Verrou libéré.', flush=True)


def verify():
    if not STATE.exists():
        raise RuntimeError('Étape de verrouillage absente')
    row, payload = data()
    with connect(cfg['database']) as conn:
        await_count(conn, 'MQTT_INGESTION_RESULT', 1, 'ACCEPTED', MESSAGE_ID)
        matches = conn.execute('''SELECT m.observed_at,m.value_numeric,m.quality_status,m.source_unit,r.payload_content
            FROM sensor_measurement m JOIN ingestion_receipt r ON r.id=m.ingestion_receipt_id WHERE r.message_id=%s''', (MESSAGE_ID,)).fetchall()
        if len(matches)!=1 or matches[0][:4] != (datetime.fromisoformat(row['interval_start_utc']),float(row['ac_power_kw']),'VALID','kW') or bytes(matches[0][4]) != payload:
            raise AssertionError('Le message redélivré ne correspond pas au CSV')
    print(json.dumps({'before_commit': 'NO_RECEIPT', 'subscriber_interrupted': True, 'after_restart': 'ONE_STORED_MEASUREMENT',
                      'scope': 'one controlled interruption with broker online; not an exactly-once guarantee'}, indent=2))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=['hold', 'verify'])
    args=parser.parse_args()
    hold() if args.step=='hold' else verify()
