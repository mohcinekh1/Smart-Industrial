r"""Démarrer l'inférence locale : .\ai-service\.venv\Scripts\python.exe ai-service/run_local.py"""
import os
import argparse
from pathlib import Path
import secrets

import uvicorn

from app import create_app


def local_key():
    supplied=os.environ.get('SIIP_AI_API_KEY')
    if supplied:return supplied
    folder=Path(__file__).resolve().parent/'.local'
    folder.mkdir(exist_ok=True)
    path=folder/'service-api-key.txt'
    try:
        with path.open('x',encoding='utf-8') as stream:
            stream.write(secrets.token_urlsafe(32)+'\n')
    except FileExistsError:
        pass
    return path.read_text(encoding='utf-8').strip()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8000)
    args=parser.parse_args()
    if not 1024<=args.port<=65535:parser.error('Port local attendu entre 1024 et 65535')
    uvicorn.run(create_app(api_key=local_key()),host='127.0.0.1',port=args.port,
                workers=1,limit_concurrency=8,timeout_keep_alive=5)
