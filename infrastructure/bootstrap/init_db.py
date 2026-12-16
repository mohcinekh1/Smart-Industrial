"""Install the versioned schema and public/demo fixtures into a new Docker volume."""
import gzip
import hashlib
import json
import os
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path('/app')
FIXTURES = ROOT / 'bootstrap/fixtures'
ACCOUNTS = ('admin-qa@example.invalid', 'workflow-manager-qa@example.invalid',
            'workflow-tech-qa@example.invalid', 'operator@example.invalid')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    manifest_raw = (FIXTURES / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_raw)
    if manifest.get('contains_credentials') is not False or manifest.get('schema_version') != 1:
        raise ValueError('Invalid public fixture manifest')
    with psycopg.connect(host=os.environ['PGHOST'], port=int(os.environ.get('PGPORT', '5432')),
                         dbname=os.environ['PGDATABASE'], user=os.environ['PGUSER'],
                         password=os.environ['PGPASSWORD'], autocommit=True) as conn:
        conn.execute('SELECT pg_advisory_lock(20261216, 88)')
        try:
            conn.execute('CREATE SCHEMA IF NOT EXISTS siip_meta')
            conn.execute('CREATE TABLE IF NOT EXISTS siip_meta.delivery_bootstrap (id integer PRIMARY KEY CHECK(id=1), seed_sha256 text NOT NULL, installed_at timestamptz NOT NULL DEFAULT now())')
            existing = conn.execute('SELECT seed_sha256 FROM siip_meta.delivery_bootstrap WHERE id=1').fetchone()
            if existing:
                if existing[0] != digest(manifest_raw):
                    raise ValueError('Existing volume uses another seed; no data or password was overwritten')
                print('Existing SIIP data preserved; bootstrap already complete.', flush=True)
                return
            if conn.execute("SELECT to_regclass('siip.app_user')").fetchone()[0] is not None:
                raise ValueError('Refusing to initialize an existing, unrecognized application database')
            with conn.transaction():
                conn.execute('CREATE TABLE IF NOT EXISTS siip_meta.schema_migration(version integer PRIMARY KEY, filename text NOT NULL UNIQUE, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())')
                for file in sorted((ROOT / 'migrations').glob('V[0-9]*__*.sql')):
                    raw = file.read_bytes()
                    conn.execute(raw.decode('utf-8-sig'))
                    conn.execute('INSERT INTO siip_meta.schema_migration(version,filename,sha256) VALUES(%s,%s,%s)',
                                 (int(file.name.split('__')[0][1:]), file.name, digest(raw)))
                conn.execute('SET LOCAL search_path=siip,public')
                for entry in manifest['tables']:
                    raw = (FIXTURES / entry['file']).read_bytes()
                    if Path(entry['file']).name != entry['file'] or digest(raw) != entry['sha256']:
                        raise ValueError('Fixture hash mismatch')
                    data = gzip.decompress(raw)
                    if digest(data) != entry['csv_sha256']:
                        raise ValueError('CSV hash mismatch')
                    query = sql.SQL('COPY siip.{} ({}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)').format(
                        sql.Identifier(entry['table']), sql.SQL(',').join(map(sql.Identifier, entry['columns'])))
                    with conn.cursor().copy(query) as stream:
                        stream.write(data)
                    actual = conn.execute(sql.SQL('SELECT count(*) FROM siip.{}').format(sql.Identifier(entry['table']))).fetchone()[0]
                    if actual != entry['rows']:
                        raise ValueError('Fixture count mismatch')
                password = os.environ['SIIP_DEMO_PASSWORD']
                if len(password) < 12 or len(password.encode()) > 72:
                    raise ValueError('Demo password must contain at least 12 characters and at most 72 UTF-8 bytes')
                for email in ACCOUNTS:
                    conn.execute("INSERT INTO siip.user_credential(user_id,password_hash) SELECT id,'{bcrypt}'||crypt(%s,gen_salt('bf',12)) FROM siip.app_user WHERE normalized_email=%s", (password, email))
                conn.execute('INSERT INTO siip_meta.delivery_bootstrap(id,seed_sha256) VALUES(1,%s)', (digest(manifest_raw),))
            print('SIIP initialized: public historical measurements and four demonstration accounts.', flush=True)
        finally:
            conn.execute('SELECT pg_advisory_unlock(20261216, 88)')


if __name__ == '__main__':
    main()
