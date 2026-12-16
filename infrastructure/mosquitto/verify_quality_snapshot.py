"""Vérifie les preuves SQL de la recette de qualité du 4 décembre 2026."""
from datetime import datetime
import json
from check_replay import cfg, connect


def dt(text):
    return datetime.fromisoformat(text.replace('Z', '+00:00'))


def main():
    with connect(cfg['database']) as conn:
        events = conn.execute('''SELECT code, started_at, ended_at, evidence->>'window_start', evidence->>'cutoff'
            FROM sensor_quality_event WHERE data_source_id=%s AND rule_version='replay-quality-v1'
            ORDER BY started_at,code''', (cfg['source_id'],)).fetchall()
        def count(code, start, window, cutoff):
            return sum(e[0] == code and e[1] == dt(start) and e[3] == window and e[4] == cutoff for e in events)
        zero_window, zero_cutoff = '2024-10-20T07:00:00Z', '2024-10-20T07:15:00Z'
        main_window, main_cutoff = '2024-10-21T19:00:00Z', '2024-10-21T22:00:00Z'
        assert count('REPLAY_SLOT_NOT_RECEIVED', zero_window, zero_window, zero_cutoff) == 1
        assert count('REPLAY_NO_VALID_VALUE', zero_window, zero_window, zero_cutoff) == 1
        for start in ('2024-10-21T19:45:00Z','2024-10-21T20:45:00Z','2024-10-21T21:30:00Z','2024-10-21T21:45:00Z'):
            assert count('REPLAY_SLOT_NOT_RECEIVED', start, main_window, main_cutoff) == 1
        assert count('REPLAY_STALE','2024-10-21T21:45:00Z',main_window,main_cutoff) == 1
        zero = conn.execute('''SELECT value_numeric,quality_status FROM sensor_measurement
            WHERE data_source_id=%s AND observed_at=%s''', (cfg['source_id'], dt(zero_window))).fetchone()
        late = conn.execute('''SELECT quality_status FROM sensor_measurement
            WHERE data_source_id=%s AND observed_at=%s''', (cfg['source_id'], dt('2024-10-21T19:45:00Z'))).fetchone()
        assert zero == (0.0, 'VALID') and late == ('VALID',)
    print(json.dumps({'initial_events_present_once': 7, 'late_measurements_present': 2,
        'zero_remains_valid': True, 'historical_evidence_preserved': True,
        'scope': 'local historical replay fixture only'}, indent=2))


if __name__ == '__main__':
    main()
