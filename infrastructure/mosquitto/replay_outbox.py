"""File locale durable pour rejouer un extrait PVDAQ vérifié vers le broker de recette."""
from __future__ import annotations
import argparse
from contextlib import closing
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import sqlite3
from check_replay import cfg, read_verified, envelope, publish
from import_pvdaq_sample import digest, DATA

OUTBOX=Path(__file__).resolve().parent / '.local/replay-outbox.sqlite'


def open_outbox():
    read_verified()
    conn=sqlite3.connect(OUTBOX,timeout=10,isolation_level=None)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('''CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)''')
    conn.execute('''CREATE TABLE IF NOT EXISTS pending_replay (
        message_id TEXT PRIMARY KEY, observed_at TEXT NOT NULL, payload BLOB NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('PENDING','SENT_TO_BROKER')),
        attempts INTEGER NOT NULL DEFAULT 0, broker_accepted_at TEXT)''')
    try:
        conn.execute('BEGIN IMMEDIATE')
        for key,value in [('source_id',cfg['source_id']),('dataset_sha256',digest(DATA)),('contract','replay-outbox-v1')]:
            conn.execute('INSERT OR IGNORE INTO metadata(key,value) VALUES(?,?)',(key,value))
            if conn.execute('SELECT value FROM metadata WHERE key=?',(key,)).fetchone()[0]!=value:
                raise RuntimeError('La file appartient à une autre source ou version de données')
        conn.commit()
    except Exception:
        conn.rollback(); conn.close(); raise
    return conn


def enqueue(start, count):
    at=datetime.fromisoformat(start.replace('Z','+00:00'))
    if at.tzinfo is None or count<1 or count>96:
        raise ValueError('Date avec fuseau et nombre de 1 à 96 requis')
    rows,_,_=read_verified()
    matches=[i for i,r in enumerate(rows) if datetime.fromisoformat(r['interval_start_utc'])==at]
    if len(matches)!=1 or matches[0]+count>len(rows):
        raise ValueError('Fenêtre absente ou incomplète dans l’extrait vérifié')
    selected=rows[matches[0]:matches[0]+count]
    if any(datetime.fromisoformat(b['interval_start_utc'])-datetime.fromisoformat(a['interval_start_utc']) != timedelta(minutes=15)
           for a,b in zip(selected,selected[1:])):
        raise ValueError('Les créneaux sélectionnés ne sont pas continus à 15 minutes')
    inserted=0
    with closing(open_outbox()) as conn:
        conn.execute('BEGIN IMMEDIATE')
        try:
            for row in selected:
                identity=(cfg['source_id']+'|'+row['interval_start_utc']).encode('utf-8')
                message_id='pvdaq2107-outbox-v1-'+hashlib.sha256(identity).hexdigest()
                payload=envelope(row,message_id)
                cur=conn.execute('INSERT OR IGNORE INTO pending_replay(message_id,observed_at,payload,state) VALUES(?,?,?,?)',
                                 (message_id,row['interval_start_utc'],payload,'PENDING'))
                saved=conn.execute('SELECT observed_at,payload FROM pending_replay WHERE message_id=?',(message_id,)).fetchone()
                if saved!=(row['interval_start_utc'],payload):
                    raise RuntimeError('Un identifiant de file existe avec un contenu différent')
                inserted+=cur.rowcount
            conn.commit()
        except Exception:
            conn.rollback(); raise
    return {'selected':len(selected),'newly_queued':inserted,'scope':'verified historical PVDAQ replay'}


def deliver(limit):
    if limit<1 or limit>96:
        raise ValueError('Limite de 1 à 96 requise')
    sent=0
    with closing(open_outbox()) as conn:
        for _ in range(limit):
            conn.execute('BEGIN IMMEDIATE')
            try:
                row=conn.execute("SELECT message_id,payload FROM pending_replay WHERE state='PENDING' ORDER BY observed_at,message_id LIMIT 1").fetchone()
                if row is None:
                    conn.commit(); break
                conn.execute('UPDATE pending_replay SET attempts=attempts+1 WHERE message_id=?',(row[0],))
                try:
                    publish(bytes(row[1]))
                except Exception as exc:
                    conn.commit()
                    raise RuntimeError('Publication non confirmée ; message conservé en attente') from exc
                conn.execute("UPDATE pending_replay SET state='SENT_TO_BROKER',broker_accepted_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE message_id=?",(row[0],))
                conn.commit(); sent+=1
            except Exception:
                if conn.in_transaction: conn.rollback()
                raise
    return {'sent_to_broker':sent,'meaning':'broker acknowledgement only; SQL commit must be checked separately'}


def status():
    with closing(open_outbox()) as conn:
        return {'states':dict(conn.execute('SELECT state,count(*) FROM pending_replay GROUP BY state').fetchall()),
                'scope':'local historical replay; sent means broker acknowledgement only'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    add=sub.add_parser('enqueue'); add.add_argument('--start',required=True); add.add_argument('--count',type=int,required=True)
    send=sub.add_parser('deliver'); send.add_argument('--limit',type=int,default=20)
    sub.add_parser('status')
    args=parser.parse_args()
    try:
        result=enqueue(args.start,args.count) if args.command=='enqueue' else deliver(args.limit) if args.command=='deliver' else status()
    except (ValueError,RuntimeError,sqlite3.Error) as exc:
        parser.exit(1,'Erreur de file : '+str(exc)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
