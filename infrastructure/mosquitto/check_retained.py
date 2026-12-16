"""Vérifie le refus d'une publication MQTT retenue par le broker de recette."""
import json
import subprocess
import time
from check_replay import cfg, connect, read_verified, envelope, audit_count


def main():
    rows, _, _ = read_verified()
    row = next(r for r in rows if r['interval_start_local'].startswith('2024-10-21T14:30:00'))
    message_id = 'pvdaq-retained-rejection-test'
    with connect(cfg['database']) as conn:
        before = audit_count(conn, 'MQTT_INGESTION_RESULT', message_id=message_id)
        result = subprocess.run(['docker', 'exec', '-i', 'siip-mqtt-test-broker-1', 'mosquitto_pub',
            '-h', '127.0.0.1', '-u', cfg['producer_user'], '-P', cfg['producer_password'],
            '-q', '1', '-r', '-t', cfg['topic'], '-s'], input=envelope(row, message_id),
            capture_output=True, timeout=10)
        time.sleep(1.5)
        after = audit_count(conn, 'MQTT_INGESTION_RESULT', message_id=message_id)
        if result.returncode == 0 or after != before:
            raise AssertionError('Publication retenue non refusée ou arrivée en base')
    print(json.dumps({'retained_publish': 'BROKER_REJECTED', 'database_receipt': 'NONE',
                      'scope': 'local MQTT broker configuration'}, indent=2))


if __name__ == '__main__':
    main()
