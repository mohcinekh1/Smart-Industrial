"""Bounded stdin/stdout worker called by Spring; no user-selected code or paths."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import MODEL_ID, STATUS, Scenario, compare
from review_profile import audit_profile


def execute(profile_path, request, panel_profile_path=None):
    if request.get('operation') in ('panel_profile', 'panel_compare'):
        from panel_engine import load_panel_profile, public_profile, compare_panels
        if panel_profile_path is None:
            raise ValueError('Profil de panneaux non configure.')
        profile, row = load_panel_profile(panel_profile_path)
        if request.get('expected_profile_sha256') != profile.sha256:
            return {'error': {'code': 'SIMULATION_PROFILE_CHANGED'}}
        if request['operation'] == 'panel_profile' and set(request) == {'operation', 'expected_profile_sha256'}:
            return public_profile(profile)
        required = {'operation', 'expected_profile_sha256', 'weather', 'shaded_panel_id', 'shading_percent', 'disconnected_panel_id', 'accept_experimental'}
        if request['operation'] != 'panel_compare' or set(request) != required or request['accept_experimental'] is not True:
            raise ValueError('Demande pedagogique invalide.')
        return compare_panels(profile, row, Scenario.from_dict(request['weather']), request['shaded_panel_id'],
            request['shading_percent'], request['disconnected_panel_id'], experimental=True)
    profile, review = audit_profile(profile_path)
    if request.get('expected_profile_sha256') != profile.sha256:
        return {'error': {'code': 'SIMULATION_PROFILE_CHANGED'}}
    operation = request.get('operation')
    if operation == 'profile' and set(request) == {'operation', 'expected_profile_sha256'}:
        document = profile.document
        return {'model_id': MODEL_ID, 'scientific_status': STATUS, 'profile_id': document['profile_id'],
                'profile_sha256': profile.sha256, 'pvlib_version': document['pvlib_version'],
                'hardware': document['hardware'], 'parameters': document['parameters'],
                'parameter_provenance': document['parameter_provenance'], 'review': review,
                'limitations': document['limitations'], 'input_scope': document['input_scope'],
                'capabilities': {'aggregate_comparison': True, 'partial_panel_shading': False, 'panel_disconnection': False}}
    required = {'operation', 'expected_profile_sha256', 'reference', 'scenario', 'accept_experimental'}
    if operation != 'compare' or set(request) != required or request['accept_experimental'] is not True:
        raise ValueError('Demande de comparaison experimentale invalide.')
    return compare(profile, Scenario.from_dict(request['reference']), Scenario.from_dict(request['scenario']), experimental=True)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--panel-profile', type=Path)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(4097)
        if len(raw) > 4096:
            raise ValueError('Demande trop volumineuse.')
        request = json.loads(raw)
        if not isinstance(request, dict):
            raise ValueError('Objet JSON attendu.')
        result = execute(args.profile, request, args.panel_profile)
    except (ValueError, TypeError, KeyError):
        result = {'error': {'code': 'INVALID_SIMULATION_INPUT'}}
    except Exception:
        result = {'error': {'code': 'SIMULATION_UNAVAILABLE'}}
    sys.stdout.write(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == '__main__':
    main()
