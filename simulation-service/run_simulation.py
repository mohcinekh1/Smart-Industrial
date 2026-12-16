"""Run an explicit A/B solar scenario; no HTTP service, DB write or ML training."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from engine import Scenario, compare, load_profile

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, default=HERE / 'config/pvdaq2107_candidate_v1.json')
    parser.add_argument('--scenarios', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--experimental', action='store_true')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Le fichier de resultat existe deja ; choisir un nouveau nom pour conserver les preuves.')
    try:
        raw = args.scenarios.read_bytes()
        body = json.loads(raw)
        if set(body) != {'reference', 'scenario'}:
            raise ValueError('Fournir exactement une reference et un scenario.')
        result = compare(load_profile(args.profile), Scenario.from_dict(body['reference']), Scenario.from_dict(body['scenario']), experimental=args.experimental)
        result['calculated_at_utc'] = datetime.now(timezone.utc).isoformat()
        result['scenario_file_sha256'] = hashlib.sha256(raw).hexdigest()
        result['profile_snapshot'] = json.loads(args.profile.read_text(encoding='utf-8'))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write('\n')
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps({'output': str(args.output), 'status': result['scientific_status'],
                      'reference_ac_kw': result['reference']['ac_power_kw'], 'scenario_ac_kw': result['scenario']['ac_power_kw'],
                      'delta_ac_kw': result['delta_ac_kw'], 'delta_ac_percent': result['delta_ac_percent']}))


if __name__ == '__main__':
    main()
