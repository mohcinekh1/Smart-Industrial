"""Phase 02 only: local configuration, SQL migrations and Docker client commands."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re
import subprocess

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parent
MIGRATIONS = ROOT / 'migrations'


def config():
    values = {}
    for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines():
        if line.strip() and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip()
    if not values.get('SIIP_DB_PASSWORD') or values['SIIP_DB_PASSWORD'] == 'remplacer_par_un_secret_local':
        raise RuntimeError('Configurer le secret local dans infrastructure/database/.env')
    return values


def connect(database='siip', *, autocommit=True):
    cfg = config()
    return psycopg.connect(host='127.0.0.1', port=int(cfg.get('SIIP_DB_PORT', '5432')),
                          user='siip_owner', password=cfg['SIIP_DB_PASSWORD'], dbname=database,
                          connect_timeout=10, autocommit=autocommit,
                          options='-c timezone=UTC -c search_path=siip,public -c statement_timeout=30000')


def docker(*args, input_bytes=None):
    result = subprocess.run(['docker', 'compose', '--project-directory', str(ROOT),
                             '-f', str(ROOT / 'compose.yaml'), *args],
                            input=input_bytes, capture_output=True, check=True)
    return result.stdout


def migrate(database='siip', directory=MIGRATIONS):
    """Checksummed, forward-only SQL. Session lock serializes concurrent runners.

    Each DDL file and its history row commit together; a changed applied file fails.
    Migration ownership will be transferred explicitly when Spring is introduced.
    """
    applied = []
    with connect(database) as conn:
        conn.execute('SELECT pg_advisory_lock(20261203, 2)')
        try:
            with conn.transaction():
                conn.execute('CREATE SCHEMA IF NOT EXISTS siip_meta')
                conn.execute('''CREATE TABLE IF NOT EXISTS siip_meta.schema_migration (
                    version integer PRIMARY KEY, filename text NOT NULL UNIQUE,
                    sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())''')
            files = sorted(directory.glob('V[0-9]*__*.sql'))
            versions = [int(f.name.split('__')[0][1:]) for f in files]
            if not files or len(versions) != len(set(versions)) or versions != sorted(versions):
                raise RuntimeError('Migration filenames must have unique ordered versions')
            history = dict((v, (name, digest)) for v, name, digest in conn.execute(
                'SELECT version, filename, sha256 FROM siip_meta.schema_migration').fetchall())
            if set(history) - set(versions):
                raise RuntimeError('Applied migration missing from local files')
            for version, file in zip(versions, files):
                content = file.read_bytes()
                digest = hashlib.sha256(content).hexdigest()
                if version in history:
                    if history[version] != (file.name, digest):
                        raise RuntimeError(f'Checksum mismatch: {file.name}; add a new migration')
                    continue
                if history and version < max(history):
                    raise RuntimeError('Out-of-order migration forbidden')
                with conn.transaction():
                    conn.execute(content.decode('utf-8'))
                    conn.execute('INSERT INTO siip_meta.schema_migration(version, filename, sha256) VALUES (%s,%s,%s)',
                                 (version, file.name, digest))
                applied.append(file.name)
        finally:
            conn.execute('SELECT pg_advisory_unlock(20261203, 2)')
    return applied


def create_test_database(name):
    if not re.fullmatch(r'siip_test_[a-z0-9_]{1,45}', name):
        raise ValueError('Test databases must start with siip_test_')
    with connect('postgres') as conn:
        # No DROP: a pre-existing database is never silently replaced.
        conn.execute(sql.SQL('CREATE DATABASE {} TEMPLATE template0').format(sql.Identifier(name)))


def backup_database(database, output):
    if database != 'siip' and not re.fullmatch(r'siip_test_[a-z0-9_]{1,45}', database):
        raise ValueError('Only the local SIIP database or test databases are supported')
    if output.exists():
        raise FileExistsError('Refusing to overwrite an existing backup')
    data = docker('exec', '-T', 'database', 'pg_dump', '-U', 'siip_owner', '-d', database, '-Fc')
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as handle:
        handle.write(data)
    return {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def restore_database(database, backup):
    # A new, explicitly named test target only. No DROP or overwrite.
    create_test_database(database)
    with connect(database) as conn:
        conn.execute('CREATE EXTENSION IF NOT EXISTS timescaledb')
        conn.execute('SELECT timescaledb_pre_restore()')
    try:
        docker('exec', '-T', 'database', 'pg_restore', '-U', 'siip_owner', '-d', database,
               '--exit-on-error', input_bytes=backup.read_bytes())
    finally:
        with connect(database) as conn:
            conn.execute('SELECT timescaledb_post_restore()')


if __name__ == '__main__':
    print('Migrations appliquées :', migrate())
