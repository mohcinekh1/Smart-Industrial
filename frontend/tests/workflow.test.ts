/** DEMO software fixtures. They do not establish fault detection or repair accuracy. */
import assert from 'node:assert/strict'
import test from 'node:test'
import { canRaiseAlert, parseAlert, parseIntervention, readAlert, readIntervention, readAlerts, createIntervention, alertAction, scheduledInstant, workflowError } from '../src/services/workflow.ts'
import { InstallationReadError } from '../src/services/installations.ts'
import type { AnalysisDetail } from '../src/services/analysis-history.ts'
const site = '11111111-1111-1111-1111-111111111111', id = '22222222-2222-2222-2222-222222222222', analysis = '33333333-3333-3333-3333-333333333333', user = '44444444-4444-4444-4444-444444444444'
const alert = { id, installationId: site, analysisId: analysis, status: 'OPEN', ruleVersion: 'human-review-pvdaq-anomaly-v1', createdBy: user, authorName: 'Fixture', creationComment: 'Vérification de recette logicielle.', createdAt: '2026-12-13T12:00:00Z', updatedAt: '2026-12-13T12:00:00Z', observedStart: '2024-09-01T15:00:00Z', observedEnd: '2024-09-01T16:00:00Z', version: 0, modelId: 'pvdaq2107-model1-v2' }
const intervention = { id: analysis, installationId: site, alertId: id, title: 'Recette logique', description: 'Description de recette logicielle', assigneeId: user, assigneeName: 'Fixture', scheduledAt: '2026-12-14T10:00:00Z', status: 'PLANNED', report: null, createdBy: user, createdAt: alert.createdAt, updatedAt: alert.updatedAt, version: 0 }
const permissions = { userId: user, canReview: true, canManage: false }, history = { items: [], hasMore: false }
function mock(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) { const previous = globalThis.fetch; globalThis.fetch = async (input, init) => handler(String(input), init); return () => { globalThis.fetch = previous } }

