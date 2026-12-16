import assert from 'node:assert/strict'
import test from 'node:test'
import { currentSession, login, logout, SessionError } from '../src/services/session.ts'

test('connexion et déconnexion obtiennent chacune un jeton CSRF et utilisent la session même origine', async t => {
  let csrfCount = 0
  const calls: { path: string, init?: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request, init?: RequestInit) => {
    const path = String(input); calls.push({ path, init })
    if (path.endsWith('/csrf')) return Response.json({ headerName: 'X-CSRF-TOKEN', token: `test-${++csrfCount}` })
    return new Response(null, { status: 204 })
  })
  await login('test@example.invalid', 'mot-de-passe-fictif')
  await logout()
  assert.deepEqual(calls.map(call => call.path), ['/api/security/csrf', '/api/security/login', '/api/security/csrf', '/api/security/logout'])
  assert.equal(calls[1].init?.credentials, 'same-origin')
  assert.equal((calls[1].init?.headers as Record<string, string>)['X-CSRF-TOKEN'], 'test-1')
  assert.equal((calls[3].init?.headers as Record<string, string>)['X-CSRF-TOKEN'], 'test-2')
  assert.equal((calls[1].init?.body as URLSearchParams).get('username'), 'test@example.invalid')
})

test('la session identifie les réponses invalides et une session expirée', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 401 }))
  await assert.rejects(currentSession(), (error: unknown) => error instanceof SessionError && error.kind === 'unauthenticated')
  t.mock.reset()
  t.mock.method(globalThis, 'fetch', async () => Response.json({}))
  await assert.rejects(currentSession(), (error: unknown) => error instanceof SessionError && error.kind === 'invalid_response')
})

test('une erreur CSRF empêche l’envoi des identifiants', async t => {
  const fetchMock = t.mock.method(globalThis, 'fetch', async () => Response.json({ token: 'incomplet' }))
  await assert.rejects(login('test@example.invalid', 'mot-de-passe-fictif'),
    (error: unknown) => error instanceof SessionError && error.kind === 'invalid_response')
  assert.equal(fetchMock.mock.callCount(), 1)
})
