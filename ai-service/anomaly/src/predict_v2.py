"""Prédire une fenêtre locale PVDAQ avec le candidat v2 sauvegardé."""
import argparse
import json
from pathlib import Path

from detector_v2 import ARTIFACT_DIR, load_model, predict_window


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=ARTIFACT_DIR/'example_window.json')
    args=parser.parse_args()
    try:
        if args.input.stat().st_size>256*1024:raise ValueError('Fenêtre JSON trop volumineuse')
        payload=json.loads(args.input.read_text(encoding='utf-8'))
        bundle,_=load_model()
        print(json.dumps(predict_window(payload,bundle),ensure_ascii=False,indent=2))
    except (ValueError,OSError,KeyError) as error:
        parser.exit(1,f'Prédiction refusée : {error}\n')


if __name__=='__main__':
    main()
