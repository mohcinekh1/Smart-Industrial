import assert from 'node:assert/strict'
import test from 'node:test'
import fixture from '../src/demo/pvdaq-demo.json' with { type: 'json' }
import { describeChannel, observationsCsv, selectObservations, summarize } from '../src/features/dashboard/dashboard-data.ts'
import type { Observation } from '../src/shared/types.ts'

test('la sélection respecte la date locale et les limites de l’après-midi', () => {
  const day = selectObservations(fixture.observations, '2024-10-21', 'day')
  const afternoon = selectObservations(fixture.observations, '2024-10-21', 'afternoon')
  assert.equal(day.length, 96)
  assert.equal(afternoon.length, 24)
  assert.match(afternoon[0].timestampLocal, /T12:00:00/)
  assert.match(afternoon.at(-1)!.timestampLocal, /T17:45:00/)
  assert.equal(selectObservations(fixture.observations, '2024-10-19', 'day').length, 0)
})

test('une mesure absente ne devient pas zéro dans les agrégats', () => {
  const rows: Observation[] = [{
    timestampUtc: '2024-10-21T19:00:00+00:00',
    timestampLocal: '2024-10-21T12:00:00-07:00',
    acPowerKw: null, irradianceWm2: 0, temperatureC: null,
  }]
  const result = summarize(rows, 15)
  assert.equal(result.peakPower, null)
  assert.equal(result.observedEnergy, null)
  assert.equal(result.peakIrradiance, 0)
  assert.equal(result.meanTemperature, null)
  assert.equal(result.complete, 0)
  assert.equal(describeChannel(rows, 'temperatureC').value, null)
})

test('l’énergie observée tient compte de la durée et de la couverture', () => {
  const rows: Observation[] = [100, 200, null].map((power, index) => ({
    timestampUtc: `2024-10-21T19:${index * 15}:00+00:00`,
    timestampLocal: `2024-10-21T12:${index * 15}:00-07:00`,
    acPowerKw: power, irradianceWm2: 700, temperatureC: 25,
  }))
  const result = summarize(rows, 15)
  assert.equal(result.observedEnergy, 75)
  assert.equal(result.powerCount, 2)
  assert.equal(result.complete, 2)
  assert.equal(result.incomplete, 1)
})

test('le bilan des lacunes correspond à la journée copiée', () => {
  const day = selectObservations(fixture.observations, '2024-10-21', 'day')
  const result = summarize(day, 15)
  assert.equal(result.complete, 59)
  assert.equal(result.incomplete, 37)
  assert.equal(result.coverage, 59 / 96 * 100)
})

test('le CSV conserve UTC, heure locale et champs vides', () => {
  const day = selectObservations(fixture.observations, '2024-10-21', 'day')
  const text = observationsCsv(day)
  const lines = text.trimEnd().split('\r\n')
  assert.equal(lines.length, 97)
  assert.equal(lines[1].split(',')[0], day[0].timestampUtc)
  const missing = day.findIndex(row => row.irradianceWm2 === null)
  assert.equal(lines[missing + 1].split(',')[3], '')
  assert.doesNotMatch(text, /null|undefined|NaN/)
})
