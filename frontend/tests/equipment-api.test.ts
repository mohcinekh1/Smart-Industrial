import assert from 'node:assert/strict'
import test from 'node:test'
import { readEquipment, readSensors, readSensorSources, readObservations } from '../src/services/equipment.ts'
import { InstallationReadError } from '../src/services/installations.ts'

test('les équipements sont demandés pour l’installation choisie et la page voulue', async t => {
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request, init?: RequestInit) => {
    assert.equal(String(input), '/api/v1/installations/site%2Ftest/equipment?page=1&size=50')
    assert.equal(init?.credentials, 'same-origin')
    return Response.json({ items: [{ id: 'e', typeId: 't', code: 'meter', name: 'Compteur', active: true }], page: 1, size: 50 })
  })
  assert.equal((await readEquipment('site/test', 1)).items[0].name, 'Compteur')
})

test('les capteurs conservent l’absence d’unité et les réponses invalides sont refusées', async t => {
  t.mock.method(globalThis, 'fetch', async () => Response.json({ items: [{ id: 'c', code: 'mode', name: 'Mode', canonicalUnit: null, dimension: 'STATE', active: true }], page: 0, size: 50 }))
  assert.equal((await readSensors('site', 'equipement')).items[0].canonicalUnit, null)
  t.mock.reset()
  t.mock.method(globalThis, 'fetch', async () => Response.json({ items: [{ name: 'incomplet' }], page: 0, size: 50 }))
  await assert.rejects(readSensors('site', 'equipement'), (error: unknown) => error instanceof InstallationReadError && error.kind === 'invalid_response')
})

test('un refus de session ou une annulation ne deviennent pas une liste vide', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 401 }))
  await assert.rejects(readEquipment('site'), (error: unknown) => error instanceof InstallationReadError && error.kind === 'unauthenticated')
  t.mock.reset()
  const controller = new AbortController(); controller.abort()
  const aborted = new DOMException('Annulé', 'AbortError')
  t.mock.method(globalThis, 'fetch', async () => { throw aborted })
  await assert.rejects(readEquipment('site', 0, controller.signal), (error: unknown) => error === aborted)
})

test('les sources et mesures conservent leur contexte, la provenance et les valeurs manquantes', async t => {
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    const path = String(input)
    if (path.includes('/sources?')) {
      assert.match(path, /installations\/site\/equipment\/equip\/sensors\/capteur\/sources/)
      return Response.json({ items: [{ id: 'src', code: 'test', version: 1, sourceKind: 'DEMO', generationMethod: 'DEMO_FIXTURE', timestampTimeZone: 'UTC', active: true }], page: 0, size: 50 })
    }
    assert.match(path, /sourceId=src&sensorId=capteur/)
    const base = { intervalEnd: null, aggregation: 'INSTANT', valueEnum: null, valueBoolean: null, qualityReason: null, canonicalUnit: 'kW', sourceKind: 'DEMO', generationMethod: 'DEMO_FIXTURE' }
    return Response.json({ items: [{ ...base, observedAt: '2024-01-01T00:00:00Z', valueNumeric: 0, qualityStatus: 'VALID' },
      { ...base, observedAt: '2024-01-01T00:15:00Z', valueNumeric: null, qualityStatus: 'MISSING', qualityReason: 'MISSING' }], nextAfter: null })
  })
  assert.equal((await readSensorSources('site', 'equip', 'capteur')).items[0].sourceKind, 'DEMO')
  const result = await readObservations('site', 'capteur', 'src', '2024-01-01T00:00:00Z', '2024-01-02T00:00:00Z')
  assert.equal(result.items[0].valueNumeric, 0)
  assert.equal(result.items[1].valueNumeric, null)
  assert.equal(result.items[1].qualityStatus, 'MISSING')
})
