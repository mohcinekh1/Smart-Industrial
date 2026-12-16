/** Synthetic software fixtures only; these are not measured production or ML results. */
import assert from 'node:assert/strict'
import test from 'node:test'
import { buildSupervisionReport, loadSupervisionReport, reportDays } from '../src/features/reports/supervision-report.ts'
import { assemblePvdaqDay, dayBounds, PVDAQ_SIGNALS } from '../src/features/dashboard/pvdaq-connected-data.ts'
import type { PvdaqDaySnapshot } from '../src/features/dashboard/pvdaq-connected-api.ts'
import type { Observation } from '../src/services/equipment.ts'
import { InstallationReadError } from '../src/services/installations.ts'

const installation = { id: 'site-fixture', code: 'pvdaq-2107-2024-public', name: 'Installation de test', domainId: 'solar-fixture', timeZone: 'America/Los_Angeles' }
const source = { id: 'source-fixture', code: 'pvdaq-2107-prepared-2024', version: 1, timestampTimeZone: 'UTC', sourceKind: 'PUBLIC_DATASET', generationMethod: 'DATASET_REPLAY', active: true }
function point(day: string, index: number, channel: number, qualityStatus: string, valueNumeric: number | null): Observation {
  const { start } = dayBounds(day)
  return { observedAt: new Date(start + index * 900000).toISOString(), intervalEnd: new Date(start + (index + 1) * 900000).toISOString(),
    canonicalUnit: PVDAQ_SIGNALS[channel].unit, aggregation: PVDAQ_SIGNALS[channel].aggregation, qualityStatus, valueNumeric,
    valueEnum: null, valueBoolean: null, qualityReason: null, sourceKind: 'PUBLIC_DATASET', generationMethod: 'DATASET_REPLAY' }
}
function snapshot(day = '2024-10-21'): PvdaqDaySnapshot {
  const channels = [
    [point(day, 0, 0, 'VALID', 0), point(day, 1, 0, 'VALID', 100), point(day, 2, 0, 'MISSING', null), point(day, 3, 0, 'INVALID', null)],
    [point(day, 0, 1, 'VALID', 0), point(day, 1, 1, 'VALID', 200)],
    [point(day, 0, 2, 'VALID', 10), point(day, 1, 2, 'VALID', 20)],
  ]
  return { day, channels, source, observations: assemblePvdaqDay(day, channels) }
}

test('rapport : zéro valide, lacunes distinctes et énergie partielle sans extrapolation', () => {
  const report = buildSupervisionReport(installation, [snapshot()], '2026-12-14T10:00:00Z')
  assert.equal(report.summary.observedEnergy, 25)
  assert.equal(report.summary.powerCount, 2)
  assert.equal(report.summary.complete, 2)
  assert.equal(report.summary.meanTemperature, 15)
  assert.deepEqual(report.quality[0], { code: 'ac_power_kw', unit: 'kW', valid: 2, missing: 1, invalid: 1, notReceived: 92 })
  assert.equal(report.expectedSlots, 96)
  const empty = snapshot()
  empty.channels = [[], [], []]
  empty.observations = assemblePvdaqDay(empty.day, empty.channels)
  assert.equal(buildSupervisionReport(installation, [empty], '2026-12-14T10:00:00Z').summary.observedEnergy, null)
})

test('rapport : agrégation de trois journées, couverture et dates bornées', () => {
  const report = buildSupervisionReport(installation, [snapshot('2024-10-20'), snapshot(), snapshot('2024-10-22')], '2026-12-14T10:00:00Z')
  assert.equal(report.expectedSlots, 288)
  assert.equal(report.summary.observedEnergy, 75)
  assert.equal(report.summary.powerCount, 6)
  assert.equal(report.quality[0].notReceived, 276)
  assert.deepEqual(reportDays('2024-10-20', '2024-10-22'), ['2024-10-20', '2024-10-21', '2024-10-22'])
  for (const range of [['2024-10-22', '2024-10-20'], ['2024-09-01', '2024-10-21'], ['', '2024-10-21']]) assert.throws(() => reportDays(range[0], range[1]))
})

