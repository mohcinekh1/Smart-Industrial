/** Fixtures de contrat logiciel ; aucune valeur ne constitue un résultat scientifique. */
import assert from 'node:assert/strict'
import test from 'node:test'
import { analyzePvWindow, parseDiagnosticContext, parseDiagnosticResult } from '../src/services/diagnostics.ts'
import { InstallationReadError } from '../src/services/installations.ts'

const site = '00000000-0000-0000-0000-000000000001'
const source = '00000000-0000-0000-0000-000000000002'
const at = '2024-09-01T15:45:00Z'
const provenance = { modelId: 'pvdaq2107-model1-v2', scientificStatus: 'OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED', sourceKind: 'PUBLIC_DATASET', generationMethod: 'DATASET_REPLAY' }
function result() { return { ...provenance, analysisId: '11111111-1111-1111-1111-111111111111', recordedAt: '2026-12-13T12:00:00Z', historyStatus: 'SUCCEEDED', archivedReplay: false, installationId: site, sourceId: source, requestedLastInterval: at,
  status: 'SCORED', reason: null, modelSha256: 'a'.repeat(64), correlationId: 'test-analysis',
  windowStartUtc: '2024-09-01T15:00:00Z', windowEndExclusiveUtc: '2024-09-01T16:00:00Z',
  observedPowerKw: 120, expectedPowerKw: 150, relativePowerDeficit: .2, meanRelativePowerDeficit: .2,
  score: .8, scoreThreshold: .7, isAnomaly: true, baselineFlag: true } }

test('le contexte exige la provenance historique et le statut expérimental', () => {
  const context = { ...provenance, available: true, inferenceConfigured: true, sourceId: source,
    datasetVersion: 'pvdaq-2107-meter-2024-v1', recommendedWindowLastInterval: at,
    intervals: [{ lastIntervalUtc: at, localDay: '2024-09-01', localTime: '08:45', complete: true, irradiance: 600 }] }
  assert.equal(parseDiagnosticContext(context).sourceId, source)
  for (const mutation of [{ scientificStatus: 'VALIDATED' }, { sourceKind: 'PHYSICAL' }, { recommendedWindowLastInterval: '2024-09-02T16:00:00Z' }]) {
    assert.throws(() => parseDiagnosticContext({ ...context, ...mutation }), InstallationReadError)
  }
})

test('l’analyse envoie seulement source et fenêtre avec session et CSRF, jamais les mesures ni la clé IA', async t => {
  const calls: { path: string, init?: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request, init?: RequestInit) => {
    calls.push({ path: String(input), init })
    if (String(input).endsWith('/csrf')) return Response.json({ headerName: 'X-CSRF-TOKEN', token: 'fixture-csrf' })
    return Response.json(result())
  })
  const response = await analyzePvWindow(site, source, at)
  assert.equal(response.isAnomaly, true)
  assert.deepEqual(JSON.parse(String(calls[1].init?.body)), { sourceId: source, windowLastInterval: at })
  assert.equal(calls[1].init?.credentials, 'same-origin')
  assert.equal((calls[1].init?.headers as Record<string, string>)['X-CSRF-TOKEN'], 'fixture-csrf')
  assert.equal('X-SIIP-AI-Key' in (calls[1].init?.headers as object), false)
})

test('un résultat d’une autre installation ou d’une autre fenêtre est refusé', () => {
  for (const mutation of [{ installationId: 'other' }, { sourceId: 'other' }, { requestedLastInterval: '2024-09-02T15:45:00Z' }, { windowStartUtc: at }]) {
    assert.throws(() => parseDiagnosticResult({ ...result(), ...mutation }, site, source, at), InstallationReadError)
  }
})

test('une puissance nulle mesurée reste un zéro et un score non fini est refusé', () => {
  assert.equal(parseDiagnosticResult({ ...result(), observedPowerKw: 0 }, site, source, at).observedPowerKw, 0)
  assert.throws(() => parseDiagnosticResult({ ...result(), score: Infinity }, site, source, at), InstallationReadError)
})

test('une abstention conserve une décision inconnue et des valeurs absentes', () => {
  const data = { ...result(), status: 'ABSTAINED', historyStatus: 'ABSTAINED', reason: 'MISSING_MEASUREMENTS', modelSha256: null,
    observedPowerKw: null, expectedPowerKw: null, relativePowerDeficit: null, meanRelativePowerDeficit: null,
    score: null, scoreThreshold: null, isAnomaly: null, baselineFlag: null }
  const parsed = parseDiagnosticResult(data, site, source, at)
  assert.equal(parsed.status, 'ABSTAINED')
  assert.equal(parsed.isAnomaly, null)
  assert.equal(parsed.expectedPowerKw, null)
  assert.throws(() => parseDiagnosticResult({ ...data, isAnomaly: false }, site, source, at), InstallationReadError)
})

test('une indisponibilité IA reste une erreur et ne produit pas un résultat normal', async t => {
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => String(input).endsWith('/csrf')
    ? Response.json({ headerName: 'X-CSRF-TOKEN', token: 'fixture-csrf' }) : new Response(null, { status: 503 }))
  await assert.rejects(analyzePvWindow(site, source, at), (error: unknown) => error instanceof InstallationReadError && error.status === 503)
})

test('l’annulation d’une analyse est propagée pour éviter un résultat périmé', async t => {
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    if (String(input).endsWith('/csrf')) return Response.json({ headerName: 'X-CSRF-TOKEN', token: 'fixture-csrf' })
    throw new DOMException('Aborted', 'AbortError')
  })
  await assert.rejects(analyzePvWindow(site, source, at), (error: unknown) => error instanceof DOMException && error.name === 'AbortError')
})
