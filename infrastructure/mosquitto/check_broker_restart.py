"""Teste une coupure contrôlée du broker puis un rejeu explicitement retenté."""
from datetime import datetime
import json
import subprocess
import time

from check_replay import ROOT, cfg, connect, read_verified, envelope, publish, await_count

compose = ['docker', 'compose', '-f', str(ROOT / 'infrastructure/mosquitto/compose.yaml')]
MESSAGE_ID = 'pvdaq-2107-broker-restart-2024-10-21T13:15'


def main():
    rows, _, _ = read_verified()
    row = next(r for r in rows if r['interval_start_local'].startswith('2024-10-21T13:15:00'))
    payload = envelope(row, MESSAGE_ID)
    with connect(cfg['database']) as conn:
        if conn.execute('SELECT count(*) FROM ingestion_receipt WHERE message_id=%s', (MESSAGE_ID,)).fetchone()[0]:
            raise RuntimeError('Essai déjà effectué ; utiliser une nouvelle base de recette')
        started = time.monotonic()
        try:
            subprocess.run(compose + ['stop', 'broker'], check=True, capture_output=True, timeout=30)
            try:
                publish(payload)
            except RuntimeError:
                pass
            else:
                raise AssertionError('La publication a réussi pendant la coupure déclarée')
            if conn.execute('SELECT count(*) FROM ingestion_receipt WHERE message_id=%s', (MESSAGE_ID,)).fetchone()[0]:
                raise AssertionError('Message inattendu en base pendant la coupure')
        finally:
            subprocess.run(compose + ['start', 'broker'], check=True, capture_output=True, timeout=30)
        last_error = None
        for _ in range(20):
            try:
                publish(payload)
                break
            except RuntimeError as exc:
                last_error = exc
                time.sleep(.5)
        else:
            raise RuntimeError('Broker indisponible après redémarrage') from last_error
        await_count(conn, 'MQTT_INGESTION_RESULT', 1, 'ACCEPTED', MESSAGE_ID)
        result = conn.execute('''SELECT m.observed_at,m.value_numeric,m.quality_status,m.source_unit
            FROM sensor_measurement m JOIN ingestion_receipt r ON r.id=m.ingestion_receipt_id WHERE r.message_id=%s''', (MESSAGE_ID,)).fetchall()
        if result != [(datetime.fromisoformat(row['interval_start_utc']), float(row['ac_power_kw']), 'VALID', 'kW')]:
            raise AssertionError('Mesure après redémarrage non conforme au CSV')
    print(json.dumps({'publish_while_broker_down': 'FAILED_AS_EXPECTED', 'replayed_after_restart': 'STORED',
        'measurement_matches_csv': True, 'elapsed_seconds': round(time.monotonic()-started, 2),
        'scope': 'controlled broker stop; publisher retries explicitly; no producer-side buffer'}, indent=2))


if __name__ == '__main__':
    main()