test('les dates d’alerte conservent création et fenêtre historique distinctes', () => {
  const parsed = parseAlert(alert, site); assert.equal(parsed.createdAt, alert.createdAt); assert.equal(parsed.observedStart, alert.observedStart)
  assert.throws(() => parseAlert({ ...alert, status: 'PANNE_CONFIRMEE' }, site), InstallationReadError)
  assert.throws(() => parseAlert({ ...alert, version: -1 }, site), InstallationReadError)
  assert.throws(() => parseAlert(alert, user), InstallationReadError)
})
test('une abstention, une prévision et PV Réunion ne deviennent pas des alertes de site', () => {
  const detail: AnalysisDetail = { analysis: { id: analysis, contextInstallationId: site, requestedBy: user, authorName: 'Fixture',
    task: 'ANOMALY', status: 'SUCCEEDED', inputScope: 'PVDAQ_SITE', modelId: 'pvdaq2107-model1-v2', sourceId: user,
    datasetReference: 'DEMO_SOFTWARE_FIXTURE', modelSha256: 'a'.repeat(64), scientificStatus: 'EXPERIMENTAL', reason: null,
    startedAt: alert.createdAt, recordedAt: alert.createdAt, dataStart: alert.observedStart, dataEnd: alert.observedEnd, preview: { isAnomaly: true } },
    result: { isAnomaly: true }, inputs: {}, request: {}, inputSha256: 'b'.repeat(64), resultSha256: 'c'.repeat(64), schemaVersion: 1 }
  assert.equal(canRaiseAlert(detail), true)
  for (const change of [{ task: 'FORECAST' }, { task: 'CLASSIFICATION', inputScope: 'PV_REUNION_EXPERIMENT' }, { status: 'ABSTAINED' }, { status: 'FAILED' }]) assert.equal(canRaiseAlert({ ...detail, analysis: { ...detail.analysis, ...change } } as AnalysisDetail), false)
  assert.equal(canRaiseAlert({ ...detail, result: { isAnomaly: false } }), false)
})
test('une intervention sans compte rendu reste inconnue et ne devient pas terminée', () => {
  assert.equal(parseIntervention(intervention, site).report, null)
  assert.throws(() => parseIntervention({ ...intervention, status: 'COMPLETED' }, site), InstallationReadError)
  assert.throws(() => parseIntervention({ ...intervention, status: 'RESOLVED_AUTOMATICALLY' }, site), InstallationReadError)
  assert.throws(() => parseIntervention(intervention, user), InstallationReadError)
})
test('les fiches refusent une analyse, alerte ou intervention d’un autre contexte', async () => {
  let value: unknown = { alert, analysis: { id: analysis, contextInstallationId: user, task: 'ANOMALY', inputScope: 'PVDAQ_SITE' }, result: { isAnomaly: true }, interventions: [], moreInterventions: false, permissions, history }
  const restore = mock(() => Response.json(value))
  try {
    await assert.rejects(readAlert(site, id), InstallationReadError)
    value = { intervention: { ...intervention, alertId: user }, alert, history, permissions }; await assert.rejects(readIntervention(site, analysis), InstallationReadError)
  } finally { restore() }
})
test('filtres et pagination lisent uniquement Spring avec la session', async () => {
  const restore = mock((url, init) => { assert.match(url, /\/alerts\?page=2&size=20&status=OPEN/); assert.equal(init?.credentials, 'same-origin'); return Response.json({ items: [alert], page: 2, size: 20, total: 41, counts: { OPEN: 41, ACKNOWLEDGED: 0, CLOSED: 0 } }) })
  try { assert.equal((await readAlerts(site, 'OPEN', 2)).total, 41) } finally { restore() }
})
test('la planification envoie CSRF et conserve la clé de répétition fournie', async () => {
  const key = '55555555-5555-5555-5555-555555555555'
  const restore = mock((url, init) => {
    if (url.endsWith('/csrf')) return Response.json({ headerName: 'X-CSRF-TOKEN', token: 'fixture-token' })
    assert.equal(url, `/api/v1/installations/${site}/maintenance`); assert.equal(init?.method, 'POST'); assert.equal(init?.credentials, 'same-origin')
    const headers = new Headers(init?.headers); assert.equal(headers.get('X-CSRF-TOKEN'), 'fixture-token'); assert.equal(headers.get('Idempotency-Key'), key); assert.equal(headers.has('X-SIIP-AI-Key'), false)
    assert.equal(JSON.parse(String(init?.body)).alertId, id)
    return Response.json({ item: intervention, alreadyExists: false })
  })
  try { const result = await createIntervention(site, { alertId: id, title: intervention.title, description: intervention.description, assigneeId: user, scheduledAt: intervention.scheduledAt }, key); assert.equal(result.item.id, analysis) } finally { restore() }
})
test('les actions utilisent la version attendue et conservent les conflits explicites', async () => {
  const restore = mock((url, init) => {
    if (url.endsWith('/csrf')) return Response.json({ headerName: 'X-CSRF-TOKEN', token: 'fixture-token' })
    assert.equal(JSON.parse(String(init?.body)).expectedVersion, 0); return Response.json({ code: 'WORKFLOW_CONFLICT' }, { status: 409 })
  })
  try { await assert.rejects(alertAction(site, parseAlert(alert, site), 'ACKNOWLEDGE', 'Commentaire de recette'), e => e instanceof InstallationReadError && e.status === 409 && /Actualisez/.test(workflowError(e))) } finally { restore() }
})
test('401, 403 et panne serveur ne deviennent pas une liste vide', async () => {
  for (const status of [401, 403, 503]) { const restore = mock(() => new Response('', { status })); try { await assert.rejects(readAlerts(site), e => e instanceof InstallationReadError && e.status === status) } finally { restore() } }
})
test('la date prévue utilise UTC et refuse les dates absentes ou impossibles', () => {
  assert.equal(scheduledInstant('2026-12-14T10:00'), '2026-12-14T10:00:00.000Z')
  assert.equal(scheduledInstant('2026-12-14T10:00:00'), '2026-12-14T10:00:00.000Z')
  for (const invalid of ['', '2026-02-30T10:00', '2026-13-01T10:00', '2026-12-14T25:00', '2026-12-14T10:00+01:00']) assert.throws(() => scheduledInstant(invalid), RangeError)
})
