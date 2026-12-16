"""Éprouve des messages invalides sans modifier une mesure historique existante."""
import json
from datetime import datetime
from check_replay import cfg, connect, read_verified, envelope, publish, audit_count, await_count


def main():
    rows, _, _ = read_verified()
    row = next(r for r in rows if r['interval_start_local'].startswith('2024-10-21T12:00:00'))
    later = next(r for r in rows if r['interval_start_local'].startswith('2024-10-21T13:30:00'))
    with connect(cfg['database']) as conn:
        before = audit_count(conn, 'MQTT_ENVELOPE_REJECTED')
        publish(b'{')
        await_count(conn, 'MQTT_ENVELOPE_REJECTED', before + 1)
        wrong_channel = json.loads(envelope(row, 'bad-unknown-channel'))
        wrong_channel['points'][0]['external_signal'] = 'unknown_fixture_channel'
        publish(json.dumps(wrong_channel, sort_keys=True, separators=(',', ':')).encode())
        await_count(conn, 'MQTT_ENVELOPE_REJECTED', before + 2)
        wrong_unit = json.loads(envelope(row, 'bad-unit-existing-point'))
        wrong_unit['points'][0]['source_unit'] = 'W'
        publish(json.dumps(wrong_unit, sort_keys=True, separators=(',', ':')).encode())
        await_count(conn, 'MQTT_INGESTION_RESULT', 1, 'CONFLICT', 'bad-unit-existing-point')
        valid_id = 'pvdaq-2107-after-invalid-2024-10-21T13:30'
        publish(envelope(later, valid_id))
        await_count(conn, 'MQTT_INGESTION_RESULT', 1, 'ACCEPTED', valid_id)
        point = conn.execute('SELECT value_numeric,quality_status,source_unit FROM sensor_measurement WHERE observed_at=%s',
                             (datetime.fromisoformat(row['interval_start_utc']),)).fetchone()
        if point != (float(row['ac_power_kw']), 'VALID', 'kW'):
            raise AssertionError('La mesure initiale a changé après le test de mauvaise unité')
    print(json.dumps({'malformed_json': 'AUDITED', 'unknown_channel': 'AUDITED',
        'wrong_unit_on_existing_point': 'CONFLICT_NO_OVERWRITE', 'valid_message_after_errors': 'ACCEPTED',
        'scope': 'negative synthetic envelopes; original PVDAQ point unchanged'}, indent=2))


if __name__ == '__main__':
    main()
