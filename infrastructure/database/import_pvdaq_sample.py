"""Importe trois journées PVDAQ vérifiées dans une nouvelle base de recette isolée."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
from uuid import uuid4

from psycopg import sql
from psycopg.types.json import Jsonb
from db import connect, create_test_database, migrate

PROJECT = Path(__file__).resolve().parents[2]
DATA = PROJECT / 'ai-service/anomaly/data/prepared/pvdaq2107_2024_15min.csv'
QUALITY = DATA.with_name('pvdaq2107_2024_quality.json')
MANIFEST = PROJECT / 'ai-service/anomaly/data/manifests/pvdaq2107_2024.json'
DAYS = ('2024-10-20', '2024-10-21', '2024-10-22')
SIGNALS = (
    ('ac_power_kw', 'Puissance AC', 'kW', 'POWER', 'SOURCE_REPORTED', 'SITE_AC_METER'),
    ('poa_irradiance_w_m2', 'Irradiance POA', 'W/m2', 'IRRADIANCE', 'MEAN', 'DATASET_METEO_GROUP'),
    ('ambient_temperature_c', 'Température ambiante', 'degC', 'TEMPERATURE', 'MEAN', 'DATASET_METEO_GROUP'),
)


def digest(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def insert(conn, table, **values):
    values.setdefault('id', uuid4())
    query = sql.SQL('INSERT INTO siip.{} ({}) VALUES ({}) RETURNING id').format(
        sql.Identifier(table), sql.SQL(',').join(map(sql.Identifier, values)),
        sql.SQL(',').join(sql.Placeholder() for _ in values))
    return conn.execute(query, list(values.values())).fetchone()[0]


def read_verified():
    quality = json.loads(QUALITY.read_text(encoding='utf-8-sig'))
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
    if digest(DATA) != quality['dataset_sha256'] or digest(MANIFEST) != quality['manifest_sha256']:
        raise ValueError('Empreinte du fichier préparé ou du manifeste incorrecte')
    if manifest['dataset_id'] != quality['dataset_id'] or manifest['alignment']['interval_minutes'] != 15:
        raise ValueError('Manifeste et rapport qualité incompatibles')
    with DATA.open(encoding='utf-8-sig', newline='') as handle:
        rows = [row for row in csv.DictReader(handle) if row['interval_start_local'][:10] in DAYS]
    if len(rows) != 288 or len({row['interval_start_utc'] for row in rows}) != len(rows):
        raise ValueError('Extrait de trois jours incomplet ou avec doublons')
    for row in rows:
        local = datetime.fromisoformat(row['interval_start_local'])
        utc = datetime.fromisoformat(row['interval_start_utc'])
        if local.utcoffset() != timedelta(hours=-7) or local != utc or row['dataset_id'] != manifest['dataset_id'] or row['system_id'] != '2107':
            raise ValueError('Identité, fuseau ou correspondance temporelle invalide')
    return rows, manifest, quality


def execute(database: str):
    if not re.fullmatch(r'siip_test_pvdaq_[a-z0-9]{8,20}', database):
        raise ValueError('La cible doit être une nouvelle base siip_test_pvdaq_<identifiant>')
    rows, manifest, quality = read_verified()  # avant toute création de base
    create_test_database(database)  # refuse toute base existante ; aucun DROP
    migrate(database)
    with connect(database, autocommit=False) as conn:
        with conn.transaction():
            solar = conn.execute("SELECT id FROM industrial_domain WHERE code='SOLAR_PV'").fetchone()[0]
            role = conn.execute("SELECT id FROM app_role WHERE code='OPERATOR'").fetchone()[0]
            site = insert(conn, 'installation', domain_id=solar, code='pvdaq-2107-2024-public', name='PVDAQ 2107 — historique public',
                          time_zone='America/Los_Angeles', profile_code='PVDAQ_SITE_METER', profile_version=1)
            user = insert(conn, 'app_user', normalized_email='operator@example.invalid', display_name='Compte de recette PVDAQ')
            conn.execute("INSERT INTO user_credential(user_id,password_hash) VALUES (%s,'{bcrypt}' || crypt(%s,gen_salt('bf',12)))", (user, 'fixture-only-password-2026'))
            conn.execute('INSERT INTO installation_access(user_id,installation_id,role_id) VALUES (%s,%s,%s)', (user, site, role))
            source = insert(conn, 'data_source', installation_id=site, code='pvdaq-2107-prepared-2024', configuration_version=1,
                            source_kind='PUBLIC_DATASET', generation_method='DATASET_REPLAY', timestamp_time_zone='UTC',
                            source_reference=manifest['source']['doi'], dataset_version=manifest['dataset_id'], license=manifest['source']['license'],
                            metadata=Jsonb({'prepared_sha256': quality['dataset_sha256'], 'manifest_sha256': quality['manifest_sha256'],
                                            'local_days': DAYS, 'purpose': 'historical integration test; not live telemetry'}))
            groups = {}
            for code, name in [('SITE_AC_METER', 'Compteur AC du site'), ('DATASET_METEO_GROUP', 'Mesures météo du site')]:
                kind = insert(conn, 'equipment_type', domain_id=solar, code=code, name=name)
                groups[code] = insert(conn, 'equipment', installation_id=site, domain_id=solar, equipment_type_id=kind,
                                      code=code, name=name, parameters=Jsonb({'scope': 'regroupement logique; aucun identifiant matériel inventé'}))
            for code, name, unit, dimension, aggregation, group in SIGNALS:
                definition = insert(conn, 'measurement_definition', domain_id=solar, code=code, version=1, name=name,
                                    value_kind='NUMERIC', dimension=dimension, canonical_unit=unit, aggregation=aggregation)
                sensor = insert(conn, 'sensor', installation_id=site, domain_id=solar, equipment_id=groups[group],
                                measurement_definition_id=definition, value_kind='NUMERIC', code=code, name=name, expected_interval_seconds=900)
                insert(conn, 'source_channel', installation_id=site, data_source_id=source, sensor_id=sensor, external_signal=code, source_unit=unit)
            expected = []
            for day in DAYS:
                points = []
                for row in (r for r in rows if r['interval_start_local'].startswith(day)):
                    at = datetime.fromisoformat(row['interval_start_utc'])
                    for code, _, unit, *_ in SIGNALS:
                        value = float(row[code]) if row[code] else None
                        points.append({'external_signal': code, 'observed_at': at.isoformat(), 'interval_end': (at + timedelta(minutes=15)).isoformat(), 'value': value, 'source_unit': unit})
                        expected.append((at, code, value, 'MISSING' if value is None else 'VALID', unit))
                content = json.dumps({'contract_version': 1, 'points': points}, ensure_ascii=False, allow_nan=False).encode()
                result = conn.execute('SELECT * FROM admit_message(%s,%s,%s)', (source, 'pvdaq-2024-' + day, content)).fetchone()
                if result[1:] != ('ACCEPTED', 288, 0):
                    raise ValueError(f'Admission refusée pour {day}: {result[1:]}')
                repeated = conn.execute('SELECT * FROM admit_message(%s,%s,%s)', (source, 'pvdaq-2024-' + day, content)).fetchone()
                if repeated[1] != 'REUSED':
                    raise ValueError('Le rejeu identique n’a pas été reconnu')
            actual = conn.execute('''SELECT m.observed_at,c.external_signal,m.value_numeric,m.quality_status,m.source_unit
                FROM sensor_measurement m JOIN source_channel c ON c.id=m.source_channel_id
                WHERE m.data_source_id=%s ORDER BY m.observed_at,c.external_signal''', (source,)).fetchall()
            if actual != sorted(expected):
                raise ValueError('Les mesures stockées diffèrent du fichier préparé')
            counts = dict(conn.execute('SELECT quality_status,count(*) FROM sensor_measurement WHERE data_source_id=%s GROUP BY quality_status', (source,)).fetchall())
    return {'database': database, 'dataset_id': manifest['dataset_id'], 'source_kind': 'PUBLIC_DATASET', 'generation_method': 'DATASET_REPLAY',
            'sha256': quality['dataset_sha256'], 'days_local': DAYS, 'intervals': len(rows), 'points_verified': len(expected), 'quality_counts': counts,
            'message_replays': 'REUSED', 'scope': 'historical integration, not live telemetry or model validation'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True, help='nouvelle base siip_test_pvdaq_<identifiant>')
    args = parser.parse_args()
    print(json.dumps(execute(args.database), ensure_ascii=False, indent=2))
