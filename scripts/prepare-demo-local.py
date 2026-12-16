"""Prepare an isolated, reusable desktop demonstration from the preserved QA copy.

No training, generated telemetry, database replacement or usual-account mutation.
Passwords are generated only for the four fictional accounts in the NEW copy.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'infrastructure/database'))
from db import connect, backup_database, restore_database

SOURCE = 'siip_test_pvdaq_report20261214'
USUAL = 'siip_test_pvdaq_2bcb0ba943ac'
LOCAL = ROOT / 'infrastructure/database/.local/demonstration'
CURRENT = LOCAL / 'current.json'
ACCOUNTS = {
    'admin-qa@example.invalid': ('Administrateur DEMO', 'PLATFORM_ADMIN'),
    'workflow-manager-qa@example.invalid': ('Responsable maintenance DEMO', 'MAINTENANCE_MANAGER'),
    'workflow-tech-qa@example.invalid': ('Technicien DEMO', 'OPERATOR'),
    'operator@example.invalid': ('Opérateur consultation DEMO', 'OPERATOR'),
}
TABLES = ('sensor_measurement', 'app_user', 'user_credential', 'user_role',
          'installation_access', 'diagnostic_analysis', 'diagnostic_alert', 'maintenance_intervention')


def snapshot(database, tables=TABLES):
    result = {}
    with connect(database, autocommit=False) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        for table in tables:  # table names are hardcoded, never CLI input
            rows = conn.execute(f'SELECT to_jsonb(t)::text FROM {table} t ORDER BY to_jsonb(t)::text').fetchall()
            digest = hashlib.sha256('\n'.join(row[0] for row in rows).encode()).hexdigest()
            result[table] = {'count': len(rows), 'sha256': digest}
    return result


def check_workspace(workspace):
    database = workspace['database']
    if not re.fullmatch(r'siip_test_pvdaq_demo[0-9]{8}[a-f0-9]{4}', database):
        raise ValueError('Base de démonstration non reconnue ; aucune action effectuée.')
    credentials_file = LOCAL / database / 'accounts.json'
    credentials = json.loads(credentials_file.read_text(encoding='utf-8'))
    if {item['email'] for item in credentials} != set(ACCOUNTS):
        raise ValueError('Références des comptes fictifs incomplètes.')
    with connect(database, autocommit=False) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        if conn.execute('SELECT count(*) FROM siip_meta.schema_migration').fetchone()[0] != 9:
            raise ValueError('Le schéma de démonstration doit comporter les neuf migrations vérifiées.')
        emails = {row[0] for row in conn.execute('SELECT normalized_email FROM app_user').fetchall()}
        # Additional accounts created later through Administration are allowed.
        if not set(ACCOUNTS).issubset(emails):
            raise ValueError('Comptes de démonstration absents ; pas de recréation silencieuse.')
    return {**workspace, 'credentials_file': str(credentials_file),
            'instructions_file': str(credentials_file.with_name('ACCES_DEMO.md'))}


def prepare(new=False):
    LOCAL.mkdir(parents=True, exist_ok=True)
    if CURRENT.exists() and not new:
        return {**check_workspace(json.loads(CURRENT.read_text(encoding='utf-8'))), 'reused': True}
    before_source = snapshot(SOURCE)
    protected = ('sensor_measurement', 'app_user', 'user_credential', 'user_role', 'installation_access')
    before_usual = snapshot(USUAL, protected)
    with connect(SOURCE, autocommit=False) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        if {row[0] for row in conn.execute('SELECT normalized_email FROM app_user').fetchall()} != set(ACCOUNTS):
            raise ValueError('La source doit contenir exclusivement les quatre comptes fictifs attendus.')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d')
    database = f'siip_test_pvdaq_demo{stamp}{secrets.token_hex(2)}'
    folder = LOCAL / database
    folder.mkdir(exist_ok=False)
    backup = folder / 'source-qa.dump'
    backup_info = backup_database(SOURCE, backup)
    restore_database(database, backup)  # existing target is always refused
    credentials = []
    for email, (name, role) in ACCOUNTS.items():
        credentials.append({'email': email, 'display_name': name, 'role': role,
                            'password': secrets.token_urlsafe(24)})
    # Save private access instructions before changing the new copy's credentials.
    credentials_file = folder / 'accounts.json'
    with credentials_file.open('x', encoding='utf-8') as stream:
        json.dump(credentials, stream, ensure_ascii=False, indent=2)
    instructions = ['# Accès local à la démonstration', '',
                    'URL : http://127.0.0.1:5174/connexion', '',
                    'Comptes fictifs, réservés à cette copie. Ne pas utiliser ces mots de passe ailleurs.', '',
                    '| Rôle | Adresse e-mail | Mot de passe local |', '|---|---|---|']
    for item in credentials:
        instructions.append(f"| {item['display_name']} | {item['email']} | {item['password']} |")
    instructions += ['', 'Le responsable et le technicien accèdent à PVDAQ. L’administrateur gère les comptes.',
                     'La source conserve les exemples [RECETTE] : ils ne décrivent aucune intervention terrain.',
                     'Les mesures sont publiques et historiques ; les analyses IA restent expérimentales.',
                     'Le calcul physique de simulation reste indisponible à cette étape.']
    credentials_file.with_name('ACCES_DEMO.md').write_text('\n'.join(instructions) + '\n', encoding='utf-8')
    with connect(database, autocommit=False) as conn:
        for item in credentials:
            user_id = conn.execute('UPDATE app_user SET display_name=%s WHERE normalized_email=%s RETURNING id',
                                   (item['display_name'], item['email'])).fetchone()[0]
            updated = conn.execute("UPDATE user_credential SET password_hash='{bcrypt}'||crypt(%s,gen_salt('bf',12)), "
                                   'password_version=password_version+1 WHERE user_id=%s',
                                   (item['password'], user_id)).rowcount
            if updated != 1:
                raise ValueError('Référence de connexion fictive manquante dans la nouvelle copie.')
        conn.execute("INSERT INTO audit_event(actor_kind,action_code,target_type,target_reference,correlation_id,details) "
                     "VALUES('SYSTEM','DEMO_WORKSPACE_PREPARED','database',jsonb_build_object('database',%s::text),gen_random_uuid(), "
                     "jsonb_build_object('source',%s::text,'fictional_accounts',true))", (database, SOURCE))
    after_source = snapshot(SOURCE)
    after_usual = snapshot(USUAL, protected)
    if before_source != after_source or before_usual != after_usual:
        raise RuntimeError('Une source a changé pendant la copie ; consulter les preuves avant utilisation.')
    copied = snapshot(database)
    if copied['sensor_measurement'] != before_source['sensor_measurement']:
        raise RuntimeError('Les mesures de la copie diffèrent de la source.')
    workspace = {'database': database, 'source_database': SOURCE,
                 'created_at': datetime.now(timezone.utc).isoformat(), 'frontend_port': 5174, 'backend_port': 8082}
    proof = {**workspace, 'source_preserved': True, 'usual_protected_tables_preserved': True,
             'source_snapshot': before_source, 'usual_protected_snapshot': before_usual,
             'copy_snapshot': copied, 'backup': backup_info, 'fictional_credentials_prepared': len(credentials),
             'no_training': True, 'no_generated_telemetry': True}
    (folder / 'preparation-proof.json').write_text(json.dumps(proof, indent=2), encoding='utf-8')
    checked = check_workspace(workspace)
    temporary = CURRENT.with_suffix('.tmp')
    temporary.write_text(json.dumps(workspace, indent=2), encoding='utf-8')
    temporary.replace(CURRENT)
    return {**checked, 'reused': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--new', action='store_true', help='Create another copy; never erase an earlier workspace.')
    args = parser.parse_args()
    print(json.dumps(prepare(args.new), ensure_ascii=False))  # paths only; no passwords
