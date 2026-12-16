/** Fixtures de test logiciel, sans valeur de preuve scientifique. */
import assert from 'node:assert/strict'
import test from 'node:test'
import { classifySolarMinute, forecastSolarWindow, parseEvidence } from '../src/services/solar-models.ts'
import { InstallationReadError } from '../src/services/installations.ts'
const hash = 'a'.repeat(64), at = '2024-09-01T15:45:00Z', minute = '2022-04-19T12:00:00+04:00'
const stamp = { analysisId: '11111111-1111-1111-1111-111111111111', recordedAt: '2026-12-13T12:00:00Z', historyStatus: 'SUCCEEDED', archivedReplay: false }
const forecast = { ...stamp, model_id: 'pvdaq2107-forecast-v1', model_sha256: hash, status: 'FORECASTED', target_start_utc: '2024-09-01T16:00:00Z', target_end_utc: '2024-09-01T16:15:00Z', forecast_kw: 100, persistence_kw: 90, empirical_lower_kw: 80, empirical_upper_kw: 120 }
const classification = { ...stamp, model_id: 'model2_pv_reunion_v1', model_sha256: hash, scope: 'PV_REUNION_INVERTER_1_EXPERIMENT_ONLY', minute, prediction: { classe: 'ombrage', score: .8 }, measurements: {}, decision_path: [], score_threshold: .65 }
test('la classification envoie seulement la minute auditee avec session et CSRF', async t => {
  let sent: RequestInit | undefined
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request, init?: RequestInit) => {
    if (String(input).endsWith('/csrf')) return Response.json({ headerName: 'X-CSRF-TOKEN', token: 'fixture' })
    sent = init; return Response.json(classification)
  })
  assert.equal((await classifySolarMinute('site', minute, hash)).prediction.classe, 'ombrage')
  assert.deepEqual(JSON.parse(String(sent?.body)), { minute }); assert.equal(sent?.credentials, 'same-origin')
  assert.equal('X-SIIP-AI-Key' in (sent?.headers as object), false)
})
test('la classification refuse un resultat sur un autre site de donnees ou une autre minute', async t => {
  for (const mutation of [{ scope: 'PVDAQ' }, { minute: '2022-04-19T12:01:00+04:00' }, { model_sha256: 'b'.repeat(64) }]) {
    t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => Response.json(String(input).endsWith('/csrf') ? { headerName: 'X-CSRF-TOKEN', token: 'fixture' } : { ...classification, ...mutation }))
    await assert.rejects(classifySolarMinute('site', minute, hash), InstallationReadError)
  }
})
test('la prevision controle le prochain intervalle et le modele sauvegarde', async t => {
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => Response.json(String(input).endsWith('/csrf') ? { headerName: 'X-CSRF-TOKEN', token: 'fixture' } : forecast))
  assert.equal((await forecastSolarWindow('site', 'source', at, hash)).forecast_kw, 100)
  await assert.rejects(forecastSolarWindow('site', 'source', '2024-09-01T16:00:00Z', hash), InstallationReadError)
  await assert.rejects(forecastSolarWindow('site', 'source', at, 'b'.repeat(64)), InstallationReadError)
})
test('une abstention de prevision ne devient pas une puissance nulle', async t => {
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => Response.json(String(input).endsWith('/csrf') ? { headerName: 'X-CSRF-TOKEN', token: 'fixture' } : { ...stamp, historyStatus: 'ABSTAINED', model_id: 'pvdaq2107-forecast-v1', status: 'ABSTAINED', reason: 'MISSING_WINDOW' }))
  const result = await forecastSolarWindow('site', 'source', at, hash)
  assert.equal(result.status, 'ABSTAINED'); assert.equal(result.forecast_kw, undefined)
})
test('un service indisponible et une annulation ne fabriquent pas de diagnostic', async t => {
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => String(input).endsWith('/csrf') ? Response.json({ headerName: 'X-CSRF-TOKEN', token: 'fixture' }) : new Response(null, { status: 503 }))
  await assert.rejects(classifySolarMinute('site', minute, hash), e => e instanceof InstallationReadError && e.status === 503)
  t.mock.method(globalThis, 'fetch', async () => { throw new DOMException('Aborted', 'AbortError') })
  await assert.rejects(forecastSolarWindow('site', 'source', at, hash), e => e instanceof DOMException && e.name === 'AbortError')
})
test('les metriques non sourcees et les contrats incomplets sont refuses', () => {
  for (const fixture of [{}, { schema_version: 1, scope: 'PHYSICAL' }, { schema_version: 2 }]) assert.throws(() => parseEvidence(fixture), InstallationReadError)
})
test('un score absent et une bande contradictoire sont refuses', async t => {
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => Response.json(String(input).endsWith('/csrf') ? { headerName: 'X-CSRF-TOKEN', token: 'fixture' } : { ...classification, prediction: { classe: 'normal' } }))
  await assert.rejects(classifySolarMinute('site', minute, hash), InstallationReadError)
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => Response.json(String(input).endsWith('/csrf') ? { headerName: 'X-CSRF-TOKEN', token: 'fixture' } : { ...forecast, empirical_lower_kw: 999 }))
  await assert.rejects(forecastSolarWindow('site', 'source', at, hash), InstallationReadError)
})
