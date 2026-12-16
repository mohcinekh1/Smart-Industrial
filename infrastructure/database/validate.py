"""Real PostgreSQL/TimescaleDB integration tests; never touches application rows.

Creates unique siip_test_* databases, leaves them available for inspection.
All fabricated values belong to DEMO sources and are software test fixtures.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from itertools import islice
import re
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from db import ROOT, MIGRATIONS, backup_database, restore_database, connect, create_test_database, docker, migrate

DB = 'siip_test_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:6]
RESTORED = DB + '_restore'
EVIDENCE = {'stage': '04', 'database': DB, 'restored_database': RESTORED, 'tests': []}
IDS = {}


def insert(conn, table, **values):
    values.setdefault('id', uuid4())
    stmt = sql.SQL('INSERT INTO {} ({}) VALUES ({}) RETURNING id').format(
        sql.Identifier('siip', table), sql.SQL(',').join(map(sql.Identifier, values)),
        sql.SQL(',').join(sql.Placeholder() for _ in values))
    return conn.execute(stmt, list(values.values())).fetchone()[0]


def setup_fixture(conn):
    solar, wind = conn.execute("SELECT id FROM industrial_domain ORDER BY code").fetchall()
    solar, wind = solar[0], wind[0]
    IDS.update(solar=solar, wind=wind)
    for key, domain in [('site', solar), ('other_site', solar), ('wind_site', wind)]:
        IDS[key] = insert(conn, 'installation', domain_id=domain, code=key, name='Fixture DEMO ' + key,
                          time_zone='UTC', profile_code='TEST_FIXTURE_ONLY', profile_version=1)
    for key, domain in [('type', solar), ('wind_type', wind)]:
        IDS[key] = insert(conn, 'equipment_type', domain_id=domain, code=key, name='Fixture ' + key)
    for key, site in [('equipment', IDS['site']), ('other_equipment', IDS['site']), ('remote_equipment', IDS['other_site'])]:
        IDS[key] = insert(conn, 'equipment', installation_id=site, domain_id=solar,
                          equipment_type_id=IDS['type'], code=key, name='Fixture ' + key)
    IDS['component'] = insert(conn, 'component', equipment_id=IDS['other_equipment'], code='part', name='Fixture part', component_type_code='TEST')
    for kind, unit in [('NUMERIC', 'kW'), ('BOOLEAN', None), ('ENUM', None)]:
        definition = insert(conn, 'measurement_definition', domain_id=solar, code=kind, version=1, name=kind,
                            value_kind=kind, dimension='TEST', canonical_unit=unit, aggregation='INSTANT',
                            allowed_values=Jsonb(['RUNNING', 'STOPPED']) if kind == 'ENUM' else None)
        IDS['definition_' + kind] = definition
        IDS['sensor_' + kind] = insert(conn, 'sensor', installation_id=IDS['site'], domain_id=solar,
                                       equipment_id=IDS['equipment'], measurement_definition_id=definition,
                                       value_kind=kind, code=kind, name='Fixture ' + kind, expected_interval_seconds=900)
    IDS['remote_sensor'] = insert(conn, 'sensor', installation_id=IDS['other_site'], domain_id=solar,
                                  equipment_id=IDS['remote_equipment'], measurement_definition_id=IDS['definition_NUMERIC'],
                                  value_kind='NUMERIC', code='remote', name='Fixture remote')
    for version in [1, 2]:
        source = insert(conn, 'data_source', installation_id=IDS['site'], code='software-fixture', configuration_version=version,
                        source_kind='DEMO', generation_method='DEMO_FIXTURE', timestamp_time_zone='UTC',
                        metadata=Jsonb({'purpose': 'integration tests; invented software fixture, no scientific result'}))
        IDS['source' + str(version)] = source
        for kind, unit in [('NUMERIC', 'kW'), ('BOOLEAN', None), ('ENUM', None)]:
            IDS[f'channel{version}_{kind}'] = insert(conn, 'source_channel', installation_id=IDS['site'],
                   data_source_id=source, sensor_id=IDS['sensor_' + kind], external_signal=kind, source_unit=unit)
    IDS['user'] = insert(conn, 'app_user', normalized_email='fixture@example.invalid', display_name='Software fixture')
    IDS['platform_role'] = conn.execute("SELECT id FROM app_role WHERE code='PLATFORM_ADMIN'").fetchone()[0]
    IDS['local_role'] = conn.execute("SELECT id FROM app_role WHERE code='OPERATOR'").fetchone()[0]


def point(value=0, kind='NUMERIC', at='2024-01-01T12:00:00Z', unit='kW'):
    p = {'external_signal': kind, 'observed_at': at, 'value': value}
    if kind == 'NUMERIC': p['source_unit'] = unit
    return p


def payload(points):
    return json.dumps({'contract_version': 1, 'points': points}, ensure_ascii=False, allow_nan=False).encode()


def admit(conn, points=None, source=None, message=None, content=None):
    return conn.execute('SELECT * FROM admit_message(%s,%s,%s)',
        (source or IDS['source1'], message or str(uuid4()), content if content is not None else payload(points))).fetchone()


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect(DB, autocommit=False)

    def tearDown(self):
        self.conn.rollback()
        self.conn.close()

    def rejected(self, statement, params=(), state=None):
        with self.assertRaises(psycopg.Error) as error:
            with self.conn.transaction(): self.conn.execute(statement, params)
        if state: self.assertEqual(error.exception.sqlstate, state)

    def accepted_receipt(self):
        return admit(self.conn, [point()])[0]

    def direct_point(self, **overrides):
        values = dict(source_channel_id=IDS['channel1_NUMERIC'], observed_at='2024-02-01T12:00:00Z',
                      installation_id=IDS['site'], data_source_id=IDS['source1'], sensor_id=IDS['sensor_NUMERIC'],
                      ingestion_receipt_id=self.accepted_receipt(), value_kind='NUMERIC', value_numeric=1,
                      source_unit='kW', quality_status='VALID')
        values.update(overrides)
        stmt = sql.SQL('INSERT INTO sensor_measurement ({}) VALUES ({})').format(
            sql.SQL(',').join(map(sql.Identifier, values)), sql.SQL(',').join(sql.Placeholder() for _ in values))
        return stmt, list(values.values())

    def test_01_migrations_idempotent_and_checksummed(self):
        self.assertEqual(migrate(DB), [])
        with tempfile.TemporaryDirectory(prefix='siip_migrations_') as temp:
            directory = Path(temp)
            for f in MIGRATIONS.glob('*.sql'): shutil.copy2(f, directory / f.name)
            first = sorted(directory.glob('*.sql'))[0]
            first.write_bytes(first.read_bytes() + b'\n-- changed')
            with self.assertRaisesRegex(RuntimeError, 'Checksum mismatch'): migrate(DB, directory)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM siip_meta.schema_migration').fetchone()[0], len(list(MIGRATIONS.glob('V[0-9]*__*.sql'))))

    def test_02_cross_domain_equipment_rejected(self):
        self.rejected('INSERT INTO equipment(installation_id,domain_id,equipment_type_id,code,name) VALUES(%s,%s,%s,%s,%s)',
                      (IDS['site'],IDS['solar'],IDS['wind_type'],'bad','bad'), '23503')

    def test_03_wrong_component_rejected(self):
        self.rejected('''INSERT INTO sensor(installation_id,domain_id,equipment_id,component_id,measurement_definition_id,value_kind,code,name)
                      VALUES(%s,%s,%s,%s,%s,'NUMERIC','bad','bad')''',
                      (IDS['site'],IDS['solar'],IDS['equipment'],IDS['component'],IDS['definition_NUMERIC']), '23503')

    def test_04_cross_installation_source_channel_rejected(self):
        self.rejected('INSERT INTO source_channel(installation_id,data_source_id,sensor_id,external_signal,source_unit) VALUES(%s,%s,%s,%s,%s)',
                      (IDS['site'],IDS['source1'],IDS['remote_sensor'],'bad','kW'), '23503')

    def test_05_mismatched_context_rejected(self):
        for changes in [dict(installation_id=IDS['other_site']), dict(data_source_id=IDS['source2']),
                        dict(sensor_id=IDS['sensor_BOOLEAN']), dict(source_channel_id=IDS['channel2_NUMERIC'])]:
            with self.subTest(changes=changes): self.rejected(*self.direct_point(**changes), state='23503')

    def test_06_role_scopes_enforced(self):
        self.rejected('INSERT INTO user_role(user_id,role_id) VALUES(%s,%s)', (IDS['user'],IDS['local_role']), '23503')
        self.rejected('INSERT INTO installation_access(user_id,installation_id,role_id) VALUES(%s,%s,%s)',
                      (IDS['user'],IDS['site'],IDS['platform_role']), '23503')
        self.conn.execute('INSERT INTO user_role(user_id,role_id) VALUES(%s,%s)',(IDS['user'],IDS['platform_role']))
        self.conn.execute('INSERT INTO installation_access(user_id,installation_id,role_id) VALUES(%s,%s,%s)',
                          (IDS['user'],IDS['site'],IDS['local_role']))

    def test_07_concurrent_same_message(self):
        barrier = threading.Barrier(2)
        message = str(uuid4())
        content = payload([point(at='2024-03-01T12:00:00Z')])
        def worker(_):
            with connect(DB) as conn:
                barrier.wait(timeout=10)
                return admit(conn, message=message, content=content)
        with ThreadPoolExecutor(max_workers=2) as pool: rows = list(pool.map(worker, range(2)))
        self.assertEqual(sorted(r[1] for r in rows), ['ACCEPTED','REUSED'])
        self.assertEqual(rows[0][0], rows[1][0])
        self.assertEqual(sum(r[2] for r in rows),1)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM ingestion_receipt WHERE message_id=%s',(message,)).fetchone()[0],1)

    def test_08_same_id_changed_bytes_audited(self):
        message = str(uuid4())
        original = admit(self.conn,[point()],message=message)
        conflict = admit(self.conn,[point(value=2)],message=message)
        self.assertEqual(conflict[1], 'CONFLICT')
        self.assertEqual(original[0],conflict[0])
        self.assertEqual(self.conn.execute("SELECT count(*) FROM audit_event WHERE action_code='MESSAGE_ID_CONFLICT'").fetchone()[0],1)
        self.assertEqual(self.conn.execute('SELECT value_numeric FROM sensor_measurement WHERE ingestion_receipt_id=%s',(original[0],)).fetchone()[0],0)

    def test_09_new_message_replay_or_conflict(self):
        admit(self.conn,[point()])
        same = admit(self.conn,[point()])
        conflict = admit(self.conn,[point(value=3)])
        self.assertEqual(same[1:],('ACCEPTED',0,1))
        self.assertEqual(conflict[1], 'CONFLICT')
        self.assertEqual(self.conn.execute('SELECT rejection_code FROM ingestion_receipt WHERE id=%s',(conflict[0],)).fetchone()[0],'POINT_CONFLICT')
        self.assertEqual(self.conn.execute('SELECT count(*) FROM sensor_measurement WHERE ingestion_receipt_id=%s',(conflict[0],)).fetchone()[0],0)

    def test_10_failed_batch_and_caller_rollback_atomic(self):
        row = admit(self.conn,[point(), point(kind='UNKNOWN')])
        self.assertEqual(row[1],'REJECTED')
        self.assertEqual(self.conn.execute('SELECT count(*) FROM sensor_measurement WHERE ingestion_receipt_id=%s',(row[0],)).fetchone()[0],0)
        self.assertEqual(self.conn.execute('SELECT outcome FROM ingestion_receipt WHERE id=%s',(row[0],)).fetchone()[0],'REJECTED')
        # Finish the first transaction before another writer acquires this source's lock.
        self.conn.rollback()
        msg = str(uuid4())
        with connect(DB,autocommit=False) as another:
            self.assertEqual(admit(another,[point(at='2024-04-01T12:00:00Z')],message=msg)[1],'ACCEPTED')
            another.rollback()
        self.assertEqual(self.conn.execute('SELECT count(*) FROM ingestion_receipt WHERE message_id=%s',(msg,)).fetchone()[0],0)

    def test_11_missing_zero_false_preserved(self):
        row = admit(self.conn,[point(value=None),point(value=0,at='2024-01-01T12:15:00Z'),point(False,'BOOLEAN')])
        self.assertEqual(row[1:],('ACCEPTED',3,0))
        values = self.conn.execute('SELECT quality_status,value_numeric,value_boolean FROM sensor_measurement WHERE ingestion_receipt_id=%s ORDER BY value_kind,observed_at',(row[0],)).fetchall()
        self.assertEqual(values,[('VALID',None,False),('MISSING',None,None),('VALID',0.0,None)])

    def test_12_invalid_canonical_values_rejected(self):
        for changes in [dict(value_boolean=True),dict(value_numeric=float('nan')),dict(value_numeric=float('inf')),
                        dict(value_numeric=-float('inf')),dict(value_numeric=None),dict(value_kind='BOOLEAN'),
                        dict(quality_status='MISSING',quality_reason='absent'),dict(observed_at='infinity')]:
            with self.subTest(changes=changes): self.rejected(*self.direct_point(**changes),state='23514')

    def test_13_wrong_unit_retains_raw_without_canonical(self):
        row = admit(self.conn,[point(value=1000,unit='W')])
        self.assertEqual(row[1],'ACCEPTED')
        self.assertEqual(self.conn.execute('SELECT quality_status,quality_reason,value_numeric,raw_value,source_unit FROM sensor_measurement WHERE ingestion_receipt_id=%s',(row[0],)).fetchone(),
                         ('INVALID','UNIT_MISMATCH',None,1000,'W'))
        self.rejected(*self.direct_point(source_unit='W'),state='23514')

    def test_14_enum_catalogue_enforced(self):
        self.assertEqual(admit(self.conn,[point('RUNNING','ENUM')])[1],'ACCEPTED')
        row = admit(self.conn,[point('INVENTED','ENUM',at='2024-01-01T12:15:00Z')])
        self.assertEqual(row[1],'REJECTED')
        self.assertEqual(self.conn.execute('SELECT count(*) FROM sensor_measurement WHERE ingestion_receipt_id=%s',(row[0],)).fetchone()[0],0)

    def test_15_rejected_receipt_cannot_own_measurement(self):
        bad = admit(self.conn,content=b'not JSON')
        self.assertEqual(bad[1],'REJECTED')
        self.rejected(*self.direct_point(ingestion_receipt_id=bad[0]),state='23514')

    def test_16_late_observation_keeps_distinct_times(self):
        row = admit(self.conn,[point(at='2001-01-01T12:00:00+02:00')])
        observed,received = self.conn.execute('SELECT observed_at,received_at FROM sensor_measurement m JOIN ingestion_receipt r ON r.id=m.ingestion_receipt_id WHERE r.id=%s',(row[0],)).fetchone()
        self.assertEqual(observed,datetime(2001,1,1,10,tzinfo=timezone.utc))
        self.assertGreater(received,observed)
        self.assertEqual(admit(self.conn,[point(at='2024-01-01T12:00:00')])[1],'REJECTED')

    def test_17_semantic_references_and_history_immutable(self):
        receipt = self.accepted_receipt()
        for table,col,val,key in [('sensor','expected_interval_seconds',300,'sensor_NUMERIC'),
                                 ('measurement_definition','canonical_unit','W','definition_NUMERIC'),
                                 ('source_channel','external_signal','other','channel1_NUMERIC'),
                                 ('data_source','configuration_version',3,'source1'),
                                 ('equipment','parameters',Jsonb({'changed':True}),'equipment')]:
            stmt = sql.SQL('UPDATE {} SET {}=%s WHERE id=%s').format(sql.Identifier(table),sql.Identifier(col))
            self.rejected(stmt,(val,IDS[key]),'23514')
        self.rejected('DELETE FROM ingestion_receipt WHERE id=%s',(receipt,),'23514')
        self.rejected('UPDATE sensor_measurement SET value_numeric=2 WHERE ingestion_receipt_id=%s',(receipt,),'23514')
        self.conn.execute("UPDATE sensor SET name='New display label' WHERE id=%s",(IDS['sensor_NUMERIC'],))

    def test_18_bounded_query_and_plan(self):
        admit(self.conn,[point(at='2024-05-01T12:00:00Z'),point(at='2024-05-02T12:00:00Z')])
        query = '''SELECT observed_at,value_numeric FROM sensor_measurement
                   WHERE installation_id=%s AND data_source_id=%s AND sensor_id=%s
                   AND observed_at >= %s AND observed_at < %s ORDER BY observed_at LIMIT 100'''
        args = (IDS['site'],IDS['source1'],IDS['sensor_NUMERIC'],'2024-05-01T00:00:00Z','2024-05-02T00:00:00Z')
        self.assertEqual(len(self.conn.execute(query,args).fetchall()),1)
        plan = self.conn.execute('EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) '+query,args).fetchone()[0]
        EVIDENCE['bounded_query_plan'] = plan
        self.assertIn('Index',json.dumps(plan))
        self.assertEqual(len(self.conn.execute(query,(IDS['other_site'],*args[1:])).fetchall()),0)

    def test_19_source_versions_not_merged(self):
        admit(self.conn,[point(value=1)])
        admit(self.conn,[point(value=2)],source=IDS['source2'])
        for version,expected in [(1,1),(2,2)]:
            value = self.conn.execute('''SELECT m.value_numeric FROM sensor_measurement m JOIN data_source s ON s.id=m.data_source_id
              WHERE m.sensor_id=%s AND s.configuration_version=%s AND m.observed_at='2024-01-01T12:00:00Z' ''',
              (IDS['sensor_NUMERIC'],version)).fetchone()[0]
            self.assertEqual(value,expected)

    def test_21_concurrent_point_replay(self):
        barrier = threading.Barrier(2)
        def worker(_):
            with connect(DB) as conn:
                barrier.wait(timeout=10)
                return admit(conn,[point(at='2024-06-01T12:00:00Z')])
        with ThreadPoolExecutor(max_workers=2) as pool: rows = list(pool.map(worker,range(2)))
        self.assertEqual([r[1] for r in rows],['ACCEPTED','ACCEPTED'])
        self.assertEqual(sorted(r[2:] for r in rows),[(0,1),(1,0)])

    def test_22_admission_limits_and_invalid_types(self):
        self.rejected('SELECT * FROM admit_message(%s,%s,%s)',(IDS['source1'],'large',b'x'*1048577),'22001')
        for content in [b'{}',payload([]),payload([point()]*1001),b'\xff',b'[]']:
            self.assertEqual(admit(self.conn,content=content)[1],'REJECTED')
        row=admit(self.conn,[point(value='broken'),point('false','BOOLEAN')])
        self.assertEqual(row[1],'ACCEPTED')
        self.assertEqual(self.conn.execute("SELECT count(*) FROM sensor_measurement WHERE ingestion_receipt_id=%s AND quality_status='INVALID' AND value_numeric IS NULL AND value_boolean IS NULL",(row[0],)).fetchone()[0],2)

    def test_23_provenance_timezone_digest_and_conversion(self):
        self.rejected("INSERT INTO installation(domain_id,code,name,time_zone,profile_code,profile_version) VALUES(%s,'bad','bad','Unknown/Zone','TEST',1)",(IDS['solar'],),'23514')
        self.rejected("INSERT INTO data_source(installation_id,code,configuration_version,source_kind,generation_method,timestamp_time_zone) VALUES(%s,'bad',1,'PUBLIC_DATASET','DATASET_REPLAY','UTC')",(IDS['site'],),'23514')
        self.rejected("INSERT INTO ingestion_receipt(installation_id,data_source_id,message_id,payload_sha256,payload_content,outcome) VALUES(%s,%s,'bad',%s,%s,'ACCEPTED')",(IDS['site'],IDS['source1'],'0'*64,b'{}'),'23514')
        self.rejected("INSERT INTO source_channel(installation_id,data_source_id,sensor_id,external_signal,source_unit,normalization_rule) VALUES(%s,%s,%s,'bad','W','W_TO_KW_UNVALIDATED')",(IDS['site'],IDS['source1'],IDS['sensor_NUMERIC']),'23514')

    def test_24_failed_migration_rolls_back(self):
        with tempfile.TemporaryDirectory(prefix='siip_failed_migration_') as temp:
            directory=Path(temp)
            for file in MIGRATIONS.glob('*.sql'): shutil.copy2(file,directory/file.name)
            next_version=max(int(f.name.split('__')[0][1:]) for f in MIGRATIONS.glob('*.sql'))+1
            (directory/f'V{next_version:03d}__deliberately_failing.sql').write_text('CREATE TABLE siip.must_not_exist(id int); SELECT 1/0;')
            with self.assertRaises(psycopg.errors.DivisionByZero): migrate(DB,directory)
        self.assertIsNone(self.conn.execute("SELECT to_regclass('siip.must_not_exist')").fetchone()[0])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM siip_meta.schema_migration').fetchone()[0],len(list(MIGRATIONS.glob('V[0-9]*__*.sql'))))

    def test_26_live_schema_matches_documented_columns(self):
        expected={}
        for filename in ['DICTIONNAIRE_P0.md','DICTIONNAIRE_EXTENSIONS_V009.md']:
            document=(ROOT.parents[1]/'docs/data'/filename).read_text(encoding='utf-8-sig')
            sections=re.split(r'^## ([a-z_]+)\s*$',document,flags=re.M)
            for name,body in zip(sections[1::2],sections[2::2]):
                expected.setdefault(name,set()).update(re.findall(r'^\| ([a-z_][a-z0-9_]*) \|',body,re.M))
        actual={}
        for table,column in self.conn.execute("SELECT table_name,column_name FROM information_schema.columns WHERE table_schema='siip'"):
            actual.setdefault(table,set()).add(column)
        self.assertEqual(actual,expected)
        self.assertEqual(len(actual),22)
        EVIDENCE['schema_counts']={'tables':len(actual),'columns':sum(map(len,actual.values())),
                                 'foreign_keys':self.conn.execute("SELECT count(*) FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid WHERE t.relnamespace='siip'::regnamespace AND c.contype='f'").fetchone()[0]}

    def test_27_conflict_retry_preserves_status(self):
        admit(self.conn,[point(value=1)])
        message=str(uuid4())
        first=admit(self.conn,[point(value=2)],message=message)
        second=admit(self.conn,[point(value=2)],message=message)
        self.assertEqual(first[1: ],('CONFLICT',0,0))
        self.assertEqual(second,first)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM receipt_measurement WHERE ingestion_receipt_id=%s',(first[0],)).fetchone()[0],0)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM audit_event WHERE action_code='INGESTION_REJECTED' AND target_reference->>'id'=%s",(str(first[0]),)).fetchone()[0],1)

    def test_28_each_receipt_has_its_point_links(self):
        first=admit(self.conn,[point(value=0),point(False,'BOOLEAN')])
        second=admit(self.conn,[point(value=0),point(value=1,at='2024-01-01T12:15:00Z')])
        self.assertEqual(first[1:],('ACCEPTED',2,0))
        self.assertEqual(second[1:],('ACCEPTED',1,1))
        counts=self.conn.execute('SELECT ingestion_receipt_id,count(*) FROM receipt_measurement WHERE ingestion_receipt_id IN (%s,%s) GROUP BY ingestion_receipt_id',(first[0],second[0])).fetchall()
        self.assertEqual(dict(counts),{first[0]:2,second[0]:2})
        self.assertEqual(self.conn.execute('SELECT count(*) FROM sensor_measurement WHERE source_channel_id=%s AND observed_at=%s',(IDS['channel1_NUMERIC'],'2024-01-01T12:00:00Z')).fetchone()[0],1)
        self.rejected('DELETE FROM receipt_measurement WHERE ingestion_receipt_id=%s',(second[0],),'23514')
        self.rejected('''INSERT INTO receipt_measurement(ingestion_receipt_id,data_source_id,installation_id,source_channel_id,sensor_id,observed_at)
          VALUES(%s,%s,%s,%s,%s,%s)''',(second[0],IDS['source2'],IDS['site'],IDS['channel2_NUMERIC'],IDS['sensor_NUMERIC'],'2024-01-01T12:00:00Z'),'23503')
        self.rejected('''INSERT INTO receipt_measurement(ingestion_receipt_id,data_source_id,installation_id,source_channel_id,sensor_id,observed_at)
          VALUES(%s,%s,%s,%s,%s,%s)''',(second[0],IDS['source1'],IDS['site'],IDS['channel1_NUMERIC'],IDS['sensor_NUMERIC'],'2000-01-01T12:00:00Z'),'23503')

    def test_29_batch_failure_rolls_back_links(self):
        original=admit(self.conn,[point(value=1)])
        failed=admit(self.conn,[point(value=1),point(kind='UNKNOWN')])
        self.assertEqual(failed[1],'REJECTED')
        self.assertEqual(self.conn.execute('SELECT count(*) FROM receipt_measurement WHERE ingestion_receipt_id=%s',(failed[0],)).fetchone()[0],0)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM receipt_measurement WHERE ingestion_receipt_id=%s',(original[0],)).fetchone()[0],1)

    def test_30_upgrade_existing_v1_preserves_proven_history(self):
        legacy=DB+'_v1'
        create_test_database(legacy)
        saved=IDS.copy()
        try:
            with tempfile.TemporaryDirectory(prefix='siip_v1_') as temp:
                directory=Path(temp)
                for file in sorted(MIGRATIONS.glob('*.sql'))[:4]: shutil.copy2(file,directory/file.name)
                self.assertEqual(len(migrate(legacy,directory)),4)
            with connect(legacy) as old:
                setup_fixture(old)
                first=admit(old,[point(value=1)],message='legacy-first')
                replay=admit(old,[point(value=1)],message='legacy-replay')
                self.assertEqual(replay[1:],('ACCEPTED',0,1))
            self.assertEqual(migrate(legacy),[file.name for file in sorted(MIGRATIONS.glob('*.sql'))[4:]])
            with connect(legacy) as upgraded:
                rows=upgraded.execute('SELECT ingestion_receipt_id FROM receipt_measurement').fetchall()
                self.assertEqual(rows,[(first[0],)])
                self.assertEqual(upgraded.execute('SELECT count(*) FROM ingestion_receipt WHERE id=%s',(replay[0],)).fetchone()[0],1)
                new=admit(upgraded,[point(value=1)],message='after-upgrade')
                self.assertEqual(new[1:],('ACCEPTED',0,1))
                self.assertEqual(upgraded.execute('SELECT count(*) FROM receipt_measurement WHERE ingestion_receipt_id=%s',(new[0],)).fetchone()[0],1)
            EVIDENCE['upgrade_database']=legacy
        finally:
            IDS.clear()
            IDS.update(saved)

    def test_31_credential_version_and_hash_format(self):
        first='{bcrypt}$2a$12$' + '.'*53
        second='{bcrypt}$2a$12$' + '/'*53
        self.rejected('INSERT INTO user_credential(user_id,password_hash) VALUES(%s,%s)',(IDS['user'],'plain-text'),'23514')
        self.conn.execute('INSERT INTO user_credential(user_id,password_hash) VALUES(%s,%s)',(IDS['user'],first))
        self.rejected('UPDATE user_credential SET password_hash=%s WHERE user_id=%s',(second,IDS['user']),'23514')
        self.rejected('UPDATE user_credential SET password_version=password_version+1 WHERE user_id=%s',(IDS['user'],),'23514')
        self.rejected('UPDATE user_credential SET credential_id=%s,password_hash=%s,password_version=password_version+1 WHERE user_id=%s',(uuid4(),second,IDS['user']),'23514')
        self.conn.execute('UPDATE user_credential SET password_hash=%s,password_version=password_version+1 WHERE user_id=%s',(second,IDS['user']))
        self.assertEqual(self.conn.execute('SELECT password_version FROM user_credential WHERE user_id=%s',(IDS['user'],)).fetchone()[0],2)


def snapshot(conn):
    result={}
    tables=conn.execute("SELECT tablename FROM pg_tables WHERE schemaname IN ('siip','siip_meta') ORDER BY schemaname,tablename").fetchall()
    for (table,) in tables:
        schema='siip_meta' if table=='schema_migration' else 'siip'
        rows=conn.execute(sql.SQL('SELECT to_jsonb(t)::text FROM {} t ORDER BY to_jsonb(t)::text').format(sql.Identifier(schema,table))).fetchall()
        data='\n'.join(r[0] for r in rows).encode()
        result[schema+'.'+table]={'rows':len(rows),'sha256':hashlib.sha256(data).hexdigest()}
    return result


def replay_real_sample():
    project=ROOT.parents[1]
    prepared=project/'ai-service/anomaly/data/prepared/pvdaq2107_2024_15min.csv'
    manifest_file=project/'ai-service/anomaly/data/manifests/pvdaq2107_2024.json'
    manifest=json.loads(manifest_file.read_text(encoding='utf-8-sig'))
    with prepared.open(encoding='utf-8-sig',newline='') as handle:
        rows=list(islice(csv.DictReader(handle),96))
    if len(rows)!=96: raise AssertionError('Real PVDAQ sample unavailable')
    file_hash=hashlib.sha256(prepared.read_bytes()).hexdigest()
    with connect(DB) as conn:
        with conn.transaction():
            site=insert(conn,'installation',domain_id=IDS['solar'],code='pvdaq-2107-storage-test',
                        name='PVDAQ 2107 — essai de stockage',time_zone='America/Los_Angeles',
                        profile_code='PVDAQ_SITE_METER',profile_version=1)
            source=insert(conn,'data_source',installation_id=site,code='pvdaq-2107-prepared',configuration_version=1,
                   source_kind='PUBLIC_DATASET',generation_method='DATASET_REPLAY',timestamp_time_zone='UTC',
                   source_reference=manifest['source']['doi'],dataset_version=manifest['dataset_id'],license=manifest['source']['license'],
                   metadata=Jsonb({'prepared_sha256':file_hash,'manifest_sha256':hashlib.sha256(manifest_file.read_bytes()).hexdigest(),
                                   'purpose':'storage validation only; first 96 intervals; not live telemetry'}))
            equipment={}
            for code in ['SITE_AC_METER','DATASET_METEO_GROUP']:
                kind=insert(conn,'equipment_type',domain_id=IDS['solar'],code=code,name=code)
                equipment[code]=insert(conn,'equipment',installation_id=site,domain_id=IDS['solar'],equipment_type_id=kind,
                                       code=code,name=code,parameters=Jsonb({'scope':'logical dataset grouping, no invented hardware identifier'}))
            signals=[('ac_power_kw','kW','POWER','SOURCE_REPORTED','SITE_AC_METER'),
                     ('poa_irradiance_w_m2','W/m2','IRRADIANCE','MEAN','DATASET_METEO_GROUP'),
                     ('ambient_temperature_c','degC','TEMPERATURE','MEAN','DATASET_METEO_GROUP')]
            for code,unit,dimension,aggregation,group in signals:
                definition=insert(conn,'measurement_definition',domain_id=IDS['solar'],code=code,version=1,name=code,
                                   value_kind='NUMERIC',dimension=dimension,canonical_unit=unit,aggregation=aggregation)
                sensor=insert(conn,'sensor',installation_id=site,domain_id=IDS['solar'],equipment_id=equipment[group],
                              measurement_definition_id=definition,value_kind='NUMERIC',code=code,name=code,expected_interval_seconds=900)
                insert(conn,'source_channel',installation_id=site,data_source_id=source,sensor_id=sensor,external_signal=code,source_unit=unit)
            expected=[]
            for index,row in enumerate(rows):
                at=datetime.fromisoformat(row['interval_start_utc'])
                points=[]
                for code,unit,*_ in signals:
                    value=float(row[code]) if row[code] else None
                    points.append({'external_signal':code,'observed_at':at.isoformat(),
                                   'interval_end':(at+timedelta(minutes=15)).isoformat(),'value':value,'source_unit':unit})
                    expected.append((at,code,value,'MISSING' if value is None else 'VALID',unit))
                result=admit(conn,points,source=source,message='prepared-row-'+str(index))
                if result[1:]!=('ACCEPTED',3,0): raise AssertionError('PVDAQ admission failed: '+str(result))
            query='''SELECT m.observed_at,c.external_signal,m.value_numeric,m.quality_status,m.source_unit
                     FROM sensor_measurement m JOIN source_channel c ON c.id=m.source_channel_id
                     WHERE m.data_source_id=%s ORDER BY m.observed_at,c.external_signal'''
            actual=conn.execute(query,(source,)).fetchall()
            if actual!=sorted(expected): raise AssertionError('Stored PVDAQ points differ from prepared file')
            quality=dict(conn.execute('SELECT quality_status,count(*) FROM sensor_measurement WHERE data_source_id=%s GROUP BY quality_status',(source,)).fetchall())
    EVIDENCE['pvdaq_storage_replay']={'status':'PASSED','source_kind':'PUBLIC_DATASET','generation_method':'DATASET_REPLAY',
        'prepared_file':str(prepared.relative_to(project)).replace('\\','/'),'prepared_sha256':file_hash,
        'intervals':len(rows),'points':len(expected),'quality_counts':quality,
        'start_utc':rows[0]['interval_start_utc'],'last_interval_start_utc':rows[-1]['interval_start_utc'],
        'values_compared_exactly':len(expected),'scope':'Storage test, not a scientific/model validation'}


def backup_restore():
    local=ROOT/'.local'
    local.mkdir(exist_ok=True)
    dump=local/(DB+'.dump')
    # Populate every category that would otherwise disappear with test rollbacks.
    with connect(DB) as conn:
        with conn.transaction():
            admit(conn,[point(value=1,at='2024-08-01T12:00:00Z')],message='backup-original')
            admit(conn,[point(value=1,at='2024-08-01T12:00:00Z')],message='backup-replay')
            admit(conn,[point(value=2,at='2024-08-01T12:00:00Z')],message='backup-original')
            admit(conn,[point(value=3,at='2024-08-01T12:00:00Z')],message='backup-conflict')
            admit(conn,[point(value='bad',at='2024-08-01T12:15:00Z'),point(value=None,at='2024-08-01T12:30:00Z')])
            conn.execute('INSERT INTO user_role(user_id,role_id) VALUES(%s,%s)',(IDS['user'],IDS['platform_role']))
            conn.execute('INSERT INTO user_credential(user_id,password_hash) VALUES(%s,%s)',(IDS['user'],'{bcrypt}$2a$12$'+'.'*53))
            conn.execute('INSERT INTO installation_access(user_id,installation_id,role_id) VALUES(%s,%s,%s)',
                         (IDS['user'],IDS['site'],IDS['local_role']))
            insert(conn,'sensor_quality_event',installation_id=IDS['site'],sensor_id=IDS['sensor_NUMERIC'],
                   data_source_id=IDS['source1'],code='TEST_TYPE_MISMATCH',started_at='2024-08-01T12:15:00Z',
                   rule_version='SQL_TEST_V1',evidence=Jsonb({'purpose':'DEMO software fixture, not real anomaly'}))
    metadata=backup_database(DB,dump)
    restore_database(RESTORED,dump)
    with connect(DB) as source,connect(RESTORED) as target:
        before,after=snapshot(source),snapshot(target)
        if before!=after: raise AssertionError('Restored rows differ from source')
        if target.execute("SELECT count(*) FROM timescaledb_information.hypertables WHERE hypertable_schema='siip'").fetchone()[0]!=1:
            raise AssertionError('Restored hypertable missing')
        # Restored triggers/routines must work, beyond row counts.
        row=admit(target,[point(at='2024-07-01T12:00:00Z')])
        if row[1:]!=('ACCEPTED',1,0): raise AssertionError('Restored admission failed')
        if target.execute('SELECT count(*) FROM receipt_measurement WHERE ingestion_receipt_id=%s',(row[0],)).fetchone()[0]!=1:
            raise AssertionError('Restored admission did not associate receipt and point')
        try:
            target.execute('''INSERT INTO receipt_measurement(ingestion_receipt_id,data_source_id,installation_id,source_channel_id,sensor_id,observed_at)
                           VALUES(%s,%s,%s,%s,%s,%s)''',
                           (row[0],IDS['source1'],IDS['site'],IDS['channel1_NUMERIC'],IDS['sensor_NUMERIC'],'2000-01-01T00:00:00Z'))
        except psycopg.errors.ForeignKeyViolation:
            pass
        else:
            raise AssertionError('Restored point-existence guard missing')
        bad=admit(target,[point('INVENTED','ENUM',at='2024-07-01T12:00:00Z')])
        if bad[1]!='REJECTED': raise AssertionError('Restored enum guard missing')
        try:
            target.execute('DELETE FROM ingestion_receipt WHERE id=%s',(row[0],))
        except psycopg.errors.CheckViolation:
            pass
        else:
            raise AssertionError('Restored history protection missing')
    EVIDENCE['backup_restore']={'status':'PASSED','dump_bytes':metadata['bytes'],
                              'dump_sha256':metadata['sha256'],'tables':before,
                              'restored_admission':'PASSED','restored_point_link_guard':'PASSED'}


class RecordingResult(unittest.TextTestResult):
    def startTest(self,test):
        super().startTest(test)
        self.started=time.perf_counter()
    def addSuccess(self,test):
        super().addSuccess(test)
        EVIDENCE['tests'].append({'name':test.id().split('.')[-1],'status':'PASSED','seconds':round(time.perf_counter()-self.started,3)})
    def addFailure(self,test,err):
        super().addFailure(test,err)
        EVIDENCE['tests'].append({'name':test.id().split('.')[-1],'status':'FAILED','error':str(err[1])})
    def addError(self,test,err):
        super().addError(test,err)
        EVIDENCE['tests'].append({'name':test.id().split('.')[-1],'status':'ERROR','error':str(err[1])})


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,default=ROOT.parents[1]/'docs/data/VALIDATION_SQL.json',help='Chemin de preuve ; utiliser un nouveau fichier pour conserver les recettes précédentes.')
    report=parser.parse_args().report
    EVIDENCE['checked_at_utc']=datetime.now(timezone.utc).isoformat()
    try:
        create_test_database(DB)
        EVIDENCE['applied_migrations']=migrate(DB)
        with connect(DB) as conn:
            EVIDENCE['postgresql']=conn.execute('SELECT version()').fetchone()[0]
            EVIDENCE['timescaledb']=conn.execute("SELECT extversion FROM pg_extension WHERE extname='timescaledb'").fetchone()[0]
            setup_fixture(conn)
        result=unittest.TextTestRunner(verbosity=2,resultclass=RecordingResult).run(unittest.defaultTestLoader.loadTestsFromTestCase(DatabaseTests))
        if result.wasSuccessful():
            replay_real_sample()
            EVIDENCE['tests'].append({'name':'test_25_real_pvdaq_sample_exact_values_and_provenance','status':'PASSED'})
            backup_restore()
            EVIDENCE['tests'].append({'name':'test_20_backup_restore_all_rows_and_hypertable','status':'PASSED'})
        EVIDENCE['status']='PASSED' if result.wasSuccessful() else 'FAILED'
    except Exception as error:
        EVIDENCE['status']='FAILED'
        EVIDENCE['fatal_error']=str(error)
        raise
    finally:
        report.parent.mkdir(parents=True,exist_ok=True)
        report.write_text(json.dumps(EVIDENCE,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8')
        print('Rapport :',report)
    raise SystemExit(0 if EVIDENCE['status']=='PASSED' else 1)
