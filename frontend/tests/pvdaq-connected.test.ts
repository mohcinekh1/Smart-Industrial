import assert from 'node:assert/strict'
import test from 'node:test'
import { assemblePvdaqDay, dayBounds } from '../src/features/dashboard/pvdaq-connected-data.ts'
import type { Observation } from '../src/services/equipment.ts'
import { summarize } from '../src/features/dashboard/dashboard-data.ts'

function point(unit: string, aggregation: string, value: number | null): Observation {
  return { observedAt: '2024-10-21T07:00:00Z', intervalEnd: '2024-10-21T07:15:00Z', aggregation,
    valueNumeric: value, valueEnum: null, valueBoolean: null, qualityStatus: value === null ? 'MISSING' : 'VALID', qualityReason: null,
    canonicalUnit: unit, sourceKind: 'PUBLIC_DATASET', generationMethod: 'DATASET_REPLAY' }
}
test('la grille conserve zéro et absence, sans fabriquer de données', () => {
  const rows = assemblePvdaqDay('2024-10-21', [[point('kW', 'SOURCE_REPORTED', 0)], [point('W/m2', 'MEAN', null)], [point('degC', 'MEAN', 10)]])
  assert.equal(rows.length, 96)
  assert.equal(rows[0].acPowerKw, 0)
  assert.equal(rows[0].irradianceWm2, null)
  assert.equal(rows[1].acPowerKw, null)
  assert.equal(summarize(rows, 15).powerCount, 1)
  assert.equal(dayBounds('2024-10-21').from, '2024-10-21T07:00:00.000Z')
})
test('le pilote refuse les dates et observations hors contrat', () => {
  const correct = point('kW', 'SOURCE_REPORTED', 1)
  assert.throws(() => dayBounds('2024-11-03'))
  assert.throws(() => assemblePvdaqDay('2024-10-21', [[{ ...correct, sourceKind: 'DEMO' }], [], []]))
  assert.throws(() => assemblePvdaqDay('2024-10-21', [[{ ...correct, intervalEnd: null }], [], []]))
  assert.throws(() => assemblePvdaqDay('2024-10-21', [[correct, correct], [], []]))
  assert.throws(() => assemblePvdaqDay('2024-10-21', [[{ ...correct, canonicalUnit: 'W' }], [], []]))
})