test('rapport : refuse le mélange de sources, versions, jours ou installations', () => {
  const day = snapshot('2024-10-22')
  for (const mutation of [{ id: 'other' }, { version: 2 }, { timestampTimeZone: 'other' }, { sourceKind: 'DEMO' }, { generationMethod: 'DEMO_FIXTURE' }]) {
    assert.throws(() => buildSupervisionReport(installation, [snapshot(), { ...day, source: { ...source, ...mutation } }], '2026-12-14T10:00:00Z'))
  }
  assert.throws(() => buildSupervisionReport(installation, [snapshot(), snapshot()], '2026-12-14T10:00:00Z'))
  assert.throws(() => buildSupervisionReport({ ...installation, code: 'other-site' }, [snapshot()], '2026-12-14T10:00:00Z'))
  assert.throws(() => buildSupervisionReport(installation, [], 'bad-date'))
})

function mockReads(t: test.TestContext, denyFinal = false) {
  let installationReads = 0
  let requests = 0
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request, init?: RequestInit) => {
    requests++
    assert.equal(init?.method, 'GET'); assert.equal(init?.credentials, 'same-origin'); assert.equal(init?.cache, 'no-store')
    const url = new URL(String(input), 'http://fixture.invalid')
    if (url.pathname.endsWith('/site-fixture')) {
      installationReads++
      return denyFinal && installationReads === 2 ? new Response(null, { status: 403 }) : Response.json(installation)
    }
    if (url.pathname.endsWith('/equipment')) return Response.json({ items: [{ id: 'meter', typeId: 'type', code: 'fixture', name: 'Test', active: true }], page: 0, size: 50 })
    if (url.pathname.endsWith('/sensors')) return Response.json({ items: PVDAQ_SIGNALS.map((signal, index) => ({ id: `sensor-${index}`, code: signal.code, name: signal.code, canonicalUnit: signal.unit, dimension: 'TEST', active: true })), page: 0, size: 50 })
    if (url.pathname.endsWith('/sources')) return Response.json({ items: [source], page: 0, size: 50 })
    if (url.pathname.endsWith('/measurements')) {
      const day = url.searchParams.get('from')!.slice(0, 10)
      const channel = Number(url.searchParams.get('sensorId')!.slice(-1))
      return Response.json({ items: snapshot(day).channels[channel], nextAfter: null })
    }
    throw new Error(`Unexpected fixture request: ${url.pathname}`)
  })
  return () => ({ installationReads, requests })
}

test('rapport : lit les API protégées et revérifie l’accès après toutes les journées', async t => {
  const counts = mockReads(t)
  const report = await loadSupervisionReport(installation.id, '2024-10-20', '2024-10-22', new AbortController().signal)
  assert.equal(report.summary.observedEnergy, 75)
  assert.equal(report.source.id, source.id)
  assert.equal(counts().installationReads, 2)
})

test('rapport : une révocation au dernier contrôle interdit le résultat', async t => {
  const counts = mockReads(t, true)
  await assert.rejects(loadSupervisionReport(installation.id, '2024-10-21', '2024-10-21', new AbortController().signal), (error: unknown) => error instanceof InstallationReadError && error.kind === 'forbidden')
  assert.equal(counts().installationReads, 2)
})

test('rapport : une période invalide ne lance aucune lecture réseau', async t => {
  const counts = mockReads(t)
  await assert.rejects(loadSupervisionReport(installation.id, '2024-10-22', '2024-10-20', new AbortController().signal))
  assert.equal(counts().requests, 0)
})

test('rapport : session absente et interruption ne fabriquent aucun bilan', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 401 }))
  await assert.rejects(loadSupervisionReport(installation.id, '2024-10-21', '2024-10-21', new AbortController().signal), InstallationReadError)
  const aborted = new DOMException('Cancelled', 'AbortError')
  t.mock.method(globalThis, 'fetch', async () => { throw aborted })
  const controller = new AbortController(); controller.abort()
  await assert.rejects(loadSupervisionReport(installation.id, '2024-10-21', '2024-10-21', controller.signal), error => error === aborted)
})
