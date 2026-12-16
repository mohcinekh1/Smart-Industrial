"""Local logical backups and restoration to a NEW test database only."""
import argparse
import json
from pathlib import Path
from db import backup_database, restore_database

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('action', choices=['backup', 'restore'])
parser.add_argument('--database', required=True)
parser.add_argument('--file', type=Path, required=True)
args = parser.parse_args()
if args.action == 'backup':
    print(json.dumps(backup_database(args.database, args.file)))
else:
    restore_database(args.database, args.file)
    print('Restauration terminée dans', args.database)
