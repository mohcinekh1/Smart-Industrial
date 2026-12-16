"""Envoie deux véritables valeurs PVDAQ tardives dans la base de recette MQTT."""
from datetime import datetime
import json
from check_replay import cfg, connect, read_verified, envelope, publish, await_count


def main():
    rows, _, _ = read_verified()
    times = ['2024-10-20T07:00:00+00:00', '2024-10-21T19:45:00+00:00']
    selected = [next(r for r in rows if r['interval_start_utc'] == at) for at in times]
    if float(selected[0]['ac_power_kw']) != 0.0:
        raise AssertionError('La valeur historique de contrôle ne vaut pas zéro')
    with connect(cfg['database']) as conn:
        for row in selected:
            at = datetime.fromisoformat(row['interval_start_utc'])
            if conn.execute('SELECT count(*) FROM sensor_measurement WHERE observed_at=%s AND data_source_id=%s',
                            (at, cfg['source_id'])).fetchone()[0]:
                raise RuntimeError('Créneau déjà reçu : utiliser une base de recette neuve pour cet essai')
            prior = conn.execute('''SELECT count(*) FROM sensor_quality_event
                WHERE data_source_id=%s AND code='REPLAY_SLOT_NOT_RECEIVED' AND started_at=%s''',
                (cfg['source_id'], at)).fetchone()[0]
            if prior == 0:
                raise RuntimeError('Effectuer le contrôle initial de la fenêtre avant la publication tardive')
            message_id = 'quality-late-' + row['interval_start_utc']
            publish(envelope(row, message_id))
            await_count(conn, 'MQTT_INGESTION_RESULT', 1, 'ACCEPTED', message_id)
            actual = conn.execute('''SELECT value_numeric,quality_status FROM sensor_measurement
                WHERE observed_at=%s AND data_source_id=%s''', (at, cfg['source_id'])).fetchone()
            if actual != (float(row['ac_power_kw']), 'VALID'):
                raise AssertionError('La mesure stockée diffère du CSV vérifié')
            after = conn.execute('''SELECT count(*) FROM sensor_quality_event
                WHERE data_source_id=%s AND code='REPLAY_SLOT_NOT_RECEIVED' AND started_at=%s''',
                (cfg['source_id'], at)).fetchone()[0]
            if after != prior:
                raise AssertionError('Historique du constat initial modifié')
    print(json.dumps({'late_messages': 2, 'zero_value': 'VALID',
        'source': 'verified historical PVDAQ CSV', 'prior_events_preserved': True}, indent=2))


if __name__ == '__main__':
    main()
