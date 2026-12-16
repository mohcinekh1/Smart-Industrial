"""Prépare une base et un broker MQTT isolés pour un rejeu PVDAQ historique."""
from __future__ import annotations

import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'infrastructure/database'))
from db import connect, create_test_database, migrate  # noqa: E402
from import_pvdaq_sample import digest, insert, read_verified, DATA, MANIFEST  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402

LOCAL = Path(__file__).resolve().parent / '.local'
IMAGE = 'eclipse-mosquitto:2.0.22@sha256:81a6193ae693942a3231cd3ac52875b02b7e3a19da671b2fb4b55cc874c5b279'


def main() -> None:
    if LOCAL.exists():
        raise RuntimeError('Configuration locale existante : ne pas écraser les secrets ou un broker actif')
    rows, manifest, _ = read_verified()
    database = 'siip_test_mqtt_' + uuid4().hex[:12]
    if not re.fullmatch(r'siip_test_mqtt_[a-f0-9]{12}', database):
        raise RuntimeError('Nom de base de recette invalide')
    create_test_database(database)
    migrate(database)
    with connect(database, autocommit=False) as conn:
        with conn.transaction():
            solar = conn.execute("SELECT id FROM industrial_domain WHERE code='SOLAR_PV'").fetchone()[0]
            site = insert(conn, 'installation', domain_id=solar, code='pvdaq-mqtt-test', name='PVDAQ 2107 — rejeu MQTT de recette',
                          time_zone='America/Los_Angeles', profile_code='PVDAQ_SITE_METER', profile_version=1)
            kind = insert(conn, 'equipment_type', domain_id=solar, code='PVDAQ_METER', name='Compteur du site')
            equipment = insert(conn, 'equipment', installation_id=site, domain_id=solar, equipment_type_id=kind,
                               code='SITE_AC_METER', name='Compteur AC du site', parameters=Jsonb({'scope': 'regroupement logique'}))
            definition = insert(conn, 'measurement_definition', domain_id=solar, code='ac_power_kw', version=1, name='Puissance AC',
                                value_kind='NUMERIC', dimension='POWER', canonical_unit='kW', aggregation='SOURCE_REPORTED')
            sensor = insert(conn, 'sensor', installation_id=site, domain_id=solar, equipment_id=equipment,
                            measurement_definition_id=definition, value_kind='NUMERIC', code='ac_power_kw', name='Puissance AC', expected_interval_seconds=900)
            source = insert(conn, 'data_source', installation_id=site, code='pvdaq-mqtt-replay', configuration_version=1,
                            source_kind='PUBLIC_DATASET', generation_method='DATASET_REPLAY', timestamp_time_zone='UTC',
                            source_reference=manifest['source']['doi'], dataset_version=manifest['dataset_id'], license=manifest['source']['license'],
                            metadata=Jsonb({'prepared_sha256': digest(DATA), 'manifest_sha256': digest(MANIFEST), 'purpose': 'local MQTT replay test, not live telemetry'}))
            insert(conn, 'source_channel', installation_id=site, data_source_id=source, sensor_id=sensor, external_signal='ac_power_kw', source_unit='kW')
    topic = f'siip/v1/installations/{site}/sensors/{sensor}/measurements'
    LOCAL.mkdir(parents=True, exist_ok=False)
    broker_config = LOCAL / 'config'
    broker_config.mkdir()
    producer_password, consumer_password, outsider_password = (secrets.token_urlsafe(24) for _ in range(3))
    for user, password, first in [('replay', producer_password, True), ('ingestion', consumer_password, False), ('outside', outsider_password, False)]:
        args = ['docker', 'run', '--rm', '-v', f'{broker_config.resolve()}:/config', '--entrypoint', 'mosquitto_passwd', IMAGE,
                '-b', *(['-c'] if first else []), '/config/passwd', user, password]
        subprocess.run(args, check=True, capture_output=True)
    (broker_config / 'acl').write_text(f'user replay\ntopic write {topic}\n\nuser ingestion\ntopic read {topic}\n\nuser outside\n', encoding='utf-8')
    (broker_config / 'mosquitto.conf').write_text('listener 1883 0.0.0.0\nallow_anonymous false\npassword_file /mosquitto/config/passwd\nacl_file /mosquitto/config/acl\nretain_available false\npersistence true\npersistence_location /mosquitto/data/\nautosave_interval 1\nmax_packet_size 1048576\n', encoding='utf-8')
    (LOCAL / 'connection.json').write_text(json.dumps({'database': database, 'installation_id': str(site), 'sensor_id': str(sensor), 'source_id': str(source),
        'topic': topic, 'producer_user': 'replay', 'producer_password': producer_password, 'consumer_user': 'ingestion', 'consumer_password': consumer_password,
        'outsider_user': 'outside', 'outsider_password': outsider_password}, indent=2), encoding='utf-8')
    print(json.dumps({'database': database, 'topic': topic, 'source_kind': 'PUBLIC_DATASET', 'generation_method': 'DATASET_REPLAY',
                      'available_intervals': len(rows), 'configuration': str(LOCAL.relative_to(ROOT)), 'passwords_printed': False}, indent=2))


if __name__ == '__main__':
    main()
