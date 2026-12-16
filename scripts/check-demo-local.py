"""Read-only HTTP checks for the isolated demo, including roles and cookie isolation."""
from __future__ import annotations

from datetime import datetime, timezone
from http.cookiejar import CookieJar
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPCookieProcessor, Request

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / 'infrastructure/database/.local/demonstration'
BASE = 'http://127.0.0.1:5174'
workspace = json.loads((LOCAL / 'current.json').read_text(encoding='utf-8'))
database = workspace['database']
if not re.fullmatch(r'siip_test_pvdaq_demo[0-9]{8}[a-f0-9]{4}', database):
    raise ValueError('Base de démonstration non reconnue.')
folder = LOCAL / database
accounts = json.loads((folder / 'accounts.json').read_text(encoding='utf-8'))
checks = []


def expect(condition, name):
    if not condition:
        raise AssertionError(name)
    checks.append({'name': name, 'passed': True})


class Client:
    def __init__(self):
        self.cookies = CookieJar()
        self.opener = build_opener(HTTPCookieProcessor(self.cookies))

    def request(self, path, expected=200, *, data=None, headers=None, base=BASE):
        request = Request(base + path, data=data, headers=headers or {})
        try:
            response = self.opener.open(request, timeout=15)
        except HTTPError as error:
            response = error
        status = response.status
        raw = response.read()
        if status != expected:
            raise AssertionError(f'{path}: attendu {expected}, reçu {status}')
        try:
            return json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return None

    def login(self, account):
        token = self.request('/api/security/csrf')
        self.request('/api/security/login', expected=204, data=urlencode({'username': account['email'], 'password': account['password']}).encode(),
                     headers={'Content-Type': 'application/x-www-form-urlencoded', token['headerName']: token['token']})
        return self.request('/api/security/me')


anonymous = Client()
anonymous.request('/api/security/me', 401)
anonymous.request('/api/admin/users', 401)
expect(True, 'Les données et comptes exigent une session.')

admin_account = next(a for a in accounts if a['role'] == 'PLATFORM_ADMIN')
admin = Client()
admin_identity = admin.login(admin_account)
admin_context = admin.request('/api/admin/context')
expect(admin_context['administrator'] and not admin_context['bootstrapAvailable'], 'Administrateur fictif reconnu ; aucun signup public.')
directory = admin.request('/api/admin/users')
expect({a['email'] for a in accounts}.issubset({item['email'] if 'email' in item else item['normalizedEmail'] for item in directory['items']}),
       'Les quatre comptes fictifs sont disponibles dans le répertoire.')
expect('SIIP_DEMO_SESSION' in {cookie.name for cookie in admin.cookies}, 'Cookie dédié à la démonstration.')
expect(admin.request('/api/v1/installations')['items'] == [], 'Administrateur seul : aucun accès implicite aux mesures.')

manager_account = next(a for a in accounts if a['role'] == 'MAINTENANCE_MANAGER')
manager = Client()
manager.login(manager_account)
sites = manager.request('/api/v1/installations')['items']
site = next(item for item in sites if item['code'] == 'pvdaq-2107-2024-public')['id']
prefix = f'/api/v1/installations/{site}'
permissions = manager.request(prefix + '/workflow/access')
expect(permissions['canManage'] and permissions['canReview'], 'Responsable habilité au suivi et à la planification.')
manager.request('/api/admin/users', 403)
expect(True, 'Le responsable ne gère pas les comptes.')
alerts = manager.request(prefix + '/alerts')
maintenance = manager.request(prefix + '/maintenance')
expect(alerts['total'] >= 1, 'Alerte de recette consultable dans la copie.')
expect(maintenance['total'] >= 2, 'Interventions de recette consultables dans la copie.')
manager.request(prefix + '/maintenance/assignees')
expect(True, 'Le responsable peut consulter les personnes affectables.')

operator_account = next(a for a in accounts if a['email'] == 'workflow-tech-qa@example.invalid')
operator = Client()
operator.login(operator_account)
operator_permissions = operator.request(prefix + '/workflow/access')
expect(operator_permissions['canReview'] and not operator_permissions['canManage'], 'Opérateur habilité à la revue, sans droit de planification.')
operator.request('/api/admin/users', 403)
operator.request(prefix + '/maintenance/assignees', 403)
expect(True, 'Refus serveur des opérations réservées aux autres rôles.')
operator.request(prefix + '/alerts')
operator.request(prefix + '/maintenance')
expect(True, 'L’opérateur consulte les alertes et interventions de son site.')
admin.request(prefix + '/alerts', 403)
expect(True, 'Le rôle global ne contourne pas les droits d’installation.')

# Same CookieJar, same host, different ports: the ordinary session must stay separate.
admin.request('/api/security/csrf', base='http://127.0.0.1:8080')
admin.request('/api/security/me', 401, base='http://127.0.0.1:8080')
expect({'JSESSIONID', 'SIIP_DEMO_SESSION'}.issubset({cookie.name for cookie in admin.cookies}),
       'Les sessions habituelle et démo ont deux cookies distincts sur le même hôte.')
expect(admin.request('/api/security/me') == admin_identity, 'Une lecture de la base habituelle ne déconnecte pas la session démo.')

proof = {'checked_at': datetime.now(timezone.utc).isoformat(), 'database': database, 'base_url': BASE,
         'checks': checks, 'passed': len(checks), 'failed': 0,
         'alerts_available': alerts['total'], 'interventions_available': maintenance['total'],
         'business_writes_performed': False, 'training_performed': False}
(folder / 'http-verification.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({key: proof[key] for key in ('database', 'passed', 'failed', 'alerts_available', 'interventions_available')}))
