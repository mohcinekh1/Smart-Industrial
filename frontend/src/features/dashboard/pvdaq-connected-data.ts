import type { Observation as ApiObservation } from '../../services/equipment.ts'
import type { Observation } from '../../shared/types.ts'

export const PVDAQ_DAYS = ['2024-10-20', '2024-10-21', '2024-10-22'] as const
export const PVDAQ_SIGNALS = [
  { code: 'ac_power_kw', key: 'acPowerKw', unit: 'kW', aggregation: 'SOURCE_REPORTED' },
  { code: 'poa_irradiance_w_m2', key: 'irradianceWm2', unit: 'W/m2', aggregation: 'MEAN' },
  { code: 'ambient_temperature_c', key: 'temperatureC', unit: 'degC', aggregation: 'MEAN' },
] as const

/** Cette fenêtre de démonstration couvre uniquement trois jours en heure locale UTC−7. */
export function dayBounds(day: string) {
  if (!(PVDAQ_DAYS as readonly string[]).includes(day)) throw new Error('Date hors extrait qualifié')
  const start = Date.parse(`${day}T07:00:00Z`)
  return { start, from: new Date(start).toISOString(), to: new Date(start + 86400000).toISOString() }
}

export function assemblePvdaqDay(day: string, channels: readonly ApiObservation[][]): Observation[] {
  if (channels.length !== PVDAQ_SIGNALS.length) throw new Error('Canaux incomplets')
  const { start } = dayBounds(day)
  const rows: Observation[] = Array.from({ length: 96 }, (_, index) => ({
    timestampUtc: new Date(start + index * 900000).toISOString(),
    timestampLocal: `${day}T${String(Math.floor(index / 4)).padStart(2, '0')}:${String(index % 4 * 15).padStart(2, '0')}:00-07:00`,
    acPowerKw: null, irradianceWm2: null, temperatureC: null,
  }))
  channels.forEach((points, index) => {
    const signal = PVDAQ_SIGNALS[index]
    const seen = new Set<number>()
    for (const point of points) {
      const time = Date.parse(point.observedAt)
      const slot = (time - start) / 900000
      if (!Number.isInteger(slot) || slot < 0 || slot >= 96 || seen.has(slot)
        || point.intervalEnd === null || Date.parse(point.intervalEnd) !== time + 900000
        || point.canonicalUnit !== signal.unit || point.aggregation !== signal.aggregation
        || point.sourceKind !== 'PUBLIC_DATASET' || point.generationMethod !== 'DATASET_REPLAY'
        || !['VALID', 'MISSING', 'INVALID'].includes(point.qualityStatus)
        || (point.qualityStatus === 'VALID' && (point.valueNumeric === null || !Number.isFinite(point.valueNumeric)))
        || (point.qualityStatus !== 'VALID' && point.valueNumeric !== null)) throw new Error('Mesure ou provenance incohérente')
      seen.add(slot)
      rows[slot][signal.key] = point.qualityStatus === 'VALID' ? point.valueNumeric : null
    }
  })
  return rows
}
