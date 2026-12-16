"""Resolve hashes inside the container; no developer-specific absolute paths."""
import hashlib
import json
import os
from pathlib import Path

root = Path('/app')
env = os.environ.copy()
env['SIIP_AI_MODEL_SHA256'] = json.loads((root / 'ai-service/anomaly/artifacts/v2/model_manifest.json').read_text())['bundle_sha256']
env['SIIP_AI_FORECAST_SHA256'] = json.loads((root / 'ai-service/forecast/artifacts/manifest.json').read_text())['sha256']
env['SIIP_SIMULATION_PYTHON'] = '/usr/local/bin/python'
env['SIIP_SIMULATION_BRIDGE'] = str(root / 'simulation-service/bridge.py')
for key, file in [('SIIP_SIMULATION_PROFILE', 'pvdaq2107_candidate_v1.json'), ('SIIP_SIMULATION_PANEL_PROFILE', 'pedagogical_9panels_v1.json')]:
    path = root / 'simulation-service/config' / file
    env[key] = str(path)
    env[key + '_SHA256'] = hashlib.sha256(path.read_bytes()).hexdigest()
os.execvpe('java', ['java', '-jar', '/app/backend.jar', '--spring.profiles.active=security-local'], env)
