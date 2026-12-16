"""Check the installed project database and write non-secret execution evidence."""
from datetime import datetime, timezone
import hashlib
import json

from db import ROOT, connect, docker, migrate

applied=migrate()
with connect() as conn:
    report={
        'stage':'04', 'status':'VERIFIED', 'checked_at_utc':datetime.now(timezone.utc).isoformat(),
        'database':'siip','host':'127.0.0.1','newly_applied':applied,
        'postgresql':conn.execute('SELECT version()').fetchone()[0],
        'timescaledb':conn.execute("SELECT extversion FROM pg_extension WHERE extname='timescaledb'").fetchone()[0],
        'table_count':conn.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='siip' AND table_type='BASE TABLE'").fetchone()[0],
        'column_count':conn.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema='siip'").fetchone()[0],
        'foreign_key_count':conn.execute("SELECT count(*) FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid WHERE t.relnamespace='siip'::regnamespace AND c.contype='f'").fetchone()[0],
        'hypertables':conn.execute("SELECT hypertable_schema,hypertable_name,num_dimensions FROM timescaledb_information.hypertables WHERE hypertable_schema='siip'").fetchall(),
        'migration_history':conn.execute('SELECT version,filename,sha256 FROM siip_meta.schema_migration ORDER BY version').fetchall(),
        'domains':conn.execute('SELECT code,active FROM industrial_domain ORDER BY code').fetchall(),
        'users':conn.execute('SELECT count(*) FROM app_user').fetchone()[0],
        'installations':conn.execute('SELECT count(*) FROM installation').fetchone()[0],
        'measurements':conn.execute('SELECT count(*) FROM sensor_measurement').fetchone()[0],
        'migration_rerun':'NO_CHANGES' if not applied else 'APPLIED',
        'compose_image':docker('config','--images').decode().strip(),
    }
    assert (report['table_count'],report['column_count'],report['foreign_key_count'])==(19,164,30)
    assert report['timescaledb']=='2.32.2'
    assert report['hypertables']==[('siip','sensor_measurement',1)]
report['source_files_sha256']={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in ROOT.glob('*.py')}
report['requirements_sha256']=hashlib.sha256((ROOT/'requirements.txt').read_bytes()).hexdigest()
path=ROOT.parents[1]/'docs/data/EXECUTION_BASE.json'
path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print(json.dumps({k:report[k] for k in ['status','table_count','column_count','foreign_key_count','measurements','migration_rerun']},ensure_ascii=False))
