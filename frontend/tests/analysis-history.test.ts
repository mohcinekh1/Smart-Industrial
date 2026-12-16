/** Storage/API fixtures only; none of these values is scientific evidence. */
import assert from 'node:assert/strict'
import test from 'node:test'
import { parseAnalysisPage, parseAnalysisDetail, readAnalysisPage, readAnalysisDetail, recordedStamp } from '../src/services/analysis-history.ts'
import { InstallationReadError } from '../src/services/installations.ts'
const id = '11111111-1111-1111-1111-111111111111', site = '22222222-2222-2222-2222-222222222222', source = '33333333-3333-3333-3333-333333333333'
const entry = { id, contextInstallationId: site, requestedBy: id, authorName: 'Fixture opérateur', task: 'FORECAST', status: 'SUCCEEDED', inputScope: 'PVDAQ_SITE',
  sourceId: source, datasetReference: 'fixture-history', modelId: 'pvdaq2107-forecast-v1', modelSha256: 'a'.repeat(64), scientificStatus: 'EXPERIMENTAL_NOT_OPERATIONALLY_VALIDATED',
  reason: null, startedAt: '2026-12-13T12:00:00Z', recordedAt: '2026-12-13T12:00:01Z', dataStart: '2024-09-01T15:00:00Z', dataEnd: '2024-09-01T16:00:00Z', preview: { forecast_kw: 120 } }
const page = { items: [entry], counts: { total: 1, succeeded: 1, abstained: 0, failed: 0 }, nextCursor: null }
const detail = { analysis: entry, request: {}, inputs: { observations: [] }, result: { model_id: entry.modelId, model_sha256: entry.modelSha256, forecast_kw: 120 }, inputSha256: 'b'.repeat(64), resultSha256: 'c'.repeat(64), schemaVersion: 1 }
test('l’historique conserve date d’exécution, période observée et versions distinctes', () => {
  assert.equal(parseAnalysisPage(page, site).items[0].recordedAt, '2026-12-13T12:00:01Z')
  assert.equal(parseAnalysisDetail(detail, site, id).analysis.dataStart, '2024-09-01T15:00:00Z')
  assert.equal(parseAnalysisPage({ items: [], nextCursor: null, counts: { total: 0, succeeded: 0, abstained: 0, failed: 0 } }, site).items.length, 0)
})
test('les autres installations et les mauvais identifiants ne sont pas affichés', () => {
  assert.throws(() => parseAnalysisPage(page, source), InstallationReadError)
  assert.throws(() => parseAnalysisDetail(detail, site, source), InstallationReadError)
  assert.throws(() => parseAnalysisDetail({ ...detail, analysis: { ...entry, contextInstallationId: source } }, site, id), InstallationReadError)
})
test('PV Réunion reste un contexte expérimental sans source PVDAQ attachée', () => {
  const external = { ...entry, task: 'CLASSIFICATION', modelId: 'model2_pv_reunion_v1', inputScope: 'PV_REUNION_EXPERIMENT', sourceId: null }
  assert.equal(parseAnalysisPage({ ...page, items: [external] }, site).items[0].inputScope, 'PV_REUNION_EXPERIMENT')
  for (const mutation of [{ sourceId: source }, { inputScope: 'PVDAQ_SITE' }]) assert.throws(() => parseAnalysisPage({ ...page, items: [{ ...external, ...mutation }] }, site), InstallationReadError)
})
test('les erreurs et abstentions gardent des valeurs inconnues et les empreintes sont vérifiées', () => {
  const failed = { ...entry, status: 'FAILED', reason: 'AI_UNAVAILABLE', modelSha256: null, preview: {} }
  const p = { ...page, items: [failed], counts: { total: 1, succeeded: 0, abstained: 0, failed: 1 } }
  assert.equal(parseAnalysisPage(p, site).items[0].modelSha256, null)
  assert.throws(() => parseAnalysisDetail({ ...detail, result: { ...detail.result, model_sha256: 'd'.repeat(64) } }, site, id), InstallationReadError)
  assert.throws(() => parseAnalysisPage({ ...page, counts: { ...page.counts, total: 2 } }, site), InstallationReadError)
  assert.throws(() => parseAnalysisPage({ ...page, items: [{ ...entry, preview: { forecast_kw: Infinity } }] }, site), InstallationReadError)
})
test('une archive d’ancienne version est lisible sans exiger le modèle actuellement installé', () => {
  const previous = { ...entry, modelId: 'pvdaq2107-forecast-previous-version' }
  assert.equal(parseAnalysisDetail({ ...detail, analysis: previous, result: { ...detail.result, model_id: previous.modelId } }, site, id).analysis.modelId, previous.modelId)
})
test('les filtres et le curseur passent uniquement au backend avec la session', async t => {
  t.mock.method(globalThis, 'fetch', async (path: string | URL | Request, init?: RequestInit) => {
    assert.match(String(path), /diagnostics\/history\?/); assert.match(String(path), /task=FORECAST/); assert.match(String(path), /cursor=opaque/)
    assert.equal(init?.method, 'GET'); assert.equal(init?.credentials, 'same-origin'); assert.equal('X-SIIP-AI-Key' in (init?.headers ?? {}), false)
    return Response.json(page)
  })
  assert.equal((await readAnalysisPage(site, { task: 'FORECAST', cursor: 'opaque' })).items.length, 1)
  await assert.rejects(readAnalysisPage(site, { size: 51 }), RangeError)
})
test('la lecture d’un détail ne déclenche jamais un nouvel appel d’inférence', async t => {
  t.mock.method(globalThis, 'fetch', async (path: string | URL | Request, init?: RequestInit) => {
    assert.equal(String(path), `/api/v1/installations/${site}/diagnostics/history/${id}`); assert.equal(init?.method, 'GET'); return Response.json(detail)
  })
  assert.equal((await readAnalysisDetail(site, id)).result.forecast_kw, 120)
})
test('session expirée, révocation et absence d’archive sont des erreurs explicites', async t => {
  for (const status of [401, 403, 404, 503]) {
    t.mock.method(globalThis, 'fetch', async () => new Response(null, { status }))
    await assert.rejects(readAnalysisDetail(site, id), e => e instanceof InstallationReadError && e.status === status)
  }
  assert.throws(() => recordedStamp({ analysisId: id }), InstallationReadError)
})
