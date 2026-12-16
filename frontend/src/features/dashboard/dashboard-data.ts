import type { MeasurementKey, Observation, Period } from '../../shared/types.ts'

export function minuteOfDay(observation: Observation) {
  const time = observation.timestampLocal.slice(11, 16)
  return Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5))
}

export function selectObservations(observations: Observation[], day: string, period: Period) {
  return observations.filter(row => row.timestampLocal.startsWith(day)
    && (period === 'day' || (minuteOfDay(row) >= 720 && minuteOfDay(row) < 1080)))
}

export function summarize(observations: Observation[], intervalMinutes: number) {
  const power = observations.flatMap(row => row.acPowerKw === null ? [] : [row.acPowerKw])
  const irradiance = observations.flatMap(row => row.irradianceWm2 === null ? [] : [row.irradianceWm2])
  const temperature = observations.flatMap(row => row.temperatureC === null ? [] : [row.temperatureC])
  const complete = observations.filter(row =>
    row.acPowerKw !== null && row.irradianceWm2 !== null && row.temperatureC !== null).length
  return {
    peakPower: power.length ? Math.max(...power) : null,
    observedEnergy: power.length ? power.reduce((sum, value) => sum + value, 0) * intervalMinutes / 60 : null,
    peakIrradiance: irradiance.length ? Math.max(...irradiance) : null,
    meanTemperature: temperature.length ? temperature.reduce((sum, value) => sum + value, 0) / temperature.length : null,
    powerCount: power.length,
    complete,
    incomplete: observations.length - complete,
    coverage: observations.length ? complete / observations.length * 100 : 0,
  }
}

export function describeChannel(observations: Observation[], key: MeasurementKey) {
  const valid = observations.filter(row => row[key] !== null)
  const last = valid.at(-1)
  return {
    count: valid.length,
    value: last?.[key] ?? null,
    time: last?.timestampLocal.slice(11, 16) ?? '—',
  }
}

export function observationsCsv(observations: Observation[]) {
  const header = 'timestamp_utc,timestamp_local,ac_power_kw,poa_irradiance_w_m2,ambient_temperature_c'
  const rows = observations.map(row => [
    row.timestampUtc, row.timestampLocal, row.acPowerKw ?? '', row.irradianceWm2 ?? '', row.temperatureC ?? '',
  ].join(','))
  return [header, ...rows].join('\r\n') + '\r\n'
}
