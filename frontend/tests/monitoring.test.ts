import assert from 'node:assert/strict'
import test from 'node:test'
import { describeObservationAge, readMonitorSnapshot } from '../src/services/monitoring.ts'
import { InstallationReadError } from '../src/services/installations.ts'

const base = {
  installationId: 'site', equipmentId: 'equip', sensorId: 'sensor', sourceId: 'source', snapshotAt: '2026-12-04T20:00:00Z',
  sourceKind: 'PUBLIC_DATASET', generationMethod: 'DATASET_REPLAY', canonicalUnit: 'kW', expectedIntervalSeconds: 900,
  sourceActive: true, sensorActive: true,
  observation: { observedAt: '2024-10-21T19:00:00Z', intervalEnd: '2024-10-21T19:15:00Z', receivedAt: '2026-12-04T19:00:00Z',
    valueNumeric: 0, valueEnum: null, valueBoolean: null, qualityStatus: 'VALID', qualityReason: null },
}
const response = (body: unknown): typeof fetch => async () => Response.json(body)

test('la lecture sécurisée préserve le zéro et la provenance historique', async () => {
  const fetcher: typeof fetch = async (input, init) => {
    assert.equal(String(input), '/api/v1/installations/site/equipment/equip/sensors/sensor/monitoring?sourceId=source')
    assert.equal(init?.credentials, 'same-origin')
    return Response.json(base)
  }
  const result = await readMonitorSnapshot('site', 'equip', 'sensor', 'source', undefined, fetcher)
  assert.equal(result.observation?.valueNumeric, 0)
  assert.equal(result.generationMethod, 'DATASET_REPLAY')
})

test('un capteur sans mesure renvoie un état vide explicite', async () => {
  const result = await readMonitorSnapshot('site', 'equip', 'sensor', 'source', undefined, response({ ...base, observation: null }))
  assert.equal(result.observation, null)
})

test('un contexte différent ou une date incorrecte est refusé', async () => {
  for (const body of [{ ...base, sourceId: 'another' }, { ...base, snapshotAt: 'invalid' },
    { ...base, observation: { ...base.observation, qualityStatus: 'UNKNOWN' } }]) {
    await assert.rejects(readMonitorSnapshot('site', 'equip', 'sensor', 'source', undefined, response(body)),
      (error: unknown) => error instanceof InstallationReadError && error.kind === 'invalid_response')
  }
})

test('le refus de session et la perte de réseau ne deviennent pas une mesure vide', async () => {
  await assert.rejects(readMonitorSnapshot('site', 'equip', 'sensor', 'source', undefined, async () => new Response(null, { status: 403 })),
    (error: unknown) => error instanceof InstallationReadError && error.kind === 'forbidden')
  await assert.rejects(readMonitorSnapshot('site', 'equip', 'sensor', 'source', undefined, async () => { throw new TypeError('network') }),
    (error: unknown) => error instanceof InstallationReadError && error.kind === 'network')
})

test('l’âge utilise l’heure serveur et signale une date future sans estimer une panne', () => {
  assert.equal(describeObservationAge('2024-01-03T00:00:00Z', '2024-01-01T00:00:00Z'), '2 jours')
  assert.equal(describeObservationAge('2024-01-01T00:00:00Z', '2024-01-01T00:01:00Z'), 'Date future : horloge à vérifier')
  assert.equal(describeObservationAge('bad', '2024-01-01T00:01:00Z'), 'Âge indisponible')
})
