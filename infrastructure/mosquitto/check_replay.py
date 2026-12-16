"""Recette MQTT→Spring→SQL sur base isolée, sans toucher les données applicatives."""
from __future__ import annotations
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'infrastructure/database'))
from db import connect  # noqa: E402
from import_pvdaq_sample import read_verified  # noqa: E402

cfg = json.loads((Path(__file__).resolve().parent / '.local/connection.json').read_text(encoding='utf-8'))
if not re.fullmatch(r'siip_test_mqtt_[a-f0-9]{12}', cfg['database']):
    raise RuntimeError('Base de recette MQTT exigée')


def envelope(row, message_id):
    at = datetime.fromisoformat(row['interval_start_utc'])
    payload = {'contract_version': 1, 'message_id': message_id, 'installation_id': cfg['installation_id'],
               'sensor_id': cfg['sensor_id'], 'source_id': cfg['source_id'],
               'points': [{'external_signal': 'ac_power_kw', 'observed_at': at.isoformat(),
                           'interval_end': (at + timedelta(minutes=15)).isoformat(),
                           'value': float(row['ac_power_kw']) if row['ac_power_kw'] else None, 'source_unit': 'kW'}]}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def publish(data, *, outsider=False):
    user = cfg['outsider_user'] if outsider else cfg['producer_user']
    password = cfg['outsider_password'] if outsider else cfg['producer_password']
    result = subprocess.run(['docker', 'exec', '-i', 'siip-mqtt-test-broker-1', 'mosquitto_pub', '-h', '127.0.0.1',
                             '-u', user, '-P', password, '-q', '1', '-t', cfg['topic'], '-s'],
                            input=data, capture_output=True, timeout=10)
    if result.returncode != 0:
        raise RuntimeError('Publication MQTT impossible')


def audit_count(conn, action, status=None, message_id=None):
    return conn.execute('''SELECT count(*) FROM audit_event WHERE action_code=%s
        AND (%s::text IS NULL OR details->>'status'=%s)
        AND (%s::text IS NULL OR details->>'message_id'=%s)''', (action, status, status, message_id, message_id)).fetchone()[0]


def await_count(conn, action, minimum, status=None, message_id=None):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if audit_count(conn, action, status, message_id) >= minimum:
            return
        time.sleep(.2)
    raise AssertionError(f'Résultat MQTT absent : {action} / {status}')


def main():
    rows, _, _ = read_verified()
    by_time = {r['interval_start_local'][11:16]: r for r in rows if r['interval_start_local'].startswith('2024-10-21')}
    selected = [by_time[t] for t in ('12:00', '12:30', '12:15')]
    with connect(cfg['database']) as conn:
        if conn.execute('SELECT count(*) FROM sensor_measurement').fetchone()[0] != 0:
            raise RuntimeError('La recette nécessite la base MQTT nouvellement créée sans mesures')
        messages = []
        for row in selected:
            message_id = 'pvdaq-2107-' + row['interval_start_utc']
            payload = envelope(row, message_id)
            messages.append((row, message_id, payload))
            publish(payload)
            await_count(conn, 'MQTT_INGESTION_RESULT', 1, 'ACCEPTED', message_id)
        original, message_id, payload = messages[0]
        publish(payload)
        await_count(conn, 'MQTT_INGESTION_RESULT', 1, 'REUSED', message_id)
        conflicting = json.loads(payload)
        conflicting['test_marker'] = 'contradiction de contenu pour la recette'
        publish(json.dumps(conflicting, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode())
        await_count(conn, 'MQTT_INGESTION_RESULT', 1, 'CONFLICT', message_id)
        rejected_before = audit_count(conn, 'MQTT_ENVELOPE_REJECTED')
        invalid = json.loads(payload); invalid['sensor_id'] = '00000000-0000-0000-0000-000000000000'
        publish(json.dumps(invalid, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode())
        await_count(conn, 'MQTT_ENVELOPE_REJECTED', rejected_before + 1)
        invalid_before = audit_count(conn, 'MQTT_INGESTION_RESULT')
        publish(payload, outsider=True)
        time.sleep(1.5)
        if audit_count(conn, 'MQTT_INGESTION_RESULT') != invalid_before:
            raise AssertionError('Publication interdite arrivée à l’abonné')
        actual = conn.execute('''SELECT m.observed_at,m.value_numeric,m.quality_status,m.source_unit,d.source_kind,d.generation_method
            FROM sensor_measurement m JOIN data_source d ON d.id=m.data_source_id ORDER BY m.observed_at''').fetchall()
        expected = sorted((datetime.fromisoformat(row['interval_start_utc']),float(row['ac_power_kw']), 'VALID','kW','PUBLIC_DATASET','DATASET_REPLAY') for row in selected)
        if actual != expected:
            raise AssertionError('Les mesures stockées ne correspondent pas aux valeurs PVDAQ')
        stored = conn.execute('SELECT payload_content FROM ingestion_receipt WHERE message_id=%s', (message_id,)).fetchone()[0]
        if bytes(stored) != payload:
            raise AssertionError('Contenu MQTT original non conservé')
        print(json.dumps({'database': cfg['database'], 'source_kind': 'PUBLIC_DATASET', 'generation_method': 'DATASET_REPLAY',
            'measurements_verified_against_csv': len(actual), 'order_test': 'LATE_POINT_STORED_CHRONOLOGICALLY',
            'duplicate': 'REUSED_WITHOUT_NEW_POINT', 'changed_payload': 'CONFLICT', 'invalid_context': 'AUDITED',
            'unauthorized_publish': 'NOT_RECEIVED', 'original_bytes_sha256': hashlib.sha256(payload).hexdigest(),
            'scope': 'historical replay test, not live telemetry'}, indent=2))


if __name__ == '__main__':
    main()
