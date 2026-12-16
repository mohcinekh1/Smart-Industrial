import assert from 'node:assert/strict'
import test from 'node:test'
import { InstallationReadError, readInstallations } from '../src/services/installations.ts'

test('liste les installations autorisées sans modifier le résultat ni perdre la pagination', async () => {
  const page = { items: [{ id: 'id-site', domainId: 'id-domaine', code: 'site', name: 'Site', timeZone: 'UTC' }], page: 1, size: 2 }
  const mock: typeof fetch = async (input, init) => {
    assert.equal(input, '/api/v1/installations?page=1&size=2')
    assert.equal(init?.credentials, 'same-origin')
    assert.equal(init?.method, 'GET')
    return Response.json(page)
  }
  assert.deepEqual(await readInstallations({ page: 1, size: 2, fetchImpl: mock }), page)
  assert.deepEqual((await readInstallations({ fetchImpl: async () => Response.json({ items: [], page: 0, size: 50 }) })).items, [])
})

test('distingue les refus de session, de droits, les erreurs serveur et de réseau', async () => {
  for (const [status, kind] of [[401, 'unauthenticated'], [403, 'forbidden'], [500, 'server']] as const) {
    await assert.rejects(readInstallations({ fetchImpl: async () => new Response(null, { status }) }),
      (error: unknown) => error instanceof InstallationReadError && error.kind === kind && error.status === status)
  }
  await assert.rejects(readInstallations({ fetchImpl: async () => { throw new TypeError('offline') } }),
    (error: unknown) => error instanceof InstallationReadError && error.kind === 'network')
})

test('refuse une réponse mal formée et une pagination hors contrat', async () => {
  await assert.rejects(readInstallations({ fetchImpl: async () => Response.json({ items: [{ id: 'incomplet' }], page: 0, size: 50 }) }),
    (error: unknown) => error instanceof InstallationReadError && error.kind === 'invalid_response')
  await assert.rejects(readInstallations({ fetchImpl: async () => new Response('non JSON') }),
    (error: unknown) => error instanceof InstallationReadError && error.kind === 'invalid_response')
  await assert.rejects(readInstallations({ size: 101 }), RangeError)
})

test('une requête annulée ne devient pas une erreur réseau', async () => {
  const controller = new AbortController()
  controller.abort()
  const aborted = new DOMException('Annulé', 'AbortError')
  await assert.rejects(readInstallations({ signal: controller.signal, fetchImpl: async () => { throw aborted } }),
    (error: unknown) => error === aborted)
})
