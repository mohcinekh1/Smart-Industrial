"""Exerce une absence puis une reprise réelle du rejeu MQTT local."""
import json
from pathlib import Path
import sys
import time
from check_replay import cfg, connect, read_verified, envelope, publish, await_count


def main():
    run_name = sys.argv[1] if len(sys.argv) == 2 else 'phase7-check'
    if run_name not in ('phase7-check', 'phase7-check2'):
        raise RuntimeError('Nom de recette non autorisé')
    watch = json.loads((Path(__file__).resolve().parent / f'.local/watch-{run_name}.json').read_text(encoding='utf-8-sig'))
    if watch['source_id'] != cfg['source_id'] or watch['timeout_seconds'] != 8:
        raise RuntimeError('Configuration de la recette de surveillance inattendue')
    rows, _, _ = read_verified()
    with connect(cfg['database']) as conn:
        def events():
            return conn.execute('''SELECT id,started_at,ended_at,evidence->>'monitor_since'
                FROM sensor_quality_event WHERE data_source_id=%s AND code='REPLAY_DELIVERY_GAP'
                  AND rule_version='replay-delivery-v1' AND (evidence->>'monitor_since')::timestamptz=%s::timestamptz
                ORDER BY detected_at''', (cfg['source_id'], watch['since'])).fetchall()
        deadline=time.monotonic()+50
        while time.monotonic()<deadline:
            current=events()
            if len(current)==1 and current[0][2] is None:
                break
            time.sleep(.2)
        else:
            raise AssertionError('Aucun événement de réception ouvert dans le délai')
        event_id=current[0][0]
        time.sleep(2)
        if len(events())!=1:
            raise AssertionError('La surveillance a dupliqué son événement ouvert')
        already={x[0].isoformat() for x in conn.execute('SELECT observed_at FROM sensor_measurement WHERE data_source_id=%s', (cfg['source_id'],)).fetchall()}
        duplicate=next(r for r in rows if r['ac_power_kw'] and r['interval_start_utc'] in already)
        duplicate_id='delivery-watch-duplicate-'+run_name+'-'+duplicate['interval_start_utc']
        publish(envelope(duplicate,duplicate_id))
        await_count(conn,'MQTT_INGESTION_RESULT',1,'ACCEPTED',duplicate_id)
        time.sleep(2)
        if len(events())!=1 or events()[0][2] is not None:
            raise AssertionError('Un ancien point répété a clôturé à tort le constat')
        row=next(r for r in rows if r['ac_power_kw'] and r['interval_start_utc'] not in already)
        message_id='delivery-watch-'+run_name+'-'+row['interval_start_utc']
        publish(envelope(row,message_id))
        await_count(conn,'MQTT_INGESTION_RESULT',1,'ACCEPTED',message_id)
        deadline=time.monotonic()+12
        while time.monotonic()<deadline:
            current=events()
            if current and current[0][2] is not None:
                break
            time.sleep(.2)
        else:
            raise AssertionError('Le retour de réception ne clôture pas le constat')
        receipt=conn.execute('SELECT received_at FROM ingestion_receipt WHERE data_source_id=%s AND message_id=%s',
                             (cfg['source_id'],message_id)).fetchone()[0]
        if current[0][0]!=event_id or current[0][2]!=receipt or current[0][2]<current[0][1]:
            raise AssertionError('Horodatage de clôture incorrect')
        print(json.dumps({'opened_events':1,'duplicates_while_open':0,'old_point_new_id_did_not_close':True,'closed_on_new_receipt':True,
            'received_message_from_verified_pvdaq':True,'timeout_seconds':8,'poll_ms':1000,
            'scope':'local accelerated replay test; not a physical device or production threshold'},indent=2))


if __name__=='__main__':
    main()
