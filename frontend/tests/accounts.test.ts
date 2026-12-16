/** Software fixtures only; no personal accounts, secrets or external services. */
import assert from 'node:assert/strict'
import test from 'node:test'
import { parseAccount, parseAccountDetail, readAccounts, readAccount, readAdminContext, readAdminInstallations, createAccount, changeAccount, validatePassword, accountError } from '../src/services/accounts.ts'
import { InstallationReadError } from '../src/services/installations.ts'
const id = '11111111-1111-1111-1111-111111111111', site = '22222222-2222-2222-2222-222222222222', other = '33333333-3333-3333-3333-333333333333'
const account = { id, email: 'fixture@example.invalid', displayName: 'Compte de recette', status: 'ACTIVE' as const, version: 0, createdAt: '2026-12-13T12:00:00Z', updatedAt: '2026-12-13T12:00:00Z', hasCredential: true, credentialUpdatedAt: '2026-12-13T12:00:00Z', platformAdmin: false, localAccessCount: 1 }
const grant = { roleCode: 'OPERATOR', roleName: 'Opérateur', scope: 'INSTALLATION', installationId: site, installationName: 'DEMO', grantedAt: account.createdAt, revokedAt: null, active: true, installationActive: true }
const detail = { account, grants: [grant], moreGrants: false, history: { items: [], hasMore: false }, self: false }
function mock(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) { const previous = globalThis.fetch; globalThis.fetch = async (input, init) => handler(String(input), init); return () => { globalThis.fetch = previous } }
test('le rôle de plateforme reste distinct des accès aux installations', () => {
  assert.equal(parseAccount(account).platformAdmin, false)
  assert.equal(parseAccountDetail({ ...detail, account: { ...account, platformAdmin: true, localAccessCount: 0 }, grants: [{ ...grant, roleCode: 'PLATFORM_ADMIN', scope: 'PLATFORM', installationId: null, installationName: null, installationActive: null }] }, id).account.localAccessCount, 0)
  assert.throws(() => parseAccountDetail({ ...detail, grants: [{ ...grant, roleCode: 'PLATFORM_ADMIN' }] }, id), InstallationReadError)
  assert.throws(() => parseAccountDetail(detail, other), InstallationReadError)
})
test('les réponses contenant un secret ou un état inconnu sont refusées', () => {
  for (const value of [{ ...account, status: 'DELETED' }, { ...account, version: -1 }, { ...account, passwordHash: 'fixture' }, { ...account, token: 'fixture' }]) assert.throws(() => parseAccount(value), InstallationReadError)
  assert.throws(() => parseAccountDetail({ ...detail, history: { ...detail.history, items: [{ password: 'fixture' }] } }, id), InstallationReadError)
  assert.throws(() => parseAccountDetail({ ...detail, moreGrants: undefined }, id), InstallationReadError)
})
test('la recherche omet le filtre vide et conserve la session sur la même origine', async () => {
  const restore = mock((url, init) => { const query = new URL(url, 'http://localhost').searchParams; assert.equal(query.get('q'), 'nom & test'); assert.equal(query.has('status'), false); assert.equal(query.get('page'), '2'); assert.equal(init?.credentials, 'same-origin'); return Response.json({ items: [account], page: 2, size: 20, total: 41 }) })
  try { assert.equal((await readAccounts('nom & test', '', 2)).total, 41) } finally { restore() }
})
test('la création utilise CSRF et une clé stable, sans clé IA dans le navigateur', async () => {
  const body = { email: account.email, displayName: account.displayName, password: 'fixture-only-long-password', initialRole: 'OPERATOR' as const, installationId: site, comment: 'Création de recette logicielle.' }
  const restore = mock((url, init) => { if (url.endsWith('/csrf')) return Response.json({ headerName: 'X-CSRF-TOKEN', token: 'fixture-token' }); assert.equal(url, '/api/admin/users'); const headers = new Headers(init?.headers); assert.equal(headers.get('Idempotency-Key'), other); assert.equal(headers.get('X-CSRF-TOKEN'), 'fixture-token'); assert.equal(headers.has('X-SIIP-AI-Key'), false); assert.equal(init?.credentials, 'same-origin'); assert.equal(init?.cache, 'no-store'); assert.deepEqual(JSON.parse(String(init?.body)), body); return Response.json({ account, alreadyExists: false }) })
  try { assert.equal((await createAccount(body, other)).account.id, id) } finally { restore() }
})
test('une mutation envoie la version affichée et refuse une version incohérente en retour', async () => {
  let nextVersion = 1
  const restore = mock((url, init) => { if (url.endsWith('/csrf')) return Response.json({ headerName: 'X-CSRF-TOKEN', token: 'fixture-token' }); assert.equal(JSON.parse(String(init?.body)).expectedVersion, 0); return Response.json({ detail: { ...detail, account: { ...account, version: nextVersion } }, alreadyApplied: false }) })
  try { assert.equal((await changeAccount(account, 'profile', { expectedVersion: 99, displayName: 'Nom modifié', comment: 'Recette' })).account.version, 1); nextVersion = 3; await assert.rejects(changeAccount(account, 'sessions', {}), InstallationReadError) } finally { restore() }
})
test('les erreurs 401, 403, 409 et 503 ne deviennent pas des listes vides', async () => {
  for (const status of [401, 403, 409, 503]) { const restore = mock(() => Response.json({ code: 'ADMIN_VERSION_CONFLICT' }, { status })); try { await assert.rejects(readAccounts(), e => e instanceof InstallationReadError && e.status === status) } finally { restore() } }
})
test('le contexte et le catalogue ne tolèrent pas des objets incomplets', async () => {
  let value: unknown = { userId: id, displayName: 'Recette', administrator: false, bootstrapAvailable: true }
  const restore = mock(() => Response.json(value))
  try { assert.equal((await readAdminContext()).administrator, false); value = { ...detail, account: { ...account, id: other } }; await assert.rejects(readAccount(id), InstallationReadError); value = { items: [{ id: site, name: 'Site', code: 'DEMO', active: true }], page: 0, size: 100, total: 1 }; assert.equal((await readAdminInstallations()).items.length, 1); value = { items: [], page: -1, size: 100, total: 1 }; await assert.rejects(readAdminInstallations(), InstallationReadError) } finally { restore() }
})
test('la limite bcrypt porte sur les octets UTF-8 et la confirmation doit correspondre', () => {
  assert.equal(validatePassword('a'.repeat(12), 'a'.repeat(12)), null); assert.equal(validatePassword('é'.repeat(36), 'é'.repeat(36)), null)
  for (const [a, b] of [['court', 'court'], ['é'.repeat(37), 'é'.repeat(37)], ['a'.repeat(12), 'b'.repeat(12)], ['a'.repeat(12) + '\0', 'a'.repeat(12) + '\0']]) assert.equal(typeof validatePassword(a, b), 'string')
  assert.match(accountError(new InstallationReadError('server', 409, 'ADMIN_VERSION_CONFLICT')), /Actualisez/)
})
